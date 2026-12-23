import unittest

TEST_EXTERNAL_SOURCE = "https://external-source.example/list.m3u"
import re

import alimentar_principal as ap
import blindajes_principal as blindajes
from selftest_sincronizacion_real import channel_name_key, identity_key
from sincronizar_complementos import FUENTES_PLUTO_COMPLETAS, _destination, _group_and_label_alternatives, _identity, _merge_extinf, _prioritize_infantiles, normalizar_nombres_solicitados, quitar_los_pitufos_es, reconcile_lines


def _attr_for_test(extinf, name):
    match = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', extinf or "", re.I)
    return match.group(1) if match else ""


def entry(channel_id, category, name, url):
    return [
        f'#EXTINF:-1 tvg-id="{channel_id}" tvg-name="{name}" group-title="{category}",{name}',
        url,
    ]


def candidate(channel_id, category, name, url, source=None):
    source = source or ap.FUENTE_IPTVSV
    extinf = (
        f'#EXTINF:-1 tvg-id="{channel_id}" tvg-name="{name}" '
        f'group-title="{category}",{name}'
    )
    url_id = ""
    if source in FUENTES_PLUTO_COMPLETAS:
        import re
        match = re.search(r"/(?:channel/|plu-)([a-f0-9]{20,})(?:/|\.m3u8)", url, re.I)
        url_id = match.group(1) if match else ""
    identity = (
        "id:" + ap.normalizar(url_id or channel_id)
        if (url_id or channel_id)
        else "name:" + ap.normalizar(name)
    )
    return {
        "extinf": extinf,
        "extras": [],
        "url": url,
        "categoria": category,
        "nombre": name,
        "source": source,
        "is_pluto": source in FUENTES_PLUTO_COMPLETAS,
        "identity": identity,
    }


class OriginalPlaylistOrderTests(unittest.TestCase):
    def test_regional_suffix_does_not_create_a_new_channel_family(self):
        self.assertEqual(
            ap.clave_familia_canal("Sport Vision | DO"),
            ap.clave_familia_canal("Sport Vision"),
        )

    def test_url_refresh_matches_unique_name_with_regional_suffix(self):
        original = ["#EXTM3U"] + entry(
            "", "Deportes", "Sport Vision", "https://old.example/sport.m3u8"
        )
        source = {
            "extinf": '#EXTINF:-1 group-title="Deportes",Sport Vision | DO',
            "nombre": "Sport Vision | DO",
            "url": "https://new.example/sport.m3u8",
        }
        updated, stats = ap.sincronizar_enlaces_existentes(
            original,
            [(source, "Deportes")],
        )
        self.assertEqual(updated[-1], "https://new.example/sport.m3u8")
        self.assertEqual(stats["urls_actualizadas"], 1)

    def test_dominican_region_suffix_does_not_create_new_channel_family(self):
        self.assertEqual(
            ap.clave_familia_canal("Sport Vision | DO"),
            ap.clave_familia_canal("Sport Vision"),
        )

    def test_colombia_suffix_preserves_caracol_historical_position(self):
        original = ["#EXTM3U"] + (
            entry("", "Colombia", "Caracol | CO", "https://old.example/caracol.m3u8")
            + entry("", "Colombia", "CNC Bugavisión", "https://old.example/cnc.m3u8")
        )
        current = ["#EXTM3U"] + (
            entry("123", "Colombia", "Caracol", "https://new.example/caracol.m3u8")
            + entry("", "Colombia", "CNC Bugavisión", "https://old.example/cnc.m3u8")
        )
        self.assertEqual(
            ap.normalizar_nombre_canal("Caracol | CO"),
            ap.normalizar_nombre_canal("Caracol"),
        )
        output = ap.restaurar_orden_original_por_categoria(
            ["#EXTM3U"] + current[3:] + current[1:3],
            original,
        )
        names = [
            ap.extraer_nombre(line)
            for line in output
            if line.startswith("#EXTINF")
        ]
        self.assertEqual(names, ["Caracol", "CNC Bugavisión"])

    def test_restore_channel_order_within_each_category_and_append_new_channels(self):
        original = ["#EXTM3U"] + (
            entry("cat1.a", "Categoría A", "Canal A", "https://a.example/a.m3u8")
            + entry("cat1.b", "Categoría A", "Canal B", "https://b.example/b.m3u8")
            + entry("cat2.c", "Categoría B", "Canal C", "https://c.example/c.m3u8")
        )
        current = ["#EXTM3U"] + (
            entry("cat2.new", "Categoría B", "Nuevo B", "https://new.example/b.m3u8")
            + entry("cat1.b", "Categoría A", "Canal B", "https://b.example/b.m3u8")
            + entry("cat2.c", "Categoría B", "Canal C", "https://c.example/c.m3u8")
            + entry("cat1.a", "Categoría A", "Canal A", "https://a.example/a.m3u8")
            + entry("cat1.new", "Categoría A", "Nuevo A", "https://new.example/a.m3u8")
        )
        output = ap.restaurar_orden_original_por_categoria(current, original)
        by_category = {}
        for line in output:
            if line.startswith("#EXTINF"):
                by_category.setdefault(ap.extraer_categoria(line), []).append(ap.extraer_nombre(line))
        self.assertEqual(by_category["Categoría A"], ["Canal A", "Canal B", "Nuevo A"])
        self.assertEqual(by_category["Categoría B"], ["Canal C", "Nuevo B"])

    def test_moved_channel_appends_after_original_channels_in_destination(self):
        original = ["#EXTM3U"] + (
            entry("a.one", "País A", "Canal A", "https://a.example/a.m3u8")
            + entry("a.two", "País A", "Canal B", "https://b.example/b.m3u8")
            + entry("b.one", "País B", "Canal C", "https://c.example/c.m3u8")
        )
        current = ["#EXTM3U"] + (
            entry("a.one", "País A", "Canal A", "https://a.example/a.m3u8")
            + entry("a.new", "País B", "Nuevo B", "https://new.example/b.m3u8")
            + entry("a.two", "País B", "Canal B", "https://b.example/b.m3u8")
            + entry("b.one", "País B", "Canal C", "https://c.example/c.m3u8")
        )
        output = ap.restaurar_orden_original_por_categoria(current, original)
        names_b = [
            ap.extraer_nombre(line)
            for line in output
            if line.startswith("#EXTINF") and ap.extraer_categoria(line) == "País B"
        ]
        self.assertEqual(names_b[0], "Canal C")
        self.assertCountEqual(names_b[1:], ["Canal B", "Nuevo B"])


class RestorationOrderTests(unittest.TestCase):

    def test_do_not_restore_old_url_when_same_tvg_id_has_new_url(self):
        original = entry("music.id", "Música", "MTV Classic", "https://old.example/mtv.m3u8")
        current = ["#EXTM3U"] + entry("music.id", "Música", "MTV Classic", "https://new.example/mtv.m3u8")
        initial_map = ap.extraer_bloques_no_pluto_por_url(["#EXTM3U"] + original)
        output, restored = ap.restaurar_no_pluto_existente(current, initial_map)
        self.assertEqual(restored, 0)
        self.assertIn("https://new.example/mtv.m3u8", output)
        self.assertNotIn("https://old.example/mtv.m3u8", output)

    def test_restore_missing_channel_without_reintroducing_duplicate_identity(self):
        first = entry("music.a", "Música", "Canal A", "https://a.example/a.m3u8")
        missing = entry("music.b", "Música", "Canal B", "https://b.example/b.m3u8")
        last = entry("music.c", "Música", "Canal C", "https://c.example/c.m3u8")
        current = ["#EXTM3U"] + first + last
        initial = ["#EXTM3U"] + first + missing + last
        initial_map = ap.extraer_bloques_no_pluto_por_url(initial)
        output, restored = ap.restaurar_no_pluto_existente(current, initial_map)
        self.assertEqual(restored, 1)
        self.assertEqual(
            ap.firma_orden_canales(output),
            ["id:music.a", "id:music.c", "id:music.b"],
        )


class ComplementSyncTests(unittest.TestCase):
    def setUp(self):
        self.base = (
            ["#EXTM3U"]
            + entry("sports.one", "Deportes", "Canal Uno", "https://old.example/one.m3u8")
            + entry("kids.two", "Infantiles", "Canal Kids", "https://keep.example/kids.m3u8")
        )

    def test_identical_source_url_is_preserved_without_refresh(self):
        url = "https://old.example/one.m3u8"
        base = ["#EXTM3U"] + entry(
            "sports.one", "Deportes", "Canal Uno", url
        )
        source = [
            candidate("sports.one", "Deportes", "Canal Uno", url)
        ]
        output, stats = reconcile_lines(base, source)
        self.assertEqual(output[-1], url)
        self.assertEqual(stats["url_actualizadas"], 0)

    def test_changed_url_updates_existing_channel(self):
        source = [candidate("sports.one", "Deportes", "Canal Uno", "https://new.example/one.m3u8")]
        output, stats = reconcile_lines(self.base, source)
        self.assertIn("https://new.example/one.m3u8", output)
        self.assertNotIn("https://old.example/one.m3u8", output)
        self.assertEqual(stats["url_actualizadas"], 1)

    def test_stable_tvg_id_reconciles_source_name_change_without_duplicate(self):
        base = ["#EXTM3U"] + entry(
            "sports.one", "Deportes", "Nombre anterior", "https://old.example/one.m3u8"
        )
        source = [
            candidate(
                "sports.one",
                "Deportes",
                "Nombre actualizado",
                "https://new.example/one.m3u8",
            )
        ]
        output, stats = reconcile_lines(base, source)
        matching = [
            line for line in output
            if line.startswith("#EXTINF") and 'tvg-id="sports.one"' in line
        ]
        self.assertEqual(len(matching), 1)
        self.assertTrue(matching[0].endswith(",Nombre actualizado"))
        self.assertIn("https://new.example/one.m3u8", output)
        self.assertNotIn("https://old.example/one.m3u8", output)
        self.assertEqual(stats["url_actualizadas"], 1)

    def test_changed_category_moves_existing_channel(self):
        source = [candidate("sports.one", "Infantiles", "Canal Uno", "https://old.example/one.m3u8")]
        output, stats = reconcile_lines(self.base, source)
        index = output.index(
            next(
                line for line in output
                if line.startswith("#EXTINF") and 'tvg-id="sports.one"' in line
            )
        )
        self.assertIn('group-title="Infantiles"', output[index])
        self.assertEqual(stats["categorias_movidas"], 1)

    def test_changed_tvg_id_can_match_by_unique_name(self):
        source = [
            candidate(
                "sports.one.rotated",
                "Deportes",
                "Canal Uno",
                "https://new.example/one.m3u8",
            )
        ]
        output, stats = reconcile_lines(self.base, source)
        self.assertIn('tvg-id="sports.one.rotated"', output[1])
        self.assertIn("https://new.example/one.m3u8", output)
        self.assertNotIn("https://old.example/one.m3u8", output)
        self.assertEqual(stats["url_actualizadas"], 1)

    def test_all_existing_alternatives_move_with_channel_category(self):
        base = (
            ["#EXTM3U"]
            + entry("sports.one", "Deportes", "Canal Uno", "https://old.example/one.m3u8")
            + entry("sports.one", "General", "Canal Uno", "https://alt.example/one.m3u8")
            + entry("kids.two", "Infantiles", "Canal Kids", "https://keep.example/kids.m3u8")
        )
        source = [
            candidate("sports.one", "Infantiles", "Canal Uno", "https://new.example/one.m3u8")
        ]
        output, stats = reconcile_lines(base, source)
        matching = [
            line for line in output
            if line.startswith("#EXTINF") and 'tvg-id="sports.one"' in line
        ]
        self.assertEqual(len(matching), 2)
        self.assertTrue(all('group-title="Infantiles"' in line for line in matching))
        self.assertIn("https://new.example/one.m3u8", output)
        self.assertIn("https://alt.example/one.m3u8", output)
        self.assertEqual(stats["categorias_movidas"], 2)

    def test_url_update_preserves_existing_option_label(self):
        base = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="cartoonito.id" tvg-name="Cartoonito HD" group-title="Infantiles",Cartoonito HD [Opc.4]',
            "https://old.example/cartoonito.m3u8",
        ]
        source = [
            candidate(
                "cartoonito.id",
                "Infantiles",
                "Cartoonito HD",
                "https://new.example/cartoonito.m3u8",
            )
        ]
        output, stats = reconcile_lines(base, source)
        extinf = next(line for line in output if 'tvg-id="cartoonito.id"' in line)
        self.assertTrue(extinf.endswith(",Cartoonito HD [Opc.4]"))
        self.assertIn("https://new.example/cartoonito.m3u8", output)
        self.assertNotIn("https://old.example/cartoonito.m3u8", output)
        self.assertEqual(stats["url_actualizadas"], 1)

    def test_principal_uses_external_mx_without_jwt(self):
        self.assertEqual(
            FUENTES_PLUTO_COMPLETAS,
            [ap.FUENTES_PLUTO[0], ap.FUENTES_PLUTO[1], ap.FUENTE_PLUTO_ALTERNATIVAS],
        )
        self.assertNotIn(ap.FUENTES_PLUTO[2], FUENTES_PLUTO_COMPLETAS)

    def test_alimentador_removes_only_es_pitufos_and_reorders_kids(self):
        # La reconciliación complementaria es responsable de excluir Pluto ES
        # de Anime y la variante española de Pitufos. Las pruebas específicas
        # de esas reglas están debajo; aquí solo se comprueba la prioridad final.
        base = ["#EXTM3U"] + (
            entry("popeye.id", "Infantiles", "Popeye", "https://kids.example/popeye.m3u8")
            + entry("pitufos.id", "Infantiles", "Los Pitufos", "https://kids.example/pitufos.m3u8")
            + entry("heidi.id", "Infantiles", "Heidi", "https://kids.example/heidi.m3u8")
            + entry("other.id", "Infantiles", "Otro infantil", "https://kids.example/other.m3u8")
        )
        output = _group_and_label_alternatives(base, {})
        output = _prioritize_infantiles(output)
        infant_names = [
            ap.normalizar(ap.extraer_nombre(line))
            for line in output
            if line.startswith("#EXTINF")
            and ap.normalizar(ap.extraer_categoria(line)) == "infantiles"
        ]
        self.assertEqual(infant_names[:3], ["popeye", "los pitufos", "heidi"])

    def test_reemplazo_preserves_external_mx_jmp2_urls(self):
        class EmptySession:
            def get(self, *args, **kwargs):
                class Response:
                    text = "#EXTM3U"
                    def raise_for_status(self):
                        return None
                return Response()

        url = "https://jmp2.uk/plu-6870072ca9d5c45c3e9466f1.m3u8"
        base = ["#EXTM3U", '#EXTINF:-1 tvg-id="6870072ca9d5c45c3e9466f1" tvg-name="Pokémon" group-title="Anime",Pokémon', url]
        output, stats = ap.reemplazar_pluto_tercero_por_propio(base, EmptySession())
        self.assertEqual(output, base)
        self.assertIn(url, output)

    def test_new_channel_is_added(self):
        source = [
            candidate(
                "new.kids",
                "Infantiles",
                "Nuevo Infantil",
                "https://new.example/kids.m3u8",
            )
        ]
        output, stats = reconcile_lines(self.base, source)
        self.assertTrue(any('tvg-id="new.kids"' in line for line in output))
        self.assertIn("https://new.example/kids.m3u8", output)
        self.assertEqual(stats["canales_nuevos"], 1)

    def test_unconfigured_source_cannot_create_new_category(self):
        source = [
            candidate(
                "new.local",
                "Canales Locales",
                "Canal Local",
                "https://new.example/local.m3u8",
                TEST_EXTERNAL_SOURCE,
            )
        ]
        output, stats = reconcile_lines(self.base, source)
        self.assertFalse(any('tvg-id="new.local"' in line for line in output))
        self.assertEqual(stats["canales_nuevos"], 0)

    def test_missing_from_source_is_not_deleted(self):
        source = [
            candidate(
                "sports.one",
                "Deportes",
                "Canal Uno",
                "https://new.example/one.m3u8",
            )
        ]
        output, _ = reconcile_lines(self.base, source)
        self.assertIn("https://keep.example/kids.m3u8", output)

    def test_existing_channel_uses_its_recorded_source_owner(self):
        manifest = {"id:sports.one": {"source": TEST_EXTERNAL_SOURCE}}
        source = [
            candidate(
                "sports.one",
                "Deportes",
                "Canal Uno",
                "https://iptvsv.example/live.m3u8",
                ap.FUENTE_IPTVSV,
            ),
            candidate(
                "sports.one",
                "Deportes",
                "Canal Uno",
                "https://external.example/live.m3u8",
                TEST_EXTERNAL_SOURCE,
            ),
        ]
        output, stats = reconcile_lines(self.base, source, manifest)
        self.assertIn("https://external.example/live.m3u8", output)
        self.assertNotIn("https://old.example/one.m3u8", output)
        self.assertEqual(manifest["id:sports.one"]["source"], TEST_EXTERNAL_SOURCE)
        self.assertEqual(stats["url_actualizadas"], 1)

    def test_other_source_cannot_take_over_when_owner_is_temporarily_missing(self):
        manifest = {"id:sports.one": {"source": TEST_EXTERNAL_SOURCE}}
        source = [
            candidate(
                "sports.one",
                "Deportes",
                "Canal Uno",
                "https://iptvsv.example/live.m3u8",
                ap.FUENTE_IPTVSV,
            ),
        ]
        output, stats = reconcile_lines(self.base, source, manifest)
        self.assertIn("https://old.example/one.m3u8", output)
        self.assertNotIn("https://iptvsv.example/live.m3u8", output)
        self.assertEqual(stats["url_actualizadas"], 0)

    def test_ambiguous_name_does_not_overwrite(self):
        base = (
            ["#EXTM3U"]
            + entry("id.a", "Deportes", "Canal Repetido", "https://a.example/live.m3u8")
            + entry("id.b", "Deportes", "Canal Repetido", "https://b.example/live.m3u8")
        )
        source = [
            candidate(
                "",
                "Deportes",
                "Canal Repetido",
                "https://new.example/live.m3u8",
                TEST_EXTERNAL_SOURCE,
            )
        ]
        output, stats = reconcile_lines(base, source)
        self.assertIn("https://a.example/live.m3u8", output)
        self.assertIn("https://b.example/live.m3u8", output)
        self.assertNotIn("https://new.example/live.m3u8", output)
        self.assertEqual(stats["sin_categoria"], 0)
        self.assertEqual(stats["ambiguos"], 1)

    def test_chichicasteca_channels_move_to_guatemala(self):
        base = (
            ["#EXTM3U"]
            + entry(
                "",
                "TV Chichicasteca",
                "CANAL 2 (TELEVISION CHICHICASTECA)",
                "http://45.5.118.152:8000/play/a06h/index.m3u8",
            )
            + entry("kids.two", "Infantiles", "Heidi", "https://keep.example/heidi.m3u8")
        )
        source = [
            candidate(
                "",
                "TV Chichicasteca",
                "CANAL 2 (TELEVISION CHICHICASTECA)",
                "http://45.5.118.152:8000/play/a06h/index.m3u8",
                ap.FUENTE_IPTVSV,
            )
        ]
        output, stats = reconcile_lines(base, source)
        extinf = next(line for line in output if "TELEVISION CHICHICASTECA" in line)
        self.assertIn('group-title="Guatemala"', extinf)
        self.assertFalse(any('group-title="TV Chichicasteca"' in line for line in output))
        self.assertIn("https://keep.example/heidi.m3u8", output)
        self.assertEqual(stats["canales_chichicasteca_a_guatemala"], 1)

    def test_only_los_pitufos_es_is_removed_and_normal_channel_remains(self):
        base = (
            ["#EXTM3U"]
            + entry("pitufos.id", "Infantiles", "Los Pitufos", "https://bad.example/pitufos.m3u8")
            + entry("pitufos.es.id", "Infantiles", "Los Pitufos (ES)", "https://bad.example/pitufos-es.m3u8")
            + entry("heidi.id", "Infantiles", "Heidi", "https://good.example/heidi.m3u8")
        )
        source = [
            candidate(
                "pitufos.id",
                "Infantiles",
                "Los Pitufos",
                "https://new.example/pitufos.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            )
        ]
        output, stats = reconcile_lines(base, source)
        self.assertTrue(any("Los Pitufos" in line and "(ES)" not in line for line in output))
        self.assertIn("https://new.example/pitufos.m3u8", output)
        self.assertFalse(any("Los Pitufos (ES)" in line for line in output))
        self.assertIn("https://good.example/heidi.m3u8", output)
        self.assertEqual(stats["los_pitufos_eliminados"], 1)

    def test_all_source_urls_are_grouped_and_numbered_as_alternatives(self):
        base = ["#EXTM3U"] + entry(
            "pokemon.id", "Infantiles", "Pokémon", "https://old.example/pokemon.m3u8"
        )
        source = [
            candidate("pokemon.id", "Infantiles", "Pokémon", "https://external.example/pokemon.m3u8", TEST_EXTERNAL_SOURCE),
            candidate("pokemon.id", "Infantiles", "Pokémon", "https://mx.example/pokemon.m3u8", ap.FUENTE_PLUTO_ALTERNATIVAS),
            candidate("pokemon.id", "Infantiles", "Pokémon", "https://latam.example/pokemon.m3u8", ap.FUENTES_PLUTO[0]),
        ]
        source[2]["extinf"] = source[2]["extinf"].replace(
            'group-title="Infantiles"',
            'tvg-logo="https://logos.example/pokemon.png" group-title="Infantiles"',
        )
        output, stats = reconcile_lines(base, source)
        extinfs = [line for line in output if line.startswith("#EXTINF") and 'tvg-id="pokemon.id"' in line]
        urls = [output[output.index(line) + 1] for line in extinfs]
        self.assertEqual(urls, [
            "https://latam.example/pokemon.m3u8",
            "https://mx.example/pokemon.m3u8",
            "https://external.example/pokemon.m3u8",
        ])
        self.assertIn(",Pokémon", extinfs[0])
        self.assertIn(",Pokémon [Opción 2]", extinfs[1])
        self.assertIn(",Pokémon [Opción 3]", extinfs[2])
        self.assertTrue(all('tvg-logo="https://logos.example/pokemon.png"' in line for line in extinfs))
        self.assertEqual(stats["alternativas_agregadas"], 2)

    def test_pokemon_with_different_source_ids_is_one_three_option_group(self):
        base = ["#EXTM3U"] + entry(
            "pokemon.old", "Anime", "Pokémon", "https://old.example/pokemon.m3u8"
        )
        pluto_id = "6870072ca9d5c45c3e9466f1"
        source = [
            candidate(
                pluto_id,
                "Anime",
                "Pokémon",
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "PlutoTVPokemon.us@US",
                "Anime",
                "Pokémon",
                f"https://jmp2.uk/plu-{pluto_id}.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
            candidate(
                "",
                "Anime",
                "Pokémon",
                "https://external.example/pokemon.m3u8",
                TEST_EXTERNAL_SOURCE,
            ),
        ]
        source[0]["extinf"] = source[0]["extinf"].replace(
            'group-title="Anime"',
            'tvg-logo="https://logos.example/pokemon.png" group-title="Anime"',
        )
        output, stats = reconcile_lines(base, source)
        extinfs = [
            line for line in output
            if line.startswith("#EXTINF") and f'tvg-id="{pluto_id}"' in line
        ]
        urls = [output[output.index(line) + 1] for line in extinfs]
        self.assertEqual(urls, [
            f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam",
            f"https://jmp2.uk/plu-{pluto_id}.m3u8",
            "https://external.example/pokemon.m3u8",
        ])
        self.assertIn(",Pokémon", extinfs[0])
        self.assertIn(",Pokémon [Opción 2]", extinfs[1])
        self.assertIn(",Pokémon [Opción 3]", extinfs[2])
        self.assertTrue(all("External" not in line and "Pluto" not in line for line in extinfs))
        self.assertTrue(all('tvg-logo="https://logos.example/pokemon.png"' in line for line in extinfs))
        self.assertEqual(stats["alternativas_agregadas"], 2)

    def test_pluto_mx_without_group_title_inherits_unique_latam_category(self):
        base = ["#EXTM3U"] + entry(
            "pokemon.old", "Anime", "Pokémon", "https://old.example/pokemon.m3u8"
        )
        pluto_id = "6870072ca9d5c45c3e9466f1"
        source = [
            candidate(
                pluto_id,
                "Anime",
                "Pokémon",
                f"https://stitcher.pluto.tv/channel/{pluto_id}/master.m3u8?country=MX&jwt=latam",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "PlutoTVPokemon.us@US",
                "",
                "Pokémon",
                f"https://jmp2.uk/plu-{pluto_id}.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
            candidate(
                "",
                "Anime",
                "Pokémon",
                "https://external.example/pokemon.m3u8",
                TEST_EXTERNAL_SOURCE,
            ),
        ]
        source[0]["extinf"] = source[0]["extinf"].replace(
            'group-title="Anime"',
            'tvg-logo="https://logos.example/pokemon.png" group-title="Anime"',
        )
        output, stats = reconcile_lines(base, source)
        extinfs = [
            line for line in output
            if line.startswith("#EXTINF") and f'tvg-id="{pluto_id}"' in line
        ]
        urls = [output[output.index(line) + 1] for line in extinfs]
        self.assertEqual(urls, [
            f"https://stitcher.pluto.tv/channel/{pluto_id}/master.m3u8?country=MX&jwt=latam",
            f"https://jmp2.uk/plu-{pluto_id}.m3u8",
            "https://external.example/pokemon.m3u8",
        ])
        self.assertEqual(stats["candidatos_validos_por_fuente"]["Pluto MX"], 1)
        self.assertEqual(stats["sin_categoria_por_fuente"].get("Pluto MX", 0), 0)

    def test_pluto_es_url_is_removed_even_when_same_id_exists_in_latam(self):
        pluto_id = "5fceaab478f2af00080ff51f"
        base = ["#EXTM3U"] + (
            entry(
                pluto_id,
                "Anime",
                "Yu-Gi-Oh",
                f"https://stitcher.pluto.tv/channel/{pluto_id}/master.m3u8?country=ES&marketingRegion=ES",
            )
            + entry(
                pluto_id,
                "Anime",
                "Yu-Gi-Oh",
                f"https://stitcher.pluto.tv/channel/{pluto_id}/master.m3u8?country=MX&marketingRegion=MX",
            )
        )
        source = [
            candidate(
                pluto_id,
                "Anime",
                "Yu-Gi-Oh",
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{pluto_id}/master.m3u8?country=MX&jwt=latam",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                pluto_id,
                "Anime",
                "Yu-Gi-Oh",
                f"https://jmp2.uk/plu-{pluto_id}.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
            candidate(
                pluto_id,
                "Anime",
                "Yu-Gi-Oh",
                f"https://stitcher.pluto.tv/channel/{pluto_id}/master.m3u8?country=ES&marketingRegion=ES",
                ap.FUENTES_PLUTO[1],
            ),
        ]
        output, _ = reconcile_lines(base, source)
        self.assertFalse(any("country=ES" in line or "marketingRegion=ES" in line for line in output))
        self.assertTrue(any("country=MX&jwt=latam" in line for line in output))
        self.assertTrue(any(f"https://jmp2.uk/plu-{pluto_id}.m3u8" in line for line in output))

    def test_shared_anime_identity_keeps_latam_mx_even_when_label_says_espanol(self):
        pluto_id = "5fceaab478f2af00080ff51f"
        base = ["#EXTM3U"] + entry(
            pluto_id,
            "Anime",
            "Yu-Gi-Oh! Español",
            "https://old.example/yugioh-es.m3u8",
        )
        latam_url = (
            f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/"
            f"v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam"
        )
        mx_url = f"https://jmp2.uk/plu-{pluto_id}.m3u8"
        source = [
            candidate(pluto_id, "Anime", "Yu-Gi-Oh!", latam_url, ap.FUENTES_PLUTO[0]),
            candidate(pluto_id, "Anime", "Yu-Gi-Oh!", mx_url, ap.FUENTE_PLUTO_ALTERNATIVAS),
        ]

        output, _ = reconcile_lines(base, source)

        self.assertIn(latam_url, output)
        self.assertIn(mx_url, output)
        self.assertNotIn("https://old.example/yugioh-es.m3u8", output)

    def test_yugioh_espanol_is_removed_but_latam_mx_and_external_source_stay_grouped(self):
        base = ["#EXTM3U"] + (
            entry(
                "yugioh.es",
                "Anime",
                "Yu-Gi-Oh! Español",
                "https://old.example/yugioh-es.m3u8",
            )
            + entry(
                "yugioh.old",
                "Anime",
                "Yu-Gi-Oh",
                "https://old.example/yugioh.m3u8",
            )
        )
        pluto_id = "5fceaab478f2af00080ff51f"
        source = [
            candidate(
                pluto_id,
                "Anime",
                "Yu-Gi-Oh",
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "YuGiOh.us@SD",
                "Anime",
                "Yu-Gi-Oh",
                f"https://jmp2.uk/plu-{pluto_id}.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
            candidate(
                "",
                "Anime",
                "Yu-Gi-Oh!",
                "https://external.example/yugioh.m3u8",
                TEST_EXTERNAL_SOURCE,
            ),
        ]
        output, stats = reconcile_lines(base, source)
        self.assertFalse(any("Español" in line for line in output))
        extinfs = [
            line for line in output
            if line.startswith("#EXTINF") and f'tvg-id="{pluto_id}"' in line
        ]
        urls = [output[output.index(line) + 1] for line in extinfs]
        self.assertEqual(urls, [
            f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam",
            f"https://jmp2.uk/plu-{pluto_id}.m3u8",
            "https://external.example/yugioh.m3u8",
        ])
        self.assertIn(",Yu-Gi-Oh", extinfs[0])
        self.assertIn(",Yu-Gi-Oh [Opción 2]", extinfs[1])
        self.assertIn(",Yu-Gi-Oh [Opción 3]", extinfs[2])
        self.assertEqual(stats["alternativas_agregadas"], 2)

    def test_mx_pitufos_option_survives_final_orchestrator_postprocessing(self):
        pluto_id = "68a3a97fd8f7693ae3f8575f"
        latam_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/"
            f"v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam&country=MX"
        )
        mx_url = f"https://jmp2.uk/plu-{pluto_id}.m3u8"
        other_url = "https://example.com/pitufos-option.m3u8"
        original = ["#EXTM3U"] + entry(
            pluto_id, "Infantiles", "Los Pitufos", latam_url
        ) + entry(
            pluto_id, "Infantiles", "Los Pitufos (OPCIÓN 2)", other_url
        )
        current = original + entry(
            pluto_id, "Infantiles", "Los Pitufos (OPCIÓN 3)", mx_url
        )

        current, _ = ap.deduplicar_pluto_por_prioridad(current, {})
        current, _, _ = ap.reubicar_bloques_pluto_sin_reordenar_principal(current)
        current = ap.restaurar_orden_original_por_categoria(current, original)
        current = quitar_los_pitufos_es(current)
        current = ap.aplicar_ajustes_referencia(current, set())
        current = _group_and_label_alternatives(current, {})
        current = _prioritize_infantiles(current)
        current = normalizar_nombres_solicitados(current)
        current = ap.restaurar_orden_original_por_categoria(
            current, original, categorias_reordenables={"Infantiles"}
        )
        current = _group_and_label_alternatives(current, {})
        current = ap.ordenar_anime_alfabeticamente(current)
        current = ap.ordenar_informativos(current)
        current = quitar_los_pitufos_es(current)
        current, _ = ap.restaurar_logos_historicos(
            current, [], {}, {}, nombres_autorizados=set(),
            logos_autorizados_por_nombre={},
        )
        current = ap.mover_paises_al_final(current)
        current = ap.agrupar_familias_por_categoria(current, original)
        current = ap.blindar_categoria_general(current)

        self.assertIn(mx_url, current)
        self.assertIn(latam_url, current)
        self.assertIn(other_url, current)

    def test_mx_pitufos_survives_when_manifest_owner_was_es(self):
        pluto_id = "68a3a97fd8f7693ae3f8575f"
        latam_url = (
            "https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/"
            f"v2/stitch/hls/channel/{pluto_id}/master.m3u8?jwt=latam&country=MX"
        )
        mx_url = f"https://jmp2.uk/plu-{pluto_id}.m3u8"
        base = ["#EXTM3U"] + entry(
            pluto_id, "Infantiles", "Los Pitufos", latam_url
        ) + entry(
            pluto_id, "Infantiles", "Los Pitufos (OPCIÓN 2)", mx_url
        )
        source = [
            candidate(
                pluto_id, "Infantiles", "Los Pitufos", latam_url,
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "", "Infantiles", "Los Pitufos", mx_url,
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
        ]
        manifest = {
            "id:" + pluto_id: {"source": ap.FUENTES_PLUTO[1]}
        }

        output, _ = reconcile_lines(base, source, manifest)
        self.assertIn(latam_url, output)
        self.assertIn(mx_url, output)
        self.assertEqual(
            manifest["id:" + pluto_id]["source"],
            ap.FUENTES_PLUTO[0],
        )

    def test_pluto_kids_are_moved_to_infantiles_and_es_pitufos_is_removed(self):
        base = ["#EXTM3U"] + (
            entry(
                "pitufos.es",
                "Infantiles",
                "Los Pitufos",
                "https://stitcher.pluto.tv/channel/pitufos-es/master.m3u8?country=ES&marketingRegion=ES",
            )
            + entry("heidi.old", "Infantiles", "Heidi", "https://old.example/heidi.m3u8")
            + entry("kids.other", "Infantiles", "Otro infantil", "https://kids.example/other.m3u8")
        )
        popeye_id = "677d93afe650a700081e5f18"
        pitufos_id = "68a3a97fd8f7693ae3f8575f"
        heidi_id = "68779a09c691b3f0964127c6"
        source = [
            candidate(
                popeye_id,
                "Retro",
                "Popeye",
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{popeye_id}/master.m3u8?jwt=latam",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "",
                "",
                "Popeye",
                f"https://jmp2.uk/plu-{popeye_id}.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
            candidate(
                pitufos_id,
                "Retro",
                "Los Pitufos",
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{pitufos_id}/master.m3u8?jwt=latam",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "",
                "",
                "Los Pitufos",
                f"https://jmp2.uk/plu-{pitufos_id}.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
            candidate(
                "",
                "Infantiles",
                "Los Pitufos",
                "https://external.example/pitufos.m3u8",
                TEST_EXTERNAL_SOURCE,
            ),
            candidate(
                "68d27949793c71d988ca624c",
                "Infantil",
                "Los Pitufos",
                "https://stitcher.pluto.tv/channel/pitufos-es/master.m3u8?country=ES&marketingRegion=ES",
                ap.FUENTES_PLUTO[1],
            ),
            candidate(
                heidi_id,
                "Infantil",
                "Heidi",
                f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{heidi_id}/master.m3u8?jwt=es",
                ap.FUENTES_PLUTO[1],
            ),
        ]
        output, _ = reconcile_lines(base, source)
        self.assertFalse(any("pitufos-es" in line and "country=ES" in line for line in output))
        self.assertIn(f"https://jmp2.uk/plu-{pitufos_id}.m3u8", output)
        self.assertIn("https://external.example/pitufos.m3u8", output)
        self.assertIn(f"https://jmp2.uk/plu-{popeye_id}.m3u8", output)
        infant_names = [
            ap.extraer_nombre(line)
            for line in output
            if line.startswith("#EXTINF") and ap.normalizar(ap.extraer_categoria(line)) in {"infantil", "infantiles"}
        ]
        unique_names = []
        for name in infant_names:
            base_name = name.split(" [Opción ", 1)[0]
            if base_name not in unique_names:
                unique_names.append(base_name)
        self.assertEqual(unique_names[:3], ["Popeye", "Los Pitufos", "Heidi"])

    def test_infantiles_priority_order_is_popeye_pitufos_heidi(self):
        base = ["#EXTM3U"] + (
            entry("kids.heidi", "Infantiles", "Heidi", "https://kids.example/heidi.m3u8")
            + entry("kids.other", "Infantiles", "Otro infantil", "https://kids.example/other.m3u8")
            + entry("kids.popeye", "Infantiles", "Popeye", "https://kids.example/popeye.m3u8")
            + entry("kids.pitufos", "Infantiles", "Los Pitufos", "https://kids.example/pitufos.m3u8")
        )
        output, _ = reconcile_lines(base, [])
        names = [
            ap.extraer_nombre(line)
            for line in output
            if line.startswith("#EXTINF") and ap.normalizar(ap.extraer_categoria(line)) == "infantiles"
        ]
        self.assertEqual(names[:3], ["Popeye", "Los Pitufos", "Heidi"])

    def test_pluto_es_anime_excluded_but_latam_and_mx_anime_are_added(self):
        base = (
            ["#EXTM3U"]
            + entry(
                "es.only",
                "Anime",
                "Anime solo España",
                "https://stitcher.pluto.tv/channel/es-only/master.m3u8",
            )
            + entry(
                "shared.anime",
                "Anime",
                "Anime compartido",
                "https://stitcher.pluto.tv/channel/shared/master.m3u8",
            )
        )
        source = [
            candidate(
                "es.only",
                "Anime",
                "Anime solo España",
                "https://stitcher.pluto.tv/channel/es-only-new/master.m3u8",
                ap.FUENTES_PLUTO[1],
            ),
            candidate(
                "shared.anime",
                "Anime",
                "Anime compartido",
                "https://stitcher.pluto.tv/channel/shared-es/master.m3u8",
                ap.FUENTES_PLUTO[1],
            ),
            candidate(
                "shared.anime",
                "Anime",
                "Anime compartido",
                "https://stitcher.pluto.tv/channel/shared-latam/master.m3u8",
                ap.FUENTES_PLUTO[0],
            ),
            candidate(
                "mx.only",
                "Anime",
                "Anime México",
                "https://stitcher.pluto.tv/channel/mx-only/master.m3u8",
                ap.FUENTE_PLUTO_ALTERNATIVAS,
            ),
        ]
        manifest = {"id:shared.anime": {"source": ap.FUENTES_PLUTO[1]}}
        output, stats = reconcile_lines(base, source, manifest)
        self.assertFalse(any('tvg-id="es.only"' in line for line in output))
        self.assertTrue(any('tvg-id="shared.anime"' in line for line in output))
        self.assertTrue(any('tvg-id="mx.only"' in line for line in output))
        self.assertEqual(manifest["id:shared.anime"]["source"], ap.FUENTES_PLUTO[0])
        self.assertIn("https://stitcher.pluto.tv/channel/shared-latam/master.m3u8", output)
        self.assertNotIn("https://stitcher.pluto.tv/channel/shared-es/master.m3u8", output)
        self.assertEqual(stats["pluto_es_anime_eliminados"], 1)

    def test_existing_channel_order_is_preserved_and_new_channels_append(self):
        base = (
            ["#EXTM3U"]
            + entry("one", "Deportes", "Uno", "https://one.example/live.m3u8")
            + entry("two", "Infantiles", "Dos", "https://two.example/live.m3u8")
            + entry("three", "Deportes", "Tres", "https://three.example/live.m3u8")
        )
        source = [
            candidate("two", "Anime", "Dos", "https://two.example/live.m3u8"),
            candidate("four", "Deportes", "Cuatro", "https://four.example/live.m3u8"),
        ]
        output, _ = reconcile_lines(base, source)
        names = [
            line.split(",", 1)[1]
            for line in output
            if line.startswith("#EXTINF:")
        ]
        self.assertEqual(names, ["Uno", "Dos", "Tres", "Cuatro"])


class MergeMetadataRegressionTests(unittest.TestCase):

    def test_merge_preserves_explicit_cartoonito_variant_and_missing_id(self):
        current = '#EXTINF:-1 group-title="Infantiles" tvg-logo="old.png",Cartoonito HD (Opc.4)'
        source = '#EXTINF:-1 tvg-id="1306" tvg-name="Cartoonito HD (Opc.3)" group-title="Infantiles" tvg-logo="new.png",Cartoonito HD (Opc.3)'
        merged = _merge_extinf(current, source, "Infantiles")
        self.assertEqual(ap.extraer_nombre(merged), "Cartoonito HD (Opc.4)")
        self.assertEqual(_attr_for_test(merged, "tvg-id"), "")
        self.assertEqual(_attr_for_test(merged, "tvg-name"), "")
        self.assertEqual(_attr_for_test(merged, "tvg-logo"), "old.png")


class RequestedChannelLabelTests(unittest.TestCase):

    def test_delmi_v2_is_renamed_exactly_without_changing_url(self):
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Anime",Delmi TV',
            "https://delmi.example/v1.m3u8",
            '#EXTINF:-1 group-title="Infantiles",Delmi TV [V2]',
            "https://delmi.example/v2.m3u8",
        ]
        output = normalizar_nombres_solicitados(lines)
        extinfs = [line for line in output if line.startswith("#EXTINF")]
        urls = [line for line in output if line.startswith("https://")]
        self.assertEqual(
            [ap.extraer_nombre(line) for line in extinfs],
            ["Delmi TV", "Delmi TV 2"],
        )
        self.assertEqual(ap.extraer_categoria(extinfs[1]), "Anime")
        self.assertEqual(
            urls,
            ["https://delmi.example/v1.m3u8", "https://delmi.example/v2.m3u8"],
        )


class PlaceholderIdRegressionTests(unittest.TestCase):

    def test_placeholder_tvg_id_is_not_used_as_channel_identity(self):
        first = {
            "extinf": '#EXTINF:-1 tvg-id="-1" tvg-name="Delmi TV" group-title="Anime",Delmi TV',
            "nombre": "Delmi TV",
            "url": "https://delmi.example/v1.m3u8",
        }
        second = {
            "extinf": '#EXTINF:-1 tvg-id="-1" tvg-name="Delmi TV [V2]" group-title="Anime",Delmi TV [V2]',
            "nombre": "Delmi TV [V2]",
            "url": "https://delmi.example/v2.m3u8",
        }
        self.assertEqual(_identity(first), "name:delmi tv")
        self.assertEqual(_identity(second), "name:delmi tv 2")


class PlutoEsFinalFilterTests(unittest.TestCase):

    def test_final_pitufos_filter_removes_only_es_variant(self):
        lines = ["#EXTM3U"] + (
            entry("pitufos.es", "Infantiles", "Los Pitufos [Pluto ES]", "https://kids.example/pitufos-es.m3u8")
            + entry("pitufos.latam", "Infantiles", "Los Pitufos", "https://kids.example/pitufos-latam.m3u8")
        )
        output = quitar_los_pitufos_es(lines)
        names = [line.split(",", 1)[1] for line in output if line.startswith("#EXTINF")]
        urls = [line for line in output if line.startswith("https://")]
        self.assertEqual(names, ["Los Pitufos"])
        self.assertEqual(urls, ["https://kids.example/pitufos-latam.m3u8"])


class AuditIdentityRegressionTests(unittest.TestCase):

    def test_identity_audit_matches_caracol_country_suffix_when_source_adds_id(self):
        before = {"id": "", "tvg_name": "", "name": "Caracol | CO"}
        after = {"id": "123", "tvg_name": "Caracol", "name": "Caracol"}
        name_to_ids = {"caracol": {"123"}}
        self.assertEqual(
            identity_key(before, name_to_ids),
            identity_key(after, name_to_ids),
        )
        self.assertEqual(identity_key(before, name_to_ids), "id:123")

    def test_v2_base_and_nested_option_share_the_same_audit_identity(self):
        self.assertEqual(
            channel_name_key("Las Estrellas HD (Nacional)[V2]"),
            channel_name_key("Las Estrellas HD (Nacional)[V2] [Opción 2]"),
        )

    def test_identity_audit_matches_channel_when_source_adds_tvg_id(self):
        before = {"id": "", "tvg_name": "C y G TV", "name": "C y G TV | CL"}
        after = {"id": "1626", "tvg_name": "C y G TV", "name": "C y G TV | CL"}
        name_to_ids = {"cygtv": {"1626"}}
        self.assertEqual(
            identity_key(before, name_to_ids),
            identity_key(after, name_to_ids),
        )
        self.assertEqual(identity_key(before, name_to_ids), "id:1626")


class AlternativeGroupingRegressionTests(unittest.TestCase):
    def test_final_renumber_repairs_missing_option_two_without_changing_urls(self):
        lines = [
            '#EXTINF:-1 tvg-id="barca24h" group-title="Deportes",Barça 24H',
            "https://stream.example/main.m3u8",
            '#EXTINF:-1 tvg-id="barca24h" group-title="Deportes",Barça 24H (OPCIÓN 3)',
            "https://stream.example/backup.m3u8",
        ]
        result = ap.renumerar_alternativas_consecutivas(lines)
        self.assertIn(",Barça 24H (OPCIÓN 2)", result[2])
        self.assertEqual(result[1], "https://stream.example/main.m3u8")
        self.assertEqual(result[3], "https://stream.example/backup.m3u8")

    def test_nested_option_suffixes_are_regrouped_with_sequential_labels(self):
        lines = ["#EXTM3U"]
        lines += entry("", "Infantiles", "Nick JR SD", "https://nick.example/one.m3u8")
        lines += entry("", "Infantiles", "Nick JR SD [Opción 3]", "https://nick.example/three.m3u8")
        lines += entry("", "Infantiles", "Nick JR SD (Opc.1) [Opción 2]", "https://nick.example/two.m3u8")

        output = _group_and_label_alternatives(lines, {})
        names = [
            ap.extraer_nombre(line)
            for line in output
            if line.startswith("#EXTINF")
        ]
        self.assertEqual(
            names,
            ["Nick JR SD", "Nick JR SD [Opción 2]", "Nick JR SD [Opción 3]"],
        )

    def test_babytv_parenthetical_opc_suffix_groups_with_base(self):
        lines = ["#EXTM3U"]
        lines += entry("", "Infantiles", "Baby TV", "https://a.example/babytv.m3u8")
        lines += entry("", "Infantiles", "Baby TV [Opción 2]", "https://b.example/babytv.m3u8")
        lines += entry("", "Infantiles", "Baby TV(Opc.2)", "https://c.example/babytv.m3u8")

        output = _group_and_label_alternatives(lines, {})
        names = [
            ap.extraer_nombre(line)
            for line in output
            if line.startswith("#EXTINF")
        ]

        self.assertEqual(
            names,
            ["Baby TV", "Baby TV [Opción 2]", "Baby TV [Opción 3]"],
        )

    def test_distinct_cartoonito_opc_variants_are_not_collapsed(self):
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="Cartoonito HD (Opc.3)" group-title="Infantiles",Cartoonito HD (Opc.3)',
            "https://cartoonito.example/opc3.m3u8",
            '#EXTINF:-1 tvg-name="Cartoonito HD (Opc.3)" group-title="Infantiles",Cartoonito HD (Opc.4)',
            "https://cartoonito.example/opc4.m3u8",
        ]
        output = _group_and_label_alternatives(lines, {})
        names = [line.split(",", 1)[1] for line in output if line.startswith("#EXTINF")]
        urls = [line for line in output if line.startswith("https://")]
        self.assertIn("Cartoonito HD (Opc.3)", names)
        self.assertIn("Cartoonito HD (Opc.4)", names)
        self.assertNotIn("Cartoonito HD (Opc.3) [Opción 2]", names)
        self.assertEqual(
            set(urls),
            {
                "https://cartoonito.example/opc3.m3u8",
                "https://cartoonito.example/opc4.m3u8",
            },
        )

    def test_same_visible_cygtvcl_name_groups_when_tvg_name_differs(self):
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="CYGTVCL principal" group-title="CHILE",CYGTVCL',
            "https://cygtvcl.example/primary.m3u8",
            '#EXTINF:-1 tvg-name="CYGTVCL alternativa" group-title="CHILE",CYGTVCL',
            "https://cygtvcl.example/alternative.m3u8",
        ]
        output = _group_and_label_alternatives(lines, {})
        entries = [
            (index, line)
            for index, line in enumerate(output)
            if line.startswith("#EXTINF")
        ]
        self.assertEqual(
            [line.split(",", 1)[1] for _, line in entries],
            ["CYGTVCL", "CYGTVCL [Opción 2]"],
        )
        self.assertEqual(entries[1][0] - entries[0][0], 2)
        tvg_names = {
            re.search(r'tvg-name="([^"]+)"', line).group(1)
            for _, line in entries
        }
        self.assertEqual(len(tvg_names), 1)


    def test_hd_sd_variants_are_not_grouped_as_alternatives(self):
        lines = ["#EXTM3U"] + (
            entry("", "Películas", "Cine Marvel", "https://cine.example/sd.m3u8")
            + entry("", "Películas", "Cine Marvel HD", "https://cine.example/hd.m3u8")
        )
        output = _group_and_label_alternatives(lines, {})
        names = [ap.extraer_nombre(line) for line in output if line.startswith("#EXTINF")]
        self.assertEqual(names, ["Cine Marvel", "Cine Marvel HD"])

    def test_hd_resolution_names_keep_distinct_sync_identity(self):
        cases = [
            ("El Chavo del 8", "El Chavo del 8 HD"),
            ("Malcolm", "Malcolm HD"),
            ("Cine Acción", "Cine Acción HD"),
            ("Cine Acción Sagas", "Cine Acción Sagas HD"),
            ("Cine Comedia 1", "Cine Comedia 1 HD"),
            ("Cine Comedia 2", "Cine Comedia 2 HD"),
            ("Cine Terror", "Cine Terror HD"),
            ("Cine Terror Sagas", "Cine Terror Sagas HD"),
            ("Cine Zombis", "Cine Zombis HD"),
            ("Cine Ficción/Fantasía 2", "Cine Ficción/Fantasía 2 HD"),
            ("Cine Ficción/Fantasía", "Cine Ficción/Fantasía HD"),
            ("Cine Romance", "Cine Romance HD"),
            ("Cine Marvel", "Cine Marvel HD"),
            ("Cine Infantil", "Cine Infantil HD"),
        ]
        for normal, hd in cases:
            normal_extinf = f'#EXTINF:-1 tvg-name="{normal}" group-title="Cine",{normal}'
            # La fuente puede repetir el tvg-name base aunque el nombre visible sea HD.
            hd_extinf = f'#EXTINF:-1 tvg-name="{normal}" group-title="Cine",{hd}'
            self.assertNotEqual(
                _identity({"extinf": normal_extinf, "url": "https://external.example/normal.m3u8"}),
                _identity({"extinf": hd_extinf, "url": "https://external.example/hd.m3u8"}),
            )

    def test_visible_resolution_wins_over_stale_tvg_name(self):
        lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="Cine Marvel" group-title="Cine",Cine Marvel',
            "https://cine.example/marvel.m3u8",
            '#EXTINF:-1 tvg-name="Cine Marvel" group-title="Cine",Cine Marvel HD',
            "https://cine.example/marvel-hd.m3u8",
        ]
        output = _group_and_label_alternatives(lines, {})
        names = [ap.extraer_nombre(line) for line in output if line.startswith("#EXTINF")]
        self.assertEqual(names, ["Cine Marvel", "Cine Marvel HD"])

    def test_alternative_group_anchors_at_first_historical_url(self):
        lines = ["#EXTM3U"] + (
            entry("espn2", "ESPN", "ESPN 2 [Opción 2]", "https://sports.example/espn2-alt.m3u8")
            + entry("espn3", "ESPN", "ESPN 3", "https://sports.example/espn3.m3u8")
            + entry("espn2", "ESPN", "ESPN 2", "https://sports.example/espn2-main.m3u8")
        )
        output = _group_and_label_alternatives(lines, {})
        names = [ap.extraer_nombre(line) for line in output if line.startswith("#EXTINF")]
        self.assertEqual(names, ["ESPN 2", "ESPN 2 [Opción 2]", "ESPN 3"])

    def test_orphan_option_is_promoted_when_resolution_sibling_exists(self):
        lines = ["#EXTM3U"] + (
            entry("344", "ESPN", "ESPN 2 [Opción 2]", "https://sports.example/espn2.m3u8")
            + entry("3746", "ESPN", "ESPN 2 HD", "https://sports.example/espn2-hd.m3u8")
        )
        output = _group_and_label_alternatives(lines, {})
        names = [ap.extraer_nombre(line) for line in output if line.startswith("#EXTINF")]
        self.assertEqual(names, ["ESPN 2", "ESPN 2 HD"])

    def test_exact_url_keeps_historical_position_when_tvg_id_changes(self):
        main_url = "https://sports.example/espn2-main.m3u8"
        alt_url = "https://sports.example/espn2-alt.m3u8"
        lines = ["#EXTM3U"] + (
            entry("", "ESPN", "ESPN 2", main_url)
            + entry("espn3", "ESPN", "ESPN 3", "https://sports.example/espn3.m3u8")
            + entry("3746", "ESPN", "ESPN 2 HD [Opción 3]", alt_url)
        )
        source = candidate("3746", "ESPN", "ESPN 2 HD", main_url, source=ap.FUENTES_PLUTO[0])
        output, _ = reconcile_lines(lines, [source])
        main_index = output.index(main_url)
        extinf_index = max(i for i in range(main_index) if output[i].startswith("#EXTINF"))
        self.assertEqual(ap.extraer_nombre(output[extinf_index]), "ESPN 2 HD")
        self.assertLess(main_index, output.index("https://sports.example/espn3.m3u8"))

    def test_identity_audit_prefers_explicit_id_when_visible_name_has_multiple_ids(self):
        name_to_ids = {"espn2": {"344", "3746"}, "espn2hd": {"344", "3746"}}
        original = {"id": "3746", "name": "ESPN 2", "tvg_name": "ESPN 2", "url": "https://sports.example/espn2.m3u8"}
        updated = {"id": "3746", "name": "ESPN 2 HD", "tvg_name": "ESPN 2 HD", "url": "https://sports.example/espn2-new.m3u8"}
        alternative = {"id": "344", "name": "ESPN 2", "tvg_name": "ESPN 2", "url": "https://sports.example/espn2-alt.m3u8"}
        self.assertEqual(identity_key(original, name_to_ids), identity_key(updated, name_to_ids))
        self.assertNotEqual(identity_key(original, name_to_ids), identity_key(alternative, name_to_ids))

class PlutoCompetitionEditorialDestinationTests(unittest.TestCase):
    def test_principal_classifier_locks_editorial_competition_franchises(self):
        for name in (
            "Survivor México",
            "Dog el cazarrecompensas",
            "MasterChef México",
            "MasterChef Colombia",
            "MasterChef Argentina",
            "Hell's Kitchen",
            "Robot Wars by MECH+ – Pluto TV",
        ):
            with self.subTest(name=name):
                self.assertEqual(ap.categoria_forzada_por_nombre(name), "Competencia")

    def test_competition_franchises_override_pluto_reality_category(self):
        categories = ["Competencia", "Reality", "Comedia"]
        cases = [
            ("Survivor México", "Reality"),
            ("Dog el cazarrecompensas", "Reality"),
            ("MasterChef México", "Reality"),
            ("MasterChef Colombia", "Reality"),
            ("Hell's Kitchen", "Reality"),
            ("MasterChef Argentina", "Reality"),
            ("Robot Wars by MECH+ – Pluto TV", "Italia"),
            ("Wipeout", "Comedia"),
        ]
        for name, source_category in cases:
            with self.subTest(name=name):
                channel = {
                    "categoria": source_category,
                    "nombre": name,
                    "url": "https://example.pluto.tv/channel/master.m3u8",
                }
                self.assertEqual(
                    _destination(ap.FUENTES_PLUTO[0], channel, categories),
                    "Competencia",
                )

    def test_pluto_sync_moves_existing_competition_channel_out_of_reality(self):
        channel_id = "5f9992c685a2a80007fa414a"
        name = "Dog el cazarrecompensas"
        # La maestra real ya contiene Competencia; el fixture debe reflejarlo
        # para probar una reclasificación, no la creación de una carpeta.
        base = ["#EXTM3U"] + entry(
            "competition.seed",
            "Competencia",
            "Canal de competencia existente",
            "https://existing.example/competition.m3u8",
        ) + entry(
            channel_id,
            "Reality",
            name,
            f"https://old.example/channel/{channel_id}/master.m3u8",
        )
        source = [
            candidate(
                channel_id,
                "Reality",
                name,
                f"https://new.example/channel/{channel_id}/master.m3u8",
                source=ap.FUENTES_PLUTO[0],
            )
        ]
        output, stats = reconcile_lines(base, source)
        matching = [
            line for line in output
            if line.startswith("#EXTINF") and f'tvg-id="{channel_id}"' in line
        ]
        self.assertEqual(len(matching), 1)
        self.assertIn('group-title="Competencia"', matching[0])
        self.assertIn(
            f"https://new.example/channel/{channel_id}/master.m3u8",
            output,
        )
        self.assertEqual(stats["categorias_movidas"], 1)


class RTVEInformativosDestinationTests(unittest.TestCase):
    def test_rtve_24_horas_stays_in_informativos_even_when_source_says_spain(self):
        categories = ["Noticieros", "España"]
        main_channel = {
            "categoria": "España",
            "nombre": "RTVE Canal 24 Horas (España)",
            "url": "https://ztnr.rtve.es/ztnr/1694255.m3u8",
        }
        iptvsv_channel = {
            "categoria": "España",
            "nombre": "24h",
            "url": "https://rtvelivestream.rtve.es/rtvesec/24h/24h_main_dvr.m3u8",
        }
        self.assertEqual(
            _destination("https://m3u.cl/lista/ES.m3u", main_channel, categories),
            "Noticieros",
        )
        self.assertEqual(
            _destination(ap.FUENTE_IPTVSV, iptvsv_channel, categories),
            "Noticieros",
        )


class IdentityMetadataEnrichmentTests(unittest.TestCase):
    def test_existing_display_name_keeps_identity_when_tvg_name_and_id_are_enriched(self):
        name_to_ids = {
            channel_name_key("RTVE Canal 24 Horas (España)"): {"514"},
            channel_name_key("RTVE24"): {"514"},
        }
        before = {
            "id": "",
            "tvg_name": "",
            "name": "RTVE Canal 24 Horas (España)",
            "url": "https://ztnr.rtve.es/ztnr/1694255.m3u8",
        }
        after = {
            "id": "514",
            "tvg_name": "RTVE24",
            "name": "RTVE Canal 24 Horas (España)",
            "url": "https://ztnr.rtve.es/ztnr/1694255.m3u8",
        }
        self.assertEqual(identity_key(before, name_to_ids), identity_key(after, name_to_ids))


class InformativosClassificationTests(unittest.TestCase):
    def test_iptvsv_priority_news_override_country_or_source_folder(self):
        categories = [
            "Noticieros", "Argentina", "España",
            "Entretenimiento", "Telemundo Noticias",
        ]
        cases = [
            ("Argentina", "TN 🇦🇷"),
            ("Entretenimiento", "CGTN Español"),
            ("Telemundo Noticias", "Telemundo Noticias Ahora"),
            ("España", "Euronews Español"),
            ("España", "RTVE Canal 24 Horas (España)"),
        ]
        for category, name in cases:
            with self.subTest(name=name):
                self.assertEqual(
                    ap.determinar_destino_iptvsv(category, name, categories),
                    "Noticieros",
                )


    def test_categorias_heredadas_se_mapean_a_carpetas_canonicas(self):
        categories = ["Noticieros", "Entretenimiento"]
        self.assertEqual(
            ap.determinar_destino_iptvsv("Informativos", "Canal genérico", categories),
            "Noticieros",
        )
        self.assertEqual(
            ap.determinar_destino_iptvsv("Tecnología", "Canal genérico", categories),
            "Entretenimiento",
        )
        self.assertEqual(
            ap.determinar_destino("Informativos", "Canal Noticias", None, categories),
            "Noticieros",
        )
        self.assertEqual(
            ap.determinar_destino("Tecnología", "Platzi TV", None, categories),
            "Entretenimiento",
        )
        self.assertEqual(
            ap.determinar_destino_pluto("Tecnología", "Platzi TV", categories),
            "Entretenimiento",
        )

    def test_integridad_iptvsv_acepta_alias_de_carpetas_eliminadas(self):
        channels = [
            {"categoria": "Informativos", "nombre": "Canal genérico", "url": "https://news.example/live.m3u8"},
            {"categoria": "Tecnología", "nombre": "Canal genérico", "url": "https://tech.example/live.m3u8"},
        ]
        result = ap.validar_integridad_iptvsv(
            ["#EXTM3U"],
            channels,
            ["Noticieros", "Entretenimiento"],
        )
        self.assertEqual(result["categorias_faltantes"], 0)


class IPTVSVConflictQuarantineTests(unittest.TestCase):
    def test_reclassifier_does_not_choose_first_category_for_ambiguous_url(self):
        ambiguous_url = "https://source.example/shared/channel.m3u8"
        original = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="historic" group-title="Entretenimiento",Canal histórico',
            ambiguous_url,
        ]
        channels = [
            {"url": ambiguous_url, "categoria": "Argentina", "nombre": "Canal A"},
            {"url": ambiguous_url, "categoria": "Chile", "nombre": "Canal B"},
        ]
        output, moved, conflicts = ap.reclasificar_iptvsv_existente(
            original, channels, ["Argentina", "Chile", "Entretenimiento"]
        )
        self.assertEqual(output[1], original[1])
        self.assertEqual(moved, 0)
        self.assertEqual(conflicts, 1)

    def test_known_duplicate_url_with_conflicting_categories_is_quarantined(self):
        ambiguous_url = "https://183.giatvcdn.com/giatvplayout7/giatv-209474/playlist.m3u8"
        channels = [
            {"url": ambiguous_url, "categoria": "Anime", "nombre": "Delmi"},
            {"url": ambiguous_url, "categoria": "Infantiles", "nombre": "Laika Channel (ES)"},
        ]
        result = ap.validar_integridad_iptvsv(
            ["#EXTM3U"],
            channels,
            ["Anime", "Infantiles", "Noticieros"],
        )
        self.assertEqual(channels, [])
        self.assertEqual(result["conflictos_fuente"], 0)
        self.assertEqual(result["urls_cuarentena"], 2)

    def test_unlisted_conflicting_url_is_quarantined_without_blocking_source(self):
        ambiguous_url = "https://source.example/shared/channel.m3u8"
        channels = [
            {"url": ambiguous_url, "categoria": "Argentina", "nombre": "Canal A"},
            {"url": ambiguous_url, "categoria": "Chile", "nombre": "Canal B"},
            {"url": "https://source.example/valid.m3u8", "categoria": "Anime", "nombre": "Anime válido"},
        ]
        original_lines = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="historic" group-title="Entretenimiento",Canal histórico',
            ambiguous_url,
        ]
        result = ap.validar_integridad_iptvsv(
            original_lines,
            channels,
            ["Anime", "Entretenimiento", "Noticieros"],
        )
        self.assertEqual([item["url"] for item in channels], ["https://source.example/valid.m3u8"])
        self.assertEqual(result["conflictos_fuente"], 1)
        self.assertEqual(result["urls_cuarentena"], 2)
        self.assertIn("group-title=\"Entretenimiento\"", original_lines[1])




class SourceTaggedAlternativeTests(unittest.TestCase):
    def test_byd4rking_primary_precedes_buddychewchew_options_and_keeps_region_ids(self):
        from sincronizar_complementos import _group_and_label_alternatives
        base_id = "aaaaaaaaaaaaaaaaaaaaaaaa"
        dk_id = "bbbbbbbbbbbbbbbbbbbbbbbb"
        base_url = f"https://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/v2/stitch/hls/channel/{base_id}/master.m3u8?jwt=base"
        us_url = f"https://jmp2.uk/plu-{base_id}.m3u8"
        dk_url = f"https://jmp2.uk/plu-{dk_id}.m3u8"
        other_url = "https://other.example/live.m3u8"
        lines = [
            "#EXTM3U",
            f'#EXTINF:-1 tvg-id="{base_id}" tvg-name="Monster Jam" tvg-source="ByD4rking" group-title="Competencia",Monster Jam',
            "#SOURCE: ByD4rking - lista propia", base_url,
            '#EXTINF:-1 tvg-id="other.id" group-title="Competencia",Otro canal', other_url,
            f'#EXTINF:-1 tvg-id="{base_id}" tvg-name="Monster Jam OPCION 2" tvg-source="BuddyChewChew" tvg-source-list="plutotv_us.m3u" group-title="Competencia",Monster Jam OPCIÓN 2',
            "#SOURCE: BuddyChewChew | plutotv_us.m3u | Pluto US", us_url,
            f'#EXTINF:-1 tvg-id="{dk_id}" tvg-name="Monster Jam OPCION 3" tvg-source="BuddyChewChew" tvg-source-list="plutotv_dk.m3u" group-title="Competencia",Monster Jam OPCIÓN 3',
            "#SOURCE: BuddyChewChew | plutotv_dk.m3u | Pluto DK", dk_url,
        ]
        result = _group_and_label_alternatives(lines, {base_url: 10, us_url: 0, dk_url: 0})
        entries = [line for line in result if line.startswith("#EXTINF")]
        monster = [line for line in entries if "Monster Jam" in line]
        self.assertEqual([line.split(",", 1)[1] for line in monster], ["Monster Jam", "Monster Jam OPCIÓN 2", "Monster Jam OPCIÓN 3"])
        self.assertIn(f'tvg-id="{base_id}"', monster[0])
        self.assertIn(f'tvg-id="{base_id}"', monster[1])
        self.assertIn(f'tvg-id="{dk_id}"', monster[2])
        self.assertIn('tvg-source="ByD4rking"', monster[0])
        self.assertIn('tvg-source="BuddyChewChew"', monster[1])
        self.assertIn('tvg-source="BuddyChewChew"', monster[2])
        self.assertLess(result.index(monster[2]), result.index(next(line for line in entries if line.endswith(",Otro canal"))))

if __name__ == "__main__":
    unittest.main()

# Validación final sobre base main actualizada y reglas complementarias.

# Validar que una Opción N solo se normaliza si hay variante de resolución paralela.

# Comprobar orden por URL y nombres visibles de resolución.

# Trigger CI: comprobar el conjunto final de reglas.

class GlobalPlaylistSafeguardTests(unittest.TestCase):
    def _entry(self, category, name, url, channel_id="", logo=""):
        attrs = []
        if channel_id:
            attrs.append(f'tvg-id="{channel_id}"')
        attrs.append(f'group-title="{category}"')
        if logo:
            attrs.append(f'tvg-logo="{logo}"')
        return [f'#EXTINF:-1 {" ".join(attrs)},{name}', url]

    def test_logo_survives_stream_and_name_change_by_tvg_id(self):
        logo = "https://logos.example/original.png"
        original = ["#EXTM3U"] + self._entry(
            "Deportes", "Nombre original", "https://old.example/live.m3u8", "canal.id", logo
        )
        current = ["#EXTM3U"] + self._entry(
            "Deportes", "Nombre actualizado", "https://new.example/live.m3u8",
            "canal.id", "https://source.example/wrong.png"
        )
        output, _ = blindajes.blindar_logos(current, original)
        extinf = next(line for line in output if line.startswith("#EXTINF"))
        self.assertIn(f'tvg-logo="{logo}"', extinf)


    def test_new_channel_with_same_display_name_in_another_category_gets_no_logo(self):
        original = ["#EXTM3U"] + self._entry(
            "Deportes", "Canal Compartido", "https://old.example/sports.m3u8",
            logo="https://logos.example/sports.png"
        )
        current = ["#EXTM3U"] + self._entry(
            "Música", "Canal Compartido", "https://new.example/music.m3u8"
        )
        output, _ = blindajes.blindar_logos(current, original)
        extinf = next(line for line in output if line.startswith("#EXTINF"))
        self.assertNotIn("tvg-logo=", extinf)

    def test_new_channel_cannot_import_a_source_logo(self):
        original = ["#EXTM3U"] + self._entry(
            "Deportes", "Existente", "https://old.example/a.m3u8", "existente",
            "https://logos.example/existing.png"
        )
        current = original + self._entry(
            "Deportes", "Nuevo", "https://new.example/b.m3u8", "nuevo",
            "https://source.example/automatic.png"
        )
        output, stats = blindajes.blindar_logos(current, original)
        new_line = next(line for line in output if line.startswith("#EXTINF") and line.endswith(",Nuevo"))
        self.assertNotIn("tvg-logo=", new_line)
        self.assertEqual(stats["logos_fuente_retirados"], 1)

    def test_anime_is_restored_exactly_from_original_playlist(self):
        anime = self._entry(
            "Anime", "Dragon Ball Z", "https://anime.example/original.m3u8",
            "anime.dbz", "https://logos.example/dbz.png"
        )
        original = ["#EXTM3U"] + anime
        changed = ["#EXTM3U"] + self._entry(
            "Anime", "Dragon Ball Z HD", "https://anime.example/changed.m3u8",
            "anime.dbz", "https://logos.example/wrong.png"
        )
        output = blindajes.restaurar_categoria_bloqueada(changed, original, "Anime")
        anime_blocks = [
            block for block in blindajes._split_blocks(output)[1]
            if block["category_key"] == "anime"
        ]
        self.assertEqual(anime_blocks[0]["lines"], anime)

    def test_global_category_order_keeps_countries_at_the_end(self):
        categories = [
            "Noticieros", "Argentina 🇦🇷", "Anime", "CHILE", "Perú",
            "Competencia", "Infantiles", "Música", "Películas",
            "Entretenimiento", "Bolivia",
        ]
        sample = ["#EXTM3U"]
        for index, category in enumerate(categories):
            sample.extend(self._entry(
                category, f"Canal {category}", f"https://{index}.example/live.m3u8"
            ))
        output = blindajes.ordenar_categorias_definitivo(sample)
        actual = [block["category"] for block in blindajes._split_blocks(output)[1]]
        self.assertEqual(actual, [
            "CHILE", "Anime", "Competencia", "Infantiles",
            "Entretenimiento", "Películas",
            "Noticieros", "Música", "Argentina 🇦🇷", "Perú", "Bolivia",
        ])
        self.assertTrue(blindajes.validar_orden_categorias(output))

class AuthorizedLogoOverrideTests(unittest.TestCase):
    def test_only_the_two_authorized_logo_corrections_override_history(self):
        old = "https://logos.example/old.png"
        other = "https://logos.example/other.png"
        current = ["#EXTM3U"]
        current += [
            '#EXTINF:-1 tvg-id="tvn.local" group-title="CHILE" tvg-logo="https://source.example/wrong.png",TVN HD (LOCAL)',
            "https://streams.example/tvn.m3u8",
            '#EXTINF:-1 tvg-id="tvchile.1080" group-title="Entretenimiento Premium" tvg-logo="https://source.example/wrong.png",TV Chile (1080p) [Geo-blocked]',
            "https://streams.example/tvchile.m3u8",
            '#EXTINF:-1 tvg-id="other.id" group-title="Series" tvg-logo="https://source.example/wrong.png",Otro canal',
            "https://streams.example/other.m3u8",
        ]
        original = ["#EXTM3U"]
        original += [
            f'#EXTINF:-1 tvg-id="tvn.local" group-title="CHILE" tvg-logo="{old}",TVN HD (LOCAL)',
            "https://streams.example/tvn-old.m3u8",
            f'#EXTINF:-1 tvg-id="tvchile.1080" group-title="Entretenimiento Premium" tvg-logo="{old}",TV Chile (1080p) [Geo-blocked]',
            "https://streams.example/tvchile-old.m3u8",
            f'#EXTINF:-1 tvg-id="other.id" group-title="Series" tvg-logo="{other}",Otro canal',
            "https://streams.example/other.m3u8",
        ]
        output, stats = blindajes.blindar_logos(current, original)
        tvn = next(line for line in output if line.startswith("#EXTINF") and "TVN HD (LOCAL)" in line)
        tvchile = next(line for line in output if line.startswith("#EXTINF") and "TV Chile (1080p)" in line)
        other_line = next(line for line in output if line.startswith("#EXTINF") and line.endswith(",Otro canal"))
        self.assertIn(blindajes.LOGOS_AUTORIZADOS_POR_NOMBRE["TVN HD (LOCAL)"], tvn)
        self.assertIn(blindajes.LOGOS_AUTORIZADOS_POR_NOMBRE["TV Chile (1080p) [Geo-blocked]"], tvchile)
        self.assertIn(f'tvg-logo="{other}"', other_line)
        self.assertEqual(stats["logos_autorizados"], 2)


class ProtectedCompetitionPlacementTests(unittest.TestCase):
    CHANNELS = (
        "Survivor México",
        "Dog el cazarrecompensas",
        "MasterChef México",
        "MasterChef Colombia",
        "MasterChef Argentina",
        "Hell's Kitchen",
        "Robot Wars by MECH+",
    )

    CATEGORIES = [
        "CHILE", "Competencia", "Reality", "Entretenimiento",
        "México", "Colombia", "Argentina",
    ]

    def test_all_seven_franchises_have_a_fixed_competition_destination(self):
        for name in self.CHANNELS:
            with self.subTest(name=name):
                self.assertEqual(ap.categoria_forzada_por_nombre(name), "Competencia")
                self.assertEqual(
                    ap.determinar_destino("Reality", name, "mexico", self.CATEGORIES),
                    "Competencia",
                )
                self.assertEqual(
                    ap.determinar_destino_pluto("Reality", name, self.CATEGORIES),
                    "Competencia",
                )
                channel = {
                    "nombre": name,
                    "categoria": "Reality",
                    "url": "https://stream.test/live.m3u8",
                }
                self.assertEqual(
                    _destination(ap.FUENTES_PLUTO[0], channel, self.CATEGORIES),
                    "Competencia",
                )
                self.assertEqual(
                    _destination(ap.FUENTE_IPTVSV, channel, self.CATEGORIES),
                    "Competencia",
                )
                self.assertEqual(
                    ap.destino_especial_total_otros(name, "OTROS", self.CATEGORIES),
                    "Competencia",
                )
                self.assertEqual(
                    ap.destino_especial_total_otros(name, "Pluto TV", self.CATEGORIES),
                    "Competencia",
                )

    def test_legacy_reality_entries_are_repaired_without_changing_urls(self):
        lines = []
        for index, name in enumerate(self.CHANNELS):
            lines.extend([
                f'#EXTINF:-1 group-title="Reality",{name}',
                f"https://stream.test/channel-{index}.m3u8",
            ])
        repaired, moved = ap.forzar_categoria_competencia_protegida(lines)
        self.assertEqual(moved, len(self.CHANNELS))
        self.assertTrue(ap.validar_categoria_competencia_protegida(repaired))
        self.assertEqual(
            [line for line in repaired if line.startswith("https://")],
            [line for line in lines if line.startswith("https://")],
        )
        self.assertTrue(all(
            'group-title="Competencia"' in line
            for line in repaired if line.startswith("#EXTINF")
        ))

    def test_final_guard_rejects_a_protected_channel_outside_competencia(self):
        lines = [
            '#EXTINF:-1 group-title="Competencia",Survivor México',
            "https://stream.test/survivor.m3u8",
            '#EXTINF:-1 group-title="Reality",MasterChef Colombia',
            "https://stream.test/masterchef.m3u8",
        ]
        with self.assertRaisesRegex(RuntimeError, "BLINDAJE COMPETENCIA FALLIDO"):
            ap.validar_categoria_competencia_protegida(lines)


class PlutoAdditionalRegionRefreshTests(unittest.TestCase):
    def test_refreshes_unknown_market_jwt_from_its_own_official_catalog(self):
        from collections import defaultdict
        from unittest.mock import patch

        channel_id = "67a52c8397782f00081879aa"
        old_url = (
            "https://stitcher.pluto.tv/channel/"
            f"{channel_id}/master.m3u8?country=US&jwt=expired"
        )
        fresh_url = (
            "https://stitcher.pluto.tv/channel/"
            f"{channel_id}/master.m3u8?country=US&jwt=fresh"
        )

        class FakeClient:
            def ensure_session(self, *, force=False):
                self.forced = force

            def get_channels(self):
                return [{"id": channel_id, "name": "Canal de prueba"}]

            def build_stream_url(self, requested_id):
                self.asserted_id = requested_id
                return fresh_url

        fake_client = FakeClient()
        base = [
            "#EXTM3U",
            f'#EXTINF:-1 tvg-id="{channel_id}" group-title="Deportes",Canal de prueba',
            old_url,
        ]
        with patch.object(
            ap, "cargar_catalogo_pluto_propio",
            return_value=({}, {}, defaultdict(dict), 0, True),
        ), patch.object(
            ap, "_crear_cliente_pluto", return_value=fake_client
        ), patch.object(
            ap, "_probar_url_pluto", return_value={"ok": True}
        ):
            output, stats = ap.reemplazar_pluto_tercero_por_propio(base, None)

        self.assertIn(fresh_url, output)
        self.assertNotIn(old_url, output)
        self.assertEqual(stats["reemplazados"], 1)
        self.assertEqual(fake_client.forced, True)

