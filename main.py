import json
import sqlite3
from datetime import datetime, timezone
from flask import Flask, jsonify, request, send_from_directory

from scheduler import (
    answer_card,
    due_counts,
    new_card_schedule,
    schedule_debug_info,
    select_next_card,
)

app = Flask(__name__, static_folder='.')
DB_FILE = 'flashcards.db'


def init_db():
  with sqlite3.connect(DB_FILE) as conn:
    conn.execute("""
            CREATE TABLE IF NOT EXISTS cards (
                front TEXT PRIMARY KEY,
                back TEXT NOT NULL,
                sources TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    conn.execute("""
            CREATE TABLE IF NOT EXISTS decks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                words TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    conn.execute("""
            CREATE TABLE IF NOT EXISTS card_schedule (
                deck_id INTEGER NOT NULL,
                front TEXT NOT NULL,
                queue INTEGER NOT NULL,
                type INTEGER NOT NULL,
                due INTEGER NOT NULL,
                ivl INTEGER NOT NULL,
                factor INTEGER NOT NULL,
                left_count INTEGER NOT NULL,
                reps INTEGER NOT NULL,
                lapses INTEGER NOT NULL,
                crt INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                PRIMARY KEY (deck_id, front),
                FOREIGN KEY (deck_id) REFERENCES decks(id)
            )
        """)
    conn.execute("""
            CREATE TABLE IF NOT EXISTS deck_scheduler_state (
                deck_id INTEGER PRIMARY KEY,
                day TEXT NOT NULL,
                reps INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (deck_id) REFERENCES decks(id)
            )
        """)


def _study_cards(conn, deck_id, words, now):
  for word in words:
    schedule = new_card_schedule(now)
    conn.execute(
        """
            INSERT OR IGNORE INTO card_schedule
                (deck_id, front, queue, type, due, ivl, factor, left_count,
                 reps, lapses, crt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            deck_id,
            word['front'],
            schedule['queue'],
            schedule['type'],
            schedule['due'],
            schedule['ivl'],
            schedule['factor'],
            schedule['left_count'],
            schedule['reps'],
            schedule['lapses'],
            schedule['crt'],
            schedule['created_at'],
        ),
    )

  rows = conn.execute(
      """
          SELECT front, queue, type, due, ivl, factor, left_count, reps,
                 lapses, crt, created_at
          FROM card_schedule
          WHERE deck_id = ?
      """,
      (deck_id,),
  ).fetchall()
  schedule_by_front = {row['front']: dict(row) for row in rows}
  return [
      {**schedule_by_front[word['front']], 'note': word.get('note', '')}
      for word in words
  ]


def _study_payload(conn, deck_id, now, debug=False):
  deck = conn.execute(
      'SELECT name, words FROM decks WHERE id = ?', (deck_id,)
  ).fetchone()
  if not deck:
    return None

  words = json.loads(deck['words'])
  cards = _study_cards(conn, deck_id, words, now)
  today = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
  state = conn.execute(
      'SELECT day, reps FROM deck_scheduler_state WHERE deck_id = ?',
      (deck_id,),
  ).fetchone()
  if state is None:
    reps = 0
    conn.execute(
        'INSERT INTO deck_scheduler_state (deck_id, day, reps) VALUES (?, ?, 0)',
        (deck_id, today),
    )
  elif state['day'] != today:
    reps = 0
    conn.execute(
        'UPDATE deck_scheduler_state SET day = ?, reps = 0 WHERE deck_id = ?',
        (today, deck_id),
    )
  else:
    reps = state['reps']

  selected = select_next_card(cards, now, reps)
  card = None
  if selected is not None:
    card = {'front': selected['front'], 'note': selected['note']}
    if debug:
      card['scheduling'] = schedule_debug_info(selected, now)
  return {
      'deck': {'id': deck_id, 'name': deck['name']},
      'card': card,
      'counts': due_counts(cards, now),
      'reps': reps,
  }


def parse_deck_payload(data):
  if not isinstance(data, dict):
    raise ValueError('JSON object required')

  name = data.get('name')
  if not isinstance(name, str) or not name.strip():
    raise ValueError('Deck name is required')

  words = data.get('words')
  if not isinstance(words, list) or not words:
    raise ValueError('At least one word is required')

  normalized_words = []
  for word in words:
    if not isinstance(word, dict):
      raise ValueError('Each word must be an object')

    front = word.get('front')
    note = word.get('note', '')
    if not isinstance(front, str) or not front.strip():
      raise ValueError('Each word must have a front')
    if not isinstance(note, str):
      raise ValueError('Word notes must be text')
    normalized_words.append({
        'front': front.strip(),
        'note': note.strip(),
    })

  return name.strip(), normalized_words


@app.route('/')
def index():
  return send_from_directory('.', 'anki_clone.html')


@app.route('/settings')
def settings():
  return send_from_directory('.', 'settings.html')


@app.route('/api/card', methods=['GET'])
def get_card():
  front = request.args.get('front', '').strip()
  with sqlite3.connect(DB_FILE) as conn:
    row = conn.execute(
        'SELECT back, sources FROM cards WHERE front = ?', (front,)
    ).fetchone()
    if row:
      return jsonify({
          'found': True,
          'back': row[0],
          'sources': json.loads(row[1]) if row[1] else [],
      })
  return jsonify({'found': False})


@app.route('/api/card', methods=['POST'])
def save_card():
  data = request.json
  if not data:
    return jsonify({'error': 'JSON body required'}), 400

  front = data.get('front', '').strip()
  back = data.get('back', '')
  if not front or not isinstance(back, str):
    return jsonify({'error': 'front and back are required'}), 400

  sources = json.dumps(data.get('sources', []))

  with sqlite3.connect(DB_FILE) as conn:
    conn.execute(
        """
            INSERT INTO cards (front, back, sources)
            VALUES (?, ?, ?)
            ON CONFLICT(front) DO UPDATE SET
                back = excluded.back,
                sources = excluded.sources
        """,
        (front, back, sources),
    )
  return jsonify({'status': 'saved'})


@app.route('/api/decks', methods=['GET'])
def list_decks():
  with sqlite3.connect(DB_FILE) as conn:
    rows = conn.execute(
        'SELECT id, name, words, updated_at FROM decks ORDER BY name COLLATE NOCASE'
    ).fetchall()
  return jsonify({
      'decks': [
          {
              'id': row[0],
              'name': row[1],
              'word_count': len(json.loads(row[2])),
              'updated_at': row[3],
          }
          for row in rows
      ]
  })


@app.route('/api/decks/<int:deck_id>', methods=['GET'])
def get_deck(deck_id):
  with sqlite3.connect(DB_FILE) as conn:
    row = conn.execute(
        'SELECT id, name, words FROM decks WHERE id = ?', (deck_id,)
    ).fetchone()
  if not row:
    return jsonify({'error': 'Deck not found'}), 404
  return jsonify({'id': row[0], 'name': row[1], 'words': json.loads(row[2])})


@app.route('/api/decks/<int:deck_id>/browse', methods=['GET'])
def browse_deck(deck_id):
  debug = request.args.get('debug') == '1'
  now = int(datetime.now(timezone.utc).timestamp()) if debug else None
  with sqlite3.connect(DB_FILE) as conn:
    conn.row_factory = sqlite3.Row
    deck = conn.execute(
        'SELECT id, name, words FROM decks WHERE id = ?', (deck_id,)
    ).fetchone()
    if not deck:
      return jsonify({'error': 'Deck not found'}), 404

    words = json.loads(deck['words'])
    schedules = {}
    if debug:
      rows = conn.execute(
          """
              SELECT front, queue, type, due, ivl, factor, left_count, reps,
                     lapses, crt, created_at
              FROM card_schedule
              WHERE deck_id = ?
          """,
          (deck_id,),
      ).fetchall()
      schedules = {row['front']: dict(row) for row in rows}

    cards = []
    for word in words:
      card = {'front': word['front'], 'note': word.get('note', '')}
      if debug:
        schedule = schedules.get(word['front'])
        if schedule is None:
          schedule = new_card_schedule(now)
          debug_info = schedule_debug_info(schedule, now)
          debug_info['created_at'] = 'Not initialized'
        else:
          debug_info = schedule_debug_info(schedule, now)
        card['scheduling'] = debug_info
      cards.append(card)

  return jsonify({
      'deck': {'id': deck['id'], 'name': deck['name']},
      'cards': cards,
  })


@app.route('/api/decks/<int:deck_id>/study', methods=['GET'])
def get_study_card(deck_id):
  now = int(datetime.now(timezone.utc).timestamp())
  with sqlite3.connect(DB_FILE) as conn:
    conn.row_factory = sqlite3.Row
    payload = _study_payload(conn, deck_id, now, debug=request.args.get('debug') == '1')
  if payload is None:
    return jsonify({'error': 'Deck not found'}), 404
  return jsonify(payload)


@app.route('/api/decks/<int:deck_id>/study', methods=['POST'])
def answer_study_card(deck_id):
  data = request.get_json(silent=True)
  if not isinstance(data, dict):
    return jsonify({'error': 'JSON object required'}), 400
  front = data.get('front')
  ease = data.get('ease')
  if not isinstance(front, str) or not front.strip():
    return jsonify({'error': 'Card front is required'}), 400
  if type(ease) is not int or ease not in range(1, 5):
    return jsonify({'error': 'Ease must be an integer from 1 to 4'}), 400

  now = int(datetime.now(timezone.utc).timestamp())
  with sqlite3.connect(DB_FILE) as conn:
    conn.row_factory = sqlite3.Row
    payload = _study_payload(conn, deck_id, now)
    if payload is None:
      return jsonify({'error': 'Deck not found'}), 404
    if payload['card'] is None or payload['card']['front'] != front.strip():
      return jsonify({'error': 'That card is not currently scheduled'}), 409

    row = conn.execute(
        """
            SELECT queue, type, due, ivl, factor, left_count, reps, lapses,
                   crt, created_at
            FROM card_schedule
            WHERE deck_id = ? AND front = ?
        """,
        (deck_id, front.strip()),
    ).fetchone()
    updated = answer_card(dict(row), ease, now)
    conn.execute(
        """
            UPDATE card_schedule
            SET queue = ?, type = ?, due = ?, ivl = ?, factor = ?,
                left_count = ?, reps = ?, lapses = ?
            WHERE deck_id = ? AND front = ?
        """,
        (
            updated['queue'],
            updated['type'],
            updated['due'],
            updated['ivl'],
            updated['factor'],
            updated['left_count'],
            updated['reps'],
            updated['lapses'],
            deck_id,
            front.strip(),
        ),
    )
    conn.execute(
        'UPDATE deck_scheduler_state SET reps = reps + 1 WHERE deck_id = ?',
        (deck_id,),
    )
    payload = _study_payload(
        conn, deck_id, now, debug=request.args.get('debug') == '1'
    )
  return jsonify(payload)


@app.route('/api/decks', methods=['POST'])
def create_deck():
  try:
    name, words = parse_deck_payload(request.get_json(silent=True))
  except ValueError as err:
    return jsonify({'error': str(err)}), 400

  try:
    with sqlite3.connect(DB_FILE) as conn:
      cursor = conn.execute(
          'INSERT INTO decks (name, words) VALUES (?, ?)',
          (name, json.dumps(words)),
      )
  except sqlite3.IntegrityError:
    return jsonify({'error': 'A deck with that name already exists'}), 409
  return jsonify({'id': cursor.lastrowid, 'name': name, 'words': words}), 201


@app.route('/api/decks/<int:deck_id>', methods=['PUT'])
def update_deck(deck_id):
  try:
    name, incoming_words = parse_deck_payload(request.get_json(silent=True))
  except ValueError as err:
    return jsonify({'error': str(err)}), 400

  try:
    with sqlite3.connect(DB_FILE) as conn:
      row = conn.execute(
          'SELECT words FROM decks WHERE id = ?', (deck_id,)
      ).fetchone()
      if not row:
        return jsonify({'error': 'Deck not found'}), 404

      words = json.loads(row[0])
      seen_fronts = {word['front'].strip().casefold() for word in words}
      new_words = []
      for word in incoming_words:
        normalized_front = word['front'].strip().casefold()
        if normalized_front not in seen_fronts:
          words.append(word)
          new_words.append(word)
          seen_fronts.add(normalized_front)

      cursor = conn.execute(
          """
              UPDATE decks
              SET name = ?, words = ?, updated_at = CURRENT_TIMESTAMP
              WHERE id = ?
          """,
          (name, json.dumps(words), deck_id),
      )
  except sqlite3.IntegrityError:
    return jsonify({'error': 'A deck with that name already exists'}), 409

  if cursor.rowcount == 0:
    return jsonify({'error': 'Deck not found'}), 404
  return jsonify({
      'id': deck_id,
      'name': name,
      'words': words,
      'added_count': len(new_words),
      'word_count': len(words),
  })


init_db()


if __name__ == '__main__':
  app.run(port=5000, debug=True)
