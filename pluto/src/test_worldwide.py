import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import generate_multiregion as generator


class WorldwidePlaylistTests(unittest.TestCase):
    def sample(self, channel_id, name):
        return {
            "id": channel_id,
            "name": name,
            "stream": f"https://example.test/{channel_id}/master.m3u8",
            "logo": "",
            "category": "Series",
        }

    def test_build_all_combines_regions_and_deduplicates_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            duplicate_stream = self.sample("different-id", "URL repetida")
            duplicate_stream["stream"] = "https://example.test/cl-only/master.m3u8"
            regions = {
                "cl": [self.sample("shared", "Canal compartido"), self.sample("cl-only", "Canal Chile")],
                "mx": [self.sample("shared", "Canal compartido MX"), self.sample("mx-only", "Canal México"), duplicate_stream],
                "ar": [self.sample("ar-only", "Canal Argentina")],
                "es": [self.sample("es-only", "Canal España")],
                "br": [self.sample("br-only", "Canal Brasil")],
                "us": [self.sample("us-only", "Canal USA")],
            }
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                output = generator.build_all(regions)
                text = output.read_text(encoding="utf-8")

            self.assertEqual(output.name, "pluto_all.m3u")
            self.assertTrue(text.startswith("#EXTM3U\n"))
            self.assertEqual(text.count('tvg-id="shared"'), 1)
            self.assertNotIn('tvg-id="different-id"', text)
            self.assertIn('tvg-country="CL" tvg-language="es-CL" tvg-region="CL"', text)
            self.assertIn('tvg-country="ES" tvg-language="es-ES" tvg-region="ES"', text)
            self.assertIn('tvg-country="BR" tvg-language="pt-BR" tvg-region="BR"', text)
            self.assertIn('tvg-country="US" tvg-language="en-US" tvg-region="US"', text)
            self.assertEqual(text.count("#EXTINF:"), 7)

    def test_incomplete_regions_do_not_create_a_partial_worldwide_list(self):
        with tempfile.TemporaryDirectory() as directory:
            regions = {
                "cl": [self.sample("cl-only", "Canal Chile")],
                "mx": [self.sample("mx-only", "Canal México")],
            }
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                with self.assertRaisesRegex(RuntimeError, "incompleta"):
                    generator.build_all(regions)
            self.assertFalse((Path(directory) / "pluto_all.m3u").exists())


if __name__ == "__main__":
    unittest.main()
