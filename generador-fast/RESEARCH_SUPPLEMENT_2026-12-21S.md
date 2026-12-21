# Investigación FAST — suplemento S (21-12-2026)

## Primer candidato HLS técnico probado: Canal Institucional (RTVC, Colombia)

### Evidencia oficial del canal
- Página oficial de señal en directo: https://www.canalinstitucional.tv/envivo
- Página oficial de RTVC sobre cómo ver la señal: https://www.rtvc.gov.co/senal-en-vivo-canal-institucional-rtvc
- Reproductor enlazado por la página oficial: https://media.rtvc.gov.co/kalturartvc/indexCI.html
- URL HLS candidata, alojada en el dominio oficial de streaming de RTVC:
  `https://streaming.rtvc.gov.co/TV_CanalInstitucional_live/smil:live.smil/playlist.m3u8`

La página oficial muestra la señal en directo y programación diaria. El canal se presenta como un espacio de información, difusión y educación pública. No se afirma que esté disponible en Chile ni que sea un FAST comercial.

### Resultado técnico real
Workflow de prueba aislado:
https://github.com/ByD4rking/Iptv-Chile-Master-CL/actions/runs/50835570074

Resultado del artefacto de GitHub Actions:
- `technical_probe: passed`
- `detail: manifest_variant_segment_ok`
- Se descargó el manifiesto HLS.
- Se siguió una variante.
- Se descargó un segmento de medios de muestra.

Esto demuestra que la URL respondió técnicamente en el momento de la prueba (21-12-2026). No demuestra disponibilidad permanente, calidad sostenida, cobertura fuera de Colombia ni derechos de redistribución.

### Estado legal y de exportación
Los términos y condiciones de RTVC indican que el contenido del sitio pertenece a RTVC y está protegido por normas de propiedad intelectual/derechos de autor:
https://www.rtvc.gov.co/terminos-y-condiciones

No se encontró una licencia pública que autorice redistribuir la señal lineal completa en una playlist IPTV de terceros. Por tanto:
- Catálogo: `candidate`.
- Playback: `status=candidate`.
- Autorización: `unknown`.
- Prueba técnica: `passed`.
- Exportación M3U: bloqueada hasta obtener permiso explícito o una licencia que cubra redistribución de la señal completa.

No se cambió el estado a `verified`, porque ese estado exige prueba técnica y autorización documentada.

## Segundo candidato probado: Televisión Legislativa (El Salvador)

Página oficial:
https://asamblea.gob.sv/asamblea-social-media/tv-player

HLS asociado al reproductor:
`https://streaming.asamblea.gob.sv/hls/plenariahd.m3u8`

Workflow:
https://github.com/ByD4rking/Iptv-Chile-Master-CL/actions/runs/50835358663

Resultado:
- `technical_probe: failed`
- `detail: network_error:URLError`

El fallo de red no permite afirmar si el servidor está caído o si el runner no pudo resolver/conectar con el host. Se conserva como candidato no validado y no se exporta. El sitio no publica permiso explícito de redistribución.

## Resultado del trabajo

Ya existe una ruta de adquisición de un feed original alojado por el propio operador público, y se ha probado satisfactoriamente el ciclo completo de HLS (manifiesto → variante → segmento). Aún no es una fuente autorizada para redistribución M3U.

El siguiente bloqueo ya no es técnico para RTVC: es obtener una licencia/permiso explícito que permita redistribuir la señal completa. No se contactó al operador ni se aceptaron términos en nombre del usuario.
