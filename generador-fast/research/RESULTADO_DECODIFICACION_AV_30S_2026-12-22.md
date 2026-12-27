# Resultado del lote FAST: decodificación A/V de 30 segundos

Fecha de prueba: 2026-12-22  
Rama: `feature/fast-generator`  
Commit probado: `419a9d1511241f374a5ef3321a7746817d7907cf`  
Workflow: [50932263689](https://github.com/ByD4rking/Iptv-Chile-Master-CL/actions/runs/50932263689)  
Artefacto: `fast-candidate-probe-report` (ID `17494114690`)

## Resultado

Se probaron 10 candidatos. Cinco superaron la decodificación FFmpeg de audio y video durante 30 segundos; cinco no la superaron.

| Canal | HLS | Decodificación A/V 30 s |
|---|---|---|
| XITE 60s & 70s Groove | passed | passed |
| GE TV Brasil | passed | passed |
| Señal Colombia | passed | passed |
| Canal Institucional | passed | passed |
| TV Senado Chile | passed | passed |
| Canela TV Internacional | passed | failed: sin pistas A/V |
| Canela Music Hits | failed: error de red | no ejecutada |
| Canela Regional MX | failed: error de red | no ejecutada |
| wedotv Amor | passed | failed: solo pista subtitle |
| Vevo Latino | passed | failed: sin pistas A/V |

## Interpretación

- Los cinco resultados positivos demuestran que FFmpeg recibió y decodificó audio y video durante 30 segundos en el entorno de CI.
- Esto no acredita continuidad durante horas ni reproducción en el reproductor IPTV final del usuario.
- No acredita derechos de redistribución. Los diez candidatos conservan `authorization: unknown`.
- Ninguno se promueve automáticamente al catálogo como `verified` ni se exporta a M3U.
- El workflow completo termina `failure` cuando algún candidato falla; esto es el comportamiento esperado del lote de diagnóstico, no significa que los cinco resultados positivos hayan fallado.

## Siguiente control

1. Repetir pruebas en varias ventanas temporales para detectar intermitencia.
2. Probar compatibilidad en el reproductor final (incluidos códecs, pistas y continuidad).
3. Solicitar feeds y autorización al titular/distribuidor por vía oficial.
4. Exportar solo cuando el feed, territorio y permiso aplicable estén documentados.

No se modificaron `main`, Pluto TV ni la lista maestra.
