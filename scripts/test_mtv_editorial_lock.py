import unittest

from scripts.alimentar_principal import categoria_forzada_por_nombre, parsear_m3u


class MTVEditorialLockTests(unittest.TestCase):
    def test_mtv_originals_permanece_en_competencia(self):
        self.assertEqual(categoria_forzada_por_nombre("MTV Originals"), "Competencia")

    def test_mtv_no_musicales_permanece_en_reality(self):
        nombres = (
            "MTV Teen Mom",
            "MTV Catfish TV Show",
            "MTV Embarazada a los 16",
            "MTV Reality",
            "MTV Jerseys",
            "MTV Vergüenza ajena",
        )
        for nombre in nombres:
            with self.subTest(nombre=nombre):
                self.assertEqual(categoria_forzada_por_nombre(nombre), "Reality")

    def test_senales_mtv_retiradas_no_se_reimportan_desde_fuentes(self):
        source = "\n".join((
            "#EXTM3U",
            '#EXTINF:-1 group-title="Música",MTV 80s',
            "https://example.test/mtv80s.m3u8",
            '#EXTINF:-1 group-title="Música",MTV 00s',
            "https://example.test/mtv00s.m3u8",
            '#EXTINF:-1 group-title="Música",Totalmusic Concerts (Internacional)',
            "https://example.test/totalmusic-concerts.m3u8",
            '#EXTINF:-1 group-title="Música",Totalmusic Dance (Internacional)',
            "https://example.test/totalmusic-dance.m3u8",
            '#EXTINF:-1 group-title="Música",MTV 90s',
            "https://example.test/mtv90s.m3u8",
        ))
        parsed_names = [item["nombre"] for item in parsear_m3u(source)]
        self.assertEqual(parsed_names, ["MTV 90s"])


if __name__ == "__main__":
    unittest.main()
