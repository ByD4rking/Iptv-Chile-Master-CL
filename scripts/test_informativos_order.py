import re
import unittest
from pathlib import Path

import alimentar_principal as ap

PLAYLIST = Path("IPTV-CHILE-MAESTRA_CORREGIDO.m3u")
# Pauta TV es prioridad nacional y debe quedar antes de las señales regionales.
EXPECTED = [
    re.compile(r"^CNN Chile", re.I),
    re.compile(r"^24 Horas TVN", re.I),
    re.compile(r"^Meganoticias", re.I),
    re.compile(r"^TN(?:\s|$)", re.I),
    re.compile(r"^N\+ México", re.I),
    re.compile(r"^Noticias Caracol", re.I),
    re.compile(r"^RCN Noticias", re.I),
    re.compile(r"^TeleSUR$", re.I),
    re.compile(r"^CNN en Español", re.I),
    re.compile(r"^BBC News Mundo", re.I),
    re.compile(r"^DW Espa[nñ]ol|^DW Espanol", re.I),
    re.compile(r"^France 24 Español", re.I),
    re.compile(r"^Euronews Español", re.I),
    re.compile(r"^RTVE Canal 24 Horas", re.I),
    re.compile(r"^CGTN Español", re.I),
    re.compile(r"^Telemundo Noticias Ahora", re.I),
    re.compile(r"^Pauta TV", re.I),
]


def informativos_names(lines):
    result = []
    for line in lines:
        if not line.startswith("#EXTINF"):
            continue
        group = re.search(r'group-title="([^"]*)"', line, re.I)
        if group and group.group(1).casefold() == "noticieros":
            result.append(line.split(",", 1)[1].strip() if "," in line else "")
    return result


class InformativosOrderTests(unittest.TestCase):
    def test_priority_channels_are_contiguous_and_in_requested_order(self):
        entries = informativos_names(PLAYLIST.read_text(encoding="utf-8-sig").splitlines())
        self.assertTrue(entries, "No existe la categoría Informativos")
        self.assertEqual(entries[0], "CNN Chile")
        positions = []
        priority_positions = []
        for pattern in EXPECTED:
            found = [i for i, name in enumerate(entries) if pattern.search(name)]
            if found:
                positions.append(found[0])
                priority_positions.extend(found)
        self.assertEqual(positions, sorted(positions), "El orden prioritario de Informativos cambió")
        self.assertTrue(priority_positions, "No se encontraron canales prioritarios")
        last_priority = max(priority_positions)
        for name in entries[:last_priority + 1]:
            self.assertTrue(
                any(pattern.search(name) for pattern in EXPECTED),
                f"Canal no prioritario intercalado antes de cerrar el bloque prioritario: {name}",
            )

    def test_existing_priority_channels_remain_in_noticieros(self):
        entries = informativos_names(PLAYLIST.read_text(encoding="utf-8-sig").splitlines())
        for pattern in [
            re.compile(r"^24 Horas TVN", re.I),
            re.compile(r"^TN(?:\s|$)", re.I),
            re.compile(r"^TeleSUR$", re.I),
            re.compile(r"^RTVE Canal 24 Horas", re.I),
        ]:
            self.assertTrue(
                any(pattern.search(name) for name in entries),
                f"Falta en Noticieros un canal prioritario ya disponible: {pattern.pattern}",
            )

    def test_priority_channels_from_country_folders_move_to_noticieros(self):
        sample = ["#EXTM3U"]
        for category, name in [
            ("CHILE", "24 Horas TVN 🇨🇱"),
            ("Argentina", "TN 🇦🇷"),
            ("Noticias", "TeleSUR"),
            ("España", "RTVE Canal 24 Horas (España)"),
        ]:
            sample.extend([
                f'#EXTINF:-1 group-title="{category}",{name}',
                f"https://example.com/{len(sample)}.m3u8",
            ])
        ordered = ap.ordenar_informativos(sample)
        entries = informativos_names(ordered)
        self.assertEqual(entries, [
            "24 Horas TVN 🇨🇱", "TN 🇦🇷", "TeleSUR", "RTVE Canal 24 Horas (España)"
        ])
        self.assertEqual(
            [line for line in ordered if line.startswith("#EXTINF") and "group-title=" in line],
            [
                '#EXTINF:-1 group-title="Noticieros",24 Horas TVN 🇨🇱',
                '#EXTINF:-1 group-title="Noticieros",TN 🇦🇷',
                '#EXTINF:-1 group-title="Noticieros",TeleSUR',
                '#EXTINF:-1 group-title="Noticieros",RTVE Canal 24 Horas (España)',
            ],
        )

    def test_tn_n_mas_priority_and_regional_detection(self):
        self.assertIsNotNone(ap.indice_prioridad_informativos("TN"))
        self.assertIsNotNone(ap.indice_prioridad_informativos("N+ México"))
        self.assertIsNotNone(ap.indice_prioridad_informativos("Pauta TV | CL"))
        self.assertFalse(ap.es_regional_informativos("Pauta TV | CL"))
        self.assertTrue(ap.es_canal_prioritario_informativos("Telesur (Latinoamérica)"))
        self.assertTrue(ap.es_regional_informativos("Telesur | VE"))
        self.assertTrue(ap.es_regional_informativos("Telesur English | VE"))
        self.assertTrue(ap.es_regional_informativos("Telesur Costa Rica"))
        self.assertFalse(ap.es_regional_informativos("T13 En Vivo (Chile - Nacional)"))

    def test_regional_signals_are_last(self):
        entries = informativos_names(PLAYLIST.read_text(encoding="utf-8-sig").splitlines())
        regional = [i for i, name in enumerate(entries) if ap.es_regional_informativos(name)]
        nonregional = [i for i, name in enumerate(entries) if not ap.es_regional_informativos(name)]
        if regional and nonregional:
            self.assertLess(max(nonregional), min(regional), "Hay señales regionales antes de canales no regionales")

    def test_prioritizer_keeps_options_and_moves_regional_signals_to_the_end(self):
        sample = ["#EXTM3U"]
        for category, name in [
            ("Noticieros", "N+ Foro (Televisa) (Nacional)"),
            ("Noticieros", "Telemundo Noticias Texas"),
            ("Noticieros", "TN HD (Buenos Aires) [Opción 2]"),
            ("Noticieros", "TN 🇦🇷"),
            ("Noticieros", "CNN en Español [Opción 2]"),
            ("Noticieros", "CNN Chile"),
            ("Noticieros", "RTVE Canal 24 Horas (España)"),
            ("Noticieros", "TeleSUR"),
            ("Noticieros", "Telesur | VE"),
            ("Noticieros", "Telesur English | VE"),
            ("Noticieros", "Telesur Costa Rica | CR"),
            ("Noticieros", "Telemundo Noticias Ahora"),
            ("Noticieros", "T13 En Vivo (Chile - Nacional)"),
            ("Noticieros", "Canal 33 Tijuana (Baja California)"),
            ("Noticieros", "Meganoticias"),
        ]:
            sample.extend([
                f'#EXTINF:-1 group-title="{category}",{name}',
                "https://example.com/channel.m3u8",
            ])
        ordered = ap.ordenar_informativos(sample)
        names = informativos_names(ordered)
        self.assertEqual(names, [
            "CNN Chile",
            "Meganoticias",
            "TN HD (Buenos Aires) [Opción 2]",
            "TN 🇦🇷",
            "TeleSUR",
            "CNN en Español [Opción 2]",
            "RTVE Canal 24 Horas (España)",
            "Telemundo Noticias Ahora",
            "N+ Foro (Televisa) (Nacional)",
            "T13 En Vivo (Chile - Nacional)",
            "Telesur English | VE",
            "Telemundo Noticias Texas",
            "Canal 33 Tijuana (Baja California)",
            "Telesur | VE",
            "Telesur Costa Rica | CR",
        ])

    def test_country_categories_are_always_last_and_chile_is_first(self):
        sample = ["#EXTM3U"]
        categories = [
            "Anime", "Argentina", "CHILE", "Perú", "Ecuador",
            "Venezuela", "República Dominicana", "Paraguay", "Bolivia",
            "Haití", "Japón", "Documentales",
        ]
        for index, category in enumerate(categories):
            sample.extend([
                f'#EXTINF:-1 group-title="{category}",Canal {index}',
                f"https://example.com/{index}.m3u8",
            ])

        ordered = ap.mover_paises_al_final(sample)
        found = [
            re.search(r'group-title="([^"]+)"', line).group(1)
            for line in ordered if line.startswith("#EXTINF")
        ]
        self.assertEqual(found[0], "CHILE")
        country_names = {
            "Argentina", "Perú", "Ecuador", "Venezuela",
            "República Dominicana", "Paraguay", "Bolivia", "Haití", "Japón",
        }
        country_positions = [i for i, name in enumerate(found) if name in country_names]
        noncountry_positions = [i for i, name in enumerate(found) if name not in country_names and name != "CHILE"]
        self.assertTrue(country_positions)
        self.assertLess(max(noncountry_positions), min(country_positions))
        self.assertEqual(
            [found[i] for i in country_positions],
            ["Argentina", "Perú", "Bolivia", "Venezuela", "Ecuador", "República Dominicana",
             "Paraguay", "Haití", "Japón"],
            "El orden interno de las carpetas-país debe conservarse",
        )

    def test_general_is_absent_from_principal(self):
        lines = PLAYLIST.read_text(encoding="utf-8-sig").splitlines()
        general = [
            line for line in lines
            if line.startswith("#EXTINF")
            and re.search(r'group-title="General"', line, re.I)
        ]
        self.assertEqual(general, [], "La categoría General no debe existir")

    def test_audaz_tv_is_reclassified_as_religious(self):
        sample = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="General" tvg-logo="https://example.com/logo.png",Vivo TV',
            "https://cloud2.streaminglivehd.com:1936/8264/8264/playlist.m3u8",
            '#EXTINF:-1 group-title="Religiosos",Canal religioso',
            "https://example.com/religioso.m3u8",
        ]
        result = ap.blindar_categoria_general(sample)
        self.assertIn('group-title="Religiosos"', result[1])
        self.assertIn("Audaz TV (Venezuela)", result[1])
        self.assertFalse(any(re.search(r'group-title="General"', line, re.I) for line in result))

    def test_news_theme_overrides_source_country(self):
        destination = ap.determinar_destino("Argentina", "TN 🇦🇷", "argentina", ["Noticieros", "Argentina"])
        self.assertEqual(destination, "Noticieros")

    def test_unknown_general_channel_blocks_generation(self):
        sample = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="General",Canal sin país',
            "https://example.com/unknown.m3u8",
        ]
        with self.assertRaises(RuntimeError):
            ap.blindar_categoria_general(sample)



    def test_telesur_latinoamerica_se_canoniza_y_permanece_prioritario(self):
        sample = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Venezuela",Telesur (Latinoamérica)',
            "https://example.com/telesur-latam.m3u8",
            '#EXTINF:-1 group-title="Noticieros",Telesur | VE',
            "https://example.com/telesur-ve.m3u8",
        ]
        ordered = ap.ordenar_informativos(sample)
        entries = informativos_names(ordered)
        self.assertEqual(entries, ["TeleSUR", "Telesur | VE"])

if __name__ == "__main__":
    unittest.main()
