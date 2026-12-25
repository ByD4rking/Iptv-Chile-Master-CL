use std::collections::HashSet;
use url::Url;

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

pub fn valid_hls_url(value: &str) -> bool {
    Url::parse(value)
        .map(|url| {
            matches!(url.scheme(), "http" | "https")
                && url.host_str().is_some()
                && url.username().is_empty()
                && url.password().is_none()
                && url.path().to_ascii_lowercase().ends_with(".m3u8")
        })
        .unwrap_or(false)
}

fn extinf_attribute(line: &str, name: &str) -> Option<String> {
    let marker = format!("{name}=\"");
    let start = line.find(&marker)? + marker.len();
    let end = line[start..].find('"')? + start;
    let value = line[start..end].trim();
    (!value.is_empty()).then(|| value.to_owned())
}

pub fn validate_playlist_content(content: &str, minimum_channels: usize) -> anyhow::Result<usize> {
    validate_playlist_content_inner(content, minimum_channels, true)
}

/// LATAM follows Python's ID-only deduplication: distinct channel IDs may
/// legitimately retain the same stream URL.
pub fn validate_playlist_content_allow_duplicate_urls(
    content: &str,
    minimum_channels: usize,
) -> anyhow::Result<usize> {
    validate_playlist_content_inner(content, minimum_channels, false)
}

fn validate_playlist_content_inner(
    content: &str,
    minimum_channels: usize,
    require_unique_urls: bool,
) -> anyhow::Result<usize> {
    let mut lines = content.lines();
    if lines.next().map(str::trim) != Some("#EXTM3U") {
        anyhow::bail!("M3U inválida: falta cabecera #EXTM3U");
    }
    let mut pending_id: Option<String> = None;
    let mut count = 0usize;
    let mut seen_ids = HashSet::new();
    let mut seen_streams = HashSet::new();

    for (line_number, raw) in lines.enumerate() {
        let line = raw.trim();
        if line.is_empty() {
            continue;
        }
        if line.starts_with("#EXTINF:") {
            if pending_id.is_some() {
                anyhow::bail!("M3U inválida: EXTINF anterior sin URL");
            }
            let id = extinf_attribute(line, "tvg-id").ok_or_else(|| {
                anyhow::anyhow!("M3U inválida: tvg-id ausente en entrada {}", count + 1)
            })?;
            if !seen_ids.insert(id.clone()) {
                anyhow::bail!("M3U inválida: ID duplicado {id}");
            }
            pending_id = Some(id);
        } else if line.starts_with('#') {
            continue;
        } else {
            if pending_id.take().is_none() {
                anyhow::bail!("M3U inválida: URL sin EXTINF en línea {}", line_number + 2);
            }
            if !valid_hls_url(line) {
                anyhow::bail!("M3U contiene una URL no HLS o no HTTP(S)");
            }
            if require_unique_urls && !seen_streams.insert(line.to_owned()) {
                anyhow::bail!("M3U inválida: URL duplicada");
            }
            count += 1;
        }
    }
    if let Some(id) = pending_id {
        anyhow::bail!("M3U inválida: último EXTINF sin URL para {id}");
    }
    if count < minimum_channels {
        anyhow::bail!("M3U insuficiente: {count} canales, mínimo {minimum_channels}");
    }
    Ok(count)
}

pub fn enforce_previous_catalog_floor(
    previous_count: usize,
    new_count: usize,
) -> anyhow::Result<()> {
    if previous_count > 0 {
        // Match Python's int(previous_count * MIN_PREVIOUS_RATIO) exactly.
        let floor = ((previous_count as f64) * 0.50) as usize;
        if new_count < floor.max(1) {
            anyhow::bail!(
                "Guardia de catálogo: {} canales nuevos frente a {} anteriores; mínimo permitido {}",
                new_count,
                previous_count,
                floor.max(1)
            );
        }
    }
    Ok(())
}

pub fn compare_channel_ids(expected: &[String], generated: &[String]) -> ValidationSummary {
    let expected_set: HashSet<&str> = expected.iter().map(String::as_str).collect();
    let generated_set: HashSet<&str> = generated.iter().map(String::as_str).collect();
    ValidationSummary {
        expected_channels: expected.len(),
        generated_channels: generated.len(),
        missing_ids: expected_set
            .difference(&generated_set)
            .map(|id| (*id).to_owned())
            .collect(),
        unexpected_ids: generated_set
            .difference(&expected_set)
            .map(|id| (*id).to_owned())
            .collect(),
        ..ValidationSummary::default()
    }
}

pub fn validate_fresh_jwt_urls(
    urls: &[String],
    now_unix: i64,
    refresh_margin_seconds: i64,
) -> anyhow::Result<i64> {
    let mut minimum_expiry = i64::MAX;
    for (index, raw) in urls.iter().enumerate() {
        if !valid_hls_url(raw) {
            anyhow::bail!("URL HLS inválida en canal {}", index + 1);
        }
        let parsed = Url::parse(raw)?;
        let tokens: Vec<String> = parsed
            .query_pairs()
            .filter(|(key, _)| key == "jwt")
            .map(|(_, value)| value.into_owned())
            .collect();
        if tokens.len() != 1 || tokens[0].is_empty() {
            anyhow::bail!("Canal {} no tiene exactamente un JWT", index + 1);
        }
        let expiry = crate::client::PlutoClient::decode_token_expiry(&tokens[0])?;
        if expiry <= now_unix + refresh_margin_seconds {
            anyhow::bail!(
                "JWT vencido, no verificable o próximo a vencer en canal {}",
                index + 1
            );
        }
        minimum_expiry = minimum_expiry.min(expiry);
    }
    if urls.is_empty() {
        anyhow::bail!("No hay URLs para validar JWT");
    }
    Ok(minimum_expiry)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn playlist_guard_rejects_bad_header_and_non_hls_url() {
        assert!(
            validate_playlist_content(
                "#EXTM3U\n#EXTINF:-1 tvg-id=\"canal-1\",Canal\nhttps://cdn.test/a.m3u8\n",
                1
            )
            .is_ok()
        );
        assert!(
            validate_playlist_content(
                "#EXTM3U\n#EXTINF:-1 tvg-id=\"canal-2\",Canal\nhttps://cdn.test/a.mp4\n",
                1
            )
            .is_err()
        );
        assert!(
            validate_playlist_content(
                "#EXTINF:-1 tvg-id=\"canal-3\",Canal\nhttps://cdn.test/a.m3u8\n",
                1
            )
            .is_err()
        );
        assert!(validate_playlist_content("#EXTM3U\nhttps://cdn.test/orphan.m3u8\n", 1).is_err());
        assert!(validate_playlist_content(
            "#EXTM3U\n#EXTINF:-1 tvg-id=\"a\",Uno\nhttps://cdn.test/a.m3u8\n#EXTINF:-1 tvg-id=\"a\",Dos\nhttps://cdn.test/b.m3u8\n",
            1
        ).is_err());
    }

    #[test]
    fn only_latam_validation_allows_distinct_ids_to_share_a_stream_url() {
        let content = "#EXTM3U\\n#EXTINF:-1 tvg-id=\\"a\\",Canal A\\nhttps://cdn.test/shared.m3u8\\n#EXTINF:-1 tvg-id=\\"b\\",Canal B\\nhttps://cdn.test/shared.m3u8\\n";
        assert!(validate_playlist_content(content, 2).is_err());
        assert_eq!(
            validate_playlist_content_allow_duplicate_urls(content, 2).unwrap(),
            2
        );
    }

    #[test]
    fn previous_catalog_floor_is_fail_closed() {
        assert!(enforce_previous_catalog_floor(100, 50).is_ok());
        assert!(enforce_previous_catalog_floor(100, 49).is_err());
        assert!(enforce_previous_catalog_floor(5, 2).is_ok());
        assert!(enforce_previous_catalog_floor(5, 1).is_err());
        assert!(enforce_previous_catalog_floor(0, 0).is_ok());
    }

    #[test]
    fn detects_missing_and_unexpected_ids() {
        let result = compare_channel_ids(&["a".into(), "b".into()], &["b".into(), "c".into()]);
        assert_eq!(result.missing_ids, vec!["a"]);
        assert_eq!(result.unexpected_ids, vec!["c"]);
        assert!(!result.is_parity_clean());
    }
}
