from flask import Flask

from .cards import cards_bp
from .decks import decks_bp
from .pages import pages_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(pages_bp)
    app.register_blueprint(cards_bp)
    app.register_blueprint(decks_bp)
