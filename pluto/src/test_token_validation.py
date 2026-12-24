from __future__ import annotations

import base64
import json
import time
import unittest
from urllib.parse import quote

from generate_multiregion import refresh_channel_streams, validate_fresh_pluto_tokens
from regions import get_region


def make_jwt(expiry: int) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": expiry}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return "e30." + payload + ".signature"


class FreshPlutoTokenTests(unittest.TestCase):
    def test_every_channel_url_must_contain_a_fresh_jwt(self):
        token = make_jwt(int(time.time()) + 1800)
        channels = [{
            "id": "channel-1",
            "stream": "https://stitcher.test/channel-1/master.m3u8?jwt="
                      + quote(token, safe="._-")
                      + "&masterJWTPassthrough=true",
        }]
        result = validate_fresh_pluto_tokens(channels, get_region("mx"))
        self.assertEqual(result["checked"], 1)

    def test_expired_jwt_is_rejected_before_playlist_write(self):
        token = make_jwt(int(time.time()) - 10)
        channels = [{
            "id": "channel-1",
            "stream": "https://stitcher.test/channel-1/master.m3u8?jwt="
                      + quote(token, safe="._-"),
        }]
        with self.assertRaisesRegex(RuntimeError, "JWT vencido"):
            validate_fresh_pluto_tokens(channels, get_region("mx"))

    def test_missing_jwt_is_rejected_before_playlist_write(self):
        channels = [{
            "id": "channel-1",
            "stream": "https://stitcher.test/channel-1/master.m3u8",
        }]
        with self.assertRaisesRegex(RuntimeError, "falta JWT"):
            validate_fresh_pluto_tokens(channels, get_region("mx"))

    def test_all_channel_urls_are_rebuilt_using_the_same_regional_client(self):
        class FakeClient:
            def __init__(self):
                self.ensure_calls = 0
                self.built = []

            def ensure_session(self):
                self.ensure_calls += 1

            def build_stream_url(self, channel_id):
                self.built.append(channel_id)
                return f"https://fresh.test/{channel_id}/master.m3u8?jwt=fresh"

        client = FakeClient()
        channels = [
            {"id": "one", "stream": "https://old.test/one/master.m3u8?jwt=old"},
            {"id": "two", "stream": "https://old.test/two/master.m3u8?jwt=old"},
        ]
        refreshed = refresh_channel_streams(get_region("mx"), channels, client=client)
        self.assertEqual(client.ensure_calls, 1)
        self.assertEqual(client.built, ["one", "two"])
        self.assertTrue(all("?jwt=fresh" in item["stream"] for item in refreshed))


if __name__ == "__main__":
    unittest.main()
