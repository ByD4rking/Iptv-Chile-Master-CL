import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src" / "import_alplox.py"
SPEC = importlib.util.spec_from_file_location("fast_import_alplox", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class AlploxImportTests(unittest.TestCase):
    def test_maps_only_hls_as_unverified_candidates(self):
        payload = {
            "country": "cl",
            "channels": [{
                "id": "canal-demo",
                "name": "Canal Demo",
                "logo": "https://cdn.example/logo.png",
                "website": "https://canal.example/",
                "category": "general",
                "signals": [
                    {"type": "m3u8", "url": "https://cdn.example/live.m3u8"},
                    {"type": "iframe", "url": "https://player.example/embed"},
                    {"type": "m3u8", "url": "https://cdn.example/live.m3u8?token=temporary"},
                ],
            }],
        }
        document = MODULE.to_import_document(payload)
        self.assertEqual(document["provider"], "alplox_json_teles")
        self.assertEqual(len(document["channels"][0]["playback_sources"]), 2)
        for source in document["channels"][0]["playback_sources"]:
            self.assertEqual(source["status"], "candidate")
            self.assertEqual(source["authorization"], "unknown")

        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "catalog.json"
            count = MODULE.catalog_db.import_document(document, database)
            self.assertEqual(count, 1)
            record = json.loads(database.read_text(encoding="utf-8"))["records"][0]
            self.assertEqual(record["countries"], ["CL"])
            self.assertEqual(len(record["playback_sources"]), 1)
            self.assertEqual(record["playback_sources"][0]["url"], "https://cdn.example/live.m3u8")
            self.assertEqual(record["playback_sources"][0]["status"], "candidate")
            self.assertEqual(record["playback_sources"][0]["authorization"], "unknown")

    def test_rejects_invalid_payload_shape(self):
        with self.assertRaises(ValueError):
            MODULE.to_import_document({"country": "cl", "channels": "not-a-list"})

    def test_rejects_invalid_country(self):
        with self.assertRaises(ValueError):
            MODULE.to_import_document({"country": "chile", "channels": []})


if __name__ == "__main__":
    unittest.main()
