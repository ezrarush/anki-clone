from flask import Blueprint, render_template

from ..services.prompts import DEFAULT_DECK_PROMPT, PROMPT_TOKEN


pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def index():
    return render_template(
        "anki_clone.html",
        default_prompt=DEFAULT_DECK_PROMPT,
        prompt_token=PROMPT_TOKEN,
    )


@pages_bp.get("/settings")
def settings():
    return render_template("settings.html")
