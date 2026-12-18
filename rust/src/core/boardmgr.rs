//! Gerenciador de Placas: o que cada placa precisa para compilar e gravar, se já está
//! instalado e como instalar. Porte de ui/board_manager.py e core/tool_installer.py.
//! As instalações rodam no computador de quem usa a IDE, quando a pessoa clica em Instalar.
use super::runner::{Step, which};
use super::{paths, tools, xc8};
use crossbeam_channel::Sender;
use std::io::Read;
use std::path::{Path, PathBuf};

pub const ESP32_INDEX: &str = "https://espressif.github.io/arduino-esp32/package_esp32_index.json";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum How {
    /// Pacotes pip na venv de ferramentas da IDE.
    Pip(&'static [&'static str]),
    /// Baixa o arduino-cli do GitHub para a pasta de ferramentas da IDE.
    ArduinoCli,
    /// Núcleo de placas do arduino-cli (id, URL extra do índice).
    ArduinoCore(&'static str, Option<&'static str>),
    /// Instalação manual (o XC8 e o ESP-IDF têm instaladores próprios).
    Manual(&'static str),
}

#[derive(Clone, Copy, Debug)]
pub struct Package {
    pub id: &'static str,
    pub name: &'static str,
    pub desc: &'static str,
    pub how: How,
}

pub const PACKAGES: &[Package] = &[
    Package {
        id: "xc8",
        name: "XC8 (Microchip PIC18)",
        desc: "Compilador C do PIC18F4550. Gratuito, com instalador próprio da Microchip.",
        how: How::Manual(
            "Baixe o MPLAB XC8 em microchip.com (Compilers › XC8) e instale com as opções padrão. A Alpha IDE encontra o xc8-cc sozinha em C:\\Program Files\\Microchip\\xc8.",
        ),
    },
    Package {
        id: "micropython",
        name: "Raspberry Pi Pico e ESP32 (MicroPython)",
        desc: "mpremote e esptool: rodar, enviar arquivos e gravar o MicroPython.",
        how: How::Pip(&["mpremote", "esptool"]),
    },
    Package {
        id: "arduino_cli",
        name: "Arduino CLI",
        desc: "Compilador e gravador de sketches .ino (ESP32, UNO R4, Cardputer). Baixa ~30 MB do GitHub.",
        how: How::ArduinoCli,
    },
    Package {
        id: "core_esp32",
        name: "ESP32 e Cardputer (Arduino)",
        desc: "Núcleo esp32:esp32 da Espressif para o arduino-cli (~500 MB).",
        how: How::ArduinoCore("esp32:esp32", Some(ESP32_INDEX)),
    },
    Package {
        id: "core_r4",
        name: "Arduino UNO R4 WiFi",
        desc: "Núcleo arduino:renesas_uno para o arduino-cli.",
        how: How::ArduinoCore("arduino:renesas_uno", None),
    },
    Package {
        id: "esp_idf",
        name: "ESP-IDF (ESP32 em C)",
        desc: "Framework oficial da Espressif, com instalador próprio (~3 GB).",
        how: How::Manual(
            "Baixe o ESP-IDF Tools Installer em docs.espressif.com (Get Started › Windows) e instale. Depois abra a Alpha IDE pelo atalho \"ESP-IDF CMD\" para o idf.py ficar no PATH.",
        ),
    },
    Package {
        id: "formatters",
        name: "black e pyflakes",
        desc: "Autoformatação (Ctrl+T) e análise do código Python.",
        how: How::Pip(&["black", "pyflakes"]),
    },
];

/// Pasta das ferramentas baixadas pela IDE (%LOCALAPPDATA%\AlphaIDE\tools).
pub fn tools_dir() -> PathBuf {
    let base = if cfg!(windows) {
        dirs::data_local_dir()
    } else {
        dirs::data_dir()
    };
    base.unwrap_or_default().join("AlphaIDE").join("tools")
}

/// arduino-cli baixado pela IDE.
pub fn bundled_arduino_cli() -> PathBuf {
    tools_dir().join("arduino-cli").join(if cfg!(windows) {
        "arduino-cli.exe"
    } else {
        "arduino-cli"
    })
}

pub fn arduino_cli(saved: &str) -> Option<PathBuf> {
    tools::arduino_cli(saved).or_else(|| Some(bundled_arduino_cli()).filter(|p| p.is_file()))
}

/// Está instalado? `cores` é a saída de `arduino-cli core list` (vazia se não leu).
pub fn installed(p: &Package, saved_cli: &str, cores: &str) -> bool {
    match p.how {
        How::Pip(pk) => pk.iter().all(|n| tools::pip_tool(n).is_some()),
        How::ArduinoCli => arduino_cli(saved_cli).is_some(),
        How::ArduinoCore(id, _) => cores
            .lines()
            .any(|l| l.split_whitespace().next() == Some(id)),
        How::Manual(_) => match p.id {
            "xc8" => xc8::find_xc8().is_some(),
            "esp_idf" => which("idf.py").is_some() || std::env::var_os("IDF_PATH").is_some(),
            _ => false,
        },
    }
}

fn venv_python() -> PathBuf {
    paths::tools_venv_bin().join(if cfg!(windows) {
        "python.exe"
    } else {
        "python"
    })
}

/// Passos para instalar um pacote pip ou um núcleo (o arduino-cli é baixado por `download_arduino_cli`).
pub fn install_steps(p: &Package, saved_cli: &str) -> Result<Vec<Step>, String> {
    match p.how {
        How::Pip(pk) => {
            let bin = paths::tools_venv_bin();
            let venv = bin.parent().map(Path::to_path_buf).unwrap_or(bin);
            let py = venv_python();
            let mut steps = vec![];
            if !py.is_file() {
                steps.push(
                    Step::new(
                        tools::python_exe(),
                        vec!["-m".into(), "venv".into(), venv.display().to_string()],
                    )
                    .timeout(300),
                );
            }
            let mut args = vec![
                "-m".into(),
                "pip".into(),
                "install".into(),
                "--upgrade".into(),
            ];
            args.extend(pk.iter().map(|s| s.to_string()));
            steps.push(Step::new(py.display().to_string(), args).timeout(900));
            Ok(steps)
        }
        How::ArduinoCore(id, url) => {
            let cli = arduino_cli(saved_cli)
                .ok_or("Instale o Arduino CLI primeiro (está nesta mesma lista).")?;
            let c = cli.display().to_string();
            let extra: Vec<String> = url
                .map(|u| vec!["--additional-urls".to_string(), u.to_string()])
                .unwrap_or_default();
            let mut upd = vec!["core".to_string(), "update-index".to_string()];
            upd.extend(extra.clone());
            let mut ins = vec!["core".to_string(), "install".to_string(), id.to_string()];
            ins.extend(extra);
            Ok(vec![
                Step::new(c.clone(), upd).timeout(600),
                Step::new(c, ins).timeout(3600),
            ])
        }
        How::ArduinoCli => Err("O Arduino CLI é baixado pela própria janela.".into()),
        How::Manual(t) => Err(t.to_string()),
    }
}

pub enum Progress {
    Line(String),
    Done(Result<PathBuf, String>),
}

/// Nome do arquivo da versão para este sistema, entre os anexos da versão do arduino-cli.
pub fn pick_cli_asset(names: &[String]) -> Option<usize> {
    let want: &[&str] = if cfg!(windows) {
        &["windows", "64bit", ".zip"]
    } else {
        &["linux", "64bit", ".tar.gz"]
    };
    names.iter().position(|n| {
        let l = n.to_lowercase();
        want.iter().all(|w| l.contains(w)) && !l.contains("arm")
    })
}

/// Baixa a versão mais nova do arduino-cli para a pasta de ferramentas.
pub fn download_arduino_cli(tx: Sender<Progress>) {
    std::thread::spawn(move || {
        let r = (|| -> Result<PathBuf, String> {
            let _ = tx.send(Progress::Line(
                "Procurando a versão mais nova do arduino-cli no GitHub…".into(),
            ));
            let v: serde_json::Value =
                ureq::get("https://api.github.com/repos/arduino/arduino-cli/releases/latest")
                    .header("User-Agent", "AlphaIDE")
                    .call()
                    .map_err(|e| format!("Sem resposta do GitHub: {e}"))?
                    .body_mut()
                    .read_json()
                    .map_err(|e| e.to_string())?;
            let assets = v["assets"].as_array().cloned().unwrap_or_default();
            let names: Vec<String> = assets
                .iter()
                .map(|a| a["name"].as_str().unwrap_or("").to_string())
                .collect();
            let i = pick_cli_asset(&names)
                .ok_or("Não achei o arduino-cli para este sistema na versão mais nova.")?;
            let url = assets[i]["browser_download_url"]
                .as_str()
                .unwrap_or("")
                .to_string();
            let _ = tx.send(Progress::Line(format!(
                "Baixando {} ({})…",
                names[i],
                v["tag_name"].as_str().unwrap_or("")
            )));
            let mut body = vec![];
            ureq::get(&url)
                .header("User-Agent", "AlphaIDE")
                .call()
                .map_err(|e| format!("Falha no download: {e}"))?
                .body_mut()
                .with_config()
                .limit(200 * 1024 * 1024)
                .reader()
                .read_to_end(&mut body)
                .map_err(|e| format!("Falha no download: {e}"))?;
            let dest = bundled_arduino_cli();
            std::fs::create_dir_all(dest.parent().unwrap()).map_err(|e| e.to_string())?;
            if names[i].ends_with(".zip") {
                let mut z = zip::ZipArchive::new(std::io::Cursor::new(body))
                    .map_err(|e| format!("Arquivo .zip inválido: {e}"))?;
                let mut found = false;
                for k in 0..z.len() {
                    let mut f = z.by_index(k).map_err(|e| e.to_string())?;
                    let n = f.name().rsplit('/').next().unwrap_or("").to_lowercase();
                    if n == "arduino-cli.exe" || n == "arduino-cli" {
                        let mut out = std::fs::File::create(&dest).map_err(|e| e.to_string())?;
                        std::io::copy(&mut f, &mut out).map_err(|e| e.to_string())?;
                        found = true;
                        break;
                    }
                }
                if !found {
                    return Err("O .zip não tem o arduino-cli.exe.".into());
                }
            } else {
                // Linux: .tar.gz, extraído com o tar do sistema.
                let tgz = dest.with_extension("tar.gz");
                std::fs::write(&tgz, &body).map_err(|e| e.to_string())?;
                let st = std::process::Command::new("tar")
                    .arg("-xzf")
                    .arg(&tgz)
                    .arg("-C")
                    .arg(dest.parent().unwrap())
                    .arg("arduino-cli")
                    .status()
                    .map_err(|e| e.to_string())?;
                let _ = std::fs::remove_file(&tgz);
                if !st.success() {
                    return Err("Não consegui extrair o arduino-cli.".into());
                }
            }
            Ok(dest)
        })();
        let _ = tx.send(Progress::Done(r));
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn escolhe_o_arduino_cli_certo() {
        let names: Vec<String> = [
            "arduino-cli_1.1.1_Linux_ARM64.tar.gz",
            "arduino-cli_1.1.1_Linux_64bit.tar.gz",
            "arduino-cli_1.1.1_Windows_64bit.zip",
            "arduino-cli_1.1.1_Windows_32bit.zip",
        ]
        .iter()
        .map(|s| s.to_string())
        .collect();
        let i = pick_cli_asset(&names).unwrap();
        if cfg!(windows) {
            assert_eq!(i, 2);
        } else {
            assert_eq!(i, 1);
        }
    }

    #[test]
    fn nucleo_instalado() {
        let p = PACKAGES.iter().find(|p| p.id == "core_esp32").unwrap();
        let list =
            "ID              Installed Latest Name\nesp32:esp32     3.0.7     3.0.7  esp32\n";
        assert!(installed(p, "", list));
        assert!(!installed(p, "", "ID Installed\narduino:avr 1.8.6\n"));
    }
}
