# FAST — corrección de estado Anime Onegai y revisión de adquisición (2026-12-21)

## Corrección del catálogo

Se corrigió la clasificación de los seis registros REMOW en `fast/catalogs/catalog.json`:
- Anime Onegai (principal): cese anunciado para el 30-09-2025 y cierre de la operación OTT en octubre de 2025; se conserva como registro histórico inactivo.
- Anime Onegai Acción, Deportes, Drama, Música y SCI-FI: distribución histórica en LG Channels documentada, pero su estado actual individual permanece **sin confirmar**. El cierre del canal principal y de la OTT no demuestra que las cinco señales temáticas también hayan cesado.

Los cinco temáticos permanecen `catalog_only`, con `playback_sources=[]`; no se exportan a M3U hasta confirmar disponibilidad y un feed autorizado. La clasificación anterior que marcaba los seis como cerrados fue demasiado amplia y queda corregida.

Fuentes:
- LG, anuncio histórico de disponibilidad: https://www.lg.com/global/newsroom/news/media-entertainment-solution/lg-smart-tv-users-first-to-explore-anime-onegai-free-service-with-launch-on-lg-channels/
- TAVI Latam, cierre de Anime Onegai y confirmación posterior de REMOW: https://tavilatam.com/en/latin-america-anime-onegal-shuts-down-definitively/
- ANMTV, anuncio de cese del canal FAST: https://www.anmtvla.com/2025/09/anime-onegai-canal-fast-de-la.html

## Sony Pictures FAST: límite de la fuente

El portal oficial de Sony Pictures identifica cuatro canales FAST para su ecosistema de distribución:
- DRAMON
- CINEMA
- SHARK TANK MÉXICO
- ESCAPE PERFECTO

La página confirma catálogo y propuesta de distribución, pero no publica manifiestos HLS/DASH, EPG técnica ni permiso de redistribución externa. Los cuatro registros siguen como `catalog_only`, con `playback_sources=[]`. No inferir que Cinema sea un canal Marvel/DC: la descripción oficial lo define como cine de acción, comedia, aventura y drama.

Fuente oficial: https://conectados.sonypictures.com/fast-channels/

## Hallazgo de adquisición: SoFast

SoFast declara entregar canales en HLS, DASH y SRT, con EPG XMLTV dinámica, y operar un catálogo comercial de canales FAST. Es una vía B2B potencial para obtener feeds legítimos, no un repositorio público de URLs. Su catálogo y acceso a señales requieren solicitud comercial y validación de derechos/territorios. No se envió formulario ni se contactó al proveedor.

Fuentes:
- Distribución y formatos: https://www.sofast.tv/es/for-distributors/index.html
- Distribución de canales: https://www.sofast.tv/es/tv-distribution/index.html
- Propietarios de contenido: https://www.sofast.tv/for-content-owners/index.html

## Estado técnico y próximos pasos

- No se encontró en estas fuentes un manifiesto público HLS/DASH reproducible y autorizado para incorporar.
- Los registros Sony y REMOW no deben exportarse como canales reproducibles.
- Prioridad: documentar una fuente oficial que entregue feed B2B, formato, EPG, territorio, autenticación documentada y derechos de redistribución.
- No extraer tokens/cookies/DRM de aplicaciones o sesiones de usuario.
- No modificar Pluto ni listas maestras; todo cambio permanece en `feature/fast-generator`.

## Control de validación

La actualización del catálogo se ejecuta en GitHub Actions. Una ejecución cancelada por concurrencia no equivale a un fallo de pruebas; debe existir una ejecución posterior con conclusión `success` para considerar validado el cambio.
