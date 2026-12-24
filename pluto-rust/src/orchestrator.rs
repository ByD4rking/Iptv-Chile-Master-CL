//! Full-catalogue, non-publishing regional orchestration.
//! Each market gets an independent Pluto client and a freshly bootstrapped JWT.
//! Results remain in memory; this module never writes playlists or publishes.

use anyhow::{Context, Result, bail};
use futures::{StreamExt, stream};
use std::{
    collections::{BTreeMap, HashSet},
    fs,
    path::PathBuf,
    time::Duration,
};

use crate::{
    catalog::Channel,
    client::PlutoClient,
    config::RuntimeConfig,
    health::{AuditChannel, HealthAuditSummary, audit_channels},
    playlist::{PlaylistEntry, render_m3u},
    preservation::{
        PreservationRecord, apply_reference_metadata, preserve_previous_channels,
        preserve_previous_order,
    },
    regions::{Region, all_regions},
    validation::{
        enforce_previous_catalog_floor, validate_fresh_jwt_urls, validate_playlist_content,
    },
};

#[derive(Debug, Clone)]
pub struct RegionRun {
    pub code: String,
    pub channel_count: usize,
    pub preserved_channels: usize,
    pub playlist: String,
    pub minimum_jwt_expiry: i64,
    audit_channels: Vec<AuditChannel>,
}

#[derive(Debug, Clone)]
pub struct FullRun {
    pub regions: Vec<RegionRun>,
    pub total_channels: usize,
    pub health: HealthAuditSummary,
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
    let audit: Vec<AuditChannel> = completed
        .iter()
        .flat_map(|region| region.audit_channels.iter().cloned())
        .collect();

    // Read the Python production history as a baseline, but write the candidate
    // snapshot only to a unique temporary file. The production output is read-only.
    let output_dir = repository_root().join("pluto").join("output");
    let production_history = output_dir.join("health").join("streams.json");
    let candidate_history =
        std::env::temp_dir().join(format!("pluto-rust-health-{}.json", uuid::Uuid::new_v4()));
    if production_history.is_file() {
        fs::copy(&production_history, &candidate_history).with_context(|| {
            format!(
                "copiar historial de referencia {}",
                production_history.display()
            )
        })?;
    }
    let preverified = BTreeMap::new();
    let health_result = audit_channels(
        &audit,
        config.max_concurrent_hls_probes,
        &candidate_history,
        &preverified,
    )
    .await;
    let _ = fs::remove_file(&candidate_history);
    let (_history, health) = health_result.context("auditoría HLS integral de los 30 mercados")?;
    if !health.verification_complete || health.checked != audit.len() {
        bail!(
            "HLS incompleto: {} de {} identidades verificadas",
            health.checked,
            audit.len()
        );
    }
    // Match Python: verified-but-failing streams remain visible in health
    // history; publication is blocked by material regressions/new failures,
    // not by every long-standing failure.
    if !health.publication_guard.ok {
        bail!(
            "PUBLICATION GUARD bloqueó el candidato: {}",
            health.publication_guard.reasons.join("; ")
        );
    }

    Ok(FullRun {
        regions: completed,
        total_channels,
        health,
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

    let mut entries: Vec<PlaylistEntry> = channels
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

    // Reuse only this repository's previous regional playlist and JSON
    // snapshot. Both are read-only inputs; this candidate never writes to output.
    let output_dir = repository_root().join("pluto").join("output");
    let previous_path = output_dir
        .join("playlists")
        .join(format!("pluto_{code}.m3u"));
    let previous_m3u = match fs::read_to_string(&previous_path) {
        Ok(content) => content,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => String::new(),
        Err(error) => {
            return Err(error)
                .with_context(|| format!("leer referencia regional {}", previous_path.display()));
        }
    };
    entries = apply_reference_metadata(&previous_m3u, entries);

    let state_path = output_dir
        .join("regional")
        .join(format!("channels_{code}.json"));
    let previous_state = load_preservation_state(&state_path)?;
    let (preserved_entries, _next_state, preserved_count) =
        preserve_previous_channels(&previous_m3u, &previous_state, entries, |channel_id| {
            client.build_stream_url(channel_id)
        })
        .with_context(|| format!("{}: preservar canales temporalmente omitidos", code))?;
    entries = preserve_previous_order(&previous_m3u, preserved_entries, true);

    let previous_count = previous_m3u
        .lines()
        .filter(|line| line.starts_with("#EXTINF:"))
        .count();
    enforce_previous_catalog_floor(previous_count, entries.len()).with_context(|| {
        format!(
            "{}: protección frente a catálogo catastróficamente parcial",
            code
        )
    })?;

    let mut channel_ids = HashSet::new();
    for entry in &entries {
        if entry.channel.id.trim().is_empty() || !channel_ids.insert(entry.channel.id.clone()) {
            bail!(
                "{}: ID de canal vacío o duplicado: {}",
                code,
                entry.channel.id
            );
        }
    }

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

    let audit_channels = entries
        .iter()
        .map(|entry| AuditChannel {
            health_key: format!("{}:{}", code, entry.channel.id),
            name: entry.channel.name.clone(),
            category: entry.group_title.clone(),
            stream_url: entry.stream_url.clone(),
        })
        .collect();

    Ok(RegionRun {
        code,
        channel_count: entries.len(),
        preserved_channels: preserved_count,
        playlist,
        minimum_jwt_expiry,
        audit_channels,
    })
}

fn repository_root() -> PathBuf {
    let current = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    if current.join("pluto-rust").is_dir() {
        current
    } else if current.file_name().is_some_and(|name| name == "pluto-rust") {
        current.parent().unwrap_or(&current).to_path_buf()
    } else {
        current
    }
}

/// Read Python's persisted per-region channel snapshot without mutating it.
/// The JSON list is converted to the Rust preservation state model.
fn load_preservation_state(path: &std::path::Path) -> Result<BTreeMap<String, PreservationRecord>> {
    let bytes = match fs::read(path) {
        Ok(bytes) => bytes,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(BTreeMap::new()),
        Err(error) => {
            return Err(error).with_context(|| format!("leer estado regional {}", path.display()));
        }
    };
    let value: serde_json::Value =
        serde_json::from_slice(&bytes).with_context(|| format!("parsear {}", path.display()))?;
    let rows = value
        .as_array()
        .ok_or_else(|| anyhow::anyhow!("estado regional no es una lista: {}", path.display()))?;
    let mut state = BTreeMap::new();
    for row in rows {
        let id = row
            .get("id")
            .and_then(serde_json::Value::as_str)
            .filter(|id| !id.trim().is_empty())
            .ok_or_else(|| anyhow::anyhow!("registro regional sin ID en {}", path.display()))?
            .to_owned();
        let channel: Channel = serde_json::from_value(row.clone())
            .with_context(|| format!("canal {id} inválido en {}", path.display()))?;
        let group_title = row
            .get("category")
            .and_then(serde_json::Value::as_str)
            .unwrap_or_default()
            .to_owned();
        let logo_url = row
            .get("logo")
            .and_then(serde_json::Value::as_str)
            .unwrap_or_default()
            .to_owned();
        let consecutive_absences = row
            .get("consecutive_absences")
            .and_then(serde_json::Value::as_u64)
            .unwrap_or(0)
            .min(u32::MAX as u64) as u32;
        state.insert(
            id,
            PreservationRecord {
                channel,
                group_title,
                logo_url,
                consecutive_absences,
            },
        );
    }
    Ok(state)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loads_python_regional_snapshot_into_preservation_state() {
        let directory = tempfile::tempdir().unwrap();
        let path = directory.path().join("channels_cl.json");
        fs::write(
            &path,
            r#"[{
                "id":"channel-1",
                "name":"Canal Uno",
                "category":"Competencia",
                "logo":"https://images.test/logo.png",
                "consecutive_absences":2
            }]"#,
        )
        .unwrap();

        let state = load_preservation_state(&path).unwrap();
        assert_eq!(state.len(), 1);
        let record = &state["channel-1"];
        assert_eq!(record.channel.name, "Canal Uno");
        assert_eq!(record.group_title, "Competencia");
        assert_eq!(record.logo_url, "https://images.test/logo.png");
        assert_eq!(record.consecutive_absences, 2);
    }

    #[test]
    fn missing_python_regional_snapshot_starts_with_empty_state() {
        let directory = tempfile::tempdir().unwrap();
        let path = directory.path().join("missing.json");
        assert!(load_preservation_state(&path).unwrap().is_empty());
    }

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
