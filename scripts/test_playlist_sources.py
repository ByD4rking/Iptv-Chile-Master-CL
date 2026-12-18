import base64
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from playlist_sources import load_principal_settings, load_sources
import alimentar_principal as ap


class PlaylistSourceRegistryTests(unittest.TestCase):
    def test_principal_and_god_sources_are_loadable_and_unique(self):
        principal = load_principal_settings()
        god = load_sources("god")
        self.assertGreaterEqual(len(principal["sources"]), 15)
        self.assertGreaterEqual(len(principal["pluto_sources"]), 3)
        self.assertGreaterEqual(len(god), 30)
        self.assertEqual(len(god), len(set(god)))

    def test_main_pluto_sources_include_regional_and_curated_competition(self):
        principal = load_principal_settings()
        paths = [url.rsplit("/", 1)[-1] for url in principal["pluto_sources"]]
        self.assertEqual(paths, ["pluto_latam.m3u", "pluto_es.m3u", "pluto_mx.m3u", "00_competencia.m3u"])

    def test_curated_competition_source_is_imported_but_not_used_as_refresh_catalog(self):
        principal = load_principal_settings()
        source = next(url for url in principal["pluto_sources"] if url.endswith("/00_competencia.m3u"))
        self.assertEqual(source, "https://raw.githubusercontent.com/ByD4rking/Iptv-Chile-Master-CL/b09ca50d7dcbd801269ea72c474dae05e1685fea/pluto/00_competencia.m3u")
        self.assertNotIn(source, principal["pluto_catalog_sources"])
        content = (ROOT / "pluto" / "00_competencia.m3u").read_text(encoding="utf-8")
        channels = ap.parsear_m3u(content)
        self.assertEqual(len(channels), 5)
        ids = {ap.identidad_pluto(item.get("extinf", ""), item.get("url", "")) for item in channels}
        self.assertEqual(len(ids), 5)
        categories = [item.get("categoria") for item in channels]
        self.assertEqual(categories.count("Competencia"), 4)
        self.assertEqual(categories.count("Deportes"), 1)
        self.assertTrue(all('tvg-source="BuddyChewChew"' in item.get("extinf", "") for item in channels))
        self.assertTrue(all("tvg-source-list=" in item.get("extinf", "") for item in channels))
        self.assertFalse(any(any(term.lower() in item.get("nombre", "").lower() for term in ("Wipeout", "Rugby Pass TV", "Desafío Super Humanos", "Hell's Kitchen")) for item in channels))
        self.assertTrue(all("OPCION " in item.get("extinf", "") for item in channels))
        nombres = [item.get("nombre", "") for item in channels]
        self.assertEqual(sum("Monster Jam" in nombre for nombre in nombres), 1)
        self.assertEqual(sum("American Gladiators" in nombre for nombre in nombres), 2)
        self.assertFalse(any("Monster Jam OPCION 3" in item.get("extinf", "") for item in channels))
        self.assertFalse(any("American Gladiators OPCION 4" in item.get("extinf", "") for item in channels))
        self.assertNotEqual(ap.normalizar_nombre_canal("Los Simpson Latino Opc. 2"), ap.normalizar_nombre_canal("Los Simpson Latino"))

    def test_curated_competition_keeps_distinct_url_when_id_already_exists(self):
        identity = "id:65c69b683ba51e00084534a3"
        existing = {identity}
        self.assertFalse(
            ap.debe_omitir_identidad_pluto(
                ap.FUENTE_PLUTO_COMPETENCIA, identity, existing
            )
        )
        self.assertTrue(
            ap.debe_omitir_identidad_pluto(
                ap.FUENTES_PLUTO[0], identity, existing
            )
        )

    def test_regional_catalogs_are_refresh_only_and_not_import_sources(self):
        principal = load_principal_settings()
        catalog_paths = [url.rsplit("/", 1)[-1] for url in principal["pluto_catalog_sources"]]
        self.assertEqual(
            catalog_paths,
            [
                "pluto_br.m3u", "pluto_us.m3u", "pluto_gb.m3u",
                "pluto_dk.m3u", "pluto_no.m3u", "pluto_se.m3u", "pluto_ca.m3u",
                "pluto_it.m3u", "pluto_at.m3u",
            ],
        )
        self.assertTrue(all(url not in principal["pluto_sources"] for url in principal["pluto_catalog_sources"]))
        self.assertEqual(
            ap.FUENTES_PLUTO_CATALOGO[-len(principal["pluto_catalog_sources"]):],
            principal["pluto_catalog_sources"],
        )

    def test_curated_competition_source_precedes_pluto_es(self):
        curated = ap.FUENTE_PLUTO_COMPETENCIA
        es = next(url for url in ap.FUENTES_PLUTO if url.endswith("pluto_es.m3u"))
        ordered = ap.ordenar_fuentes_pluto()
        self.assertTrue(curated.endswith("/00_competencia.m3u"))
        self.assertLess(ordered.index(curated), ordered.index(es))

    def test_curated_competition_category_wins_over_pluto_es(self):
        channel_id = "604f8125c6669b00077f7699"
        latam = "https://example.test/pluto_latam.m3u"
        es = "https://example.test/pluto_es.m3u"
        mx = "https://example.test/pluto_mx.m3u"
        curated = "https://example.test/00_competencia.m3u"

        class Response:
            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                return None

        class Session:
            def __init__(self, contents):
                self.contents = contents

            def get(self, url, timeout=30):
                return Response(self.contents[url])

        def entry(group):
            return (
                f'#EXTINF:-1 tvg-id="{channel_id}" group-title="{group}",Wipeout\n'
                f"https://jmp2.uk/plu-{channel_id}.m3u8\n"
            )

        old_sources = ap.FUENTES_PLUTO
        old_curated = ap.FUENTE_PLUTO_COMPETENCIA
        try:
            ap.FUENTES_PLUTO = [latam, es, mx, curated]
            ap.FUENTE_PLUTO_COMPETENCIA = curated
            contents = {
                latam: "#EXTM3U\n",
                es: "#EXTM3U\n" + entry("Comedia"),
                mx: "#EXTM3U\n",
                curated: "#EXTM3U\n" + entry("Competencia"),
            }
            original = [
                "#EXTM3U",
                '#EXTINF:-1 tvg-id="existing-competition" group-title="Competencia",Canal Competencia',
                "https://example.test/competition.m3u8",
                f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Comedia",Wipeout',
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{channel_id}/master.m3u8",
            ]
            result, moved, errors, by_category = ap.reclasificar_pluto_existente(
                original, Session(contents)
            )
            wipeout = next(
                line for line in result
                if line.startswith("#EXTINF") and f'tvg-id="{channel_id}"' in line
            )
            self.assertIn('group-title="Competencia"', wipeout)
            self.assertEqual(moved, 1)
            self.assertEqual(errors, 0)
        finally:
            ap.FUENTES_PLUTO = old_sources
            ap.FUENTE_PLUTO_COMPETENCIA = old_curated

    def test_iptvsv_extinf_missing_comma_is_repaired_without_losing_channel(self):
        source = (
            "#EXTM3U\\n"
            '#EXTINF:-1 tvg-logo="https://canaldahd.com/logo.png" group-title="República Dominicana"Canalda 26 HD\\n'
            "https://canalda.rgradio.net:3084/live/canaldalive.m3u8\\n"
        )
        parsed = ap.parsear_m3u(source)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["nombre"], "Canalda 26 HD")
        self.assertIn(',Canalda 26 HD', parsed[0]["extinf"])
        self.assertEqual(parsed[0]["categoria"], "República Dominicana")

    def test_canonical_catalog_absence_never_deletes_historical_pluto_option(self):
        canonical = "https://example.test/pluto_latam.m3u"
        curated = "https://example.test/00_competencia.m3u"
        channel_id = "604f8125c6669b00077f7699"

        class Response:
            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                return None

        class Session:
            def get(self, url, timeout=30):
                if url == canonical:
                    return Response(
                        "#EXTM3U\\n"
                        '#EXTINF:-1 tvg-id="aaaaaaaaaaaaaaaaaaaaaaaa" group-title="Competencia",Otro canal\\n'
                        "https://jmp2.uk/plu-aaaaaaaaaaaaaaaaaaaaaaaa.m3u8\\n"
                    )
                if url == curated:
                    return Response("#EXTM3U\\n")
                raise AssertionError(url)

        old_canonical = ap.FUENTE_PLUTO_CANONICA
        old_curated = ap.FUENTE_PLUTO_COMPETENCIA
        try:
            ap.FUENTE_PLUTO_CANONICA = canonical
            ap.FUENTE_PLUTO_COMPETENCIA = curated
            original = [
                "#EXTM3U",
                f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Competencia",Wipe Out [Opción 3]',
                f"https://jmp2.uk/plu-{channel_id}.m3u8",
            ]
            result, removed, moved = ap.limpiar_pluto_categorias_canonicas(
                original,
                Session(),
                identidades_protegidas={"id:" + channel_id},
            )
            self.assertIn(f"https://jmp2.uk/plu-{channel_id}.m3u8", result)
            self.assertEqual(removed, 0)
            self.assertEqual(moved, 0)
        finally:
            ap.FUENTE_PLUTO_CANONICA = old_canonical
            ap.FUENTE_PLUTO_COMPETENCIA = old_curated

    def test_curated_competition_ids_survive_latam_canonical_cleanup(self):
        channel_id = "6a30478d0be0264f4a4e227c"
        latam = "https://example.test/pluto_latam.m3u"
        curated = "https://example.test/00_competencia.m3u"

        class Response:
            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                return None

        class Session:
            def get(self, url, timeout=30):
                if url == latam:
                    return Response("#EXTM3U\n")
                if url == curated:
                    return Response(
                        "#EXTM3U\n"
                        + f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Competencia",WWE NXT\n'
                        + f"https://jmp2.uk/plu-{channel_id}.m3u8\n"
                    )
                raise AssertionError(url)

        old_canonical = ap.FUENTE_PLUTO_CANONICA
        old_curated = ap.FUENTE_PLUTO_COMPETENCIA
        try:
            ap.FUENTE_PLUTO_CANONICA = latam
            ap.FUENTE_PLUTO_COMPETENCIA = curated
            ids = ap.obtener_ids_pluto_canonicos(Session())
            self.assertIn("id:" + channel_id, ids)

            lines = [
                "#EXTM3U",
                f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Competencia",WWE NXT',
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{channel_id}/master.m3u8",
                '#EXTINF:-1 tvg-id="ffffffffffffffffffffffff" group-title="Competencia",Canal no autorizado',
                "https://jmp2.uk/plu-ffffffffffffffffffffffff.m3u8",
            ]
            cleaned, removed, moved = ap.limpiar_pluto_categorias_canonicas(
                lines, Session()
            )
            joined = "\n".join(cleaned)
            self.assertIn("WWE NXT", joined)
            self.assertNotIn("Canal no autorizado", joined)
            self.assertEqual(removed, 1)
        finally:
            ap.FUENTE_PLUTO_CANONICA = old_canonical
            ap.FUENTE_PLUTO_COMPETENCIA = old_curated

    def test_pluto_priority_dedup_preserves_distinct_urls_as_options(self):
        channel_id = "68a3a97fd8f7693ae3f8575f"
        base_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/"
            f"v2/stitch/hls/channel/{channel_id}/master.m3u8?jwt=base&country=CL"
        )
        mx_url = f"https://jmp2.uk/plu-{channel_id}.m3u8"
        alternate_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/"
            f"v2/stitch/hls/channel/{channel_id}/master.m3u8?jwt=other&country=MX"
        )
        lines = [
            "#EXTM3U",
            f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Infantiles",Los Pitufos',
            base_url,
            f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Infantiles",Los Pitufos (OPCIÓN 2)',
            mx_url,
            f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Infantiles",Los Pitufos',
            alternate_url,
            f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Infantiles",Los Pitufos duplicado',
            alternate_url,
        ]

        result, removed = ap.deduplicar_pluto_por_prioridad(lines, {})
        joined = "\n".join(result)
        names = [
            line.split(",", 1)[1]
            for line in result
            if line.startswith("#EXTINF") and "Los Pitufos" in line
        ]
        self.assertEqual(removed, 1)
        self.assertIn(base_url, joined)
        self.assertIn(mx_url, joined)
        self.assertIn(alternate_url, joined)
        self.assertEqual(len(names), 3)
        self.assertTrue(any("(OPCIÓN 2)" in name for name in names))
        self.assertTrue(any("(OPCIÓN 3)" in name for name in names))

    def test_deduplicar_urls_exactas_respeta_categoria_y_conserva_metadatos(self):
        url_radio = "https://cl-2.backend.energeek.cl/bkp/egradioweb/index.m3u8?token=test"
        url_retro = "https://cl-2.backend.energeek.cl/bkp/egretroweb/index.m3u8?token=test"
        url_compartida = "https://jmp2.uk/plu-test-wwe-nxt.m3u8"
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="EnerGeek Radio" tvg-logo="https://cdn.example/radio.png" group-title="CHILE",EnerGeek Radio',
            "#EXTVLCOPT:http-reconnect=true",
            url_radio,
            '#EXTINF:-1 tvg-name="Radio duplicada" group-title="CHILE",Radio duplicada',
            url_radio,
            '#EXTINF:-1 tvg-name="EnerGeek Retro" tvg-logo="https://cdn.example/retro.png" group-title="CHILE",EnerGeek Retro',
            url_retro,
            '#EXTINF:-1 tvg-name="Retro duplicado" group-title="CHILE",Retro duplicado',
            url_retro,
            '#EXTINF:-1 tvg-name="WWE NXT" group-title="Competencia",WWE NXT',
            url_compartida,
            '#EXTINF:-1 tvg-name="WWE NXT" group-title="Deportes",WWE NXT',
            url_compartida,
        ]
        result, removed = ap.deduplicar_urls_exactas(lines)
        joined = "\n".join(result)
        self.assertEqual(removed, 2)
        self.assertEqual(joined.count(url_radio), 1)
        self.assertEqual(joined.count(url_retro), 1)
        self.assertEqual(joined.count(url_compartida), 2)
        self.assertIn('tvg-logo="https://cdn.example/radio.png"', joined)
        self.assertIn('tvg-logo="https://cdn.example/retro.png"', joined)
        self.assertIn("#EXTVLCOPT:http-reconnect=true", joined)
        self.assertNotIn("Radio duplicada", joined)
        self.assertNotIn("Retro duplicado", joined)
        self.assertIn('group-title="Competencia",WWE NXT', joined)
        self.assertIn('group-title="Deportes",WWE NXT', joined)

    def test_stable_pluto_mx_is_used_as_fallback_catalog(self):
        self.assertEqual(
            ap.FUENTES_PLUTO_CATALOGO,
            [*ap.FUENTES_PLUTO_REGIONALES[:2], ap.FUENTE_PLUTO_ALTERNATIVAS, *ap.FUENTES_PLUTO_REGIONALES[2:], *ap.FUENTES_PLUTO_CATALOGO_EXTRA],
        )

    def test_pluto_refresh_requires_fresh_tokens_and_never_drops_orphans(self):
        class Response:
            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                return None

        class Session:
            def __init__(self, contents, failing=None):
                self.contents = contents
                self.failing = failing

            def get(self, url, timeout=30):
                if url == self.failing:
                    raise RuntimeError("fuente temporalmente no disponible")
                return Response(self.contents[url])

        def token_url(channel_id, exp, country="MX"):
            payload = base64.urlsafe_b64encode(
                json.dumps({"exp": exp}).encode("utf-8")
            ).decode("ascii").rstrip("=")
            return (
                "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/"
                f"v2/stitch/hls/channel/{channel_id}/master.m3u8"
                f"?jwt=x.{payload}.x&country={country}"
            )

        def m3u(channel_id, name, url):
            return (
                f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Pluto",{name}\n'
                f"{url}\n"
            )

        latam_id = "aaaaaaaaaaaaaaaaaaaaaaaa"
        es_id = "bbbbbbbbbbbbbbbbbbbbbbbb"
        mx_id = "cccccccccccccccccccccccc"
        orphan_id = "dddddddddddddddddddddddd"
        live_orphan_id = "eeeeeeeeeeeeeeeeeeeeeeee"
        internal_only_id = "ffffffffffffffffffffffff"
        br_id = "999999999999999999999999"

        sources = list(ap.FUENTES_PLUTO_CATALOGO)
        self.assertEqual(len(sources), 13)
        contents = {
            sources[0]: "#EXTM3U\n" + m3u(latam_id, "Canal LATAM", f"https://jmp2.uk/plu-{latam_id}.m3u8"),
            sources[1]: "#EXTM3U\n" + m3u(es_id, "Canal ES", f"https://jmp2.uk/plu-{es_id}.m3u8"),
            sources[2]: "#EXTM3U\n" + m3u(mx_id, "Canal MX estable", f"https://jmp2.uk/plu-{mx_id}.m3u8"),
            # El catálogo MX interno trae un duplicado tokenizado y un canal
            # exclusivo con JWT vencido; el externo estable debe ganar.
            sources[3]: (
                "#EXTM3U\n"
                + m3u(mx_id, "Canal MX tokenizado", token_url(mx_id, 1))
                + m3u(internal_only_id, "Canal MX solo interno", token_url(internal_only_id, 1))
            ),
            # Brasil se consulta solo para renovar IDs ya presentes; no alimenta altas.
            sources[4]: "#EXTM3U\n" + m3u(br_id, "Canal Brasil", f"https://jmp2.uk/plu-{br_id}.m3u8"),
        }
        # Los catálogos regionales adicionales son solo de renovación; cada uno
        # aporta una identidad independiente para probar la lectura completa.
        for index, source in enumerate(sources[5:], start=1):
            regional_id = f"{index:024x}"
            contents[source] = (
                "#EXTM3U\n"
                + m3u(regional_id, f"Canal regional {index}", f"https://jmp2.uk/plu-{regional_id}.m3u8")
            )

        lineas = ["#EXTM3U"]
        lineas += [
            f'#EXTINF:-1 tvg-id="{latam_id}" group-title="Pluto",Canal LATAM',
            token_url(latam_id, 1, "CL"),
            f'#EXTINF:-1 tvg-id="{mx_id}" group-title="Pluto",Canal MX',
            token_url(mx_id, 1, "MX"),
            f'#EXTINF:-1 tvg-id="{orphan_id}" group-title="Pluto",Canal retirado',
            token_url(orphan_id, 1, "MX"),
            f'#EXTINF:-1 tvg-id="{internal_only_id}" group-title="Pluto",Canal MX solo interno',
            token_url(internal_only_id, 1, "MX"),
            f'#EXTINF:-1 tvg-id="{br_id}" group-title="Brasil",Canal Brasil',
            token_url(br_id, 1, "BR"),
            f'#EXTINF:-1 tvg-id="{live_orphan_id}" group-title="Pluto",Canal temporal aún vigente',
            token_url(live_orphan_id, 4102444800, "MX"),
            '#EXTINF:-1 tvg-id="no-pluto" group-title="Test",Canal no Pluto',
            "https://example.com/live.m3u8",
        ]

        original_minimos = ap.PLUTO_CATALOGO_MINIMOS
        ap.PLUTO_CATALOGO_MINIMOS = {fuente: 1 for fuente in sources}
        try:
            # Aunque el catálogo esté completo, un canal sin identidad de
            # reemplazo no se elimina ni conserva con su JWT anterior: se
            # aborta la publicación y permanece intacta la última maestra.
            with self.assertRaisesRegex(RuntimeError, "token nuevo y vigente"):
                ap.reemplazar_pluto_tercero_por_propio(
                    lineas, Session(contents)
                )

            # Con catálogo parcial se aplica la misma protección fail-closed.
            with self.assertRaisesRegex(RuntimeError, "token nuevo y vigente"):
                ap.reemplazar_pluto_tercero_por_propio(
                    lineas, Session(contents, failing=sources[-1])
                )
        finally:
            ap.PLUTO_CATALOGO_MINIMOS = original_minimos


    def test_god_only_references_existing_regional_pluto_outputs(self):
        god = load_sources("god")
        local = [url for url in god if "/pluto/output/playlists/" in url]
        expected = {
            f"https://raw.githubusercontent.com/ByD4rking/Iptv-Chile-Master-CL/refs/heads/main/pluto/output/playlists/pluto_{code}.m3u"
            for code in ("latam", "es", "mx", "ar", "br", "cl", "us")
        }
        self.assertEqual(set(local), expected)
        self.assertFalse(any(url.endswith("/pluto_all.m3u") or url.endswith("/pluto.m3u") for url in god))

    def test_special_sources_keep_their_current_urls(self):
        special = load_principal_settings()["special_sources"]
        self.assertEqual(special["iptvsv"], "https://raw.githubusercontent.com/JMigue85/IPTV-SV/refs/heads/main/IPTVSV.m3u")
        self.assertEqual(special["pluto_mx_alternatives"], "https://raw.githubusercontent.com/JMigue85/IPTV-SV/refs/heads/main/PlutoTV.MX.m3u")


if __name__ == "__main__":
    unittest.main()
