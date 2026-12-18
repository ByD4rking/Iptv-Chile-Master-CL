import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "generator.py"
SPEC = importlib.util.spec_from_file_location("fast_generator", MODULE_PATH)
generator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generator)


class FastGeneratorTests(unittest.TestCase):
    def test_only_https_hls_is_accepted(self):
        self.assertTrue(generator.valid_hls_url("https://cdn.example/live/master.m3u8?token=abc"))
        self.assertFalse(generator.valid_hls_url("http://cdn.example/live/master.m3u8"))
        self.assertFalse(generator.valid_hls_url("https://cdn.example/live/stream.ts"))
        self.assertFalse(generator.valid_hls_url("file:///tmp/master.m3u8"))

    def test_deduplicates_identical_stream_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_sources = generator.SOURCES
            try:
                generator.SOURCES = Path(tmp)
                folder = Path(tmp) / "demo"
                folder.mkdir()
                (folder / "channels.json").write_text(json.dumps([
                    {"name": "Canal Uno", "url": "https://cdn.example/a/master.m3u8"},
                    {"name": "Canal Duplicado", "url": "https://cdn.example/a/master.m3u8"},
                    {"name": "No HLS", "url": "https://cdn.example/a/stream.ts"}
                ]), encoding="utf-8")
                channels = generator.load_catalog("demo")
                self.assertEqual(len(channels), 1)
                self.assertEqual(channels[0]["name"], "Canal Uno")
            finally:
                generator.SOURCES = old_sources

    def test_m3u_has_header_and_channel(self):
        content = generator.render_m3u([{
            "name": "Canal Demo", "url": "https://cdn.example/live/master.m3u8",
            "logo": "", "group_title": "FAST", "language": "", "region": "", "tvg_id": ""
        }])
        self.assertTrue(content.startswith("#EXTM3U\n"))
        self.assertIn("#EXTINF:-1", content)
        self.assertIn("https://cdn.example/live/master.m3u8", content)


if __name__ == "__main__":
    unittest.main()
