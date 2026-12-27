# FAST: ruta oficial para obtener feeds y distribuir canales

Fecha de investigación: 2026-12-22

## Hallazgo principal

La disponibilidad de un canal FAST en una aplicación o plataforma no implica que exista un HLS público autorizado para copiar a una playlist independiente. Los feeds de entrega suelen formar parte de una relación de distribución entre titular, proveedor de playout/SSAI y plataforma. El método sostenible es conseguir un feed de partner, con territorios y derechos definidos, y después automatizar su validación y exportación.

## Vías oficiales verificadas

### Amagi CONNECT
- Portal: https://www.amagi.com/products/amagi-connect
- Amagi presenta CONNECT como marketplace para conectar propietarios de contenido y plataformas FAST, descubrir canales, solicitar conexiones y cerrar acuerdos.
- La página declara más de 400 canales y más de 50 plataformas con perfiles publicados.
- Es una vía para negociar acceso y entrega; no es un directorio público de URLs HLS ni concede por sí sola derechos de redistribución.
- Flujo recomendado: registrar el proyecto como plataforma/distribuidor, identificar titulares, solicitar conexión, acordar territorios/modelo comercial y solicitar feed de integración + EPG + especificación de anuncios/SSAI.

### XITE
- Página oficial de distribución: https://www.xite.com/business
- XITE declara acuerdos de distribución FAST con plataformas como Amazon Fire TV, LG, Pluto TV, Rakuten TV, Roku y Samsung TV Plus.
- La página identifica a Marius Brok, VP Legal & Business Affairs, como contacto de Distribution Partnerships.
- XITE explica que sus canales FAST se producen en cooperación con socios de plataforma; esto respalda solicitar un acuerdo de distribución y feed de partner, no reutilizar endpoints comunitarios.
- Contacto general: https://xite.com/en/about

### Canela Media
- FAQ corporativa: https://canelamedia.com/faqs/
- Canela describe sus relaciones OTT y el canal de contacto corporativo para consultas/alianzas.
- No se ha encontrado una confirmación corporativa pública de los endpoints HLS encontrados en índices comunitarios.
- Próximo paso técnico/legal: solicitar al área de partnerships el feed de distribución para Chile/LATAM, EPG, política de anuncios, condiciones de reproducción y autorización expresa para playlist externa.

### Globo / GE TV
- Anuncio corporativo: https://historia.globo.com/historia-grupo-globo/noticias/noticia/globo-lanca-a-ge-tv.ghtml
- Globo informa disponibilidad digital y distribución en Globoplay, Samsung TV Plus, Claro, LG y TCL.
- No se ha confirmado oficialmente el endpoint CloudFront candidato ni un permiso de redistribución.
- La ruta correcta es acuerdo con Globo y feed técnico entregado para distribución autorizada.

## Requisitos mínimos antes de activar un canal

1. Confirmación escrita del titular o distribuidor autorizado.
2. Derechos y territorios permitidos (por ejemplo, Chile, LATAM o Brasil).
3. Feed de reproducción entregado para la integración, sin extraer cookies, sesiones o tokens privados.
4. EPG y metadatos: nombre, logo, idioma, clasificación, zona horaria y guía.
5. Reglas de anuncios/SSAI, atribución y restricciones de marca.
6. Validación automatizada: manifiesto, variantes, segmentos, pistas de audio/video y decodificación de muestra.
7. Prueba de reproducción en un cliente final compatible.
8. Solo entonces estado `verified` y exportación M3U, siempre que la autorización incluya redistribución externa.

## Estado de candidatos técnicos

Los endpoints de Canela, wedotv, Vevo, XITE y GE TV que proceden de índices comunitarios siguen etiquetados como `community_reference_only`. Aunque alguno pase HLS o decodificación, eso no demuestra que el titular lo haya publicado para redistribución.

RTVC y TV Senado son candidatos vinculados a páginas oficiales y ya habían pasado pruebas HLS previas, pero siguen con autorización `unknown`. El lote ampliado de 10 canales debe confirmar ahora la decodificación A/V.

## Decisión de implementación

- Mantener el catálogo de descubrimiento separado de las señales verificadas.
- No convertir URLs de páginas web o reproductores embebidos en supuestos feeds.
- No promover un candidato por el mero hecho de responder HTTP/HLS.
- No exportar feeds con autorización desconocida.
- No mezclar estos procesos, archivos ni workflows con Pluto TV o la lista maestra.


## Resultado del lote técnico de 10 candidatos (2026-12-22)

Workflow: https://github.com/ByD4rking/Iptv-Chile-Master-CL/actions/runs/50931530111  
Artefacto: `fast-candidate-probe-report` (informe JSON del lote).

| Canal | HLS | Decodificación A/V de 5 s | Observación |
|---|---|---|---|
| Canela TV Internacional | OK | Falló | FFprobe no encontró pistas de audio/video |
| Canela Music Hits | Falló | No ejecutada | Error de red |
| Canela Regional MX | Falló | No ejecutada | Error de red |
| wedotv Amor | OK | Falló | Solo apareció pista de subtítulos |
| Vevo Latino | OK | Falló | Sin pistas de audio/video detectadas |
| XITE 60s & 70s Groove | OK | OK | Audio y video decodificados |
| GE TV Brasil | OK | OK | Audio y video decodificados |
| Señal Colombia | OK | OK | Audio y video decodificados |
| Canal Institucional | OK | OK | Audio y video decodificados |
| TV Senado Chile | OK | OK | Audio y video decodificados |

**Resultado:** 5 de 10 candidatos superaron la decodificación A/V de una muestra de 5 segundos. El workflow terminó en `failure` porque los otros cinco no superaron todas las comprobaciones; el informe se publicó correctamente.

Este resultado es únicamente técnico. No confirma continuidad prolongada, compatibilidad en el reproductor final ni derechos de redistribución. Los diez candidatos mantienen `authorization: unknown`; ninguno fue promovido al catálogo reproducible ni exportado a M3U. XITE, GE TV y los tres canales institucionales deben seguir en sus respectivas categorías de candidato hasta obtener confirmación del titular y una prueba en cliente final.

El siguiente control debe priorizar pruebas prolongadas y reproducibles de los cinco candidatos A/V positivos, además de obtener feed/EPG y autorización expresa de distribución. No se debe cambiar el estado de autorización por el resultado de FFmpeg.


## Revisión de condiciones de uso: RTVC y TV Senado

### RTVC Colombia
- El manual oficial de políticas editoriales para sitios web y redes sociales de RTVC indica expresamente que el streaming en vivo no se puede retransmitir en otros medios web sin autorización expresa de RTVC.
- La política operacional de propiedad intelectual de RTVC también reserva la reproducción, transmisión, distribución y comunicación pública de sus contenidos sin consentimiento/autorización escrita, salvo el acceso personal y no comercial previsto por la plataforma.
- Referencias públicas: https://s3.amazonaws.com/rtvc-assets-qa-sistemasenalcolombia.gov.co/manual_de_politicas_editoriales_para_sitios_web_y_rrss_v8.pdf y https://s3.amazonaws.com/rtvc-assets-qa-sistemasenalcolombia.gov.co/archivos/j-a-4_-_politica_operacional_de_propiedad_intelectual.pdf
- **Decisión:** Señal Colombia y Canal Institucional pueden pasar la prueba técnica, pero no se deben retransmitir ni incluir en M3U externa hasta recibir autorización expresa y escrita de RTVC. La página de contacto institucional publica correspondencia@rtvc.gov.co como canal oficial para solicitudes.

### TV Senado Chile
- La página oficial sobre uso de registros audiovisuales de sesiones establece condiciones para reproducir ese material de archivo y reserva derechos; no equivale por sí sola a una licencia de redistribución de la señal lineal en vivo.
- Referencia: https://tv.senado.cl/tvsenado/uso-de-los-registros-audiovisuales-de-las-sesiones/2019-04-23/145409.html
- **Decisión:** mantener autorización `unknown` y solicitar confirmación específica para retransmitir la señal en vivo mediante una playlist IPTV externa. No extrapolar los términos del archivo audiovisual a la señal lineal.

La prueba A/V positiva de los cinco canales del lote no cambia estas condiciones jurídicas ni su estado de autorización.
