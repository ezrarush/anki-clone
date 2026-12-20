import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from anki_clone import create_app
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

    def test_pages_render_templates_and_static_assets(self):
        for page, stylesheet, script in (
            ("/", "/static/css/anki_clone.css", "/static/js/anki_clone.js"),
            ("/settings", "/static/css/settings.css", "/static/js/settings.js"),
        ):
            with self.subTest(page=page):
                response = self.client.get(page)
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn(stylesheet, html)
                self.assertIn(script, html)
                if page == "/":
                    self.assertIn('data-decks-url="/api/decks"', html)
                    self.assertIn('data-settings-url="/settings"', html)
                    self.assertIn('data-card-cache-url="/api/card-cache"', html)
                    self.assertIn("[INSERT TERM HERE]", html)
                self.assert_asset_is_served(stylesheet)
                self.assert_asset_is_served(script)

    def test_card_cache_round_trip_and_validation(self):
        self.assertEqual(
            self.client.get("/api/card?front=mitosis").get_json(),
            {"found": False},
        )
        self.assertEqual(self.client.post("/api/card", json=[]).status_code, 400)

        response = self.client.post(
            "/api/card",
            json={
                "front": "mitosis",
                "back": "Cell division",
                "sources": [{"title": "Source", "uri": "https://example.test"}],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "saved"})
        self.assertEqual(
            self.client.get("/api/card?front=mitosis").get_json(),
            {
                "found": True,
                "back": "Cell division",
                "sources": [{"title": "Source", "uri": "https://example.test"}],
            },
        )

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

    def test_explanation_cache_is_scoped_to_prompt_model_and_grounding(self):
        context = {
            "front": "RAG",
            "prompt": "Explain [INSERT TERM HERE] for AI-500.",
            "model": "gemma-4-26b-a4b-it",
            "grounding": False,
        }
        lookup_url = "/api/card-cache"

        self.assertEqual(
            self.client.post(lookup_url, json=context).get_json(),
            {"found": False},
        )
        self.assertEqual(
            self.client.put(
                lookup_url,
                json={**context, "back": "Retrieval-augmented generation", "sources": []},
            ).get_json(),
            {"status": "saved"},
        )
        self.assertEqual(
            self.client.post(lookup_url, json=context).get_json(),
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
                    self.client.post(lookup_url, json=changed_context).get_json(),
                    {"found": False},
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
        self.assertEqual(payload["card"]["front"], "mitosis")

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

    def test_legacy_database_migrates_without_losing_decks(self):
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

        legacy_app = create_app(
            {"TESTING": True, "DATABASE": str(database)}
        )
        with legacy_app.test_client() as client:
            deck = client.get("/api/decks/1").get_json()

        self.assertEqual(deck["name"], "Legacy deck")
        self.assertEqual(deck["words"][0]["front"], "RAG")
        self.assertEqual(deck["prompt"], DEFAULT_DECK_PROMPT)


if __name__ == "__main__":
    unittest.main()
