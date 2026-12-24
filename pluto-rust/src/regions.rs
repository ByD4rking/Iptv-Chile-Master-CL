use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Region {
    pub code: String,
    pub country: String,
    pub marketing_region: String,
    pub language: String,
    pub forwarded_ip: String,
}
