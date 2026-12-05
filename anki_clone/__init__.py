import os
from pathlib import Path
from typing import Any

from flask import Flask

from .database import close_db, init_db


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.environ.get(
            "ANKI_CLONE_DATABASE",
            str(Path(__file__).resolve().parent.parent / "flashcards.db"),
        ),
    )
    if test_config is not None:
        app.config.update(test_config)

    from .routes import register_blueprints

    register_blueprints(app)
    app.teardown_appcontext(close_db)

    with app.app_context():
        init_db()

    return app
