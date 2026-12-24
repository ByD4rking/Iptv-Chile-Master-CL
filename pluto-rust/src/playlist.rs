use crate::catalog::Channel;
use url::Url;

#[derive(Debug, Clone)]
pub struct PlaylistEntry {
    pub channel: Channel,
    pub stream_url: String,
    pub group_title: String,
    pub logo_url: String,
}

const GROUPS: &[&str] = &[
    "Anime",
    "Comedia",
    "Competencia",
    "Cultura",
    "Curiosidad",
    "Deportes",
    "Documentales",
    "Entretenimiento",
    "Estilo De Vida",
    "Investigación",
    "Infantil",
    "Noticieros",
    "Música",
    "Noticias",
    "Novelas",
    "Cine",
    "Reality",
    "Retro",
    "Series",
    "South Park",
    "Teen",
    "Zona Paranormal",
    "Otros",
];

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

fn number_key(channel: &Channel) -> i64 {
    channel
        .number
        .as_ref()
        .and_then(|value| {
            value
                .as_i64()
                .or_else(|| value.as_str().and_then(|raw| raw.parse::<i64>().ok()))
        })
        .unwrap_or(999_999)
}

fn group_index(group: &str) -> usize {
    GROUPS
        .iter()
        .position(|candidate| *candidate == group)
        .unwrap_or(GROUPS.len())
}

pub fn render_m3u(entries: &[PlaylistEntry]) -> anyhow::Result<String> {
    let mut ordered: Vec<&PlaylistEntry> = entries.iter().collect();
    ordered.sort_by(|a, b| {
        let ag = if a.group_title.is_empty() {
            "Otros"
        } else {
            &a.group_title
        };
        let bg = if b.group_title.is_empty() {
            "Otros"
        } else {
            &b.group_title
        };
        group_index(ag)
            .cmp(&group_index(bg))
            .then_with(|| number_key(&a.channel).cmp(&number_key(&b.channel)))
            .then_with(|| {
                a.channel
                    .name
                    .to_lowercase()
                    .cmp(&b.channel.name.to_lowercase())
            })
    });

    let mut output = String::from("#EXTM3U\n");
    let mut seen_streams = std::collections::HashSet::new();
    let mut count = 0usize;
    for entry in ordered {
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
            || !seen_streams.insert(stream.clone())
        {
            continue;
        }
        output.push_str(&format!(
            "#EXTINF:-1 tvg-id=\"{id}\" tvg-name=\"{name}\" tvg-logo=\"{logo}\" group-title=\"{group}\",{name}\n{stream}\n"
        ));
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
    fn emits_valid_m3u_and_deduplicates_exact_urls() {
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
        assert_eq!(output.matches("#EXTINF").count(), 1);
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
