# Anki Clone

This Flask app stores decks, cards, tags, and per-card spaced-repetition state
in SQLite. Open the app, start a deck, reveal a card, then choose Again, Hard,
Good, or Easy. Ratings are saved immediately, so due dates and learning
progress survive restarts.

The Flask package separates HTTP routes, application services, SQLite
repositories, and the scheduler. Jinja templates and browser assets live inside
the package under `anki_clone/templates/` and `anki_clone/static/`.

Each deck stores its own AI explanation prompt. The deck editor starts with an
AI-500-focused prompt and requires the `[INSERT TERM HERE]` token, which is
replaced with the current card front before an explanation is requested.
The database stores only the latest AI explanation for each card front;
generating an explanation with a different prompt, model, or grounding setting
replaces the prior one rather than keeping a history.

Uploaded term lists can mark tags with double asterisks, such as
`Azure Active Directory (Azure AD) **LEGACY**`. Tags are stored with the card
and shown as badges on its front. LEGACY cards are excluded from study sessions
by default; enable **Include LEGACY** for a deck before selecting **Start** to
include them.

Use **Export JSON** on a deck to download its prompt, cards, notes, tags, and
any saved explanation with its sources and generation settings. The export
includes a format version for future compatibility.

Enable **Show scheduling debug information while studying** on the Settings
page to inspect a card's queue, due time, interval, ease factor, learning-step
progress, repetitions, and lapses.

Use **Browse** on a deck to move through its cards without recording ratings or
changing their schedules. When scheduling debug is enabled, browsing also shows
the saved schedule state (or marks a new card as not yet initialized).

The scheduler is adapted from `ScheduleFlashcardUseCase.kt`. Since the Kotlin
reference imports configuration classes that are not included in this project,
the Python scheduler uses these defaults:

- New-card steps: 1 and 10 minutes; graduating intervals: 1 and 4 days.
- Lapse step: 10 minutes; minimum lapse interval: 1 day.
- Review hard factor: 1.2; easy factor: 1.3; starting ease factor: 2500.
- UTC midnight day boundary, 20-minute learning-ahead window, and 50-card
  queue batches.

Learning and relearning cards are prioritized, followed by distributed new
cards, reviews, day-learning cards, remaining new cards, and cards in the
learning-ahead window. Card schedules are stored per deck, so identical fronts
in different decks can be studied independently.

Run the app with Flask's CLI using
`uv run flask --app anki_clone:create_app run --debug`. The app creates a fresh,
versioned schema in `flashcards.db` by default; set `ANKI_CLONE_DATABASE` to
select another database file. Schema migrations are intentionally unsupported:
remove an existing database file to start fresh after a schema change. Flask's
development server is for local development only. Run tests with
`uv run python -m unittest discover -s tests`.