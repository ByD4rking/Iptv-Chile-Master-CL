from __future__ import annotations

import json
import io
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch

import health


class HLSRegressionConfirmationTests(unittest.TestCase):
    def _run_audit(self, probe_results, *, previous_ok=True, consecutive_failures=0):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text(
                json.dumps({
                    "cl:channel-1": {
                        "ok": previous_ok,
                        "consecutive_failures": consecutive_failures,
                        "checked_at": 1,
                    }
                }),
                encoding="utf-8",
            )
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe", side_effect=probe_results) as mocked_probe,
            ):
                summary = health.audit(
                    [{
                        "health_key": "cl:channel-1",
                        "id": "channel-1",
                        "name": "Canal de prueba",
                        "category": "Entretenimiento",
                        "stream": "https://example.test/master.m3u8",
                    }],
                    workers=1,
                )
            return summary, mocked_probe.call_count

    def test_first_run_failure_counts_as_new_failure_with_empty_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            failed = {"ok": False, "message": "HTTP 404", "attempts": 3}
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe", side_effect=[failed, failed, failed]),
            ):
                summary = health.audit([{
                    "health_key": "cl:first-run-channel",
                    "id": "first-run-channel",
                    "name": "Canal primer ciclo",
                    "category": "Entretenimiento",
                    "stream": "https://example.test/master.m3u8",
                }], workers=1)
            self.assertEqual(summary["failed"], 1)
            self.assertEqual(summary["regressions"], 0)
            self.assertEqual(summary["new_failures"], 1)

    def test_transient_failure_recovered_by_confirmation_is_not_a_regression(self):
        failed = {"ok": False, "message": "HTTP 503", "attempts": 3}
        recovered = {"ok": True, "message": "HLS OK", "attempts": 1}
        summary, calls = self._run_audit([failed, recovered])
        self.assertEqual(calls, 2)
        self.assertEqual(summary["regressions"], 0)
        self.assertEqual(summary["ok"], 1)
        self.assertEqual(summary["failed"], 0)

    def test_two_consecutive_failures_remain_a_real_regression(self):
        failed = {"ok": False, "message": "HTTP 404", "attempts": 3}
        summary, calls = self._run_audit([failed, failed, failed])
        self.assertEqual(calls, 3)
        self.assertEqual(summary["regressions"], 1)
        self.assertEqual(summary["ok"], 0)
        self.assertEqual(summary["failed"], 1)

    def test_existing_failure_is_not_recounted_as_a_new_failure(self):
        failed = {"ok": False, "message": "HTTP 404", "attempts": 3}
        summary, calls = self._run_audit(
            [failed, failed, failed],
            previous_ok=False,
            consecutive_failures=1,
        )
        self.assertEqual(calls, 3)
        self.assertEqual(summary["regressions"], 0)
        self.assertEqual(summary["new_failures"], 0)
        self.assertEqual(summary["failed"], 1)

    def test_third_independent_confirmation_recovers_transient_failure(self):
        failed = {"ok": False, "message": "HTTP 503", "attempts": 3}
        recovered = {"ok": True, "message": "HLS OK", "attempts": 1}
        summary, calls = self._run_audit([failed, failed, recovered])
        self.assertEqual(calls, 3)
        self.assertEqual(summary["regressions"], 0)
        self.assertEqual(summary["ok"], 1)
        self.assertEqual(summary["failed"], 0)


    def test_duplicate_regional_stream_is_probed_and_confirmed_only_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            failed = {"ok": False, "message": "HTTP 503", "attempts": 3}
            recovered = {"ok": True, "message": "HLS OK", "attempts": 1}
            channels = [
                {"health_key": "cl:channel-1", "id": "channel-1", "name": "Canal CL",
                 "category": "Chile", "stream": "https://example.test/master.m3u8"},
                {"health_key": "mx:channel-1", "id": "channel-1", "name": "Canal MX",
                 "category": "México", "stream": "https://example.test/master.m3u8"},
            ]
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe", side_effect=[failed, recovered]) as mocked_probe,
            ):
                summary = health.audit(channels, workers=2)

            self.assertEqual(mocked_probe.call_count, 2)
            self.assertEqual(summary["checked"], 2)
            self.assertEqual(summary["unique_streams"], 1)
            self.assertEqual(summary["ok"], 2)
            self.assertEqual(summary["regressions"], 0)


    def test_confirmation_passes_reuse_one_http_session(self):
        failed = {"ok": False, "message": "HTTP 503", "attempts": 3}
        recovered = {"ok": True, "message": "HLS OK", "attempts": 1}
        session = unittest.mock.MagicMock()
        with (
            patch.object(health.requests, "Session", return_value=session),
            patch.object(health, "probe", side_effect=[failed, recovered]) as mocked_probe,
            tempfile.TemporaryDirectory() as directory,
        ):
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            with patch.object(health, "OUTPUT", output), patch.object(health, "HISTORY", history):
                summary = health.audit([{
                    "health_key": "cl:channel-1",
                    "id": "channel-1",
                    "name": "Canal de prueba",
                    "category": "Entretenimiento",
                    "stream": "https://example.test/master.m3u8",
                }], workers=1)

        self.assertEqual(mocked_probe.call_count, 2)
        self.assertTrue(all(call.kwargs["session"] is session for call in mocked_probe.call_args_list))
        self.assertEqual(summary["ok"], 1)

    def test_worker_reuses_http_session_across_distinct_urls(self):
        healthy = {"ok": True, "message": "HLS OK", "attempts": 1}
        session = unittest.mock.MagicMock()
        channels = [
            {"health_key": "cl:one", "id": "one", "name": "Canal uno",
             "category": "Entretenimiento", "stream": "https://cdn.test/one.m3u8"},
            {"health_key": "cl:two", "id": "two", "name": "Canal dos",
             "category": "Entretenimiento", "stream": "https://cdn.test/two.m3u8"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health.requests, "Session", return_value=session) as session_factory,
                patch.object(health, "probe", return_value=healthy) as mocked_probe,
            ):
                summary = health.audit(channels, workers=1)

        self.assertEqual(session_factory.call_count, 1)
        self.assertEqual(mocked_probe.call_count, 2)
        self.assertTrue(all(call.kwargs["session"] is session for call in mocked_probe.call_args_list))
        session.close.assert_called_once()
        self.assertEqual(summary["probed_urls"], 2)
        self.assertTrue(summary["verification_complete"])


class HLSManifestParsingTests(unittest.TestCase):
    def test_init_map_and_preload_hint_are_not_media_segments(self):
        body = """#EXTM3U
#EXT-X-TARGETDURATION:6
#EXT-X-MAP:URI="init.mp4"
#EXT-X-PRELOAD-HINT:TYPE=PART,URI="future-part.m4s"
"""
        self.assertEqual(
            health._playlist_uri_candidates(body, "https://cdn.test/live/index.m3u8"),
            [],
        )

    def test_low_latency_parts_are_valid_media_candidates(self):
        body = """#EXTM3U
#EXT-X-PART:DURATION=0.5,URI="part-1.m4s"
#EXT-X-PART:DURATION=0.5,URI="part-2.m4s"
"""
        self.assertEqual(
            health._playlist_uri_candidates(body, "https://cdn.test/live/index.m3u8"),
            [
                "https://cdn.test/live/part-1.m4s",
                "https://cdn.test/live/part-2.m4s",
            ],
        )

    def test_mislabelled_hls_manifest_is_detected_from_payload(self):
        self.assertTrue(
            health._is_hls_playlist("video/mp2t", b"\xef\xbb\xbf\r\n#EXTM3U\n")
        )

    def test_hls_mime_is_case_insensitive_when_payload_is_a_manifest(self):
        self.assertTrue(
            health._is_hls_playlist(
                "application/x-mpegURL; charset=utf-8",
                b"\xef\xbb\xbf\r\n#EXTM3U\n#EXT-X-TARGETDURATION:6\n",
            )
        )

    def test_playlist_aes128_context_tracks_media_sequence_and_iv(self):
        body = """#EXTM3U
#EXT-X-MEDIA-SEQUENCE:42
#EXT-X-KEY:METHOD=AES-128,URI="keys/key.bin"
#EXTINF:6,
seg-42.ts
#EXT-X-KEY:METHOD=NONE
#EXTINF:6,
seg-43.ts
"""
        contexts = health._playlist_segment_encryption(
            body, "https://cdn.test/live/index.m3u8"
        )
        encrypted = contexts["https://cdn.test/live/seg-42.ts"]
        self.assertEqual(encrypted["method"], "AES-128")
        self.assertEqual(encrypted["key_uri"], "https://cdn.test/live/keys/key.bin")
        self.assertEqual(encrypted["sequence"], 42)
        self.assertNotIn("method", contexts["https://cdn.test/live/seg-43.ts"])

    def test_aes128_segment_is_decrypted_before_signature_validation(self):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        key = bytes(range(16))
        iv = bytes(range(16, 32))
        plaintext = b"\x47" + (b"\x00" * 2047)
        encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        encrypted = encryptor.update(plaintext) + encryptor.finalize()

        class KeyResponse:
            content = key
            def raise_for_status(self):
                return None
            def close(self):
                return None

        class Session:
            def __init__(self):
                self.calls = []
            def get(self, url, **kwargs):
                self.calls.append(url)
                return KeyResponse()

        session = Session()
        decrypted = health._decrypt_hls_aes128_sample(
            session,
            {"method": "AES-128", "key_uri": "https://cdn.test/key.bin",
             "iv": "0x" + iv.hex(), "sequence": 42},
            encrypted,
            {"User-Agent": "test"},
            {},
        )
        self.assertEqual(decrypted[:188], plaintext[:188])
        self.assertTrue(health._segment_signature_ok(decrypted, ""))
        self.assertEqual(session.calls, ["https://cdn.test/key.bin"])

    def test_probe_validates_aes128_media_even_when_cdn_mislabels_mime(self):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        key = bytes(range(16))
        manifest = """#EXTM3U
#EXT-X-TARGETDURATION:6
#EXT-X-MEDIA-SEQUENCE:7
#EXT-X-KEY:METHOD=AES-128,URI="key.bin"
#EXTINF:6,
seg-7.ts
#EXTINF:6,
seg-8.ts
#EXTINF:6,
seg-9.ts
"""
        encrypted_segments = {}
        for sequence in (7, 8, 9):
            plaintext = bytearray(8192)
            for offset in range(0, len(plaintext), 188):
                plaintext[offset] = 0x47
            iv = sequence.to_bytes(16, "big")
            encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
            encrypted_segments[f"https://cdn.test/live/seg-{sequence}.ts"] = (
                encryptor.update(bytes(plaintext)) + encryptor.finalize()
            )

        class Response:
            def __init__(self, *, url, text="", content=b"", headers=None):
                self.url = url
                self.text = text
                self.content = content
                self.headers = headers or {}
                self.encoding = "utf-8"

            def raise_for_status(self):
                return None

            def iter_content(self, chunk_size):
                if self.content:
                    yield self.content

            def close(self):
                return None

        class Session:
            def __init__(self):
                self.key_requests = 0

            def get(self, url, **kwargs):
                if url.endswith("/master.m3u8"):
                    return Response(url=url, text=manifest)
                if url.endswith("/key.bin"):
                    self.key_requests += 1
                    return Response(url=url, content=key)
                if url in encrypted_segments:
                    # Pluto/CDN has historically returned this MIME for binary
                    # encrypted media. Payload must be decrypted and inspected.
                    return Response(
                        url=url,
                        content=encrypted_segments[url],
                        headers={"Content-Type": "application/x-mpegURL"},
                    )
                raise AssertionError(f"Unexpected HLS request: {url}")

        session = Session()
        ok, message, _, tracks = health._probe_once(
            "https://cdn.test/live/master.m3u8", session=session
        )
        self.assertTrue(ok, message)
        self.assertIn("3 muestras", message)
        self.assertEqual(tracks["encryption_methods"], ["AES-128"])
        self.assertEqual(session.key_requests, 1)

    def test_sample_aes_is_not_misclassified_as_valid_media(self):
        with self.assertRaisesRegex(ValueError, "no compatible"):
            health._decrypt_hls_aes128_sample(
                object(), {"method": "SAMPLE-AES"}, b"\x47" * 32, {}, {}
            )

    def test_mpegurl_mime_without_manifest_signature_is_not_a_playlist(self):
        self.assertFalse(
            health._is_hls_playlist(
                "application/vnd.apple.mpegurl",
                b"\\x47\\x40\\x00\\x10\\x00\\x00\\x00\\x00",
            )
        )

    def test_mpegurl_mime_with_html_error_body_is_not_a_playlist(self):
        self.assertFalse(
            health._is_hls_playlist(
                "application/vnd.apple.mpegurl",
                b"<!doctype html><html><body>upstream error</body></html>",
            )
        )

    def test_text_manifest_with_utf8_bom_is_recognized(self):
        self.assertTrue(health._is_hls_manifest_text("\ufeff\r\n#EXTM3U\n"))

    def test_hls_signature_split_across_http_chunks_is_recognized(self):
        class ChunkedResponse:
            def iter_content(self, chunk_size):
                self.requested_chunk_size = chunk_size
                yield b"\xef\xbb"
                yield b"\xbf\r\n#EXT"
                yield b"M3U\n#EXT-X-TARGETDURATION:6\n"

        response = ChunkedResponse()
        prefix, remaining = health._read_initial_sample(response)
        self.assertTrue(health._is_hls_playlist("", prefix))
        self.assertEqual(b"".join(remaining), b"")

    def test_master_variant_uri_is_never_returned_as_media_segment(self):
        class Response:
            url = "https://cdn.test/master.m3u8"
            text = "#EXTM3U\n#EXT-X-TARGETDURATION:6\n"

            def raise_for_status(self):
                return None

        class Session:
            def get(self, url, **kwargs):
                return Response()

        body = "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100000\nvariant.m3u8\n"
        candidates, error = health._collect_media_candidates(
            Session(), "https://cdn.test/master.m3u8", body,
            {"User-Agent": "test"}, {},
        )
        self.assertEqual(candidates, [])
        self.assertTrue(error)

    def test_regular_transport_stream_is_not_mistaken_for_playlist(self):
        self.assertFalse(
            health._is_hls_playlist("video/mp2t", b"\x47\x40\x00\x10")
        )

    def test_unknown_segment_diagnostic_exposes_only_a_short_hex_prefix(self):
        self.assertEqual(
            health._segment_signature_diagnostic(
                b"\x49\x44\x33\x04", "application/x-mpegURL; charset=utf-8"
            ),
            "segmento no reconocible (Content-Type=application/x-mpegURL; prefijo_hex=49443304)",
        )




class HLSAuditCoverageTests(unittest.TestCase):
    def test_every_distinct_signed_url_is_probed_and_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            channels = [
                {
                    "health_key": "cl:channel-1",
                    "id": "channel-1",
                    "name": "Canal uno",
                    "category": "Entretenimiento",
                    "stream": "https://cdn.test/channel-1/master.m3u8?jwt=token-a",
                },
                {
                    "health_key": "cl:channel-2",
                    "id": "channel-2",
                    "name": "Canal dos",
                    "category": "Entretenimiento",
                    "stream": "https://cdn.test/channel-2/master.m3u8?jwt=token-b",
                },
            ]
            healthy = {"ok": True, "message": "HLS OK", "attempts": 1}
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe", return_value=healthy) as mocked_probe,
            ):
                summary = health.audit(channels, workers=2)

            self.assertEqual(mocked_probe.call_count, 2)
            self.assertEqual(summary["checked"], 2)
            self.assertEqual(summary["unique_streams"], 2)
            self.assertEqual(summary["probed_urls"], 2)
            self.assertTrue(summary["verification_complete"])

    def test_same_run_preverified_url_is_reused_without_a_second_network_probe(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            stream = "https://cdn.test/channel/master.m3u8?jwt=fresh-token"
            channels = [{
                "health_key": "cl:channel-1",
                "id": "channel-1",
                "name": "Canal candidato",
                "category": "Competencia",
                "stream": stream,
            }]
            preverified = {
                stream: {"ok": True, "message": "HLS OK", "attempts": 1}
            }
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe") as mocked_probe,
            ):
                summary = health.audit(channels, workers=1, preverified=preverified)

            mocked_probe.assert_not_called()
            self.assertEqual(summary["checked"], 1)
            self.assertEqual(summary["probed_urls"], 1)
            self.assertEqual(summary["reused_preverified_urls"], 1)
            self.assertTrue(summary["verification_complete"])


    def test_audit_fails_closed_when_a_channel_has_no_url(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe") as mocked_probe,
            ):
                with self.assertRaisesRegex(RuntimeError, "no tiene URL"):
                    health.audit(
                        [{
                            "health_key": "cl:channel-1",
                            "id": "channel-1",
                            "name": "Canal sin URL",
                            "stream": "",
                        }],
                        workers=1,
                    )
            mocked_probe.assert_not_called()

    def test_audit_fails_closed_on_duplicate_channel_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            channels = [
                {"health_key": "cl:duplicate", "stream": "https://cdn.test/a.m3u8"},
                {"health_key": "cl:duplicate", "stream": "https://cdn.test/b.m3u8"},
            ]
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe") as mocked_probe,
            ):
                with self.assertRaisesRegex(RuntimeError, "identidad duplicada"):
                    health.audit(channels, workers=1)
            mocked_probe.assert_not_called()


class HLSFailureDiagnosticsTests(unittest.TestCase):
    def test_failed_channel_reason_is_printed_without_exposing_signed_url(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "health"
            output.mkdir()
            history = output / "streams.json"
            history.write_text("{}", encoding="utf-8")
            failed = {"ok": False, "message": "HTTP 503", "attempts": 3}
            channels = [{
                "health_key": "cl:diagnostic-1",
                "id": "diagnostic-1",
                "name": "Canal diagnóstico",
                "category": "Entretenimiento",
                "stream": "https://cdn.example/master.m3u8?jwt=secret-token",
            }]
            buffer = io.StringIO()
            with (
                patch.object(health, "OUTPUT", output),
                patch.object(health, "HISTORY", history),
                patch.object(health, "probe", return_value=failed),
                redirect_stdout(buffer),
            ):
                summary = health.audit(channels, workers=1)
            self.assertEqual(summary["failed"], 1)
            self.assertIn("Canal diagnóstico", buffer.getvalue())
            self.assertIn("HTTP 503", buffer.getvalue())
            self.assertNotIn("secret-token", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
