# FAST — especificación de adquisición B2B y puerta de entrada de feeds (21-12-2026, suplemento F)

## Hallazgo nuevo: SoFast publica explícitamente el contrato técnico de entrega

Fuentes oficiales:
- Distribuidores OTT/CTV: https://www.sofast.tv/es/for-distributors/
- Operadores y telcos: https://www.sofast.tv/es/operators/index.html
- Catálogo: https://www.sofast.tv/es/catalogue/
- Tecnología: https://www.sofast.tv/technology/

SoFast describe una integración de canales seleccionados mediante señales HLS/DASH/SRT y EPG XMLTV o JSON. Para operadores, indica que los derechos se negocian por territorio, que puede licenciar canales individuales y que la entrega se adapta a la cabecera/middleware del cliente. El catálogo se solicita; no publica manifiestos ni una exportación anónima de feeds.

**Conclusión operativa:** es una ruta concreta para conseguir feeds originales con derechos territoriales, pero no es una fuente pública que podamos raspar. Para Chile hay que pedir confirmación de cada canal, territorio, idioma, formato de entrega y autorización de uso/redistribución. No se debe asumir que la cifra global de canales equivale a disponibilidad en Chile.

## Paquete mínimo de entrega que FAST debe exigir

Por canal, antes de importar:
1. Identificador estable del proveedor y nombre oficial.
2. Titular de derechos y distribuidor que entrega la señal.
3. Territorios autorizados explícitos (incluir Chile si corresponde), vigencia y restricciones.
4. URL/manifiesto HLS o endpoint de entrega acordado; si es DASH/SRT, especificación real y pasarela autorizada si se requiere convertir a HLS.
5. Método de autenticación documentado para integración de partner, sin guardar secretos en el catálogo ni en M3U público.
6. EPG XMLTV/JSON, zona horaria, ventana de programación y política de actualización.
7. Política de anuncios/SSAI, DRM, geo-restricciones, concurrencia y límites de uso.
8. SLA/QoE, contacto técnico y proceso de rotación de credenciales.
9. Evidencia escrita de licencia/autorización para el uso previsto.

## Flujo de integración propuesto para el módulo FAST

    partner_catalogue
        -> validate_rights_and_territories
        -> receive_delivery_spec
        -> secure_runtime_config (secrets outside git/catalog/M3U)
        -> ingest_channel_metadata_and_epg
        -> probe_authorized_playback
        -> record_evidence_and_expiry
        -> export only verified + authorized channels

La API/credencial de partner, si existe, se integra únicamente con documentación y acceso concedido. No se adivinan endpoints, no se inspecciona tráfico privado de apps y no se extraen cookies, tokens de sesión ni claves DRM.

## Criterios de aceptación para verified

- La señal fue entregada/publicada por el titular o distribuidor autorizado.
- El territorio incluye expresamente Chile o el mercado de destino.
- El manifiesto y los segmentos se reproducen correctamente desde el runner de validación.
- El acceso no depende de una sesión personal, token efímero copiado, DRM evadido o geobloqueo sorteado.
- Existe autorización documentada para el tipo de reproducción/redistribución que realizará el proyecto.
- La EPG y los metadatos corresponden al canal y su zona horaria.
- Se registra fecha de prueba, resultado y caducidad/revisión.

Una señal técnicamente válida sin derechos queda como candidate; una ficha de catálogo sin señal queda como catalog_only.

## Rutas priorizadas tras la revisión

| Prioridad | Ruta | Lo que la documentación confirma | Bloqueo pendiente |
|---|---|---|---|
| 1 | SoFast | Catálogo FAST, feeds HLS/DASH/SRT, EPG XMLTV/JSON, selección de canales y licencias por territorio | Acceso al catálogo/feeds y acuerdo para Chile |
| 2 | Titulares directos (Caracol, NBCUniversal/Telemundo, AMC, Sony, REMOW) | Identidad del titular y canales/catálogos anunciados | Feed original, EPG y permiso territorial |
| 3 | Amagi / OTTera / Frequency | Infraestructura y distribución profesional de canales | Acceso autorizado del titular/partner; no son directorios públicos de playback |
| 4 | Wurl / Roku LCP | Playout y distribución de señales de socios | Contratos, certificación y entrega de canal |

## Cambios de software necesarios (no simular integraciones)

No se implementa un conector SoFast ficticio sin disponer del esquema/API real. Cuando exista acceso, crear un adaptador aislado en fast/src/providers/sofast.py que:
- consuma exclusivamente el endpoint/documento oficial facilitado al partner;
- valide esquema y procedencia;
- convierta metadatos/EPG al esquema interno;
- mantenga credenciales fuera de Git y de los archivos M3U;
- no promueva automáticamente un canal a verified;
- deje registro de país, autorización, fuente, fecha de ingesta y evidencia de prueba.

## Estado de esta investigación

No se añadieron señales ni URLs de reproducción al catálogo porque la documentación pública describe el servicio y los formatos, pero no expone feeds descargables ni concede derechos a terceros. Este suplemento mejora la especificación de adquisición y deja claro el paquete exacto que se necesita para convertir un canal catalogado en una entrada M3U reproducible.
