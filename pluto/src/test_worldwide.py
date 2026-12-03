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
            # LATAM now requires all 17 Spanish-speaking markets as fresh inputs.
            for code in generator.LATAM_REGION_ORDER:
                regions.setdefault(code, [self.sample(f"{code}-only", f"Canal {code.upper()}")])
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                with patch.object(generator, "REGION_ORDER", ("cl", "mx", "ar", "es", "br", "us")):
                    output = generator.build_all(regions)
                text = output.read_text(encoding="utf-8")

            self.assertEqual(output.name, "pluto_all.m3u")
            self.assertTrue(text.startswith("#EXTM3U\n"))
            self.assertEqual(text.count('tvg-id="shared"'), 1)
            self.assertNotIn('tvg-id="different-id"', text)
            self.assertIn('tvg-country="CL" tvg-region="CL"', text)
            self.assertIn('tvg-country="ES" tvg-region="ES"', text)
            self.assertIn('tvg-country="BR" tvg-region="BR"', text)
            self.assertIn('tvg-country="US" tvg-region="US"', text)
            self.assertEqual(text.count("#EXTINF:"), 7)

    def test_only_hls_verified_external_candidates_are_added(self):
        class FakeClient:
            def build_stream_url(self, channel_id):
                return f"https://example.test/{channel_id}/master.m3u8"

        candidates = {
            "cl": (
                ("Canal válido", "valid-id", "Series"),
                ("Canal inválido", "invalid-id", "Series"),
            )
        }
        with patch.object(generator, "VERIFIED_CANDIDATES", candidates):
            with patch.object(
                generator,
                "probe_hls",
                side_effect=[
                    {"ok": True, "message": "HLS OK"},
                    {"ok": False, "message": "HTTP 404"},
                ],
            ):
                result = generator.add_verified_candidates(
                    generator.REGIONS["cl"],
                    FakeClient(),
                    [],
                )

        self.assertEqual([channel["id"] for channel in result], ["valid-id"])
        self.assertEqual(result[0]["candidate_source"], "external_catalog_hls_verified")

    def test_alternative_ids_stay_next_to_the_original_channel(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = Path(directory) / "previous.m3u"
            previous.write_text(
                '#EXTM3U\n'
                '#EXTINF:-1 tvg-id="original" tvg-name="Pluto TV Cine Acción" tvg-logo="" group-title="Cine",Pluto TV Cine Acción\n'
                'https://example.test/original/master.m3u8\n'
                '#EXTINF:-1 tvg-id="other" tvg-name="Otro canal" tvg-logo="" group-title="Series",Otro canal\n'
                'https://example.test/other/master.m3u8\n',
                encoding="utf-8",
            )
            channels = [
                self.sample("original", "Pluto TV Cine Acción"),
                self.sample("other", "Otro canal"),
                self.sample("alternative", "Pluto TV Cine Acción"),
                self.sample("new", "DAZN Combat"),
            ]
            channels[0]["category"] = "Cine"
            channels[1]["category"] = "Series"
            channels[2]["category"] = "Cine"
            channels[3]["category"] = "Deportes"

            ordered = generator.preserve_previous_order(previous, channels)
            self.assertEqual(
                [channel["name"] for channel in ordered],
                ["Pluto TV Cine Acción", "Pluto TV Cine Acción", "Otro canal", "DAZN Combat"],
            )

    def test_english_only_candidates_stay_out_of_latam_but_remain_in_worldwide(self):
        with tempfile.TemporaryDirectory() as directory:
            regions = {
                "cl": [
                    self.sample("6ae9d1faa0c7adad77acf7e4", "Nikita"),
                    self.sample("64df7a9a44fe100009b6ac5a", "DAZN Combat"),
                    self.sample("5ddd7c348520b40009c347e2", "Nickelodeon Clásico"),
                ],
                "mx": [
                    self.sample("64df7a9a44fe100009b6ac5a", "DAZN Combat"),
                    self.sample("5ddd7c348520b40009c347e2", "Nickelodeon Clásico"),
                    self.sample("mx-only", "Canal México"),
                ],
                "ar": [
                    self.sample("64df7a9a44fe100009b6ac5a", "DAZN Combat"),
                    self.sample("ar-only", "Canal Argentina"),
                ],
                "es": [self.sample("es-only", "Canal España")],
                "br": [self.sample("br-only", "Canal Brasil")],
                "us": [self.sample("us-only", "Canal USA")],
            }
            for code in generator.LATAM_REGION_ORDER:
                regions.setdefault(code, [self.sample(f"{code}-only", f"Canal {code.upper()}")])
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                with patch.object(generator, "REGION_ORDER", ("cl", "mx", "ar", "es", "br", "us")):
                    latam = generator.build_latam(regions).read_text(encoding="utf-8")
                    worldwide = generator.build_all(regions).read_text(encoding="utf-8")

            self.assertNotIn('tvg-id="6ae9d1faa0c7adad77acf7e4"', latam)
            self.assertNotIn('tvg-id="64df7a9a44fe100009b6ac5a"', latam)
            self.assertIn('tvg-id="5ddd7c348520b40009c347e2"', latam)
            self.assertIn('tvg-id="6ae9d1faa0c7adad77acf7e4"', worldwide)
            self.assertIn('tvg-id="64df7a9a44fe100009b6ac5a"', worldwide)
            self.assertNotIn('tvg-region="BR"', latam)
            for code in generator.LATAM_REGION_ORDER:
                self.assertIn(f'tvg-region="{code.upper()}"', latam)

    def test_latam_keeps_one_owned_channel_for_same_id_and_name(self):
        with tempfile.TemporaryDirectory() as directory:
            shared_cl = self.sample("shared-id", "Canal compartido")
            shared_ar = self.sample("shared-id", "Canal compartido")
            shared_ar["stream"] = "https://example.test/ar/shared/master.m3u8"
            regions = {
                code: [self.sample(f"{code}-only", f"Canal {code.upper()}")]
                for code in generator.LATAM_REGION_ORDER
            }
            regions["cl"] = [shared_cl]
            regions["ar"] = [shared_ar]
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                output = generator.build_latam(regions)
            text = output.read_text(encoding="utf-8")
            self.assertEqual(text.count('tvg-id="shared-id"'), 1)
            self.assertIn('tvg-region="CL"', text)
            self.assertNotIn('tvg-region="AR" tvg-id="shared-id"', text)

    def test_latam_deduplicates_only_identical_stream_urls(self):
        with tempfile.TemporaryDirectory() as directory:
            first = self.sample("same-id", "Canal")
            second = self.sample("different-id", "Canal alternativo")
            second["stream"] = first["stream"]
            regions = {
                code: [self.sample(f"{code}-only", f"Canal {code.upper()}")]
                for code in generator.LATAM_REGION_ORDER
            }
            regions["cl"] = [first]
            regions["ar"] = [second]
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                output = generator.build_latam(regions)
            text = output.read_text(encoding="utf-8")
            self.assertEqual(text.count(first["stream"]), 1)

    def test_latam_requires_all_17_spanish_speaking_markets(self):
        self.assertEqual(len(generator.LATAM_REGION_ORDER), 17)
        self.assertNotIn("br", generator.LATAM_REGION_ORDER)
        self.assertNotIn("us", generator.LATAM_REGION_ORDER)
        self.assertNotIn("ca", generator.LATAM_REGION_ORDER)
        self.assertNotIn("es", generator.LATAM_REGION_ORDER)

    def test_worldwide_requires_all_30_configured_pluto_markets(self):
        self.assertEqual(len(generator.REGIONS), 30)
        with tempfile.TemporaryDirectory() as directory:
            regions = {
                code: [self.sample(f"id-{code}", f"Canal {code.upper()}")]
                for code in generator.REGIONS
            }
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                output = generator.build_all(regions)
                text = output.read_text(encoding="utf-8")

            self.assertEqual(text.count("#EXTINF:"), 30)
            for code, region in generator.REGIONS.items():
                self.assertIn(f'tvg-country="{region.country}" tvg-region="{code.upper()}"', text)
                self.assertIn(f'tvg-id="id-{code}"', text)

    def test_incomplete_regions_do_not_create_a_partial_worldwide_list(self):
        with tempfile.TemporaryDirectory() as directory:
            regions = {
                "cl": [self.sample("cl-only", "Canal Chile")],
                "mx": [self.sample("mx-only", "Canal México")],
            }
            with patch.object(generator, "PLAYLIST_DIR", Path(directory)):
                with self.assertRaisesRegex(RuntimeError, "incomplet"):
                    generator.build_all(regions)
            self.assertFalse((Path(directory) / "pluto_all.m3u").exists())


if __name__ == "__main__":
    unittest.main()
