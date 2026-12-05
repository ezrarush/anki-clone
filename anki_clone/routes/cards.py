from flask import Blueprint, jsonify, request

from ..database import get_db, transaction
from ..services import cards


cards_bp = Blueprint("cards", __name__)


@cards_bp.get("/api/card")
def get_card():
    front = request.args.get("front", "").strip()
    return jsonify(cards.get_card(get_db(), front))


@cards_bp.post("/api/card")
def save_card():
    try:
        with transaction() as connection:
            result = cards.save_card(
                connection, request.get_json(silent=True)
            )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result)


@cards_bp.post("/api/card-cache")
def lookup_card_cache():
    try:
        result = cards.get_cached_explanation(
            get_db(), request.get_json(silent=True)
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result)


@cards_bp.put("/api/card-cache")
def save_card_cache():
    try:
        with transaction() as connection:
            result = cards.save_cached_explanation(
                connection, request.get_json(silent=True)
            )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result)
