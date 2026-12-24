//! Historical playlist-order preservation ported from Pluto's Python generator.
//! Existing channel slots are retained; newly discovered alternatives with the
//! same unique name are placed beside that channel, and other new entries are
//! appended in the canonical category/number order.

use crate::playlist::PlaylistEntry;
use std::collections::{HashMap, HashSet};

const GROUPS: &[&str] = &[
    "Anime", "Comedia", "Competencia", "Cultura", "Curiosidad", "Deportes",
    "Documentales", "Entretenimiento", "Estilo De Vida", "Investigación",
    "Infantil", "Noticieros", "Música", "Noticias", "Novelas", "Cine",
    "Reality", "Retro", "Series", "South Park", "Teen", "Zona Paranormal", "Otros",
];

#[derive(Debug, Clone, Default)]
struct PreviousEntry {
    id: String,
    name: String,
}

fn normalize_name(value: &str) -> String {
    value.split_whitespace().collect::<Vec<_>>().join(" ").to_lowercase()
}

fn attribute(line: &str, wanted: &str) -> String {
    // EXTINF begins with "#EXTINF:-1"; attributes start after that prefix.
    let line = line.find(char::is_whitespace).map(|index| &line[index..]).unwrap_or(line);
    let bytes = line.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        while i < bytes.len() && (bytes[i].is_ascii_whitespace() || bytes[i] == b',') { i += 1; }
        let start = i;
        while i < bytes.len() && bytes[i] != b'=' && bytes[i] != b',' { i += 1; }
        if i >= bytes.len() || bytes[i] != b'=' {
            while i < bytes.len() && bytes[i] != b',' { i += 1; }
            continue;
        }
        let key = line[start..i].trim();
        i += 1;
        let value = if i < bytes.len() && bytes[i] == b'"' {
            i += 1;
            let start_value = i;
            while i < bytes.len() && bytes[i] != b'"' { i += 1; }
            let result = line[start_value..i].to_owned();
            if i < bytes.len() { i += 1; }
            result
        } else {
            let start_value = i;
            while i < bytes.len() && bytes[i] != b',' { i += 1; }
            line[start_value..i].trim().to_owned()
        };
        if key.eq_ignore_ascii_case(wanted) { return value; }
    }
    String::new()
}

fn previous_entries(content: &str) -> Vec<PreviousEntry> {
    content.lines().filter(|line| line.trim_start().starts_with("#EXTINF:"))
        .filter_map(|line| {
            let id = attribute(line, "tvg-id");
            let name = attribute(line, "tvg-name");
            if id.is_empty() || name.is_empty() { None }
            else { Some(PreviousEntry { id, name }) }
        }).collect()
}

fn number_key(entry: &PlaylistEntry) -> i64 {
    entry.channel.number.as_ref().and_then(|value| {
        value.as_i64().or_else(|| value.as_str().and_then(|raw| raw.parse::<i64>().ok()))
    }).unwrap_or(999_999)
}

fn sort_new_key(entry: &PlaylistEntry) -> (usize, i64, String) {
    let group = if entry.group_title.is_empty() { "Otros" } else { &entry.group_title };
    let group_index = GROUPS.iter().position(|candidate| *candidate == group).unwrap_or(GROUPS.len());
    (group_index, number_key(entry), entry.channel.name.to_lowercase())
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
    for line in previous_m3u.lines().filter(|line| line.trim_start().starts_with("#EXTINF:")) {
        let id = attribute(line, "tvg-id");
        let name = attribute(line, "tvg-name");
        if id.is_empty() || name.is_empty() { continue; }
        let group = attribute(line, "group-title");
        let logo = attribute(line, "tvg-logo");
        by_id.insert(id, (group, logo.clone()));
        by_name.entry(normalize_name(&name)).or_default().push((group, logo));
    }
    entries.into_iter().map(|mut entry| {
        let reference = by_id.get(&entry.channel.id).cloned().or_else(|| {
            let name = normalize_name(&entry.channel.name);
            by_name.get(&name).filter(|matches| matches.len() == 1)
                .and_then(|matches| matches.first().cloned())
        });
        if let Some((group, logo)) = reference {
            if !group.is_empty() { entry.group_title = group; }
            if !logo.is_empty() { entry.logo_url = logo; }
        }
        entry
    }).collect()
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
        if !sort_new { return entries; }
        let mut result = entries;
        result.sort_by_key(sort_new_key);
        return result;
    }

    let mut by_id: HashMap<String, Vec<usize>> = HashMap::new();
    let mut by_name: HashMap<String, Vec<usize>> = HashMap::new();
    for (index, entry) in entries.iter().enumerate() {
        let id = entry.channel.id.trim();
        if !id.is_empty() { by_id.entry(id.to_owned()).or_default().push(index); }
        let name = normalize_name(&entry.channel.name);
        if !name.is_empty() { by_name.entry(name).or_default().push(index); }
    }
    let mut old_name_counts: HashMap<String, usize> = HashMap::new();
    for old in &previous {
        let name = normalize_name(&old.name);
        if !name.is_empty() { *old_name_counts.entry(name).or_default() += 1; }
    }

    let mut used = HashSet::new();
    let mut ordered = Vec::new();
    for old in &previous {
        let id_candidates = by_id.get(&old.id).map(Vec::as_slice).unwrap_or(&[]);
        let mut matched = id_candidates.iter().copied().find(|index| !used.contains(index));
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
        if !name.is_empty() { last_position_by_name.insert(name, index); }
    }
    let mut insertions: HashMap<usize, Vec<PlaylistEntry>> = HashMap::new();
    let mut unmatched = Vec::new();
    for (index, entry) in entries.into_iter().enumerate() {
        if used.contains(&index) { continue; }
        let name = normalize_name(&entry.channel.name);
        if let Some(position) = last_position_by_name.get(&name).copied() {
            insertions.entry(position).or_default().push(entry);
        } else {
            unmatched.push(entry);
        }
    }

    let mut result = Vec::with_capacity(ordered.len() + unmatched.len() + insertions.values().map(Vec::len).sum::<usize>());
    for (index, entry) in ordered.into_iter().enumerate() {
        result.push(entry);
        if let Some(alternatives) = insertions.remove(&index) { result.extend(alternatives); }
    }
    if sort_new { unmatched.sort_by_key(sort_new_key); }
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
                id: id.into(), name: name.into(), slug: String::new(), description: String::new(),
                number: Some(json!(number)), category: group.into(), logo: String::new(),
                country: "CL".into(), region: "CL".into(), language: "es-CL".into(),
            },
            stream_url: format!("https://cdn.test/{id}/master.m3u8"),
            group_title: group.into(),
            logo_url: String::new(),
        }
    }

    #[test]
    fn restores_previous_group_and_logo_by_id_or_unique_name() {
        let previous = "#EXTM3U\\n#EXTINF:-1 tvg-id=\\"old-id\\" tvg-name=\\"Canal Uno\\" tvg-logo=\\"https://logo.test/one.png\\" group-title=\\"Competencia\\",Canal Uno\\nhttps://cdn.test/old.m3u8\\n";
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
        let input = vec![entry("new", "Nuevo", "Series", 1), entry("a", "Canal A actualizado", "Series", 2), entry("b", "Canal B", "Series", 3)];
        let result = preserve_previous_order(previous, input, true);
        assert_eq!(result.iter().map(|x| x.channel.id.as_str()).collect::<Vec<_>>(), vec!["b", "a", "new"]);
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
        assert_eq!(result.iter().map(|x| x.channel.id.as_str()).collect::<Vec<_>>(), vec!["original", "alternative", "other", "new"]);
    }

    #[test]
    fn unique_name_match_keeps_slot_after_id_rotation() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"old-id\" tvg-name=\"Canal Uno\",Canal Uno\nhttps://cdn.test/old.m3u8\n";
        let input = vec![entry("new-id", "Canal Uno", "Series", 1), entry("new", "Canal Nuevo", "Series", 2)];
        let result = preserve_previous_order(previous, input, true);
        assert_eq!(result[0].channel.id, "new-id");
    }

    #[test]
    fn ambiguous_duplicate_names_do_not_steal_previous_slots() {
        let previous = "#EXTM3U\n#EXTINF:-1 tvg-id=\"old-a\" tvg-name=\"Duplicado\",Duplicado\nhttps://cdn.test/a.m3u8\n#EXTINF:-1 tvg-id=\"old-b\" tvg-name=\"Duplicado\",Duplicado\nhttps://cdn.test/b.m3u8\n";
        let input = vec![entry("new-a", "Duplicado", "Series", 1), entry("new-b", "Duplicado", "Series", 2)];
        let result = preserve_previous_order(previous, input, false);
        assert_eq!(result.len(), 2);
        assert_eq!(result[0].channel.id, "new-a");
        assert_eq!(result[1].channel.id, "new-b");
    }
}
