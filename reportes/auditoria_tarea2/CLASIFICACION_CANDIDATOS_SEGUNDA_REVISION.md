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


## F. Revisión ampliada del apartado C: identidad y alternativas (02-12-2026)

Se cotejaron los nombres dudosos contra la maestra (4.676 entradas) y las versiones actuales de spa (593) y eng (2.545). Se revisaron coincidencias de nombre, URL literal y, cuando corresponde, el identificador de canal Pluto extraído de la ruta. Esta revisión no sustituye el cruce de las URLs individuales de favoritos, que sigue bloqueado por la falta de lectura del archivo de selección.

| Candidato | Evidencia encontrada | Clasificación provisional |
|---|---|---|
| HBO 2 Latin America HD | No aparece con ese nombre en spa/eng ni hay coincidencia nominal fiable en maestra | Sin fuente verificable; no agregar |
| HBO Latin America SD | No aparece con ese nombre en spa/eng; no se puede deducir que sea una variante de HBO solo por el nombre | Identidad sin confirmar; no agregar |
| Golden Plus | Sin coincidencia en las fuentes actuales ni en maestra | Sin fuente verificable; no agregar |
| Claro Musica TV | Sin coincidencia en las fuentes actuales ni en maestra | Sin fuente verificable; no agregar |
| V Classic TV | No aparece V Classic TV. Eng contiene Pluto TV Classic TV, Classic TV Families, Classic TV Variety y Classic TV Crime Drama, con IDs Pluto distintos. No hay evidencia de que alguno sea V Classic TV | No equivalentes; no sustituir |
| Colimdo TV | Sin coincidencia en maestra, spa o eng | Sin fuente verificable; no agregar |
| Sky Sports 1 | No aparece Sky Sports 1 en spa/eng. La señal RTS de la maestra no tiene relación demostrada | Sin fuente verificable; no agregar |
| TeleHit | No aparece TeleHit en spa/eng. La maestra tiene Telehit Musica, pero el nombre no basta para afirmar que sea la misma señal | Posible relación de marca; identidad pendiente |
| TV+Pet | No se encontró TV+Pet. La búsqueda amplia devolvió Pluto TV PetrolHeads, pero es una coincidencia textual accidental y no evidencia de un canal de mascotas | Descartar esa asociación; sin fuente verificable |
| Tom And Jerry | No se encontró coincidencia en las fuentes actuales; la posible relación con “Tom y Jerry” requiere confirmar el registro favorito y la URL | Identidad pendiente |
| The Retro Channel | spa y eng ofrecen la misma URL entre sí: `https://583ed2f226ac2.streamlock.net/theretrochannel/stream/playlist.m3u8`. La maestra contiene dos entradas The Retro Channel con otro hostname y parámetros, pero la ruta del stream coincide en `/theretrochannel/stream/playlist.m3u8` | Misma señal muy probable; URL alternativa, no canal nuevo. No es duplicado literal |
| Top Latino TV | La maestra ya tiene TOP Latino TV | Canal ya representado; no agregar como nuevo. Falta comparar la URL favorita para determinar duplicado/alternativa |
| Monterrico TV | La maestra ya tiene Monterrico TV (Perú) | Canal ya representado; no agregar como nuevo. Falta cotejo de URL favorita |
| Euronews Spanish | spa ofrece una URL directa Euronews ES y una URL Pluto con ID `60d3583ef310610007fb02b1`. La maestra “Euronews” Pluto usa ese mismo ID | La señal Pluto es la misma señal por ID, aunque URL/token/host difieran: alternativa de URL, no canal nuevo. La URL directa ES es otra ruta de distribución y debe validarse por el favorito antes de integrarla |
| Red Bull TV ES | spa ofrece Pluto con ID `67813f893886aa863497733d`; la maestra “Red Bull TV” Pluto usa el mismo ID. spa también ofrece una señal directa 1080p distinta | Pluto: misma señal por ID, no canal nuevo; URL alternativa/token. Directa 1080p: posible alternativa regional/calidad, pendiente de URL favorita |
| Fail Army | eng ofrece Fail Army 720p por Wurl; la maestra contiene FailArmy Pluto con IDs distintos de esa URL Wurl | Misma marca/canal probable, distribución diferente; alternativa candidata, no duplicado literal ni alta aprobada |
| FailArmy International | eng ofrece variantes Wurl por países (AU, DK, FI, IN, MX, NL, NO, SE, entre otras) y también señales Pluto FailArmy con IDs diferentes a los de la maestra | No importar el lote completo. Son feeds regionales/variantes de distribución; solo considerar el registro exacto elegido en favoritos y su región |

### Decisiones de esta pasada

1. No hay base para agregar HBO 2 Latin America HD, HBO Latin America SD, Golden Plus, Claro Musica TV, V Classic TV, Colimdo TV o Sky Sports 1 desde las fuentes spa/eng actuales.
2. No confundir TV+Pet con Pluto TV PetrolHeads.
3. The Retro Channel es una alternativa de URL muy probable para la señal que ya existe; no crear otro canal.
4. Top Latino TV y Monterrico TV ya están representados en la maestra; no crear entradas nuevas por nombre.
5. Euronews y Red Bull TV tienen coincidencia de ID Pluto entre fuente y maestra. Son la misma señal Pluto con distinta URL de sesión/token, no canales nuevos.
6. Fail Army / FailArmy International requieren selección individual de favorito y región; no importar todas las variantes.
7. TeleHit y Tom And Jerry quedan pendientes de identidad; no asumir que Telehit Musica o Tom y Jerry son equivalentes sin comparar el registro favorito.

**Límite de auditoría:** estas conclusiones se basan en los nombres/URLs localizados en maestra y fuentes actuales. No se declara la clasificación final de cada favorito porque el archivo `ss_favorites_20261202.m3u` sigue sin poder leerse desde Files en esta sesión. No se modificó la playlist maestra, los logos, los archivos protegidos ni `main`.


## G. Correcciones y verificación adicional de identidades (02-12-2026)

Se amplió la búsqueda por nombres parciales y se extrajeron los IDs de canal Pluto de las URLs, evitando comparar tokens JWT completos como si identificaran canales distintos.

### Correcciones importantes

- **V Classic TV:** corrección de la revisión anterior. Sí existe en la maestra como **VClassic TV (Chile)**. La fuente eng no ofrece una señal con ese nombre; ofrece varios canales Pluto “Classic TV” (Comedy, Crime Drama, Drama, Families y Pluto TV Classic TV) con IDs distintos. No son equivalentes demostrados a VClassic TV. Resultado: el favorito V Classic TV ya está representado en la maestra; no agregar Pluto Classic TV como sustituto.
- **Tom And Jerry:** la maestra contiene **Tom y Jerry**. No aparece una entrada correspondiente en spa/eng actuales. Resultado: ya está representado nominalmente; no crear un canal nuevo. La comparación URL favorita sigue pendiente.
- **TeleHit:** corrección importante. La maestra solo tiene **Telehit Musica**, pero TeleHit y Telehit Musica son canales separados de Televisa. La guía de canales consultada enumera ambos por separado; el catálogo IPTV-org también asigna IDs distintos: `TeleHit.mx@SD` y `TelehitMusica.mx@SD`. Referencias: [IPTV-org, streams de México](https://github.com/iptv-org/iptv/blob/master/streams/mx.m3u), [guía de canales con Telehit y Telehit Música](https://assets.tigocloud.net/j1bxozgharz5/1jf3ARNDrKciQUBDpLRzYq/aea34748cd6bbe5241974500b9259e8c/GUIA_CANALES_25102024.pdf#page=15). Resultado: TeleHit no debe descartarse como duplicado de Telehit Musica; es una señal distinta si ese es el favorito seleccionado. Aún falta URL favorita/fuente de origen para elegir enlace.
- **Euronews:** las URLs Pluto de la fuente contienen IDs `619d59b7cbef25000728221c` (Euronews Español) y `60d3583ef310610007fb02b1` (Euronews Spanish). Ambos IDs ya aparecen en la maestra como Euronews Español y Euronews, respectivamente. Resultado: las variantes Pluto ya están representadas; no agregar como canales nuevos. La URL directa de Akamai en español no es URL literal idéntica y queda como posible alternativa de distribución, solo si corresponde al favorito.
- **Red Bull TV:** el ID Pluto `67813f893886aa863497733d` coincide con la señal Red Bull TV de la maestra. Resultado: la variante Pluto ya está representada; no agregar otra entrada como canal nuevo. Las URLs directas Wurl/MediaTailor/Akamai de otras regiones son feeds alternativos potenciales, pero no se debe importar ninguno sin comprobar el favorito y la región.
- **FailArmy:** la fuente eng contiene IDs Pluto `5ebaccf1734aaf0007142c86` y `5f1abf5fafb5ee0007d4d0ca`, que ya están en la maestra. Esas URLs son sesiones/tokens de la misma señal por ID, no nuevos canales ni nuevas alternativas editoriales. Otros IDs Pluto de la fuente (`554158e864526b29254ff105`, `6178037c35922000072a2ff5`, `62bdb5500c21270007218ce1`, entre otros) no están en la maestra y requieren verificar región/identidad del feed favorito. Las URLs Wurl/Samsung de FailArmy International son feeds regionales separados; no importar el conjunto.
- **The Retro Channel:** la fuente spa/eng usa el mismo URL entre sí. Su ruta `/theretrochannel/stream/playlist.m3u8` coincide con la ruta de las dos entradas de la maestra, pero el hostname es distinto. Esto prueba que no es URL idéntica y sugiere un endpoint alternativo/mirror, pero no basta para certificar mismo origen. Resultado: posible alternativa, no canal nuevo confirmado ni duplicado literal.

### Estado consolidado de los casos restantes

| Candidato | Estado tras esta revisión |
|---|---|
| TeleHit | Canal distinto de Telehit Musica; candidato a señal separada si está seleccionado en favoritos |
| V Classic TV | Ya existe como VClassic TV (Chile); no sustituir por Pluto Classic TV |
| Tom And Jerry | Ya existe como Tom y Jerry; no agregar como nuevo |
| Euronews Spanish | Los IDs Pluto encontrados ya están en maestra; posible feed directo alternativo pendiente |
| Red Bull TV ES | El ID Pluto ya está en maestra; feeds directos regionales pendientes |
| Fail Army | Dos IDs Pluto ya están en maestra; otros IDs y feeds Wurl/Samsung requieren selección regional |
| The Retro Channel | Endpoint de fuente con ruta igual y host distinto; posible alternativa, falta comprobar favorito |
| Top Latino TV | Ya existe como TOP Latino TV | PE |
| Monterrico TV | Ya existe como Monterrico TV (Perú) |
| HBO 2 Latin America HD / HBO Latin America SD | Sin fuente correspondiente en spa/eng actuales; no agregar por ahora |
| Golden Plus / Claro Musica TV / Colimdo TV / Sky Sports 1 | Sin fuente correspondiente en spa/eng actuales; no agregar por ahora |
| TV+Pet | Sin señal identificada; no confundir con PetrolHeads |

**Límite sin resolver:** no se pudo recuperar el contenido de las 252 entradas de `ss_favorites_20261202.m3u` en esta sesión. Por tanto, no se atribuye a ningún favorito una URL que no se ha podido leer. No se modifica la playlist maestra ni `main`.


## H. Segunda pasada de fuentes y regiones (02-12-2026)

Se descargaron nuevamente las listas publicadas en `dist`: spa = 593 entradas y eng = 2.545 entradas. Los nombres consultados que no aparecen en ninguna de las dos listas son HBO 2, HBO Latin America, Golden Plus, Claro Música, Colimdo, Sky Sports 1, TV+Pet, TeleHit, Tom y Jerry, TOP Latino y Monterrico. Esto no prueba que no existan en otras fuentes; solo confirma que no hay coincidencia nominal en estas dos listas actuales.

### TeleHit: identidad confirmada por fuente primaria

TelevisaUnivision mantiene páginas de marca separadas para **TeleHit** y **TeleHit Música**. Su comunicado corporativo de 2020 también explica que son señales distintas, con programación diferenciada. Fuentes:
- https://corporate.televisaunivision.com/es/brand/telehit/
- https://corporate.televisaunivision.com/brand/telehit-musica/
- https://prensa.televisa.com/historicos/televisa-networks-nueva-oferta-musical/

La maestra contiene Telehit Musica, pero no una entrada llamada TeleHit. Las listas spa/eng actuales tampoco entregan una URL para TeleHit. Decisión: **no confundir ni descartar TeleHit como duplicado de Telehit Musica**; mantenerlo como candidato independiente, sin inventar URL ni incorporarlo hasta localizar un enlace verificable del favorito.

### FailArmy: separar señales regionales

La lectura de los JWT de las URLs Pluto (sin conservar ni publicar tokens) muestra que varios registros eng apuntan a regiones distintas. Entre los IDs observados hay claims de país/mercado US, SE, CA, MX, ES, FR, IT, DK y NO. La maestra ya tiene los IDs Pluto `5ebaccf1734aaf0007142c86` y `5f1abf5fafb5ee0007d4d0ca`; los otros IDs de la fuente no deben tratarse como simples URLs nuevas de esos mismos canales. Decisión: clasificar los restantes como feeds regionales/variantes pendientes de selección, no importar en bloque y no reemplazar la señal principal.

### Red Bull TV ES: feed latinoamericano directo identificado

La fuente spa ofrece un feed MediaTailor cuyo identificador de canal incluye `WORBLATAMES`, indicio explícito de distribución latinoamericana en español, además de la variante Pluto cuyo ID ya está en la maestra. La maestra también tiene una señal Wurl española/internacional y la señal Pluto. Decisión: el feed MediaTailor es un **candidato de alternativa directa LATAM/ES**, distinto de la URL actual; no agregarlo hasta confirmar que el registro de favoritos apunta a esa variante y validar reproducción.

### Euronews Español: feeds separados por distribución

La fuente spa contiene:
- Pluto ID `619d59b7cbef25000728221c`, ya representado en la maestra.
- Pluto ID `60d3583ef310610007fb02b1`, también representado en la maestra.
- Feed directo Akamai `euronews-es`, que es una ruta distinta de distribución y no una URL idéntica a las señales Pluto.

Decisión: no crear entradas duplicadas para los IDs Pluto. El feed Akamai queda como alternativa directa potencial, pendiente de confirmar contra el enlace exacto del favorito.

### The Retro Channel

La fuente spa y eng repite exactamente la misma URL entre sí; por tanto, es una sola candidata de fuente, no dos alternativas. La maestra tiene la misma ruta de stream bajo otro hostname y parámetros. No es duplicado literal, y la diferencia de hostname impide declararlo idéntico solo por la ruta. Decisión: conservar como posible mirror/endpoint alternativo para prueba posterior, no crear un canal nuevo.

### Resultado de esta pasada

- Confirmado: TeleHit es una señal distinta de Telehit Música, pero no se localizó URL candidata en spa/eng.
- Identificado: Red Bull TV ES dispone de feed directo marcado para LATAM/ES; queda pendiente cotejo con favorito y prueba.
- Afinado: FailArmy tiene varias variantes regionales, no intercambiables automáticamente.
- Confirmado: los feeds Pluto de Euronews y Red Bull con IDs coincidentes ya están representados en la maestra.
- Sin coincidencia en spa/eng actuales: HBO 2, HBO Latin America, Golden Plus, Claro Música, Colimdo, Sky Sports 1 y TV+Pet.
- No se cambió ningún canal, URL, logo, categoría ni orden de la playlist maestra. No se modificó `main`.

**Límite:** la lectura del archivo de 252 favoritos sigue bloqueada en esta sesión. Por eso esta revisión refina identidades y fuentes, pero no asigna estas URLs a entradas favoritas concretas ni declara terminada la comparación individual.


## I. Nuevas fuentes externas localizadas para los casos pendientes (02-12-2026)

Esta pasada amplía la búsqueda más allá de `spa.m3u` y `eng.m3u`, usando el catálogo público `iptv-org/iptv` y fichas públicas de canales. Los enlaces siguientes son **pistas de fuente**, no una aprobación de integración ni una prueba de reproducción. Se deben comparar contra el registro exacto del favorito y comprobar funcionamiento antes de incorporarlos.

### Candidatos con URL publicada

| Candidato | Fuente y URL publicada | Estado frente a la maestra de esta rama |
|---|---|---|
| HBO 2 Latin America HD | `iptv-org/iptv`, `streams/us.m3u`: `http://45.171.64.30:6060/play/a00i/index.m3u8`; otra variante publicada: `https://bantel-cdn1.iptvperu.tv:1936/Bantel_new/hbo2/chunks.m3u8`; tercera variante marcada geo-blocked: `http://15.204.246.24:8080/HBO2HD/index.m3u8` | No aparece como entrada nominal en la maestra. Tres endpoints distintos; no asumir que son intercambiables ni que funcionan desde Chile. |
| HBO Latin America | `iptv-org/iptv`, `streams/us.m3u`: `https://streaming.onnethn.com/HBO/playlist.m3u8`; alternativa publicada: `https://bantel-cdn1.iptvperu.tv:1936/btnscrtn/HBO/chunks.m3u8`; tercera variante marcada geo-blocked: `http://15.204.246.24:8080/HBOHD/index.m3u8` | No aparece como entrada nominal en la maestra. Es distinto de HBO 2; conservar separado. |
| Golden Plus | `iptv-org/iptv`, `streams/mx.m3u`: `http://45.5.118.152:8000/play/a03p/index.m3u8` | No aparece como entrada nominal en la maestra. La fuente lo identifica con ID `GoldenPlus.mx@SD`; no confundir con Golden Edge ni Golden Premier. |
| Sky Sports 1 | `iptv-org/iptv`, `streams/mx.m3u`: `http://45.228.234.9:8000/play/a06b/index.m3u8` | No aparece como entrada nominal en la maestra. El catálogo lo identifica como `SkySports1.mx@SD`; mantener separado de Sky Sports 2, F1 y otras señales. |
| TeleHit | `iptv-org/iptv`, `streams/mx.m3u`: `http://186.148.196.100:8000/play/a01s`; `http://190.61.47.54:8000/play/a029/index.m3u8`; `http://200.115.120.1:8000/play/ca048/index.m3u8` | La maestra contiene Telehit Musica, no TeleHit. El catálogo asigna IDs diferentes (`TeleHit.mx@SD` y `TelehitMusica.mx@SD`): no fusionar. Tres endpoints candidatos, sin prueba de reproducción. |
| Colimdo TV | Ficha pública Public IPTV: `https://cnn.livestreaminggroup.info:3132/live/colimdotvlive.m3u8`; ficha identifica país República Dominicana, español y categoría deportes | No aparece como entrada nominal en la maestra. Fuente pública reporta 720p, pero el chequeo de reproducción del sitio no confirmó una fuente reproducible al momento de la consulta. Tratar como candidato no validado. |

### Corrección de las conclusiones anteriores

Las secciones F y H indicaban que HBO 2, HBO Latin America, Golden Plus, Colimdo TV y Sky Sports 1 no tenían fuente localizada. Esa conclusión queda **reemplazada** por esta sección: ahora hay al menos una URL pública publicada para cada uno en fuentes externas. La ausencia en `spa.m3u`/`eng.m3u` no equivale a ausencia global.

### The Retro Channel: más de un endpoint público

Además del endpoint registrado en la maestra y del hostname alternativo ya detectado, se localizaron otras listas públicas que repiten la ruta `/theretrochannel/stream/playlist.m3u8` bajo hostnames distintos, por ejemplo:
- `https://5fd5567570c0e.streamlock.net/theretrochannel/stream/playlist.m3u8`
- `https://5df3045a6b70e.streamlock.net/theretrochannel/stream/playlist.m3u8`

Esto refuerza que circulan varios endpoints/mirrors con la misma ruta de canal, pero no certifica que todos estén activos ni que tengan estabilidad equivalente. No crear un canal nuevo por cada hostname; evaluar como posibles alternativas de la entrada existente, una vez cotejado el favorito.

### Reglas para la siguiente etapa

1. Ninguna de estas URLs se añade todavía a la maestra: falta comparar con la URL literal del favorito y validar reproducción.
2. Las variantes de HBO 2 y HBO Latin America se mantienen como señales distintas.
3. Golden Plus no se fusiona con Golden Edge ni Golden Premier.
4. Sky Sports 1 no se fusiona con Sky Sports 2 ni con señales temáticas.
5. TeleHit se mantiene separado de Telehit Musica.
6. Colimdo TV se clasifica como canal deportivo de República Dominicana, no como canal chileno ni de entretenimiento.
7. The Retro Channel se trata como una sola identidad con posibles mirrors, no como varias altas.
8. No se importa ningún canal externo que no corresponda a un registro seleccionado en favoritos.

**Estado técnico:** esta actualización solo modifica este informe en la rama `feat/tarea-2-favoritos-spa-eng`. La playlist maestra, los logos, los archivos protegidos y `main` permanecen intactos. La comparación individual de las 252 URLs favoritas continúa pendiente porque el archivo de favoritos no ha sido legible en esta sesión.


## J. Revisión de respaldo y estado de validación (02-12-2026)

Se contrastó el nuevo hallazgo de Colimdo TV con el sitio del Comité Olímpico Dominicano y con dos índices públicos de listas M3U. El sitio del Comité Olímpico Dominicano presenta una sección “Transmisión en vivo - Colimdo TV”; Public IPTV identifica el canal como dominicano, en español y de categoría deportes, y publica el endpoint `https://cnn.livestreaminggroup.info:3132/live/colimdotvlive.m3u8`. Otro directorio independiente repite el mismo endpoint. Esto confirma la identidad/categoría y que el enlace circula públicamente, pero **no confirma que reproduzca en este momento**: Public IPTV informa “0 playable · 0/1 checked”. No se debe marcar como URL validada ni operativa todavía.

Fuentes de respaldo:
- Sitio del Comité Olímpico Dominicano: https://colimdo.org/ (incluye “Transmisión en vivo - Colimdo TV”).
- Public IPTV, ficha de Colimdo TV: https://publiciptv.com/channels/colimdotvdo
- Public IPTV, M3U de República Dominicana: https://publiciptv.com/countries/do/m3u
- IPTV-org, catálogo de streams México: https://github.com/iptv-org/iptv/blob/master/streams/mx.m3u
- IPTV-org, catálogo de streams Estados Unidos: https://github.com/iptv-org/iptv/blob/master/streams/us.m3u

### Matriz de validación actualizada

| Candidato | Identidad / fuente | URL pública localizada | Reproducción confirmada | Frente a maestra |
|---|---|---|---|---|
| HBO 2 Latin America HD | Nombre/ID en catálogo IPTV-org | Sí, 3 endpoints listados | No | No aparece con ese nombre; pendiente cotejo de favorito |
| HBO Latin America | Nombre/ID en catálogo IPTV-org | Sí, 3 endpoints listados | No | No aparece con ese nombre; pendiente cotejo de favorito |
| Golden Plus | ID `GoldenPlus.mx@SD` en catálogo IPTV-org | Sí, 1 endpoint | No | No aparece con ese nombre; pendiente cotejo de favorito |
| Sky Sports 1 | ID `SkySports1.mx@SD` en catálogo IPTV-org | Sí, 1 endpoint | No | No aparece con ese nombre; pendiente cotejo de favorito |
| TeleHit | ID `TeleHit.mx@SD`, distinto de `TelehitMusica.mx@SD` | Sí, 3 endpoints | No | Maestra solo contiene Telehit Musica; candidato separado |
| Colimdo TV | Comité Olímpico Dominicano; deportes, República Dominicana | Sí, 1 endpoint repetido en directorios | No; índice informa 0 fuentes reproducibles comprobadas | No aparece con ese nombre; candidato separado |
| The Retro Channel | Nombre repetido en listas públicas y misma ruta de stream | Sí, endpoints/mirrors múltiples | No | La maestra ya tiene la señal; evaluar mirror, no crear otro canal |

### Interpretación técnica

- “URL publicada” no significa “URL viva”. Los endpoints HTTP y los servidores de terceros pueden estar caídos, bloqueados por geografía, requerir cabeceras o haber sido retirados.
- La herramienta de consulta web no pudo abrir directamente varios endpoints M3U8. Ese resultado no demuestra que estén muertos, pero tampoco permite aprobarlos como funcionales.
- Por esta razón, todos los candidatos nuevos quedan en estado **pendiente de prueba real en reproductor**. No subirlos a la maestra como señales funcionales hasta verificar reproducción y estabilidad.
- Para Colimdo TV, priorizar el reproductor o enlace que publique el propio Comité Olímpico Dominicano; usar el endpoint de directorio solo como pista y comprobar que corresponda al mismo feed oficial.

**Siguiente filtro obligatorio:** cotejo de cada candidato contra la entrada exacta del archivo de favoritos, y luego prueba real del enlace seleccionado. La búsqueda semántica de Library tampoco devolvió contenido del archivo `ss_favorites_20261202.m3u`; no se declara completado el cruce de los 252 favoritos.

No se modificó la playlist maestra, los logos, los archivos protegidos ni `main`.


## K. Depuración de identidades y catálogo fuente (02-12-2026)

Se volvió a descargar el catálogo actual de IPTV-org y a comparar las identidades visibles con la playlist maestra de la rama. Esta sección precisa qué casos son altas potenciales, cuáles son alternativas y cuáles ya existen. No reemplaza el cotejo pendiente de los 252 favoritos: el archivo `ss_favorites_20261202.m3u` sigue sin contenido legible mediante Files, por lo que no se puede afirmar que estos casos estén seleccionados por el usuario.

### Fuentes y versiones cotejadas

- IPTV-org `streams/mx.m3u`, blob `3bdd0bdbd52e8c9c51e8c9bc4d9b7e4088490a77`.
- IPTV-org `streams/us.m3u`, blob `a252c3700588a98d1487a49541ec69cb5b8d2144`.
- Maestra de esta rama, blob `f795b6ef646b33ae712dc86cdc4d67c4e9fa4651`, 4.676 entradas.

### Candidatos de alta potencial, sujetos a confirmar contra favoritos y reproducción

| Identidad | Registro fuente / endpoint publicado | Evaluación frente a la maestra | Decisión provisional |
|---|---|---|---|
| HBO 2 Latin America HD | `HBO2LatinAmerica.us@HD`; `http://45.171.64.30:6060/play/a00i/index.m3u8`; también se publica `https://bantel-cdn1.iptvperu.tv:1936/Bantel_new/hbo2/chunks.m3u8`. | No se encontró entrada con ese nombre en la maestra. | Candidato de alta si figura en favoritos y reproduce. |
| HBO Latin America | `HBOLatinAmerica.us@SD`; `https://streaming.onnethn.com/HBO/playlist.m3u8`; también `https://bantel-cdn1.iptvperu.tv:1936/btnscrtn/HBO/chunks.m3u8`. | No se encontró entrada con ese nombre en la maestra. | Candidato de alta independiente de HBO 2; sujeto a favoritos y prueba. |
| Golden Plus | `GoldenPlus.mx@SD`; `http://45.5.118.152:8000/play/a03p/index.m3u8` (catálogo lo etiqueta 1080p). | No se encontró entrada con ese nombre. No fusionar con Golden Edge ni Golden Premier. | Candidato de alta si figura en favoritos y reproduce. |
| Sky Sports 1 | `SkySports1.mx@SD`; `http://45.228.234.9:8000/play/a06b/index.m3u8` (catálogo lo etiqueta 1080p). | No se encontró entrada con ese nombre. No confundir con Sky Sports 2 u otras señales deportivas. | Candidato de alta si figura en favoritos y reproduce. |
| TeleHit | `TeleHit.mx@SD`; endpoints publicados: `http://186.148.196.100:8000/play/a01s` y `http://190.61.47.54:8000/play/a029/index.m3u8` (etiquetados 1080p); tercer endpoint `http://200.115.120.1:8000/play/ca048/index.m3u8` (576p). | La maestra contiene **Telehit Musica**, no el canal separado **TeleHit**. IPTV-org también distingue `TeleHit.mx@SD` de `TelehitMusica.mx@SD`. | Candidato de alta separado, no duplicado de Telehit Música. Priorizar los endpoints etiquetados 1080p solo después de probarlos. |
| Colimdo TV | `https://cnn.livestreaminggroup.info:3132/live/colimdotvlive.m3u8`; el sitio del Comité Olímpico Dominicano publica un reproductor “Transmisión en vivo - Colimdo TV”. | No se encontró entrada con ese nombre. Identidad deportiva dominicana respaldada por el sitio oficial y el índice público. | Candidato de alta, pero el endpoint de directorio no está validado: Public IPTV informa 0 reproducibles / 0 de 1 comprobados. Preferir extraer y probar el stream del reproductor oficial. |

Los sufijos de resolución son metadatos del catálogo, no una medición independiente de calidad ni una garantía de reproducción. Los endpoints listados no se declaran operativos hasta prueba real.

### Alternativa de una señal ya integrada

| Identidad | Evidencia | Decisión |
|---|---|---|
| The Retro Channel | La maestra ya contiene la señal. Una lista pública actual vuelve a publicar `https://5fd5567570c0e.streamlock.net/theretrochannel/stream/playlist.m3u8`, y otras listas repiten la misma ruta con hostnames distintos. | No crear otra entrada. Tratarlo como posible URL alternativa/mirror de The Retro Channel, pendiente de cotejo literal con el favorito y prueba de reproducción. |

La aparición del mismo endpoint en más de una lista demuestra circulación pública, no disponibilidad en vivo ni estabilidad.

### Confirmados como ya existentes: no proponer como altas

- **VClassic TV (Chile):** existe en la maestra. No confundir con Pluto Classic TV.
- **TOP Latino TV | PE:** existe en la maestra.
- **Monterrico TV (Perú):** existe en la maestra.
- **Tom y Jerry:** existe en la maestra. Solo se evaluaría una URL alternativa si el favorito demuestra que es una señal distinta.

### Exclusiones técnicas

- No usar como candidatos los endpoints de HBO que el catálogo marca explícitamente como `[Geo-blocked]` para una lista general.
- No dar por operativa ninguna URL solo porque esté publicada en IPTV-org.
- No agregar TeleHit Música otra vez: ya existe; el candidato distinto es TeleHit.
- No duplicar The Retro Channel por cada hostname mirror.
- No importar canales de `spa.m3u`, `eng.m3u` ni de IPTV-org que no estén seleccionados en el archivo de favoritos.

### Estado después de esta revisión

- Maestra: sin modificaciones; 4.676 entradas.
- Logos, archivos protegidos y `main`: sin modificaciones.
- Informe: esta sección K agrega una clasificación más precisa y evita confundir TeleHit con Telehit Música.
- Pendientes obligatorios: lectura/cotejo individual de los 252 favoritos y prueba real de los endpoints candidatos. Hasta resolver ambos, esta lista es una preselección técnica, no una lista autorizada para integrar.


## L. Incorporación de seis canales aprobados (02-12-2026)

Se incorporaron seis entradas a `IPTV-CHILE-MAESTRA_CORREGIDO.m3u` en la rama `feat/agregar-6-canales-franquicias`, usando las URLs candidatas ya identificadas y sin modificar `IPTV-CHILE-MAESTRA_GOD.m3u`, logos existentes ni `IPTV-CHILE-GENERADOR/**`.

| Canal agregado | Grupo de destino | Endpoint incorporado |
|---|---|---|
| Golden Plus | Películas Premium, junto al bloque Golden | `http://45.5.118.152:8000/play/a03p/index.m3u8` |
| HBO 2 Latin America HD | Películas Premium, junto al bloque HBO2 | `http://45.171.64.30:6060/play/a00i/index.m3u8` |
| HBO Latin America | Películas Premium, junto al bloque HBO | `https://streaming.onnethn.com/HBO/playlist.m3u8` |
| Sky Sports 1 | Sky Sports | `http://45.228.234.9:8000/play/a06b/index.m3u8` |
| TeleHit | Música, junto a Telehit Musica como señal independiente | `http://190.61.47.54:8000/play/a029/index.m3u8` |
| Colimdo TV | Deportes | `https://cnn.livestreaminggroup.info:3132/live/colimdotvlive.m3u8` |

- Conteo antes: 4.676 entradas.
- Conteo después: 4.682 entradas (+6).
- Las seis URLs exactas aparecen una sola vez en la maestra modificada.
- Los seis nombres aparecen una vez cada uno; HBO 2 Latin America HD y HBO Latin America se insertaron como dos entradas separadas.
- Se creó respaldo previo en `backups/IPTV-CHILE-MAESTRA_CORREGIDO.pre-agregados-6-canales-20261202.m3u`.
- No se ha confirmado reproducción real de estos seis endpoints en esta etapa. Colimdo TV conserva advertencia especial: el índice público consultado no confirmó reproducción (0 fuentes reproducibles comprobadas). No etiquetar los enlaces como probados/estables hasta prueba en reproductor.

## M. Revisión de los 19 canales alternativos solicitados (02-12-2026)

Se descargaron nuevamente las versiones actuales de `spa.m3u` y `eng.m3u` (rama `dist`) y se cotejaron los registros contra la maestra ya modificada. Versiones: spa blob `76009cf11d20eb29f56803baa163bbe4faf6a542` (593 entradas), eng blob `79d37e0ef1757df0358052b11623bf78efd02b12` (2.545 entradas). Los tokens de Pluto son sesiones temporales: no deben copiarse como URLs permanentes ni tratarse como canales diferentes cuando el ID de canal coincide.

| Canal | Estado en la maestra | Resultado del cotejo de fuentes | Decisión |
|---|---|---|---|
| Claro Sports | Ya existe en varias variantes HD/SD y FAST | spa ofrece Pluto ID `6320d2755e54db000783fd87`, ya representado en la maestra; cambia la URL/token de sesión | No agregar otra entrada; solo renovar URL si el flujo de actualización Pluto lo requiere |
| Euronews Español | Ya existe, además de Euronews | spa ofrece Pluto ID `619d59b7cbef25000728221c`, ya presente; URL de sesión distinta | No es canal nuevo; tratar como actualización de sesión, no como alternativa editorial |
| France 24 Español | Ya existe en Noticieros | Una URL 1080p de spa coincide literalmente con la maestra; otras variantes cambian ruta/resolución | Excluir la URL idéntica; conservar las demás como alternativas técnicas no aprobadas, sin duplicar el canal |
| Naruto | Ya existe en Anime, con varias opciones y películas | spa ofrece el Pluto ID ya integrado `5ee92e72fb286e0007285fec`; eng también lista otro ID estadounidense y un feed 1080p distinto | No agregar por nombre; separar feed regional/1080p como posible alternativa solo si corresponde al favorito |
| Naruto Shippuden | Ya existe en Anime, con dos opciones | Un ID spa `64c92fea3c3344000869e8a9` ya está integrado; otro ID `64c92f965580090008084968` es distinto | No duplicar la señal existente; el ID distinto queda como alternativa regional pendiente de selección |
| Pluto TV E-Sports | Ya existe en Anime | Pluto ID `5ff3934600d4c7000733ff49` coincide con el integrado; cambia token/URL de sesión | No agregar; solo actualización de sesión si corresponde |
| RCN Más | Ya existe en Novelas y como RCN Mas + HD | Una URL Wurl de spa coincide literalmente con la maestra; otras variantes Wurl/Pluto no son idénticas | Excluir la URL exacta; estudiar solo endpoints alternativos, sin crear otro canal |
| RCN Noticias | Ya existe en Noticieros | Pluto ID `67d9b0ebc290c9499046e88f` coincide; cambia URL/token | No agregar; posible renovación de sesión |
| TV Éxitos | Ya existe como TV Exitos y TV Exitos | DO | spa ofrece un endpoint distinto de streaming.grupomediosdelnorte.com | No es alta nueva; posible URL alternativa para la entrada correcta, pendiente de región y reproducción |
| TVE Star | Ya existe con 1080p, 720p y Auto | Una URL 1080p de spa coincide literalmente con la maestra; otras son 576p o 1080p no-DVR | No agregar duplicados; mantener la URL existente y evaluar las otras solo si aportan una mejora comprobada |
| Video Tour Channel | Ya existe con opción y variante CR | spa ofrece otro hostname para la misma ruta de Video Tour | Posible mirror/alternativa; no crear otra entrada hasta probar estabilidad |
| American Ninja Warrior | Ya existe en Competencia | eng ofrece dos endpoints CloudFront distintos, ambos anunciados 1080p | Dos endpoints candidatos para la misma identidad; probar y elegir uno, no crear dos canales |
| Bellator MMA | Ya existe en Deportes | Pluto ID `5ebc8688f3697d00072f7cf8` coincide con la entrada existente; cambia URL/token | No agregar; renovación de sesión si corresponde |
| FailArmy | Ya existe en Comedia y Entretenimiento | eng publica 21 variantes entre Pluto y Wurl/regionales; dos IDs Pluto ya están representados y el resto incluye señales/regiones distintas | No importar el lote. Revisar ID, región e idioma de cada favorito; conservar solo una alternativa concreta que aporte algo |
| Fear Factor | Ya existe en Competencia | De cuatro variantes eng, una URL coincide literalmente; otras son feeds regionales y una aparece marcada Geo-blocked | Excluir duplicado exacto y Geo-blocked; las demás quedan como alternativas regionales no aprobadas |
| Monster Jam | Ya existe en Competencia | eng publica seis variantes; una usa el mismo ID Pluto ya integrado y otras usan IDs Pluto/Wurl distintos | No agregar el mismo ID; evaluar las otras solo como señales regionales/alternativas después de prueba |
| PFL MMA | Ya existe en Deportes | eng publica cuatro variantes; el ID Pluto `64f6163a30ab3300083d870e` ya está integrado; otras son IDs regionales y un feed Wurl | No duplicar el ID existente; revisar por separado los feeds distintos, sin importación masiva |
| Red Bull TV ES | Ya existe como Red Bull TV (ES) y Red Bull TV | El ID Pluto `67813f893886aa863497733d` ya está integrado; spa también ofrece un feed directo MediaTailor marcado ES/LATAM y eng feeds de otras regiones | No crear otro canal por Pluto; el feed directo ES/LATAM es la alternativa prioritaria para probar, manteniendo separadas las variantes regionales |
| The Retro Channel | Ya existe en Música (dos entradas) | spa/eng publican `583ed2f226ac2.streamlock.net/theretrochannel/stream/playlist.m3u8`; la maestra usa otro hostname con la misma ruta | Posible mirror, no URL idéntica ni canal nuevo. Probar antes de sustituir o añadir una opción |

### Conclusión de la revisión M

- Los 19 nombres ya están representados en la maestra, aunque algunos con grafía/metadata distinta (por ejemplo, TV Exitos).
- No se recomienda agregar ninguno de los 19 como canal nuevo.
- Las coincidencias por ID Pluto son la misma identidad de canal aunque cambien hostname, token o URL de sesión; no deben convertirse en entradas duplicadas.
- Las URLs idénticas se excluyen. Las URLs distintas solo quedan como candidatas de actualización/alternativa, no como altas automáticas.
- Las variantes regionales de FailArmy, Monster Jam, PFL MMA, Naruto y Red Bull TV deben seleccionarse individualmente por región, idioma y reproducción.
- La comparación individual de las 252 entradas originales del archivo de favoritos sigue sin poder certificarse porque Files no ha devuelto el contenido del archivo. Esta revisión se limita a los 19 nombres indicados expresamente y a las versiones spa/eng identificadas arriba.

**Estado de cambios:** solo se modificó la maestra de trabajo en `feat/agregar-6-canales-franquicias` y este informe. `main`, `IPTV-CHILE-MAESTRA_GOD.m3u`, logos existentes y `IPTV-CHILE-GENERADOR/**` permanecen intactos.
