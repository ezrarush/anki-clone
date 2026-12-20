from datetime import datetime, timezone
import json
import sqlite3
from typing import Any

from .. import repositories
from ..scheduler import (
    answer_card,
    due_counts,
    new_card_schedule,
    schedule_debug_info,
    select_next_card,
)
from .decks import has_legacy_tag
from .prompts import effective_prompt


class DeckNotFoundError(Exception):
    pass


class CardNotScheduledError(Exception):
    pass


def study_payload(
    connection: sqlite3.Connection,
    deck_id: int,
    now: int,
    debug: bool = False,
    include_legacy: bool = False,
) -> dict[str, Any] | None:
    deck = repositories.get_deck(connection, deck_id)
    if deck is None:
        return None

    words = [
        word for word in json.loads(deck["words"])
        if include_legacy or not has_legacy_tag(word)
    ]
    for word in words:
        repositories.insert_card_schedule(
            connection, deck_id, word["front"], new_card_schedule(now)
        )

    rows = repositories.get_card_schedules(connection, deck_id)
    schedule_by_front = {row["front"]: dict(row) for row in rows}
    cards = [
        {
            **schedule_by_front[word["front"]],
            "note": word.get("note", ""),
            **({"tags": word["tags"]} if "tags" in word else {}),
        }
        for word in words
    ]

    today = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    state = repositories.get_scheduler_state(connection, deck_id)
    if state is None:
        reps = 0
        repositories.insert_scheduler_state(connection, deck_id, today)
    elif state["day"] != today:
        reps = 0
        repositories.reset_scheduler_state(connection, deck_id, today)
    else:
        reps = state["reps"]

    selected = select_next_card(cards, now, reps)
    card = None
    if selected is not None:
        card = {"front": selected["front"], "note": selected["note"]}
        if "tags" in selected:
            card["tags"] = selected["tags"]
        if debug:
            card["scheduling"] = schedule_debug_info(selected, now)

    return {
        "deck": {
            "id": deck_id,
            "name": deck["name"],
            "prompt": effective_prompt(deck["prompt"]),
        },
        "card": card,
        "counts": due_counts(cards, now),
        "reps": reps,
    }


def answer_scheduled_card(
    connection: sqlite3.Connection,
    deck_id: int,
    front: str,
    ease: int,
    now: int,
    debug: bool = False,
    include_legacy: bool = False,
) -> dict[str, Any]:
    payload = study_payload(
        connection, deck_id, now, include_legacy=include_legacy
    )
    if payload is None:
        raise DeckNotFoundError
    if payload["card"] is None or payload["card"]["front"] != front:
        raise CardNotScheduledError

    row = repositories.get_card_schedule(connection, deck_id, front)
    if row is None:
        raise CardNotScheduledError

    updated = answer_card(dict(row), ease, now)
    repositories.update_card_schedule(connection, deck_id, front, updated)
    repositories.increment_scheduler_reps(connection, deck_id)
    next_payload = study_payload(
        connection,
        deck_id,
        now,
        debug=debug,
        include_legacy=include_legacy,
    )
    if next_payload is None:
        raise DeckNotFoundError
    return next_payload
