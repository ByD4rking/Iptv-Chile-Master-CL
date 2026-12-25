use std::time::Duration;

#[derive(Debug, Clone)]
pub struct RuntimeConfig {
    pub request_timeout: Duration,
    pub max_retries: usize,
    pub max_concurrent_regions: usize,
    pub max_concurrent_hls_probes: usize,
}

impl Default for RuntimeConfig {
    fn default() -> Self {
        Self {
            request_timeout: Duration::from_secs(20),
            max_retries: 2,
            max_concurrent_regions: 3,
            // Match Python health.audit(workers=12): preserve every HLS
            // probe and confirmation while avoiding an unnecessary queue.
            max_concurrent_hls_probes: 12,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_hls_concurrency_matches_python_health_audit() {
        let config = RuntimeConfig::default();
        assert_eq!(config.max_concurrent_hls_probes, 12);
        assert_eq!(config.max_concurrent_regions, 3);
    }
}
