import re
import unittest

from proteger_estado_editorial import (
    restaurar_categorias_historicas_por_url,
    validar_estado_editorial,
)
from alimentar_principal import (
    agrupar_alternativas_por_identidad,
    agrupar_familias_por_categoria,
    clave_familia_canal,
    es_canal_competencia_protegido,
    ordenar_musica,
)


def m3u(*entries):
    lines = ["#EXTM3U"]
    for extinf, url in entries:
        lines.extend([extinf, url])
    return lines


class EditorialSnapshotGuardTests(unittest.TestCase):
    def setUp(self):
        self.a = '#EXTINF:-1 tvg-id="a" group-title="CHILE" tvg-logo="logo-a.png",Canal A'
        self.b = '#EXTINF:-1 tvg-id="b" group-title="CHILE" tvg-logo="logo-b.png",Canal B'

    def test_allows_new_channels_and_stream_url_rotation(self):
        before = m3u((self.a, "https://old/a.m3u8"), (self.b, "https://old/b.m3u8"))
        new = '#EXTINF:-1 tvg-id="new" group-title="CHILE" tvg-logo="new.png",Nuevo'
        after = m3u(
            (self.a, "https://fresh/a.m3u8"),
            (new, "https://new/live.m3u8"),
            (self.b, "https://fresh/b.m3u8"),
        )
        result = validar_estado_editorial(before, after)
        self.assertEqual(result["canales_existentes"], 2)
        self.assertEqual(result["canales_nuevos"], 1)

    def test_rejects_removed_channel(self):
        with self.assertRaisesRegex(RuntimeError, "eliminaron"):
            validar_estado_editorial(m3u((self.a, "u1"), (self.b, "u2")), m3u((self.a, "u1")))

    def test_rejects_category_change(self):
        moved = self.b.replace('group-title="CHILE"', 'group-title="Anime"')
        with self.assertRaisesRegex(RuntimeError, "cambió de categoría"):
            validar_estado_editorial(m3u((self.b, "https://old/b.m3u8")), m3u((moved, "https://new/b.m3u8")))

    def test_rejects_folder_reordering(self):
        anime = '#EXTINF:-1 tvg-id="anime" group-title="Anime" tvg-logo="anime.png",Anime'
        with self.assertRaisesRegex(RuntimeError, "orden de las carpetas"):
            validar_estado_editorial(
                m3u((self.a, "u1"), (anime, "u2")),
                m3u((anime, "u2"), (self.a, "u1")),
            )

    def test_allows_family_grouping_order_in_country_folders(self):
        a = '#EXTINF:-1 tvg-id="ar-a" group-title="Argentina" tvg-logo="a.png",Canal A'
        b = '#EXTINF:-1 tvg-id="ar-b" group-title="Argentina" tvg-logo="b.png",Canal B'
        before = m3u((a, "https://old/a.m3u8"), (b, "https://old/b.m3u8"))
        after = m3u((b, "https://new/b.m3u8"), (a, "https://new/a.m3u8"))
        result = validar_estado_editorial(before, after)
        self.assertEqual(result["canales_existentes"], 2)

    def test_allows_orchestrator_order_in_entretenimiento_without_dropping_channels(self):
        a = '#EXTINF:-1 tvg-id="ent-a" group-title="Entretenimiento" tvg-logo="a.png",Canal A'
        b = '#EXTINF:-1 tvg-id="ent-b" group-title="Entretenimiento" tvg-logo="b.png",Canal B'
        before = m3u((a, "https://old/a.m3u8"), (b, "https://old/b.m3u8"))
        after = m3u((b, "https://new/b.m3u8"), (a, "https://new/a.m3u8"))
        result = validar_estado_editorial(before, after)
        self.assertEqual(result["canales_existentes"], 2)

    def test_rejects_reordering(self):
        with self.assertRaisesRegex(RuntimeError, "alteró el orden"):
            validar_estado_editorial(
                m3u((self.a, "u1"), (self.b, "u2")),
                m3u((self.b, "u2"), (self.a, "u1")),
            )

    def test_rejects_logo_change(self):
        changed = self.a.replace("logo-a.png", "wrong.png")
        with self.assertRaisesRegex(RuntimeError, "modificó el logo"):
            validar_estado_editorial(m3u((self.a, "u1")), m3u((changed, "u2")))

    def test_allows_adding_missing_logo_to_robot_channel_in_competencia(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="robot-channel" group-title="Competencia",Robot Combat',
            "https://old/robot.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="robot-channel" tvg-logo="robot.png" group-title="Competencia",Robot Combat',
            "https://new/robot.m3u8",
        ))
        result = validar_estado_editorial(before, after)
        self.assertEqual(result["canales_existentes"], 1)

    def test_rejects_replacing_existing_robot_logo(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="robot-channel" group-title="Competencia" tvg-logo="original.png",Robot Combat',
            "https://old/robot.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="robot-channel" group-title="Competencia" tvg-logo="changed.png",Robot Combat',
            "https://new/robot.m3u8",
        ))
        with self.assertRaisesRegex(RuntimeError, "modificó el logo"):
            validar_estado_editorial(before, after)

    def test_does_not_allow_adding_missing_logo_to_non_robot_channel(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="channel" group-title="Competencia",Fear Factor',
            "https://old/channel.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="channel" group-title="Competencia" tvg-logo="logo.png",Fear Factor',
            "https://new/channel.m3u8",
        ))
        with self.assertRaisesRegex(RuntimeError, "modificó el logo"):
            validar_estado_editorial(before, after)

    def test_option_suffix_with_and_without_accent_is_same_identity(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="wipeout" group-title="Competencia" tvg-logo="wipe.png",Wipe Out [Opción 3]',
            "https://old/wipe.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="wipeout" group-title="Competencia" tvg-logo="wipe.png",Wipe Out [OPCION 3]',
            "https://fresh/wipe.m3u8",
        ))
        validar_estado_editorial(before, after)

    def test_region_suffix_and_decorative_symbol_do_not_change_identity(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="zoom" group-title="Entretenimiento" tvg-logo="zoom.png",Zoom Tecnologico Plus | CL',
            "https://old/zoom.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="zoom" group-title="Entretenimiento" tvg-logo="zoom.png",Zoom Tecnologico Plus ✪ | CL',
            "https://fresh/zoom.m3u8",
        ))
        validar_estado_editorial(before, after)

    def test_id_enrichment_and_name_format_change_are_not_false_deletions(self):
        before = m3u((
            '#EXTINF:-1 group-title="Entretenimiento" tvg-logo="latele.png",LA TELE HD',
            "https://old/latele.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="latele.py" group-title="Entretenimiento" tvg-logo="latele.png",LA TELE HD',
            "https://new/latele.m3u8",
        ))
        validar_estado_editorial(before, after)

    def test_same_id_allows_display_name_update(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="channel-1" group-title="Entretenimiento" tvg-logo="logo.png",Nombre Antiguo',
            "https://old/channel.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="channel-1" group-title="Entretenimiento" tvg-logo="logo.png",Nombre Nuevo',
            "https://new/channel.m3u8",
        ))
        validar_estado_editorial(before, after)

    def test_distinct_tvg_id_option_is_not_hidden_by_same_display_name(self):
        base = '#EXTINF:-1 tvg-id="wipeout-a" group-title="Competencia" tvg-logo="wipe.png",Wipe Out'
        third = '#EXTINF:-1 tvg-id="wipeout-b" group-title="Competencia" tvg-logo="wipe.png",Wipe Out [Opción 3]'
        with self.assertRaisesRegex(RuntimeError, "Wipe Out|wipe out"):
            validar_estado_editorial(
                m3u((base, "https://old/a.m3u8"), (third, "https://old/b.m3u8")),
                m3u((base, "https://new/a.m3u8")),
            )

    def test_shared_tvg_id_does_not_mix_distinct_channel_names(self):
        before = m3u(
            ('#EXTINF:-1 tvg-id="latele.py" group-title="Entretenimiento" tvg-logo="a.png",LA TELE HD', "https://old/la-tele.m3u8"),
            ('#EXTINF:-1 tvg-id="latele.py" group-title="Paraguay" tvg-logo="b.png",Latele HD', "https://old/latele.m3u8"),
        )
        after = m3u(
            ('#EXTINF:-1 tvg-id="latele.py" group-title="Entretenimiento" tvg-logo="a.png",LA TELE HD', "https://new/la-tele.m3u8"),
            ('#EXTINF:-1 tvg-id="latele.py" group-title="Paraguay" tvg-logo="b.png",Latele HD', "https://new/latele.m3u8"),
        )
        result = validar_estado_editorial(before, after)
        self.assertEqual(result["canales_existentes"], 2)

    def test_mexico_region_suffix_does_not_change_channel_identity(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="wipeout" group-title="Competencia" tvg-logo="wipe.png",Wipe Out | MX',
            "https://old/wipeout.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="wipeout" group-title="Competencia" tvg-logo="wipe.png",Wipe Out',
            "https://new/wipeout.m3u8",
        ))
        validar_estado_editorial(before, after)

    def test_authorized_category_alias_informativos_to_noticieros_is_preserved(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="news-1" group-title="Informativos" tvg-logo="news.png",Canal Noticias',
            "https://old/news.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="news-1" group-title="Noticieros" tvg-logo="news.png",Canal Noticias',
            "https://new/news.m3u8",
        ))
        validar_estado_editorial(before, after)

    def test_url_category_restorer_does_not_undo_authorized_folder_rename(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="news-1" group-title="Informativos",Canal Noticias',
            "https://stream.example/news.m3u8",
        ))
        current = m3u((
            '#EXTINF:-1 tvg-id="news-1" group-title="Noticieros",Canal Noticias',
            "https://stream.example/news.m3u8",
        ))
        restored, stats = restaurar_categorias_historicas_por_url(before, current)
        extinf = next(line for line in restored if line.startswith("#EXTINF"))
        self.assertIn('group-title="Noticieros"', extinf)
        self.assertEqual(stats["categorias_restauradas_por_url"], 0)

    def test_restores_historical_category_for_unchanged_url(self):
        old = m3u((
            '#EXTINF:-1 tvg-id="latele.py" group-title="Paraguay",Latele HD',
            "https://stream.example/latele.m3u8",
        ))
        moved = m3u((
            '#EXTINF:-1 tvg-id="latele.py" group-title="Entretenimiento",Latele HD',
            "https://stream.example/latele.m3u8",
        ))
        restored, stats = restaurar_categorias_historicas_por_url(old, moved)
        extinf = next(line for line in restored if line.startswith("#EXTINF"))
        self.assertIn('group-title="Paraguay"', extinf)
        self.assertEqual(stats["categorias_restauradas_por_url"], 1)
        validar_estado_editorial(old, restored)

    def test_family_grouping_consolidates_split_country_category_and_appends_new_family(self):
        original = m3u(
            ('#EXTINF:-1 group-title="Argentina",Canal A', "https://x/a.m3u8"),
            ('#EXTINF:-1 group-title="Argentina",Canal B', "https://x/b.m3u8"),
            ('#EXTINF:-1 group-title="Brasil",Canal BR', "https://x/br.m3u8"),
        )
        current = m3u(
            ('#EXTINF:-1 group-title="Argentina",Canal Nuevo', "https://x/new.m3u8"),
            ('#EXTINF:-1 group-title="Brasil",Canal BR', "https://x/br.m3u8"),
            ('#EXTINF:-1 group-title="Argentina",Canal A', "https://x/a.m3u8"),
            ('#EXTINF:-1 group-title="Argentina",Canal B', "https://x/b.m3u8"),
        )
        result = agrupar_familias_por_categoria(current, original)
        entries = [
            (re.search(r'group-title="([^"]+)"', line).group(1), line.split(",", 1)[1])
            for line in result
            if line.startswith("#EXTINF")
        ]
        self.assertEqual(
            entries,
            [
                ("Argentina", "Canal A"),
                ("Argentina", "Canal B"),
                ("Argentina", "Canal Nuevo"),
                ("Brasil", "Canal BR"),
            ],
        )

    def test_options_are_renumbered_locally_after_category_restore(self):
        source = m3u(
            ('#EXTINF:-1 tvg-id="latele.py" group-title="Entretenimiento",LA TELE HD', "https://x/latele-1.m3u8"),
            ('#EXTINF:-1 tvg-id="latele.py" group-title="Entretenimiento",LA TELE HD [Opción 4]', "https://x/latele-2.m3u8"),
        )
        result = agrupar_alternativas_por_identidad(source)
        names = [
            line.split(",", 1)[1]
            for line in result
            if line.startswith("#EXTINF")
        ]
        self.assertEqual(names, ["LA TELE HD", "LA TELE HD [Opción 2]"])

    def test_music_order_is_mtv_then_totalmusic_then_vevo(self):
        source = m3u(
            ('#EXTINF:-1 group-title="Música",Vevo Pop', "https://x/vevo-pop.m3u8"),
            ('#EXTINF:-1 group-title="Música",Canal Local', "https://x/local.m3u8"),
            ('#EXTINF:-1 group-title="Música",MTV', "https://x/mtv.m3u8"),
            ('#EXTINF:-1 group-title="Música",Totalmusic (Internacional)', "https://x/total.m3u8"),
            ('#EXTINF:-1 group-title="Música",VEVO Latino', "https://x/vevo-latino.m3u8"),
        )
        result = ordenar_musica(source)
        names = [
            line.split(",", 1)[1]
            for line in result
            if line.startswith("#EXTINF") and 'group-title="Música"' in line
        ]
        self.assertEqual(
            names,
            [
                "MTV",
                "Totalmusic (Internacional)",
                "Vevo Pop",
                "VEVO Latino",
                "Canal Local",
            ],
        )

    def test_competencia_family_key_normalizes_option_resolution_and_wipeout_alias(self):
        self.assertEqual(
            clave_familia_canal("Monster Jam [OPCIÓN 3] (720p)"),
            clave_familia_canal("Monster Jam"),
        )
        self.assertEqual(
            clave_familia_canal("American Gladiators OPCIÓN 3"),
            clave_familia_canal("American Gladiators"),
        )
        self.assertEqual(
            clave_familia_canal("Wipeout [Opción 3]"),
            clave_familia_canal("Wipe Out"),
        )

    def test_competencia_restores_historical_family_order(self):
        original = m3u(
            ('#EXTINF:-1 tvg-id="ninja" group-title="Competencia" tvg-logo="n.png",American Ninja Warrior', "https://x/ninja.m3u8"),
            ('#EXTINF:-1 tvg-id="pluto" group-title="Competencia" tvg-logo="p.png",Pluto TV Competencias', "https://x/pluto.m3u8"),
            ('#EXTINF:-1 tvg-id="wipe" group-title="Competencia" tvg-logo="w.png",Wipe Out', "https://x/wipe.m3u8"),
            ('#EXTINF:-1 tvg-id="robot" group-title="Competencia" tvg-logo="r.png",Robot Wars by MECH+', "https://x/robot.m3u8"),
            ('#EXTINF:-1 tvg-id="fear" group-title="Competencia" tvg-logo="f.png",Fear Factor', "https://x/fear.m3u8"),
        )
        reordered = m3u(
            ('#EXTINF:-1 tvg-id="ninja" group-title="Competencia" tvg-logo="n.png",American Ninja Warrior', "https://x/ninja.m3u8"),
            ('#EXTINF:-1 tvg-id="robot" group-title="Competencia" tvg-logo="r.png",Robot Wars by MECH+', "https://x/robot.m3u8"),
            ('#EXTINF:-1 tvg-id="fear" group-title="Competencia" tvg-logo="f.png",Fear Factor', "https://x/fear.m3u8"),
            ('#EXTINF:-1 tvg-id="pluto" group-title="Competencia" tvg-logo="p.png",Pluto TV Competencias', "https://x/pluto.m3u8"),
            ('#EXTINF:-1 tvg-id="wipe" group-title="Competencia" tvg-logo="w.png",Wipe Out', "https://x/wipe.m3u8"),
        )
        result = agrupar_familias_por_categoria(reordered, original)
        names = [
            line.split(",", 1)[1]
            for line in result
            if line.startswith("#EXTINF") and 'group-title="Competencia"' in line
        ]
        self.assertEqual(
            names,
            [
                "American Ninja Warrior",
                "Pluto TV Competencias",
                "Wipe Out",
                "Robot Wars by MECH+",
                "Fear Factor",
            ],
        )

    def test_competition_franchises_remain_in_competencia(self):
        for name in (
            "Wipe Out",
            "American Ninja Warrior",
            "Ninja Warrior",
            "Desafío Super Humanos",
            "American Gladiators",
            "Shark Tank México",
            "Minuto Para Ganar",
            "Escape Perfecto",
            "Monster Jam",
            "WWE NXT",
            "Robot Wars",
        ):
            with self.subTest(name=name):
                self.assertTrue(es_canal_competencia_protegido(name))

    def test_brazilian_masterchef_remains_outside_forced_competition(self):
        self.assertFalse(es_canal_competencia_protegido("MasterChef Brasil Profissionais"))
        self.assertFalse(es_canal_competencia_protegido("Mais MasterChef Brasil"))
        self.assertTrue(es_canal_competencia_protegido("MasterChef"))


if __name__ == "__main__":
    unittest.main()
