use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct HlsAudit {
    pub master_manifest_valid: bool,
    pub variants_checked: usize,
    pub segments_checked: usize,
    pub partial_segments_checked: usize,
    pub errors: Vec<String>,
}

pub async fn audit_url(_url: &str) -> anyhow::Result<HlsAudit> {
    // No permissive fallback: HLS parity rules must be ported from Python
    // health.py before this function can approve any stream.
    anyhow::bail!("HLS audit not implemented yet")
}
