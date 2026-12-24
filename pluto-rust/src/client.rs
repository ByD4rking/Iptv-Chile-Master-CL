use anyhow::Result;
use reqwest::Client;

use crate::regions::Region;

pub struct PlutoClient {
    pub http: Client,
    pub region: Region,
    pub session_token: Option<String>,
    pub token_expiry: i64,
    pub stitcher_url: Option<String>,
}

impl PlutoClient {
    pub fn new(region: Region, timeout: std::time::Duration) -> Result<Self> {
        let http = Client::builder()
            .timeout(timeout)
            .user_agent("Mozilla/5.0 PlutoTV Rust Generator")
            .build()?;
        Ok(Self {
            http,
            region,
            session_token: None,
            token_expiry: 0,
            stitcher_url: None,
        })
    }

    /// Must request a new upstream JWT; never accepts a previous-run token.
    pub async fn boot_fresh_session(&mut self) -> Result<()> {
        // Implemented only after the Python boot request/headers/response contract
        // has been captured and covered by deterministic mock-server tests.
        anyhow::bail!("fresh-session API contract not implemented yet")
    }
}
