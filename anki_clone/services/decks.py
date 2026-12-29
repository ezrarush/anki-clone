import hashlib
import json
import re
import sqlite3
from typing import Any

from .. import repositories
from ..scheduler import new_card_schedule, schedule_debug_info
from .prompts import (
    DEFAULT_DECK_PROMPT,
    PROMPT_TOKEN,
    effective_prompt,
    validate_prompt,
)

_TAG_PATTERN = re.compile(r"\*\*([^*\r\n]+)\*\*")


def has_legacy_tag(word: dict[str, Any]) -> bool:
    tags = word.get("tags", [])
    if not isinstance(tags, list):
        return False
    return any(
        isinstance(tag, str) and tag.casefold() == "legacy"
        for tag in tags
    )


def parse_deck_payload(
    data: Any,
) -> tuple[str, list[dict[str, Any]], str | None]:
    if not isinstance(data, dict):
        raise ValueError("JSON object required")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Deck name is required")

    words = data.get("words")
    if not isinstance(words, list) or not words:
        raise ValueError("At least one word is required")

    normalized_words: list[dict[str, Any]] = []
    words_by_front: dict[str, dict[str, Any]] = {}
    for word in words:
        if not isinstance(word, dict):
            raise ValueError("Each word must be an object")

        front = word.get("front")
        note = word.get("note", "")
        if not isinstance(front, str) or not front.strip():
            raise ValueError("Each word must have a front")
        if not isinstance(note, str):
            raise ValueError("Word notes must be text")
        submitted_tags = word.get("tags", [])
        if not isinstance(submitted_tags, list) or any(
            not isinstance(tag, str) for tag in submitted_tags
        ):
            raise ValueError("Word tags must be a list of strings")

        tags = []
        seen_tags = set()
        for tag in [*_TAG_PATTERN.findall(front), *submitted_tags]:
            normalized_tag = tag.strip()
            if normalized_tag and normalized_tag.casefold() not in seen_tags:
                tags.append(normalized_tag)
                seen_tags.add(normalized_tag.casefold())

        normalized_front = _TAG_PATTERN.sub("", front)
        normalized_front = " ".join(normalized_front.split())
        if not normalized_front:
            raise ValueError("Each word must have a front after removing tags")

        normalized_word: dict[str, Any] = {
            "front": normalized_front,
            "note": note.strip(),
        }
        if tags:
            normalized_word["tags"] = tags
        existing_word = words_by_front.get(normalized_front.casefold())
        if existing_word is None:
            normalized_words.append(normalized_word)
            words_by_front[normalized_front.casefold()] = normalized_word
        elif normalized_word.get("tags"):
            existing_tags = existing_word.setdefault("tags", [])
            seen_tags = {tag.casefold() for tag in existing_tags}
            for tag in normalized_word.get("tags", []):
                if tag.casefold() not in seen_tags:
                    existing_tags.append(tag)
                    seen_tags.add(tag.casefold())

    prompt = validate_prompt(data["prompt"]) if "prompt" in data else None
    return name.strip(), normalized_words, prompt


def list_decks(connection: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    rows = repositories.list_decks(connection)
    return {
        "decks": [
            {
                "id": row["id"],
                "name": row["name"],
                "word_count": row["word_count"],
                "legacy_count": row["legacy_count"],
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
        "words": repositories.list_deck_cards(connection, deck_id),
        "prompt": effective_prompt(row["prompt"]),
    }


def export_deck(
    connection: sqlite3.Connection, deck_id: int
) -> dict[str, Any] | None:
    deck = repositories.get_deck(connection, deck_id)
    if deck is None:
        return None

    saved_explanations = repositories.get_deck_card_explanation_metadata(
        connection, deck_id
    )
    cards = []
    for word in repositories.list_deck_cards(connection, deck_id):
        card = {
            "front": word["front"],
            "note": word.get("note", ""),
            "tags": word.get("tags", []),
            "explanation": None,
        }
        saved = saved_explanations[word["front"]]
        if saved["model"] is not None:
            card["explanation"] = {
                "back": saved["back"],
                "sources": json.loads(saved["sources"]) if saved["sources"] else [],
                "prompt_hash": saved["prompt_hash"],
                "model": saved["model"],
                "grounding": bool(saved["grounding"]),
            }
        cards.append(card)

    return {
        "format": "anki-clone-deck",
        "version": 1,
        "deck": {
            "name": deck["name"],
            "prompt": effective_prompt(deck["prompt"]),
        },
        "cards": cards,
    }


def create_deck(
    connection: sqlite3.Connection, data: Any
) -> dict[str, Any]:
    name, words, prompt = parse_deck_payload(data)
    prompt = prompt or DEFAULT_DECK_PROMPT
    deck_id = repositories.insert_deck(connection, name, prompt)
    repositories.insert_deck_cards(connection, deck_id, words)
    return {"id": deck_id, "name": name, "words": words, "prompt": prompt}


def update_deck(
    connection: sqlite3.Connection, deck_id: int, data: Any
) -> dict[str, Any] | None:
    name, incoming_words, submitted_prompt = parse_deck_payload(data)
    row = repositories.get_deck(connection, deck_id)
    if row is None:
        return None

    words = repositories.list_deck_cards(connection, deck_id)
    prompt = effective_prompt(
        submitted_prompt if submitted_prompt is not None else row["prompt"]
    )
    words_by_front = {word["front"].casefold(): word for word in words}
    new_words = []
    for word in incoming_words:
        normalized_front = word["front"].casefold()
        existing_word = words_by_front.get(normalized_front)
        if existing_word is None:
            words.append(word)
            new_words.append(word)
            words_by_front[normalized_front] = word
        elif word.get("tags"):
            existing_tags = existing_word.setdefault("tags", [])
            seen_tags = {tag.casefold() for tag in existing_tags}
            for tag in word["tags"]:
                if tag.casefold() not in seen_tags:
                    existing_tags.append(tag)
                    seen_tags.add(tag.casefold())

    repositories.update_deck(connection, deck_id, name, prompt)
    repositories.insert_deck_cards(connection, deck_id, words)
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
    model: str | None = None,
    grounding: bool | None = None,
) -> dict[str, Any] | None:
    deck = repositories.get_deck(connection, deck_id)
    if deck is None:
        return None

    words = repositories.list_deck_cards(connection, deck_id)
    saved_explanations = repositories.get_deck_card_explanation_metadata(
        connection, deck_id
    )
    prompt_template = effective_prompt(deck["prompt"])
    schedules = {}
    if now is not None:
        schedules = {
            row["front"]: dict(row)
            for row in repositories.get_card_schedules(connection, deck_id)
        }

    cards = []
    for word in words:
        card = {"front": word["front"], "note": word.get("note", "")}
        card_prompt = prompt_template.replace(PROMPT_TOKEN, word["front"])
        if word.get("note"):
            card_prompt += f"\n\nAdditional card note: {word['note']}"
        prompt_hash = hashlib.sha256(card_prompt.encode("utf-8")).hexdigest()
        saved_explanation = saved_explanations[word["front"]]
        has_back = bool(
            model is not None
            and grounding is not None
            and saved_explanation["has_back"]
            and saved_explanation["prompt_hash"] == prompt_hash
            and saved_explanation["model"] == model.strip()
            and saved_explanation["grounding"] == int(grounding)
        )
        card["has_back"] = has_back
        if has_back:
            card["back"] = saved_explanation["back"]
            card["sources"] = (
                json.loads(saved_explanation["sources"])
                if saved_explanation["sources"]
                else []
            )
        if "tags" in word:
            card["tags"] = word["tags"]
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
            "prompt": prompt_template,
        },
        "cards": cards,
    }
