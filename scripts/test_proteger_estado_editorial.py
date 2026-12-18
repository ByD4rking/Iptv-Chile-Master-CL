import unittest

from proteger_estado_editorial import validar_estado_editorial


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


if __name__ == "__main__":
    unittest.main()
