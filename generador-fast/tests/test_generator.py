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
        self.assertTrue(generator.valid_hls_url("https://cdn.example/live/master.m3u8"))
        self.assertFalse(generator.valid_hls_url("http://cdn.example/live/master.m3u8"))
        self.assertFalse(generator.valid_hls_url("https://cdn.example/live/stream.ts"))
        self.assertFalse(generator.valid_hls_url("https://cdn.example/live/master.m3u8?token=abc"))
        self.assertFalse(generator.valid_hls_url("https://user:pass@cdn.example/master.m3u8"))
        self.assertFalse(generator.valid_hls_url("file:///tmp/master.m3u8"))

    def test_deduplicates_exact_stream_urls_and_keeps_alternatives(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_sources = generator.SOURCES
            try:
                generator.SOURCES = Path(tmp)
                folder = Path(tmp) / "demo"
                folder.mkdir()
                (folder / "channels.json").write_text(json.dumps([
                    {"name": "Canal Uno", "url": "https://cdn.example/a/master.m3u8", "status": "verified", "authorization": "public_official"},
                    {"name": "Canal Duplicado", "url": "https://cdn.example/a/master.m3u8", "status": "verified", "authorization": "public_official"},
                    {"name": "Canal Uno", "url": "https://backup.example/a/master.m3u8", "status": "verified", "authorization": "partner_authorized"},
                    {"name": "No HLS", "url": "https://cdn.example/a/stream.ts", "status": "verified", "authorization": "public_official"}
                ]), encoding="utf-8")
                channels = generator.load_catalog("demo")
                self.assertEqual(len(channels), 2)
                self.assertEqual(channels[0]["name"], "Canal Uno")
            finally:
                generator.SOURCES = old_sources

    def test_rejects_path_traversal_provider_ids(self):
        with self.assertRaises(ValueError):
            generator.load_catalog("../pluto")

    def test_metadata_cannot_inject_extra_m3u_lines(self):
        clean = generator.clean_attr('Canal"\r\n#EXTVLCOPT')
        self.assertEqual(clean, "Canal'  #EXTVLCOPT")

    def test_m3u_has_header_logo_and_channel(self):
        content = generator.render_m3u([{
            "name": "Canal Demo", "url": "https://cdn.example/live/master.m3u8",
            "logo": "https://cdn.example/logo.png", "group_title": "FAST",
            "language": "spa", "region": "CL", "tvg_id": "demo", "authorization": "public_official", "source_url": "https://broadcaster.example"
        }])
        self.assertTrue(content.startswith("#EXTM3U\n"))
        self.assertIn('tvg-logo="https://cdn.example/logo.png"', content)
        self.assertIn('tvg-id="demo"', content)
        self.assertIn("#EXTINF:-1", content)
        self.assertIn("https://cdn.example/live/master.m3u8", content)

    def test_probe_requires_hls_signature(self):
        class FakeResponse:
            status = 200
            def __init__(self, body, url="https://cdn.example/live.m3u8"):
                self.body = body
                self.url = url
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return self.url
            def read(self, size):
                return self.body

        original = generator.urllib.request.urlopen
        try:
            generator.urllib.request.urlopen = lambda *a, **k: FakeResponse(b"#EXTM3U\n#EXT-X-VERSION:3")
            self.assertEqual(generator.probe_hls("https://cdn.example/live.m3u8"), (True, "ok"))
            generator.urllib.request.urlopen = lambda *a, **k: FakeResponse(b"<html>blocked</html>")
            self.assertEqual(generator.probe_hls("https://cdn.example/live.m3u8"), (False, "not_an_hls_manifest"))
            generator.urllib.request.urlopen = lambda *a, **k: FakeResponse(
                b"#EXTM3U\\n#EXT-X-VERSION:3",
                url="https://cdn.example/live.m3u8?token=temporary"
            )
            self.assertEqual(
                generator.probe_hls("https://cdn.example/live.m3u8"),
                (False, "redirected_to_unsafe_url")
            )
        finally:
            generator.urllib.request.urlopen = original

    def test_probe_playback_fetches_a_real_media_segment(self):
        class FakeResponse:
            status = 200
            def __init__(self, body, url):
                self.body = body
                self.url = url
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return self.url
            def read(self, size):
                return self.body[:size]

        original = generator.urllib.request.urlopen
        calls = []
        def fake_open(request, timeout=12):
            target = request.full_url
            calls.append(target)
            if target.endswith("/master.m3u8"):
                return FakeResponse(
                    b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\nvariant/index.m3u8\n",
                    target
                )
            if target.endswith("/variant/index.m3u8"):
                return FakeResponse(
                    b"#EXTM3U\n#EXTINF:6.0,\n../../segments/seg001.ts\n",
                    target
                )
            if target.endswith("/segments/seg001.ts"):
                return FakeResponse(b"\\x47" * 188, target)
            raise AssertionError(target)

        try:
            generator.urllib.request.urlopen = fake_open
            self.assertEqual(
                generator.probe_hls_playback("https://cdn.example/live/master.m3u8"),
                (True, "manifest_variant_segment_ok")
            )
            self.assertEqual(len(calls), 3)
        finally:
            generator.urllib.request.urlopen = original

    def test_probe_playback_rejects_empty_or_missing_segment(self):
        class FakeResponse:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return "https://cdn.example/live.m3u8"
            def read(self, size):
                return b"#EXTM3U\n#EXT-X-VERSION:3\n"

        original = generator.urllib.request.urlopen
        try:
            generator.urllib.request.urlopen = lambda *a, **k: FakeResponse()
            self.assertEqual(
                generator.probe_hls_playback("https://cdn.example/live.m3u8"),
                (False, "no_media_segment_reference")
            )
        finally:
            generator.urllib.request.urlopen = original

    def test_country_and_region_metadata_are_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_sources = generator.SOURCES
            try:
                generator.SOURCES = Path(tmp)
                folder = Path(tmp) / "demo"
                folder.mkdir()
                (folder / "channels.json").write_text(json.dumps([
                    {"name": "Canal Chile", "url": "https://cdn.example/cl.m3u8",
                     "status": "verified", "authorization": "public_official",
                     "countries": ["cl", "AR"], "regions": ["LATAM", "South America"]}
                ]), encoding="utf-8")
                channels = generator.load_catalog("demo")
                self.assertEqual(channels[0]["countries"], ["AR", "CL"])
                self.assertEqual(channels[0]["regions"], ["LATAM", "SOUTH AMERICA"])
            finally:
                generator.SOURCES = old_sources

    def test_prunes_only_stale_generated_m3u_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "CL.m3u").write_text("#EXTM3U\\n", encoding="utf-8")
            (folder / "MX.m3u").write_text("#EXTM3U\\n", encoding="utf-8")
            (folder / "notes.txt").write_text("keep", encoding="utf-8")
            removed = generator.prune_generated_m3us(folder, {"CL.m3u"})
            self.assertEqual(removed, ["MX.m3u"])
            self.assertTrue((folder / "CL.m3u").exists())
            self.assertTrue((folder / "notes.txt").exists())
            self.assertFalse((folder / "MX.m3u").exists())

    def test_global_deduplication_keeps_different_url_alternatives(self):
        first = {"name": "Canal", "url": "https://cdn.example/a.m3u8"}
        duplicate = {"name": "Canal espejo", "url": "https://cdn.example/a.m3u8"}
        alternative = {"name": "Canal", "url": "https://backup.example/a.m3u8"}
        self.assertEqual(generator.unique_streams([first, duplicate, alternative]), [first, alternative])


if __name__ == "__main__":
    unittest.main()
