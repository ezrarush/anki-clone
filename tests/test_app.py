import unittest

from app import app


class FlaskTemplateTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def assert_asset_is_served(self, path):
        with self.client.get(path) as response:
            self.assertEqual(response.status_code, 200)

    def test_flashcard_page_renders_template_and_static_assets(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('data-decks-url="/api/decks"', html)
        self.assertIn('/static/css/anki_clone.css', html)
        self.assertIn('/static/js/anki_clone.js', html)
        self.assert_asset_is_served('/static/css/anki_clone.css')
        self.assert_asset_is_served('/static/js/anki_clone.js')

    def test_settings_page_renders_template_and_static_assets(self):
        response = self.client.get('/settings')

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('/static/css/settings.css', html)
        self.assertIn('/static/js/settings.js', html)
        self.assert_asset_is_served('/static/css/settings.css')
        self.assert_asset_is_served('/static/js/settings.js')


if __name__ == '__main__':
    unittest.main()
