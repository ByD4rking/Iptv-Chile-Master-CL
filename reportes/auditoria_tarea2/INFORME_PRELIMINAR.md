# TAREA 2 — Auditoría de favoritos y listas por idioma

Fecha de revisión: 2026-12-02  
Repositorio: `ByD4rking/Iptv-Chile-Master-CL`  
Base de trabajo: rama `feat/tarea-2-favoritos-spa-eng`, encadenada a TAREA 1.

## Alcance y reglas aplicadas

- Se comparó la URL completa de cada entrada con `IPTV-CHILE-MAESTRA_CORREGIDO.m3u`.
- URL ya presente: no volver a agregarla.
- URL distinta con identidad de canal coincidente: candidata a alternativa junto al canal existente.
- Canal sin identidad coincidente: candidato nuevo; debe conservar categoría y metadatos de origen.
- No importar catálogos completos ni alterar `IPTV-CHILE-MAESTRA_GOD.m3u` o `IPTV-CHILE-GENERADOR/**`.
- No modificar `main` durante esta auditoría.

## 1. Archivo de favoritos

Archivo revisado: `ss_favorites_20261202.m3u`.

| Métrica | Resultado |
|---|---:|
| Registros de canal | 252 |
| URLs únicas dentro del archivo | 252 |
| URLs ya presentes en la lista maestra | 103 |
| URLs distintas que no están en la maestra | 149 |
| Identidades con nombre coincidente en la maestra entre las URLs nuevas | 30 |
| Nombres sin coincidencia exacta normalizada entre las URLs nuevas | 76 |

Las 149 URLs no presentes no equivalen a 149 canales nuevos: varias pertenecen a un mismo canal y deben tratarse como señales alternativas, no como canales independientes.

### Identidades que ya existen en la maestra

Entre las coincidencias de nombre se identificaron, entre otras: Distrito Comedia, FX Latin America South, TVE Star, Warner Channel, Golden, Space, Tooncast, TV Éxitos, Video Tour Channel, Claro Sports, DSports 2, ESPN Premium, FOX, Fox Sports, TNT Sports, Monster Jam, Euronews Español, France 24 Español, Naruto, Naruto Shippuden, Pluto TV E-Sports, RCN Más, RCN Noticias, American Ninja Warrior, Bellator MMA, PFL MMA, FailArmy y Fear Factor.

Las URLs distintas de estas identidades deben evaluarse como alternativas y colocarse junto a su señal correspondiente. No se debe crear otra entrada principal solo por una variación del nombre.

### Nombres candidatos sin coincidencia exacta normalizada

La comparación por nombre exacto normalizado detectó estas candidatas nuevas:

- Comedy Central Latin America
- HBO Pop Latin America
- CNN en Español
- HBO Family Latin America
- Tom And Jerry
- Discovery Channel Latin America South
- Discovery Channel Latin America
- TV+Pet
- AMC Series Latin America
- Tlnovelas Latin America
- TNT Series Latin America South
- Canal Cine Dios
- Warner Channel Colombia
- Warner Channel South
- AXN Latin America
- AXN Latin America Andes
- HBO Mundi Latin America
- Golden Plus
- HBO Latin America SD
- HBO Signature Latin America
- Space South
- Studio Universal Latin America Colombia
- Studio Universal Latin America South
- TCM Latin America
- TCM Latin America Chile
- TCM Latin America South
- TNT Latin America
- TNT Latin America Argentina
- TNT Latin America Colombia
- TNT Latin America South
- Univision Latin America
- Universal TV Latin America Colombia
- History Latin America South
- Investigation Discovery Latin America South
- Cartoonito Latin America
- Disney Channel Latin America South
- Cartoon Network Latin America
- E! Latin America Colombia
- HBO 2 Latin America HD
- HBO Xtreme Latin America
- Star Channel Chile
- Star Channel Latin America South
- Claro Musica TV
- TeleHit
- The Retro Channel
- Top Latino TV
- V Classic TV
- VM Latino
- Discovery Turbo Latin America
- Colimdo TV
- ESPN 2 Latin America Argentina
- ESPN 2 Latin America Colombia
- ESPN 3 Latin America Argentina
- ESPN 5 Latin America
- ESPN Latin America Argentina
- ESPN Latin America Mexico
- FOX Central
- FUTV
- Monterrico TV
- Sky Sports 1
- TNT Sports Premium Argentina
- TyC Sports USA
- AXN Latin America South
- Cinecanal South
- Euronews Spanish
- Red Bull TV ES
- Strongman
- Strongman Champions League
- Swerve Combat
- Swerve Sports
- Fail Army
- FailArmy International
- TNA Wrestling
- TNA Wrestling Channel
- Investiga
- World Billiards TV

Nota: la comparación de nombres es exacta tras normalizar acentos y etiquetas de resolución. Estos 76 nombres no tienen coincidencia exacta normalizada, pero todavía deben revisarse por alias, franquicia o nombre regional antes de declararlos canales realmente nuevos. También se debe comprobar la URL y asignar la categoría de la lista maestra.

## 2. Lista en español — `spa.m3u`

Fuente: `https://cdn.jsdelivr.net/gh/streamline-iptv/iptv-playlists@dist/languages/spa.m3u`

| Métrica | Resultado |
|---|---:|
| Registros | 596 |
| URLs ya presentes en la maestra | 131 |
| URLs distintas asociadas a nombres ya existentes | 200 |
| Registros sin coincidencia de nombre | 265 |
| URLs repetidas dentro de la fuente | 0 |

Coincidencias con identidades de favoritos: CNN en Español, TVE Star, Canal Cine Dios, TV Éxitos, Video Tour Channel, Claro Sports, Euronews Español, Euronews Spanish, France 24 Español, Naruto, Naruto Shippuden, Pluto TV E-Sports, Red Bull TV ES, RCN Más y RCN Noticias.

## 3. Lista en inglés — `eng.m3u`

Fuente: `https://cdn.jsdelivr.net/gh/streamline-iptv/iptv-playlists@dist/languages/eng.m3u`

| Métrica | Resultado |
|---|---:|
| Registros | 2.540 |
| URLs ya presentes en la maestra | 15 |
| URLs distintas asociadas a nombres ya existentes | 217 |
| Registros sin coincidencia de nombre | 2.308 |
| URLs repetidas dentro de la fuente | 0 |

Coincidencias con identidades de favoritos: Monster Jam, Naruto, American Ninja Warrior, Bellator MMA, PFL MMA, Strongman, Strongman Champions League, Swerve Combat, Swerve Sports, FailArmy, FailArmy International, TNA Wrestling, TNA Wrestling Channel, Fear Factor, Investiga y World Billiards TV.

## 4. Alternativas de spa/eng para canales favoritos ya existentes

Al cruzar las listas por idioma con los nombres seleccionados en favoritos y con las identidades de la lista maestra, se encontraron 48 registros candidatos con URL distinta de las ya publicadas:

- Español: 21 registros. Se concentran en Claro Sports, Euronews Español, France 24 Español, Naruto, Naruto Shippuden, Pluto TV E-Sports, RCN Más, RCN Noticias, TV Éxitos, TVE Star y Video Tour Channel.
- Inglés: 27 registros. Se concentran en American Ninja Warrior, Bellator MMA, FailArmy, Fear Factor, Monster Jam, Naruto y PFL MMA.

Estos 48 registros no representan 48 canales distintos: hay varias resoluciones, regiones y señales Pluto del mismo canal. La selección final debe evitar repetir una misma señal por variaciones de nombre, conservar el orden OPCIÓN 2/3/4 junto al canal, y priorizar una alternativa útil por encima de acumular variantes redundantes.

## 5. Decisión de integración

- No incorporar las 596 entradas españolas ni las 2.540 inglesas en bloque.
- Usar ambas fuentes únicamente para localizar señales alternativas de identidades ya seleccionadas en favoritos o expresamente aprobadas.
- Priorizar alternativas Pluto con su URL/token y procedencia correctos; no atribuirlas a ByD4rking si proceden de otra fuente.
- Para cada identidad, conservar la señal principal existente y numerar las señales externas como OPCIÓN 2, OPCIÓN 3, etc.
- No publicar cambios de playlist hasta completar la revisión de identidad, categoría, URL y disponibilidad.

## 6. Estado de esta entrega

Esta rama contiene el informe de auditoría; todavía no modifica la playlist principal. La integración de canales y alternativas queda pendiente de cerrar la selección y validar las señales, sin tocar `main`.
