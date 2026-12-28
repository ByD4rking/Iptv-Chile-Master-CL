use anyhow::{Context, Result};
use pluto_rust::catalog::{Channel, normalize_channel};
use serde_json::Value;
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
    for row in channels {
        let channel = Channel::from_pluto(row, "", "")?;
        let stream = row
            .get("stream")
            .and_then(Value::as_str)
            .context("fixture sin stream")?
            .to_owned();
        normalized.push(normalize_channel(channel, stream));
    }
    println!("{}", serde_json::to_string(&normalized)?);
    Ok(())
}
