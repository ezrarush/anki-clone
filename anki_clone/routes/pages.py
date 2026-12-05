from flask import Blueprint, render_template


pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def index():
    return render_template("anki_clone.html")


@pages_bp.get("/settings")
def settings():
    return render_template("settings.html")
