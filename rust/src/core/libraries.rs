//! Bibliotecas por plataforma (PIC18/XC8 em pastas, Arduino via arduino-cli,
//! MicroPython via `mpremote mip`). Porte simplificado de core/libraries.py.
use super::paths;
use serde::Deserialize;
use std::path::PathBuf;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Platform {
    Pic18Xc8,
    Arduino,
    MicroPython,
}

impl Platform {
    pub fn title(self) -> &'static str {
        match self {
            Platform::Pic18Xc8 => "PIC18F4550 · C (XC8)",
            Platform::Arduino => "Arduino (arduino-cli)",
            Platform::MicroPython => "MicroPython (/lib da placa)",
        }
    }
}

/// Plataforma da placa e linguagem selecionadas (None = sem bibliotecas).
pub fn platform_for(board_id: &str, python: bool) -> Option<Platform> {
    match board_id {
        "pic18f4550" => Some(Platform::Pic18Xc8),
        "esp32" | "esp32s3" | "esp32c3" => Some(if python { Platform::MicroPython } else { Platform::Arduino }),
        "arduino_r4_wifi" => Some(Platform::Arduino),
        "rpi_pico" | "rpi_pico2" if python => Some(Platform::MicroPython),
        _ => None,
    }
}

#[derive(Clone, Debug, Default)]
pub struct Library {
    pub name: String,
    pub description: String,
    pub author: String,
    pub tags: Vec<String>,
    pub version: String,
    /// Linha para "Adicionar ao código".
    pub include: String,
    pub path: Option<PathBuf>,
}

#[derive(Deserialize, Default)]
struct Meta {
    #[serde(default)]
    nome: String,
    #[serde(default)]
    descricao: String,
    #[serde(default)]
    autor: String,
    #[serde(default)]
    tags: Vec<String>,
    #[serde(default)]
    versao: String,
    #[serde(default)]
    incluir: String,
}

pub fn pic18_root() -> PathBuf {
    paths::libraries_root().join("pic18_xc8")
}

/// Pastas das bibliotecas PIC18 instaladas (passadas ao XC8 com -I).
pub fn pic18_include_dirs() -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = std::fs::read_dir(pic18_root())
        .map(|rd| rd.flatten().map(|e| e.path()).filter(|p| p.is_dir() && has_header(p)).collect())
        .unwrap_or_default();
    v.sort();
    v
}

fn has_header(p: &std::path::Path) -> bool {
    std::fs::read_dir(p)
        .map(|rd| rd.flatten().any(|e| e.path().extension().is_some_and(|x| x == "h")))
        .unwrap_or(false)
}

/// Bibliotecas PIC18 instaladas (bibliotecas/pic18_xc8/<nome>/).
pub fn pic18_list() -> Vec<Library> {
    pic18_include_dirs()
        .into_iter()
        .map(|dir| {
            let meta: Meta = std::fs::read_to_string(dir.join("biblioteca.json"))
                .ok()
                .and_then(|s| serde_json::from_str(&s).ok())
                .unwrap_or_default();
            let mut headers: Vec<String> = std::fs::read_dir(&dir)
                .map(|rd| {
                    rd.flatten()
                        .map(|e| e.path())
                        .filter(|p| p.extension().is_some_and(|x| x == "h"))
                        .filter(|p| !p.file_stem().unwrap_or_default().to_string_lossy().ends_with("_dados"))
                        .map(|p| p.file_name().unwrap().to_string_lossy().to_string())
                        .collect()
                })
                .unwrap_or_default();
            headers.sort();
            let dir_name = dir.file_name().unwrap_or_default().to_string_lossy().to_string();
            Library {
                name: if meta.nome.is_empty() { dir_name } else { meta.nome },
                description: meta.descricao,
                author: meta.autor,
                tags: meta.tags,
                version: if meta.versao.is_empty() { "sem versão".into() } else { meta.versao },
                include: if !meta.incluir.is_empty() {
                    meta.incluir
                } else {
                    headers.first().map(|h| format!("#include \"{h}\"")).unwrap_or_default()
                },
                path: Some(dir),
            }
        })
        .collect()
}

/// Sugestões do catálogo micropython-lib.
pub const MICROPYTHON_LIB: &[(&str, &str)] = &[
    ("umqtt.simple", "Cliente MQTT simples"),
    ("umqtt.robust", "Cliente MQTT com reconexão automática"),
    ("requests", "Cliente HTTP (GET/POST)"),
    ("aioble", "Bluetooth Low Energy assíncrono (ESP32, Pico W)"),
    ("sdcard", "Cartão SD via SPI"),
    ("logging", "Log no estilo do Python"),
];
