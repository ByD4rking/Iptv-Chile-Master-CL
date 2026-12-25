import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

# El autocheck se ejecuta como script y resuelve sus imports desde scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import selftest_sincronizacion_real as sync


class SourceChannelsRetryTests(unittest.TestCase):
    def response(self, status, body=""):
        response = requests.Response()
        response.status_code = status
        response._content = body.encode("utf-8")
        response.url = "https://example.test/source.m3u"
        return response

    @patch.object(sync.ap, "parsear_m3u", return_value=[{"name": "Test"}])
    @patch.object(sync.time, "sleep")
    @patch.object(sync.requests, "get")
    def test_retries_503_then_accepts_valid_m3u(self, get, sleep, parse):
        get.side_effect = [
            self.response(503),
            self.response(200, "#EXTM3U\n#EXTINF:-1,Test\nhttps://example.test/live.m3u8"),
        ]
        result = sync.source_channels("https://example.test/source.m3u")
        self.assertEqual(result, [{"name": "Test"}])
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(1)
        parse.assert_called_once()

    @patch.object(sync.time, "sleep")
    @patch.object(sync.requests, "get")
    def test_does_not_retry_permanent_http_error(self, get, sleep):
        get.return_value = self.response(404)
        with self.assertRaises(requests.HTTPError):
            sync.source_channels("https://example.test/missing.m3u")
        get.assert_called_once()
        sleep.assert_not_called()

    @patch.object(sync.ap, "parsear_m3u", return_value=[{"name": "Test"}])
    @patch.object(sync.time, "sleep")
    @patch.object(sync.requests, "get")
    def test_retries_connection_error_with_bounded_backoff(self, get, sleep, parse):
        get.side_effect = [
            requests.ConnectionError("temporary network failure"),
            self.response(200, "#EXTM3U"),
        ]
        self.assertEqual(
            sync.source_channels("https://example.test/source.m3u"),
            [{"name": "Test"}],
        )
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
