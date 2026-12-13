import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD_PATH = ROOT / "IPTV-CHILE-GENERADOR" / "scripts" / "guard.py"
SPEC = importlib.util.spec_from_file_location("iptv_guard", GUARD_PATH)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


class GuardM3UTests(unittest.TestCase):
    def validate(self, content, **kwargs):
        path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".m3u",
                dir=ROOT, delete=False
            ) as stream:
                stream.write(content)
                path = Path(stream.name)
            return guard.validate_m3u(path, **kwargs)
        finally:
            if path is not None:
                path.unlink(missing_ok=True)

    def test_same_url_is_allowed_across_distinct_categories(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="Competencia",WWE NXT
https://stream.example/wwe.m3u8
#EXTINF:-1 group-title="Deportes",WWE NXT
https://stream.example/wwe.m3u8
"""
        self.assertEqual(
            self.validate(playlist, reject_duplicates=True, duplicates_by_category=True),
            (2, 2),
        )

    def test_same_url_is_rejected_inside_same_category(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="Competencia",WWE NXT
https://stream.example/wwe.m3u8
#EXTINF:-1 group-title=" Competencia ",WWE NXT duplicado
https://stream.example/wwe.m3u8
"""
        with self.assertRaisesRegex(SystemExit, "misma categoría"):
            self.validate(playlist, reject_duplicates=True, duplicates_by_category=True)

    def test_global_duplicate_mode_remains_strict(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="Competencia",WWE NXT
https://stream.example/wwe.m3u8
#EXTINF:-1 group-title="Deportes",WWE NXT
https://stream.example/wwe.m3u8
"""
        with self.assertRaisesRegex(SystemExit, "en la lista"):
            self.validate(playlist, reject_duplicates=True)

    def test_every_extinf_must_have_exactly_one_url(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="Infantiles",Canal sin URL
#EXTINF:-1 group-title="Infantiles",Canal con URL
https://stream.example/kids.m3u8
"""
        with self.assertRaisesRegex(SystemExit, "exactamente una URL"):
            self.validate(playlist)

    def test_url_without_extinf_is_rejected(self):
        playlist = """#EXTM3U
https://stream.example/orphan.m3u8
"""
        with self.assertRaisesRegex(SystemExit, "sin un #EXTINF asociado"):
            self.validate(playlist)


if __name__ == "__main__":
    unittest.main()
