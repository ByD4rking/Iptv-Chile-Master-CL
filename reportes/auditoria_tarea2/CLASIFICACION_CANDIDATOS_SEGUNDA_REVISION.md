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

## A. Candidatos que parecen ser señales nuevas y tienen coincidencia en las listas por idioma

Estos nombres no aparecen como canal equivalente en la maestra y sí se localizaron en la fuente indicada. Son candidatos para incorporar, siempre que se confirme la URL exacta contra el registro correspondiente del archivo de favoritos y se valide la señal:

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

## B. Candidatos que ya tienen identidad equivalente en la maestra: no crear canal principal duplicado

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

En estos casos, una URL distinta puede justificar una alternativa junto a la señal existente, pero no un nuevo canal principal.

## C. Candidatos que requieren revisión de identidad o disponibilidad antes de decidir

- HBO Signature Latin America: no se encontró una entrada de nombre equivalente en la maestra; no confundir con HBO HD genérico.
- HBO 2 Latin America HD: no se encontró una entrada de nombre equivalente; requiere validar identidad y URL.
- HBO Latin America SD: revisar si es una variante de resolución de HBO o una señal distinta.
- Golden Plus: no asumir que es Golden HD; confirmar si es un canal independiente.
- TV+Pet: la maestra ya contiene The Pet Collective; confirmar si el favorito corresponde a ese canal o a otra señal.
- Claro Musica TV: no se encontró equivalente por nombre en maestra ni coincidencia clara en spa/eng.
- V Classic TV: no se encontró ese nombre exacto; eng contiene Pluto TV Classic TV, que no debe asumirse como el mismo canal.
- Colimdo TV: no se encontró coincidencia en maestra, spa ni eng.
- Sky Sports 1: no se encontró ese canal específico; la presencia de Sky Sports F1/LaLiga no lo reemplaza.
- Golden Plus, TeleHit y Top Latino TV: conservar como revisión regional/identidad, no duplicar automáticamente.

## D. Criterio de integración

1. El archivo de favoritos sigue siendo el selector único: no se importa ningún canal de spa/eng que no esté seleccionado allí.
2. Para cada candidato se debe comparar la URL completa del favorito con la maestra y con la fuente de idioma.
3. URL idéntica: excluir como duplicado.
4. Misma identidad con URL distinta: alternativa junto a su señal/franquicia, con procedencia y numeración OPCIÓN 2/3/etc. correctas.
5. Identidad realmente distinta y ausente: nuevo canal en la categoría correspondiente.
6. Si no se puede determinar la identidad, queda pendiente; no inventar ubicación.
7. Mantener logos, metadatos y orden existentes.

## Estado

Esta segunda revisión clasifica candidatos y detecta alias evidentes. No modifica la playlist maestra ni archivos protegidos. La incorporación queda pendiente de verificar las URLs exactas del archivo de favoritos, para evitar agregar señales que no correspondan al canal seleccionado.
