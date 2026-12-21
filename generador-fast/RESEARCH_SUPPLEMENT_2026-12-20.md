# FAST — suplemento de investigación (20-12-2026)

Este archivo amplía la investigación de `fast/RESEARCH.md`. Se limita al módulo FAST; no modifica Pluto, la lista maestra ni otros módulos.

## Nuevos titulares y señales localizados en fuentes primarias

### Sony Pictures Entertainment — catálogo FAST para Latinoamérica

Fuente oficial:
- https://conectados.sonypictures.com/fast-channels/

La página oficial de Sony Pictures Entertainment describe un portafolio FAST en español y enumera cuatro canales:
- **DRAMON:** series y novelas latinoamericanas; la página cita Doña Bárbara, Blue Demon y Señorita Pólvora.
- **CINEMA:** películas de acción, comedia, aventura y drama.
- **SHARK TANK MÉXICO:** programación del formato de emprendimiento.
- **ESCAPE PERFECTO:** realities de competencia latinoamericanos.

La fuente confirma que Sony ofrece oportunidades comerciales y alianzas en el ecosistema FAST. No publica manifiestos M3U/HLS, API abierta de reproducción ni condiciones de sublicencia para una playlist independiente. Chile no se confirma como territorio de cada canal. Clasificación: **titulares/canales FAST comerciales; catalog_only**.

Referencias complementarias oficiales:
- https://conectados.sonypictures.com/produccion-original/shark-tank-mexico/
- https://conectados.sonypictures.com/spe-connect/

### Caracol Televisión — Caracol Mix

Fuente oficial:
- https://caracolinternacional.com/caracol-television-une-fuerzas-con-amagi-para-lanzar-su-primer-canal-fast-en-latinoamerica/

Caracol Internacional confirmó el lanzamiento de **Caracol Mix**, su primer canal FAST internacional, con una selección de éxitos de Caracol Televisión y distribución prevista para América Latina. La nota confirma la alianza con Amagi para playout, programación, analítica y monetización. No enumera países concretos, no publica HLS/M3U y no concede permiso de redistribución externa. Clasificación: **canal FAST real; alcance LATAM anunciado, Chile por confirmar; catalog_only**.

### Canal 1 Ñuble — señal oficial en vivo y programación verificables

Fuente oficial:
- https://www.canal1.cl/

La web oficial muestra un reproductor de señal en vivo, programación diaria, 19 programas en parrilla y datos de cobertura de señal abierta/cable. Esto confirma que el broadcaster mantiene una señal online oficial y actividad editorial actual. Sin embargo, la página pública consultada no documenta un manifiesto HLS destinado a terceros ni términos de redistribución. No se debe copiar el endpoint desde el reproductor ni tratar la URL comunitaria como feed autorizado.

Clasificación: **broadcaster local activo; live_web_confirmed; HLS público autorizado no confirmado; candidate**.

### TVD — contraste regulatorio de canales regionales

Fuente:
- https://www.tvd.cl/listado-de-canales-region-del-biobio/

El listado de TVD, actualizado en la página al 15-10-2026, permite contrastar concesionarios y señales de televisión digital terrestre por localidad. Para la Región del Biobío identifica, entre otros, concesionarios y canales virtuales de TV abierta. Es una fuente útil para validar existencia/concesionario de señales terrestres, pero no acredita streaming por internet, derechos FAST ni feeds HLS.

Clasificación: **fuente de validación de broadcaster/concesión; no fuente de reproducción**.

## Matriz de esta ronda

| Titular / señal | Evidencia oficial | Chile | HLS/M3U público autorizado | Estado |
|---|---|---|---|---|
| Sony Pictures: DRAMON | Página oficial de oportunidades FAST | No confirmado por canal | No localizado | catalog_only |
| Sony Pictures: CINEMA | Página oficial de oportunidades FAST | No confirmado por canal | No localizado | catalog_only |
| Sony Pictures: SHARK TANK MÉXICO | Página FAST y ficha de programa | No confirmado por canal | No localizado | catalog_only |
| Sony Pictures: ESCAPE PERFECTO | Página oficial de oportunidades FAST | No confirmado por canal | No localizado | catalog_only |
| Caracol Mix | Comunicado oficial de Caracol Internacional / Amagi | LATAM anunciado; Chile no individualizado | No localizado | catalog_only |
| Canal 1 Ñuble | Sitio oficial con señal en vivo y parrilla | Sí, broadcaster de Ñuble | No confirmado | candidate |
| TVD / concesionarios regionales | Directorio de TV digital terrestre | Por localidad | No aplica | metadata_only |

## Resultado y próximos pasos

- Se añaden **5 canales FAST comerciales** con titular identificado: DRAMON, CINEMA, SHARK TANK MÉXICO, ESCAPE PERFECTO y Caracol Mix.
- Se confirma actividad y señal web oficial de Canal 1 Ñuble, pero no se acredita HLS público reutilizable.
- TVD sirve para contrastar concesionarios y cobertura terrestre, no como catálogo de streams.
- **0 manifiestos HLS públicos con autorización de redistribución confirmada; 0 canales pasan a verified; 0 playlists activas modificadas.**
- No se han enviado correos, solicitudes, formularios ni aceptado términos.
- La siguiente búsqueda debe priorizar catálogos oficiales de titulares y páginas de distribución B2B con feeds/EPG licenciables, además de broadcasters locales con enlaces de streaming expresamente publicados para terceros.
