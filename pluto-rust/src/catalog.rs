use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Channel {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub slug: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub number: Option<Value>,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub logo: String,
    #[serde(default)]
    pub country: String,
    #[serde(default)]
    pub region: String,
    #[serde(default)]
    pub language: String,
}

impl Channel {
    pub fn from_pluto(
        value: &Value,
        default_country: &str,
        default_language: &str,
    ) -> anyhow::Result<Self> {
        let id = value
            .get("id")
            .or_else(|| value.get("_id"))
            .and_then(Value::as_str)
            .filter(|s| !s.is_empty())
            .ok_or_else(|| anyhow::anyhow!("canal Pluto sin id"))?;
        let logo = value
            .get("colorLogoPNG")
            .and_then(|v| v.get("path").and_then(Value::as_str).or_else(|| v.as_str()))
            .or_else(|| {
                value
                    .get("logo")
                    .and_then(|v| v.get("path").and_then(Value::as_str).or_else(|| v.as_str()))
            })
            .unwrap_or_default();
        Ok(Self {
            id: id.to_owned(),
            name: value
                .get("name")
                .and_then(Value::as_str)
                .unwrap_or_default()
                .to_owned(),
            slug: value
                .get("slug")
                .and_then(Value::as_str)
                .unwrap_or_default()
                .to_owned(),
            description: value
                .get("description")
                .or_else(|| value.get("summary"))
                .and_then(Value::as_str)
                .unwrap_or_default()
                .to_owned(),
            number: value.get("number").cloned(),
            category: value
                .get("category")
                .and_then(Value::as_str)
                .unwrap_or_default()
                .to_owned(),
            logo: logo.to_owned(),
            country: value
                .get("country")
                .and_then(Value::as_str)
                .unwrap_or(default_country)
                .to_owned(),
            region: value
                .get("region")
                .and_then(Value::as_str)
                .unwrap_or(default_country)
                .to_owned(),
            language: value
                .get("language")
                .and_then(Value::as_str)
                .unwrap_or(default_language)
                .to_owned(),
        })
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct NormalizedChannel {
    pub channel: Channel,
    pub source_category: String,
    pub category: String,
    pub stream: String,
}

pub fn normalize_channel(channel: Channel, stream: String) -> NormalizedChannel {
    let source_category = channel.category.clone();
    let category = crate::categories::classify(&channel);
    NormalizedChannel {
        channel,
        source_category,
        category,
        stream,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn maps_service_catalog_fields_without_losing_metadata() {
        let raw = json!({
            "id": "channel-123",
            "name": "Canal de prueba",
            "slug": "canal-de-prueba",
            "description": "Descripción oficial",
            "summary": "Resumen alternativo",
            "number": 123,
            "category": "Entertainment",
            "logo": "https://img.example/logo.png",
            "country": "CL",
            "region": "CL",
            "language": "es-CL"
        });

        let channel = Channel::from_pluto(&raw, "US", "en-US").unwrap();
        assert_eq!(channel.id, "channel-123");
        assert_eq!(channel.name, "Canal de prueba");
        assert_eq!(channel.slug, "canal-de-prueba");
        assert_eq!(channel.description, "Descripción oficial");
        assert_eq!(channel.number, Some(json!(123)));
        assert_eq!(channel.category, "Entertainment");
        assert_eq!(channel.logo, "https://img.example/logo.png");
        assert_eq!(channel.country, "CL");
        assert_eq!(channel.region, "CL");
        assert_eq!(channel.language, "es-CL");
    }

    #[test]
    fn maps_legacy_catalog_aliases_and_region_defaults() {
        let raw = json!({
            "_id": "legacy-channel",
            "name": "Canal legado",
            "summary": "Descripción heredada",
            "number": "45",
            "category": "Movies",
            "colorLogoPNG": {"path": "https://img.example/legacy.png"}
        });

        let channel = Channel::from_pluto(&raw, "US", "en-US").unwrap();
        assert_eq!(channel.id, "legacy-channel");
        assert_eq!(channel.description, "Descripción heredada");
        assert_eq!(channel.number, Some(json!("45")));
        assert_eq!(channel.logo, "https://img.example/legacy.png");
        assert_eq!(channel.country, "US");
        assert_eq!(channel.region, "US");
        assert_eq!(channel.language, "en-US");
    }

    #[test]
    fn rejects_missing_or_empty_channel_ids() {
        assert!(Channel::from_pluto(&json!({"name": "Sin ID"}), "CL", "es-CL").is_err());
        assert!(
            Channel::from_pluto(&json!({"id": "", "name": "ID vacío"}), "CL", "es-CL").is_err()
        );
    }
}
