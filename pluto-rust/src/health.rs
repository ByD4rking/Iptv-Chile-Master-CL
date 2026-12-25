//! Health history and publication safety primitives ported from Python.
//!
//! This module deliberately does not decide that a failed channel should be
//! deleted. It records health state and exposes a fail-closed publication guard.

use crate::hls::{HlsAudit, HlsProbeResult, audit_url_with_confirmations_detailed};
use anyhow::{Context, Result, bail};
use futures::{StreamExt, stream};
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, HashMap, HashSet},
    fs,
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

pub const MAX_COOLDOWN_SECONDS: u64 = 6 * 60 * 60;
pub const FAILURE_COOLDOWN_THRESHOLD: u32 = 5;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct HealthRecord {
    pub ok: bool,
    #[serde(default)]
    pub message: String,
    #[serde(default)]
    pub latency_ms: Option<u64>,
    #[serde(default)]
    pub attempts: u32,
    #[serde(default)]
    pub consecutive_failures: u32,
    #[serde(default)]
    pub health_score: u8,
    #[serde(default)]
    pub cooldown_seconds: u64,
    #[serde(default)]
    pub cooldown_until: u64,
    #[serde(default)]
    pub state: String,
    #[serde(default)]
    pub channel_name: String,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub audio_tracks: Vec<crate::hls::HlsTrack>,
    #[serde(default)]
    pub subtitle_tracks: Vec<crate::hls::HlsTrack>,
    #[serde(default)]
    pub closed_caption_tracks: Vec<crate::hls::HlsTrack>,
    #[serde(default)]
    pub previous_checked_at: u64,
    #[serde(default)]
    pub checked_at: u64,
}

pub type HealthHistory = BTreeMap<String, HealthRecord>;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PublicationGuard {
    pub ok: bool,
    pub checked: usize,
    pub regressions: usize,
    pub new_failures: usize,
    pub regression_limit: usize,
    pub new_failure_limit: usize,
    pub reasons: Vec<String>,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct AuditCounts {
    pub checked: usize,
    pub regressions: usize,
    pub new_failures: usize,
}

pub fn unix_now() -> Result<u64> {
    Ok(SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .context("system clock is before UNIX epoch")?
        .as_secs())
}

pub fn cooldown_seconds(consecutive_failures: u32) -> u64 {
    if consecutive_failures < FAILURE_COOLDOWN_THRESHOLD {
        return 0;
    }
    let exponent = (consecutive_failures - FAILURE_COOLDOWN_THRESHOLD).min(8);
    60_u64
        .saturating_mul(1_u64 << exponent)
        .min(MAX_COOLDOWN_SECONDS)
}

/// Bounded diagnostic score; it must never be used as a channel deletion rule.
pub fn health_score(
    current_ok: bool,
    latency_ms: Option<u64>,
    previous_ok: Option<bool>,
    consecutive_failures: u32,
) -> u8 {
    let stability = if current_ok {
        100.0
    } else {
        (100_i32 - (consecutive_failures.min(5) as i32 * 20)).max(0) as f64
    };
    let latency = match latency_ms {
        None if current_ok => 100.0,
        None => 0.0,
        Some(ms) if ms <= 250 => 100.0,
        Some(ms) if ms <= 500 => 85.0,
        Some(ms) if ms <= 1_000 => 70.0,
        Some(ms) if ms <= 2_000 => 50.0,
        Some(_) => 25.0,
    };
    let continuity = if current_ok { 100.0 } else { 20.0 };
    let recent = if current_ok { 100.0 } else { 0.0 };
    let consistency = match previous_ok {
        Some(previous) if previous == current_ok => 100.0,
        Some(_) => 60.0,
        None => 60.0,
    };
    let score =
        stability * 0.35 + continuity * 0.25 + latency * 0.15 + recent * 0.15 + consistency * 0.10;
    score.round_ties_even().clamp(0.0, 100.0) as u8
}

/// Match Python publication_guard thresholds. Existing failures are not
/// treated as regressions unless the caller has evidence they are new.
pub fn publication_guard(counts: AuditCounts) -> PublicationGuard {
    let regression_limit = 8.max(((counts.checked as f64) * 0.005).ceil() as usize);
    let new_failure_limit = 3.max(((counts.checked as f64) * 0.002).ceil() as usize);
    let mut reasons = Vec::new();
    if counts.regressions > regression_limit {
        reasons.push(format!(
            "{} canales pasaron de saludables a fallidos (límite {})",
            counts.regressions, regression_limit
        ));
    }
    if counts.new_failures > new_failure_limit {
        reasons.push(format!(
            "{} canales nuevos fallan HLS (límite {})",
            counts.new_failures, new_failure_limit
        ));
    }
    PublicationGuard {
        ok: reasons.is_empty(),
        checked: counts.checked,
        regressions: counts.regressions,
        new_failures: counts.new_failures,
        regression_limit,
        new_failure_limit,
        reasons,
    }
}

pub fn load_history(path: &Path) -> Result<HealthHistory> {
    if !path.exists() {
        return Ok(BTreeMap::new());
    }
    let bytes =
        fs::read(path).with_context(|| format!("reading health history {}", path.display()))?;
    serde_json::from_slice(&bytes)
        .with_context(|| format!("parsing health history {}", path.display()))
}

/// Atomic replacement prevents a cancelled run from leaving truncated history.
pub fn save_history(path: &Path, history: &HealthHistory) -> Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).with_context(|| format!("creating {}", parent.display()))?;
    }
    let temp = path.with_extension("json.tmp");
    let bytes = serde_json::to_vec_pretty(history).context("serializing health history")?;
    fs::write(&temp, bytes).with_context(|| format!("writing {}", temp.display()))?;
    fs::rename(&temp, path).with_context(|| format!("atomically replacing {}", path.display()))
}

#[derive(Debug, Clone)]
pub struct AuditChannel {
    pub health_key: String,
    pub name: String,
    pub category: String,
    pub stream_url: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct HealthAuditSummary {
    pub checked: usize,
    pub channel_entries: usize,
    pub unique_streams: usize,
    pub probed_urls: usize,
    pub reused_preverified_urls: usize,
    pub verification_complete: bool,
    pub ok: usize,
    pub failed: usize,
    pub regressions: usize,
    pub recoveries: usize,
    pub new_failures: usize,
    pub publication_guard: PublicationGuard,
}

#[derive(Debug, Clone)]
struct StreamResult {
    ok: bool,
    message: String,
    attempts: u32,
    latency_ms: Option<u64>,
    tracks: Option<HlsAudit>,
}

/// Audits every unique signed URL once, fans the result out to per-channel
/// history keys, and persists the complete snapshot atomically. A JWT change
/// changes the URL key, so no stale preverified result can be reused.
pub async fn audit_channels(
    channels: &[AuditChannel],
    workers: usize,
    history_path: &Path,
    preverified: &BTreeMap<String, HlsProbeResult>,
) -> Result<(HealthHistory, HealthAuditSummary)> {
    let mut by_stream: BTreeMap<String, Vec<&AuditChannel>> = BTreeMap::new();
    let mut identities = HashSet::new();
    for (index, channel) in channels.iter().enumerate() {
        let url = channel.stream_url.trim();
        if url.is_empty() {
            bail!(
                "HLS audit incompleto: canal {} ({}) no tiene URL",
                index + 1,
                if channel.name.is_empty() {
                    &channel.health_key
                } else {
                    &channel.name
                }
            );
        }
        if channel.health_key.trim().is_empty() {
            bail!(
                "HLS audit incompleto: canal {} no tiene health_key",
                index + 1
            );
        }
        if !identities.insert(channel.health_key.clone()) {
            bail!(
                "HLS audit incompleto: identidad duplicada {}",
                channel.health_key
            );
        }
        by_stream.entry(url.to_owned()).or_default().push(channel);
    }

    let old = load_history(history_path)?;
    let unique_urls: Vec<String> = by_stream.keys().cloned().collect();
    let pending: Vec<String> = unique_urls
        .iter()
        .filter(|url| !preverified.contains_key(*url))
        .cloned()
        .collect();
    let concurrency = workers.max(1);
    let probed: HashMap<String, StreamResult> =
        stream::iter(pending.into_iter().map(|url| async move {
            let result = audit_url_with_confirmations_detailed(&url).await;
            let value = match result {
                Ok(probe) => StreamResult {
                    ok: true,
                    message: format!(
                        "master+variantes+{} muestras HLS+media OK",
                        probe.audit.segments_checked
                    ),
                    attempts: probe.attempts,
                    latency_ms: Some(probe.latency_ms),
                    tracks: Some(probe.audit),
                },
                Err(error) => StreamResult {
                    ok: false,
                    message: format!("{error:#}"),
                    attempts: 3,
                    latency_ms: None,
                    tracks: None,
                },
            };
            (url, value)
        }))
        .buffer_unordered(concurrency)
        .collect::<HashMap<_, _>>()
        .await;

    if probed.len()
        + unique_urls
            .iter()
            .filter(|url| preverified.contains_key(*url))
            .count()
        != unique_urls.len()
    {
        bail!("HLS audit incompleto: no todas las URLs únicas recibieron resultado");
    }

    let now = unix_now()?;
    let mut next = HealthHistory::new();
    let mut regressions = 0usize;
    let mut recoveries = 0usize;
    let mut new_failures = 0usize;
    let mut preverified_count = 0usize;

    for (url, members) in &by_stream {
        let shared = if let Some(probe) = preverified.get(url) {
            preverified_count += 1;
            StreamResult {
                ok: true,
                message: format!(
                    "HLS verificado previamente en esta ejecución; {} muestras",
                    probe.audit.segments_checked
                ),
                attempts: probe.attempts,
                latency_ms: Some(probe.latency_ms),
                tracks: Some(probe.audit.clone()),
            }
        } else {
            probed
                .get(url)
                .cloned()
                .context("resultado HLS único ausente")?
        };

        for channel in members {
            let previous = old.get(&channel.health_key);
            if !shared.ok {
                if previous.is_some_and(|record| record.ok) {
                    regressions += 1;
                } else if previous.is_none() && !old.is_empty() {
                    new_failures += 1;
                }
            } else if previous.is_some_and(|record| !record.ok) {
                recoveries += 1;
            }
            let failures = if shared.ok {
                0
            } else {
                previous.map_or(1, |record| record.consecutive_failures.saturating_add(1))
            };
            let cooldown = cooldown_seconds(failures);
            let previous_ok = previous.map(|record| record.ok);
            let score = health_score(shared.ok, shared.latency_ms, previous_ok, failures);
            let tracks = shared.tracks.as_ref();
            next.insert(
                channel.health_key.clone(),
                HealthRecord {
                    ok: shared.ok,
                    message: shared.message.clone(),
                    latency_ms: shared.latency_ms,
                    attempts: shared.attempts,
                    consecutive_failures: failures,
                    health_score: score,
                    cooldown_seconds: cooldown,
                    cooldown_until: if cooldown > 0 { now + cooldown } else { 0 },
                    state: (if cooldown > 0 {
                        "COOLDOWN"
                    } else if shared.ok {
                        "HEALTHY"
                    } else {
                        "DEGRADED"
                    })
                    .to_owned(),
                    channel_name: channel.name.clone(),
                    category: channel.category.clone(),
                    audio_tracks: tracks.map_or_else(Vec::new, |v| v.audio_tracks.clone()),
                    subtitle_tracks: tracks.map_or_else(Vec::new, |v| v.subtitle_tracks.clone()),
                    closed_caption_tracks: tracks
                        .map_or_else(Vec::new, |v| v.closed_caption_tracks.clone()),
                    previous_checked_at: previous.map_or(0, |record| record.checked_at),
                    checked_at: now,
                },
            );
        }
    }

    if next.len() != channels.len() {
        bail!(
            "HLS audit incompleto: {}/{} identidades registradas",
            next.len(),
            channels.len()
        );
    }
    save_history(history_path, &next)?;
    let ok = next.values().filter(|record| record.ok).count();
    let failed = next.len() - ok;
    let counts = AuditCounts {
        checked: next.len(),
        regressions,
        new_failures,
    };
    let guard = publication_guard(counts);
    let summary = HealthAuditSummary {
        checked: next.len(),
        channel_entries: channels.len(),
        unique_streams: by_stream.len(),
        // Python reports all resolved unique URLs here, including same-run preverified URLs.
        probed_urls: unique_urls.len(),
        reused_preverified_urls: preverified_count,
        verification_complete: next.len() == channels.len()
            && probed.len() + preverified_count == by_stream.len(),
        ok,
        failed,
        regressions,
        recoveries,
        new_failures,
        publication_guard: guard,
    };
    Ok((next, summary))
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn cooldown_matches_python_exponential_policy_and_cap() {
        assert_eq!(cooldown_seconds(4), 0);
        assert_eq!(cooldown_seconds(5), 60);
        assert_eq!(cooldown_seconds(6), 120);
        assert_eq!(cooldown_seconds(13), 60 * 256);
        assert_eq!(cooldown_seconds(100), 60 * 256);
    }

    #[test]
    fn publication_guard_allows_limits_and_blocks_excess() {
        let allowed = publication_guard(AuditCounts {
            checked: 100,
            regressions: 8,
            new_failures: 3,
        });
        assert!(allowed.ok);
        let blocked = publication_guard(AuditCounts {
            checked: 100,
            regressions: 9,
            new_failures: 0,
        });
        assert!(!blocked.ok);
        assert_eq!(blocked.regression_limit, 8);
        assert_eq!(blocked.reasons.len(), 1);
    }

    #[test]
    fn score_is_bounded_and_rewards_healthy_low_latency() {
        assert_eq!(health_score(true, Some(100), Some(true), 0), 100);
        // Python round() uses ties-to-even; Rust round() rounds halves away from zero.
        assert_eq!(91.5_f64.round_ties_even(), 92.0);
        assert_eq!(90.5_f64.round_ties_even(), 90.0);
        assert!(health_score(false, None, Some(true), 5) < 50);
        assert!(health_score(true, Some(5000), Some(false), 0) <= 100);
    }

    #[test]
    fn history_round_trips_atomically() {
        let dir = tempdir().unwrap();
        let path = dir.path().join("health/streams.json");
        let mut history = HealthHistory::new();
        history.insert(
            "cl:channel-1".into(),
            HealthRecord {
                ok: true,
                message: "ok".into(),
                latency_ms: Some(120),
                attempts: 1,
                consecutive_failures: 0,
                health_score: 100,
                cooldown_seconds: 0,
                cooldown_until: 0,
                state: "HEALTHY".into(),
                channel_name: "Example".into(),
                category: "News".into(),
                audio_tracks: Vec::new(),
                subtitle_tracks: Vec::new(),
                closed_caption_tracks: Vec::new(),
                previous_checked_at: 0,
                checked_at: 123,
            },
        );
        save_history(&path, &history).unwrap();
        assert_eq!(load_history(&path).unwrap(), history);
    }

    #[tokio::test]
    async fn audit_fans_out_preverified_url_and_tracks_to_distinct_channel_histories() {
        let dir = tempdir().unwrap();
        let history_path = dir.path().join("streams.json");
        let channels = vec![
            AuditChannel {
                health_key: "cl:one".into(),
                name: "One".into(),
                category: "News".into(),
                stream_url: "https://signed.example/a.m3u8?jwt=fresh".into(),
            },
            AuditChannel {
                health_key: "mx:two".into(),
                name: "Two".into(),
                category: "News".into(),
                stream_url: "https://signed.example/a.m3u8?jwt=fresh".into(),
            },
        ];
        let audit = HlsAudit {
            master_manifest_valid: true,
            variants_checked: 1,
            segments_checked: 3,
            partial_segments_checked: 0,
            audio_tracks: Vec::new(),
            subtitle_tracks: Vec::new(),
            closed_caption_tracks: Vec::new(),
            errors: Vec::new(),
        };
        let mut preverified = BTreeMap::new();
        preverified.insert(
            channels[0].stream_url.clone(),
            HlsProbeResult {
                audit,
                attempts: 2,
                latency_ms: 375,
            },
        );
        let (history, summary) = audit_channels(&channels, 2, &history_path, &preverified)
            .await
            .unwrap();
        assert_eq!(history.len(), 2);
        assert!(history["cl:one"].ok && history["mx:two"].ok);
        assert_eq!(history["cl:one"].attempts, 2);
        assert_eq!(history["cl:one"].latency_ms, Some(375));
        assert_eq!(summary.unique_streams, 1);
        assert_eq!(summary.probed_urls, 1);
        assert_eq!(summary.reused_preverified_urls, 1);
        assert!(summary.verification_complete);
        assert_eq!(load_history(&history_path).unwrap(), history);
    }

    #[tokio::test]
    async fn audit_rejects_missing_urls_and_duplicate_identity_before_network() {
        let dir = tempdir().unwrap();
        let path = dir.path().join("streams.json");
        let empty = BTreeMap::new();
        let missing = vec![AuditChannel {
            health_key: "cl:one".into(),
            name: "One".into(),
            category: "News".into(),
            stream_url: "".into(),
        }];
        assert!(audit_channels(&missing, 1, &path, &empty).await.is_err());
        let duplicate = vec![
            AuditChannel {
                health_key: "cl:one".into(),
                name: "One".into(),
                category: "News".into(),
                stream_url: "https://a.test/a.m3u8".into(),
            },
            AuditChannel {
                health_key: "cl:one".into(),
                name: "Two".into(),
                category: "News".into(),
                stream_url: "https://b.test/b.m3u8".into(),
            },
        ];
        assert!(audit_channels(&duplicate, 1, &path, &empty).await.is_err());
    }

    #[test]
    fn loads_python_health_history_schema_without_losing_regression_baseline() {
        let dir = tempdir().unwrap();
        let path = dir.path().join("streams.json");
        fs::write(
            &path,
            r#"{
                "cl:channel-1": {
                    "ok": false,
                    "message": "HTTP 503",
                    "latency_ms": null,
                    "attempts": 3,
                    "audio_tracks": [],
                    "subtitle_tracks": [],
                    "closed_caption_tracks": [],
                    "channel_name": "Canal Uno",
                    "category": "Competencia",
                    "consecutive_failures": 4,
                    "health_score": 28,
                    "cooldown_seconds": 0,
                    "cooldown_until": 0,
                    "state": "DEGRADED",
                    "previous_checked_at": 1700000000,
                    "checked_at": 1700000100
                }
            }"#,
        )
        .unwrap();

        let history = load_history(&path).unwrap();
        let record = &history["cl:channel-1"];
        assert!(!record.ok);
        assert_eq!(record.message, "HTTP 503");
        assert_eq!(record.attempts, 3);
        assert_eq!(record.consecutive_failures, 4);
        assert_eq!(record.previous_checked_at, 1_700_000_000);
        assert_eq!(record.checked_at, 1_700_000_100);
    }

    #[test]
    fn corrupt_history_fails_closed_instead_of_being_silently_discarded() {
        let dir = tempdir().unwrap();
        let path = dir.path().join("streams.json");
        fs::write(&path, b"{not-json").unwrap();
        assert!(load_history(&path).is_err());
    }
}
