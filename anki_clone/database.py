from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from typing import Generator

from flask import current_app, g

SCHEMA_VERSION = 1


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(current_app.config["DATABASE"], timeout=10)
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
    database_path = Path(current_app.config["DATABASE"])
    if str(database_path) != ":memory:":
        database_path.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(database_path, timeout=10)) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version != 0:
            raise RuntimeError(
                f"Unsupported database schema version {version}; "
                "database migrations are not supported."
            )

        existing_tables = connection.execute(
            """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                LIMIT 1
            """
        ).fetchone()
        if existing_tables is not None:
            raise RuntimeError(
                "An unversioned database already exists; database migrations "
                "are not supported. Remove the database file to start fresh."
            )

        try:
            connection.executescript(schema)
        except Exception:
            connection.rollback()
            raise
