//! Isolated Rust implementation of the Pluto generator.
//!
//! Safety contract:
//! - This crate does not publish playlists or write into pluto/output.
//! - Python remains the production implementation until parity is proven.
//! - Every execution obtains fresh regional session tokens.
//! - Network checks must be bounded by explicit timeouts and retry budgets.

pub mod catalog;
pub mod categories;
pub mod client;
pub mod config;
pub mod health;
pub mod hls;
pub mod orchestrator;
pub mod playlist;
pub mod preservation;
pub mod regions;
pub mod validation;
