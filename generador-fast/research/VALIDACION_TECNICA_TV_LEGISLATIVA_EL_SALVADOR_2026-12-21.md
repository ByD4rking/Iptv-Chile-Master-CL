# Validación técnica — Televisión Legislativa de El Salvador

Fecha: 2026-12-21  
Rama: `feature/fast-generator`  
Candidato: Televisión Legislativa — Asamblea Legislativa de El Salvador  
Reproductor institucional: https://asamblea.gob.sv/asamblea-social-media/tv-player  
Endpoint candidato: `https://streaming.asamblea.gob.sv/hls/plenariahd.m3u8`

## Resultado

La prueba aislada de GitHub Actions terminó en **failure**. El informe generado indica:

- `technical_probe: failed`
- `detail: network_error:URLError`
- `authorization: unknown`
- `catalog_promotion: not_performed`
- `m3u_export: blocked_until_authorization_is_documented`

Ejecución: https://github.com/ByD4rking/Iptv-Chile-Master-CL/actions/runs/50924200093

## Decisión

No se incorpora al catálogo reproducible ni a ninguna lista M3U. El error de red no permite concluir si el endpoint está definitivamente caído o si el bloqueo fue transitorio; queda descartado de la promoción hasta una nueva prueba fiable. Incluso una prueba técnica positiva no acreditaría permiso de redistribución.

La carpeta FAST y las listas maestras/Pluto permanecen separadas e intactas.
