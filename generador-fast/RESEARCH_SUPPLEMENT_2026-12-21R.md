# Investigación FAST — suplemento R (21-12-2026)

## Samsung TV Plus Brasil: lineup oficial ampliado

Fuente primaria:
https://www.samsung.com/br/tvs/smart-tv/samsung-tv-plus/

La página oficial brasileña publica categorías y canales con sus identificadores. Se incorporaron 65 entradas nuevas al catálogo FAST, todas limitadas a `BR` y en estado `catalog_only`.

Categorías y ejemplos:
- Noticias: CNN Brasil Money, Times Brasil CNBC, BM&C News, Veja+, Canal UOL, NBC News NOW, Euronews Português y Bloomberg TV.
- Canales locales: TV Cultura Fast, TV Aparecida, REDEVIDA, Canal Rural, BR IN TV y Cultne.tv.
- Novelas: Reis, Malhação Fast, Amor de Aluguel, Wedotv Amor Pele Selvagem y Novelíssima.
- Reality: MasterChef Brasil, Shark Tank Brasil, Negócio Fechado, MTV Catfish y MTV Jovens e Mães.
- Infantil: Turma da Mônica, 3 Palavrinhas, BABY SHARK TV, O Reino Infantil, Car City Adventures, Toon Goggles, Moranguinho, Os Padrinhos Mágicos, As Tartarugas Ninja, Bob Esponja, Sonic e Inspetor Bugiganga.
- Geek/anime: Pokémon, Naruto, Boruto, One Piece, Death Note, Hunter x Hunter, SATO+ y Ubisoft TV Brasil.
- Música: Qello Concerts, The Rolling Stones Takeover, CJ ENM K-POP, SMTOWN, NEW KPOP, Trace Brasil, Qwest TV y Stingray Classica.
- Humor: PORTATV, Mr. Bean, Kenan & Kel, Nickelodeon iCarly, The Pet Collective, FailArmy y Just for Laughs Gags.

Se excluyó expresamente Pluto TV Anime del lineup brasileño para mantener el aislamiento entre FAST y el módulo Pluto.

## Precaución con identificadores y cambios de lineup

Samsung indica que la programación puede cambiar o discontinuarse. Los IDs se guardan por territorio y proveedor; no se presume que un número de canal de Brasil sea válido en México, Estados Unidos o Chile.

Se detectó una discrepancia que queda pendiente de resolver: una nota oficial antigua de Samsung Brasil asignó el número 2286 al canal GOAT, mientras que el lineup brasileño actual muestra Pluto TV Anime con el mismo número. No se importó GOAT con ese ID ni se mezclaron ambas señales; requiere confirmación actual de Samsung antes de corregirlo.

Fuentes:
- Samsung TV Plus Brasil lineup: https://www.samsung.com/br/tvs/smart-tv/samsung-tv-plus/
- Samsung Newsroom Brasil, GOAT y número 2286 (15-01-2025): https://news.samsung.com/br/canal-goat-chega-ao-samsung-tv-plus-com-campeonatos-ao-vivo

## Estado global actualizado

- 236 registros.
- 14 proveedores.
- Samsung TV Plus: 149 registros (EE. UU. 71, México 13, Brasil 65).
- LG Channels: 20 registros (Chile/región LATAM 2, EE. UU. 18).
- 0 URLs de playback verificadas.
- 0 M3U FAST de canales reales exportables por falta de feeds autorizados.

La ampliación del catálogo es metadata de descubrimiento, no señal reproducible.

## Mejora del generador: probe de playback HLS

Se incorporó `--probe-playback`, que:
1. Descarga el manifiesto HLS.
2. Sigue una variante si la URL apunta a una master playlist.
3. Encuentra el primer segmento de medios.
4. Descarga una muestra del segmento por HTTPS.
5. Rechaza URLs inseguras, redirecciones no HTTPS, parámetros sensibles y respuestas vacías.

Los tests automatizados cubren el flujo de master playlist, variante y segmento, además del caso sin segmentos. Esta prueba técnica no demuestra por sí sola derechos de redistribución ni disponibilidad sostenida.

## Fuentes primarias consultadas

- Samsung TV Plus Brasil: https://www.samsung.com/br/tvs/smart-tv/samsung-tv-plus/
- Samsung Newsroom Brasil — oferta deportiva 2026: https://news.samsung.com/br/alem-do-futebol-samsung-tv-plus-reune-20-canais-esportivos-gratuitos-com-transmissoes-ao-vivo
- LG Channels USA: https://www.lg.com/us/lg-channels
- NASA Live (separado de feeds FAST exportables): https://www.nasa.gov/live/?channel=media
