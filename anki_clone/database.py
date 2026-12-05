from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from typing import Generator

from flask import current_app, g


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(current_app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


def close_db(exception: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        try:
            if exception is not None:
                connection.rollback()
        finally:
            connection.close()


@contextmanager
def transaction() -> Generator[sqlite3.Connection, None, None]:
    connection = get_db()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def init_db() -> None:
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(current_app.config["DATABASE"])) as connection:
        connection.executescript(schema)
        deck_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(decks)")
        }
        if "prompt" not in deck_columns:
            connection.execute(
                "ALTER TABLE decks ADD COLUMN prompt TEXT NOT NULL DEFAULT ''"
            )
            connection.commit()
