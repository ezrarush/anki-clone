import sqlite3
from typing import Any


def get_card(connection: sqlite3.Connection, front: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT back, sources FROM cards WHERE front = ?", (front,)
    ).fetchone()


def get_cached_explanation(
    connection: sqlite3.Connection,
    front: str,
    prompt_hash: str,
    model: str,
    grounding: bool,
) -> sqlite3.Row | None:
    return connection.execute(
        """
            SELECT back, sources
            FROM ai_card_cache
            WHERE front = ? AND prompt_hash = ? AND model = ? AND grounding = ?
        """,
        (front, prompt_hash, model, int(grounding)),
    ).fetchone()


def save_cached_explanation(
    connection: sqlite3.Connection,
    front: str,
    prompt_hash: str,
    model: str,
    grounding: bool,
    back: str,
    sources: str,
) -> None:
    connection.execute(
        """
            INSERT INTO ai_card_cache
                (front, prompt_hash, model, grounding, back, sources)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(front, prompt_hash, model, grounding) DO UPDATE SET
                back = excluded.back,
                sources = excluded.sources
        """,
        (front, prompt_hash, model, int(grounding), back, sources),
    )


def save_card(
    connection: sqlite3.Connection,
    front: str,
    back: str,
    sources: str,
) -> None:
    connection.execute(
        """
            INSERT INTO cards (front, back, sources)
            VALUES (?, ?, ?)
            ON CONFLICT(front) DO UPDATE SET
                back = excluded.back,
                sources = excluded.sources
        """,
        (front, back, sources),
    )


def list_decks(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT id, name, words, updated_at FROM decks ORDER BY name COLLATE NOCASE"
    ).fetchall()


def get_deck(connection: sqlite3.Connection, deck_id: int) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT id, name, words, prompt FROM decks WHERE id = ?", (deck_id,)
    ).fetchone()


def insert_deck(
    connection: sqlite3.Connection, name: str, words: str, prompt: str
) -> int:
    cursor = connection.execute(
        "INSERT INTO decks (name, words, prompt) VALUES (?, ?, ?)",
        (name, words, prompt),
    )
    deck_id = cursor.lastrowid
    if deck_id is None:
        raise RuntimeError("SQLite did not return the new deck id")
    return deck_id


def update_deck(
    connection: sqlite3.Connection,
    deck_id: int,
    name: str,
    words: str,
    prompt: str,
) -> int:
    cursor = connection.execute(
        """
            UPDATE decks
            SET name = ?, words = ?, prompt = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """,
        (name, words, prompt, deck_id),
    )
    return cursor.rowcount


def get_card_schedules(
    connection: sqlite3.Connection, deck_id: int
) -> list[sqlite3.Row]:
    return connection.execute(
        """
            SELECT front, queue, type, due, ivl, factor, left_count, reps,
                   lapses, crt, created_at
            FROM card_schedule
            WHERE deck_id = ?
        """,
        (deck_id,),
    ).fetchall()


def insert_card_schedule(
    connection: sqlite3.Connection,
    deck_id: int,
    front: str,
    schedule: dict[str, Any],
) -> None:
    connection.execute(
        """
            INSERT OR IGNORE INTO card_schedule
                (deck_id, front, queue, type, due, ivl, factor, left_count,
                 reps, lapses, crt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            deck_id,
            front,
            schedule["queue"],
            schedule["type"],
            schedule["due"],
            schedule["ivl"],
            schedule["factor"],
            schedule["left_count"],
            schedule["reps"],
            schedule["lapses"],
            schedule["crt"],
            schedule["created_at"],
        ),
    )


def get_scheduler_state(
    connection: sqlite3.Connection, deck_id: int
) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT day, reps FROM deck_scheduler_state WHERE deck_id = ?",
        (deck_id,),
    ).fetchone()


def insert_scheduler_state(
    connection: sqlite3.Connection, deck_id: int, day: str
) -> None:
    connection.execute(
        "INSERT INTO deck_scheduler_state (deck_id, day, reps) VALUES (?, ?, 0)",
        (deck_id, day),
    )


def reset_scheduler_state(
    connection: sqlite3.Connection, deck_id: int, day: str
) -> None:
    connection.execute(
        "UPDATE deck_scheduler_state SET day = ?, reps = 0 WHERE deck_id = ?",
        (day, deck_id),
    )


def get_card_schedule(
    connection: sqlite3.Connection, deck_id: int, front: str
) -> sqlite3.Row | None:
    return connection.execute(
        """
            SELECT queue, type, due, ivl, factor, left_count, reps, lapses,
                   crt, created_at
            FROM card_schedule
            WHERE deck_id = ? AND front = ?
        """,
        (deck_id, front),
    ).fetchone()


def update_card_schedule(
    connection: sqlite3.Connection,
    deck_id: int,
    front: str,
    schedule: dict[str, Any],
) -> None:
    connection.execute(
        """
            UPDATE card_schedule
            SET queue = ?, type = ?, due = ?, ivl = ?, factor = ?,
                left_count = ?, reps = ?, lapses = ?
            WHERE deck_id = ? AND front = ?
        """,
        (
            schedule["queue"],
            schedule["type"],
            schedule["due"],
            schedule["ivl"],
            schedule["factor"],
            schedule["left_count"],
            schedule["reps"],
            schedule["lapses"],
            deck_id,
            front,
        ),
    )


def increment_scheduler_reps(connection: sqlite3.Connection, deck_id: int) -> None:
    connection.execute(
        "UPDATE deck_scheduler_state SET reps = reps + 1 WHERE deck_id = ?",
        (deck_id,),
    )
