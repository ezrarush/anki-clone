PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE decks (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (length(trim(name)) > 0),
    prompt TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE deck_cards (
    id INTEGER PRIMARY KEY,
    deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    front TEXT NOT NULL COLLATE NOCASE
        CHECK (length(trim(front)) > 0),
    note TEXT NOT NULL DEFAULT '',
    UNIQUE (deck_id, front)
);

CREATE INDEX deck_cards_by_deck
    ON deck_cards (deck_id, id);

CREATE TABLE card_tags (
    deck_card_id INTEGER NOT NULL
        REFERENCES deck_cards(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position >= 0),
    tag TEXT NOT NULL COLLATE NOCASE
        CHECK (length(trim(tag)) > 0),
    PRIMARY KEY (deck_card_id, position),
    UNIQUE (deck_card_id, tag)
);

CREATE TABLE cards (
    front TEXT PRIMARY KEY CHECK (length(trim(front)) > 0),
    back TEXT NOT NULL,
    sources TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE ai_card_cache (
    front TEXT NOT NULL CHECK (length(trim(front)) > 0),
    prompt_hash TEXT NOT NULL CHECK (length(prompt_hash) = 64),
    model TEXT NOT NULL CHECK (length(trim(model)) > 0),
    grounding INTEGER NOT NULL CHECK (grounding IN (0, 1)),
    back TEXT NOT NULL,
    sources TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (front, prompt_hash, model, grounding)
);

CREATE TABLE card_schedule (
    deck_card_id INTEGER PRIMARY KEY
        REFERENCES deck_cards(id) ON DELETE CASCADE,
    queue INTEGER NOT NULL CHECK (queue BETWEEN 0 AND 3),
    type INTEGER NOT NULL CHECK (type BETWEEN 0 AND 3),
    due INTEGER NOT NULL,
    ivl INTEGER NOT NULL CHECK (ivl >= 0),
    factor INTEGER NOT NULL CHECK (factor > 0),
    left_count INTEGER NOT NULL CHECK (left_count >= 0),
    reps INTEGER NOT NULL CHECK (reps >= 0),
    lapses INTEGER NOT NULL CHECK (lapses >= 0),
    crt INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE deck_scheduler_state (
    deck_id INTEGER PRIMARY KEY REFERENCES decks(id) ON DELETE CASCADE,
    day TEXT NOT NULL CHECK (date(day) IS NOT NULL AND date(day) = day),
    reps INTEGER NOT NULL DEFAULT 0 CHECK (reps >= 0)
);

PRAGMA user_version = 1;

COMMIT;
