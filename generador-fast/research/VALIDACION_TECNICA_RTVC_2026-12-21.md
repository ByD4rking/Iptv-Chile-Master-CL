# Validación técnica RTVC — 2026-12-21

## Resultado de pruebas HLS

Se ejecutaron pruebas aisladas desde GitHub Actions para comprobar manifiesto, variante y segmento multimedia.

| Canal | País | Resultado técnico | Autorización | Exportación M3U |
|---|---|---|---|---|
| Canal Institucional — RTVC | CO | PASS: manifest_variant_segment_ok | Desconocida | Bloqueada |
| Señal Colombia — RTVC | CO | PASS: manifest_variant_segment_ok | Desconocida | Bloqueada |

### Evidencia de ejecución

- Canal Institucional: workflow run `50920060628`, artefacto de informe `rtvc-probe.zip`, comprobado el 2026-12-21.
- Señal Colombia: workflow run `50921446242`, artefacto `fast-candidate-probe-report` (`17488579197`), comprobado el 2026-12-21.
- Los dos resultados prueban únicamente que el manifiesto, una variante y un segmento respondieron desde el runner de GitHub.
- No prueban reproducción en todos los reproductores, disponibilidad desde Chile de forma sostenida ni derechos de retransmisión.

## Fuentes oficiales de contacto

- RTVC publica `correspondencia@rtvc.gov.co` como correo institucional para solicitudes: https://www.rtvc.gov.co/content/canales-de-atencion
- RTVC publica `contactoinstitucional@rtvc.gov.co` como contacto de Señal Institucional: https://www.rtvc.gov.co/content/como-puedo-establecer-contacto-con-senal-institucional

## Decisión de publicación

Ambos canales permanecen como candidatos técnicos. No se cambia su autorización a `verified`, no se agregan al catálogo exportable y no se incorporan a `ALL.m3u` hasta recibir autorización escrita que cubra la redistribución mediante playlist M3U y los territorios aplicables.

## Próximo paso

Solicitar a RTVC autorización expresa para incluir ambas señales en una playlist IPTV M3U pública del proyecto, aclarando si ofrecen feed oficial para integradores, territorios permitidos, condiciones de atribución, restricciones comerciales y requisitos técnicos.
