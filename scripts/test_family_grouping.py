from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import alimentar_principal as ap
import sincronizar_complementos as sc


def bloque(nombre, categoria="Entretenimiento", url=None):
    url = url or "https://example.com/" + str(abs(hash(nombre)))
    return [
        f'#EXTINF:-1 tvg-name="{nombre}" group-title="{categoria}",{nombre}',
        url,
    ]


class FamilyGroupingTests(unittest.TestCase):
    def test_groups_related_channels_without_reordering_families(self):
        lines = ["#EXTM3U"]
        lines += bloque("Los Simpson Latino")
        lines += bloque("Telemundo Internacional")
        lines += bloque("El Chavo TV")
        lines += bloque("Telemundo 51")
        lines += bloque("Los Simpson Latino HD")
        lines += bloque("Chespirito TV")
        lines += bloque("Comedy Central")
        lines += bloque("Comedy Central HD")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Los Simpson Latino",
            "Los Simpson Latino HD",
            "Telemundo Internacional",
            "Telemundo 51",
            "El Chavo TV",
            "Chespirito TV",
            "Comedy Central",
            "Comedy Central HD",
        ])

    def test_intentionally_sorted_categories_keep_the_current_order(self):
        original = ["#EXTM3U"]
        original += bloque("Naruto", categoria="Anime")
        original += bloque("Dragon Ball Z", categoria="Anime")
        original += bloque("Retro TV", categoria="Entretenimiento")
        original += bloque("Los Simpson Latino", categoria="Entretenimiento")

        current = ["#EXTM3U"]
        current += bloque("Dragon Ball Z", categoria="Anime")
        current += bloque("Dragon Ball Super", categoria="Anime")
        current += bloque("Naruto", categoria="Anime")
        current += bloque("Los Simpson Latino", categoria="Entretenimiento")
        current += bloque("Los Simpson Latino [Opción 2]", categoria="Entretenimiento")
        current += bloque("Retro TV", categoria="Entretenimiento")

        result = ap.agrupar_familias_por_categoria(current, original)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Dragon Ball Z", "Dragon Ball Super", "Naruto",
            "Los Simpson Latino", "Los Simpson Latino [Opción 2]", "Retro TV",
        ])

    def test_new_family_variant_is_inserted_after_existing_family(self):
        original = ["#EXTM3U"]
        original += bloque("CityTV SD", categoria="Entretenimiento Premium")
        original += bloque("DHE HD", categoria="Entretenimiento Premium")
        original += bloque("Caracol Internacional SD", categoria="Entretenimiento Premium")

        current = ["#EXTM3U"]
        current += bloque("Caracol HD2", categoria="Entretenimiento Premium")
        current += bloque("CityTV SD", categoria="Entretenimiento Premium")
        current += bloque("DHE HD", categoria="Entretenimiento Premium")
        current += bloque("Caracol Internacional SD", categoria="Entretenimiento Premium")

        result = ap.agrupar_familias_por_categoria(current, original)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "CityTV SD",
            "DHE HD",
            "Caracol Internacional SD",
            "Caracol HD2",
        ])

    def test_new_option_is_inserted_after_existing_base(self):
        original = ["#EXTM3U"]
        original += bloque("Caracol Internacional SD", categoria="Entretenimiento Premium")
        original += bloque("CityTV SD", categoria="Entretenimiento Premium")

        current = ["#EXTM3U"]
        current += bloque("Caracol Internacional SD [Opción 2]", categoria="Entretenimiento Premium")
        current += bloque("CityTV SD", categoria="Entretenimiento Premium")
        current += bloque("Caracol Internacional SD", categoria="Entretenimiento Premium")

        result = ap.agrupar_familias_por_categoria(current, original)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Caracol Internacional SD",
            "Caracol Internacional SD [Opción 2]",
            "CityTV SD",
        ])

    def test_infantile_franchises_are_grouped_and_keep_first_family_position(self):
        cat = "Infantiles"
        current = ["#EXTM3U"]
        current += bloque("Rugrats Crecidos", categoria=cat)
        current += bloque("Bob Esponja", categoria=cat)
        current += bloque("Los Padrinos Mágicos", categoria=cat)
        current += bloque("Canal Infantil", categoria=cat)
        current += bloque("Rugrats", categoria=cat)
        current += bloque("Bob Esponja Pantalones Cuadrados", categoria=cat)
        current += bloque("Los Padrinos Mágicos [Opción 2]", categoria=cat)
        current += bloque("Rugrats", categoria=cat)

        self.assertEqual(
            ap.clave_familia_canal("Rugrats"),
            ap.clave_familia_canal("Rugrats Crecidos"),
        )
        result = ap.agrupar_familias_por_categoria(current, current)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Rugrats",
            "Rugrats",
            "Rugrats Crecidos",
            "Bob Esponja",
            "Bob Esponja Pantalones Cuadrados",
            "Los Padrinos Mágicos",
            "Los Padrinos Mágicos [Opción 2]",
            "Canal Infantil",
        ])

    def test_rugrats_crecidos_existing_order_is_preserved_when_base_is_inserted_before(self):
        cat = "Infantiles"
        current = ["#EXTM3U"]
        # Estas dos señales ya estaban ordenadas así; la agrupación no debe
        # invertirlas ni cambiar su orden relativo.
        current += bloque("Rugrats Crecidos - Señal 1", categoria=cat)
        current += bloque("Rugrats Crecidos - Señal 2", categoria=cat)
        # La serie original se incorpora antes del bloque ya existente.
        current += bloque("Rugrats - Señal 1", categoria=cat)
        current += bloque("Rugrats - Señal 2", categoria=cat)

        result = ap.agrupar_familias_por_categoria(current, current)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Rugrats - Señal 1",
            "Rugrats - Señal 2",
            "Rugrats Crecidos - Señal 1",
            "Rugrats Crecidos - Señal 2",
        ])

    def test_paw_patrol_aliases_are_kept_in_one_infantile_family(self):
        cat = "Infantiles"
        lines = ["#EXTM3U"]
        lines += bloque("PAW Patrol Patrulla de Cachorros", categoria=cat)
        lines += bloque("Patrulla Canina", categoria=cat)
        lines += bloque("Otro canal", categoria=cat)
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "PAW Patrol Patrulla de Cachorros",
            "Patrulla Canina",
            "Otro canal",
        ])

    def test_generic_channel_prefixes_do_not_merge_unrelated_services(self):
        lines = ["#EXTM3U"]
        lines += bloque("Canal Onza TV")
        lines += bloque("Canal Teleclásica México")
        lines += bloque("Canal Onza TV HD")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Canal Onza TV", "Canal Onza TV HD", "Canal Teleclásica México",
        ])

    def test_anime_franchises_are_grouped(self):
        lines = ["#EXTM3U"]
        lines += bloque("Naruto", categoria="Anime")
        lines += bloque("Dragon Ball Z", categoria="Anime")
        lines += bloque("Naruto Shippuden", categoria="Anime")
        lines += bloque("Dragon Ball Super", categoria="Anime")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Naruto", "Naruto Shippuden", "Dragon Ball Z", "Dragon Ball Super",
        ])

    def test_anime_saga_order_places_boruto_before_naruto_movies(self):
        lines = ["#EXTM3U"]
        lines += bloque("Naruto (Peliculas)", categoria="Anime")
        lines += bloque("Boruto: Naruto Next Generations", categoria="Anime")
        lines += bloque("Naruto Shippuden", categoria="Anime")
        lines += bloque("Naruto", categoria="Anime")
        lines += bloque("Dragon Ball GT", categoria="Anime")
        lines += bloque("Dragon Ball Z", categoria="Anime")
        lines += bloque("Dragon Ball Super", categoria="Anime")
        result = ap.ordenar_anime_alfabeticamente(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Dragon Ball Z",
            "Dragon Ball Super",
            "Dragon Ball GT",
            "Naruto",
            "Naruto Shippuden",
            "Boruto: Naruto Next Generations",
            "Naruto (Peliculas)",
        ])

    def test_final_alternative_grouping_renumbers_in_playlist_order(self):
        def pitufos(nombre, numero):
            return [
                f'#EXTINF:-1 tvg-id="pluto.pitufos" tvg-name="Los Pitufos" group-title="Infantiles",{nombre}',
                f"https://example.com/pitufos-{numero}.m3u8",
            ]
        lines = ["#EXTM3U"]
        lines += pitufos("Los Pitufos", 1)
        lines += pitufos("Los Pitufos (OPCIÓN 3)", 3)
        lines += pitufos("Los Pitufos [Opción 2]", 2)
        result = ap.agrupar_alternativas_por_identidad(lines)
        entries = [line for line in result if line.startswith("#EXTINF")]
        names = [line.rsplit(",", 1)[-1] for line in entries]
        self.assertEqual(names, [
            "Los Pitufos",
            "Los Pitufos [Opción 2]",
            "Los Pitufos [Opción 3]",
        ])
        self.assertEqual(sum(1 for line in result if line.endswith(".m3u8")), 3)

    def test_cnn_services_remain_separate_families(self):
        lines = ["#EXTM3U"]
        lines += bloque("CNN Chile")
        lines += bloque("CNN en Español")
        lines += bloque("CNN Headlines International")
        lines += bloque("CNN Chile HD")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "CNN Chile", "CNN Chile HD", "CNN en Español",
            "CNN Headlines International",
        ])

    def test_chavo_and_chespirito_are_distinct_families(self):
        lines = ["#EXTM3U"]
        lines += bloque("El Chavo TV")
        lines += bloque("Los Simpson Latino")
        lines += bloque("Chespirito TV")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, ["El Chavo TV", "Los Simpson Latino", "Chespirito TV"])

    def test_tve_and_comedy_central_brand_variants_group(self):
        lines = ["#EXTM3U"]
        lines += bloque("TVE Internacional America")
        lines += bloque("Comedy Central")
        lines += bloque("TVE Internacional America HD")
        lines += bloque("Comedy Central en español")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "TVE Internacional America", "TVE Internacional America HD",
            "Comedy Central", "Comedy Central en español",
        ])

    def test_pluto_no_reordena_familias_historicas_normales(self):
        previous = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Cine" tvg-name="Cine",Cine',
            "https://service.pluto.tv/stable/cine.m3u8",
            '#EXTINF:-1 group-title="Cine" tvg-name="Opinionsur Cine",Opinionsur Cine',
            "https://opinionsur.example/live.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 group-title="Cine" tvg-name="Opinionsur Cine",Opinionsur Cine',
            "https://opinionsur.example/live.m3u8",
            '#EXTINF:-1 group-title="Cine" tvg-name="Cine",Cine',
            "https://new-source.example/cine.m3u8",
        ]
        result = ap.agrupar_familias_por_categoria(current, previous)
        names = [line.split(",", 1)[1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, ["Opinionsur Cine", "Cine"])

    def test_unnamed_channels_are_not_collapsed_together(self):
        lines = ["#EXTM3U",
                 '#EXTINF:-1 group-title="Test",',
                 "https://example.com/one.m3u8",
                 '#EXTINF:-1 group-title="Test",',
                 "https://example.com/two.m3u8"]
        result = ap.agrupar_familias_por_categoria(lines)
        self.assertEqual(sum(line.startswith("#EXTINF") for line in result), 2)

    def test_logo_authorization_whitelist_contains_only_explicitly_authorized_names(self):
        self.assertEqual(len(ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL), 11)
        self.assertIn("Monster Jam", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)
        self.assertIn("American Gladiators", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)
        self.assertNotIn("Radio Rancagua FM (720p)", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)
        self.assertNotIn("Radio Ritmo FM", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)

    def test_logo_restoration_preserves_non_authorized_original_logos(self):
        reference = [
            '#EXTINF:-1 tvg-name="Canal Permitido" tvg-logo="https://logos.example/permitido.png" group-title="Test",Canal Permitido',
            "https://streams.example/permitido.m3u8",
            '#EXTINF:-1 tvg-name="Canal Bloqueado" tvg-logo="https://logos.example/bloqueado.png" group-title="Test",Canal Bloqueado',
            "https://streams.example/bloqueado.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="Canal Permitido" group-title="Test",Canal Permitido',
            "https://streams.example/permitido.m3u8",
            '#EXTINF:-1 tvg-name="Canal Bloqueado" group-title="Test",Canal Bloqueado',
            "https://streams.example/bloqueado.m3u8",
        ]
        result, _ = ap.restaurar_logos_historicos(
            current,
            reference,
            nombres_autorizados={"Canal Permitido"},
            logos_bloqueados_por_identidad=ap.extraer_logos_bloqueados_por_identidad(reference),
        )
        permitido = next(x for x in result if x.startswith("#EXTINF") and "Canal Permitido" in x)
        bloqueado = next(x for x in result if x.startswith("#EXTINF") and "Canal Bloqueado" in x)
        self.assertIn('tvg-logo="https://logos.example/permitido.png"', permitido)
        self.assertIn('tvg-logo="https://logos.example/bloqueado.png"', bloqueado)

    def test_non_authorized_logo_survives_category_move_without_valid_tvg_id(self):
        reference = [
            '#EXTINF:-1 channelId="-1" tvg-name="Chinola TV (Rep. Dominicana)" tvg-logo="https://logos.example/chinola-original.png" group-title="Infantiles",Chinola TV (Rep. Dominicana)',
            "https://old.example/chinola.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 channelId="-1" tvg-name="Chinola TV (Rep. Dominicana)" tvg-logo="https://logos.example/wrong.png" group-title="Rep. Dominicana",Chinola TV (Rep. Dominicana)',
            "https://new.example/chinola.m3u8",
        ]
        result, stats = ap.restaurar_logos_historicos(
            current,
            reference,
            nombres_autorizados={"Canal Permitido"},
            logos_bloqueados_por_identidad=ap.extraer_logos_bloqueados_por_identidad(reference),
        )
        entry = next(x for x in result if x.startswith("#EXTINF"))
        self.assertIn('tvg-logo="https://logos.example/chinola-original.png"', entry)
        self.assertNotIn("wrong.png", entry)
        self.assertEqual(stats["protegidos"], 1)

    def test_name_only_logo_protection_refuses_ambiguous_logos(self):
        reference = [
            '#EXTINF:-1 tvg-logo="https://logos.example/a.png" group-title="Pais A",Canal Compartido',
            "https://a.example/live.m3u8",
            '#EXTINF:-1 tvg-logo="https://logos.example/b.png" group-title="Pais B",Canal Compartido',
            "https://b.example/live.m3u8",
        ]
        blocked = ap.extraer_logos_bloqueados_por_identidad(reference)
        self.assertNotIn("canalcompartido", blocked.get("nombre", {}))

    def test_non_authorized_logo_survives_stream_url_rotation_by_tvg_id(self):
        reference = [
            '#EXTINF:-1 tvg-id="babyfirst.us" tvg-name="BabyFirst SD" tvg-logo="https://images.pluto.tv/babyfirst.png" group-title="Infantiles",BabyFirst SD',
            "https://old.example/babyfirst.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="babyfirst.us" tvg-name="BabyFirst SD" tvg-logo="https://1000logos.net/babyfirst.png" group-title="Infantiles",BabyFirst SD',
            "https://new.example/babyfirst.m3u8",
        ]
        result, stats = ap.restaurar_logos_historicos(
            current,
            reference,
            nombres_autorizados={"Canal Permitido"},
            logos_bloqueados_por_identidad=ap.extraer_logos_bloqueados_por_identidad(reference),
        )
        entry = next(x for x in result if x.startswith("#EXTINF"))
        self.assertIn('tvg-logo="https://images.pluto.tv/babyfirst.png"', entry)
        self.assertNotIn("1000logos.net", entry)
        self.assertEqual(stats["protegidos"], 1)

    def test_authorized_logo_override_updates_both_logo_attributes(self):
        current = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="TL+ (El Salvador)" tvg-logo="https://old.example/expired.png" logo="https://old.example/expired.png" group-title="Anime",TL+ (El Salvador)',
            "https://streams.example/tlplus.m3u8",
        ]
        correct = "https://kift.live/media/avatars/27ffc836-28d5-457b-9ebe-f65b0c2f5fb9/091fff8e-0e9e-46f9-b5ff-50cf24ce481b.png"
        result, _ = ap.restaurar_logos_historicos(
            current,
            [],
            nombres_autorizados={"TL+ (El Salvador)"},
            logos_autorizados_por_nombre={"TL+ (El Salvador)": correct},
        )
        entry = next(x for x in result if x.startswith("#EXTINF"))
        self.assertEqual(entry.count(correct), 2)
        self.assertNotIn("old.example", entry)

    def test_music_families_keep_mtv_vevo_totalmusic_then_group_rest(self):
        cat = "Música"
        lines = ["#EXTM3U"]
        lines += bloque("MTV", categoria=cat)
        lines += bloque("VEVO Latino", categoria=cat)
        lines += bloque("Totalmusic 80s", categoria=cat)
        lines += bloque("Salsa TV", categoria=cat)
        lines += bloque("Urban TV", categoria=cat)
        lines += bloque("Salsa TV [Opción 2]", categoria=cat)
        lines += bloque("The Retro Channel", categoria=cat)
        lines += bloque("Cumbia TV", categoria=cat)
        lines += bloque("The Retro Channel [Opción 2]", categoria=cat)
        result = ap.agrupar_familias_por_categoria(lines, lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "MTV", "VEVO Latino", "Totalmusic 80s",
            "Salsa TV", "Salsa TV [Opción 2]",
            "Urban TV",
            "The Retro Channel", "The Retro Channel [Opción 2]",
            "Cumbia TV",
        ])

    def test_rcn_mas_variants_stay_contiguous_inside_rcn_franchise(self):
        cat = "Entretenimiento Premium"
        original = ["#EXTM3U"]
        original += bloque("RCN Novelas SD", categoria=cat)
        original += bloque("RCN Más", categoria=cat)
        original += bloque("RCN Nuestra Tele HD", categoria=cat)
        current = ["#EXTM3U"]
        current += bloque("RCN Novelas SD", categoria=cat)
        current += bloque("RCN Más", categoria=cat)
        current += bloque("RCN Nuestra Tele HD", categoria=cat)
        current += [
            '#EXTINF:-1 tvg-name="RCN Más" group-title="Entretenimiento Premium",RCN Más [Opción 2]',
            "https://example.com/rcn-mas-option2.m3u8",
        ]
        current += [
            '#EXTINF:-1 tvg-name="RCN Más" group-title="Entretenimiento Premium",RCN Más [Opción 3]',
            "https://example.com/rcn-mas-option3.m3u8",
        ]
        result = ap.agrupar_familias_por_categoria(current, original)
        names = [ap.extraer_nombre(line) for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "RCN Novelas SD", "RCN Más", "RCN Más [Opción 2]",
            "RCN Más [Opción 3]", "RCN Nuestra Tele HD",
        ])

    def test_infantile_priority_survives_family_grouping(self):
        cat = "Infantiles"
        original = ["#EXTM3U"]
        original += bloque("Looney Tunes", categoria=cat)
        original += bloque("El Pájaro Loco", categoria=cat)
        original += bloque("Popeye", categoria=cat)
        original += bloque("Los Pitufos", categoria=cat)
        original += bloque("Heidi", categoria=cat)
        current = ["#EXTM3U"]
        current += bloque("Popeye", categoria=cat)
        current += bloque("Los Pitufos", categoria=cat)
        current += bloque("Heidi", categoria=cat)
        current += bloque("Looney Tunes", categoria=cat)
        current += bloque("El Pájaro Loco", categoria=cat)
        result = ap.agrupar_familias_por_categoria(current, original)
        names = [ap.extraer_nombre(line) for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Popeye", "Los Pitufos", "Heidi", "Looney Tunes", "El Pájaro Loco",
        ])

    def test_country_family_order_is_restored_after_source_insertions(self):
        cat = "República Dominicana"
        original = ["#EXTM3U"]
        original += bloque("Orbit TV", categoria=cat)
        original += bloque("Acento TV", categoria=cat)
        original += bloque("Elias Piña TV", categoria=cat)
        current = ["#EXTM3U"]
        current += bloque("Elias Piña TV", categoria=cat)
        current += bloque("Orbit TV", categoria=cat)
        current += bloque("Acento TV", categoria=cat)
        result = ap.agrupar_familias_por_categoria(current, original)
        names = [ap.extraer_nombre(line) for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, ["Orbit TV", "Acento TV", "Elias Piña TV"])

    def test_m3u_header_is_restored_to_first_line(self):
        cat = "Chile"
        current = [
            '#EXTINF:-1 tvg-name="Canal Uno" group-title="Chile",Canal Uno',
            "https://example.com/canal-uno.m3u8",
            "#EXTM3U",
        ]
        result = ap.agrupar_familias_por_categoria(current, current)
        self.assertEqual(result[0], "#EXTM3U")

    def test_country_suffixes_do_not_split_a_franchise(self):
        self.assertEqual(
            ap.clave_familia_canal("Vision Musica TV"),
            ap.clave_familia_canal("Vision Musica TV | PE"),
        )
        self.assertEqual(
            ap.clave_familia_canal("Sport Vision"),
            ap.clave_familia_canal("Sport Vision | DO"),
        )

    def test_max_families_group_without_merging_independent_brands(self):
        self.assertEqual(ap.clave_familia_canal("MAXC TV"), ap.clave_familia_canal("MAXC Family TV"))
        self.assertEqual(ap.clave_familia_canal("MAXC TV"), ap.clave_familia_canal("MAXC Comedy TV"))
        self.assertNotEqual(ap.clave_familia_canal("MAXC TV"), ap.clave_familia_canal("MAX2 TV"))
        self.assertEqual(ap.clave_familia_canal("MAXTV Movies"), ap.clave_familia_canal("MAXTV Retro"))

    def test_category_order_is_preserved_when_categories_are_interleaved(self):
        lines = ["#EXTM3U"]
        lines += bloque("Canal A", categoria="Primera")
        lines += bloque("Canal C", categoria="Segunda")
        lines += bloque("Canal B", categoria="Primera")
        lines += bloque("Canal D", categoria="Primera")
        result = ap.agrupar_familias_por_categoria(lines)
        entries = [line for line in result if line.startswith("#EXTINF")]
        cats = [ap.normalizar(ap.extraer_categoria(line)) for line in entries]
        names = [ap.extraer_nombre(line) for line in entries]
        self.assertEqual(cats, ["primera", "primera", "primera", "segunda"])
        self.assertEqual(names, ["Canal A", "Canal B", "Canal D", "Canal C"])



    def test_urls_duplicadas_no_permite_otros_canales(self):
        url = "https://example.test/otro-canal.m3u8"
        texto = "\n".join([
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="otro-id" tvg-name="Otro Canal" group-title="Competencia",Otro Canal',
            url,
            '#EXTINF:-1 tvg-id="otro-id" tvg-name="Otro Canal" group-title="Deportes",Otro Canal',
            url,
        ])
        entradas = ap.parsear_m3u(texto)
        self.assertEqual(ap.urls_duplicadas_no_autorizadas(entradas), [url])





    def test_tna_wrestling_channels_are_adjacent_but_remain_distinct(self):
        cat = "Deportes"
        lines = ["#EXTM3U"]
        lines += bloque("TNA Wrestling", categoria=cat)
        lines += bloque("Bellator MMA", categoria=cat)
        lines += bloque("TNA Wrestling Channel", categoria=cat)

        result = ap.agrupar_familias_por_categoria(lines, lines)
        names = [ap.extraer_nombre(line) for line in result if line.startswith("#EXTINF")]

        self.assertEqual(names[:2], ["TNA Wrestling", "TNA Wrestling Channel"])
        self.assertEqual(
            ap.clave_familia_canal("TNA Wrestling"),
            ap.clave_familia_canal("TNA Wrestling Channel"),
        )
        self.assertNotEqual(
            ap.nombre_familia_desde_extinf(
                '#EXTINF:-1 tvg-name="TNA Wrestling" group-title="Deportes",TNA Wrestling',
                "TNA Wrestling",
            ),
            ap.nombre_familia_desde_extinf(
                '#EXTINF:-1 tvg-name="TNA Wrestling Channel" group-title="Deportes",TNA Wrestling Channel',
                "TNA Wrestling Channel",
            ),
        )


    def test_los_pitufos_preserves_master_url_before_options_after_pipeline_reordering(self):
        def entry(display, url):
            return [
                f'#EXTINF:-1 tvg-name="Los Pitufos" group-title="Infantiles",{display}',
                url,
            ]

        original = ["#EXTM3U"]
        original += entry(
            "Los Pitufos",
            "https://pluto.example/channel/68a3a97fd8f7693ae3f8575f/master.m3u8?jwt=old",
        )
        original += entry("Los Pitufos [Opción 2]", "https://example.com/pitufos-2.m3u8")
        original += entry("Los Pitufos [Opción 3]", "https://example.com/pitufos-3.m3u8")

        current = ["#EXTM3U"]
        current += entry("Los Pitufos [Opción 3]", "https://example.com/pitufos-3.m3u8")
        current += entry(
            "Los Pitufos [Opción 3]",
            "https://pluto.example/channel/68a3a97fd8f7693ae3f8575f/master.m3u8?jwt=new",
        )
        current += entry("Los Pitufos", "https://example.com/pitufos-2.m3u8")

        result = sc._prioritize_infantiles(current, original)
        parsed = []
        for index, line in enumerate(result):
            if line.startswith("#EXTINF") and "Los Pitufos" in line:
                parsed.append((line.rsplit(",", 1)[-1], result[index + 1]))

        self.assertEqual(parsed, [
            ("Los Pitufos", "https://pluto.example/channel/68a3a97fd8f7693ae3f8575f/master.m3u8?jwt=new"),
            ("Los Pitufos [Opción 2]", "https://example.com/pitufos-2.m3u8"),
            ("Los Pitufos [Opción 3]", "https://example.com/pitufos-3.m3u8"),
        ])


    def test_moves_remaining_azteca_uno_and_tnt_novelas_into_premium_families(self):
        lines = ["#EXTM3U"]
        lines += [
            '#EXTINF:-1 group-title="Entretenimiento" tvg-name="Azteca Internacional",Azteca Internacional',
            "https://example.com/azteca-internacional.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento" tvg-name="Azteca UNO -1 hora",Azteca UNO -1 hora',
            "https://example.com/azteca-uno-1h.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento" tvg-name="Azteca UNO -1 hora",Azteca UNO -1 hora [Opción 2]',
            "https://example.com/azteca-uno-1h-2.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento" tvg-name="TNT Novelas",TNT Novelas (1080p)',
            "https://example.com/tnt-novelas-1080.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="TNT Series HD",TNT Series HD',
            "https://example.com/tnt-series.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="TNT Novelas HD",TNT Novelas HD',
            "https://example.com/tnt-novelas-hd.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azteca Internacional HD",Azteca Internacional HD',
            "https://example.com/azteca-int-hd.m3u8",
            '#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azteca UNO SD",Azteca UNO SD',
            "https://example.com/azteca-uno-sd.m3u8",
        ]
        result = sc._group_azteca_tnt_premium(lines)
        entries = []
        for index, line in enumerate(result):
            if line.startswith("#EXTINF"):
                name = line.rsplit(",", 1)[-1]
                category = (line.split('group-title="', 1)[1].split('"', 1)[0]
                            if 'group-title="' in line else "")
                url = result[index + 1] if index + 1 < len(result) else ""
                entries.append((name, category, url))

        moved_names = {"Azteca Internacional", "Azteca UNO -1 hora",
                       "Azteca UNO -1 hora [Opción 2]", "TNT Novelas (1080p)"}
        moved = [item for item in entries if item[0] in moved_names]
        self.assertEqual(len(moved), 4)
        self.assertTrue(all(item[1] == "Entretenimiento Premium" for item in moved))
        tnt_names = [item[0] for item in entries if item[0].startswith("TNT ")]
        self.assertEqual(tnt_names, ["TNT Series HD", "TNT Novelas HD", "TNT Novelas (1080p)"])
        azteca_names = [item[0] for item in entries if item[0].startswith("Azteca ")]
        self.assertEqual(azteca_names, [
            "Azteca Internacional HD", "Azteca Internacional",
            "Azteca UNO SD", "Azteca UNO -1 hora",
            "Azteca UNO -1 hora [Opción 2]",
        ])


    def test_historical_primary_url_stays_option_one_after_family_reordering(self):
        def entry(display, url):
            return [
                f'#EXTINF:-1 tvg-name="BabyFirst SD" group-title="Infantiles",{display}',
                url,
            ]

        original = ["#EXTM3U"]
        original += entry("BabyFirstSD", "https://master.example/babyfirst.m3u8?token=old")
        original += entry("BabyFirstSD [Opción 2]", "https://backup.example/babyfirst.m3u8")

        current = ["#EXTM3U"]
        current += entry("BabyFirstSD", "https://backup.example/babyfirst.m3u8")
        current += entry("BabyFirstSD [Opción 2]", "https://master.example/babyfirst.m3u8?token=new")

        result = sc._prioritize_historical_primary_urls(current, original)
        parsed = []
        for index, line in enumerate(result):
            if line.startswith("#EXTINF") and "BabyFirst" in line:
                parsed.append((line.rsplit(",", 1)[-1], result[index + 1]))

        self.assertEqual(parsed, [
            ("BabyFirstSD", "https://master.example/babyfirst.m3u8?token=new"),
            ("BabyFirstSD [Opción 2]", "https://backup.example/babyfirst.m3u8"),
        ])


if __name__ == "__main__":
    unittest.main()
