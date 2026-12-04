import re
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from validar_orden_carpetas import (
    PRIORITY_GROUPS, EXTRA_GROUPS, expected_group_order, extract_groups,
    validate_groups, validate_special_placements, validate_franchise_layout
)
PLAYLIST = Path("IPTV-CHILE-MAESTRA_CORREGIDO.m3u")

from alimentar_principal import (
    agrupar_familias_por_categoria,
    clave_familia_canal,
    mover_wwe_a_deportes,
    validar_orden_canales,
    urls_duplicadas_no_autorizadas,
)

def sample_playlist(zoom_before_west=False):
    items = [
        ("CHILE", "Solo TV"),
        ("CHILE", "Zona Latina"),
        ("CHILE", "Zona Latina (576p) [Opción 2]"),
        ("CHILE", "Vía X (576p)"),
        ("CHILE", "TV+"),
        ("Entretenimiento", "¿Le temes a la oscuridad?"),
    ]
    west_items = [("Entretenimiento", "Cine Western"), ("Entretenimiento", "WEST")]
    zoom_items = [("Entretenimiento", "Zoom Tecnologico Plus"), ("Entretenimiento", "Zoom Tecnologico Plus [Opción 2]")]
    items += zoom_items + west_items if zoom_before_west else west_items + zoom_items
    items += [
        ("Noticieros", "Pauta TV (1080p) [Opción 2]"),
        ("Música", "ChocolateFM (720p) [Opción 2]"),
        ("España", "Bob Esponja [Opción 2]"),
        ("España", "Bob Esponja (720p)"),
    ]
    return "#EXTM3U\n" + "\n".join(
        f'#EXTINF:-1 group-title="{group}",{name}\nhttps://example.test/{i}'
        for i, (group, name) in enumerate(items)
    ) + "\n"

class CategoryOrderTests(unittest.TestCase):
    def test_orden_prioritario_y_extras_autorizado(self):
        self.assertEqual(PRIORITY_GROUPS, ["CHILE","Anime","Competencia","Infantiles","Entretenimiento","Películas","Entretenimiento Premium","Películas Premium","Documentales","Doramas","Comedia","South Park","Noticieros","Deportes","Música","Reality","Retro","Series","Novelas"])
        self.assertEqual(EXTRA_GROUPS, ["Cine","Cultura","Curiosidad","Fashion","Investigación","Estilo De Vida","Zona Paranormal","LG Channels","DSports","ESPN","FIFA+","FOX","FOX Sports","Movistar Deportes","Sky Sports","Sony Channels","Tigo Sports / Fox","Win Sports","Canela TV","Rakuten TV","RUN:TIME TV","FreeTV","Religiosos"])

    def test_paises_en_orden_solicitado_y_separados_al_final(self):
        groups = ["Uruguay", "Cine", "España", "CHILE", "Argentina", "Anime", "Perú", "Bolivia"]
        self.assertEqual(expected_group_order(groups), ["CHILE", "Anime", "Cine", "España", "Argentina", "Perú", "Bolivia", "Uruguay"])

    def test_rechaza_orden_alfabetico_si_no_coincide_con_el_solicitado(self):
        groups = ["CHILE", "Anime", "Cine", "Argentina", "Bolivia", "España", "Perú", "Uruguay"]
        self.assertTrue(any("Orden incorrecto" in e for e in validate_groups(groups)))

    def test_tecnologia_no_autorizada_y_noticieros_si(self):
        self.assertTrue(any("no incluidas" in e for e in validate_groups(["Noticieros", "Tecnología", "CHILE", "Anime"])))
        self.assertEqual(expected_group_order(["Noticieros", "CHILE", "Anime"]), ["CHILE", "Anime", "Noticieros"])

    def test_detecta_orden_incorrecto(self):
        self.assertTrue(validate_groups(["Noticieros", "Anime"]))

    def test_detecta_categoria_partida(self):
        self.assertTrue(any("dividida" in e for e in validate_groups(["Anime", "Comedia", "Anime"])))

    def test_extrae_grupos(self):
        self.assertEqual(extract_groups('#EXTINF:-1 group-title="Anime",A\nhttps://a.test/live\n'), ["Anime"])

    def test_valida_ubicaciones_especiales_aprobadas(self):
        self.assertEqual(validate_special_placements(sample_playlist()), [])

    def test_rechaza_zoom_antes_de_west(self):
        self.assertTrue(any("después de los dos canales WEST" in e for e in validate_special_placements(sample_playlist(zoom_before_west=True))))

    def test_rechaza_si_falta_tvplus(self):
        sample = sample_playlist().replace('group-title="CHILE",TV+', 'group-title="CHILE",Canal de prueba')
        self.assertTrue(any("Falta TV+" in e for e in validate_special_placements(sample)))


    def test_detecta_familia_tvg_name_separada(self):
        sample = """#EXTM3U
#EXTINF:-1 group-title="Deportes" tvg-name="Canal A",Canal A
https://a.test/1
#EXTINF:-1 group-title="Deportes" tvg-name="Canal B",Canal B
https://b.test/1
#EXTINF:-1 group-title="Deportes" tvg-name="Canal A",Canal A [Opción 2]
https://a.test/2
"""
        self.assertTrue(any("Franquicia separada" in e for e in validate_franchise_layout(sample)))

    def test_valida_ent_nitro_y_azteca_agrupados(self):
        items = []
        for name in ["ENT Channel", "ENT Family", "Nitro HD", "Nitro Latino HD"]:
            items.append(f'#EXTINF:-1 group-title="Películas" tvg-name="{name}",{name}\nhttps://x.test/{len(items)}')
        for name in ["Azteca UNO SD (MPV)", "Azteca UNO SD (MPV) [Opción 2]", "Azteca UNO SD", "Azteca UNO SD [Opción 2]", "Azteca UNO SD [Opción 3]"]:
            items.append(f'#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azteca UNO SD",{name}\nhttps://x.test/{len(items)}')
        items.append('#EXTINF:-1 group-title="Deportes" tvg-name="TNA Wrestling",TNA Wrestling\nhttps://x.test/tna')
        self.assertEqual(validate_franchise_layout("#EXTM3U\n" + "\n".join(items)), [])


    def test_claves_de_franchise_ent_nitro_azteca_y_cine(self):
        self.assertEqual(clave_familia_canal("ENT Channel"), clave_familia_canal("ENT Family"))
        self.assertEqual(clave_familia_canal("Nitro HD"), clave_familia_canal("Nitro Latino HD"))
        self.assertEqual(clave_familia_canal("Azteca UNO SD (MPV)"), clave_familia_canal("Azteca UNO SD"))
        self.assertEqual(clave_familia_canal("MAXC TV"), clave_familia_canal("MAXC Comedy TV"))
        self.assertNotEqual(clave_familia_canal("MAXC TV"), clave_familia_canal("MAX2 TV"))
        self.assertNotEqual(clave_familia_canal("MAXC TV"), clave_familia_canal("MAXTV Movies"))
        self.assertEqual(clave_familia_canal("MAXTV Movies"), clave_familia_canal("MAXTV Retro"))
        self.assertNotEqual(clave_familia_canal("Strongman"), clave_familia_canal("Strongman Champions League"))
        self.assertEqual(clave_familia_canal("MTV Rocks"), clave_familia_canal("MTV Classic"))
        self.assertEqual(clave_familia_canal("Vevo Pop"), clave_familia_canal("Vevo Country"))
        self.assertEqual(clave_familia_canal("Totalmusic 80s"), clave_familia_canal("Totalmusic Dance"))
        self.assertEqual(clave_familia_canal("Retro Plus TV"), clave_familia_canal("Retro Plus TV 3"))
        self.assertEqual(clave_familia_canal("WOW Movies"), clave_familia_canal("WOW Movies SD"))
        self.assertEqual(clave_familia_canal("AMC Series SD"), clave_familia_canal("AMC HD"))
        self.assertEqual(clave_familia_canal("TNT Series HD"), clave_familia_canal("TNT Novelas HD"))
        self.assertEqual(clave_familia_canal("RCN Mas + HD"), clave_familia_canal("RCN Novelas SD"))
        self.assertEqual(clave_familia_canal("Azcorazon HD"), clave_familia_canal("Azteca UNO SD"))
        self.assertEqual(clave_familia_canal("Cine Feel Good – Verdi TV"), clave_familia_canal("Cines Verdi TV"))
        self.assertEqual(clave_familia_canal("MyTime Movie Network (México)"), clave_familia_canal("MyTime Movie Network (RuntimeTV)"))

    def test_agrupar_tvg_name_igual_en_misma_categoria(self):
        sample = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Competencia" tvg-name="Monster Jam",Monster Jam',
            "https://example.test/monster-1.m3u8",
            '#EXTINF:-1 group-title="Competencia" tvg-name="American Gladiators",American Gladiators',
            "https://example.test/gladiators.m3u8",
            '#EXTINF:-1 group-title="Competencia" tvg-name="Monster Jam",Monster Jam [Opción 2]',
            "https://example.test/monster-2.m3u8",
        ]
        result = agrupar_familias_por_categoria(sample, [])
        names = [line.split(",", 1)[1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names[:2], ["Monster Jam", "Monster Jam [Opción 2]"])


    def test_tvg_name_generico_no_fusiona_canales_distintos(self):
        from scripts.alimentar_principal import nombre_familia_desde_extinf, clave_familia_canal
        ext = '#EXTINF:-1 group-title="Cine" tvg-name="Cine",Opinionsur Cine ✪ | CL'
        family = clave_familia_canal(nombre_familia_desde_extinf(ext, "Opinionsur Cine ✪ | CL"))
        self.assertEqual(family, "canal:opinionsur cine ✪")

    def test_orden_valida_reagrupacion_de_misma_familia_tvg_name(self):
        before = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Peru" tvg-name="CR TV",CR TV | PE',
            "https://example.test/cr-1.m3u8",
            '#EXTINF:-1 group-title="Peru" tvg-name="Eco Television",Eco Television (Ica)',
            "https://example.test/eco.m3u8",
            '#EXTINF:-1 group-title="Peru" tvg-name="CR TV",CR TV | PE [Opción 2]',
            "https://example.test/cr-2.m3u8",
        ]
        after = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Peru" tvg-name="CR TV",CR TV | PE',
            "https://example.test/cr-1.m3u8",
            '#EXTINF:-1 group-title="Peru" tvg-name="CR TV",CR TV | PE [Opción 2]',
            "https://example.test/cr-2.m3u8",
            '#EXTINF:-1 group-title="Peru" tvg-name="Eco Television",Eco Television (Ica)',
            "https://example.test/eco.m3u8",
        ]
        self.assertIsNone(validar_orden_canales(before, after))

    def test_rechaza_urls_exactas_duplicadas_incluida_wwe_nxt(self):
        duplicada_wwe = [
            {"url": "https://example.test/wwe.m3u8", "id": "wwe-nxt", "category": "Competencia", "display_raw": "CW Presents WWE NXT"},
            {"url": "https://example.test/wwe.m3u8", "id": "wwe-nxt", "category": "Deportes", "display_raw": "CW Presents WWE NXT"},
        ]
        self.assertEqual(urls_duplicadas_no_autorizadas(duplicada_wwe), ["https://example.test/wwe.m3u8"])
        forbidden = [
            {"url": "https://example.test/dup.m3u8", "id": "canal-a", "category": "Deportes", "display_raw": "Canal A"},
            {"url": "https://example.test/dup.m3u8", "id": "canal-a", "category": "Deportes", "display_raw": "Canal A"},
        ]
        self.assertEqual(urls_duplicadas_no_autorizadas(forbidden), ["https://example.test/dup.m3u8"])


    def test_valida_orden_tematico_deportes(self):
        items = []
        for name in ["CW Presents WWE NXT", "CW Presents WWE NXT [Opción 2]"]:
            items.append(f'#EXTINF:-1 group-title="Deportes" tvg-name="CW Presents WWE NXT",{name}\nhttps://x.test/competition/{len(items)}')
        logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        league_logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        sports = [
            ("FightBox", "FightBox"),
            ("TNA Wrestling", "TNA Wrestling"),
            ("TNA Wrestling", "TNA Wrestling [OPCIÓN 2]"),
            ("Strongman", "Strongman (720p)"),
            ("Strongman", "Strongman [OPCIÓN 2] (720p)"),
            ("Strongman", "Strongman [OPCIÓN 3] (720p)"),
            ("Strongman Champions League", "Strongman Champions League (1080p)"),
            ("Canal del Futbol", "Canal del Futbol"),
            ("ESPN", "ESPN"),
            ("Rally TV", "Rally TV"),
            ("Motorvision TV", "Motorvision TV"),
            ("NBA TV", "NBA TV"),
        ]
        for tvg, name in sports:
            attrs = f'tvg-name="{tvg}"'
            if name == "Strongman (720p)":
                attrs += f' logo="{logo}" tvg-logo="{logo}"'
            elif name == "Strongman Champions League (1080p)":
                attrs += f' tvg-logo="{league_logo}"'
            items.append(f'#EXTINF:-1 group-title="Deportes" {attrs},{name}\nhttps://x.test/sports/{len(items)}')
        self.assertEqual(validate_franchise_layout("#EXTM3U\n" + "\n".join(items)), [])

    def test_rechaza_deportes_con_futbol_antes_de_strongman(self):
        items = []
        for group, names in [
            ("Competencia", ["CW Presents WWE NXT", "CW Presents WWE NXT [Opción 2]"]),
            ("Deportes", [
                "FightBox", "TNA Wrestling", "Canal del Futbol", "Strongman (720p)", "Rally TV",
            ]),
        ]:
            for name in names:
                items.append(
                    f'#EXTINF:-1 group-title="{group}" tvg-name="{name}",{name}\nhttps://x.test/{len(items)}'
                )
        self.assertTrue(any("orden debe ser combate, Strongman" in e for e in validate_franchise_layout("#EXTM3U\n" + "\n".join(items))))


    def test_valida_familia_strongman_y_logo_solicitado(self):
        items = []
        for name in ["CW Presents WWE NXT", "CW Presents WWE NXT [Opción 2]"]:
            items.append(f'#EXTINF:-1 group-title="Deportes" tvg-name="CW Presents WWE NXT",{name}\nhttps://x.test/competition/{len(items)}')
        sports = [
            ('FightBox', 'FightBox'),
            ('TNA Wrestling', 'TNA Wrestling'),
            ('Strongman', 'Strongman (720p)'),
            ('Strongman', 'Strongman [OPCIÓN 2] (720p)'),
            ('Strongman', 'Strongman [OPCIÓN 3] (720p)'),
            ('Strongman Champions League', 'Strongman Champions League (1080p)'),
            ('Canal del Futbol', 'Canal del Futbol'),
            ('Rally TV', 'Rally TV'),
            ('NBA TV', 'NBA TV'),
        ]
        logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        league_logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        for tvg, name in sports:
            attrs = f'tvg-name="{tvg}"'
            if name == "Strongman (720p)":
                attrs += f' logo="{logo}" tvg-logo="{logo}"'
            elif name == "Strongman Champions League (1080p)":
                attrs += f' tvg-logo="{league_logo}"'
            items.append(f'#EXTINF:-1 group-title="Deportes" {attrs},{name}\nhttps://x.test/sports/{len(items)}')
        self.assertEqual(validate_franchise_layout("#EXTM3U\n" + "\n".join(items)), [])

    def test_rechaza_strongman_1080_intercalado_entre_opciones_720(self):
        items = []
        for name in ["CW Presents WWE NXT", "CW Presents WWE NXT [Opción 2]"]:
            items.append(f'#EXTINF:-1 group-title="Deportes" tvg-name="CW Presents WWE NXT",{name}\nhttps://x.test/competition/{len(items)}')
        logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        league_logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        sports = [
            ("TNA Wrestling", "TNA Wrestling"),
            ("Strongman", "Strongman (720p)"),
            ("Strongman Champions League", "Strongman Champions League (1080p)"),
            ("Strongman", "Strongman [OPCIÓN 2] (720p)"),
            ("Strongman", "Strongman [OPCIÓN 3] (720p)"),
        ]
        for tvg, name in sports:
            attrs = f'tvg-name="{tvg}"'
            if name == "Strongman (720p)":
                attrs += f' logo="{logo}" tvg-logo="{logo}"'
            elif name == "Strongman Champions League (1080p)":
                attrs += f' tvg-logo="{league_logo}"'
            items.append(f'#EXTINF:-1 group-title="Deportes" {attrs},{name}\nhttps://x.test/sports/{len(items)}')
        self.assertTrue(any("Strongman 720p y sus opciones" in e for e in validate_franchise_layout("#EXTM3U\n" + "\n".join(items))))


    def test_agrupar_franquicias_premium_con_nombres_distintos(self):
        sample = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="AMC Series SD",AMC Series SD',
            "https://example.test/amc-series.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Comedy Central HD",Comedy Central HD',
            "https://example.test/comedy-central.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="AMC HD",AMC HD',
            "https://example.test/amc.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azteca UNO SD",Azteca UNO SD',
            "https://example.test/azteca-uno.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azcorazon HD",Azcorazon HD',
            "https://example.test/azcorazon.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azteca Internacional HD",Azteca Internacional HD',
            "https://example.test/azteca-internacional.m3u8",
        ]
        result = agrupar_familias_por_categoria(sample, sample)
        names = [line.split(",", 1)[1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names[:2], ["AMC Series SD", "AMC HD"])
        self.assertEqual(names[3:6], ["Azteca UNO SD", "Azcorazon HD", "Azteca Internacional HD"])

    def test_agrupar_deportes_por_bloques_tematicos_en_sincronizacion(self):
        before = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Deportes" tvg-name="Strongman",Strongman (720p)',
            "https://example.test/strongman.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="Canal del Futbol",Canal del Futbol',
            "https://example.test/futbol.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="NBA TV",NBA TV',
            "https://example.test/nba.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Deportes" tvg-name="Strongman",Strongman (720p)',
            "https://example.test/strongman.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="Canal del Futbol",Canal del Futbol',
            "https://example.test/futbol.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="NBA TV",NBA TV',
            "https://example.test/nba.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="Rally TV",Rally TV',
            "https://example.test/rally.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="UFC",UFC',
            "https://example.test/ufc.m3u8",
            '#EXTINF:-1 group-title="Deportes" tvg-name="FightBox",FightBox',
            "https://example.test/fightbox.m3u8",
        ]
        result = agrupar_familias_por_categoria(current, before)
        names = [line.split(",", 1)[1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "UFC", "FightBox", "Strongman (720p)", "Canal del Futbol",
            "Rally TV", "NBA TV",
        ])


    def test_cierre_de_favoritos_wwe_vevo_y_franquicias(self):
        lines = PLAYLIST.read_text(encoding="utf-8-sig").splitlines()
        entries = []
        for line in lines:
            if not line.startswith("#EXTINF"):
                continue
            group = re.search(r'group-title="([^"]*)"', line, re.I)
            channel_id = re.search(r'tvg-id="([^"]+)"', line, re.I)
            entries.append({
                "group": group.group(1) if group else "",
                "name": line.rsplit(",", 1)[-1].strip(),
                "id": channel_id.group(1) if channel_id else "",
            })
        premium = [x["name"] for x in entries if x["group"] == "Entretenimiento Premium"]
        music = [x["name"] for x in entries if x["group"] == "Música"]
        movies = [x["name"] for x in entries if x["group"] == "Películas"]
        wwe = [x for x in entries if "wwe" in x["name"].lower()]
        self.assertEqual(len(wwe), 2)
        self.assertTrue(all(x["group"] == "Deportes" for x in wwe))
        self.assertTrue(any(x.startswith("Telemundo Corpus Christi") for x in premium))
        self.assertTrue(any(x.startswith("Telemundo Novelas Clásicas") for x in premium))
        self.assertTrue(any(x.startswith("TNT Novelas HD") for x in premium))
        self.assertEqual(sum(x.startswith("Azteca UNO SD") for x in premium), 5)
        self.assertTrue(any(x.startswith("RCN Nuestra Tele") for x in premium))
        self.assertEqual(sum(x.startswith("RCN Más") for x in premium), 3)
        self.assertTrue(any(x.startswith("Canal 9") for x in premium))
        mtv_count = sum(x.lower().startswith("mtv") for x in music)
        vevo_count = sum("vevo" in x.lower() for x in music)
        total_count = sum(x.lower().startswith("totalmusic") for x in music)
        self.assertGreater(mtv_count, 0)
        self.assertGreaterEqual(vevo_count, 16)
        self.assertGreater(total_count, 0)
        self.assertTrue(all(x.lower().startswith("mtv") for x in music[:mtv_count]))
        self.assertTrue(all("vevo" in x.lower() for x in music[mtv_count:mtv_count + vevo_count]))
        self.assertTrue(all(x.lower().startswith("totalmusic") for x in music[mtv_count + vevo_count:mtv_count + vevo_count + total_count]))
        vevo_ids = {
            "5d93b635b43dd1a399b39eee", "5da0d75e84830900098a1ea0",
            "5da0d83f66c9700009b96d0e", "5f32f26bcd8aea00071240e5",
            "5fd7b8bf927e090007685853", "5fd7bb1f86d94a000796e2c2",
            "5fd7bca3e0a4ee0007a38e8c", "61d4b38226b8a50007fe03a6",
            "61d4c2817a823d00070ba53e", "64d161c93c785e0008df575e",
            "64dab5fe35425100080e2991", "6334a3ffdc283500076acf92",
        }
        self.assertTrue(vevo_ids.issubset({x["id"] for x in entries}))
        self.assertTrue(all(x.startswith("ENT ") for x in movies[:8]))
        self.assertTrue(all(x.startswith("Nitro") for x in movies[8:10]))
        self.assertTrue(all(x.lower().startswith("max") for x in movies[10:16]))
        self.assertTrue(all(x.lower().startswith("grjngo") for x in movies[16:18]))
        strongman = [x for x in entries if "strongman" in x["name"].lower()]
        self.assertEqual(sum(x["name"].startswith("Strongman (") for x in strongman), 1)
        self.assertEqual(sum(x["name"].startswith("Strongman Champions League") for x in strongman), 3)
        self.assertTrue(all(x["group"] == "Deportes" for x in strongman))
        self.assertTrue(any(x["name"].startswith("Claro Musica TV") and x["group"] == "Música" for x in entries))
        self.assertTrue(any(x["name"].startswith("V Classic TV") and x["group"] == "Música" for x in entries))
        self.assertTrue(any(x["name"].startswith("TV+Pet") and x["group"] == "Entretenimiento" for x in entries))
        self.assertTrue(any(x["name"].startswith("FOX Central") and x["group"] == "Deportes" for x in entries))
        self.assertTrue(any(x["name"].startswith("FUTV (Costa Rica) [Opción 2]") for x in entries))
        self.assertTrue(any(x["name"].startswith("Monterrico TV (Perú) [Opción 2]") for x in entries))
        self.assertTrue(any(x["name"].startswith("The Retro Channel [Opción 3]") for x in entries))
        self.assertTrue(any(x["name"].startswith("TV Exitos [Opción 2]") for x in entries))
        self.assertTrue(any(x["name"].startswith("TOP Latino TV | PE [Opción 2]") for x in entries))
        self.assertEqual(validate_franchise_layout(PLAYLIST.read_text(encoding="utf-8-sig")), [])


    def test_mover_wwe_a_deportes_despues_de_tna(self):
        sample = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Deportes",TNA Wrestling',
            "https://example.test/tna.m3u8",
            '#EXTINF:-1 group-title="Competencia",CW Presents WWE NXT',
            "https://example.test/wwe1.m3u8",
            '#EXTINF:-1 group-title="Competencia",CW Presents WWE NXT [Opción 2]',
            "https://example.test/wwe2.m3u8",
            '#EXTINF:-1 group-title="Deportes",Strongman (720p)',
            "https://example.test/strongman.m3u8",
        ]
        ordered, moved = mover_wwe_a_deportes(sample)
        self.assertEqual(moved, 2)
        entries = []
        for line in ordered:
            if line.startswith("#EXTINF"):
                group = re.search(r'group-title="([^"]*)"', line, re.I)
                entries.append((group.group(1) if group else "", line.rsplit(",", 1)[-1].strip()))
        wwe = [item for item in entries if "wwe" in item[1].lower()]
        self.assertEqual(len(wwe), 2)
        self.assertTrue(all(group == "Deportes" for group, _name in wwe))
        deportes_names = [name for group, name in entries if group == "Deportes"]
        self.assertEqual(deportes_names[:4], [
            "TNA Wrestling", "CW Presents WWE NXT",
            "CW Presents WWE NXT [Opción 2]", "Strongman (720p)",
        ])

if __name__ == "__main__":
    unittest.main(verbosity=2)
