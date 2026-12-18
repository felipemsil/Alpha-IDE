//! Configurações salvas em JSON na pasta de configuração do usuário.
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Serialize, Deserialize, Clone, Debug)]
#[serde(default)]
pub struct Settings {
    pub board_id: String,
    pub recents: Vec<PathBuf>,
    pub open_files: Vec<PathBuf>,
    pub project_dir: Option<PathBuf>,
    pub font_size: f32,
    pub serial_baud: u32,
    pub arduino_cli_path: String,
    /// BootStart lido do bootloader HID na última conexão.
    pub pic_hid_bootstart: u32,
    pub ollama_url: String,
    pub ollama_model: String,
    pub ai_enabled: bool,
    /// Sugestões da IA enquanto digita (texto cinza; Tab aceita).
    pub ai_inline: bool,
    pub fpga_flash: bool,
    pub autosave: bool,
    /// Procurar versões novas ao abrir (só na cópia instalada no Windows).
    pub auto_update: bool,
    /// Última busca automática (segundos desde 1970).
    pub last_update_check: i64,
}

impl Default for Settings {
    fn default() -> Self {
        Settings {
            board_id: "rpi_pico".into(),
            recents: vec![],
            open_files: vec![],
            project_dir: None,
            font_size: 16.0,
            serial_baud: 9600,
            arduino_cli_path: String::new(),
            pic_hid_bootstart: 0,
            ollama_url: "http://127.0.0.1:11434".into(),
            ollama_model: "qwen2.5-coder:7b".into(),
            ai_enabled: true,
            ai_inline: true,
            fpga_flash: false,
            autosave: false,
            auto_update: true,
            last_update_check: 0,
        }
    }
}

fn file() -> PathBuf {
    super::paths::config_dir().join("settings.json")
}

impl Settings {
    pub fn load() -> Settings {
        let mut s: Settings = std::fs::read_to_string(file())
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default();
        // Versões anteriores usavam 14 px; o editor PyQt6 usa 12 pt (16 px).
        if s.font_size == 14.0 {
            s.font_size = 16.0;
        }
        s
    }
    pub fn save(&self) {
        if let Ok(s) = serde_json::to_string_pretty(self) {
            let _ = std::fs::write(file(), s);
        }
    }
    pub fn push_recent(&mut self, p: PathBuf) {
        self.recents.retain(|r| r != &p);
        self.recents.insert(0, p);
        self.recents.truncate(12);
    }
}
