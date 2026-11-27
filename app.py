import json
import sqlite3
from flask import Flask, jsonify, request, send_from_directory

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
