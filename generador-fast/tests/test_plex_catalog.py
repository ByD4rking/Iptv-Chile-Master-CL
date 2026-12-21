import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "plex_catalog.py"
SPEC = importlib.util.spec_from_file_location("fast_plex_catalog", MODULE_PATH)
plex = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(plex)


class PlexCatalogTests(unittest.TestCase):
    def test_normalizes_official_catalog_without_fabricating_playback_url(self):
        catalog = {"channel": [{
            "id": "channel-123",
            "countries": ["GB", "US"],
            "genre": ["News", "Documentary"],
            "titles": [{"country": "US", "title": "World News"}],
            "images": [{"type": "clearLogo", "url": "https://cdn.example/logo.png"}],
            "url": "https://watch.plex.tv/live-tv/channel/world-news"
        }], "metadata": []}
        result = plex.normalize_catalog(catalog)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "World News")
        self.assertEqual(result[0]["countries"], ["GB", "US"])
        self.assertEqual(result[0]["logo"], "https://cdn.example/logo.png")
        self.assertEqual(result[0]["playback_url"], "")
        self.assertEqual(result[0]["playback_status"], "not_exposed_by_catalog")

    def test_filters_by_country_and_uses_localized_title(self):
        catalog = {"channel": [
            {"id": "cl-1", "countries": ["CL", "US"],
             "titles": [{"country": "US", "title": "News US"},
                        {"country": "CL", "title": "Noticias CL"}]},
            {"id": "us-1", "countries": ["US"],
             "titles": [{"country": "US", "title": "Only US"}]}
        ]}
        result = plex.normalize_catalog(catalog, country="cl")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["provider_channel_id"], "cl-1")
        self.assertEqual(result[0]["name"], "Noticias CL")

    def test_rejects_invalid_country_code(self):
        with self.assertRaises(ValueError):
            plex.normalize_catalog({"channel": []}, country="CHILE")

    def test_rejects_invalid_schema(self):
        with self.assertRaises(ValueError):
            plex.normalize_catalog({"channels": []})

    def test_deduplicates_channel_ids_and_rejects_http_logo(self):
        item = {"id": "x", "countries": ["US"], "titles": [{"title": "X"}],
                "images": [{"type": "clearLogo", "url": "http://bad/logo.png"}]}
        result = plex.normalize_catalog({"channel": [item, item]})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["logo"], "")


if __name__ == "__main__":
    unittest.main()
