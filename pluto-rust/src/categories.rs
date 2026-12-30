use crate::catalog::Channel;
use std::{collections::HashMap, sync::OnceLock};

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
];

const KEYWORDS: &[(&str, &[&str])] = &[
    ("South Park", &["south park"]),
    (
        "Zona Paranormal",
        &[
            "paranormal",
            "misterio",
            "ghost",
            "fantasma",
            "terror",
            "haunted",
            "exorc",
        ],
    ),
    (
        "Anime",
        &[
            "anime",
            "animax",
            "tokusato",
            "naruto",
            "pokemon",
            "dragon ball",
            "one piece",
            "bleach",
            "my hero",
            "jujutsu",
            "gaming",
            "game",
            "videojuego",
        ],
    ),
    (
        "Infantil",
        &[
            "infantil",
            "kids",
            "kid",
            "baby",
            "nick",
            "nickelodeon",
            "nick jr",
            "disney junior",
            "cartoon",
            "bob esponja",
            "spongebob",
            "paw patrol",
            "peppa",
        ],
    ),
    (
        "Deportes",
        &[
            "deporte",
            "sport",
            "futbol",
            "fútbol",
            "football",
            "soccer",
            "nba",
            "nfl",
            "mlb",
            "ufc",
            "tennis",
            "tenis",
            "golf",
            "box",
            "wrestling",
            "lucha",
        ],
    ),
    (
        "Noticias",
        &[
            "noticia", "news", "cnn", "reuters", "24 horas", "telesur", "telesur",
        ],
    ),
    (
        "Música",
        &[
            "music",
            "música",
            "mtv",
            "vh1",
            "vevo",
            "concert",
            "concierto",
            "hits",
            "rock",
            "pop",
            "radio",
            "karaoke",
        ],
    ),
    (
        "Novelas",
        &["novela", "novelas", "telenovela", "telenovelas", "romance"],
    ),
    (
        "Reality",
        &[
            "reality",
            "reality tv",
            "love island",
            "survivor",
            "big brother",
            "masterchef",
            "master chef",
            "gran hermano",
            "vida real",
        ],
    ),
    (
        "Competencia",
        &[
            "competencia",
            "challenge",
            "game show",
            "concurso",
            "concurso",
            "batal",
            "battle",
        ],
    ),
    (
        "Comedia",
        &[
            "comedia",
            "comedy",
            "laugh",
            "simpson",
            "chavo",
            "chespirito",
            "just for laughs",
            "south park",
        ],
    ),
    (
        "Retro",
        &[
            "retro", "classic", "clásico", "vintage", "old", "años 80", "años 90",
        ],
    ),
    ("Teen", &["teen", "adolesc", "youth", "young"]),
    (
        "Cine",
        &[
            "película",
            "peliculas",
            "movie",
            "movies",
            "cine",
            "film",
            "acción",
            "accion",
            "thriller",
            "western",
            "sci-fi",
        ],
    ),
    (
        "Investigación",
        &[
            "investigación",
            "investigacion",
            "investigation",
            "crime",
            "crimen",
            "forensic",
            "forense",
            "detective",
        ],
    ),
    (
        "Documentales",
        &["documental", "documentary", "documentales"],
    ),
    (
        "Cultura",
        &[
            "cultura",
            "culture",
            "historia del arte",
            "arte",
            "patrimonio",
        ],
    ),
    (
        "Noticieros",
        &[
            "informativo",
            "informativos",
            "information",
            "informational",
        ],
    ),
    (
        "Curiosidad",
        &[
            "curios", "amazing", "wonders", "science", "ciencia", "history", "historia",
        ],
    ),
    (
        "Estilo De Vida",
        &[
            "lifestyle",
            "estilo de vida",
            "cocina",
            "cooking",
            "food",
            "comida",
            "viaje",
            "travel",
            "hogar",
            "home",
            "fashion",
            "moda",
        ],
    ),
    (
        "Entretenimiento",
        &[
            "entretenimiento",
            "entertainment",
            "talk",
            "show",
            "celebrity",
            "celebridades",
        ],
    ),
    (
        "Series",
        &[
            "series",
            "serie",
            "sitcom",
            "crime drama",
            "star trek",
            "walking dead",
            "z nation",
            "drama",
        ],
    ),
];

fn overrides() -> &'static HashMap<String, String> {
    static OVERRIDES: OnceLock<HashMap<String, String>> = OnceLock::new();
    OVERRIDES.get_or_init(|| {
        serde_json::from_str(include_str!("../data/channel_overrides.json"))
            .expect("channel_overrides.json debe ser JSON válido")
    })
}

pub fn classify(channel: &Channel) -> String {
    if let Some(group) = overrides().get(&channel.name) {
        return group.clone();
    }
    let text = format!(
        "{} {} {} {}",
        channel.name, channel.slug, channel.description, channel.category
    )
    .split_whitespace()
    .collect::<Vec<_>>()
    .join(" ")
    .to_lowercase();
    for group in GROUPS {
        if let Some((_, keywords)) = KEYWORDS.iter().find(|(candidate, _)| candidate == group) {
            if keywords.iter().any(|keyword| text.contains(keyword)) {
                return (*group).to_owned();
            }
        }
    }
    let raw = channel.category.to_lowercase();
    if raw.contains("sport") {
        return "Deportes".into();
    }
    if raw.contains("news") {
        return "Noticias".into();
    }
    if raw.contains("music") {
        return "Música".into();
    }
    if raw.contains("kids") || raw.contains("child") {
        return "Infantil".into();
    }
    if raw.contains("movie") || raw.contains("film") {
        return "Películas".into();
    }
    if raw.contains("series") {
        return "Series".into();
    }
    "Entretenimiento".into()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_overrides_take_precedence() {
        let channel = Channel {
            id: "x".into(),
            name: "Robot Wars by MECH+ – Pluto TV".into(),
            slug: String::new(),
            description: String::new(),
            number: None,
            category: "Entertainment".into(),
            logo: String::new(),
            country: "MX".into(),
            region: "MX".into(),
            language: "es-MX".into(),
        };
        assert_eq!(classify(&channel), "Competencia");
        assert_eq!(overrides().len(), 163);
    }

    #[test]
    fn whitespace_normalization_matches_python_classifier() {
        let channel = Channel {
            id: "x".into(),
            name: "Pluto   TV".into(),
            slug: String::new(),
            description: "  Documentales   de naturaleza ".into(),
            number: None,
            category: String::new(),
            logo: String::new(),
            country: "MX".into(),
            region: "MX".into(),
            language: "es-MX".into(),
        };
        assert_eq!(classify(&channel), "Documentales");
    }

    #[test]
    fn keyword_classification_matches_python_priority() {
        let channel = Channel {
            id: "x".into(),
            name: "Documentales de naturaleza".into(),
            slug: String::new(),
            description: String::new(),
            number: None,
            category: String::new(),
            logo: String::new(),
            country: "MX".into(),
            region: "MX".into(),
            language: "es-MX".into(),
        };
        assert_eq!(classify(&channel), "Documentales");
    }
    #[test]
    fn news_keywords_match_python_classifier() {
        for name in ["CNN", "Reuters", "24 horas"] {
            let channel = Channel {
                id: "news-test".into(),
                name: name.into(),
                slug: String::new(),
                description: String::new(),
                number: None,
                category: String::new(),
                logo: String::new(),
                country: "CL".into(),
                region: "CL".into(),
                language: "es-CL".into(),
            };
            assert_eq!(
                classify(&channel),
                "Noticias",
                "falló la palabra clave {name}"
            );
        }
    }
}
