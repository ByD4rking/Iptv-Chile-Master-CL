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
    hls::{HlsProbeResult, audit_url_detailed},
    playlist::{PlaylistEntry, render_m3u, render_worldwide_m3u},
    preservation::{
        PreservationRecord, apply_reference_metadata, preserve_previous_channels,
        preserve_previous_order,
    },
    regions::{Region, all_regions},
    validation::{
        enforce_previous_catalog_floor, validate_fresh_jwt_urls, validate_playlist_content,
        validate_playlist_content_allow_duplicate_urls,
    },
};

#[derive(Debug, Clone)]
pub struct RegionRun {
    pub code: String,
    pub channel_count: usize,
    pub preserved_channels: usize,
    pub playlist: String,
    pub entries: Vec<PlaylistEntry>,
    pub minimum_jwt_expiry: i64,
    audit_channels: Vec<AuditChannel>,
    preverified_hls: BTreeMap<String, HlsProbeResult>,
}

#[derive(Debug, Clone)]
pub struct FullRun {
    pub regions: Vec<RegionRun>,
    pub total_channels: usize,
    pub health: HealthAuditSummary,
    pub latam_playlist: String,
    pub worldwide_playlist: String,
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
    let region_priority = ["cl", "mx", "ar", "es", "br", "us"];
    completed.sort_by_key(|run| {
        region_priority
            .iter()
            .position(|code| *code == run.code.as_str())
            .map(|index| (0usize, index, run.code.clone()))
            .unwrap_or_else(|| (1usize, 0usize, run.code.clone()))
    });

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
    let preverified: BTreeMap<String, HlsProbeResult> = completed
        .iter()
        .flat_map(|region| region.preverified_hls.iter())
        .map(|(url, result)| (url.clone(), result.clone()))
        .collect();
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

    let (latam_playlist, worldwide_playlist) = build_aggregate_playlists(&completed)?;
    Ok(FullRun {
        regions: completed,
        total_channels,
        health,
        latam_playlist,
        worldwide_playlist,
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
        .map(|item| {
            let mut channel = item.channel.clone();
            channel.country = client.region.country.clone();
            channel.region = client.region.code.to_uppercase();
            channel.language = client.region.language.clone();
            PlaylistEntry {
                channel,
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
            }
        })
        .collect();

    let preverified_hls = add_verified_candidates(&client, &mut entries).await;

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
    // Python's worldwide renderer uses the configured source market for every
    // channel, including entries restored from the preservation snapshot.
    for entry in &mut entries {
        entry.channel.country = client.region.country.clone();
        entry.channel.region = client.region.code.to_uppercase();
        entry.channel.language = client.region.language.clone();
    }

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
        entries,
        minimum_jwt_expiry,
        audit_channels,
        preverified_hls,
    })
}

async fn add_verified_candidates(
    client: &PlutoClient,
    entries: &mut Vec<PlaylistEntry>,
) -> BTreeMap<String, HlsProbeResult> {
    let candidates: &[(&str, &str, &str)] = match client.region.code.as_str() {
        "cl" => &[
            ("Nikita", "6ae9d1faa0c7adad77acf7e4", "Series"),
            ("Nip/Tuck", "6ae9d256d2ae5a36b3d3103d", "Series"),
            ("Third Watch", "6ae9d288aae217e85689f5e1", "Series"),
            ("The First 48", "6ad9003ec7dcaeb9825ded70", "Investigación"),
            ("Crime 360", "6ad9015156079f3c4aa1df01", "Investigación"),
            ("TNA Wrestling", "62ea4dadce395f0007086df2", "Deportes"),
            ("DAZN Combat", "64df7a9a44fe100009b6ac5a", "Deportes"),
            (
                "Nickelodeon Clásico",
                "5ddd7c348520b40009c347e2",
                "Infantil",
            ),
            ("Pluto TV Cine Acción", "670edb8149c4060008e3aec8", "Cine"),
            ("Pluto TV Cine Estelar", "670ed8dfc7626f000884c3a8", "Cine"),
        ],
        "mx" | "ar" => &[
            ("DAZN Combat", "64df7a9a44fe100009b6ac5a", "Deportes"),
            (
                "Nickelodeon Clásico",
                "5ddd7c348520b40009c347e2",
                "Infantil",
            ),
            ("Pluto TV Cine Acción", "670edb8149c4060008e3aec8", "Cine"),
            ("Pluto TV Cine Estelar", "670ed8dfc7626f000884c3a8", "Cine"),
        ],
        _ => &[],
    };
    let mut existing_ids: HashSet<String> = entries
        .iter()
        .map(|entry| entry.channel.id.clone())
        .collect();
    let mut verified = BTreeMap::new();
    let mut seen_urls: HashSet<String> = entries
        .iter()
        .map(|entry| entry.stream_url.clone())
        .collect();

    for (name, id, category) in candidates {
        if existing_ids.contains(*id) {
            continue;
        }
        let stream = match client.build_stream_url(id) {
            Ok(url) if seen_urls.insert(url.clone()) => url,
            _ => continue,
        };
        match audit_url_detailed(&stream).await {
            Ok(result) => {
                let channel = Channel {
                    id: (*id).to_owned(),
                    name: (*name).to_owned(),
                    slug: String::new(),
                    description: String::new(),
                    number: None,
                    category: (*category).to_owned(),
                    logo: format!("https://images.pluto.tv/channels/{id}/colorLogoPNG.png"),
                    country: client.region.country.clone(),
                    region: client.region.code.to_uppercase(),
                    language: client.region.language.clone(),
                };
                existing_ids.insert((*id).to_owned());
                entries.push(PlaylistEntry {
                    channel,
                    stream_url: stream.clone(),
                    group_title: (*category).to_owned(),
                    logo_url: format!("https://images.pluto.tv/channels/{id}/colorLogoPNG.png"),
                });
                verified.insert(stream, result);
            }
            Err(error) => {
                tracing::warn!(region = %client.region.code, channel = %name, id = %id, error = %error, "verified candidate omitted: HLS probe failed");
            }
        }
    }
    verified
}

fn build_aggregate_playlists(regions: &[RegionRun]) -> Result<(String, String)> {
    let output_dir = repository_root()
        .join("pluto")
        .join("output")
        .join("playlists");
    let old_latam = read_optional_reference(&output_dir.join("pluto_latam.m3u"))?;
    let old_world = read_optional_reference(&output_dir.join("pluto_all.m3u"))?;
    build_aggregate_playlists_from_references(regions, &old_latam, &old_world)
}

fn build_aggregate_playlists_from_references(
    regions: &[RegionRun],
    old_latam: &str,
    old_world: &str,
) -> Result<(String, String)> {
    const EXCLUDED: &[&str] = &[
        "6ae9d1faa0c7adad77acf7e4",
        "6ae9d256d2ae5a36b3d3103d",
        "6ae9d288aae217e85689f5e1",
        "6ad9003ec7dcaeb9825ded70",
        "6ad9015156079f3c4aa1df01",
        "62ea4dadce395f0007086df2",
        "64df7a9a44fe100009b6ac5a",
    ];
    let by_code: BTreeMap<&str, &RegionRun> =
        regions.iter().map(|run| (run.code.as_str(), run)).collect();
    let mut latam = Vec::new();
    let mut ids = HashSet::new();
    for code in ["mx", "cl", "ar"] {
        let run = by_code
            .get(code)
            .ok_or_else(|| anyhow::anyhow!("LATAM: falta catálogo fresco {code}"))?;
        for entry in &run.entries {
            if EXCLUDED.contains(&entry.channel.id.as_str()) {
                continue;
            }
            // Python's LATAM aggregator deduplicates by channel ID, not URL.
            // Distinct channel IDs sharing a stream must remain represented.
            if ids.insert(entry.channel.id.clone()) {
                latam.push(entry.clone());
            }
        }
    }
    if latam.is_empty() {
        bail!("LATAM: no hay canales válidos");
    }
    let old_count = old_latam
        .lines()
        .filter(|line| line.starts_with("#EXTINF:"))
        .count();
    enforce_previous_catalog_floor(old_count, latam.len()).context("LATAM: catálogo parcial")?;
    latam = preserve_previous_order(old_latam, latam, false);
    let latam_content = render_m3u(&latam)?;
    validate_playlist_content_allow_duplicate_urls(&latam_content, latam.len())?;

    let mut codes: Vec<String> = regions.iter().map(|run| run.code.clone()).collect();
    let priority = ["cl", "mx", "ar", "es", "br", "us"];
    codes.sort_by_key(|code| {
        priority
            .iter()
            .position(|item| *item == code.as_str())
            .map(|i| (0usize, i, code.clone()))
            .unwrap_or_else(|| (1usize, 0usize, code.clone()))
    });
    let mut worldwide = Vec::new();
    let mut world_ids = HashSet::new();
    let mut world_urls = HashSet::new();
    for code in codes {
        let run = by_code
            .get(code.as_str())
            .ok_or_else(|| anyhow::anyhow!("ALL: falta catálogo fresco {code}"))?;
        for entry in &run.entries {
            if world_ids.contains(&entry.channel.id) || world_urls.contains(&entry.stream_url) {
                continue;
            }
            let mut item = entry.clone();
            item.channel.region = code.to_uppercase();
            world_ids.insert(item.channel.id.clone());
            world_urls.insert(item.stream_url.clone());
            worldwide.push(item);
        }
    }
    if worldwide.is_empty() {
        bail!("ALL: no hay canales válidos");
    }
    let old_count = old_world
        .lines()
        .filter(|line| line.starts_with("#EXTINF:"))
        .count();
    enforce_previous_catalog_floor(old_count, worldwide.len()).context("ALL: catálogo parcial")?;
    worldwide = preserve_previous_order(old_world, worldwide, false);
    let world_content = render_worldwide_m3u(&worldwide)?;
    validate_playlist_content(&world_content, worldwide.len())?;
    Ok((latam_content, world_content))
}

fn read_optional_reference(path: &std::path::Path) -> Result<String> {
    match fs::read_to_string(path) {
        Ok(value) => Ok(value),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(String::new()),
        Err(error) => Err(error).with_context(|| format!("leer referencia {}", path.display())),
    }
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

    fn test_region_run(code: &str, country: &str, rows: &[(&str, &str, &str)]) -> RegionRun {
        let entries = rows
            .iter()
            .map(|(id, name, stream)| PlaylistEntry {
                channel: Channel {
                    id: (*id).to_owned(),
                    name: (*name).to_owned(),
                    slug: String::new(),
                    description: String::new(),
                    number: None,
                    category: "Series".to_owned(),
                    logo: format!("https://images.pluto.tv/channels/{id}/colorLogoPNG.png"),
                    country: country.to_owned(),
                    region: code.to_uppercase(),
                    language: (if code == "cl" {
                        "es-CL"
                    } else if code == "mx" {
                        "es-MX"
                    } else {
                        "es-AR"
                    })
                    .to_owned(),
                },
                stream_url: (*stream).to_owned(),
                group_title: "Series".to_owned(),
                logo_url: format!("https://images.pluto.tv/channels/{id}/colorLogoPNG.png"),
            })
            .collect::<Vec<_>>();
        RegionRun {
            code: code.to_owned(),
            channel_count: entries.len(),
            preserved_channels: 0,
            playlist: String::new(),
            entries,
            minimum_jwt_expiry: 0,
            audit_channels: Vec::new(),
            preverified_hls: BTreeMap::new(),
        }
    }

    #[test]
    fn aggregates_keep_python_latam_exclusions_order_and_worldwide_source_metadata() {
        let regions = vec![
            test_region_run(
                "mx",
                "MX",
                &[
                    ("mx-only", "Canal México", "https://cdn.test/mx.m3u8"),
                    ("shared", "Canal Compartido", "https://cdn.test/shared.m3u8"),
                    (
                        "6ae9d1faa0c7adad77acf7e4",
                        "Nikita",
                        "https://cdn.test/nikita.m3u8",
                    ),
                ],
            ),
            test_region_run(
                "cl",
                "CL",
                &[
                    ("cl-only", "Canal Chile", "https://cdn.test/cl.m3u8"),
                    (
                        "shared",
                        "Canal Compartido",
                        "https://cdn.test/shared-cl.m3u8",
                    ),
                    (
                        "cl-url-duplicate",
                        "URL duplicada",
                        "https://cdn.test/mx.m3u8",
                    ),
                ],
            ),
            test_region_run(
                "ar",
                "AR",
                &[("ar-only", "Canal Argentina", "https://cdn.test/ar.m3u8")],
            ),
        ];
        let old_latam = "#EXTM3U\n#EXTINF:-1 tvg-id=\"cl-only\" tvg-name=\"Canal Chile\",Canal Chile\nhttps://old.test/cl.m3u8\n#EXTINF:-1 tvg-id=\"mx-only\" tvg-name=\"Canal México\",Canal México\nhttps://old.test/mx.m3u8\n";
        let (latam, worldwide) =
            build_aggregate_playlists_from_references(&regions, old_latam, "").unwrap();

        assert_eq!(latam.matches("#EXTINF:").count(), 5);
        assert!(!latam.contains("tvg-id=\"6ae9d1faa0c7adad77acf7e4\""));
        assert!(latam.contains("tvg-id=\"cl-url-duplicate\""));
        assert!(
            latam.find("tvg-id=\"cl-only\"").unwrap() < latam.find("tvg-id=\"mx-only\"").unwrap()
        );
        assert_eq!(worldwide.matches("#EXTINF:").count(), 5);
        assert!(worldwide.contains("tvg-id=\"6ae9d1faa0c7adad77acf7e4\""));
        assert!(worldwide.contains("tvg-id=\"cl-only\" tvg-name=\"Canal Chile\""));
        assert!(worldwide.contains("tvg-country=\"CL\" tvg-region=\"CL\""));
        assert!(worldwide.contains("tvg-country=\"MX\" tvg-region=\"MX\""));
        assert!(worldwide.contains("tvg-country=\"AR\" tvg-region=\"AR\""));
    }

    #[test]
    fn aggregate_catalog_floor_rejects_a_partial_candidate() {
        let regions = vec![
            test_region_run("mx", "MX", &[("mx", "México", "https://cdn.test/mx.m3u8")]),
            test_region_run("cl", "CL", &[("cl", "Chile", "https://cdn.test/cl.m3u8")]),
            test_region_run(
                "ar",
                "AR",
                &[("ar", "Argentina", "https://cdn.test/ar.m3u8")],
            ),
        ];
        let old = "#EXTM3U\n#EXTINF:-1 tvg-id=\"old-1\" tvg-name=\"Uno\",Uno\nhttps://old.test/1.m3u8\n#EXTINF:-1 tvg-id=\"old-2\" tvg-name=\"Dos\",Dos\nhttps://old.test/2.m3u8\n#EXTINF:-1 tvg-id=\"old-3\" tvg-name=\"Tres\",Tres\nhttps://old.test/3.m3u8\n#EXTINF:-1 tvg-id=\"old-4\" tvg-name=\"Cuatro\",Cuatro\nhttps://old.test/4.m3u8\n#EXTINF:-1 tvg-id=\"old-5\" tvg-name=\"Cinco\",Cinco\nhttps://old.test/5.m3u8\n#EXTINF:-1 tvg-id=\"old-6\" tvg-name=\"Seis\",Seis\nhttps://old.test/6.m3u8\n#EXTINF:-1 tvg-id=\"old-7\" tvg-name=\"Siete\",Siete\nhttps://old.test/7.m3u8\n#EXTINF:-1 tvg-id=\"old-8\" tvg-name=\"Ocho\",Ocho\nhttps://old.test/8.m3u8\n";
        assert!(build_aggregate_playlists_from_references(&regions, old, "").is_err());
    }
}
