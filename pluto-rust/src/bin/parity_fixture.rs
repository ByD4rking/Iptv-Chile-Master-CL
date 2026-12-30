use anyhow::{Context, Result};
use pluto_rust::{
    catalog::{Channel, normalize_channel},
    playlist::{PlaylistEntry, render_m3u},
    preservation::preserve_previous_order,
};
use serde_json::{Value, json};
use std::io::{self, Read};

fn main() -> Result<()> {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input)?;
    let rows: Value = serde_json::from_str(&input).context("fixture JSON inválido")?;
    let channels = rows
        .get("channels")
        .and_then(Value::as_array)
        .context("fixture debe contener channels[]")?;
    let mut normalized = Vec::with_capacity(channels.len());
    let mut entries = Vec::with_capacity(channels.len());
    for row in channels {
        let channel = Channel::from_pluto(row, "", "")?;
        let stream = row
            .get("stream")
            .and_then(Value::as_str)
            .context("fixture sin stream")?
            .to_owned();
        let item = normalize_channel(channel, stream.clone());
        entries.push(PlaylistEntry {
            channel: item.channel.clone(),
            stream_url: stream,
            group_title: item.category.clone(),
            logo_url: item.channel.logo.clone(),
        });
        normalized.push(item);
    }
    // With no historical playlist, the production preservation routine applies
    // the same canonical group/number/name ordering used for newly discovered rows.
    let ordered = preserve_previous_order("", entries, true);
    let playlist = render_m3u(&ordered)?;
    println!(
        "{}",
        serde_json::to_string(&json!({
            "normalized": normalized,
            "playlist": playlist
        }))?
    );
    Ok(())
}
