# Cierre de auditoría de Favoritos (252 registros)
Fecha: 2026-12-03
Archivo revisado: `ss_favorites_20261202.m3u`

## Resultado de comparación

- Registros revisados: **252**
- URLs únicas en Favoritos: **252**
- Coincidencias exactas con la maestra antes de esta integración: **122**
- URLs distintas integradas en este cierre: **9**
- Coincidencias exactas tras la integración: **131**
- URLs distintas no incorporadas: **121**

## Incorporaciones desde Favoritos

### Nuevas señales (4)
- Claro Musica TV (1080p) — Música
- V Classic TV (1080p) — Música
- TV+Pet — Entretenimiento
- FOX Central (1080p) — Deportes

### Alternativas válidas (5)
- FUTV (1080p) — opción 2
- Monterrico TV — opción 2
- The Retro Channel (1080p, no 24/7) — opción 3, marcado expresamente
- TV Exitos (720p) — opción 2
- TOP Latino TV — opción 2, dentro de Perú

## Motivo de las 121 URLs no incorporadas

- **115 URLs:** pertenecen a canales que ya cuentan con tres o más señales en la maestra. No se agregaron más alternativas para no seguir inflando bloques que ya están cubiertos.
- **4 URLs:** no aportan una señal independiente: son tokens Pluto del mismo canal o variantes de parámetros publicitarios Xumo ya representadas.
  - Bellator MMA, Rugby Pass TV y Swerve Sports: mismo canal Pluto, con URL/token alternativo.
  - American Ninja Warrior: los enlaces apuntan a los mismos streams Xumo ya presentes, con diferencias de parámetros.
- **2 URLs excluidas:**
  - Colimdo TV: sin reproducción confirmada en la revisión previa.
  - Tom And Jerry: fuente marcada como no 24/7.

No se eliminaron señales existentes por esta clasificación.

## Correcciones de identidad y ubicación relacionadas

- Telemundo Corpus Christi estaba presente bajo un nombre incorrecto; se normalizó y quedó junto a Telemundo en Entretenimiento Premium.
- Strongman y Strongman Champions League son familias distintas. Las opciones 2 y 3 de Strongman Champions League estaban rotuladas como Strongman; se corrigieron sus nombres y `tvg-name`, sin duplicar URLs.
- RCN Más quedó agrupado en Entretenimiento Premium con tres opciones. La tercera señal ya existía como “RCN Mas + HD (Colombia)”; se normalizó su nombre, sin volver a importar su URL.
- WWE NXT quedó en Deportes, no en Competencia.

## Revisión musical y Pluto USA

- Música: MTV primero, VEVO después, Totalmusic a continuación y luego el resto por franquicia.
- Se incorporaron **12 canales VEVO** desde la fuente Pluto TV USA, fuera del recuento de los 252 Favoritos.

## Integridad

- Maestra de trabajo: **4.731 entradas**
- URLs exactas duplicadas: **0**
- `IPTV-CHILE-MAESTRA_GOD.m3u`: sin cambios
- `IPTV-CHILE-GENERADOR/**`: sin cambios
- Logos existentes: preservados

Este informe documenta la clasificación de los 252 registros; la integración aún debe superar las Actions del PR antes de considerarse cerrada.

## Corrección terminal de WWE en el orquestador

La sincronización de Pluto volvía a asignar WWE NXT a `Competencia` por la categoría de origen. Se añadió `mover_wwe_a_deportes` como última reclasificación estructural, después de las reconciliaciones y del orden informativo, para dejar todas las señales WWE en `Deportes`, inmediatamente después de TNA. La prueba unitaria reproduce el movimiento desde `Competencia` y verifica que las dos opciones queden juntas en `Deportes`.

## Verificación final de estructura y logos

- Maestra: **4.731 entradas**, **4.731 URLs únicas**, **0 duplicados exactos**.
- Comparación por URL contra la maestra base: **4.546 registros con logo comparados**, **0 logos existentes modificados**. Se restauró el logo original de Strongman que había sido reemplazado por el logo de Rakuten.
- Música: **22 MTV**, luego **16 VEVO**, luego **5 Totalmusic**; no hay canales MTV después del bloque VEVO.
- Películas: ENT (8 señales) → Nitro (2) → MAX (6) → Grjngo / Oeste (2) → resto.
- WWE: las dos señales quedan en Deportes.
- RCN Más: tres señales contiguas en Entretenimiento Premium.
