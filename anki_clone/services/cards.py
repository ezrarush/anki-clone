import hashlib
import json
import sqlite3
from typing import Any

from .. import repositories


def get_card(connection: sqlite3.Connection, front: str) -> dict[str, Any]:
    row = repositories.get_card(connection, front)
    if row is None:
        return {"found": False}
    return {
        "found": True,
        "back": row["back"],
        "sources": json.loads(row["sources"]) if row["sources"] else [],
    }


def save_card(connection: sqlite3.Connection, data: Any) -> dict[str, str]:
    if not isinstance(data, dict):
        raise ValueError("JSON body required")

    front = data.get("front")
    back = data.get("back", "")
    if not isinstance(front, str) or not front.strip() or not isinstance(back, str):
        raise ValueError("front and back are required")

    sources = json.dumps(data.get("sources", []))
    repositories.save_card(connection, front.strip(), back, sources)
    return {"status": "saved"}


def _cache_parameters(
    data: Any,
) -> tuple[str, str, str, bool]:
    if not isinstance(data, dict):
        raise ValueError("JSON object required")

    front = data.get("front")
    prompt = data.get("prompt")
    model = data.get("model")
    grounding = data.get("grounding")
    if not isinstance(front, str) or not front.strip():
        raise ValueError("Card front is required")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt text is required")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Model is required")
    if not isinstance(grounding, bool):
        raise ValueError("Grounding must be a boolean")

    prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    return front.strip(), prompt_hash, model.strip(), grounding


def get_cached_explanation(
    connection: sqlite3.Connection, data: Any
) -> dict[str, Any]:
    front, prompt_hash, model, grounding = _cache_parameters(data)
    row = repositories.get_cached_explanation(
        connection, front, prompt_hash, model, grounding
    )
    if row is None:
        return {"found": False}
    return {
        "found": True,
        "back": row["back"],
        "sources": json.loads(row["sources"]) if row["sources"] else [],
    }


def save_cached_explanation(
    connection: sqlite3.Connection, data: Any
) -> dict[str, str]:
    front, prompt_hash, model, grounding = _cache_parameters(data)
    back = data.get("back")
    sources = data.get("sources", [])
    if not isinstance(back, str):
        raise ValueError("Explanation text is required")
    if not isinstance(sources, list):
        raise ValueError("Sources must be a list")

    repositories.save_cached_explanation(
        connection,
        front,
        prompt_hash,
        model,
        grounding,
        back,
        json.dumps(sources),
    )
    return {"status": "saved"}
