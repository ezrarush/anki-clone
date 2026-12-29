from datetime import datetime, timezone
import io
import json
import sqlite3

from flask import Blueprint, jsonify, request, send_file
from werkzeug.utils import secure_filename

from ..database import get_db, transaction
from ..services import decks, study


decks_bp = Blueprint("decks", __name__)


def _include_legacy_parameter() -> bool:
    value = request.args.get("include_legacy", "false").casefold()
    if value in {"1", "true"}:
        return True
    if value in {"0", "false"}:
        return False
    raise ValueError("include_legacy must be true or false")


def _acronym_only_parameter() -> bool:
    value = request.args.get("acronym_only", "false").casefold()
    if value in {"1", "true"}:
        return True
    if value in {"0", "false"}:
        return False
    raise ValueError("acronym_only must be true or false")


@decks_bp.get("/api/decks")
def list_decks():
    return jsonify(decks.list_decks(get_db()))


@decks_bp.post("/api/decks")
def create_deck():
    try:
        with transaction() as connection:
            result = decks.create_deck(
                connection, request.get_json(silent=True)
            )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"error": "A deck with that name already exists"}), 409
    return jsonify(result), 201


@decks_bp.get("/api/decks/<int:deck_id>")
def get_deck(deck_id: int):
    deck = decks.get_deck(get_db(), deck_id)
    if deck is None:
        return jsonify({"error": "Deck not found"}), 404
    return jsonify(deck)


@decks_bp.get("/api/decks/<int:deck_id>/export")
def export_deck(deck_id: int):
    deck_export = decks.export_deck(get_db(), deck_id)
    if deck_export is None:
        return jsonify({"error": "Deck not found"}), 404

    deck_name = deck_export["deck"]["name"]
    filename = secure_filename(deck_name) or f"deck-{deck_id}"
    payload = json.dumps(
        deck_export,
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    response = send_file(
        io.BytesIO(payload),
        mimetype="application/json",
        as_attachment=True,
        download_name=f"{filename}.json",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@decks_bp.put("/api/decks/<int:deck_id>")
def update_deck(deck_id: int):
    try:
        with transaction() as connection:
            result = decks.update_deck(
                connection, deck_id, request.get_json(silent=True)
            )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"error": "A deck with that name already exists"}), 409
    if result is None:
        return jsonify({"error": "Deck not found"}), 404
    return jsonify(result)


@decks_bp.get("/api/decks/<int:deck_id>/browse")
def browse_deck(deck_id: int):
    debug = request.args.get("debug") == "1"
    model = request.args.get("model")
    grounding_value = request.args.get("grounding")
    grounding = None
    if model is not None or grounding_value is not None:
        if not model or grounding_value not in {"true", "false"}:
            return (
                jsonify({"error": "model and grounding must be provided together"}),
                400,
            )
        model = model.strip()
        if not model:
            return jsonify({"error": "model must not be empty"}), 400
        grounding = grounding_value == "true"
    now = int(datetime.now(timezone.utc).timestamp()) if debug else None
    result = decks.browse_deck(
        get_db(), deck_id, now, model=model, grounding=grounding
    )
    if result is None:
        return jsonify({"error": "Deck not found"}), 404
    return jsonify(result)


@decks_bp.get("/api/decks/<int:deck_id>/study")
def get_study_card(deck_id: int):
    try:
        include_legacy = _include_legacy_parameter()
        acronym_only = _acronym_only_parameter()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    now = int(datetime.now(timezone.utc).timestamp())
    with transaction() as connection:
        payload = study.study_payload(
            connection,
            deck_id,
            now,
            debug=request.args.get("debug") == "1",
            include_legacy=include_legacy,
            acronym_only=acronym_only,
        )
    if payload is None:
        return jsonify({"error": "Deck not found"}), 404
    return jsonify(payload)


@decks_bp.post("/api/decks/<int:deck_id>/study")
def answer_study_card(deck_id: int):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400
    front = data.get("front")
    ease = data.get("ease")
    if not isinstance(front, str) or not front.strip():
        return jsonify({"error": "Card front is required"}), 400
    if type(ease) is not int or ease not in range(1, 5):
        return jsonify({"error": "Ease must be an integer from 1 to 4"}), 400
    try:
        include_legacy = _include_legacy_parameter()
        acronym_only = _acronym_only_parameter()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    now = int(datetime.now(timezone.utc).timestamp())
    try:
        with transaction() as connection:
            payload = study.answer_scheduled_card(
                connection,
                deck_id,
                front.strip(),
                ease,
                now,
                debug=request.args.get("debug") == "1",
                include_legacy=include_legacy,
                acronym_only=acronym_only,
            )
    except study.DeckNotFoundError:
        return jsonify({"error": "Deck not found"}), 404
    except study.CardNotScheduledError:
        return jsonify({"error": "That card is not currently scheduled"}), 409
    return jsonify(payload)
