"""Regresión: principal y Pluto deben serializar sus publicaciones en main."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WorkflowPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.updater = (ROOT / ".github/workflows/actualizar.yml").read_text(encoding="utf-8-sig")
        cls.pluto = (ROOT / ".github/workflows/pluto.yml").read_text(encoding="utf-8-sig")

    def test_both_writers_share_one_non_cancelling_queued_group(self):
        for workflow in (self.updater, self.pluto):
            self.assertIn("  group: iptv-maintenance", workflow)
            self.assertIn("  queue: max", workflow)
            self.assertIn("  cancel-in-progress: false", workflow)

    def test_both_workflows_checkout_current_main(self):
        for workflow in (self.updater, self.pluto):
            self.assertIn("          ref: main", workflow)

    def test_pluto_hourly_schedule_is_preserved(self):
        self.assertIn('    - cron: "0 * * * *"', self.pluto)

    def test_favorites_noticieros_urls_are_guarded_before_publication(self):
        self.assertIn("Proteger incorporaciones de Noticieros de favoritos (PR #148)", self.updater)
        required_urls = [
          "https://amg00803-cnnfast-amg00803c3-lg-es-5477.playouts.now.amagi.tv/playlist.m3u8",
          "https://live.france24.com/hls/live/2037220/F24_ES_HI_HLS/master_5000.m3u8",
          "https://live.france24.com/hls/live/2037220-b/F24_ES_HI_HLS/master_2300.m3u8",
          "https://live.france24.com/hls/live/2037220/F24_ES_HI_HLS/master_2300.m3u8",
          "https://cdn-euronews.akamaized.net/live/eds/euronews-es/25053/index.m3u8"
        ]
        for url in required_urls:
            with self.subTest(url=url):
                self.assertIn(url, self.updater)


if __name__ == "__main__":
    unittest.main()
