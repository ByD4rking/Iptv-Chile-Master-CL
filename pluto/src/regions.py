from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    code: str
    name: str
    country: str
    marketing_region: str
    forwarded_ip: str
    language: str


# Regional source addresses are used only as Pluto's regional hint.
# They are public examples also used by other Pluto clients; they are not
# used to replace or remove any channel from another region.
# Mercados Pluto reportados públicamente. Cada país se prueba de forma
# independiente contra boot + catálogo; un mercado sin respuesta válida no se
# considera cubierto y bloquea la generación Mundial completa.
REGIONS = {
    # Americas (20)
    "ar": Region("ar", "Argentina", "AR", "AR", "104.103.238.0", "es-AR"),
    "bo": Region("bo", "Bolivia", "BO", "BO", "186.27.64.0", "es-BO"),
    "br": Region("br", "Brasil", "BR", "BR", "177.47.27.205", "pt-BR"),
    "ca": Region("ca", "Canada", "CA", "CA", "192.206.151.131", "en-CA"),
    "cl": Region("cl", "Chile", "CL", "CL", "161.238.0.0", "es-CL"),
    "co": Region("co", "Colombia", "CO", "CO", "181.204.4.74", "es-CO"),
    "cr": Region("cr", "Costa Rica", "CR", "CR", "138.122.24.0", "es-CR"),
    "do": Region("do", "Dominican Republic", "DO", "DO", "152.166.0.0", "es-DO"),
    "ec": Region("ec", "Ecuador", "EC", "EC", "181.196.0.0", "es-EC"),
    "sv": Region("sv", "El Salvador", "SV", "SV", "190.53.128.0", "es-SV"),
    "gt": Region("gt", "Guatemala", "GT", "GT", "190.115.2.25", "es-GT"),
    "hn": Region("hn", "Honduras", "HN", "HN", "181.115.0.0", "es-HN"),
    "mx": Region("mx", "Mexico", "MX", "MX", "200.68.128.83", "es-MX"),
    "ni": Region("ni", "Nicaragua", "NI", "NI", "186.76.0.0", "es-NI"),
    "pa": Region("pa", "Panama", "PA", "PA", "168.77.0.0", "es-PA"),
    "py": Region("py", "Paraguay", "PY", "PY", "177.250.0.0", "es-PY"),
    "pe": Region("pe", "Peru", "PE", "PE", "190.42.0.0", "es-PE"),
    "us": Region("us", "United States", "US", "US", "185.236.200.172", "en-US"),
    "uy": Region("uy", "Uruguay", "UY", "UY", "179.24.0.0", "es-UY"),
    "ve": Region("ve", "Venezuela", "VE", "VE", "103.83.193.0", "es-VE"),
    # Europe (10)
    "at": Region("at", "Austria", "AT", "AT", "2.18.68.0", "de-AT"),
    "ch": Region("ch", "Switzerland", "CH", "CH", "5.144.31.245", "de-CH"),
    "de": Region("de", "Germany", "DE", "DE", "85.214.132.117", "de-DE"),
    "dk": Region("dk", "Denmark", "DK", "DK", "80.63.84.58", "da-DK"),
    "es": Region("es", "Spain", "ES", "ES", "88.26.241.248", "es-ES"),
    "fr": Region("fr", "France", "FR", "FR", "176.31.84.249", "fr-FR"),
    "gb": Region("gb", "United Kingdom", "GB", "GB", "185.199.220.58", "en-GB"),
    "it": Region("it", "Italy", "IT", "IT", "5.133.48.0", "it-IT"),
    "no": Region("no", "Norway", "NO", "NO", "84.214.150.146", "nb-NO"),
    "se": Region("se", "Sweden", "SE", "SE", "185.39.146.168", "sv-SE"),
}


def get_region(code: str) -> Region:
    key = code.lower().strip()
    try:
        return REGIONS[key]
    except KeyError as exc:
        raise ValueError(f"Región no configurada: {code}") from exc
