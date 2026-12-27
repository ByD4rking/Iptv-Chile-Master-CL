# Investigación FAST — suplemento Q (21-12-2026)

## 1. LG Channels EE. UU.: comprobación de nombres y números de canal

Fuente primaria consultada: https://www.lg.com/us/lg-channels

La página oficial identifica expresamente:
- All Chewed Up — canal 103.
- Mohr Stories — canal 114.
- Matthew Berry's Fantasy Life — canal 110.
- Majordomo TV with David Chang — canal 111.

También muestra las marcas/canales Stories by AMC, 50 Cent Action, Baby Shark, Chip & Jo: Feels Like Home, Hallmark Movies & More, ION, Law & Order, Lifetime Movie Favorites, LiveNOW from FOX, The Martha Stewart Channel, MLB, NFL Channel, Property Brothers y Shark Tank.

Corrección de calidad de datos aplicada:
- Se conservaron números oficiales solo donde LG los publica expresamente (103, 110, 111 y 114).
- Para el resto se usan claves internas con prefijo `us-`; no se presentan como IDs oficiales de LG.
- Se normalizó el nombre a "Majordomo TV with David Chang".
- "Simply Symons" y "Why'd They Wear That?" aparecen como programas asociados al canal 103, no como canales separados. No se duplicaron como canales FAST.
- Todos estos registros siguen limitados a EE. UU. y `catalog_only`; sin HLS ni permiso de redistribución.

LG declara que su lineup puede variar por país/modelo. La página estadounidense no confirma disponibilidad en Chile.

## 2. NASA+: contenido público no equivale a un feed FAST abierto

Fuentes oficiales:
- NASA+ y transición desde NASA Television: https://www.nasa.gov/general/nasa-embraces-streaming-service-to-reach-inspire-artemis-generation/
- NASA Live: https://www.nasa.gov/live/?channel=media
- NASA+ en discovery+ live channels: https://www.nasa.gov/news-release/nasa-debuts-on-discovery-coming-soon-to-hbo-max/

NASA informa que NASA Television fue retirado y que NASA+ ofrece streaming gratuito, eventos en vivo y programación bajo demanda. En 2026 anunció que un feed continuo de programación NASA+ se transmite en los canales en vivo de discovery+.

Esto no acredita un manifiesto HLS público ni convierte automáticamente a NASA+ en un canal FAST libremente redistribuible. No se agregó al catálogo exportable ni se inventó un enlace de reproducción. Puede mantenerse como candidato de investigación editorial, separado de los feeds M3U.

## 3. Mejora técnica: prueba profunda HLS

Se añadió `python fast/src/generator.py --probe-playback`.

La prueba:
1. Descarga el manifiesto HLS por HTTPS.
2. Si es una master playlist, sigue una variante.
3. Busca el primer segmento de medios referenciado.
4. Descarga una muestra del segmento.
5. Rechaza redirecciones a HTTP, URLs con credenciales o parámetros sensibles y recursos vacíos.

El modo anterior `--probe` se conserva para validar solo la firma `#EXTM3U`.

La prueba profunda demuestra que un segmento responde en ese momento; no garantiza continuidad, disponibilidad en Chile ni derechos de redistribución. Para marcar `verified` sigue siendo obligatoria la autorización documentada.

## 4. Estado

- No se añadieron URLs de reproducción inventadas.
- No se añadieron señales extraídas de sesiones privadas.
- No se modificó Pluto ni la lista maestra.
- La rama sigue siendo `feature/fast-generator`.
