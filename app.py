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


init_db()


if __name__ == '__main__':
  app.run(port=5000, debug=True)
