CREATE TABLE IF NOT EXISTS cards (
    front TEXT PRIMARY KEY,
    back TEXT NOT NULL,
    sources TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    words TEXT NOT NULL,
    prompt TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ai_card_cache (
    front TEXT NOT NULL,
    prompt_hash TEXT NOT NULL,
    model TEXT NOT NULL,
    grounding INTEGER NOT NULL,
    back TEXT NOT NULL,
    sources TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (front, prompt_hash, model, grounding)
);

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
);

CREATE TABLE IF NOT EXISTS deck_scheduler_state (
    deck_id INTEGER PRIMARY KEY,
    day TEXT NOT NULL,
    reps INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (deck_id) REFERENCES decks(id)
);
