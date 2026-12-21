# Investigación FAST — REMOW / Anime Onegai: distribución en Chile y límite de adquisición

## Evidencia primaria

REMOW publicó el 11 de junio de 2024 que su servicio Anime Onegai operaba seis canales FAST especializados en anime para Latinoamérica. El comunicado identifica estos seis canales:

1. canal Anime Onegai (general)
2. canal Anime Onegai Acción
3. canal Anime Onegai Deportes
4. canal Anime Onegai Drama
5. canal Anime Onegai Música
6. canal Anime Onegai SCI-FI

El mismo comunicado indica que los cinco canales nuevos se distribuyeron por LG Channels desde el 13 de mayo de 2024 en México, Argentina, Chile, Perú y Colombia. LG publicó un comunicado coincidente que confirma los países y la disponibilidad de subtítulos y doblaje en español.

Fuentes oficiales:
- REMOW: https://www.remow.com/news/179/
- LG Newsroom: https://www.lg.com/global/newsroom/news/media-entertainment-solution/lg-smart-tv-users-first-to-explore-anime-onegai-free-service-with-launch-on-lg-channels/

## Estado de los seis registros en FAST

Se agregaron seis registros a fast/catalogs/catalog.json con:
- proveedor REMOW;
- países de distribución histórica: CL, MX, AR, PE y CO;
- idiomas declarados: español y japonés;
- socio de distribución: LG Channels;
- catalog_status = catalog_only;
- availability_status = historical_distribution_confirmed_current_unverified;
- playback_sources vacío.

No se asignó una URL de reproducción. Los comunicados prueban que hubo distribución FAST en Chile, pero no publican manifiestos HLS/DASH para terceros ni acreditan autorización de redistribución externa. La disponibilidad actual de cada canal en LG Channels también debe reconfirmarse.

## Vía concreta para obtener el feed original

La ruta legítima es REMOW / Anime Onegai como titular-operador, o LG Channels como plataforma distribuidora. El requerimiento técnico debe solicitar:
- confirmación de continuidad y lineup actual para Chile;
- disponibilidad de cada una de las seis señales como feed B2B;
- manifiesto HLS/DASH y mecanismo documentado de autenticación;
- EPG XMLTV/JSON;
- idioma y pista de audio/subtítulos por canal;
- derechos de uso, distribución y redistribución para el proyecto y territorio Chile;
- condiciones de georrestricción, DRM, anuncios SSAI, expiración y rotación de credenciales.

No se inspeccionan aplicaciones privadas ni se extraen cookies, tokens temporales o claves DRM. Sin entrega B2B y permiso escrito, los registros permanecen solo como catálogo y no se exportan a M3U.

## Resultado

Este es un hallazgo más fuerte que una simple ficha de catálogo: hay prueba oficial de que los seis canales FAST se distribuyeron en Chile mediante LG Channels en 2024. Aun así, no constituye una fuente pública de reproducción. El siguiente paso técnico requiere documentación/entrega de partner por REMOW o LG.
