from datetime import datetime, timezone
import re
import sqlite3

from flask import (
    Blueprint,
    abort,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)

from ..database import get_db, transaction
from ..services import decks, study
from ..services.prompts import DEFAULT_DECK_PROMPT, PROMPT_TOKEN


pages_bp = Blueprint("pages", __name__)

SUPPORTED_MODELS = (
    "gemma-4-26b-a4b-it",
    "gemma-4-31b-it",
    "gemini-2.5-flash",
)
DEFAULT_MODEL = SUPPORTED_MODELS[0]
_TEXT_LINE_SEPARATOR = re.compile(r"\t|\s-\s")


def _preferences() -> tuple[str, bool, bool]:
    model = request.cookies.get("anki_model", DEFAULT_MODEL)
    if model not in SUPPORTED_MODELS:
        model = DEFAULT_MODEL
    grounding = request.cookies.get("anki_grounding") == "true"
    debug = request.cookies.get("anki_debug") == "true"
    return model, grounding, debug


def _read_word_file() -> list[dict[str, str]]:
    uploaded_file = request.files.get("word_file")
    if uploaded_file is None or not uploaded_file.filename:
        return []
    if not uploaded_file.filename.casefold().endswith(".txt"):
        raise ValueError("Choose a plain text (.txt) file")
    try:
        text = uploaded_file.read().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("The selected file must use UTF-8 text encoding") from error

    words = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = _TEXT_LINE_SEPARATOR.split(line, maxsplit=1)
        words.append(
            {
                "front": parts[0].strip(),
                "note": parts[1].strip() if len(parts) > 1 else "",
            }
        )
    return words


def _render_deck_form(
    *,
    deck: dict | None,
    name: str | None = None,
    prompt: str | None = None,
    error: str | None = None,
    status: int = 200,
):
    return (
        render_template(
            "deck_form.html",
            deck=deck,
            name=deck["name"] if name is None and deck else name or "",
            prompt=(
                prompt
                if prompt is not None
                else deck["prompt"] if deck else DEFAULT_DECK_PROMPT
            ),
            prompt_token=PROMPT_TOKEN,
            error=error,
        ),
        status,
    )


def _boolean_option(name: str) -> bool:
    value = request.values.get(name, "false").casefold()
    if value in {"1", "true", "on"}:
        return True
    if value in {"0", "false", ""}:
        return False
    raise ValueError(f"{name} must be true or false")


@pages_bp.get("/")
def index():
    return render_template(
        "index.html",
        decks=decks.list_decks(get_db())["decks"],
    )


@pages_bp.route("/decks/new", methods=["GET", "POST"])
def new_deck():
    if request.method == "GET":
        return _render_deck_form(deck=None)

    name = request.form.get("name", "")
    prompt = request.form.get("prompt", "")
    try:
        words = _read_word_file()
        with transaction() as connection:
            result = decks.create_deck(
                connection,
                {"name": name, "words": words, "prompt": prompt},
            )
    except ValueError as error:
        return _render_deck_form(
            deck=None, name=name, prompt=prompt, error=str(error), status=400
        )
    except sqlite3.IntegrityError:
        return _render_deck_form(
            deck=None,
            name=name,
            prompt=prompt,
            error="A deck with that name already exists",
            status=409,
        )
    return redirect(url_for("pages.index", created="1"), code=303)


@pages_bp.route("/decks/<int:deck_id>/edit", methods=["GET", "POST"])
def edit_deck(deck_id: int):
    existing = decks.get_deck(get_db(), deck_id)
    if existing is None:
        abort(404)
    if request.method == "GET":
        return _render_deck_form(deck=existing)

    name = request.form.get("name", "")
    prompt = request.form.get("prompt", "")
    try:
        new_words = _read_word_file()
        with transaction() as connection:
            result = decks.update_deck(
                connection,
                deck_id,
                {
                    "name": name,
                    "prompt": prompt,
                    "words": [*existing["words"], *new_words],
                },
            )
    except ValueError as error:
        return _render_deck_form(
            deck=existing,
            name=name,
            prompt=prompt,
            error=str(error),
            status=400,
        )
    except sqlite3.IntegrityError:
        return _render_deck_form(
            deck=existing,
            name=name,
            prompt=prompt,
            error="A deck with that name already exists",
            status=409,
        )
    if result is None:
        abort(404)
    return redirect(url_for("pages.index", updated="1"), code=303)


@pages_bp.route("/decks/<int:deck_id>/study", methods=["GET", "POST"])
def study_deck(deck_id: int):
    try:
        include_legacy = _boolean_option("include_legacy")
        acronym_only = _boolean_option("acronym_only")
    except ValueError:
        abort(400)

    model, grounding_preference, debug = _preferences()
    grounding = grounding_preference and not model.startswith("gemma-")
    now = int(datetime.now(timezone.utc).timestamp())
    if request.method == "POST":
        front = request.form.get("front", "").strip()
        try:
            ease = int(request.form.get("ease", ""))
        except ValueError:
            abort(400)
        if not front or ease not in range(1, 5):
            abort(400)
        try:
            with transaction() as connection:
                study.answer_scheduled_card(
                    connection,
                    deck_id,
                    front,
                    ease,
                    now,
                    debug=debug,
                    include_legacy=include_legacy,
                    acronym_only=acronym_only,
                )
        except study.DeckNotFoundError:
            abort(404)
        except study.CardNotScheduledError:
            abort(409)
        return redirect(
            url_for(
                "pages.study_deck",
                deck_id=deck_id,
                include_legacy=str(include_legacy).lower(),
                acronym_only=str(acronym_only).lower(),
            ),
            code=303,
        )

    with transaction() as connection:
        payload = study.study_payload(
            connection,
            deck_id,
            now,
            debug=debug,
            include_legacy=include_legacy,
            acronym_only=acronym_only,
        )
    if payload is None:
        abort(404)
    return render_template(
        "study.html",
        payload=payload,
        card=payload["card"],
        debug=debug,
        model=model,
        grounding=grounding,
        prompt_token=PROMPT_TOKEN,
        include_legacy=include_legacy,
        acronym_only=acronym_only,
    )


@pages_bp.get("/decks/<int:deck_id>/browse")
def browse_deck(deck_id: int):
    model, grounding_preference, debug = _preferences()
    grounding = grounding_preference and not model.startswith("gemma-")
    now = int(datetime.now(timezone.utc).timestamp()) if debug else None
    result = decks.browse_deck(
        get_db(),
        deck_id,
        now,
        model=model,
        grounding=grounding,
    )
    if result is None:
        abort(404)
    card_value = request.args.get("card")
    try:
        card_index = int(card_value) if card_value is not None else 0
    except ValueError:
        abort(400)
    if not 0 <= card_index < len(result["cards"]):
        abort(404)
    return render_template(
        "browse.html",
        deck=result["deck"],
        cards=result["cards"],
        card=result["cards"][card_index],
        card_index=card_index,
        model=model,
        grounding=grounding,
        debug=debug,
        prompt_token=PROMPT_TOKEN,
    )


@pages_bp.route("/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST":
        model = request.form.get("model", "")
        if model not in SUPPORTED_MODELS:
            abort(400)
        grounding = request.form.get("grounding") == "true"
        debug = request.form.get("debug") == "true"
        storage_warning = request.form.get("storage_warning") == "true"
        response = make_response(
            redirect(
                url_for(
                    "pages.settings",
                    saved="1",
                    storage_warning="1" if storage_warning else None,
                ),
                code=303,
            )
        )
        cookie_options = {
            "max_age": 60 * 60 * 24 * 365,
            "httponly": True,
            "secure": request.is_secure,
            "samesite": "Lax",
        }
        response.set_cookie("anki_model", model, **cookie_options)
        response.set_cookie("anki_grounding", str(grounding).lower(), **cookie_options)
        response.set_cookie("anki_debug", str(debug).lower(), **cookie_options)
        return response

    model, grounding, debug = _preferences()
    return render_template(
        "settings.html",
        models=SUPPORTED_MODELS,
        model=model,
        grounding=grounding,
        debug=debug,
        saved=request.args.get("saved") == "1",
        storage_warning=request.args.get("storage_warning") == "1",
    )
