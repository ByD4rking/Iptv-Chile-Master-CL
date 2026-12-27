# Investigación FAST — candidatos adicionales y vías de adquisición (2026-12-21)

Esta investigación pertenece exclusivamente a `generador-fast/`. No modifica Pluto, listas maestras ni la reproducción publicada.

## Hallazgos nuevos

### 1. Suyai TV (Chile) — candidato de adquisición directa

- Sitio oficial: https://suyaitv.cl/
- Página institucional: https://suyaitv.cl/acerca-de-suyai-tv/
- Contacto publicado por el titular: suyaitv@suyaitv.cl
- La propia organización declara que entrega gratuitamente su señal de streaming a más de 240 cableoperadoras, plataformas OTT y televisiones digitales comunitarias en Iberoamérica.
- La página pública utiliza un reproductor embebido; el inventario auxiliar consultado identifica un iframe en https://suyaitv.cl/player2/, no un manifiesto HLS público verificable.

**Clasificación FAST:** `catalog_only` / vía de adquisición prioritaria. La declaración de distribución a operadores hace razonable solicitar directamente al titular un feed de partner, EPG, territorios autorizados y condiciones de redistribución. No equivale a permiso para extraer el reproductor ni redistribuir la señal. No añadir URL de reproducción a M3U.

### 2. TV Senado (Chile) — candidato HLS por validar

- Sitio oficial: https://tv.senado.cl/
- Un inventario externo de canales identifica la ruta `https://janus-tv-ply.senado.cl/playlist/playlist.m3u8` y un reproductor oficial en `https://janus-tv.senado.cl/embed.php`.
- El dominio HLS pertenece al espacio del Senado, pero la evidencia consultada que relaciona la ruta exacta con el reproductor procede de un índice de terceros, no de documentación oficial del Senado.
- El sitio oficial muestra emisiones y sesiones, pero no se ha demostrado que la señal sea continua 24/7.

**Clasificación FAST:** candidato técnico, pendiente de confirmación directa del titular. No marcar `verified`; no exportar a M3U. Antes de promoverlo se requiere probar manifiesto, variante y segmento desde el runner, confirmar continuidad/territorio y obtener autorización escrita para redistribución.

### 3. SOMOS FAST — expansión de distribución confirmada

- Anuncio del titular: https://www.somosfast.com/es/post/somos-fast-agrega-canales-y-expande-su-distribuci%C3%B3n-en-usa-m%C3%A9xico-y-latam-en-la-plataforma-cine-de
- Canales confirmados en The Roku Channel para Chile y otros mercados hispanohablantes: Cine de Horror y Cine en Español.
- El comunicado también identifica Novelas de Siempre como canal producido y distribuido por SOMOS FAST, pero no confirma en ese mismo anuncio su disponibilidad en Chile.
- El comunicado confirma distribución lineal y AVOD, no un feed HLS directo para redistribución externa.

**Clasificación FAST:** mantener como catálogo oficial; priorizar solicitud de feed/partner y permiso. No convertir la disponibilidad en Roku en una URL M3U.

## Decisiones de implementación

1. No incorporar URLs encontradas en repositorios comunitarios como señales autorizadas.
2. Mantener separados los estados de catálogo, prueba técnica y autorización legal.
3. Para Suyai TV, solicitar al titular una entrega B2B: HLS estable, EPG/XMLTV, países permitidos, requisitos de acceso, condiciones de redistribución y duración del permiso.
4. Para TV Senado, pedir confirmación de que la ruta HLS indicada es el endpoint oficial autorizado y consultar las condiciones de reutilización.
5. Para SOMOS FAST, solicitar un feed lineal autorizado y el alcance territorial para Chile.
6. No publicar ninguna de estas señales en `ALL.m3u` ni en listas por plataforma hasta que cumplan las reglas del generador: HTTPS HLS verificable, estado `verified` y autorización documentada.

## Fuentes consultadas

- Suyai TV, sitio oficial: https://suyaitv.cl/
- Suyai TV, acerca de y distribución a operadores: https://suyaitv.cl/acerca-de-suyai-tv/
- TV Senado, sitio oficial: https://tv.senado.cl/
- SOMOS FAST, anuncio oficial de distribución: https://www.somosfast.com/es/post/somos-fast-agrega-canales-y-expande-su-distribuci%C3%B3n-en-usa-m%C3%A9xico-y-latam-en-la-plataforma-cine-de
- Índice comunitario usado solo como pista para la ruta de TV Senado: https://github.com/Alplox/json-teles/blob/main/channels.json
