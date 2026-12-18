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
                // As bibliotecas que vêm com o instalador são copiadas para lá,
                // sem apagar nem sobrescrever o que já existe.
                copy_missing(&exe_dir.join("bibliotecas"), &root.join("bibliotecas"));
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

#[cfg(test)]
mod tests {
    #[test]
    fn copia_so_o_que_falta() {
        let base = std::env::temp_dir().join(format!("alpha-copy-{}", std::process::id()));
        let (a, b) = (base.join("a"), base.join("b"));
        std::fs::create_dir_all(a.join("pic")).unwrap();
        std::fs::write(a.join("pic/x.h"), "novo").unwrap();
        std::fs::write(a.join("y.h"), "novo").unwrap();
        std::fs::create_dir_all(&b).unwrap();
        std::fs::write(b.join("y.h"), "meu").unwrap();
        super::copy_missing(&a, &b);
        assert_eq!(std::fs::read_to_string(b.join("pic/x.h")).unwrap(), "novo");
        assert_eq!(std::fs::read_to_string(b.join("y.h")).unwrap(), "meu");
        let _ = std::fs::remove_dir_all(&base);
    }
}

/// Copia de `from` para `to` só os arquivos que ainda não existem em `to`.
fn copy_missing(from: &Path, to: &Path) {
    let Ok(entries) = std::fs::read_dir(from) else { return };
    let _ = std::fs::create_dir_all(to);
    for e in entries.flatten() {
        let (src, dst) = (e.path(), to.join(e.file_name()));
        if src.is_dir() {
            copy_missing(&src, &dst);
        } else if !dst.exists() {
            let _ = std::fs::copy(&src, &dst);
        }
    }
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
