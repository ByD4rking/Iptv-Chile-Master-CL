//! Full-catalogue, non-publishing regional orchestration.
//! Each market gets an independent Pluto client and a freshly bootstrapped JWT.
//! Results remain in memory; this module never writes playlists or publishes.

use anyhow::{Context, Result, bail};
use futures::{StreamExt, stream};
use std::collections::HashSet;
use std::time::Duration;

use crate::{
    client::PlutoClient,
    config::RuntimeConfig,
    playlist::{PlaylistEntry, render_m3u},
    regions::{Region, all_regions},
    validation::{validate_fresh_jwt_urls, validate_playlist_content},
};

#[derive(Debug, Clone)]
pub struct RegionRun {
    pub code: String,
    pub channel_count: usize,
    pub playlist: String,
    pub minimum_jwt_expiry: i64,
}

#[derive(Debug, Clone)]
pub struct FullRun {
    pub regions: Vec<RegionRun>,
    pub total_channels: usize,
}

/// Fetch and validate all configured markets without touching production files.
/// A single regional failure fails the whole run; partial success is not returned.
pub async fn run_all_regions(config: &RuntimeConfig) -> Result<FullRun> {
    let regions = all_regions();
    if regions.len() != 30 {
        bail!(
            "Se esperaban exactamente 30 mercados Pluto; configurados: {}",
            regions.len()
        );
    }
    let expected: HashSet<String> = regions.iter().map(|r| r.code.clone()).collect();
    if expected.len() != regions.len() {
        bail!("Hay códigos de región duplicados en la configuración Pluto");
    }

    let timeout = config.request_timeout;
    let workers = config.max_concurrent_regions.max(1);
    let results: Vec<Result<RegionRun>> = stream::iter(
        regions
            .into_iter()
            .map(|region| async move { run_region(region, timeout).await }),
    )
    .buffer_unordered(workers)
    .collect()
    .await;

    let mut completed = Vec::with_capacity(results.len());
    for result in results {
        completed.push(result?);
    }
    completed.sort_by(|a, b| a.code.cmp(&b.code));

    let actual: HashSet<String> = completed.iter().map(|r| r.code.clone()).collect();
    if actual != expected || completed.len() != 30 {
        bail!(
            "Ejecución integral incompleta: {}/30 mercados",
            completed.len()
        );
    }
    let total_channels = completed.iter().map(|r| r.channel_count).sum();
    Ok(FullRun {
        regions: completed,
        total_channels,
    })
}

async fn run_region(region: Region, timeout: Duration) -> Result<RegionRun> {
    let code = region.code.clone();
    let mut client = PlutoClient::new(region.clone(), timeout)
        .with_context(|| format!("{}: crear cliente regional", code))?;
    // Always request a new session for this run; never reuse an earlier JWT.
    client
        .ensure_fresh_session()
        .await
        .with_context(|| format!("{}: obtener JWT regional nuevo", code))?;
    let channels = client
        .get_normalized_channels()
        .await
        .with_context(|| format!("{}: obtener catálogo y URLs firmadas", code))?;
    if channels.is_empty() {
        bail!("{}: catálogo vacío", code);
    }

    let entries: Vec<PlaylistEntry> = channels
        .iter()
        .map(|item| PlaylistEntry {
            channel: item.channel.clone(),
            stream_url: item.stream.clone(),
            group_title: item.category.clone(),
            logo_url: if item.channel.logo.is_empty() {
                format!(
                    "https://images.pluto.tv/channels/{}/colorLogoPNG.png",
                    item.channel.id
                )
            } else {
                item.channel.logo.clone()
            },
        })
        .collect();

    let urls: Vec<String> = entries
        .iter()
        .map(|entry| entry.stream_url.clone())
        .collect();
    let unique_urls: HashSet<&str> = urls.iter().map(String::as_str).collect();
    if unique_urls.len() != urls.len() {
        bail!(
            "{}: URLs firmadas duplicadas entre canales; se detiene para no perder alternativas",
            code
        );
    }
    let playlist = render_m3u(&entries).with_context(|| format!("{}: renderizar M3U", code))?;
    let rendered = validate_playlist_content(&playlist, entries.len())
        .with_context(|| format!("{}: validar M3U", code))?;
    if rendered != entries.len() {
        bail!(
            "{}: M3U incompleta: {} de {} canales",
            code,
            rendered,
            entries.len()
        );
    }
    let now = chrono::Utc::now().timestamp();
    let minimum_jwt_expiry = validate_fresh_jwt_urls(&urls, now, 300)
        .with_context(|| format!("{}: validar JWT recién emitidos", code))?;

    Ok(RegionRun {
        code,
        channel_count: entries.len(),
        playlist,
        minimum_jwt_expiry,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn configured_markets_are_exactly_thirty_and_unique() {
        let regions = all_regions();
        let codes: HashSet<_> = regions.iter().map(|region| region.code.as_str()).collect();
        assert_eq!(regions.len(), 30);
        assert_eq!(codes.len(), 30);
        for required in ["cl", "mx", "ar", "br", "us", "es"] {
            assert!(codes.contains(required), "falta mercado {required}");
        }
    }

    #[test]
    fn default_concurrency_is_bounded() {
        let config = RuntimeConfig::default();
        assert!(config.max_concurrent_regions >= 1);
        assert!(config.max_concurrent_regions <= 3);
    }
}
