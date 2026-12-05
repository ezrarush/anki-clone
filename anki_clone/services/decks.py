import json
import sqlite3
from typing import Any

from .. import repositories
from ..scheduler import new_card_schedule, schedule_debug_info
from .prompts import DEFAULT_DECK_PROMPT, effective_prompt, validate_prompt


def parse_deck_payload(
    data: Any,
) -> tuple[str, list[dict[str, str]], str | None]:
    if not isinstance(data, dict):
        raise ValueError("JSON object required")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Deck name is required")

    words = data.get("words")
    if not isinstance(words, list) or not words:
        raise ValueError("At least one word is required")

    normalized_words = []
    for word in words:
        if not isinstance(word, dict):
            raise ValueError("Each word must be an object")

        front = word.get("front")
        note = word.get("note", "")
        if not isinstance(front, str) or not front.strip():
            raise ValueError("Each word must have a front")
        if not isinstance(note, str):
            raise ValueError("Word notes must be text")
        normalized_words.append({"front": front.strip(), "note": note.strip()})

    prompt = validate_prompt(data["prompt"]) if "prompt" in data else None
    return name.strip(), normalized_words, prompt


def list_decks(connection: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    rows = repositories.list_decks(connection)
    return {
        "decks": [
            {
                "id": row["id"],
                "name": row["name"],
                "word_count": len(json.loads(row["words"])),
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]
    }


def get_deck(
    connection: sqlite3.Connection, deck_id: int
) -> dict[str, Any] | None:
    row = repositories.get_deck(connection, deck_id)
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "words": json.loads(row["words"]),
        "prompt": effective_prompt(row["prompt"]),
    }


def create_deck(
    connection: sqlite3.Connection, data: Any
) -> dict[str, Any]:
    name, words, prompt = parse_deck_payload(data)
    prompt = prompt or DEFAULT_DECK_PROMPT
    deck_id = repositories.insert_deck(
        connection, name, json.dumps(words), prompt
    )
    return {"id": deck_id, "name": name, "words": words, "prompt": prompt}


def update_deck(
    connection: sqlite3.Connection, deck_id: int, data: Any
) -> dict[str, Any] | None:
    name, incoming_words, submitted_prompt = parse_deck_payload(data)
    row = repositories.get_deck(connection, deck_id)
    if row is None:
        return None

    words = json.loads(row["words"])
    prompt = effective_prompt(
        submitted_prompt if submitted_prompt is not None else row["prompt"]
    )
    seen_fronts = {word["front"].strip().casefold() for word in words}
    new_words = []
    for word in incoming_words:
        normalized_front = word["front"].casefold()
        if normalized_front not in seen_fronts:
            words.append(word)
            new_words.append(word)
            seen_fronts.add(normalized_front)

    repositories.update_deck(
        connection, deck_id, name, json.dumps(words), prompt
    )
    return {
        "id": deck_id,
        "name": name,
        "words": words,
        "prompt": prompt,
        "added_count": len(new_words),
        "word_count": len(words),
    }


def browse_deck(
    connection: sqlite3.Connection,
    deck_id: int,
    now: int | None = None,
) -> dict[str, Any] | None:
    deck = repositories.get_deck(connection, deck_id)
    if deck is None:
        return None

    words = json.loads(deck["words"])
    schedules = {}
    if now is not None:
        schedules = {
            row["front"]: dict(row)
            for row in repositories.get_card_schedules(connection, deck_id)
        }

    cards = []
    for word in words:
        card = {"front": word["front"], "note": word.get("note", "")}
        if now is not None:
            schedule = schedules.get(word["front"])
            if schedule is None:
                schedule = new_card_schedule(now)
                debug_info = schedule_debug_info(schedule, now)
                debug_info["created_at"] = "Not initialized"
            else:
                debug_info = schedule_debug_info(schedule, now)
            card["scheduling"] = debug_info
        cards.append(card)

    return {
        "deck": {
            "id": deck["id"],
            "name": deck["name"],
            "prompt": effective_prompt(deck["prompt"]),
        },
        "cards": cards,
    }
