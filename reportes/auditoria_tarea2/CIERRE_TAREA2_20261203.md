# Cierre técnico — TAREA 2: favoritos + spa/eng

Fecha: 2026-12-03  
Repositorio: `ByD4rking/Iptv-Chile-Master-CL`  
Rama: `work/tarea-2-favoritos-spa-eng-revisada-20261203`  
Base: `main` actual, sin modificarlo.

## Criterios aplicados

- El archivo de favoritos es el selector; no se importaron catálogos completos de `spa.m3u` ni `eng.m3u`.
- Se compararon URLs completas. URL idéntica significa duplicado; URL distinta requiere comprobar identidad, no crear automáticamente otro canal.
- Se conservaron las atribuciones de origen. Pluto propio usa `ByD4rking`; las entradas de favoritos conservan `Favoritos`; las fuentes IPTV-org mantienen su atribución.
- Se preservaron los canales y logos existentes. Las nuevas entradas usan los logos disponibles en favoritos o en la fuente de origen.
- No se modificaron `IPTV-CHILE-MAESTRA_GOD.m3u` ni `IPTV-CHILE-GENERADOR/**`.

## Archivo de favoritos revisado

La copia legible del archivo de favoritos contiene 252 registros, 252 URLs únicas y 505 líneas. En la comparación inicial con la maestra se encontraron 103 URLs idénticas y 149 URLs distintas. Las 149 URLs distintas no equivalen a 149 canales nuevos: se agruparon por identidad, franquicia y señal.

## Altas preparadas en esta rama

| Canal | Categoría | Enlace/calidad seleccionada |
|---|---|---|
| Golden Plus | Películas Premium | Favoritos, 1080p |
| HBO Latin America | Películas Premium | Favoritos, 1080p declarado en favoritos |
| HBO 2 Latin America HD | Películas Premium | Favoritos, 1080p |
| Canal Cine Dios | Películas Premium | Favoritos |
| TeleHit | Música | URL exacta del favorito, 1080p |
| Sky Sports 1 | Sky Sports | Favoritos, 1080p |
| Colimdo TV | Deportes | Favoritos, 720p |
| Strongman | Deportes | IPTV-org, 720p |
| Strongman Champions League | Deportes | IPTV-org/Xumo, 1080p |
| Swerve Sports | Deportes | ID Pluto del favorito, enlace estable jmp2 |
| Swerve Combat | Deportes | STIRR, 1080p — señal principal |
| Swerve Combat OPCIÓN 2 | Deportes | Xumo, 1080p |
| Swerve Combat OPCIÓN 3 | Deportes | Roku, 1080p |
| TNA Wrestling | Deportes | Pluto US propio, token actual |
| TNA Wrestling Channel | Deportes | Favoritos, 720p |

### Regla de Swerve Combat

Quedan exactamente tres enlaces: principal STIRR y dos alternativas Xumo/Roku. Los tres proceden del archivo de favoritos, son URLs diferentes y están agrupados bajo el mismo canal. No se agregaron más variantes.

### Identidades que se mantienen separadas

- Strongman y Strongman Champions League son entradas distintas.
- TNA Wrestling y TNA Wrestling Channel se mantienen separadas: sus URLs e identidades de distribución son distintas.
- TeleHit se conserva separado de Telehit Musica; no son la misma señal.

## Señales de combate de robots

Robot Wars by MECH+ se incorpora en TAREA 1 como canal lineal de Pluto TV. También se revisaron Ultimate Bots, REK, Shadow Combat League y BattleBots: la evidencia localizada corresponde a emisiones en Twitch/YouTube, clips o repeticiones bajo demanda; no se encontró una URL HLS lineal estable que justifique agregarlas como canales 24/7 a la M3U. No se inventaron enlaces ni se reemplazaron por VOD.

## Validaciones previas a integración

- Las 15 entradas de esta rama se cotejaron contra la maestra de partida; no se detectó una URL completa duplicada en las altas preparadas.
- Swerve Combat tiene 3 URLs distintas y no excede el límite acordado.
- La URL de TeleHit se corrigió para usar la URL exacta del favorito, en lugar de una fuente alternativa de menor calidad.
- Los enlaces Pluto propios se toman de la playlist regional actual cuando existe; no se reutilizó un JWT antiguo del archivo de favoritos.
- Esta rama requiere ejecución y resultado satisfactorio de las GitHub Actions antes de cualquier integración.

## Estado

Cambios preparados únicamente en esta rama. No se ha fusionado ni publicado nada en `main`. La integración queda condicionada a que las Actions terminen correctamente y a revisar la reproducción de las señales que no tienen verificación de playback.
