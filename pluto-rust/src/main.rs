use clap::{Parser, Subcommand};
use tracing_subscriber::EnvFilter;

use pluto_rust::{
    client::PlutoClient,
    config::RuntimeConfig,
    playlist::{PlaylistEntry, render_m3u},
    regions::{all_regions, get_region},
    validation::{validate_fresh_jwt_urls, validate_playlist_content},
};

#[derive(Debug, Parser)]
#[command(
    name = "pluto-rust",
    about = "Pluto generator migration candidate (non-publishing)"
)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Debug, Subcommand)]
enum Command {
    /// Verify that the isolated Rust candidate starts correctly.
    SelfCheck,
    /// Fetch one live regional catalog, build and validate M3U in memory. Never writes or publishes.
    RegionCheck {
        /// Region code, e.g. cl, mx, us.
        #[arg(long)]
        region: String,
    },
    /// List configured Pluto markets without network access.
    Regions,
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();

    let cli = Cli::parse();
    match cli.command {
        Command::SelfCheck => {
            let regions = all_regions();
            anyhow::ensure!(regions.len() == 30, "Se esperaban 30 regiones Pluto");
            println!("pluto-rust candidate initialized; {} regions; publishing disabled", regions.len());
        }
        Command::Regions => {
            for region in all_regions() {
                println!("{}\t{}\t{}\t{}", region.code, region.country, region.language, region.name);
            }
        }
        Command::RegionCheck { region: code } => {
            let region = get_region(&code)?;
            let config = RuntimeConfig::default();
            let mut client = PlutoClient::new(region.clone(), config.request_timeout)?;
            // Always obtain a fresh session for this invocation.
            client.ensure_fresh_session().await?;
            let channels = client.get_normalized_channels().await?;
            anyhow::ensure!(!channels.is_empty(), "{} devolvió un catálogo vacío", region.code);

            let entries: Vec<PlaylistEntry> = channels.iter().map(|item| PlaylistEntry {
                channel: item.channel.clone(),
                stream_url: item.stream.clone(),
                group_title: item.category.clone(),
                logo_url: if item.channel.logo.is_empty() {
                    format!("https://images.pluto.tv/channels/{}/colorLogoPNG.png", item.channel.id)
                } else {
                    item.channel.logo.clone()
                },
            }).collect();

            let playlist = render_m3u(&entries)?;
            let expected_unique_streams = entries
                .iter()
                .map(|entry| entry.stream_url.as_str())
                .collect::<std::collections::HashSet<_>>()
                .len();
            let rendered = validate_playlist_content(&playlist, expected_unique_streams)?;
            anyhow::ensure!(
                rendered == expected_unique_streams,
                "M3U incompleta: {} URLs únicas esperadas, {} generadas",
                expected_unique_streams,
                rendered
            );
            let urls: Vec<String> = entries.iter().map(|entry| entry.stream_url.clone()).collect();
            let now = chrono::Utc::now().timestamp();
            let earliest_expiry = validate_fresh_jwt_urls(&urls, now, 300)?;

            println!(
                "REGION CHECK OK: {} | catálogo={} | M3U={} | JWT mínimo restante={}s",
                region.code.to_uppercase(),
                channels.len(),
                rendered,
                earliest_expiry - now
            );
            println!("Salida solo en memoria: no se escribió ningún archivo ni se publicó nada.");
        }
    }
    Ok(())
}
