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
        "esp32" | "esp32s3" | "esp32c3" => Some(if python {
            Platform::MicroPython
        } else {
            Platform::Arduino
        }),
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
        .map(|rd| {
            rd.flatten()
                .map(|e| e.path())
                .filter(|p| p.is_dir() && has_header(p))
                .collect()
        })
        .unwrap_or_default();
    v.sort();
    v
}

fn has_header(p: &std::path::Path) -> bool {
    std::fs::read_dir(p)
        .map(|rd| {
            rd.flatten()
                .any(|e| e.path().extension().is_some_and(|x| x == "h"))
        })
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
                        .filter(|p| {
                            !p.file_stem()
                                .unwrap_or_default()
                                .to_string_lossy()
                                .ends_with("_dados")
                        })
                        .map(|p| p.file_name().unwrap().to_string_lossy().to_string())
                        .collect()
                })
                .unwrap_or_default();
            headers.sort();
            let dir_name = dir
                .file_name()
                .unwrap_or_default()
                .to_string_lossy()
                .to_string();
            Library {
                name: if meta.nome.is_empty() {
                    dir_name
                } else {
                    meta.nome
                },
                description: meta.descricao,
                author: meta.autor,
                tags: meta.tags,
                version: if meta.versao.is_empty() {
                    "sem versão".into()
                } else {
                    meta.versao
                },
                include: if !meta.incluir.is_empty() {
                    meta.incluir
                } else {
                    headers
                        .first()
                        .map(|h| format!("#include \"{h}\""))
                        .unwrap_or_default()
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

// ───────────── Instalação manual e arduino-cli ─────────────

/// Bibliotecas MicroPython que vêm com a IDE (bibliotecas/micropython): arquivos .py e pastas.
pub fn micropython_root() -> PathBuf {
    paths::libraries_root().join("micropython")
}

pub fn micropython_list() -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = std::fs::read_dir(micropython_root())
        .map(|rd| {
            rd.flatten()
                .map(|e| e.path())
                .filter(|p| {
                    let n = p.file_name().unwrap_or_default().to_string_lossy();
                    !n.starts_with('.')
                        && n != "__pycache__"
                        && (p.is_dir() || n.ends_with(".py") || n.ends_with(".mpy"))
                })
                .collect()
        })
        .unwrap_or_default();
    v.sort();
    v
}

/// Nome do módulo para o `import` (pasta ou arquivo sem extensão).
pub fn module_name(p: &std::path::Path) -> String {
    p.file_stem()
        .unwrap_or_default()
        .to_string_lossy()
        .into_owned()
}

/// Pasta de bibliotecas do Arduino do usuário (Documentos/Arduino/libraries), a mesma do arduino-cli.
pub fn arduino_user_libs() -> PathBuf {
    dirs::document_dir()
        .or_else(dirs::home_dir)
        .unwrap_or_default()
        .join("Arduino")
        .join("libraries")
}

/// Instala manualmente: extrai um .zip ou copia uma pasta/arquivo para `dest_root`.
/// Não sobrescreve o que já existe. Devolve o que foi criado.
pub fn install_from(src: &std::path::Path, dest_root: &std::path::Path) -> Result<PathBuf, String> {
    std::fs::create_dir_all(dest_root)
        .map_err(|e| format!("Não consegui criar {}: {e}", dest_root.display()))?;
    let is_zip = src
        .extension()
        .is_some_and(|e| e.eq_ignore_ascii_case("zip"));
    if is_zip {
        let f = std::fs::File::open(src).map_err(|e| e.to_string())?;
        let mut z = zip::ZipArchive::new(f).map_err(|e| format!("Arquivo .zip inválido: {e}"))?;
        // Com uma pasta só no topo (Biblioteca-1.0/...), ela vira a biblioteca; senão, a pasta leva o nome do .zip.
        let mut tops = std::collections::BTreeSet::new();
        for i in 0..z.len() {
            if let Some(n) = z.by_index(i).ok().and_then(|f| f.enclosed_name()) {
                if let Some(c) = n.components().next() {
                    tops.insert(c.as_os_str().to_owned());
                }
            }
        }
        let single = tops.len() == 1
            && z.by_index(0).ok().is_some_and(|f| {
                f.enclosed_name()
                    .is_some_and(|n| n.components().count() > 1 || f.is_dir())
            });
        let base = if single {
            dest_root.to_path_buf()
        } else {
            dest_root.join(src.file_stem().unwrap_or_default())
        };
        let made = if single {
            dest_root.join(tops.iter().next().unwrap())
        } else {
            base.clone()
        };
        if made.exists() {
            return Err(format!(
                "{} já existe; apague a pasta antiga antes de instalar de novo.",
                made.display()
            ));
        }
        for i in 0..z.len() {
            let mut f = z.by_index(i).map_err(|e| e.to_string())?;
            let Some(rel) = f.enclosed_name() else {
                continue;
            };
            let out = base.join(rel);
            if f.is_dir() {
                std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
            } else {
                if let Some(p) = out.parent() {
                    std::fs::create_dir_all(p).map_err(|e| e.to_string())?;
                }
                let mut w = std::fs::File::create(&out).map_err(|e| e.to_string())?;
                std::io::copy(&mut f, &mut w).map_err(|e| e.to_string())?;
            }
        }
        return Ok(made);
    }
    let name = src.file_name().ok_or("Escolha um arquivo ou pasta.")?;
    let dest = dest_root.join(name);
    if dest.exists() {
        return Err(format!(
            "{} já existe; apague a versão antiga antes de instalar de novo.",
            dest.display()
        ));
    }
    if src.is_dir() {
        copy_tree(src, &dest).map_err(|e| e.to_string())?;
    } else {
        std::fs::copy(src, &dest).map_err(|e| e.to_string())?;
    }
    Ok(dest)
}

fn copy_tree(from: &std::path::Path, to: &std::path::Path) -> std::io::Result<()> {
    std::fs::create_dir_all(to)?;
    for e in std::fs::read_dir(from)?.flatten() {
        let p = e.path();
        let t = to.join(e.file_name());
        if p.is_dir() {
            copy_tree(&p, &t)?;
        } else {
            std::fs::copy(&p, &t)?;
        }
    }
    Ok(())
}

/// Biblioteca do Arduino: nome, versão, descrição e o #include.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct ArduinoLib {
    pub name: String,
    pub version: String,
    pub sentence: String,
    pub include: String,
}

fn include_for(name: &str, provided: Option<&serde_json::Value>) -> String {
    let h = provided
        .and_then(|v| v.as_array())
        .and_then(|a| a.first())
        .and_then(|v| v.as_str())
        .map(str::to_string)
        .unwrap_or_else(|| format!("{}.h", name.replace(' ', "_")));
    format!("#include <{h}>")
}

/// `arduino-cli lib search X --format json`.
pub fn parse_lib_search(json: &str) -> Vec<ArduinoLib> {
    let v: serde_json::Value = serde_json::from_str(json).unwrap_or_default();
    v["libraries"]
        .as_array()
        .map(|a| {
            a.iter()
                .take(60)
                .map(|l| {
                    let name = l["name"].as_str().unwrap_or("").to_string();
                    let latest = &l["latest"];
                    ArduinoLib {
                        include: include_for(&name, latest.get("provides_includes")),
                        version: latest["version"].as_str().unwrap_or("").to_string(),
                        sentence: latest["sentence"].as_str().unwrap_or("").to_string(),
                        name,
                    }
                })
                .filter(|l| !l.name.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

/// `arduino-cli lib list --format json` (formato novo, com "installed_libraries", e o antigo, lista).
pub fn parse_lib_list(json: &str) -> Vec<ArduinoLib> {
    let v: serde_json::Value = serde_json::from_str(json).unwrap_or_default();
    let arr = v["installed_libraries"]
        .as_array()
        .cloned()
        .or_else(|| v.as_array().cloned())
        .unwrap_or_default();
    arr.iter()
        .map(|e| {
            let l = &e["library"];
            let name = l["name"].as_str().unwrap_or("").to_string();
            ArduinoLib {
                include: include_for(&name, l.get("provides_includes")),
                version: l["version"].as_str().unwrap_or("").to_string(),
                sentence: l["sentence"].as_str().unwrap_or("").to_string(),
                name,
            }
        })
        .filter(|l| !l.name.is_empty())
        .collect()
}

/// Roda o arduino-cli sem janela e devolve a saída (para as listas da janela de bibliotecas).
pub fn run_cli(cli: &std::path::Path, args: &[&str]) -> Result<String, String> {
    let mut c = std::process::Command::new(cli);
    c.args(args);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000);
    }
    let o = c
        .output()
        .map_err(|e| format!("Não consegui rodar o arduino-cli: {e}"))?;
    if o.status.success() {
        Ok(String::from_utf8_lossy(&o.stdout).into_owned())
    } else {
        Err(String::from_utf8_lossy(&o.stderr).trim().to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn busca_e_lista_do_arduino() {
        let s = r#"{"libraries":[{"name":"Servo","latest":{"version":"1.2.2","sentence":"Controla servos","provides_includes":["Servo.h"]}},{"name":"Adafruit NeoPixel","latest":{"version":"1.12.3","sentence":"LEDs"}}]}"#;
        let r = parse_lib_search(s);
        assert_eq!(r.len(), 2);
        assert_eq!(r[0].include, "#include <Servo.h>");
        assert_eq!(r[1].include, "#include <Adafruit_NeoPixel.h>");
        let l = r#"{"installed_libraries":[{"library":{"name":"Servo","version":"1.2.2","provides_includes":["Servo.h"]}}]}"#;
        assert_eq!(parse_lib_list(l)[0].name, "Servo");
    }

    #[test]
    fn instala_pasta_e_zip() {
        let tmp = std::env::temp_dir().join(format!("alpha_libs_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        let src = tmp.join("src").join("MinhaLib");
        std::fs::create_dir_all(&src).unwrap();
        std::fs::write(src.join("minha.h"), "int x;").unwrap();
        let dest = tmp.join("dest");
        let made = install_from(&src, &dest).unwrap();
        assert!(made.join("minha.h").is_file());
        assert!(install_from(&src, &dest).is_err());
        // .zip com uma pasta no topo
        let zp = tmp.join("Outra-1.0.zip");
        {
            let f = std::fs::File::create(&zp).unwrap();
            let mut z = zip::ZipWriter::new(f);
            let o: zip::write::SimpleFileOptions = Default::default();
            z.add_directory("Outra-1.0/", o).unwrap();
            z.start_file("Outra-1.0/outra.h", o).unwrap();
            std::io::Write::write_all(&mut z, b"int y;").unwrap();
            z.finish().unwrap();
        }
        let made = install_from(&zp, &dest).unwrap();
        assert!(made.ends_with("Outra-1.0"));
        assert!(made.join("outra.h").is_file());
        let _ = std::fs::remove_dir_all(&tmp);
    }
}
