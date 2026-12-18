//! Caminhos da IDE: raiz (onde ficam `bibliotecas/` e `projetos/`), ícone, config.
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

static ROOT: OnceLock<PathBuf> = OnceLock::new();

/// Raiz da IDE. Procura, a partir da pasta do executável e subindo, uma pasta
/// que tenha `bibliotecas/` ou `projetos/` (o repositório da versão PyQt6).
/// Assim o binário em `rust/target/release/` usa as mesmas bibliotecas e projetos.
pub fn ide_root() -> &'static Path {
    ROOT.get_or_init(|| {
        if let Ok(p) = std::env::var("ALPHA_IDE_ROOT") {
            return PathBuf::from(p);
        }
        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(Path::to_path_buf))
            .unwrap_or_else(|| PathBuf::from("."));
        // Cópia instalada pelo instalador (há o desinstalador ao lado): projetos e bibliotecas
        // ficam em Documentos\Alpha IDE, fora da pasta do programa.
        if exe_dir.join("Desinstalar.exe").is_file() {
            if let Some(docs) = dirs::document_dir().or_else(dirs::home_dir) {
                let root = docs.join("Alpha IDE");
                let _ = std::fs::create_dir_all(&root);
                return root;
            }
        }
        let mut dir: Option<&Path> = Some(&exe_dir);
        while let Some(d) = dir {
            if d.join("bibliotecas").is_dir() || d.join("projetos").is_dir() {
                return d.to_path_buf();
            }
            dir = d.parent();
        }
        exe_dir
    })
}

pub fn projects_root() -> PathBuf {
    let p = ide_root().join("projetos");
    let _ = std::fs::create_dir_all(&p);
    p
}

pub fn libraries_root() -> PathBuf {
    ide_root().join("bibliotecas")
}

pub fn icon_path() -> PathBuf {
    ide_root().join("assets").join("icone.ico")
}

/// Pasta de configuração (settings.json, log de erros).
pub fn config_dir() -> PathBuf {
    let p = dirs::config_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("AlphaIDE");
    let _ = std::fs::create_dir_all(&p);
    p
}

/// venv de ferramentas Python da IDE (mpremote, esptool, black, pyflakes).
pub fn tools_venv_bin() -> PathBuf {
    if cfg!(windows) {
        dirs::data_local_dir()
            .unwrap_or_default()
            .join("AlphaIDE")
            .join("tools_venv")
            .join("Scripts")
    } else {
        dirs::home_dir()
            .unwrap_or_default()
            .join(".local/share/AlphaIDE/tools_venv/bin")
    }
}
