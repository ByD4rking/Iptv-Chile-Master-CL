import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alimentar_principal as ap


def bloque(nombre, categoria, url, display=None, source_list=None):
    extinf = f'#EXTINF:-1 tvg-name="{nombre}" group-title="{categoria}"'
    if source_list:
        extinf += f' tvg-source-list="{source_list}"'
    extinf += f',{display or nombre}'
    return [extinf, url]


def entradas(lineas):
    resultado = []
    for i, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        grupo = re.search(r'group-title="([^"]*)"', linea, re.I)
        nombre = re.search(r'tvg-name="([^"]*)"', linea, re.I)
        display = linea.split(",", 1)[1].strip() if "," in linea else ""
        resultado.append({
            "grupo": grupo.group(1) if grupo else "",
            "nombre": nombre.group(1) if nombre else display,
            "display": display,
        })
    return resultado


class MusicOrderTests(unittest.TestCase):
    def test_mtv_hd_moves_to_music_and_is_limited_to_three(self):
        lines = ["#EXTM3U"]
        lines += bloque("MTV 00s", "Música", "https://example.com/mtv-00s")
        lines += bloque(
            "VEVO Latino (Internacional)",
            "Música",
            "https://example.com/vevo-latino",
        )
        lines += bloque(
            "Vevo Pop",
            "Música",
            "https://example.com/vevo-pop",
            source_list="pluto/output/playlists/pluto_us.m3u",
        )
        lines += bloque("Totalmusic", "Música", "https://example.com/totalmusic")
        lines += bloque("Canal Retro", "Música", "https://example.com/retro")
        lines += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-1")
        lines += bloque(
            "MTV HD",
            "Entretenimiento Premium",
            "https://example.com/mtv-hd-2",
            display="MTV HD [Opción 2]",
        )
        lines += bloque(
            "MTV HD",
            "Entretenimiento Premium",
            "https://example.com/mtv-hd-3",
            display="MTV HD [Opción 3]",
        )
        lines += bloque(
            "MTV HD",
            "Entretenimiento Premium",
            "https://example.com/mtv-hd-4",
            display="MTV HD [Opción 4]",
        )
        lines += bloque(
            "MTV HD",
            "Entretenimiento Premium",
            "https://example.com/mtv-hd-5",
            display="MTV HD [Opción 5]",
        )
        lines += bloque("Azteca Uno", "Entretenimiento Premium", "https://example.com/azteca")

        result = ap.ordenar_musica_y_mover_mtv_hd(lines)
        parsed = entradas(result)
        music = [item for item in parsed if item["grupo"] == "Música"]
        premium = [item for item in parsed if item["grupo"] == "Entretenimiento Premium"]

        self.assertEqual(result[0], "#EXTM3U")
        self.assertEqual(
            [item["display"] for item in music],
            [
                "MTV 00s",
                "MTV HD",
                "MTV HD [Opción 2]",
                "MTV HD [Opción 3]",
                "Vevo Pop",
                "VEVO Latino (Internacional)",
                "Totalmusic",
                "Canal Retro",
            ],
        )
        self.assertEqual(
            [item["display"] for item in premium],
            ["Azteca Uno"],
        )
        self.assertEqual(
            sum(1 for item in music if item["nombre"] == "MTV HD"),
            3,
        )

    def test_preserves_distinct_xumo_channels_sharing_path(self):
        lines = ["#EXTM3U"]
        lines += bloque(
            "Concert Channel (Internacional)",
            "Música",
            "https://d1bl6tskrpq9ze.cloudfront.net/hls/master.m3u8?ads.xumo_channelId=99992075",
        )
        lines += bloque(
            "TikTok Radio Brasil (1080p)",
            "Música",
            "https://d1bl6tskrpq9ze.cloudfront.net/hls/master.m3u8?ads.xumo_channelId=99992529",
        )

        result = ap.ordenar_musica_y_mover_mtv_hd(lines)
        parsed = entradas(result)
        music = [item for item in parsed if item["grupo"] == "Música"]

        self.assertEqual(
            [item["display"] for item in music],
            ["Concert Channel (Internacional)", "TikTok Radio Brasil (1080p)"],
        )

    def test_music_order_is_idempotent(self):
        lines = ["#EXTM3U"]
        lines += bloque("MTV", "Música", "https://example.com/mtv")
        lines += bloque(
            "Vevo Country",
            "Música",
            "https://example.com/vevo-country",
            source_list="pluto/output/playlists/pluto_us.m3u",
        )
        lines += bloque("Totalmusic", "Música", "https://example.com/totalmusic")
        lines += bloque("Canal Retro", "Música", "https://example.com/retro")

        once = ap.ordenar_musica_y_mover_mtv_hd(lines)
        twice = ap.ordenar_musica_y_mover_mtv_hd(once)
        self.assertEqual(twice, once)


    def test_preserves_all_historical_mtv_hd_urls_beyond_new_import_cap(self):
        current = ["#EXTM3U"]
        current += bloque("MTV HD", "Música", "https://example.com/mtv-hd-1")
        current += bloque("MTV HD", "Música", "https://example.com/mtv-hd-2", display="MTV HD [Opción 2]")
        current += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-3", display="MTV HD [Opción 3]")
        current += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-6", display="MTV HD [Opción 4]")
        original = ["#EXTM3U"]
        original += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-1")
        original += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-2", display="MTV HD [Opción 2]")
        original += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-3", display="MTV HD [Opción 3]")
        original += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-4", display="MTV HD [Opción 4]")
        original += bloque("MTV HD", "Entretenimiento Premium", "https://example.com/mtv-hd-5", display="MTV HD [Opción 5]")

        result = ap.ordenar_musica_y_mover_mtv_hd(current, original)
        parsed = entradas(result)
        music = [item for item in parsed if item["grupo"] == "Música" and item["nombre"] == "MTV HD"]
        self.assertEqual([item["display"] for item in music], [
            "MTV HD", "MTV HD [Opción 2]", "MTV HD [Opción 3]",
            "MTV HD [Opción 4]", "MTV HD [Opción 5]",
        ])


if __name__ == "__main__":
    unittest.main()
