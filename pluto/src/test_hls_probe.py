import unittest
from unittest.mock import patch

import health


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


if __name__ == "__main__":
    unittest.main()
