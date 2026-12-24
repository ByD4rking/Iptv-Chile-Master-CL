#[derive(Debug, Clone, Default)]
pub struct ValidationSummary {
    pub expected_channels: usize,
    pub generated_channels: usize,
    pub missing_ids: Vec<String>,
    pub unexpected_ids: Vec<String>,
    pub metadata_mismatches: Vec<String>,
    pub invalid_streams: Vec<String>,
}

impl ValidationSummary {
    pub fn is_parity_clean(&self) -> bool {
        self.expected_channels == self.generated_channels
            && self.missing_ids.is_empty()
            && self.unexpected_ids.is_empty()
            && self.metadata_mismatches.is_empty()
            && self.invalid_streams.is_empty()
    }
}
