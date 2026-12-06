#!/usr/bin/env python3
"""Regresión: Xumo distingue streams por query string aunque comparta ruta."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alimentar_principal import deduplicar_urls_exactas


class XumoUrlIdentityTest(unittest.TestCase):
    def test_distinct_xumo_channel_ids_are_preserved(self):
        concert = "https://d1bl6tskrpq9ze.cloudfront.net/hls/master.m3u8?ads.xumo_channelId=99992075"
        tiktok = "https://d1bl6tskrpq9ze.cloudfront.net/hls/master.m3u8?ads.xumo_channelId=99992529"
        source = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="Concert Channel" group-title="Música",Concert Channel',
            concert,
            '#EXTINF:-1 tvg-name="TikTok Radio Brasil" group-title="Música",TikTok Radio Brasil',
            tiktok,
        ]
        result, removed = deduplicar_urls_exactas(source)
        self.assertEqual(removed, 0)
        self.assertIn(concert, result)
        self.assertIn(tiktok, result)

    def test_only_exact_duplicate_url_is_removed(self):
        url = "https://d1bl6tskrpq9ze.cloudfront.net/hls/master.m3u8?ads.xumo_channelId=99992075"
        source = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="Concert Channel" group-title="Música",Concert Channel',
            url,
            '#EXTINF:-1 tvg-name="Concert Channel copia" group-title="Música",Concert Channel copia',
            url,
        ]
        result, removed = deduplicar_urls_exactas(source)
        self.assertEqual(removed, 1)
        self.assertEqual(result.count(url), 1)


if __name__ == "__main__":
    unittest.main()
