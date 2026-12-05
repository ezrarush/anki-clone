from pathlib import Path
import tempfile
import unittest

from anki_clone import create_app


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

    def create_deck(self, name="Biology", words=None):
        response = self.client.post(
            "/api/decks",
            json={
                "name": name,
                "words": words or [{"front": "mitosis", "note": "cell division"}],
            },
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

    def test_deck_crud_preserves_existing_words_and_debug_browse(self):
        deck = self.create_deck()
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
        self.assertEqual(
            deck_response.get_json()["words"][0],
            {"front": "mitosis", "note": "cell division"},
        )

        browse = self.client.get(f"/api/decks/{deck_id}/browse?debug=1")
        self.assertEqual(browse.status_code, 200)
        self.assertEqual(len(browse.get_json()["cards"]), 2)
        self.assertEqual(
            browse.get_json()["cards"][0]["scheduling"]["created_at"],
            "Not initialized",
        )

    def test_study_round_trip_and_scheduling_validation(self):
        deck = self.create_deck()
        deck_id = deck["id"]
        study_url = f"/api/decks/{deck_id}/study"

        initial = self.client.get(study_url + "?debug=1").get_json()
        self.assertEqual(initial["card"]["front"], "mitosis")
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


if __name__ == "__main__":
    unittest.main()
