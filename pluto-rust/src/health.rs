//! Health history and publication safety primitives ported from Python.
//!
//! This module deliberately does not decide that a failed channel should be
//! deleted. It records health state and exposes a fail-closed publication guard.

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, fs, path::Path, time::{SystemTime, UNIX_EPOCH}};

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
    Ok(SystemTime::now().duration_since(UNIX_EPOCH)
        .context("system clock is before UNIX epoch")?.as_secs())
}

pub fn cooldown_seconds(consecutive_failures: u32) -> u64 {
    if consecutive_failures < FAILURE_COOLDOWN_THRESHOLD {
        return 0;
    }
    let exponent = (consecutive_failures - FAILURE_COOLDOWN_THRESHOLD).min(8);
    60_u64.saturating_mul(1_u64 << exponent).min(MAX_COOLDOWN_SECONDS)
}

/// Bounded diagnostic score; it must never be used as a channel deletion rule.
pub fn health_score(current_ok: bool, latency_ms: Option<u64>, previous_ok: Option<bool>, consecutive_failures: u32) -> u8 {
    let stability = if current_ok { 100.0 } else { (100_i32 - (consecutive_failures.min(5) as i32 * 20)).max(0) as f64 };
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
    let score = stability * 0.35 + continuity * 0.25 + latency * 0.15 + recent * 0.15 + consistency * 0.10;
    score.round().clamp(0.0, 100.0) as u8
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
    let bytes = fs::read(path).with_context(|| format!("reading health history {}", path.display()))?;
    serde_json::from_slice(&bytes).with_context(|| format!("parsing health history {}", path.display()))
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

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn cooldown_matches_python_exponential_policy_and_cap() {
        assert_eq!(cooldown_seconds(4), 0);
        assert_eq!(cooldown_seconds(5), 60);
        assert_eq!(cooldown_seconds(6), 120);
        assert_eq!(cooldown_seconds(13), MAX_COOLDOWN_SECONDS);
        assert_eq!(cooldown_seconds(100), MAX_COOLDOWN_SECONDS);
    }

    #[test]
    fn publication_guard_allows_limits_and_blocks_excess() {
        let allowed = publication_guard(AuditCounts { checked: 100, regressions: 8, new_failures: 3 });
        assert!(allowed.ok);
        let blocked = publication_guard(AuditCounts { checked: 100, regressions: 9, new_failures: 0 });
        assert!(!blocked.ok);
        assert_eq!(blocked.regression_limit, 8);
        assert_eq!(blocked.reasons.len(), 1);
    }

    #[test]
    fn score_is_bounded_and_rewards_healthy_low_latency() {
        assert_eq!(health_score(true, Some(100), Some(true), 0), 100);
        assert!(health_score(false, None, Some(true), 5) < 50);
        assert!(health_score(true, Some(5000), Some(false), 0) <= 100);
    }

    #[test]
    fn history_round_trips_atomically() {
        let dir = tempdir().unwrap();
        let path = dir.path().join("health/streams.json");
        let mut history = HealthHistory::new();
        history.insert("cl:channel-1".into(), HealthRecord {
            ok: true, message: "ok".into(), latency_ms: Some(120), attempts: 1,
            consecutive_failures: 0, health_score: 100, cooldown_seconds: 0,
            cooldown_until: 0, state: "HEALTHY".into(), channel_name: "Example".into(),
            category: "News".into(), previous_checked_at: 0, checked_at: 123,
        });
        save_history(&path, &history).unwrap();
        assert_eq!(load_history(&path).unwrap(), history);
    }

    #[test]
    fn corrupt_history_fails_closed_instead_of_being_silently_discarded() {
        let dir = tempdir().unwrap();
        let path = dir.path().join("streams.json");
        fs::write(&path, b"{not-json").unwrap();
        assert!(load_history(&path).is_err());
    }
}
