use anyhow::{Result, bail};
use futures::future::BoxFuture;
use reqwest::{Client, Response};
use serde::{Deserialize, Serialize};
use std::collections::{HashSet, VecDeque};
use url::Url;

const MANIFEST_LIMIT: usize = 2_000_000;
const SAMPLE_LIMIT: usize = 8192;
const MAX_DEPTH: usize = 4;
const MAX_VARIANTS: usize = 6;
const CONTINUITY_SAMPLES: usize = 3;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct HlsAudit {
    pub master_manifest_valid: bool,
    pub variants_checked: usize,
    pub segments_checked: usize,
    pub partial_segments_checked: usize,
    pub audio_tracks: Vec<HlsTrack>,
    pub subtitle_tracks: Vec<HlsTrack>,
    pub closed_caption_tracks: Vec<HlsTrack>,
    pub errors: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct HlsTrack {
    pub group_id: String,
    pub name: String,
    pub language: String,
    pub language_class: String,
    pub default: bool,
    pub autoselect: bool,
    pub forced: bool,
    pub uri_declared: bool,
    pub instream_id: String,
}

fn parse_attributes(raw: &str) -> Vec<(String, String)> {
    let mut output = Vec::new();
    let mut key = String::new();
    let mut value = String::new();
    let mut in_value = false;
    let mut quoted = false;
    for ch in raw.chars().chain(std::iter::once(',')) {
        if !in_value {
            if ch == '=' {
                in_value = true;
            } else if ch != ',' {
                key.push(ch);
            }
        } else if ch == '"' {
            quoted = !quoted;
            value.push(ch);
        } else if ch == ',' && !quoted {
            let clean = value.trim().trim_matches('"').to_owned();
            if !key.trim().is_empty() {
                output.push((key.trim().to_ascii_uppercase(), clean));
            }
            key.clear();
            value.clear();
            in_value = false;
        } else {
            value.push(ch);
        }
    }
    output
}

fn language_class(language: &str, name: &str) -> String {
    let lang = language.trim().replace('_', "-").to_ascii_lowercase();
    let label = name.to_ascii_lowercase();
    if lang == "es-es" {
        "español de España".into()
    } else if lang == "es-419"
        || (lang.starts_with("es-")
            && [
                "mx", "ar", "cl", "co", "pe", "ec", "ve", "bo", "uy", "py", "cr", "pa", "gt", "hn",
                "sv", "ni", "do", "pr",
            ]
            .contains(&lang.split_once('-').map(|(_, v)| v).unwrap_or("")))
    {
        "español latino".into()
    } else if lang == "es" || label.contains("spanish") || label.contains("español") {
        "español sin región especificada".into()
    } else if lang.starts_with("en") {
        "inglés".into()
    } else if lang.starts_with("pt") {
        "portugués".into()
    } else {
        "idioma no identificado".into()
    }
}

fn merge_tracks(audit: &mut HlsAudit, body: &str) {
    for line in body
        .lines()
        .map(str::trim)
        .filter(|line| line.starts_with("#EXT-X-MEDIA:"))
    {
        let attrs: std::collections::HashMap<String, String> =
            parse_attributes(line.split_once(':').map(|(_, v)| v).unwrap_or(""))
                .into_iter()
                .collect();
        let kind = attrs.get("TYPE").map(String::as_str).unwrap_or("");
        let target = match kind {
            "AUDIO" => &mut audit.audio_tracks,
            "SUBTITLES" => &mut audit.subtitle_tracks,
            "CLOSED-CAPTIONS" => &mut audit.closed_caption_tracks,
            _ => continue,
        };
        let language = attrs.get("LANGUAGE").cloned().unwrap_or_default();
        let name = attrs.get("NAME").cloned().unwrap_or_default();
        let track = HlsTrack {
            group_id: attrs.get("GROUP-ID").cloned().unwrap_or_default(),
            name: name.clone(),
            language: language.clone(),
            language_class: language_class(&language, &name),
            default: attrs
                .get("DEFAULT")
                .is_some_and(|v| v.eq_ignore_ascii_case("YES")),
            autoselect: attrs
                .get("AUTOSELECT")
                .is_some_and(|v| v.eq_ignore_ascii_case("YES")),
            forced: attrs
                .get("FORCED")
                .is_some_and(|v| v.eq_ignore_ascii_case("YES")),
            uri_declared: attrs.contains_key("URI"),
            instream_id: attrs.get("INSTREAM-ID").cloned().unwrap_or_default(),
        };
        let identity_exists = target.iter().any(|known| {
            known.group_id == track.group_id
                && known.name == track.name
                && known.language == track.language
                && known.instream_id == track.instream_id
        });
        if !identity_exists {
            target.push(track);
        }
    }
}

fn rendition_report_uris(body: &str, base: &Url) -> Vec<String> {
    body.lines()
        .map(str::trim)
        .filter(|line| line.starts_with("#EXT-X-RENDITION-REPORT:"))
        .filter_map(|line| attr_uri(line))
        .filter_map(|uri| resolve(base, &uri))
        .collect()
}

fn is_manifest(content_type: &str, body: &[u8]) -> bool {
    let mime = content_type
        .split(';')
        .next()
        .unwrap_or("")
        .trim()
        .to_ascii_lowercase();
    if mime.contains("mpegurl") {
        return true;
    }
    let without_bom = body.strip_prefix(b"\xef\xbb\xbf").unwrap_or(body);
    let prefix = without_bom
        .iter()
        .position(|byte| !byte.is_ascii_whitespace())
        .map(|index| &without_bom[index..])
        .unwrap_or(&[]);
    prefix.starts_with(b"#EXTM3U")
}

fn resolve(base: &Url, uri: &str) -> Option<String> {
    base.join(uri.trim()).ok().map(|url| url.to_string())
}

fn attr_uri(line: &str) -> Option<String> {
    let marker = "URI=\"";
    let start = line.find(marker)? + marker.len();
    let end = line[start..].find('"')? + start;
    Some(line[start..end].to_owned())
}

fn variant_uris(body: &str, base: &Url) -> Vec<String> {
    let lines: Vec<&str> = body.lines().collect();
    let mut variants = Vec::new();
    for (index, line) in lines.iter().enumerate() {
        if !line.trim().starts_with("#EXT-X-STREAM-INF:") {
            continue;
        }
        let bandwidth = line
            .split_once(':')
            .map(|(_, raw)| {
                let attrs: std::collections::HashMap<String, String> =
                    parse_attributes(raw).into_iter().collect();
                attrs
                    .get("AVERAGE-BANDWIDTH")
                    .or_else(|| attrs.get("BANDWIDTH"))
                    .and_then(|value| value.parse::<u64>().ok())
                    .unwrap_or(0)
            })
            .unwrap_or(0);
        if let Some(uri) = lines
            .get(index + 1)
            .map(|v| v.trim())
            .filter(|v| !v.is_empty() && !v.starts_with('#'))
        {
            if let Some(url) = resolve(base, uri) {
                variants.push((bandwidth, url));
            }
        }
    }
    variants.sort_by(|a, b| b.0.cmp(&a.0));
    let mut seen = HashSet::new();
    variants
        .into_iter()
        .filter_map(|(_, url)| seen.insert(url.clone()).then_some(url))
        .collect()
}

fn media_uris(body: &str, base: &Url) -> (Vec<String>, usize) {
    let mut uris = Vec::new();
    let mut partials = 0;
    for line in body.lines().map(str::trim).filter(|line| !line.is_empty()) {
        if line.starts_with("#EXT-X-PART:") {
            if let Some(uri) = attr_uri(line).and_then(|v| resolve(base, &v)) {
                uris.push(uri);
                partials += 1;
            }
        } else if line.starts_with("#EXT-X-MAP:") || line.starts_with("#EXT-X-PRELOAD-HINT:") {
            continue;
        } else if !line.starts_with('#') {
            if let Some(uri) = resolve(base, line) {
                uris.push(uri);
            }
        }
    }
    (uris, partials)
}

fn valid_media_signature(bytes: &[u8], content_type: &str) -> bool {
    if bytes.is_empty() {
        return false;
    }
    if bytes.len() > 1 && bytes[0] == 0x47 {
        return true;
    }
    if bytes.len() >= 8 {
        let signature = &bytes[4..8];
        if signature == b"ftyp" || signature == b"styp" || signature == b"moof" {
            return true;
        }
    }
    if bytes.len() >= 2 && bytes[0] == 0xff && (bytes[1] & 0xf6) == 0xf0 {
        return true;
    }
    let mime = content_type
        .split(';')
        .next()
        .unwrap_or("")
        .trim()
        .to_ascii_lowercase();
    [
        "video/mp2t",
        "video/mp4",
        "audio/aac",
        "audio/mp4",
        "application/mp4",
        "application/octet-stream",
    ]
    .contains(&mime.as_str())
}

async fn read_prefix(mut response: Response, limit: usize) -> Result<(Vec<u8>, Response)> {
    let mut output = Vec::new();
    while output.len() < limit {
        let Some(chunk) = response.chunk().await? else {
            break;
        };
        // reqwest::Response::chunk consumes the entire chunk. Keep any bytes
        // beyond the sniff limit so a nested manifest is not silently truncated.
        output.extend_from_slice(&chunk);
    }
    Ok((output, response))
}

async fn read_bounded(
    mut response: Response,
    limit: usize,
    mut output: Vec<u8>,
) -> Result<Vec<u8>> {
    while output.len() < limit {
        let Some(chunk) = response.chunk().await? else {
            break;
        };
        let remaining = limit - output.len();
        output.extend_from_slice(&chunk[..chunk.len().min(remaining)]);
    }
    Ok(output)
}

async fn fetch_manifest(client: &Client, url: &str) -> Result<(String, Url)> {
    let response = client.get(url).send().await?.error_for_status()?;
    let final_url = response.url().clone();
    let content_type = response
        .headers()
        .get(reqwest::header::CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .unwrap_or("")
        .to_owned();
    let bytes = read_bounded(response, MANIFEST_LIMIT, Vec::new()).await?;
    if !is_manifest(&content_type, &bytes) {
        bail!("respuesta no identificada como manifiesto HLS");
    }
    let body = String::from_utf8_lossy(&bytes).into_owned();
    if !body.contains("#EXT-X-") {
        bail!("manifiesto sin etiquetas HLS");
    }
    Ok((body, final_url))
}

fn collect_media<'a>(
    client: &'a Client,
    url: &'a str,
    depth: usize,
    visited: &'a mut HashSet<String>,
    audit: &'a mut HlsAudit,
) -> BoxFuture<'a, Result<Vec<String>>> {
    Box::pin(async move {
        if depth > MAX_DEPTH {
            bail!("profundidad HLS anidada excedida");
        }
        if !visited.insert(url.to_owned()) {
            return Ok(Vec::new());
        }
        let (body, base) = fetch_manifest(client, url).await?;
        merge_tracks(audit, &body);
        let variants = variant_uris(&body, &base);
        if !variants.is_empty() {
            let mut found = Vec::new();
            for variant in variants.into_iter().take(MAX_VARIANTS) {
                audit.variants_checked += 1;
                match collect_media(client, &variant, depth + 1, visited, audit).await {
                    Ok(items) => found.extend(items),
                    Err(error) => audit.errors.push(error.to_string()),
                }
            }
            if !found.is_empty() {
                return Ok(found);
            }
        }
        let (uris, partials) = media_uris(&body, &base);
        audit.partial_segments_checked += partials;
        if !uris.is_empty() {
            return Ok(uris);
        }
        let mut rendition_media = Vec::new();
        for target in rendition_report_uris(&body, &base) {
            match collect_media(client, &target, depth + 1, visited, audit).await {
                Ok(items) => rendition_media.extend(items),
                Err(error) => audit.errors.push(error.to_string()),
            }
        }
        if rendition_media.is_empty() {
            bail!("playlist sin segmentos multimedia ni rendition report utilizable");
        }
        Ok(rendition_media)
    })
}

async fn audit_url_once(url: &str) -> Result<HlsAudit> {
    let client = Client::builder()
        .connect_timeout(std::time::Duration::from_secs(8))
        .timeout(std::time::Duration::from_secs(23))
        .user_agent("Mozilla/5.0 Pluto-HLS-Health/2.0")
        .build()?;
    let mut audit = HlsAudit {
        master_manifest_valid: false,
        variants_checked: 0,
        segments_checked: 0,
        partial_segments_checked: 0,
        audio_tracks: Vec::new(),
        subtitle_tracks: Vec::new(),
        closed_caption_tracks: Vec::new(),
        errors: Vec::new(),
    };
    let mut visited = HashSet::new();
    let initial_media = collect_media(&client, url, 0, &mut visited, &mut audit).await?;
    audit.master_manifest_valid = true;

    // Match Python _probe_once(): count unique requested media candidates,
    // exclude nested manifests from that count, and require up to 3 valid samples.
    let mut pending: VecDeque<String> = initial_media.into();
    let mut seen = HashSet::new();
    let mut media_candidates = 0usize;
    let mut valid_samples = 0usize;
    while let Some(uri) = pending.pop_front() {
        if valid_samples >= CONTINUITY_SAMPLES {
            break;
        }
        if !seen.insert(uri.clone()) {
            continue;
        }
        if !(uri.starts_with("http://") || uri.starts_with("https://")) {
            audit
                .errors
                .push("segmento con esquema no permitido".into());
            continue;
        }
        media_candidates += 1;
        let response = match client.get(&uri).send().await {
            Ok(response) => match response.error_for_status() {
                Ok(response) => response,
                Err(error) => {
                    audit.errors.push(format!("HTTP/media: {error}"));
                    continue;
                }
            },
            Err(error) => {
                audit.errors.push(format!("media request: {error}"));
                continue;
            }
        };
        let final_url = response.url().clone();
        let content_type = response
            .headers()
            .get(reqwest::header::CONTENT_TYPE)
            .and_then(|v| v.to_str().ok())
            .unwrap_or("")
            .to_owned();
        let (prefix, response) = read_prefix(response, SAMPLE_LIMIT).await?;
        let sample = &prefix[..prefix.len().min(SAMPLE_LIMIT)];

        if is_manifest(&content_type, sample) {
            // Continue reading the full bounded nested manifest after identifying it.
            let manifest_bytes = read_bounded(response, MANIFEST_LIMIT, prefix).await?;
            // A nested playlist is a container, not a media sample.
            media_candidates = media_candidates.saturating_sub(1);
            let nested_body = String::from_utf8_lossy(&manifest_bytes).into_owned();
            merge_tracks(&mut audit, &nested_body);
            let variants = variant_uris(&nested_body, &final_url);
            if !variants.is_empty() {
                for variant in variants.into_iter().take(MAX_VARIANTS) {
                    audit.variants_checked += 1;
                    match collect_media(&client, &variant, 1, &mut visited, &mut audit).await {
                        Ok(items) => pending.extend(items),
                        Err(error) => audit.errors.push(error.to_string()),
                    }
                }
            } else {
                let (nested_uris, partials) = media_uris(&nested_body, &final_url);
                audit.partial_segments_checked += partials;
                if !nested_uris.is_empty() {
                    pending.extend(nested_uris);
                } else {
                    for target in rendition_report_uris(&nested_body, &final_url) {
                        match collect_media(&client, &target, 1, &mut visited, &mut audit).await {
                            Ok(items) => pending.extend(items),
                            Err(error) => audit.errors.push(error.to_string()),
                        }
                    }
                }
            }
            continue;
        }

        audit.segments_checked += 1;
        if valid_media_signature(&sample, &content_type) {
            valid_samples += 1;
        } else {
            audit.errors.push(format!(
                "segmento multimedia sin firma reconocible (Content-Type={})",
                if content_type.is_empty() {
                    "desconocido"
                } else {
                    &content_type
                }
            ));
        }
    }

    let required = media_candidates.min(CONTINUITY_SAMPLES);
    if valid_samples == 0 || valid_samples < required {
        bail!(
            "continuidad HLS insuficiente: {valid_samples}/{required} muestras válidas; {:?}",
            audit.errors
        );
    }
    Ok(audit)
}

/// Result metadata matching Python probe(): attempts within the successful
/// probe pass and latency of the successful _probe_once equivalent.
#[derive(Debug, Clone)]
pub struct HlsProbeResult {
    pub audit: HlsAudit,
    pub attempts: u32,
    pub latency_ms: u64,
}

/// Mirrors Python health.probe(): three attempts with bounded exponential backoff.
pub async fn audit_url_detailed(url: &str) -> Result<HlsProbeResult> {
    const ATTEMPTS: usize = 3;
    const BACKOFF_BASE_SECONDS: u64 = 1;
    let mut last_error = None;
    for attempt in 0..ATTEMPTS {
        let started = std::time::Instant::now();
        match audit_url_once(url).await {
            Ok(audit) => {
                return Ok(HlsProbeResult {
                    audit,
                    attempts: (attempt + 1) as u32,
                    latency_ms: started.elapsed().as_millis().min(u64::MAX as u128) as u64,
                });
            }
            Err(error) => last_error = Some(error),
        }
        if attempt + 1 < ATTEMPTS {
            let delay = BACKOFF_BASE_SECONDS.saturating_mul(1_u64 << attempt);
            tokio::time::sleep(std::time::Duration::from_secs(delay)).await;
        }
    }
    Err(last_error.unwrap_or_else(|| anyhow::anyhow!("auditoría HLS sin intentos")))
}

pub async fn audit_url(url: &str) -> Result<HlsAudit> {
    audit_url_detailed(url).await.map(|result| result.audit)
}

/// Mirrors Python audit.probe_with_confirmations(): after the initial probe
/// exhausts its retries, perform two independent confirmation probes.
pub async fn audit_url_with_confirmations_detailed(url: &str) -> Result<HlsProbeResult> {
    let mut last_error = None;
    for confirmation in 0..3 {
        match audit_url_detailed(url).await {
            Ok(result) => return Ok(result),
            Err(error) => last_error = Some(error),
        }
        if confirmation < 2 {
            tracing::warn!(
                confirmation = confirmation + 1,
                "HLS failed; starting an independent confirmation probe"
            );
        }
    }
    Err(last_error.unwrap_or_else(|| anyhow::anyhow!("HLS falló en prueba y confirmaciones")))
}

pub async fn audit_url_with_confirmations(url: &str) -> Result<HlsAudit> {
    audit_url_with_confirmations_detailed(url)
        .await
        .map(|result| result.audit)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn reads_full_nested_manifest_after_sniffing_first_8k() {
        use wiremock::{
            Mock, MockServer, ResponseTemplate,
            matchers::{method, path},
        };
        let server = MockServer::start().await;
        let body = format!(
            "#EXTM3U\n#EXT-X-VERSION:3\n{}#EXT-X-ENDLIST\n",
            "# padding\n".repeat(1400)
        );
        Mock::given(method("GET"))
            .and(path("/nested.m3u8"))
            .respond_with(
                ResponseTemplate::new(200)
                    .insert_header("content-type", "application/octet-stream")
                    .set_body_string(body.clone()),
            )
            .mount(&server)
            .await;
        let response = Client::new()
            .get(server.uri() + "/nested.m3u8")
            .send()
            .await
            .unwrap();
        let mime = response
            .headers()
            .get(reqwest::header::CONTENT_TYPE)
            .unwrap()
            .to_str()
            .unwrap()
            .to_owned();
        let (prefix, response) = read_prefix(response, SAMPLE_LIMIT).await.unwrap();
        assert!(is_manifest(
            &mime,
            &prefix[..prefix.len().min(SAMPLE_LIMIT)]
        ));
        assert!(prefix.len() >= SAMPLE_LIMIT);
        let complete = read_bounded(response, MANIFEST_LIMIT, prefix)
            .await
            .unwrap();
        assert!(complete.len() > SAMPLE_LIMIT);
        assert!(String::from_utf8_lossy(&complete).contains("#EXT-X-ENDLIST"));
        assert_eq!(complete, body.as_bytes());
    }

    #[test]
    fn partial_segments_are_media_but_map_and_preload_are_not() {
        let base = Url::parse("https://cdn.example/live/index.m3u8").unwrap();
        let body = "#EXTM3U\n#EXT-X-MAP:URI=\"init.mp4\"\n#EXT-X-PRELOAD-HINT:TYPE=PART,URI=\"next.m4s\"\n#EXT-X-PART:DURATION=0.2,URI=\"part1.m4s\"\nsegment.ts\n";
        let (items, partials) = media_uris(body, &base);
        assert_eq!(partials, 1);
        assert_eq!(items.len(), 2);
        assert!(items[0].ends_with("part1.m4s"));
    }

    #[test]
    fn recognizes_transport_stream_and_fragmented_mp4_signatures() {
        assert!(valid_media_signature(
            &[0x47, 0, 0],
            "application/octet-stream"
        ));
        assert!(valid_media_signature(
            &[0, 0, 0, 1, b'f', b't', b'y', b'p'],
            ""
        ));
        assert!(!valid_media_signature(&[], "video/mp2t"));
    }

    #[test]
    fn parses_quoted_attributes_with_embedded_commas_and_tracks() {
        let mut audit = HlsAudit {
            master_manifest_valid: false,
            variants_checked: 0,
            segments_checked: 0,
            partial_segments_checked: 0,
            audio_tracks: Vec::new(),
            subtitle_tracks: Vec::new(),
            closed_caption_tracks: Vec::new(),
            errors: Vec::new(),
        };
        let body = r#"#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="Español, Latino",LANGUAGE="es-419",DEFAULT=YES,AUTOSELECT=YES,URI="audio.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="sub",NAME="English",LANGUAGE="en",FORCED=YES
"#;
        merge_tracks(&mut audit, body);
        assert_eq!(audit.audio_tracks.len(), 1);
        assert_eq!(audit.audio_tracks[0].name, "Español, Latino");
        assert_eq!(audit.audio_tracks[0].language_class, "español latino");
        assert!(audit.audio_tracks[0].default);
        assert_eq!(audit.subtitle_tracks[0].language_class, "inglés");
        assert!(audit.subtitle_tracks[0].forced);
    }

    #[test]
    fn track_merge_uses_python_identity_key_not_mutable_flags() {
        let mut audit = HlsAudit {
            master_manifest_valid: false,
            variants_checked: 0,
            segments_checked: 0,
            partial_segments_checked: 0,
            audio_tracks: Vec::new(),
            subtitle_tracks: Vec::new(),
            closed_caption_tracks: Vec::new(),
            errors: Vec::new(),
        };
        let body = r#"#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="Español",LANGUAGE="es-419",DEFAULT=YES,URI="audio-a.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="Español",LANGUAGE="es-419",DEFAULT=NO,URI="audio-b.m3u8"
"#;
        merge_tracks(&mut audit, body);
        assert_eq!(audit.audio_tracks.len(), 1);
        assert!(audit.audio_tracks[0].default);
    }

    #[test]
    fn rendition_report_uri_is_resolved() {
        let base = Url::parse("https://cdn.example/live/index.m3u8").unwrap();
        let body = r#"#EXTM3U
#EXT-X-RENDITION-REPORT:URI="../audio/live.m3u8"
"#;
        let urls = rendition_report_uris(body, &base);
        assert_eq!(urls.len(), 1);
        assert!(urls[0].ends_with("/audio/live.m3u8"));
    }

    #[test]
    fn manifest_detection_accepts_bom_and_leading_whitespace() {
        assert!(is_manifest(
            "",
            b"\xef\xbb\xbf \r\n#EXTM3U\n#EXT-X-VERSION:3"
        ));
    }

    #[test]
    fn variants_parse_bandwidth_after_quoted_commas() {
        let base = Url::parse("https://cdn.example/master.m3u8").unwrap();
        let body = r#"#EXTM3U
#EXT-X-STREAM-INF:CODECS="avc1.4d,mp4a.40",AVERAGE-BANDWIDTH=900,BANDWIDTH=1000
high.m3u8
"#;
        let urls = variant_uris(body, &base);
        assert_eq!(urls.len(), 1);
        assert!(urls[0].ends_with("high.m3u8"));
    }

    #[test]
    fn variants_are_ordered_by_bandwidth() {
        let base = Url::parse("https://cdn.example/master.m3u8").unwrap();
        let body = "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100\nlow.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=900\nhigh.m3u8\n";
        let urls = variant_uris(body, &base);
        assert!(urls[0].ends_with("high.m3u8"));
    }
}
