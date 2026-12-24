use crate::catalog::Channel;

#[derive(Debug, Clone)]
pub struct PlaylistEntry {
    pub channel: Channel,
    pub stream_url: String,
    pub group_title: String,
    pub logo_url: String,
}

pub fn render_m3u(_entries: &[PlaylistEntry]) -> anyhow::Result<String> {
    // Serialization must preserve Python output ordering and metadata exactly.
    anyhow::bail!("M3U renderer not implemented yet")
}
