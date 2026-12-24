//! Historical playlist-order preservation ported from Pluto's Python generator.
//! Existing channel slots are retained; newly discovered alternatives with the
//! same unique name are placed beside that channel, and other new entries are
//! appended in the canonical category/number order.

use crate::{catalog::Channel, playlist::PlaylistEntry};
use anyhow::{Result, bail};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap, HashSet};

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

#[derive(Debug, Clone, Default)]
struct PreviousEntry {
    id: String,
    name: String,
    stream: String,
    group: String,
    logo: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct PreservationRecord {
    pub channel: Channel,
    pub group_title: String,
    pub logo_url: String,
    pub consecutive_absences: u32,
}

fn normalize_name(value: &str) -> String {
    value
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_lowercase()
}

fn attribute(line: &str, wanted: &str) -> String {
    // EXTINF begins with "#EXTINF:-1"; attributes start after that prefix.
    let line = line
        .find(char::is_whitespace)
        .map(|index| &line[index..])
        .unwrap_or(line);
    let bytes = line.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        while i < bytes.len() && (bytes[i].is_ascii_whitespace() || bytes[i] == b',') {
            i += 1;
        }
        let start = i;
        while i < bytes.len() && bytes[i] != b'=' && bytes[i] != b',' {
            i += 1;
        }
        if i >= bytes.len() || bytes[i] != b'=' {
            while i < bytes.len() && bytes[i] != b',' {
                i += 1;
            }
            continue;
        }
        let key = line[start..i].trim();
        i += 1;
        let value = if i < bytes.len() && bytes[i] == b'"' {
            i += 1;
            let start_value = i;
            while i < bytes.len() && bytes[i] != b'"' {
                i += 1;
            }
            let result = line[start_value..i].to_owned();
            if i < bytes.len() {
                i += 1;
            }
            result
        } else {
            let start_value = i;
            while i < bytes.len() && bytes[i] != b',' {
                i += 1;
            }
            line[start_value..i].trim().to_owned()
        };
        if key.eq_ignore_ascii_case(wanted) {
            return value;
        }
    }
    String::new()
}

fn previous_entries(content: &str) -> Vec<PreviousEntry> {
    let lines: Vec<&str> = content.lines().collect();
    let mut entries = Vec::new();
    for (index, line) in lines.iter().enumerate() {
        if !line.trim_start().starts_with("#EXTINF:") {
            continue;
        }
        let id = attribute(line, "tvg-id");
        let name = attribute(line, "tvg-name");
        if id.is_empty() || name.is_empty() {
            continue;
        }
        let mut next = index + 1;
        while next < lines.len() && lines[next].trim_start().starts_with('#') {
            next += 1;
        }
        let stream = lines
            .get(next)
            .copied()
            .unwrap_or_default()
            .trim()
            .to_owned();
        if !crate::validation::valid_hls_url(&stream) {
            continue;
        }
        entries.push(PreviousEntry {
            id,
            name,
            stream,
            group: attribute(line, "group-title"),
            logo: attribute(line, "tvg-logo"),
        });
    }
    entries
}

fn number_key(entry: &PlaylistEntry) -> i64 {
    entry
        .channel
        .number
        .as_ref()
        .and_then(|value| {
            value
                .as_i64()
                .or_else(|| value.as_str().and_then(|raw| raw.parse::<i64>().ok()))
        })
        .unwrap_or(999_999)
}

fn sort_new_key(entry: &PlaylistEntry) -> (usize, i64, String) {
    let group = if entry.group_title.is_empty() {
        "Otros"
    } else {
        &entry.group_title
    };
    let group_index = GROUPS
        .iter()
        .position(|candidate| *candidate == group)
        .unwrap_or(GROUPS.len());
    (
        group_index,
        number_key(entry),
        entry.channel.name.to_lowercase(),
    )
}

/// Retain temporarily omitted channels only while the regional API response
/// is complete enough to count absences. Every retained channel receives a new
/// signed stream URL through refresh_stream; old JWT URLs are never reused.
pub fn preserve_previous_channels<F>(
    previous_m3u: &str,
    previous_state: &BTreeMap<String, PreservationRecord>,
    mut current: Vec<PlaylistEntry>,
    mut refresh_stream: F,
) -> Result<(
    Vec<PlaylistEntry>,
    BTreeMap<String, PreservationRecord>,
    usize,
)>
where
    F: FnMut(&str) -> Result<String>,
{
    const MIN_COVERAGE: f64 = 0.80;
    const ABSENCE_CONFIRMATION_RUNS: u32 = 3;

    let previous = previous_entries(previous_m3u);
    if previous.is_empty() {
        let state = current
            .iter()
            .map(|entry| {
                (
                    entry.channel.id.clone(),
                    PreservationRecord {
                        channel: entry.channel.clone(),
                        group_title: entry.group_title.clone(),
                        logo_url: entry.logo_url.clone(),
                        consecutive_absences: 0,
                    },
                )
            })
            .collect();
        return Ok((current, state, 0));
    }

    let mut current_ids: HashSet<String> = current
        .iter()
        .map(|entry| entry.channel.id.trim().to_owned())
        .filter(|id| !id.is_empty())
        .collect();
    let current_streams: HashSet<String> = current
        .iter()
        .map(|entry| entry.stream_url.trim().to_owned())
        .filter(|url| !url.is_empty())
        .collect();
    let mut current_names: HashMap<String, usize> = HashMap::new();
    for entry in &current {
        let name = normalize_name(&entry.channel.name);
        if !name.is_empty() {
            *current_names.entry(name).or_default() += 1;
        }
    }
    // Coverage must measure overlap with the previous catalogue, not the
    // raw size of the new catalogue. New IDs cannot disguise a partial API
    // response; unique-name matches still account for legitimate ID rotation.
    let covered_previous = previous
        .iter()
        .filter(|old| {
            current_ids.contains(&old.id)
                || (!normalize_name(&old.name).is_empty()
                    && current_names.get(&normalize_name(&old.name)) == Some(&1))
        })
        .count();
    let response_complete = covered_previous as f64 / previous.len() as f64 >= MIN_COVERAGE;

    let mut next_state = BTreeMap::new();
    for entry in &current {
        next_state.insert(
            entry.channel.id.clone(),
            PreservationRecord {
                channel: entry.channel.clone(),
                group_title: entry.group_title.clone(),
                logo_url: entry.logo_url.clone(),
                consecutive_absences: 0,
            },
        );
    }

    let mut preserved = 0usize;
    for old in previous {
        if current_ids.contains(&old.id)
            || (!old.stream.is_empty() && current_streams.contains(&old.stream))
        {
            continue;
        }
        let old_name = normalize_name(&old.name);
        if !old_name.is_empty() && current_names.get(&old_name) == Some(&1) {
            continue;
        }

        let prior = previous_state.get(&old.id);
        let mut absences = prior.map_or(0, |record| record.consecutive_absences);
        if response_complete {
            absences = absences.saturating_add(1);
        }
        if absences >= ABSENCE_CONFIRMATION_RUNS {
            continue;
        }

        let mut channel = prior
            .map(|record| record.channel.clone())
            .unwrap_or_else(|| Channel {
                id: old.id.clone(),
                name: old.name.clone(),
                slug: String::new(),
                description: String::new(),
                number: None,
                category: old.group.clone(),
                logo: old.logo.clone(),
                country: String::new(),
                region: String::new(),
                language: String::new(),
            });
        channel.id = old.id.clone();
        if channel.name.is_empty() {
            channel.name = old.name.clone();
        }
        if channel.logo.is_empty() {
            channel.logo = old.logo.clone();
        }
        let group = prior
            .map(|record| record.group_title.clone())
            .filter(|value| !value.is_empty())
            .unwrap_or_else(|| old.group.clone());
        let logo = prior
            .map(|record| record.logo_url.clone())
            .filter(|value| !value.is_empty())
            .unwrap_or_else(|| old.logo.clone());
        let fresh_url = refresh_stream(&channel.id)?;
        if !crate::validation::valid_hls_url(&fresh_url) {
            bail!(
                "URL HLS renovada inválida para canal preservado {}",
                channel.id
            );
        }
        current.push(PlaylistEntry {
            channel: channel.clone(),
            stream_url: fresh_url,
            group_title: if group.is_empty() {
                "Entretenimiento".into()
            } else {
                group.clone()
            },
            logo_url: logo.clone(),
        });
        current_ids.insert(old.id.clone());
        if !old_name.is_empty() {
            *current_names.entry(old_name).or_default() += 1;
        }
        next_state.insert(
            old.id.clone(),
            PreservationRecord {
                channel,
                group_title: group,
                logo_url: logo,
                consecutive_absences: absences,
            },
        );
        preserved += 1;
    }
    if next_state.len() != current.len() {
        bail!(
            "estado de preservación incompleto: {} registros para {} canales",
            next_state.len(),
            current.len()
        );
    }
    Ok((current, next_state, preserved))
}

/// Restore presentation metadata from this repository's previous regional
/// playlist. IDs take priority; a unique normalized name handles regional ID
/// rotation. Existing channel identity and freshly generated stream URLs remain
/// untouched.
pub fn apply_reference_metadata(
    previous_m3u: &str,
    entries: Vec<PlaylistEntry>,
) -> Vec<PlaylistEntry> {
    let mut by_id: HashMap<String, (String, String)> = HashMap::new();
    let mut by_name: HashMap<String, Vec<(String, String)>> = HashMap::new();
    for line in previous_m3u
        .lines()
        .filter(|line| line.trim_start().starts_with("#EXTINF:"))
    {
        let id = attribute(line, "tvg-id");
        let name = attribute(line, "tvg-name");
        if id.is_empty() || name.is_empty() {
            continue;
        }
        let group = attribute(line, "group-title");
        let logo = attribute(line, "tvg-logo");
        by_id.insert(id, (group.clone(), logo.clone()));
        by_name
            .entry(normalize_name(&name))
            .or_default()
            .push((group, logo));
    }
    entries
        .into_iter()
        .map(|mut entry| {
            let reference = by_id.get(&entry.channel.id).cloned().or_else(|| {
                let name = normalize_name(&entry.channel.name);
                by_name
                    .get(&name)
                    .filter(|matches| matches.len() == 1)
                    .and_then(|matches| matches.first().cloned())
            });
            if let Some((group, logo)) = reference {
                if !group.is_empty() {
                    entry.group_title = group;
                }
                if !logo.is_empty() {
                    entry.logo_url = logo;
                }
            }
            entry
        })
        .collect()
}

/// Preserve the previous playlist order without deleting, deduplicating, or
/// rewriting entries. Exact ID wins; a unique unchanged name handles ID rotation.
/// New alternate IDs sharing a name are inserted directly after the prior slot.
pub fn preserve_previous_order(
    previous_m3u: &str,
    entries: Vec<PlaylistEntry>,
    sort_new: bool,
) -> Vec<PlaylistEntry> {
    let previous = previous_entries(previous_m3u);
    if previous.is_empty() {
        if !sort_new {
            return entries;
        }
        let mut result = entries;
        result.sort_by_key(sort_new_key);
        return result;
    }

    let mut by_id: HashMap<String, Vec<usize>> = HashMap::new();
    let mut by_name: HashMap<String, Vec<usize>> = HashMap::new();
    for (index, entry) in entries.iter().enumerate() {
        let id = entry.channel.id.trim();
        if !id.is_empty() {
            by_id.entry(id.to_owned()).or_default().push(index);
        }
        let name = normalize_name(&entry.channel.name);
        if !name.is_empty() {
            by_name.entry(name).or_default().push(index);
        }
    }
    let mut old_name_counts: HashMap<String, usize> = HashMap::new();
    for old in &previous {
        let name = normalize_name(&old.name);
        if !name.is_empty() {
            *old_name_counts.entry(name).or_default() += 1;
        }
    }

    let mut used = HashSet::new();
    let mut ordered = Vec::new();
    for old in &previous {
        let id_candidates = by_id.get(&old.id).map(Vec::as_slice).unwrap_or(&[]);
        let mut matched = id_candidates
            .iter()
            .copied()
            .find(|index| !used.contains(index));
        let name = normalize_name(&old.name);
        if matched.is_none() && !name.is_empty() && old_name_counts.get(&name) == Some(&1) {
            if let Some(candidates) = by_name.get(&name) {
                if candidates.len() == 1 && !used.contains(&candidates[0]) {
                    matched = Some(candidates[0]);
                }
            }
        }
        if let Some(index) = matched {
            used.insert(index);
            ordered.push(entries[index].clone());
        }
    }

    let mut last_position_by_name = HashMap::new();
    for (index, entry) in ordered.iter().enumerate() {
        let name = normalize_name(&entry.channel.name);
        if !name.is_empty() {
            last_position_by_name.insert(name, index);
        }
    }
    let mut insertions: HashMap<usize, Vec<PlaylistEntry>> = HashMap::new();
    let mut unmatched = Vec::new();
    for (index, entry) in entries.into_iter().enumerate() {
        if used.contains(&index) {
            continue;
        }
        let name = normalize_name(&entry.channel.name);
        if let Some(position) = last_position_by_name.get(&name).copied() {
            insertions.entry(position).or_default().push(entry);
        } else {
            unmatched.push(entry);
        }
    }

    let mut result = Vec::with_capacity(
        ordered.len() + unmatched.len() + insertions.values().map(Vec::len).sum::<usize>(),
    );
    for (index, entry) in ordered.into_iter().enumerate() {
        result.push(entry);
        if let Some(alternatives) = insertions.remove(&index) {
            result.extend(alternatives);
        }
    }
    if sort_new {
        unmatched.sort_by_key(sort_new_key);
    }
    result.extend(unmatched);
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::catalog::Channel;
    use serde_json::json;

    fn entry(id: &str, name: &str, group: &str, number: i64) -> PlaylistEntry {
        PlaylistEntry {
            channel: Channel {
                id: id.into(),
                name: name.into(),
                slug: String::new(),
                description: String::new(),
                number: Some(json!(number)),
                category: group.into(),
                logo: String::new(),
                country: "CL".into(),
                region: "CL".into(),
                language: "es-CL".into(),
            },
            stream_url: format!("https://cdn.test/{id}/master.m3u8"),
            group_title: group.into(),
            logo_url: String::new(),
        }
    }

    #[test]
    fn preserves_missing_channel_for_two_complete_runs_then_removes_on_third() {
        // A complete response retains 9 of 10 previous catalogue identities;
        // the tenth channel is temporarily omitted.
        let mut lines = vec!["#EXTM3U".to_owned()];
        for index in 0..10 {
            lines.push(format!(
                "#EXTINF:-1 tvg-id=\"id-{index}\" tvg-name=\"Canal {index}\" group-title=\"Series\",Canal {index}"
            ));
            lines.push(format!("https://cdn.test/{index}/master.m3u8"));
        }
        let previous = lines.join("\n");
        let make_current = || {
            (0..9)
                .map(|index| {
                    entry(
                        &format!("id-{index}"),
                        &format!("Canal {index}"),
                        "Series",
                        index,
                    )
                })
                .collect::<Vec<_>>()
        };
        let mut state = BTreeMap::new();

        for expected in [1_u32, 2] {
            let (next, snapshot, count) =
                preserve_previous_channels(&previous, &state, make_current(), |id| {
                    Ok(format!("https://fresh.test/{id}/master.m3u8"))
                })
                .unwrap();
            assert_eq!(count, 1);
            assert_eq!(next.len(), 10);
            let retained = next.iter().find(|item| item.channel.id == "id-9").unwrap();
            assert!(retained.stream_url.contains("fresh.test"));
            assert_eq!(snapshot["id-9"].consecutive_absences, expected);
            state = snapshot;
        }

        let (next, _, count) =
            preserve_previous_channels(&previous, &state, make_current(), |id| {
                Ok(format!("https://fresh.test/{id}/master.m3u8"))
            })
            .unwrap();
        assert_eq!(count, 0);
        assert_eq!(next.len(), 9);
        assert!(next.iter().all(|item| item.channel.id != "id-9"));
    }

    #[test]
    fn many_new_channels_cannot_hide_a_partial_previous_catalog() {
        let mut lines = vec!["#EXTM3U".to_owned()];
        for index in 0..10 {
            lines.push(format!(
                "#EXTINF:-1 tvg-id=\"id-{index}\" tvg-name=\"Canal {index}\",Canal {index}"
            ));
            lines.push(format!("https://cdn.test/{index}/master.m3u8"));
        }
        let previous = lines.join("\n");
        let mut current: Vec<PlaylistEntry> = (0..7)
            .map(|index| {
                entry(
                    &format!("id-{index}"),
                    &format!("Canal {index}"),
                    "Series",
                    index,
                )
            })
            .collect();
        current.extend((0..20).map(|index| {
            entry(
                &format!("new-{index}"),
                &format!("Nuevo {index}"),
                "Series",
                100 + index,
            )
        }));
        let (next, snapshot, preserved) =
            preserve_previous_channels(&previous, &BTreeMap::new(), current, |id| {
                Ok(format!("https://fresh.test/{id}/master.m3u8"))
            })
            .unwrap();
        assert_eq!(preserved, 3);
        assert_eq!(next.len(), 30);
        for index in 7..10 {
            assert_eq!(snapshot[&format!("id-{index}")].consecutive_absences, 0);
        }
    }

    #[test]
    fn partial_catalog_does_not_increment_absence_counter() {
        let mut lines = vec!["#EXTM3U".to_owned()];
        for index in 0..10 {
            lines.push(format!(
                "#EXTINF:-1 tvg-id=\"id-{index}\" tvg-name=\"Canal {index}\",Canal {index}"
            ));
            lines.push(format!("https://cdn.test/{index}/master.m3u8"));
        }
        let previous = lines.join("\n");
        let mut state = BTreeMap::new();
        for index in 1..10 {
            state.insert(
                format!("id-{index}"),
                PreservationRecord {
                    channel: entry(
                        &format!("id-{index}"),
                        &format!("Canal {index}"),
                        "Series",
                        index,
                    )
                    .channel,
                    group_title: "Series".into(),
                    logo_url: String::new(),
                    consecutive_absences: 2,
                },
            );
        }
        let current = vec![entry("id-0", "Canal 0", "Series", 0)];
        let (next, snapshot, count) =
            preserve_previous_channels(&previous, &state, current, |id| {
                Ok(format!("https://fresh.test/{id}/master.m3u8"))
            })
            .unwrap();
        assert_eq!(count, 9);
        assert_eq!(snapshot["id-1"].consecutive_absences, 2);
        assert_eq!(next.len(), 10);
    }

    #[test]
    fn restores_previous_group_and_logo_by_id_or_unique_name() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"old-id\" tvg-name=\"Canal Uno\" tvg-logo=\"https://logo.test/one.png\" group-title=\"Competencia\",Canal Uno\nhttps://cdn.test/old.m3u8\n";
        let input = vec![
            entry("old-id", "Canal Uno actualizado", "Series", 1),
            entry("rotated-id", "Canal Dos", "Entretenimiento", 2),
        ];
        let mut input = input;
        input[1].channel.name = "Canal Uno".into();
        let restored = apply_reference_metadata(previous, input);
        assert_eq!(restored[0].group_title, "Competencia");
        assert_eq!(restored[0].logo_url, "https://logo.test/one.png");
        assert_eq!(restored[1].group_title, "Competencia");
        assert_eq!(restored[1].logo_url, "https://logo.test/one.png");
    }

    #[test]
    fn keeps_previous_slots_and_appends_new_channels() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"b\" tvg-name=\"Canal B\",Canal B\nhttps://cdn.test/b.m3u8\n#EXTINF:-1 tvg-id=\"a\" tvg-name=\"Canal A\",Canal A\nhttps://cdn.test/a.m3u8\n";
        let input = vec![
            entry("new", "Nuevo", "Series", 1),
            entry("a", "Canal A actualizado", "Series", 2),
            entry("b", "Canal B", "Series", 3),
        ];
        let result = preserve_previous_order(previous, input, true);
        assert_eq!(
            result
                .iter()
                .map(|x| x.channel.id.as_str())
                .collect::<Vec<_>>(),
            vec!["b", "a", "new"]
        );
    }

    #[test]
    fn inserts_same_name_alternatives_next_to_original() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"original\" tvg-name=\"Canal Uno\",Canal Uno\nhttps://cdn.test/original.m3u8\n#EXTINF:-1 tvg-id=\"other\" tvg-name=\"Otro\",Otro\nhttps://cdn.test/other.m3u8\n";
        let input = vec![
            entry("original", "Canal Uno", "Series", 1),
            entry("other", "Otro", "Series", 2),
            entry("alternative", "Canal Uno", "Series", 3),
            entry("new", "Nuevo", "Deportes", 4),
        ];
        let result = preserve_previous_order(previous, input, false);
        assert_eq!(
            result
                .iter()
                .map(|x| x.channel.id.as_str())
                .collect::<Vec<_>>(),
            vec!["original", "alternative", "other", "new"]
        );
    }

    #[test]
    fn unique_name_match_keeps_slot_after_id_rotation() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"old-id\" tvg-name=\"Canal Uno\",Canal Uno\nhttps://cdn.test/old.m3u8\n";
        let input = vec![
            entry("new-id", "Canal Uno", "Series", 1),
            entry("new", "Canal Nuevo", "Series", 2),
        ];
        let result = preserve_previous_order(previous, input, true);
        assert_eq!(result[0].channel.id, "new-id");
    }

    #[test]
    fn ambiguous_duplicate_names_do_not_steal_previous_slots() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"old-a\" tvg-name=\"Duplicado\",Duplicado\nhttps://cdn.test/a.m3u8\n#EXTINF:-1 tvg-id=\"old-b\" tvg-name=\"Duplicado\",Duplicado\nhttps://cdn.test/b.m3u8\n";
        let input = vec![
            entry("new-a", "Duplicado", "Series", 1),
            entry("new-b", "Duplicado", "Series", 2),
        ];
        let result = preserve_previous_order(previous, input, false);
        assert_eq!(result.len(), 2);
        assert_eq!(result[0].channel.id, "new-a");
        assert_eq!(result[1].channel.id, "new-b");
    }
}
