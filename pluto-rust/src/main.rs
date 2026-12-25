use clap::{Parser, Subcommand};
use tracing_subscriber::EnvFilter;

use pluto_rust::{
    client::PlutoClient,
    config::RuntimeConfig,
    orchestrator::run_all_regions,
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
    /// Fetch, render and validate all 30 live markets with bounded concurrency. Never writes or publishes.
    AllRegionsCheck,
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
            println!(
                "pluto-rust candidate initialized; {} regions; publishing disabled",
                regions.len()
            );
        }
        Command::Regions => {
            for region in all_regions() {
                println!(
                    "{}\t{}\t{}\t{}",
                    region.code, region.country, region.language, region.name
                );
            }
        }
        Command::RegionCheck { region: code } => {
            let region = get_region(&code)?;
            let config = RuntimeConfig::default();
            let mut client = PlutoClient::new(region.clone(), config.request_timeout)?;
            client.ensure_fresh_session().await?;
            let channels = client.get_normalized_channels().await?;
            anyhow::ensure!(
                !channels.is_empty(),
                "{} devolvió un catálogo vacío",
                region.code
            );

            let entries: Vec<PlaylistEntry> = channels
                .iter()
                .map(|item| PlaylistEntry {
                    channel: item.channel.clone(),
                    stream_url: item.stream.clone(),
                    group_title: item.category.clone(),
                    logo_url: if item.channel.logo.is_empty() {
                        format!(
                            "https://images.pluto.tv/channels/{}/colorLogoPNG.png",
                            item.channel.id
                        )
                    } else {
                        item.channel.logo.clone()
                    },
                })
                .collect();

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
            let urls: Vec<String> = entries
                .iter()
                .map(|entry| entry.stream_url.clone())
                .collect();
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
        Command::AllRegionsCheck => {
            let config = RuntimeConfig::default();
            let full = run_all_regions(&config).await?;
            println!(
                "ALL REGIONS CHECK OK: {}/30 mercados | {} canales",
                full.regions.len(),
                full.total_channels
            );
            println!(
                "HLS HEALTH: {} OK / {} fallos / {} URLs únicas / guard={}",
                full.health.ok,
                full.health.failed,
                full.health.unique_streams,
                if full.health.publication_guard.ok {
                    "OK"
                } else {
                    "BLOQUEADO"
                }
            );
            for region in &full.regions {
                println!(
                    "{}: {} canales ({} preservados) | JWT expira en {}",
                    region.code.to_uppercase(),
                    region.channel_count,
                    region.preserved_channels,
                    region.minimum_jwt_expiry
                );
            }
            println!(
                "AGREGADOS: LATAM={} | Mundial={}",
                full.latam_playlist.matches("#EXTINF:").count(),
                full.worldwide_playlist.matches("#EXTINF:").count()
            );
            println!(
                "Las 30 M3U y ambos agregados se validaron en memoria. No se escribió ningún archivo ni se publicó nada."
            );
        }
    }
    Ok(())
}
