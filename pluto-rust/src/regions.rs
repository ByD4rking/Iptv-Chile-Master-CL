use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Region {
    pub code: String,
    pub name: String,
    pub country: String,
    pub marketing_region: String,
    pub language: String,
    pub forwarded_ip: String,
}

impl Region {
    fn new(code: &str, name: &str, country: &str, ip: &str, language: &str) -> Self {
        Self {
            code: code.into(),
            name: name.into(),
            country: country.into(),
            marketing_region: country.into(),
            language: language.into(),
            forwarded_ip: ip.into(),
        }
    }
}

pub fn all_regions() -> Vec<Region> {
    vec![
        Region::new("ar", "Argentina", "AR", "104.103.238.0", "es-AR"),
        Region::new("bo", "Bolivia", "BO", "186.27.64.0", "es-BO"),
        Region::new("br", "Brasil", "BR", "177.47.27.205", "pt-BR"),
        Region::new("ca", "Canada", "CA", "192.206.151.131", "en-CA"),
        Region::new("cl", "Chile", "CL", "161.238.0.0", "es-CL"),
        Region::new("co", "Colombia", "CO", "181.204.4.74", "es-CO"),
        Region::new("cr", "Costa Rica", "CR", "138.122.24.0", "es-CR"),
        Region::new("do", "Dominican Republic", "DO", "152.166.0.0", "es-DO"),
        Region::new("ec", "Ecuador", "EC", "181.196.0.0", "es-EC"),
        Region::new("sv", "El Salvador", "SV", "190.53.128.0", "es-SV"),
        Region::new("gt", "Guatemala", "GT", "190.115.2.25", "es-GT"),
        Region::new("hn", "Honduras", "HN", "181.115.0.0", "es-HN"),
        Region::new("mx", "Mexico", "MX", "200.68.128.83", "es-MX"),
        Region::new("ni", "Nicaragua", "NI", "186.76.0.0", "es-NI"),
        Region::new("pa", "Panama", "PA", "168.77.0.0", "es-PA"),
        Region::new("py", "Paraguay", "PY", "177.250.0.0", "es-PY"),
        Region::new("pe", "Peru", "PE", "190.42.0.0", "es-PE"),
        Region::new("us", "United States", "US", "185.236.200.172", "en-US"),
        Region::new("uy", "Uruguay", "UY", "179.24.0.0", "es-UY"),
        Region::new("ve", "Venezuela", "VE", "103.83.193.0", "es-VE"),
        Region::new("at", "Austria", "AT", "2.18.68.0", "de-AT"),
        Region::new("ch", "Switzerland", "CH", "5.144.31.245", "de-CH"),
        Region::new("de", "Germany", "DE", "85.214.132.117", "de-DE"),
        Region::new("dk", "Denmark", "DK", "80.63.84.58", "da-DK"),
        Region::new("es", "Spain", "ES", "88.26.241.248", "es-ES"),
        Region::new("fr", "France", "FR", "176.31.84.249", "fr-FR"),
        Region::new("gb", "United Kingdom", "GB", "185.199.220.58", "en-GB"),
        Region::new("it", "Italy", "IT", "5.133.48.0", "it-IT"),
        Region::new("no", "Norway", "NO", "84.214.150.146", "nb-NO"),
        Region::new("se", "Sweden", "SE", "185.39.146.168", "sv-SE"),
    ]
}

pub fn get_region(code: &str) -> anyhow::Result<Region> {
    let key = code.trim().to_ascii_lowercase();
    all_regions()
        .into_iter()
        .find(|region| region.code == key)
        .ok_or_else(|| anyhow::anyhow!("Región no configurada: {code}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn preserves_all_thirty_python_regions() {
        assert_eq!(all_regions().len(), 30);
        assert_eq!(get_region("CL").unwrap().language, "es-CL");
        assert_eq!(get_region("mx").unwrap().forwarded_ip, "200.68.128.83");
        assert!(get_region("xx").is_err());
    }
}
