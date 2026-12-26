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
                sources = excluded.sources,
                updated_at = CURRENT_TIMESTAMP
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
                sources = excluded.sources,
                updated_at = CURRENT_TIMESTAMP
        """,
        (front, back, sources),
    )


def list_decks(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        """
            SELECT d.id, d.name, d.updated_at,
                   COUNT(DISTINCT dc.id) AS word_count,
                   COUNT(DISTINCT CASE WHEN ct.tag = 'LEGACY' THEN dc.id END)
                       AS legacy_count
            FROM decks AS d
            LEFT JOIN deck_cards AS dc ON dc.deck_id = d.id
            LEFT JOIN card_tags AS ct ON ct.deck_card_id = dc.id
            GROUP BY d.id
            ORDER BY d.name COLLATE NOCASE
        """
    ).fetchall()


def get_deck(connection: sqlite3.Connection, deck_id: int) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT id, name, prompt FROM decks WHERE id = ?", (deck_id,)
    ).fetchone()


def list_deck_cards(
    connection: sqlite3.Connection, deck_id: int
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
            SELECT dc.id, dc.front, dc.note, ct.tag
            FROM deck_cards AS dc
            LEFT JOIN card_tags AS ct ON ct.deck_card_id = dc.id
            WHERE dc.deck_id = ?
            ORDER BY dc.id, ct.position
        """,
        (deck_id,),
    ).fetchall()
    cards: list[dict[str, Any]] = []
    for row in rows:
        if not cards or cards[-1]["id"] != row["id"]:
            cards.append(
                {
                    "id": row["id"],
                    "front": row["front"],
                    "note": row["note"],
                }
            )
        if row["tag"] is not None:
            cards[-1].setdefault("tags", []).append(row["tag"])
    for card in cards:
        card.pop("id")
    return cards


def insert_deck(
    connection: sqlite3.Connection, name: str, prompt: str
) -> int:
    cursor = connection.execute(
        "INSERT INTO decks (name, prompt) VALUES (?, ?)",
        (name, prompt),
    )
    deck_id = cursor.lastrowid
    if deck_id is None:
        raise RuntimeError("SQLite did not return the new deck id")
    return deck_id


def insert_deck_cards(
    connection: sqlite3.Connection,
    deck_id: int,
    words: list[dict[str, Any]],
) -> None:
    for word in words:
        connection.execute(
            """
                INSERT INTO deck_cards (deck_id, front, note)
                VALUES (?, ?, ?)
                ON CONFLICT(deck_id, front) DO NOTHING
            """,
            (deck_id, word["front"], word.get("note", "")),
        )
        card = connection.execute(
            """
                SELECT id FROM deck_cards
                WHERE deck_id = ? AND front = ? COLLATE NOCASE
            """,
            (deck_id, word["front"]),
        ).fetchone()
        if card is None:
            raise RuntimeError("Could not find the inserted deck card")

        next_position = connection.execute(
            """
                SELECT COALESCE(MAX(position) + 1, 0)
                FROM card_tags
                WHERE deck_card_id = ?
            """,
            (card["id"],),
        ).fetchone()[0]
        existing_tags = {
            row["tag"].casefold()
            for row in connection.execute(
                "SELECT tag FROM card_tags WHERE deck_card_id = ?",
                (card["id"],),
            )
        }
        for tag in word.get("tags", []):
            normalized_tag = tag.casefold()
            if normalized_tag in existing_tags:
                continue
            connection.execute(
                """
                    INSERT INTO card_tags (deck_card_id, position, tag)
                    VALUES (?, ?, ?)
                """,
                (card["id"], next_position, tag),
            )
            existing_tags.add(normalized_tag)
            next_position += 1


def update_deck(
    connection: sqlite3.Connection,
    deck_id: int,
    name: str,
    prompt: str,
) -> int:
    cursor = connection.execute(
        """
            UPDATE decks
            SET name = ?, prompt = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """,
        (name, prompt, deck_id),
    )
    return cursor.rowcount


def get_card_schedules(
    connection: sqlite3.Connection, deck_id: int
) -> list[sqlite3.Row]:
    return connection.execute(
        """
            SELECT dc.front, cs.queue, cs.type, cs.due, cs.ivl, cs.factor,
                   cs.left_count, cs.reps, cs.lapses, cs.crt, cs.created_at
            FROM card_schedule AS cs
            JOIN deck_cards AS dc ON dc.id = cs.deck_card_id
            WHERE dc.deck_id = ?
        """,
        (deck_id,),
    ).fetchall()


def insert_card_schedule(
    connection: sqlite3.Connection,
    deck_id: int,
    front: str,
    schedule: dict[str, Any],
) -> None:
    card = connection.execute(
        """
            SELECT id FROM deck_cards
            WHERE deck_id = ? AND front = ? COLLATE NOCASE
        """,
        (deck_id, front),
    ).fetchone()
    if card is None:
        raise LookupError(f"Card {front!r} does not belong to deck {deck_id}")
    connection.execute(
        """
            INSERT OR IGNORE INTO card_schedule
                (deck_card_id, queue, type, due, ivl, factor, left_count,
                 reps, lapses, crt, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            card["id"],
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
            SELECT cs.queue, cs.type, cs.due, cs.ivl, cs.factor,
                   cs.left_count, cs.reps, cs.lapses, cs.crt, cs.created_at
            FROM card_schedule AS cs
            JOIN deck_cards AS dc ON dc.id = cs.deck_card_id
            WHERE dc.deck_id = ? AND dc.front = ? COLLATE NOCASE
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
            WHERE deck_card_id = (
                SELECT id FROM deck_cards
                WHERE deck_id = ? AND front = ? COLLATE NOCASE
            )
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
