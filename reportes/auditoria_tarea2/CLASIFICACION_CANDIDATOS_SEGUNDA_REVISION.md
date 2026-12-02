# TAREA 2 — Segunda revisión de candidatos

Fecha: 2026-12-02  
Rama: `feat/tarea-2-favoritos-spa-eng`  
Archivo maestro auditado: `IPTV-CHILE-MAESTRA_CORREGIDO.m3u`

## Alcance

Se revisaron los 76 nombres candidatos del informe preliminar contra los nombres presentes en la maestra y contra las versiones actuales de `spa.m3u` y `eng.m3u`.

Conteo actual de las fuentes consultadas en esta pasada:
- Maestra: 4.676 entradas.
- `spa.m3u`: 593 entradas.
- `eng.m3u`: 2.545 entradas.

Los conteos de spa/eng difieren de la primera pasada del informe preliminar (596 y 2.540). Se debe considerar que las referencias `dist` cambiaron entre consultas; esta segunda pasada usa el contenido devuelto actualmente.

## A. Candidatos con posible identidad nueva (NO confirmados)

Estos nombres no muestran una coincidencia nominal clara en la maestra y sí se localizaron en la fuente indicada. Esto NO demuestra que sean canales nuevos ni que deban agregarse. Se mantienen como hipótesis hasta comparar la URL exacta del registro de favoritos, comprobar la identidad de la señal y descartar aliases o equivalencias:

| Candidato | Fuente | Categoría propuesta para revisión |
|---|---|---|
| Canal Cine Dios | spa.m3u | Cine / películas |
| Strongman | eng.m3u | Deportes |
| Strongman Champions League | eng.m3u | Deportes |
| Swerve Combat | eng.m3u | Deportes / combate |
| Swerve Sports | eng.m3u | Deportes |
| TNA Wrestling | eng.m3u | Deportes / lucha libre |
| TNA Wrestling Channel | eng.m3u | Deportes / lucha libre |

No se deben fusionar Strongman con Strongman Champions League ni TNA Wrestling con TNA Wrestling Channel sin comprobar que sean la misma señal. Son nombres distintos y deben conservarse separados si sus URLs/identidades son distintas.

## B. Candidatos con posible equivalencia nominal en la maestra (no declarar duplicado todavía)

- Comedy Central Latin America → Comedy Central / Comedy Central HD.
- HBO Pop Latin America → HBO POP HD.
- CNN en Español → CNN en Español.
- HBO Family Latin America → HBO Family HD.
- Tom And Jerry → Tom y Jerry.
- Discovery Channel Latin America (incluidas variantes South) → Discovery Channel SD/HD.
- AMC Series Latin America → AMC Series SD / AMC HD.
- Tlnovelas Latin America → tlnovelas HD.
- TNT Series Latin America South → TNT Series HD.
- Warner Channel Colombia / South → Warner Channel HD.
- AXN Latin America (incluidas variantes Andes/South) → AXN HD.
- HBO Mundi Latin America → HBO MUNDI SD.
- Space South → Space HD.
- Studio Universal Colombia / South → Studio Universal HD.
- TCM Latin America (incluidas variantes Chile/South) → TCM HD.
- TNT Latin America (incluidas variantes regionales) → TNT HD.
- Univision Latin America → Univision HD.
- Universal TV Latin America Colombia → Universal TV HD.
- History Latin America South → History Latin America / History Channel.
- Investigation Discovery Latin America South → Investigation Discovery.
- Cartoonito Latin America → Cartoonito.
- Disney Channel Latin America South → Disney Channel / variantes regionales ya presentes.
- Cartoon Network Latin America → Cartoon Network.
- E! Latin America Colombia → E! Entertainment HD.
- HBO Xtreme Latin America → HBO Xtreme HD.
- Star Channel Chile / South → STAR Channel HD.
- Discovery Turbo Latin America → Discovery Turbo HD.
- ESPN 2 / ESPN 3 / ESPN 5 y ESPN regionales → señales ESPN correspondientes ya presentes.
- FOX Central → FOX (revisar región antes de añadir una alternativa).
- FUTV → FUTV (Costa Rica).
- TNT Sports Premium Argentina → TNT Sports Premium.
- TyC Sports USA → TyC Sports / TyC Sports Internacional.
- AXN Latin America South → AXN HD.
- Cinecanal South → Cinecanal HD.
- Euronews Spanish → Euronews Español / Euronews.
- Red Bull TV ES → Red Bull TV (ES).
- Fail Army / FailArmy International → FailArmy.
- Investiga → Pluto TV Investiga y sus opciones ya presentes.
- World Billiards TV → World Billiards TV (EE.UU.) [EN].
- The Retro Channel → The Retro Channel.
- VM Latino → Canal VM Latino / VM Latino.
- Monterrico TV → Monterrico TV (Perú).
- Top Latino TV → TOP Latino TV | PE (revisar región).
- TeleHit → existe Telehit Musica; confirmar si es la misma señal antes de tratarlo como alternativa.

En estos casos solo se ha detectado parecido o equivalencia nominal. No declarar duplicado, alternativa ni canal nuevo hasta comparar la URL del favorito con la URL de la maestra y confirmar que ambas señales son la misma. Una región distinta puede ser una señal diferente; una resolución distinta tampoco basta para clasificar.

## C. Candidatos sin equivalencia nominal clara o con identidad ambigua

- HBO Signature Latin America → HBO Signature SD (ya existe; evaluar solo URL alternativa).
- HBO 2 Latin America HD: no se encontró una entrada de nombre equivalente; requiere validar identidad y URL.
- HBO Latin America SD: revisar si es una variante de resolución de HBO o una señal distinta.
- Golden Plus: no asumir que es Golden HD; confirmar si es un canal independiente.
- TV+Pet: la maestra ya contiene The Pet Collective; confirmar si el favorito corresponde a ese canal o a otra señal.
- Claro Musica TV: no se encontró equivalente por nombre en maestra ni coincidencia clara en spa/eng.
- V Classic TV: no se encontró ese nombre exacto; eng contiene Pluto TV Classic TV, que no debe asumirse como el mismo canal.
- Colimdo TV: no se encontró coincidencia en maestra, spa ni eng.
- Sky Sports 1: no se encontró ese canal específico; la presencia de Sky Sports F1/LaLiga no lo reemplaza.
- Golden Plus, TeleHit y Top Latino TV: conservar como revisión regional/identidad, no duplicar automáticamente.

## D. Corrección importante y criterio obligatorio de integración

1. El archivo de favoritos sigue siendo el selector único: no se importa ningún canal de spa/eng que no esté seleccionado allí.
2. Para cada candidato se debe comparar la URL completa del favorito con la maestra y con la fuente de idioma.
3. URL idéntica: excluir como duplicado.
4. Misma identidad con URL distinta: alternativa junto a su señal/franquicia, con procedencia y numeración OPCIÓN 2/3/etc. correctas.
5. Identidad realmente distinta y ausente: nuevo canal en la categoría correspondiente.
6. Si no se puede determinar la identidad, queda pendiente; no inventar ubicación.
7. Mantener logos, metadatos y orden existentes.

## Estado

Esta segunda revisión es únicamente nominal y orientativa. No constituye una clasificación final de duplicados, alternativas o canales nuevos. La herramienta Files sigue sin exponer el contenido del archivo de favoritos en esta sesión, por lo que no se ha podido cruzar cada una de sus 252 URLs completas. Por tanto, los siete nombres del apartado A NO están aprobados como nuevos; los nombres del apartado B NO están confirmados como duplicados. No se modifica la playlist maestra ni archivos protegidos. La decisión final requiere el cotejo exacto de URL favorito ↔ URL maestra ↔ URL spa/eng, además de validar identidad.


## E. Cotejo técnico adicional de URLs de las fuentes completas (02-12-2026)

Se volvió a descargar la maestra de esta rama y las referencias actuales `dist` de `spa.m3u` y `eng.m3u`, y se compararon URLs completas, carácter por carácter:

| Archivo | Entradas | URL exactas encontradas en la maestra | URLs no idénticas a la maestra |
|---|---:|---:|---:|
| Maestra | 4.676 | — | — |
| spa.m3u | 593 | 127 | 466 |
| eng.m3u | 2.545 | 15 | 2.530 |

Importante: estos conteos corresponden a las fuentes completas, no a las 252 entradas del archivo de favoritos. Que una URL de spa/eng no aparezca idéntica en la maestra no demuestra que sea una alternativa válida ni un canal nuevo. Puede ser otra URL de la misma señal, otra región, otra resolución o un canal diferente. Tampoco se deben importar entradas fuera de favoritos.

### Hallazgos puntuales que sí permite afirmar el cotejo

- **VM Latino:** la URL de la fuente coincide exactamente con una URL presente en la maestra. Es un duplicado exacto de esa señal/fuente; no agregar esa misma URL otra vez. La maestra también tiene variantes con parámetros adicionales, por lo que no se deben confundir con URLs literalmente idénticas.
- **Canal Cine Dios:** la URL encontrada en spa no coincide exactamente con ninguna URL de la maestra y no apareció una coincidencia nominal clara. Sigue siendo candidato por verificar, no alta aprobada.
- **Strongman:** spa/eng contiene una señal llamada Strongman y varias entradas llamadas Strongman Champions League. Sus URLs son distintas entre sí y no coinciden exactamente con las de la maestra. No fusionar ambos nombres ni declarar canal nuevo sin cotejar la URL del favorito y validar la identidad.
- **Swerve Combat:** aparecen tres URLs distintas en eng para el mismo nombre. Ninguna coincide exactamente con la maestra. Son candidatas a alternativas entre sí o a selección de una fuente, pero no se puede elegir ni agregar sin comprobar la URL del favorito y la señal.
- **Swerve Sports:** aparece una URL Pluto en eng que no coincide literalmente con una URL de la maestra. La diferencia de token/sesión puede cambiar la URL completa aunque el identificador de canal sea el mismo; comprobar el ID de canal y el favorito antes de clasificar.
- **TNA Wrestling / TNA Wrestling Channel:** eng contiene dos señales con URLs distintas. No son duplicados exactos entre sí. La entrada de la maestra llamada “TN 🇦🇷” no constituye evidencia suficiente de que sea la misma señal; no fusionar por semejanza textual.

### Límite que sigue pendiente

El archivo `ss_favorites_20261202.m3u` está localizado en la Library, pero el lector de archivos sigue devolviendo cero líneas legibles. Por eso todavía no se pueden asociar estos hallazgos a cada una de las 252 URLs favoritas ni emitir una clasificación final por favorito. No se ha modificado la playlist maestra, los logos, los archivos protegidos ni `main`.
