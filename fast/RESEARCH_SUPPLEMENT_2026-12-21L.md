# FAST — suplemento de investigación L (2026-12-21)

## Actualización de CJ ENM: canales nuevos aún no confirmados como lanzados

La actualización oficial de CJ ENM publicada el 2 de diciembre de 2026 confirma que K-pop ya está disponible en TCL Channel y Xiaomi TV+, y que K-Stories está disponible en TCL Channel. El mismo comunicado sigue describiendo K-Reality y K-Novelas en Español como canales planificados para incorporarse antes de terminar 2026; K-Food & Travel aparece planificado para TCL Channel.

Por tanto, a 21-12-2026 no se debe cambiar su estado a lanzado sin una nueva evidencia oficial de disponibilidad efectiva. Mantener esos títulos como candidatos/anunciados, sin playback_sources ni URL HLS inventada.

Fuente primaria:
- https://newsroom.cj.net/cj-enm-k-pop-fast-channel-tcl-xiaomi/

El comunicado del 19 de noviembre de 2026 ya había descrito el mismo calendario de lanzamiento. No constituye una confirmación posterior de que los canales planificados hayan salido al aire:
- https://catchon-front.cjenm.com/en/news/cj-enm-expands-global-fast-footprint-with-new-channel-launches-on-tcl-channel-and-xiaomi-tvplus/

## LG Channels en Chile: servicio confirmado, lineup individual no

La página oficial de LG Chile presenta LG Channels como servicio gratuito integrado en televisores LG y advierte que contenido y aplicaciones varían por país, producto y región. Esto permite confirmar la existencia del servicio en el mercado chileno, pero no demuestra que un canal específico del lineup estadounidense o global esté disponible en Chile.

Fuente primaria:
- https://www.lg.com/cl/tvs-y-soundbars/webos-for-entertainment/

Regla para el catálogo: no copiar la disponibilidad territorial de Estados Unidos a Chile. Registrar país solo cuando exista una fuente oficial que lo confirme para ese canal y plataforma.

## Samsung TV Plus: usar el PDF oficial como catálogo por mercado

El PDF oficial de Samsung TV Plus consultado incluye una sección Latino/Spanish-language con canales como AMC en Español, Historia, El Señor de los Cielos, Caso Cerrado, Escape Perfecto, Dramon, Canela.TV, Novelas Turcas, ViX y CJ ENM K-Novela en Español. La copia consultada corresponde al lineup de Estados Unidos; por ello sirve para descubrir candidatos y documentar la oferta de ese mercado, no para marcar disponibilidad en Chile.

Fuente primaria:
- https://www.samsungtvplus.com/assets/STVP_Channel-List.pdf

## Hallazgo decisivo para el segundo frente: de dónde sale el HLS final

La documentación pública de los distribuidores confirma que el HLS reproducible suele ser entregado por el titular o por un proveedor de playout/distribución, no extraído del catálogo de la plataforma:

- Wurl explica que la distribución a plataformas requiere acuerdos directos con ellas y preparación técnica; Wurl puede gestionar ingestión, transcodificación, programación, EPG, DRM, ad insertion y entrega. No es una API pública para extraer los feeds de canales de terceros.
  - https://www.wurl.com/solutions/global-fast-pass/
  - https://www.wurl.com/faq/
- La documentación de Lightcast indica que el proveedor FAST/SSAI prepara el feed HLS final y que la integración recibe la URL final, el nombre del proveedor y los datos técnicos. Esto respalda el modelo de adquisición por fuente autorizada.
  - https://help.lightcast.com/en/articles/12880065
  - https://help.lightcast.com/en/articles/12319169
- Roku limita la inclusión de canales lineales a partners seleccionados y requiere Linear Certified Partners para distribución de stream y EPG.
  - https://developer.roku.com/dev/docs/ovp-linear-ingest-spec

### Conclusión operativa

No se ha identificado una API pública y universal que entregue HLS de canales FAST de Samsung, LG, Plex, Roku o Xumo. La vía técnicamente válida para una lista estable es recibir el feed del broadcaster/titular o de su distribuidor autorizado. No usar cookies, sesiones privadas, tokens efímeros ni DRM para fabricar enlaces.

