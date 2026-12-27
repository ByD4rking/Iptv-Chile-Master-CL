# Investigación FAST — Sony Pictures y distribución de feeds (21-12-2026)

## Canales oficiales Sony Pictures identificados

Fuente del titular: https://conectados.sonypictures.com/fast-channels/

El portal oficial de Sony Pictures presenta cuatro canales FAST relevantes para el catálogo en español:

| Canal | Enfoque descrito por Sony | Tratamiento |
|---|---|---|
| Shark Tank México | Formato de negocios y emprendimiento | `catalog_only` |
| Escape Perfecto | Reality/competencia latinoamericana | `catalog_only` |
| Cinema | Películas de acción, comedia, aventura y drama | `catalog_only` |
| Dramon | Series y dramas como Doña Bárbara, Blue Demon y Señorita Pólvora | `catalog_only` |

Se añadieron cuatro registros al catálogo FAST con proveedor `sony_pictures`, sin playback_sources. No se asignan países ni socios de distribución porque la página consultada no basta para confirmar disponibilidad territorial ni un feed de reproducción exportable.

**Importante:** Cinema es un canal de películas general. La fuente no confirma que sea un canal dedicado a Marvel o DC.

## Hallazgo de infraestructura: cómo se entregan feeds a plataformas

### Wurl — Global FAST Pass
Fuente oficial: https://www.wurl.com/solutions/global-fast-pass/

Wurl declara que prepara y distribuye canales de titulares hacia más de 50 plataformas, incluidas Roku, Samsung TV Plus, LG Channels y Vizio. La cadena incluye transcodificación, programación, metadatos/EPG, subtítulos, DRM, enrutamiento publicitario y monitoreo. La distribución requiere acuerdos directos con las plataformas; Wurl no negocia esos acuerdos por el titular.

FAQ oficial: https://www.wurl.com/faq/

Wurl remite a guías de integración para especificaciones de ingestión y restream, pero no expone un catálogo universal de HLS abierto para extracción pública.

### SoFast — catálogo y entrega
Fuentes oficiales:
- https://www.sofast.tv/es/for-distributors/index.html
- https://www.sofast.tv/es/broadcasters/index.html
- https://www.sofast.tv/submit-your-channel/

SoFast declara entrega HLS, DASH y SRT, EPG XMLTV y distribución a plataformas y operadores. Su catálogo y selección de canales se solicitan como servicio de distribución; la documentación pública no equivale a URLs de reproducción públicas ni a autorización para redistribuir señales.

### Amagi CONNECT
Fuente oficial: https://www.amagi.com/products/amagi-connect

Marketplace B2B para conectar propietarios de contenido y plataformas, gestionar adquisición/distribución y seguimiento de entregas. Es una posible vía para descubrir proveedores y negociar acceso; no es un feed M3U abierto.

## Consecuencia para el proyecto

1. Se amplía el catálogo oficial con cuatro canales Sony Pictures.
2. Ninguno se marca como reproducible: no se encontró un manifiesto HLS público y autorizado.
3. La vía de adquisición más realista para estos canales es el titular/distribuidor (Sony Pictures o su socio), con feed y derechos por territorio.
4. Wurl, SoFast y Amagi se registran como infraestructura B2B; no como fuentes de reproducción abiertas.
5. No se enviaron formularios, solicitudes ni comunicaciones a proveedores.
6. No se modificaron Pluto TV, las listas maestras ni los workflows ajenos a FAST.

## Estado de verificación

- Catálogo oficial documentado: sí.
- Canales añadidos como `catalog_only`: cuatro.
- HLS público directo comprobado: ninguno.
- Autorización de redistribución acreditada: ninguna.
- M3U FAST reproducible generado por estos hallazgos: ninguno.
