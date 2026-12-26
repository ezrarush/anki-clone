from flask import Blueprint, jsonify, request

from ..database import get_db, transaction
from ..services import cards


cards_bp = Blueprint("cards", __name__)


@cards_bp.post("/api/card")
def lookup_card():
    try:
        result = cards.get_card(get_db(), request.get_json(silent=True))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result)


@cards_bp.put("/api/card")
def save_card():
    try:
        with transaction() as connection:
            result = cards.save_card(
                connection, request.get_json(silent=True)
            )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result)
