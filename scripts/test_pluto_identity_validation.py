"""Regression tests for Pluto identity aliases during final coverage checks."""
import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from alimentar_principal import (
    identidades_pluto,
    calcular_ids_pluto_faltantes,
    reemplazar_pluto_tercero_por_propio,
    jwt_necesita_renovacion_en_url,
    auditar_urls_pluto,
    cargar_catalogo_pluto_propio,
    _get_pluto_identity_source,
)


class PlutoIdentityValidationTests(unittest.TestCase):
    def test_anime_restore_runs_before_final_pluto_jwt_renewal(self):
        orchestrator = (ROOT / "scripts" / "ejecutar_actualizacion_principal.py").read_text(encoding="utf-8")
        anime_restore = orchestrator.rfind("ordered_lines = restaurar_categoria_bloqueada(")
        final_pluto_refresh = orchestrator.rfind(
            "ordered_lines, pluto_renovacion_final = alimentador.reemplazar_pluto_tercero_por_propio("
        )
        self.assertGreaterEqual(anime_restore, 0)
        self.assertGreater(final_pluto_refresh, anime_restore)

    def test_tvg_id_and_url_channel_id_are_both_retained_as_aliases(self):
        extinf = '#EXTINF:-1 tvg-id="epg.alias" group-title="Anime",Canal'
        url = "https://service.example/vod/channel/0123456789abcdef01234567/master.m3u8"
        self.assertEqual(
            identidades_pluto(extinf, url),
            {"id:epg.alias", "id:0123456789abcdef01234567"},
        )

    def test_same_channel_url_passes_when_tvg_id_was_normalized_differently(self):
        source_extinf = '#EXTINF:-1 tvg-id="epg.alias",Canal'
        final_extinf = '#EXTINF:-1 tvg-id="different.epg.alias",Canal'
        url = "https://service.example/vod/channel/0123456789abcdef01234567/master.m3u8"
        required = {"id:epg.alias"}
        aliases = {"id:epg.alias": identidades_pluto(source_extinf, url)}
        final_aliases = identidades_pluto(final_extinf, url)
        self.assertEqual(calcular_ids_pluto_faltantes(required, aliases, final_aliases), set())

    def test_real_missing_channel_is_still_rejected(self):
        source_extinf = '#EXTINF:-1 tvg-id="epg.alias",Canal'
        source_url = "https://service.example/vod/channel/0123456789abcdef01234567/master.m3u8"
        required = {"id:epg.alias"}
        aliases = {"id:epg.alias": identidades_pluto(source_extinf, source_url)}
        final_aliases = identidades_pluto(
            '#EXTINF:-1 tvg-id="other.channel",Otro canal',
            "https://service.example/vod/channel/abcdef0123456789abcdef01/master.m3u8",
        )
        self.assertEqual(
            calcular_ids_pluto_faltantes(required, aliases, final_aliases),
            {"id:epg.alias"},
        )

    def test_existing_own_jwt_is_refreshed_on_every_pluto_update(self):
        old_url = (
            "https://service.pluto.tv/channel/0123456789abcdef01234567/"
            "master.m3u8?country=MX&jwt=old-valid-token"
        )
        fresh_url = (
            "https://service.pluto.tv/channel/0123456789abcdef01234567/"
            "master.m3u8?country=MX&jwt=fresh-token"
        )
        extinf = '#EXTINF:-1 tvg-id="epg.alias" group-title="Infantiles",Canal'
        catalog = (
            {"epg.alias": {"url": fresh_url}, "0123456789abcdef01234567": {"url": fresh_url}},
            {"canal": {"url": fresh_url}},
            {"latam": {"epg.alias": {"url": fresh_url}}, "es": {}, "mx": {}},
            0,
            True,
        )
        with patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog), \
             patch("alimentar_principal.jwt_necesita_renovacion_en_url", return_value=False):
            result, stats = reemplazar_pluto_tercero_por_propio(
                ["#EXTM3U", extinf, old_url],
                session=None,
            )
        self.assertEqual(result[-1], fresh_url)
        self.assertEqual(stats["reemplazados"], 1)
        self.assertEqual(stats["ya_propios"], 0)

    def test_expired_mx_tagged_url_prefers_latam_catalog_over_mx(self):
        old_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/channel/0123456789abcdef01234567/"
            "master.m3u8?country=MX&jwt=old"
        )
        latam_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/channel/0123456789abcdef01234567/"
            "master.m3u8?country=MX&jwt=latam"
        )
        mx_url = (
            "https://mx.example/channel/0123456789abcdef01234567/"
            "master.m3u8?country=MX&jwt=mx"
        )
        extinf = '#EXTINF:-1 tvg-id="epg.alias" group-title="Infantiles",Canal'
        catalog = (
            {"epg.alias": {"url": latam_url}, "0123456789abcdef01234567": {"url": latam_url}},
            {"canal": {"url": latam_url}},
            {"latam": {}, "es": {}, "mx": {
                "epg.alias": {"url": mx_url},
                "0123456789abcdef01234567": {"url": mx_url},
            }},
            0,
            True,
        )
        with patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog), \
             patch("alimentar_principal.jwt_necesita_renovacion_en_url",
                   side_effect=lambda url, *args, **kwargs: "jwt=old" in url), \
             patch("alimentar_principal.jwt_expirado_en_url",
                   side_effect=lambda url, *args, **kwargs: "jwt=old" in url):
            result, stats = reemplazar_pluto_tercero_por_propio(
                ["#EXTM3U", extinf, old_url],
                session=None,
            )
        self.assertEqual(result[-1], latam_url)
        self.assertEqual(stats["reemplazados"], 1)

    def test_expired_brazil_url_is_preserved_when_no_brazil_catalog_exists(self):
        old_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/channel/abcdef0123456789abcdef0123/"
            "master.m3u8?country=BR&jwt=old"
        )
        extinf = '#EXTINF:-1 tvg-id="br.channel" group-title="Brasil",Canal Brasil'
        catalog = ({}, {}, {"latam": {}, "es": {}, "mx": {}}, 0, True)
        with patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog), \
             patch("alimentar_principal.jwt_necesita_renovacion_en_url", return_value=True), \
             patch("alimentar_principal.jwt_expirado_en_url", return_value=True):
            result, stats = reemplazar_pluto_tercero_por_propio(
                ["#EXTM3U", extinf, old_url],
                session=None,
            )
        self.assertEqual(result[-1], old_url)
        self.assertEqual(stats["expirados_eliminados"], 0)
        self.assertEqual(stats["conservados_sin_reemplazo"], 1)

    def test_non_jwt_mx_alternative_is_preserved_as_an_independent_option(self):
        external_url = "https://jmp2.uk/plu-0123456789abcdef01234567.m3u8"
        latam_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/channel/0123456789abcdef01234567/"
            "master.m3u8?country=MX&jwt=latam"
        )
        extinf = '#EXTINF:-1 tvg-id="epg.alias" group-title="Infantiles",Canal'
        catalog = (
            {"epg.alias": {"url": latam_url}, "0123456789abcdef01234567": {"url": latam_url}},
            {"canal": {"url": latam_url}},
            {"latam": {}, "es": {}, "mx": {}},
            0,
            True,
        )
        with patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog):
            result, stats = reemplazar_pluto_tercero_por_propio(
                ["#EXTM3U", extinf, external_url],
                session=None,
            )
        self.assertEqual(result[-1], external_url)
        self.assertEqual(stats["sin_jwt_conservados"], 1)

    def test_jwt_with_less_than_five_hours_is_marked_for_early_refresh(self):
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": 1000}).encode("utf-8")
        ).decode("ascii").rstrip("=")
        url = f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/master.m3u8?jwt=header.{payload}.signature"
        self.assertTrue(jwt_necesita_renovacion_en_url(url, margen_segundos=600, ahora=500))
        self.assertFalse(jwt_necesita_renovacion_en_url(url, margen_segundos=100, ahora=500))


    def test_pluto_inventory_reports_jwt_state_and_exact_duplicate_urls(self):
        payload_expired = base64.urlsafe_b64encode(
            json.dumps({"exp": 900}).encode("utf-8")
        ).decode("ascii").rstrip("=")
        payload_soon = base64.urlsafe_b64encode(
            json.dumps({"exp": 1200}).encode("utf-8")
        ).decode("ascii").rstrip("=")
        expired = (
            "https://service.pluto.tv/channel/0123456789abcdef01234567/master.m3u8"
            f"?jwt=x.{payload_expired}.x&country=CL"
        )
        soon = (
            "https://service.pluto.tv/channel/abcdef0123456789abcdef0123/master.m3u8"
            f"?jwt=x.{payload_soon}.x&country=ES"
        )
        stable = "https://jmp2.uk/plu-999999999999999999999999.m3u8"
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="one",Canal vencido', expired,
            '#EXTINF:-1 tvg-id="one-copy",Canal duplicado', expired,
            '#EXTINF:-1 tvg-id="two",Canal por vencer', soon,
            '#EXTINF:-1 tvg-id="three",Alternativa estable', stable,
            '#EXTINF:-1 tvg-id="four",Canal externo', "https://example.com/live.m3u8",
        ]
        result = auditar_urls_pluto(lines, ahora=1000)
        self.assertEqual(result["pluto_total"], 4)
        self.assertEqual(result["pluto_con_jwt"], 3)
        self.assertEqual(result["pluto_sin_jwt"], 1)
        self.assertEqual(result["jwt_expirados"], 2)
        self.assertEqual(result["jwt_por_vencer_5h"], 1)
        self.assertEqual(result["jwt_no_decodificables"], 0)
        self.assertEqual(result["urls_exactas_duplicadas"], 1)
        self.assertEqual(result["pluto_por_country"], {"CL": 2, "ES": 1, "SIN_COUNTRY": 1})



    def test_inventory_does_not_skip_channel_after_entry_without_url(self):
        url = "https://jmp2.uk/plu-0123456789abcdef01234567.m3u8"
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="broken",Bloque sin URL',
            '#EXTINF:-1 tvg-id="valid",Canal válido',
            url,
        ]
        result = auditar_urls_pluto(lines, ahora=1000)
        self.assertEqual(result["pluto_total"], 1)
        self.assertEqual(result["pluto_sin_jwt"], 1)



    def test_latam_catalog_registers_country_alias_for_chile(self):
        future_exp = int(__import__("time").time()) + 6 * 60 * 60
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": future_exp}).encode("utf-8")
        ).decode("ascii").rstrip("=")
        channel_id = "0123456789abcdef01234567"

        class FakeClient:
            def __init__(self, code):
                self.code = code
            def ensure_session(self, *, force=False):
                self.asserted_force = force
            def get_channels(self):
                if self.code == "cl":
                    return [{"id": channel_id, "name": "Canal CL"}]
                return [{"id": f"{self.code}-other", "name": f"Canal {self.code}"}]
            def build_stream_url(self, requested_id):
                return (
                    "https://fresh.pluto.test/channel/" + requested_id
                    + "/master.m3u8?jwt=header." + payload + ".signature"
                )

        with patch("alimentar_principal._crear_cliente_pluto", side_effect=FakeClient):
            by_id, _, by_region, errors, complete = cargar_catalogo_pluto_propio()

        self.assertEqual(errors, 0)
        self.assertTrue(complete)
        self.assertIn(channel_id, by_id)
        self.assertIn(channel_id, by_region["cl"])
        self.assertIn(channel_id, by_region["latam"])


    def test_retired_chile_channel_is_removed_when_official_catalog_is_complete(self):
        old_url = (
            "https://service.pluto.tv/channel/"
            "abcdef0123456789abcdef0123/master.m3u8?country=CL&jwt=old"
        )
        extinf = '#EXTINF:-1 tvg-id="old.cl" group-title="Infantiles",Canal antiguo CL'
        catalog = (
            {}, {}, {"latam": {}, "mx": {}, "cl": {"different.id": {"url": "https://example.test/new.m3u8"}}, "es": {}},
            0, True,
        )
        with patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog):
            result, stats = reemplazar_pluto_tercero_por_propio(
                ["#EXTM3U", extinf, old_url],
                session=None,
            )
        self.assertNotIn("Canal antiguo CL", "\\n".join(result))
        self.assertEqual(stats["eliminados_sin_reemplazo"], 1)

    def test_retired_channel_is_preserved_when_official_catalog_is_incomplete(self):
        old_url = (
            "https://service.pluto.tv/channel/"
            "abcdef0123456789abcdef0123/master.m3u8?country=CL&jwt=old"
        )
        extinf = '#EXTINF:-1 tvg-id="old.cl" group-title="Infantiles",Canal antiguo CL'
        catalog = ({}, {}, {"latam": {}, "mx": {}, "cl": {}, "es": {}}, 1, False)
        with patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog):
            result, stats = reemplazar_pluto_tercero_por_propio(
                ["#EXTM3U", extinf, old_url],
                session=None,
            )
        self.assertIn("Canal antiguo CL", "\\n".join(result))
        self.assertEqual(stats["eliminados_sin_reemplazo"], 0)



    def test_catalog_uses_fresh_official_api_sessions_not_published_m3u_urls(self):
        future_exp = int(__import__("time").time()) + 6 * 60 * 60
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": future_exp}).encode("utf-8")
        ).decode("ascii").rstrip("=")
        class FakeClient:
            def __init__(self, code):
                self.code = code
                self.forced = False
            def ensure_session(self, *, force=False):
                self.forced = force
            def get_channels(self):
                return [{"id": f"{self.code}-channel", "name": f"Canal {self.code}"}]
            def build_stream_url(self, channel_id):
                return (
                    "https://fresh.pluto.test/channel/" + channel_id
                    + "/master.m3u8?jwt=header." + payload + ".signature"
                )
        clients = {}
        def factory(code):
            clients[code] = FakeClient(code)
            return clients[code]
        with patch("alimentar_principal._crear_cliente_pluto", side_effect=factory):
            by_id, by_name, by_region, errors, complete = cargar_catalogo_pluto_propio()
        self.assertTrue(complete)
        self.assertEqual(errors, 0)
        self.assertEqual(set(by_id), {"mx-channel", "cl-channel", "es-channel"})
        self.assertIn("mx-channel", by_region["latam"])
        self.assertIn("cl-channel", by_region["latam"])
        self.assertNotIn("es-channel", by_region["latam"])
        self.assertTrue(all(client.forced for client in clients.values()))

    def test_incomplete_official_api_coverage_never_authorizes_mass_removal(self):
        class FakeClient:
            def __init__(self, code):
                self.code = code
            def ensure_session(self, *, force=False):
                return None
            def get_channels(self):
                if self.code == "cl":
                    raise RuntimeError("temporary API outage")
                return [{"id": f"{self.code}-channel", "name": f"Canal {self.code}"}]
            def build_stream_url(self, channel_id):
                return "https://fresh.pluto.test/" + channel_id + ".m3u8?jwt=fresh"
        with patch("alimentar_principal._crear_cliente_pluto", side_effect=FakeClient):
            _, _, _, errors, complete = cargar_catalogo_pluto_propio()
        self.assertEqual(errors, 1)
        self.assertFalse(complete)


    def test_missing_catalog_id_is_recovered_only_after_fresh_hls_probe(self):
        channel_id = "abcdef0123456789abcdef0123"
        future_exp = int(__import__("time").time()) + 6 * 60 * 60
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": future_exp}).encode("utf-8")
        ).decode("ascii").rstrip("=")
        fresh_url = (
            "https://fresh.pluto.test/channel/" + channel_id
            + "/master.m3u8?jwt=header." + payload + ".signature"
        )
        old_url = (
            "https://service.pluto.test/channel/" + channel_id
            + "/master.m3u8?country=MX&jwt=expired"
        )

        class FakeClient:
            def build_stream_url(self, requested_id):
                self.requested_id = requested_id
                return fresh_url

        client = FakeClient()
        catalog = (
            {},
            {},
            {
                "mx": {
                    "__client__": client,
                    "__ids__": {channel_id},
                    "__loaded__": True,
                },
                "cl": {},
                "es": {},
            },
            0,
            True,
        )
        with (
            patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog),
            patch("alimentar_principal._probar_url_pluto", return_value={"ok": True}),
            patch("alimentar_principal.jwt_expirado_en_url", side_effect=lambda url: "jwt=expired" in url),
        ):
            result, stats = reemplazar_pluto_tercero_por_propio(
                [
                    "#EXTM3U",
                    '#EXTINF:-1 tvg-id="old.alias" group-title="Infantiles",Canal recuperable',
                    old_url,
                ],
                session=None,
            )

        self.assertEqual(client.requested_id, channel_id)
        self.assertEqual(result[-1], fresh_url)
        self.assertEqual(stats["reemplazados"], 1)
        self.assertEqual(stats["eliminados_sin_reemplazo"], 0)


    def test_missing_id_is_removed_when_absent_from_complete_official_catalog(self):
        channel_id = "1234567890abcdef12345678"
        old_url = (
            "https://service.pluto.test/channel/" + channel_id
            + "/master.m3u8?country=MX&jwt=expired"
        )

        class CoreClient:
            def build_stream_url(self, requested_id):
                raise AssertionError("No se debe reconstruir un ID ausente del catálogo")

        core = {"__client__": CoreClient(), "__ids__": set(), "__loaded__": True}
        catalog = (
            {},
            {},
            {"mx": dict(core), "cl": dict(core), "es": dict(core)},
            0,
            True,
        )
        with (
            patch("alimentar_principal.cargar_catalogo_pluto_propio", return_value=catalog),
            patch(
                "alimentar_principal._crear_cliente_pluto",
                side_effect=AssertionError("No se deben consultar mercados fuera del catálogo oficial cubierto"),
            ),
            patch(
                "alimentar_principal._probar_url_pluto",
                side_effect=AssertionError("No se debe probar una URL para un ID ausente del catálogo"),
            ),
        ):
            result, stats = reemplazar_pluto_tercero_por_propio(
                [
                    "#EXTM3U",
                    '#EXTINF:-1 tvg-id="historical.alias" group-title="Infantiles",Canal retirado',
                    old_url,
                ],
                session=None,
            )

        self.assertEqual(result, ["#EXTM3U"])
        self.assertEqual(stats["reemplazados"], 0)
        self.assertEqual(stats["eliminados_sin_reemplazo"], 1)




    def test_identity_source_retries_transient_503_then_succeeds(self):
        import requests
        class FakeResponse:
            status_code = 503
            def raise_for_status(self):
                if self.status_code >= 400:
                    raise requests.HTTPError("503", response=self)
        first, second = FakeResponse(), FakeResponse()
        second.status_code = 200
        class FakeSession:
            def __init__(self):
                self.responses = [first, second]
                self.calls = 0
            def get(self, url, timeout):
                self.calls += 1
                return self.responses.pop(0)
        session = FakeSession()
        with patch("alimentar_principal.time.sleep") as sleep:
            response = _get_pluto_identity_source(session, "https://example.test/pluto_es.m3u")
        self.assertIs(response, second)
        self.assertEqual(session.calls, 2)
        sleep.assert_called_once_with(1)

    def test_identity_source_does_not_retry_permanent_404(self):
        import requests
        class FakeResponse:
            status_code = 404
            def raise_for_status(self):
                raise requests.HTTPError("404", response=self)
        class FakeSession:
            calls = 0
            def get(self, url, timeout):
                self.calls += 1
                return FakeResponse()
        session = FakeSession()
        with patch("alimentar_principal.time.sleep") as sleep:
            with self.assertRaises(requests.HTTPError):
                _get_pluto_identity_source(session, "https://example.test/missing.m3u")
        self.assertEqual(session.calls, 1)
        sleep.assert_not_called()

    def test_identity_source_stops_after_three_transient_failures(self):
        import requests
        class FakeResponse:
            status_code = 503
            def raise_for_status(self):
                raise requests.HTTPError("503", response=self)
        class FakeSession:
            calls = 0
            def get(self, url, timeout):
                self.calls += 1
                return FakeResponse()
        session = FakeSession()
        with patch("alimentar_principal.time.sleep") as sleep:
            with self.assertRaises(requests.HTTPError):
                _get_pluto_identity_source(session, "https://example.test/pluto_es.m3u")
        self.assertEqual(session.calls, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])


if __name__ == "__main__":
    unittest.main()
