import unittest

from proteger_estado_editorial import validar_estado_editorial
from alimentar_principal import es_canal_competencia_protegido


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
        with self.assertRaisesRegex(RuntimeError, "eliminaron o cambiaron de categoría"):
            validar_estado_editorial(m3u((self.b, "u2")), m3u((moved, "u2")))

    def test_rejects_folder_reordering(self):
        anime = '#EXTINF:-1 tvg-id="anime" group-title="Anime" tvg-logo="anime.png",Anime'
        with self.assertRaisesRegex(RuntimeError, "orden de las carpetas"):
            validar_estado_editorial(
                m3u((self.a, "u1"), (anime, "u2")),
                m3u((anime, "u2"), (self.a, "u1")),
            )

    def test_rejects_reordering(self):
        with self.assertRaisesRegex(RuntimeError, "alteró el orden"):
            validar_estado_editorial(m3u((self.a, "u1"), (self.b, "u2")), m3u((self.b, "u2"), (self.a, "u1")))

    def test_rejects_logo_change(self):
        changed = self.a.replace("logo-a.png", "wrong.png")
        with self.assertRaisesRegex(RuntimeError, "modificó el logo"):
            validar_estado_editorial(m3u((self.a, "u1")), m3u((changed, "u2")))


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

    def test_region_suffix_is_not_a_different_channel_identity(self):
        before = m3u((
            '#EXTINF:-1 tvg-id="zoom" group-title="Entretenimiento" tvg-logo="zoom.png",Zoom Tecnológico Plus | CL',
            "https://old/zoom.m3u8",
        ))
        after = m3u((
            '#EXTINF:-1 tvg-id="zoom" group-title="Entretenimiento" tvg-logo="zoom.png",Zoom Tecnológico Plus',
            "https://fresh/zoom.m3u8",
        ))
        validar_estado_editorial(before, after)


    def test_brazilian_masterchef_remains_outside_forced_competition(self):
        self.assertFalse(es_canal_competencia_protegido("MasterChef Brasil Profissionais"))
        self.assertFalse(es_canal_competencia_protegido("Mais MasterChef Brasil"))
        self.assertTrue(es_canal_competencia_protegido("MasterChef"))


if __name__ == "__main__":
    unittest.main()
