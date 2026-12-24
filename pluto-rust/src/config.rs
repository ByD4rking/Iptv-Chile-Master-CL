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
            max_concurrent_hls_probes: 8,
        }
    }
}
