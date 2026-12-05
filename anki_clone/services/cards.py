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
