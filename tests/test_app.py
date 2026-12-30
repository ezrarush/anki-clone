import hashlib
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from anki_clone import create_app
from anki_clone.database import get_db
from anki_clone.services.prompts import DEFAULT_DECK_PROMPT


class FlaskApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database = Path(self.temp_dir.name) / "test.sqlite"
        self.app = create_app(
            {"TESTING": True, "DATABASE": str(database)}
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def assert_asset_is_served(self, path):
        with self.client.get(path) as response:
            self.assertEqual(response.status_code, 200)

    def create_deck(self, name="Biology", words=None, prompt=None):
        payload = {
            "name": name,
            "words": words or [{"front": "mitosis", "note": "cell division"}],
        }
        if prompt is not None:
            payload["prompt"] = prompt
        response = self.client.post(
            "/api/decks",
            json=payload,
        )
        self.assertEqual(response.status_code, 201)
        return response.get_json()

    def test_pages_render_server_side_views_and_static_assets(self):
        for page in ("/", "/settings", "/decks/new"):
            with self.subTest(page=page):
                response = self.client.get(page)
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn("/static/css/site.css", html)
                self.assertNotIn("anki_clone.js", html)
                self.assert_asset_is_served("/static/css/site.css")
                if page == "/":
                    self.assertIn('href="/decks/new"', html)
                    self.assertIn("No decks yet.", html)
                elif page == "/settings":
                    self.assertIn('method="post"', html)
                    self.assertIn("/static/js/settings.js", html)
                    self.assert_asset_is_served("/static/js/settings.js")
                else:
                    self.assertIn('enctype="multipart/form-data"', html)

    def test_deck_forms_create_and_update_using_post_redirect_get(self):
        prompt = "Define [INSERT TERM HERE] for this class."
        create_response = self.client.post(
            "/decks/new",
            data={
                "name": "Biology",
                "prompt": prompt,
                "word_file": (
                    BytesIO(b"mitosis\tcell division\nmeiosis - reduction division\n"),
                    "terms.txt",
                ),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(create_response.status_code, 303)
        self.assertEqual(create_response.headers["Location"], "/?created=1")
        deck_id = self.client.get("/api/decks").get_json()["decks"][0]["id"]

        edit_page = self.client.get(f"/decks/{deck_id}/edit")
        self.assertEqual(edit_page.status_code, 200)
        self.assertIn("This deck currently has 2 cards.", edit_page.get_data(as_text=True))

        updated_prompt = "Explain [INSERT TERM HERE] in one sentence."
        update_response = self.client.post(
            f"/decks/{deck_id}/edit",
            data={
                "name": "Cell Biology",
                "prompt": updated_prompt,
                "word_file": (BytesIO(b"DNA - genetic material\n"), "more.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(update_response.status_code, 303)
        self.assertEqual(
            update_response.headers["Location"], "/?updated=1"
        )
        updated = self.client.get(f"/api/decks/{deck_id}").get_json()
        self.assertEqual(updated["name"], "Cell Biology")
        self.assertEqual(updated["prompt"], updated_prompt)
        self.assertEqual(
            [word["front"] for word in updated["words"]],
            ["mitosis", "meiosis", "DNA"],
        )

    def test_study_and_browse_are_server_rendered_deck_pages(self):
        deck = self.create_deck(
            words=[
                {"front": "Retrieval-Augmented Generation (RAG)"},
                {"front": "Azure Active Directory (Azure AD) **LEGACY**"},
            ]
        )
        deck_id = deck["id"]
        front = deck["words"][0]["front"]
        prompt = DEFAULT_DECK_PROMPT.replace("[INSERT TERM HERE]", front)
        self.client.put(
            "/api/card",
            json={
                "front": front,
                "prompt": prompt,
                "model": "gemma-4-26b-a4b-it",
                "grounding": False,
                "back": "Retrieval-augmented generation.",
            },
        )

        browse = self.client.get(f"/decks/{deck_id}/browse?card=0")
        self.assertEqual(browse.status_code, 200)
        browse_html = browse.get_data(as_text=True)
        self.assertIn("Retrieval-augmented generation.", browse_html)
        self.assertIn("Back saved", browse_html)
        self.assertIn("Missing back", browse_html)
        self.assertIn("/static/js/browse.js", browse_html)

        study = self.client.get(f"/decks/{deck_id}/study?acronym_only=true")
        self.assertEqual(study.status_code, 200)
        self.assertIn("RAG", study.get_data(as_text=True))
        self.assertIn('method="post"', study.get_data(as_text=True))
        self.assertIn("/static/js/study.js", study.get_data(as_text=True))

        answer = self.client.post(
            f"/decks/{deck_id}/study?acronym_only=true",
            data={"front": front, "ease": "3"},
        )
        self.assertEqual(answer.status_code, 303)
        self.assertIn("acronym_only=true", answer.headers["Location"])

    def test_settings_form_persists_validated_page_preferences(self):
        deck = self.create_deck()
        response = self.client.post(
            "/settings",
            data={
                "model": "gemini-2.5-flash",
                "grounding": "true",
                "debug": "true",
            },
        )
        self.assertEqual(response.status_code, 303)

        settings = self.client.get("/settings").get_data(as_text=True)
        self.assertIn('<option value="gemini-2.5-flash" selected>', settings)
        self.assertIn('name="grounding" value="true" checked', settings)
        self.assertIn('name="debug" value="true" checked', settings)

        browse = self.client.get(f"/decks/{deck['id']}/browse")
        self.assertEqual(browse.status_code, 200)
        self.assertIn("Scheduling details", browse.get_data(as_text=True))

    def test_deck_prompt_requires_term_placeholder(self):
        response = self.client.post(
            "/api/decks",
            json={
                "name": "Invalid prompt",
                "words": [{"front": "RAG"}],
                "prompt": "Explain this term without a placeholder.",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("[INSERT TERM HERE]", response.get_json()["error"])

    def test_deck_export_download_includes_cards_and_saved_explanations(self):
        prompt = "Explain [INSERT TERM HERE] briefly."
        deck = self.create_deck(
            name="Export deck",
            words=[
                {"front": "RAG **AI**", "note": "Course term"},
                {"front": "No explanation"},
            ],
            prompt=prompt,
        )
        save_response = self.client.put(
            "/api/card",
            json={
                "front": "RAG",
                "prompt": prompt.replace("[INSERT TERM HERE]", "RAG")
                + "\n\nAdditional card note: Course term",
                "model": "test-model",
                "grounding": True,
                "back": "Retrieval-augmented generation.",
                "sources": [{"title": "Example", "uri": "https://example.test"}],
            },
        )
        self.assertEqual(save_response.status_code, 200)

        response = self.client.get(f"/api/decks/{deck['id']}/export")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/json")
        self.assertIn(
            'attachment; filename=Export_deck.json',
            response.headers["Content-Disposition"],
        )
        exported = response.get_json()
        self.assertEqual(exported["format"], "anki-clone-deck")
        self.assertEqual(exported["version"], 1)
        self.assertEqual(
            exported["deck"], {"name": "Export deck", "prompt": prompt}
        )
        self.assertEqual(
            exported["cards"],
            [
                {
                    "front": "RAG",
                    "note": "Course term",
                    "tags": ["AI"],
                    "explanation": {
                        "back": "Retrieval-augmented generation.",
                        "sources": [
                            {
                                "title": "Example",
                                "uri": "https://example.test",
                            }
                        ],
                        "prompt_hash": hashlib.sha256(
                            (
                                prompt.replace("[INSERT TERM HERE]", "RAG")
                                + "\n\nAdditional card note: Course term"
                            ).encode("utf-8")
                        ).hexdigest(),
                        "model": "test-model",
                        "grounding": True,
                    },
                },
                {
                    "front": "No explanation",
                    "note": "",
                    "tags": [],
                    "explanation": None,
                },
            ],
        )
        self.assertEqual(
            self.client.get("/api/decks/999/export").status_code, 404
        )

    def test_card_stores_only_the_latest_explanation_for_its_context(self):
        context = {
            "front": "RAG",
            "prompt": "Explain [INSERT TERM HERE] for AI-500.",
            "model": "gemma-4-26b-a4b-it",
            "grounding": False,
        }

        self.assertEqual(
            self.client.post("/api/card", json=[]).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/card", json=context).get_json(),
            {"found": False},
        )
        self.assertEqual(
            self.client.put(
                "/api/card",
                json={**context, "back": "Retrieval-augmented generation", "sources": []},
            ).get_json(),
            {"status": "saved"},
        )
        self.assertEqual(
            self.client.post("/api/card", json=context).get_json(),
            {
                "found": True,
                "back": "Retrieval-augmented generation",
                "sources": [],
            },
        )
        for changed_context in (
            {**context, "prompt": "Explain [INSERT TERM HERE] simply."},
            {**context, "model": "gemini-2.5-flash"},
            {**context, "grounding": True},
        ):
            with self.subTest(context=changed_context):
                self.assertEqual(
                    self.client.post("/api/card", json=changed_context).get_json(),
                    {"found": False},
                )

        latest_context = {**context, "model": "gemini-2.5-flash"}
        self.assertEqual(
            self.client.put(
                "/api/card",
                json={**latest_context, "back": "Latest explanation"},
            ).get_json(),
            {"status": "saved"},
        )
        self.assertEqual(
            self.client.post("/api/card", json=latest_context).get_json(),
            {"found": True, "back": "Latest explanation", "sources": []},
        )
        self.assertEqual(
            self.client.post("/api/card", json=context).get_json(),
            {"found": False},
        )

        with self.app.app_context():
            connection = get_db()
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM cards").fetchone()[0],
                1,
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE name = 'ai_card_cache'"
                ).fetchone()
            )

    def test_deck_crud_preserves_existing_words_and_debug_browse(self):
        custom_prompt = "Define [INSERT TERM HERE] accurately for my course."
        deck = self.create_deck(prompt=custom_prompt)
        deck_id = deck["id"]

        duplicate = self.client.post(
            "/api/decks",
            json={"name": "biology", "words": [{"front": "other"}]},
        )
        self.assertEqual(duplicate.status_code, 409)

        response = self.client.put(
            f"/api/decks/{deck_id}",
            json={
                "name": "Cell Biology",
                "words": [
                    {"front": "MITOSIS", "note": "replacement is ignored"},
                    {"front": "meiosis", "note": "reduction division"},
                ],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["added_count"], 1)
        self.assertEqual(response.get_json()["word_count"], 2)

        deck_response = self.client.get(f"/api/decks/{deck_id}")
        self.assertEqual(deck_response.get_json()["name"], "Cell Biology")
        self.assertEqual(deck_response.get_json()["prompt"], custom_prompt)
        self.assertEqual(
            deck_response.get_json()["words"][0],
            {"front": "mitosis", "note": "cell division"},
        )

        browse = self.client.get(f"/api/decks/{deck_id}/browse?debug=1")
        self.assertEqual(browse.status_code, 200)
        self.assertEqual(len(browse.get_json()["cards"]), 2)
        self.assertEqual(browse.get_json()["deck"]["prompt"], custom_prompt)
        self.assertEqual(
            browse.get_json()["cards"][0]["scheduling"]["created_at"],
            "Not initialized",
        )

    def test_browse_marks_cards_without_saved_backs(self):
        prompt = "Explain [INSERT TERM HERE]."
        deck = self.create_deck(
            words=[{"front": "Saved back"}, {"front": "Missing back"}],
            prompt=prompt,
        )
        saved = self.client.put(
            "/api/card",
            json={
                "front": "Saved back",
                "prompt": prompt.replace("[INSERT TERM HERE]", "Saved back"),
                "model": "test-model",
                "grounding": False,
                "back": "A saved explanation.",
            },
        )
        self.assertEqual(saved.status_code, 200)

        browse_url = f"/api/decks/{deck['id']}/browse"
        response = self.client.get(
            f"{browse_url}?model=test-model&grounding=false"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                (card["front"], card["has_back"])
                for card in response.get_json()["cards"]
            ],
            [("Saved back", True), ("Missing back", False)],
        )
        saved_card = response.get_json()["cards"][0]
        self.assertEqual(saved_card["back"], "A saved explanation.")
        self.assertEqual(saved_card["sources"], [])
        stale_context = self.client.get(
            f"{browse_url}?model=other-model&grounding=false"
        )
        stale_card = stale_context.get_json()["cards"][0]
        self.assertFalse(stale_card["has_back"])
        self.assertNotIn("back", stale_card)

    def test_asterisk_tags_display_and_legacy_study_filter(self):
        deck = self.create_deck(
            name="Directory terms",
            words=[
                {"front": "Active Directory"},
                {"front": "Azure Active Directory (Azure AD) **LEGACY**"},
                {"front": "Cortana **LEGACY** **REPLACED:Copilot**"},
            ],
        )
        deck_id = deck["id"]
        legacy_word = deck["words"][1]
        self.assertEqual(
            legacy_word,
            {
                "front": "Azure Active Directory (Azure AD)",
                "note": "",
                "tags": ["LEGACY"],
            },
        )

        deck_list = self.client.get("/api/decks").get_json()["decks"]
        self.assertEqual(deck_list[0]["legacy_count"], 2)

        browsed = self.client.get(f"/api/decks/{deck_id}/browse").get_json()
        self.assertEqual(
            browsed["cards"][1],
            {
                "front": "Azure Active Directory (Azure AD)",
                "has_back": False,
                "note": "",
                "tags": ["LEGACY"],
            },
        )

        default_study = self.client.get(f"/api/decks/{deck_id}/study").get_json()
        self.assertEqual(default_study["counts"]["remaining"], 1)
        self.assertEqual(default_study["card"]["front"], "Active Directory")

        included_study = self.client.get(
            f"/api/decks/{deck_id}/study?include_legacy=true"
        ).get_json()
        self.assertEqual(included_study["counts"]["remaining"], 3)
        self.assertEqual(
            included_study["card"]["tags"],
            ["LEGACY", "REPLACED:Copilot"],
        )

        next_card = self.client.post(
            f"/api/decks/{deck_id}/study?include_legacy=true",
            json={"front": included_study["card"]["front"], "ease": 3},
        ).get_json()
        self.assertEqual(
            next_card["card"]["front"],
            "Azure Active Directory (Azure AD)",
        )

        invalid_option = self.client.get(
            f"/api/decks/{deck_id}/study?include_legacy=sometimes"
        )
        self.assertEqual(invalid_option.status_code, 400)

    def test_study_round_trip_and_scheduling_validation(self):
        deck = self.create_deck()
        deck_id = deck["id"]
        study_url = f"/api/decks/{deck_id}/study"

        initial = self.client.get(study_url + "?debug=1").get_json()
        self.assertEqual(initial["card"]["front"], "mitosis")
        self.assertEqual(initial["deck"]["prompt"], DEFAULT_DECK_PROMPT)
        self.assertIn("scheduling", initial["card"])

        invalid_ease = self.client.post(
            study_url, json={"front": "mitosis", "ease": 5}
        )
        self.assertEqual(invalid_ease.status_code, 400)

        wrong_card = self.client.post(
            study_url, json={"front": "meiosis", "ease": 3}
        )
        self.assertEqual(wrong_card.status_code, 409)

        answer = self.client.post(
            study_url + "?debug=1",
            json={"front": "mitosis", "ease": 3},
        )
        self.assertEqual(answer.status_code, 200)
        payload = answer.get_json()
        self.assertEqual(payload["reps"], 1)

    def test_acronym_only_study_preserves_scheduling_front(self):
        deck = self.create_deck(
            words=[{"front": "Retrieval-Augmented Generation (RAG)"}]
        )
        study_url = f"/api/decks/{deck['id']}/study"

        normal = self.client.get(study_url).get_json()
        self.assertEqual(
            normal["card"]["front"], "Retrieval-Augmented Generation (RAG)"
        )

        acronym = self.client.get(study_url + "?acronym_only=true").get_json()
        self.assertEqual(acronym["card"]["front"], "RAG")
        self.assertEqual(
            acronym["card"]["schedule_front"],
            "Retrieval-Augmented Generation (RAG)",
        )

        answer = self.client.post(
            study_url + "?acronym_only=true",
            json={"front": acronym["card"]["schedule_front"], "ease": 3},
        )
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.get_json()["reps"], 1)

        invalid_option = self.client.get(study_url + "?acronym_only=sometimes")
        self.assertEqual(invalid_option.status_code, 400)

    def test_acronym_only_study_filters_cards_and_combines_with_legacy(self):
        deck = self.create_deck(
            words=[
                {"front": "Retrieval-Augmented Generation (RAG)"},
                {"front": "Azure Active Directory (Azure AD) **LEGACY**"},
                {"front": "ordinary term"},
                {"front": "Cortana **LEGACY**"},
            ]
        )
        study_url = f"/api/decks/{deck['id']}/study"

        acronym_only = self.client.get(
            study_url + "?acronym_only=true"
        ).get_json()
        self.assertEqual(acronym_only["counts"]["remaining"], 1)
        self.assertEqual(acronym_only["card"]["front"], "RAG")

        with_legacy = self.client.get(
            study_url + "?acronym_only=true&include_legacy=true"
        ).get_json()
        self.assertEqual(with_legacy["counts"]["remaining"], 2)
        self.assertIn(with_legacy["card"]["front"], {"RAG", "Azure AD"})

    def test_database_setting_is_isolated_per_factory(self):
        first = self.create_deck(name="First")
        second_app = create_app(
            {
                "TESTING": True,
                "DATABASE": str(Path(self.temp_dir.name) / "other.sqlite"),
            }
        )

        with second_app.test_client() as client:
            decks = client.get("/api/decks").get_json()["decks"]

        self.assertEqual(decks, [])
        self.assertEqual(first["name"], "First")

    def test_database_normalizes_cards_and_cascades_deletion(self):
        deck = self.create_deck(
            words=[
                {"front": "RAG **LEGACY**", "note": "AI term"},
                {"front": "rag **ACTIVE**"},
            ]
        )
        deck_id = deck["id"]
        self.assertEqual(
            deck["words"],
            [{"front": "RAG", "note": "AI term", "tags": ["LEGACY", "ACTIVE"]}],
        )
        self.client.get(f"/api/decks/{deck_id}/study?include_legacy=true")

        with self.app.app_context():
            connection = get_db()
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone()[0], 2
            )
            deck_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(decks)")
            }
            self.assertNotIn("words", deck_columns)
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM deck_cards").fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM card_tags").fetchone()[0],
                2,
            )
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM card_schedule").fetchone()[0],
                1,
            )

            connection.execute("DELETE FROM decks WHERE id = ?", (deck_id,))
            connection.commit()

            for table in ("deck_cards", "card_tags", "card_schedule", "deck_scheduler_state"):
                with self.subTest(table=table):
                    self.assertEqual(
                        connection.execute(
                            f"SELECT COUNT(*) FROM {table}"
                        ).fetchone()[0],
                        0,
                    )

    def test_legacy_database_requires_explicit_reset(self):
        database = Path(self.temp_dir.name) / "legacy.sqlite"
        connection = sqlite3.connect(database)
        try:
            connection.execute(
                """
                    CREATE TABLE decks (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                        words TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """
            )
            connection.execute(
                "INSERT INTO decks (name, words) VALUES (?, ?)",
                ("Legacy deck", json.dumps([{"front": "RAG", "note": ""}])),
            )
            connection.commit()
        finally:
            connection.close()

        with self.assertRaisesRegex(RuntimeError, "migrations are not supported"):
            create_app({"TESTING": True, "DATABASE": str(database)})


if __name__ == "__main__":
    unittest.main()
