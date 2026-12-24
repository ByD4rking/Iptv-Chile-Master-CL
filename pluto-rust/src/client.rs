use anyhow::{Context, Result, bail};
use base64::{Engine as _, engine::general_purpose::URL_SAFE_NO_PAD};
use reqwest::{Client, header::{HeaderMap, HeaderValue, ACCEPT, ACCEPT_LANGUAGE, AUTHORIZATION, ORIGIN, REFERER, USER_AGENT}};
use serde_json::Value;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use uuid::Uuid;

use crate::{catalog::Channel, regions::Region};

const BOOT_URL: &str = "https://boot.pluto.tv/v4/start";
const CHANNELS_URL: &str = "https://service-channels.clusters.pluto.tv/v2/guide/channels";
const APP_VERSION: &str = "8.1.0";
const TOKEN_REFRESH_MARGIN_SECONDS: u64 = 300;

pub struct PlutoClient {
    pub http: Client,
    pub region: Region,
    pub session_token: Option<String>,
    pub token_expiry: i64,
    pub stitcher_url: Option<String>,
    pub stitcher_params: String,
    client_id: String,
}

impl PlutoClient {
    pub fn new(region: Region, timeout: Duration) -> Result<Self> {
        let mut headers = HeaderMap::new();
        headers.insert(USER_AGENT, HeaderValue::from_static(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/133.0.0.0 Safari/537.36"
        ));
        headers.insert(ACCEPT, HeaderValue::from_static("*/*"));
        headers.insert(ORIGIN, HeaderValue::from_static("https://pluto.tv"));
        headers.insert(REFERER, HeaderValue::from_static("https://pluto.tv/"));
        let mut http = Client::builder().timeout(timeout).default_headers(headers).build()?;
        // Keep the client ID ephemeral and unique per region/run.
        Ok(Self {
            http,
            region,
            session_token: None,
            token_expiry: 0,
            stitcher_url: None,
            stitcher_params: String::new(),
            client_id: Uuid::new_v4().to_string(),
        })
    }

    fn token_expiry(token: &str) -> Result<i64> {
        let parts: Vec<&str> = token.split('.').collect();
        if parts.len() != 3 {
            bail!("Pluto devolvió un JWT mal formado");
        }
        let payload = URL_SAFE_NO_PAD.decode(parts[1])
            .or_else(|_| base64::engine::general_purpose::URL_SAFE.decode(parts[1]))
            .context("No se pudo decodificar el payload JWT")?;
        let claims: Value = serde_json::from_slice(&payload)?;
        claims.get("exp").and_then(Value::as_i64)
            .ok_or_else(|| anyhow::anyhow!("JWT sin claim exp verificable"))
    }

    /// Always obtains a new upstream session. Previous-run tokens are never loaded or reused.
    pub async fn boot_fresh_session(&mut self) -> Result<()> {
        // Fail closed: invalidate the old token before making the network request.
        self.session_token = None;
        self.token_expiry = 0;
        self.stitcher_url = None;
        self.stitcher_params.clear();

        let params = [
            ("appName", "web".to_owned()),
            ("appVersion", APP_VERSION.to_owned()),
            ("deviceVersion", "133.0.0".to_owned()),
            ("deviceModel", "web".to_owned()),
            ("deviceMake", "chrome".to_owned()),
            ("deviceType", "web".to_owned()),
            ("clientID", self.client_id.clone()),
            ("clientModelNumber", "1.0.0".to_owned()),
            ("serverSideAds", "false".to_owned()),
            ("features", "multiAudio".to_owned()),
            ("drmCapabilities", "widevine:L3".to_owned()),
            ("blockingMode", String::new()),
            ("country", self.region.country.clone()),
            ("marketingRegion", self.region.marketing_region.clone()),
            ("preferredLanguage", self.region.language.clone()),
        ];

        let response = self.http.get(BOOT_URL)
            .query(&params)
            .header(ACCEPT_LANGUAGE, format!("{},es-419,es,en;q=0.1", self.region.language))
            .header("X-Forwarded-For", &self.region.forwarded_ip)
            .timeout(Duration::from_secs(25))
            .send().await?
            .error_for_status()
            .context("Boot regional Pluto falló")?;
        let data: Value = response.json().await.context("Respuesta boot Pluto no es JSON")?;
        let token = data.get("sessionToken").and_then(Value::as_str)
            .filter(|value| !value.is_empty())
            .ok_or_else(|| anyhow::anyhow!("Pluto no devolvió sessionToken"))?
            .to_owned();
        let stitcher = data.pointer("/servers/stitcher").and_then(Value::as_str)
            .filter(|value| !value.is_empty())
            .ok_or_else(|| anyhow::anyhow!("Pluto no devolvió servidor stitcher"))?
            .to_owned();
        let expiry = Self::token_expiry(&token)?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() as i64;
        if expiry <= now + TOKEN_REFRESH_MARGIN_SECONDS as i64 {
            bail!("Pluto devolvió JWT vencido o con menos de 300 segundos de vigencia");
        }

        self.session_token = Some(token);
        self.token_expiry = expiry;
        self.stitcher_url = Some(stitcher);
        self.stitcher_params = data.get("stitcherParams").and_then(Value::as_str)
            .unwrap_or_default().to_owned();
        Ok(())
    }

    pub async fn ensure_fresh_session(&mut self) -> Result<()> {
        // Called once at the start of every region in every generator run.
        self.boot_fresh_session().await
    }

    pub async fn get_channels(&mut self) -> Result<Vec<Channel>> {
        if self.session_token.is_none() {
            self.boot_fresh_session().await?;
        }
        let token = self.session_token.clone()
            .ok_or_else(|| anyhow::anyhow!("No existe sessionToken"))?;
        let response = self.http.get(CHANNELS_URL)
            .query(&[("channelIds", ""), ("offset", "0"), ("limit", "1000"), ("sort", "number:asc")])
            .bearer_auth(&token)
            .header(ACCEPT, "application/json")
            .header(ACCEPT_LANGUAGE, format!("{},es-419,es,en;q=0.1", self.region.language))
            .header("X-Forwarded-For", &self.region.forwarded_ip)
            .timeout(Duration::from_secs(25))
            .send().await?;
        let response = if response.status() == reqwest::StatusCode::UNAUTHORIZED
            || response.status() == reqwest::StatusCode::FORBIDDEN {
            self.boot_fresh_session().await?;
            let renewed = self.session_token.clone().ok_or_else(|| anyhow::anyhow!("Renovación sin JWT"))?;
            self.http.get(CHANNELS_URL)
                .query(&[("channelIds", ""), ("offset", "0"), ("limit", "1000"), ("sort", "number:asc")])
                .bearer_auth(&renewed)
                .header(ACCEPT, "application/json")
                .header(ACCEPT_LANGUAGE, format!("{},es-419,es,en;q=0.1", self.region.language))
                .header("X-Forwarded-For", &self.region.forwarded_ip)
                .timeout(Duration::from_secs(25))
                .send().await?
        } else { response };
        let data: Value = response.error_for_status()?.json().await?;
        let rows = data.get("data").and_then(Value::as_array)
            .ok_or_else(|| anyhow::anyhow!("Respuesta de catálogo Pluto inválida"))?;
        let channels: Vec<Channel> = rows.iter()
            .filter_map(|row| Channel::from_pluto(row, &self.region.country, &self.region.language).ok())
            .collect();
        if channels.is_empty() {
            bail!("{}: Pluto devolvió catálogo vacío; no se acepta como éxito", self.region.code.to_uppercase());
        }
        Ok(channels)
    }

    pub fn build_stream_url(&self, channel_id: &str) -> Result<String> {
        if channel_id.trim().is_empty() { bail!("channel_id vacío"); }
        let token = self.session_token.as_ref().ok_or_else(|| anyhow::anyhow!("No existe sessionToken"))?;
        let stitcher = self.stitcher_url.as_ref().ok_or_else(|| anyhow::anyhow!("No existe servidor stitcher"))?;
        let mut url = format!("{}/v2/stitch/hls/channel/{}/master.m3u8?jwt={}&masterJWTPassthrough=true",
            stitcher.trim_end_matches('/'), channel_id, token);
        if !self.stitcher_params.is_empty() {
            url.push('&');
            url.push_str(&self.stitcher_params);
        }
        Ok(url)
    }
}
