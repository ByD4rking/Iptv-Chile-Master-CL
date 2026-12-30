use crate::catalog::Channel;
use url::Url;

#[derive(Debug, Clone)]
pub struct PlaylistEntry {
    pub channel: Channel,
    pub stream_url: String,
    pub group_title: String,
    pub logo_url: String,
}

fn esc(value: &str) -> String {
    value.replace('"', "'").trim().to_owned()
}

fn valid_stream(stream: &str) -> bool {
    Url::parse(stream)
        .map(|url| {
            matches!(url.scheme(), "http" | "https")
                && url.host_str().is_some()
                && url.path().contains(".m3u8")
        })
        .unwrap_or(false)
}

pub fn render_m3u(entries: &[PlaylistEntry]) -> anyhow::Result<String> {
    render_m3u_inner(entries, false)
}

pub fn render_worldwide_m3u(entries: &[PlaylistEntry]) -> anyhow::Result<String> {
    render_m3u_inner(entries, true)
}

fn render_m3u_inner(entries: &[PlaylistEntry], include_region: bool) -> anyhow::Result<String> {
    let mut output = String::from("#EXTM3U\n");
    let mut seen_streams = std::collections::HashSet::new();
    let mut count = 0usize;
    for entry in entries {
        let id = esc(&entry.channel.id);
        let name = esc(&entry.channel.name);
        let stream = esc(&entry.stream_url);
        let logo = esc(&entry.logo_url);
        let group = esc(if entry.group_title.is_empty() {
            "Otros"
        } else {
            &entry.group_title
        });
        if id.is_empty()
            || name.is_empty()
            || !valid_stream(&stream)
            || (include_region && !seen_streams.insert(stream.clone()))
        {
            continue;
        }
        if include_region {
            let country = esc(&entry.channel.country);
            let region = esc(&entry.channel.region);
            output.push_str(&format!(
                "#EXTINF:-1 tvg-id=\"{id}\" tvg-name=\"{name}\" tvg-logo=\"{logo}\" tvg-country=\"{country}\" tvg-region=\"{region}\" group-title=\"{group}\",{name}\n{stream}\n"
            ));
        } else {
            output.push_str(&format!(
                "#EXTINF:-1 tvg-id=\"{id}\" tvg-name=\"{name}\" tvg-logo=\"{logo}\" group-title=\"{group}\",{name}\n{stream}\n"
            ));
        }
        count += 1;
    }
    if count == 0 {
        anyhow::bail!("No se pudo generar ningún canal válido.");
    }
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn entry(id: &str, name: &str, stream: &str, group: &str) -> PlaylistEntry {
        PlaylistEntry {
            channel: Channel {
                id: id.into(),
                name: name.into(),
                slug: String::new(),
                description: String::new(),
                number: Some(json!(1)),
                category: group.into(),
                logo: String::new(),
                country: "MX".into(),
                region: "MX".into(),
                language: "es-MX".into(),
            },
            stream_url: stream.into(),
            group_title: group.into(),
            logo_url: String::new(),
        }
    }

    #[test]
    fn regional_and_latam_renderer_preserve_distinct_ids_with_same_url() {
        let rows = vec![
            entry(
                "a",
                "Canal A",
                "https://cdn.test/a.m3u8?jwt=1",
                "Competencia",
            ),
            entry(
                "b",
                "Canal B",
                "https://cdn.test/a.m3u8?jwt=1",
                "Competencia",
            ),
        ];
        let output = render_m3u(&rows).unwrap();
        assert!(output.starts_with("#EXTM3U\n"));
        assert_eq!(output.matches("#EXTINF").count(), 2);
    }

    #[test]
    fn worldwide_renderer_deduplicates_exact_stream_urls() {
        let rows = vec![
            entry(
                "a",
                "Canal A",
                "https://cdn.test/a.m3u8?jwt=1",
                "Competencia",
            ),
            entry(
                "b",
                "Canal B",
                "https://cdn.test/a.m3u8?jwt=1",
                "Competencia",
            ),
        ];
        let output = render_worldwide_m3u(&rows).unwrap();
        assert_eq!(output.matches("#EXTINF").count(), 1);
    }

    #[test]
    fn renderer_keeps_the_order_supplied_by_the_orchestrator() {
        let rows = vec![
            entry("b", "Canal B", "https://cdn.test/b.m3u8?jwt=1", "Series"),
            entry("a", "Canal A", "https://cdn.test/a.m3u8?jwt=1", "Anime"),
        ];
        let output = render_m3u(&rows).unwrap();
        let b = output.find("tvg-id=\"b\"").unwrap();
        let a = output.find("tvg-id=\"a\"").unwrap();
        assert!(b < a, "renderer changed the historical order");
    }

    #[test]
    fn worldwide_renderer_includes_original_country_and_region_metadata() {
        let mut row = entry(
            "cl-one",
            "Canal Chile",
            "https://cdn.test/cl-one/master.m3u8",
            "Competencia",
        );
        row.channel.country = "CL".into();
        row.channel.region = "CL".into();
        let output = render_worldwide_m3u(&[row]).unwrap();
        assert!(output.contains("tvg-country=\"CL\""));
        assert!(output.contains("tvg-region=\"CL\""));
    }

    #[test]
    fn rejects_non_hls_streams() {
        let rows = vec![entry(
            "a",
            "Canal A",
            "https://cdn.test/video.mp4",
            "Competencia",
        )];
        assert!(render_m3u(&rows).is_err());
    }
}
