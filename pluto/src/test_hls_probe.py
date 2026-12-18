import unittest
from unittest.mock import Mock, patch

import health
from client import PlutoClient, TOKEN_REFRESH_MARGIN_SECONDS


class FakeResponse:
    def __init__(self, url, text="", content_type="application/vnd.apple.mpegurl", sample=b""):
        self.url = url
        self.text = text
        self.headers = {"Content-Type": content_type}
        self.sample = sample
        self.status_code = 200

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size):
        if self.sample:
            yield self.sample

    def close(self):
        pass


class FakeSession:
    def __init__(self, responses):
        self.responses = responses

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url, **kwargs):
        if url not in self.responses:
            raise AssertionError(f"URL inesperada: {url}")
        return self.responses[url]


class HlsProbeFallbackTests(unittest.TestCase):
    def test_uses_second_variant_when_first_has_no_media_segments(self):
        root = "https://cdn.example/master.m3u8"
        low = "https://cdn.example/low.m3u8"
        high = "https://cdn.example/high.m3u8"
        media = "#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\nseg1.ts\n#EXTINF:6,\nseg2.ts\n#EXTINF:6,\nseg3.ts\n"
        responses = {
            root: FakeResponse(root, "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100000\nlow.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=900000\nhigh.m3u8\n"),
            low: FakeResponse(low, "#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXT-X-MEDIA-SEQUENCE:1\n"),
            high: FakeResponse(high, media),
            **{
                f"https://cdn.example/seg{i}.ts": FakeResponse(
                    f"https://cdn.example/seg{i}.ts",
                    content_type="video/mp2t",
                    sample=b"\x47" + b"\x00" * 128,
                )
                for i in range(1, 4)
            },
        }
        session = FakeSession(responses)
        with patch.object(health.requests, "Session", return_value=session):
            ok, message, _, _ = health._probe_once(root)
        self.assertTrue(ok, message)
        self.assertIn("3 muestras", message)

    def test_follows_nested_playlist_returned_as_mpegurl_segment(self):
        root = "https://cdn.example/master.m3u8"
        child = "https://cdn.example/child.m3u8"
        child_body = "#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\na.ts\n#EXTINF:6,\nb.ts\n#EXTINF:6,\nc.ts\n"
        responses = {
            root: FakeResponse(root, "#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\nchild.m3u8\n"),
            child: FakeResponse(child, child_body, "application/x-mpegURL"),
            **{
                f"https://cdn.example/{name}.ts": FakeResponse(
                    f"https://cdn.example/{name}.ts",
                    content_type="video/mp2t",
                    sample=b"\x47" + b"\x00" * 128,
                )
                for name in ("a", "b", "c")
            },
        }
        session = FakeSession(responses)
        with patch.object(health.requests, "Session", return_value=session):
            ok, message, _, _ = health._probe_once(root)
        self.assertTrue(ok, message)
        self.assertIn("3 muestras", message)

    def test_variant_candidates_are_ordered_by_bandwidth(self):
        body = (
            "#EXTM3U\n"
            "#EXT-X-STREAM-INF:BANDWIDTH=100000\nlow.m3u8\n"
            "#EXT-X-STREAM-INF:BANDWIDTH=800000\n"
            "high.m3u8\n"
        )
        self.assertEqual(
            health._variant_uri_candidates(body, "https://cdn.example/master.m3u8"),
            ["https://cdn.example/high.m3u8", "https://cdn.example/low.m3u8"],
        )




class PlutoSessionRefreshTests(unittest.TestCase):
    def make_client(self, expiry):
        client = object.__new__(PlutoClient)
        client.session_token = "fresh-token"
        client.stitcher_url = "https://stitcher.example"
        client.token_expiry = expiry
        client.boot = Mock()
        return client

    def test_refreshes_token_before_five_minute_expiry_margin(self):
        now = 1_800_000_000
        client = self.make_client(now + TOKEN_REFRESH_MARGIN_SECONDS - 1)
        with patch("client.time.time", return_value=now):
            client.ensure_session()
        client.boot.assert_called_once_with()

    def test_reuses_token_when_more_than_five_minutes_remain(self):
        now = 1_800_000_000
        client = self.make_client(now + TOKEN_REFRESH_MARGIN_SECONDS + 1)
        with patch("client.time.time", return_value=now):
            client.ensure_session()
        client.boot.assert_not_called()


    def test_boot_rejects_a_token_with_less_than_the_safety_margin(self):
        client = object.__new__(PlutoClient)
        client.session_token = None
        client.token_expiry = 0
        client.stitcher_url = None
        client.stitcher_params = ""
        client.region = type("RegionStub", (), {
            "country": "MX", "marketing_region": "MX", "language": "es-MX",
            "forwarded_ip": "127.0.0.1", "code": "mx"
        })()
        client.client_id = "test-client"
        client.active_language = "es-MX"
        client.session = type("SessionStub", (), {
            "get": lambda self, *args, **kwargs: type("ResponseStub", (), {
                "raise_for_status": lambda self: None,
                "json": lambda self: {
                    "sessionToken": "header.eyJleHAiOjE4MDAwMDAxMDB9.signature",
                    "servers": {"stitcher": "https://stitcher.example"},
                    "stitcherParams": ""
                }
            })()
        })()
        with patch("client.time.time", return_value=1_800_000_000):
            with self.assertRaisesRegex(RuntimeError, "menos de"):
                client.boot()


class PublicationGuardTests(unittest.TestCase):
    def test_allows_preexisting_failures_without_new_regressions(self):
        result = health.publication_guard({
            "checked": 6377, "regressions": 0, "new_failures": 0,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["regression_limit"], 32)
        self.assertEqual(result["new_failure_limit"], 13)

    def test_blocks_material_new_regressions(self):
        result = health.publication_guard({
            "checked": 1000, "regressions": 9, "new_failures": 0,
        })
        self.assertFalse(result["ok"])
        self.assertTrue(any("saludables a fallidos" in reason for reason in result["reasons"]))

    def test_blocks_too_many_new_channels_failing_hls(self):
        result = health.publication_guard({
            "checked": 1000, "regressions": 0, "new_failures": 6,
        })
        self.assertFalse(result["ok"])
        self.assertTrue(any("canales nuevos" in reason for reason in result["reasons"]))


if __name__ == "__main__":
    unittest.main()
