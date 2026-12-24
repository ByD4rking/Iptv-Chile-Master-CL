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
