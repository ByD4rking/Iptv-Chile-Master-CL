import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "catalog_db.py"
SPEC = importlib.util.spec_from_file_location("fast_catalog_db", MODULE_PATH)
catalog_db = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(catalog_db)


class FastCatalogDatabaseTests(unittest.TestCase):
    def test_imports_metadata_without_inventing_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            document = {
                "provider": "plex",
                "source_url": "https://catalog.example/export.json",
                "source_type": "official_partner_catalog",
                "channels": [{"id": "ch-1", "name": "Noticias", "countries": ["cl", "US"]}]
            }
            self.assertEqual(catalog_db.import_document(document, path), 1)
            record = catalog_db.load_database(path)["records"][0]
            self.assertEqual(record["countries"], ["CL", "US"])
            self.assertEqual(record["playback_sources"], [])

    def test_rejects_private_or_temporary_stream_urls(self):
        for url in (
            "http://cdn.example/live.m3u8",
            "https://user:pass@cdn.example/live.m3u8",
            "https://cdn.example/live.m3u8?token=secret",
            "https://cdn.example/live.ts"
        ):
            self.assertEqual(catalog_db.safe_https_url(url, hls=True), "")

    def test_merges_regions_and_keeps_distinct_alternatives(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            base = {"provider": "demo", "source_url": "https://source.example/list.json",
                    "source_type": "public_catalog", "channels": [
                        {"id": "one", "name": "Canal", "countries": ["CL"],
                         "playback_sources": [{"url": "https://cdn.example/a.m3u8",
                           "authorization": "public_official"}]}]}
            extra = {"provider": "demo", "source_url": "https://source.example/list.json",
                     "source_type": "public_catalog", "channels": [
                        {"id": "one", "name": "Canal", "countries": ["AR"],
                         "playback_sources": [{"url": "https://backup.example/a.m3u8",
                           "authorization": "redistribution_permitted"}]}]}
            catalog_db.import_document(base, path)
            catalog_db.import_document(extra, path)
            record = catalog_db.load_database(path)["records"][0]
            self.assertEqual(record["countries"], ["AR", "CL"])
            self.assertEqual(len(record["playback_sources"]), 2)

    def test_duplicate_channel_ids_merge_instead_of_duplicate_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            doc = {"provider": "demo", "source_url": "https://source.example/list.json",
                   "source_type": "public_catalog", "channels": [
                       {"id": "1", "name": "Canal", "countries": ["CL"]},
                       {"id": "1", "name": "Canal", "countries": ["US"]}]}
            self.assertEqual(catalog_db.import_document(doc, path), 2)
            db = catalog_db.load_database(path)
            self.assertEqual(len(db["records"]), 1)
            self.assertEqual(db["records"][0]["countries"], ["CL", "US"])

    def test_empty_import_does_not_overwrite_existing_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            initial = {"schema_version": 1, "updated_at": None, "records": []}
            path.write_text(json.dumps(initial), encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            document = {"provider": "demo", "source_url": "https://source.example/list.json",
                        "source_type": "public_catalog", "channels": []}
            self.assertEqual(catalog_db.import_document(document, path), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), before)


    def test_verified_source_requires_documented_authorization(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            data = {"schema_version": 1, "updated_at": None, "records": [{
                "provider": "demo", "provider_channel_id": "one", "name": "Canal",
                "countries": ["CL"], "playback_sources": [{
                    "url": "https://cdn.example/live.m3u8", "format": "hls",
                    "status": "verified", "authorization": "unknown",
                    "source_url": "https://source.example/terms"
                }]
            }]}
            path.write_text(json.dumps(data), encoding="utf-8")
            count, errors = catalog_db.check_database(path)
            self.assertEqual(count, 1)
            self.assertIn("fuente verified sin autorización documentada", " ".join(errors))

    def test_rejects_invalid_playback_state_and_duplicate_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            source = {"url": "https://cdn.example/live.m3u8", "format": "hls",
                      "status": "verified", "authorization": "public_official",
                      "source_url": "https://source.example/terms"}
            data = {"schema_version": 1, "updated_at": None, "records": [{
                "provider": "demo", "provider_channel_id": "one", "name": "Canal",
                "countries": ["CL"], "playback_sources": [source, dict(source, status="unknown")]
            }]}
            path.write_text(json.dumps(data), encoding="utf-8")
            _, errors = catalog_db.check_database(path)
            joined = " ".join(errors)
            self.assertIn("URL HLS duplicada", joined)
            self.assertIn("estado de playback inválido", joined)

    def test_import_deduplicates_repeated_hls_urls_per_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            repeated = {"url": "https://cdn.example/live.m3u8",
                        "authorization": "unknown", "status": "candidate"}
            document = {"provider": "demo", "source_url": "https://source.example/list.json",
                        "source_type": "official_catalog", "channels": [{
                            "id": "one", "name": "Canal", "countries": ["CL"],
                            "playback_sources": [repeated, dict(repeated)]
                        }]}
            self.assertEqual(catalog_db.import_document(document, path), 1)
            record = catalog_db.load_database(path)["records"][0]
            self.assertEqual(len(record["playback_sources"]), 1)

if ( __name__ == "__main__"):
    unittest.main()
