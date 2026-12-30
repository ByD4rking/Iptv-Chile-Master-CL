use anyhow::{Context, Result, bail};
use base64::{
    Engine as _,
    engine::general_purpose::{URL_SAFE, URL_SAFE_NO_PAD},
};
use chrono::{Duration as ChronoDuration, Timelike, Utc};
use reqwest::{
    Client, RequestBuilder, Response,
    header::{ACCEPT, ACCEPT_LANGUAGE, HeaderMap, HeaderValue, ORIGIN, REFERER, USER_AGENT},
};
use serde_json::Value;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use uuid::Uuid;

use crate::{
    catalog::{Channel, NormalizedChannel, normalize_channel},
    regions::Region,
};

const BOOT_URL: &str = "https://boot.pluto.tv/v4/start";
const CHANNELS_URL: &str = "https://service-channels.clusters.pluto.tv/v2/guide/channels";
const LEGACY_CHANNELS_URL: &str = "https://api.pluto.tv/v2/channels.json";
const LEGACY_GUIDE_URL: &str = "https://api.pluto.tv/v2/channels";
const APP_VERSION: &str = "8.1.0";
const TOKEN_REFRESH_MARGIN_SECONDS: u64 = 300;
const MAX_RETRIES: usize = 2;
const MAX_RETRY_AFTER_SECONDS: u64 = 8;

fn bounded_retry_after(value: Option<&str>) -> Option<u64> {
    value
        .and_then(|raw| {
            raw.parse::<u64>().ok().or_else(|| {
                httpdate::parse_http_date(raw).ok().and_then(|date| {
                    date.duration_since(SystemTime::now())
                        .ok()
                        .map(|delay| delay.as_secs())
                })
            })
        })
        .map(|seconds| seconds.min(MAX_RETRY_AFTER_SECONDS))
}

pub struct PlutoClient {
    pub http: Client,
    pub region: Region,
    pub session_token: Option<String>,
    pub token_expiry: i64,
    pub stitcher_url: Option<String>,
    pub stitcher_params: String,
    client_id: String,
    boot_url: String,
    channels_url: String,
    legacy_channels_url: String,
    legacy_guide_url: String,
}

impl PlutoClient {
    /// Bounded GET retry policy matching Python client.py: two retries for
    /// transient transport failures and 429/5xx, with Retry-After capped at 8s.
    async fn send_with_retry(&self, request: RequestBuilder) -> Result<Response> {
        let mut pending = Some(request);
        for attempt in 0..=MAX_RETRIES {
            let builder = pending
                .take()
                .ok_or_else(|| anyhow::anyhow!("request builder agotado"))?;
            let retry_builder = builder.try_clone();
            match builder.send().await {
                Ok(response) => {
                    let status = response.status();
                    let retryable = status == reqwest::StatusCode::TOO_MANY_REQUESTS
                        || matches!(status.as_u16(), 500 | 502 | 503 | 504);
                    if !retryable || attempt == MAX_RETRIES {
                        return Ok(response);
                    }
                    let retry_after = response
                        .headers()
                        .get(reqwest::header::RETRY_AFTER)
                        .and_then(|value| value.to_str().ok())
                        .and_then(|value| bounded_retry_after(Some(value)));
                    drop(response);
                    let delay = retry_after.unwrap_or(1_u64 << attempt);
                    tokio::time::sleep(Duration::from_secs(delay)).await;
                    pending =
                        Some(retry_builder.ok_or_else(|| {
                            anyhow::anyhow!("request no clonable para reintento")
                        })?);
                }
                Err(error) => {
                    if attempt == MAX_RETRIES {
                        return Err(error.into());
                    }
                    let builder = retry_builder.ok_or_else(|| {
                        anyhow::anyhow!("request no clonable tras error transitorio")
                    })?;
                    tokio::time::sleep(Duration::from_secs(1_u64 << attempt)).await;
                    pending = Some(builder);
                }
            }
        }
        bail!("reintentos HTTP agotados")
    }

    pub fn new(region: Region, timeout: Duration) -> Result<Self> {
        let mut headers = HeaderMap::new();
        headers.insert(USER_AGENT, HeaderValue::from_static(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/133.0.0.0 Safari/537.36"
        ));
        headers.insert(ACCEPT, HeaderValue::from_static("*/*"));
        headers.insert(ORIGIN, HeaderValue::from_static("https://pluto.tv"));
        headers.insert(REFERER, HeaderValue::from_static("https://pluto.tv/"));
        let http = Client::builder()
            .connect_timeout(Duration::from_secs(8))
            .timeout(timeout)
            .default_headers(headers)
            .build()?;
        Ok(Self {
            http,
            region,
            session_token: None,
            token_expiry: 0,
            stitcher_url: None,
            stitcher_params: String::new(),
            client_id: Uuid::new_v4().to_string(),
            boot_url: BOOT_URL.to_owned(),
            channels_url: CHANNELS_URL.to_owned(),
            legacy_channels_url: LEGACY_CHANNELS_URL.to_owned(),
            legacy_guide_url: LEGACY_GUIDE_URL.to_owned(),
        })
    }

    pub fn decode_token_expiry(token: &str) -> Result<i64> {
        let parts: Vec<&str> = token.split('.').collect();
        if parts.len() != 3 {
            bail!("Pluto devolvió un JWT mal formado");
        }
        let payload = URL_SAFE_NO_PAD
            .decode(parts[1])
            .or_else(|_| URL_SAFE.decode(parts[1]))
            .context("No se pudo decodificar el payload JWT")?;
        let claims: Value = serde_json::from_slice(&payload)?;
        claims
            .get("exp")
            .and_then(Value::as_i64)
            .ok_or_else(|| anyhow::anyhow!("JWT sin claim exp verificable"))
    }

    /// Requests a new Pluto session. A previous-run JWT is never reused.
    pub async fn boot_fresh_session(&mut self) -> Result<()> {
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
        let request = self
            .http
            .get(&self.boot_url)
            .query(&params)
            .header(
                ACCEPT_LANGUAGE,
                format!("{},es-419,es,en;q=0.1", self.region.language),
            )
            .header("X-Forwarded-For", self.region.forwarded_ip.as_str())
            .timeout(Duration::from_secs(25));
        let response = self
            .send_with_retry(request)
            .await?
            .error_for_status()
            .context("Boot regional Pluto falló")?;
        let data: Value = response
            .json()
            .await
            .context("Respuesta boot Pluto no es JSON")?;
        let token = data
            .get("sessionToken")
            .and_then(Value::as_str)
            .filter(|value| !value.is_empty())
            .ok_or_else(|| anyhow::anyhow!("Pluto no devolvió sessionToken"))?
            .to_owned();
        let stitcher = data
            .pointer("/servers/stitcher")
            .and_then(Value::as_str)
            .filter(|value| !value.is_empty())
            .ok_or_else(|| anyhow::anyhow!("Pluto no devolvió servidor stitcher"))?
            .to_owned();
        let expiry = Self::decode_token_expiry(&token)?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() as i64;
        if expiry <= now + TOKEN_REFRESH_MARGIN_SECONDS as i64 {
            bail!("Pluto devolvió JWT vencido o con menos de 300 segundos de vigencia");
        }
        self.session_token = Some(token);
        self.token_expiry = expiry;
        self.stitcher_url = Some(stitcher);
        self.stitcher_params = data
            .get("stitcherParams")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .to_owned();
        Ok(())
    }

    pub async fn ensure_fresh_session(&mut self) -> Result<()> {
        self.boot_fresh_session().await
    }

    async fn fetch_service_catalog(&mut self, forwarded: bool) -> Result<Vec<Channel>> {
        if self.session_token.is_none() {
            self.boot_fresh_session().await?;
        }
        let token = self
            .session_token
            .clone()
            .ok_or_else(|| anyhow::anyhow!("No existe sessionToken"))?;
        let mut request = self
            .http
            .get(&self.channels_url)
            .query(&[
                ("channelIds", ""),
                ("offset", "0"),
                ("limit", "1000"),
                ("sort", "number:asc"),
            ])
            .bearer_auth(&token)
            .header(ACCEPT, "application/json")
            .header(
                ACCEPT_LANGUAGE,
                format!("{},es-419,es,en;q=0.1", self.region.language),
            )
            .timeout(Duration::from_secs(25));
        if forwarded {
            request = request.header("X-Forwarded-For", self.region.forwarded_ip.as_str());
        }
        let response = self.send_with_retry(request).await?;
        let response = if response.status() == reqwest::StatusCode::UNAUTHORIZED
            || response.status() == reqwest::StatusCode::FORBIDDEN
        {
            self.boot_fresh_session().await?;
            let renewed = self
                .session_token
                .clone()
                .ok_or_else(|| anyhow::anyhow!("Renovación sin JWT"))?;
            let mut retry = self
                .http
                .get(&self.channels_url)
                .query(&[
                    ("channelIds", ""),
                    ("offset", "0"),
                    ("limit", "1000"),
                    ("sort", "number:asc"),
                ])
                .bearer_auth(renewed)
                .header(ACCEPT, "application/json")
                .header(
                    ACCEPT_LANGUAGE,
                    format!("{},es-419,es,en;q=0.1", self.region.language),
                )
                .timeout(Duration::from_secs(25));
            if forwarded {
                retry = retry.header("X-Forwarded-For", self.region.forwarded_ip.as_str());
            }
            self.send_with_retry(retry).await?
        } else {
            response
        };
        let data: Value = response.error_for_status()?.json().await?;
        let rows = data
            .get("data")
            .and_then(Value::as_array)
            .ok_or_else(|| anyhow::anyhow!("Respuesta de catálogo Pluto inválida"))?;
        let mut channels = Vec::new();
        let mut seen = std::collections::HashSet::new();
        for row in rows {
            if let Ok(channel) =
                Channel::from_pluto(row, &self.region.country, &self.region.language)
            {
                if seen.insert(channel.id.clone()) {
                    channels.push(channel);
                }
            }
        }
        Ok(channels)
    }

    async fn get_us_legacy_channels(&mut self, use_forwarded_ip: bool) -> Result<Vec<Channel>> {
        let now = Utc::now()
            .with_minute(0)
            .and_then(|v| v.with_second(0))
            .and_then(|v| v.with_nanosecond(0))
            .context("No se pudo calcular ventana UTC")?;
        for hours in [24_i64, 48_i64] {
            let start = now;
            let stop = now + ChronoDuration::hours(hours);
            let params = [
                ("start", start.format("%Y-%m-%dT%H:00:00Z").to_string()),
                ("stop", stop.format("%Y-%m-%dT%H:00:00Z").to_string()),
                ("sid", Uuid::new_v4().simple().to_string()),
                ("deviceId", Uuid::new_v4().simple().to_string()),
            ];
            let token = self
                .session_token
                .clone()
                .ok_or_else(|| anyhow::anyhow!("No existe JWT para guía US"))?;
            let mut request = self
                .http
                .get(&self.legacy_guide_url)
                .query(&params)
                .bearer_auth(token)
                .header(ACCEPT, "application/json, text/javascript, */*; q=0.01");
            if use_forwarded_ip {
                request = request.header("X-Forwarded-For", self.region.forwarded_ip.as_str());
            }
            let response = self.send_with_retry(request).await?;
            let response = if response.status() == reqwest::StatusCode::UNAUTHORIZED
                || response.status() == reqwest::StatusCode::FORBIDDEN
            {
                self.boot_fresh_session().await?;
                let token = self
                    .session_token
                    .clone()
                    .ok_or_else(|| anyhow::anyhow!("Renovación US sin JWT"))?;
                let mut retry = self
                    .http
                    .get(&self.legacy_guide_url)
                    .query(&params)
                    .bearer_auth(token)
                    .header(ACCEPT, "application/json, text/javascript, */*; q=0.01");
                if use_forwarded_ip {
                    retry = retry.header("X-Forwarded-For", self.region.forwarded_ip.as_str());
                }
                self.send_with_retry(retry).await?
            } else {
                response
            };
            if !response.status().is_success() {
                continue;
            }
            let data: Value = match response.json().await {
                Ok(value) => value,
                Err(_) => continue,
            };
            if let Some(rows) = data.as_array() {
                let mut channels = Vec::new();
                for row in rows {
                    if let Ok(channel) = Channel::from_pluto(row, "US", "en-US") {
                        channels.push(channel);
                    }
                }
                if !channels.is_empty() {
                    return Ok(channels);
                }
            }
        }
        Ok(Vec::new())
    }

    async fn get_us_legacy_catalog(&self, use_forwarded_ip: bool) -> Result<Vec<Channel>> {
        let params = [
            ("sid", Uuid::new_v4().simple().to_string()),
            ("deviceId", Uuid::new_v4().simple().to_string()),
        ];
        let mut request = self
            .http
            .get(&self.legacy_channels_url)
            .query(&params)
            .header(ACCEPT, "application/json, text/javascript, */*; q=0.01");
        if use_forwarded_ip {
            request = request.header("X-Forwarded-For", self.region.forwarded_ip.as_str());
        }
        let data: Value = self
            .send_with_retry(request)
            .await?
            .error_for_status()?
            .json()
            .await?;
        let mut channels = Vec::new();
        if let Some(rows) = data.as_array() {
            for row in rows {
                if let Ok(channel) = Channel::from_pluto(row, "US", "en-US") {
                    channels.push(channel);
                }
            }
        }
        Ok(channels)
    }

    pub async fn get_channels(&mut self) -> Result<Vec<Channel>> {
        if self.session_token.is_none() {
            self.boot_fresh_session().await?;
        }
        let mut channels = self.fetch_service_catalog(true).await?;
        if channels.is_empty() && self.region.code == "us" {
            self.boot_fresh_session().await?;
            channels = self.fetch_service_catalog(false).await?;
            // Match Python's actual fallback priority: try the time-window
            // guide (/v2/channels) before the legacy channels.json catalogue.
            // Each source is attempted with and without the regional forwarded IP.
            if channels.is_empty() {
                for forwarded in [true, false] {
                    if let Ok(found) = self.get_us_legacy_channels(forwarded).await {
                        if !found.is_empty() {
                            channels = found;
                            break;
                        }
                    }
                }
            }
            if channels.is_empty() {
                for forwarded in [true, false] {
                    if let Ok(found) = self.get_us_legacy_catalog(forwarded).await {
                        if !found.is_empty() {
                            channels = found;
                            break;
                        }
                    }
                }
            }
        }
        if channels.is_empty() {
            bail!(
                "{}: Pluto devolvió 0 canales tras todos los fallbacks",
                self.region.code.to_uppercase()
            );
        }
        Ok(channels)
    }

    pub async fn get_normalized_channels(&mut self) -> Result<Vec<NormalizedChannel>> {
        let channels = self.get_channels().await?;
        let mut normalized = Vec::new();
        let mut seen = std::collections::HashSet::new();
        for channel in channels {
            if !seen.insert(channel.id.clone()) {
                continue;
            }
            let stream = self.build_stream_url(&channel.id)?;
            normalized.push(normalize_channel(channel, stream));
        }
        Ok(normalized)
    }

    pub fn build_stream_url(&self, channel_id: &str) -> Result<String> {
        if channel_id.trim().is_empty() {
            bail!("channel_id vacío");
        }
        let token = self
            .session_token
            .as_ref()
            .ok_or_else(|| anyhow::anyhow!("No existe sessionToken"))?;
        let stitcher = self
            .stitcher_url
            .as_ref()
            .ok_or_else(|| anyhow::anyhow!("No existe servidor stitcher"))?;
        let mut url = format!(
            "{}/v2/stitch/hls/channel/{}/master.m3u8?jwt={}&masterJWTPassthrough=true",
            stitcher.trim_end_matches('/'),
            channel_id,
            token
        );
        if !self.stitcher_params.is_empty() {
            url.push('&');
            url.push_str(
                self.stitcher_params
                    .trim_start_matches('?')
                    .trim_start_matches('&'),
            );
        }
        url.push_str(&format!(
            "&country={}&marketingRegion={}&preferredLanguage={}",
            self.region.country, self.region.marketing_region, self.region.language
        ));
        Ok(url)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn retry_after_is_parsed_and_capped() {
        assert_eq!(
            bounded_retry_after(Some("30")),
            Some(MAX_RETRY_AFTER_SECONDS)
        );
        assert_eq!(bounded_retry_after(Some("invalid")), None);
        let date = httpdate::fmt_http_date(SystemTime::now() + Duration::from_secs(3));
        let delay = bounded_retry_after(Some(&date)).unwrap();
        assert!(delay <= 3);
    }

    #[test]
    fn rejects_malformed_or_unverifiable_jwt() {
        assert!(PlutoClient::decode_token_expiry("not-a-jwt").is_err());
        assert!(PlutoClient::decode_token_expiry("a.e30.c").is_err());
    }

    #[tokio::test]
    async fn does_not_retry_non_retryable_client_errors() {
        use wiremock::{Mock, MockServer, ResponseTemplate, matchers::method};

        let server = MockServer::start().await;
        Mock::given(method("GET"))
            .respond_with(ResponseTemplate::new(400))
            .expect(1)
            .mount(&server)
            .await;

        let client = PlutoClient::new(
            crate::regions::get_region("cl").unwrap(),
            Duration::from_secs(5),
        )
        .unwrap();
        let response = client
            .send_with_retry(client.http.get(server.uri()))
            .await
            .unwrap();

        assert_eq!(response.status(), reqwest::StatusCode::BAD_REQUEST);
    }

    #[tokio::test]
    async fn retries_transient_server_errors_with_a_bounded_attempt_count() {
        use wiremock::{Mock, MockServer, ResponseTemplate, matchers::method};

        let server = MockServer::start().await;
        Mock::given(method("GET"))
            .respond_with(ResponseTemplate::new(503))
            .expect(3)
            .mount(&server)
            .await;

        let client = PlutoClient::new(
            crate::regions::get_region("cl").unwrap(),
            Duration::from_secs(5),
        )
        .unwrap();
        let response = client
            .send_with_retry(client.http.get(server.uri()))
            .await
            .unwrap();

        assert_eq!(response.status(), reqwest::StatusCode::SERVICE_UNAVAILABLE);
    }
    #[tokio::test]
    async fn renews_session_once_after_unauthorized_catalog_response() {
        use std::sync::atomic::{AtomicUsize, Ordering};
        use wiremock::{
            Mock, MockServer, Request, Respond, ResponseTemplate,
            matchers::{method, path},
        };

        struct CatalogSequence(AtomicUsize);
        impl Respond for CatalogSequence {
            fn respond(&self, _request: &Request) -> ResponseTemplate {
                if self.0.fetch_add(1, Ordering::SeqCst) == 0 {
                    ResponseTemplate::new(401)
                } else {
                    ResponseTemplate::new(200).set_body_json(serde_json::json!({
                        "data": [{"id": "channel-1", "name": "Canal Uno"}]
                    }))
                }
            }
        }

        let server = MockServer::start().await;
        let expiry = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_secs() as i64
            + 3600;
        let payload = URL_SAFE_NO_PAD.encode(format!(r#"{{"exp":{expiry}}}"#));
        let fresh_token = format!("e30.{payload}.signature");

        Mock::given(method("GET"))
            .and(path("/boot"))
            .respond_with(ResponseTemplate::new(200).set_body_json(serde_json::json!({
                "sessionToken": fresh_token.clone(),
                "servers": {"stitcher": "https://stitcher.test"},
                "stitcherParams": ""
            })))
            .expect(1)
            .mount(&server)
            .await;

        let sequence = CatalogSequence(AtomicUsize::new(0));
        Mock::given(method("GET"))
            .and(path("/channels"))
            .respond_with(sequence)
            .expect(2)
            .mount(&server)
            .await;

        let mut client = PlutoClient::new(
            crate::regions::get_region("cl").unwrap(),
            Duration::from_secs(5),
        )
        .unwrap();
        client.boot_url = format!("{}/boot", server.uri());
        client.channels_url = format!("{}/channels", server.uri());
        client.session_token = Some("old.invalid.token".to_owned());

        let channels = client.fetch_service_catalog(true).await.unwrap();

        assert_eq!(channels.len(), 1);
        assert_eq!(channels[0].id, "channel-1");
        assert_eq!(client.session_token.as_deref(), Some(fresh_token.as_str()));
        assert!(client.token_expiry > expiry - 10);
    }
}
