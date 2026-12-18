//! O que Ctrl+R (verificar/compilar) e Ctrl+E (executar/gravar) fazem para cada
//! placa e linguagem — porte de _cmd_verify / _cmd_run_script e core/uploader.py.
use super::boards::{self, Lang};
use super::runner::{Step, which};
use super::{fpga, paths, xc8};
use std::path::{Path, PathBuf};

/// Ferramenta Python da venv da IDE (mpremote, esptool, black, pyflakes), ou do PATH.
pub fn pip_tool(name: &str) -> Option<PathBuf> {
    let exe = if cfg!(windows) { format!("{name}.exe") } else { name.to_string() };
    let p = paths::tools_venv_bin().join(exe);
    if p.is_file() { Some(p) } else { which(name) }
}

pub fn arduino_cli(saved: &str) -> Option<PathBuf> {
    which("arduino-cli").or_else(|| {
        let p = PathBuf::from(saved);
        (!saved.is_empty() && p.is_file()).then_some(p)
    })
}

pub fn python_exe() -> String {
    if cfg!(windows) {
        which("python").or_else(|| which("py")).map(|p| p.display().to_string()).unwrap_or("python".into())
    } else {
        which("python3").map(|p| p.display().to_string()).unwrap_or("python3".into())
    }
}

/// O que fazer depois de escolher a ação.
pub enum Plan {
    /// Rodar passos externos; mensagem de sucesso no fim.
    Steps { steps: Vec<Step>, ok_msg: String, tag: String },
    /// Gravar o .hex no PIC pelo bootloader HID (a interface cuida da sessão).
    PicHid { hex: PathBuf },
    /// Copiar o .hex para o drive do bootloader MSD.
    PicMsd { hex: PathBuf, drive: String },
    /// Não dá para fazer: mensagem de erro (e dica opcional).
    Fail(String, Option<String>),
}

pub struct Ctx<'a> {
    pub board: &'a str,
    pub file: &'a Path,
    pub port: Option<&'a str>,
    pub arduino_cli_saved: &'a str,
    pub hid_boot_start: u32,
    pub pic_msd_drive: Option<&'a str>,
    pub pic_hid_ready: bool,
    pub fpga_flash: bool,
}

fn lang_of(file: &Path) -> Option<Lang> {
    file.extension().and_then(|e| Lang::from_ext(&e.to_string_lossy()))
}

fn s(p: &Path) -> String {
    p.display().to_string()
}

/// O sketch .ino precisa estar numa pasta com o mesmo nome.
pub fn sketch_folder_ok(file: &Path) -> bool {
    file.parent().and_then(|p| p.file_name()).map(|n| n.to_string_lossy() == file.file_stem().unwrap_or_default().to_string_lossy()).unwrap_or(false)
}

/// Move o .ino para <pasta>/<nome>/<nome>.ino. Retorna o novo caminho.
pub fn fix_sketch_folder(file: &Path) -> std::io::Result<PathBuf> {
    let stem = file.file_stem().unwrap_or_default();
    let dir = file.parent().unwrap_or(Path::new(".")).join(stem);
    std::fs::create_dir_all(&dir)?;
    let dest = dir.join(file.file_name().unwrap());
    std::fs::rename(file, &dest)?;
    Ok(dest)
}

/// Pasta onde o arduino-cli deixa o .bin/.hex: `build/` dentro do projeto .alf.
fn arduino_out(file: &Path) -> String {
    let dir = super::project::meta_for_file(file).map(|(d, _)| d).unwrap_or_else(|| file.parent().unwrap_or(Path::new(".")).to_path_buf());
    s(&super::project::build_dir(&dir))
}

/// Ctrl+R
pub fn verify(c: &Ctx) -> Plan {
    let file = c.file;
    match lang_of(file) {
        Some(Lang::Python) => Plan::Steps {
            steps: vec![Step::new(python_exe(), vec!["-m".into(), "py_compile".into(), s(file)]).timeout(15)],
            ok_msg: "Sintaxe OK — sem erros.".into(),
            tag: "py_compile".into(),
        },
        Some(Lang::Verilog) => fpga_synth(file),
        Some(Lang::Ino) => {
            let Some(cli) = arduino_cli(c.arduino_cli_saved) else {
                return Plan::Fail("arduino-cli não encontrado.".into(), Some("Instale o Arduino CLI e ponha no PATH, ou informe o caminho em Configurações.".into()));
            };
            if !sketch_folder_ok(file) {
                return Plan::Fail(
                    "O arduino-cli exige que o .ino esteja numa pasta com o mesmo nome.".into(),
                    Some("Use Ferramentas → Mover sketch para pasta própria.".into()),
                );
            }
            let dir = file.parent().unwrap();
            Plan::Steps {
                steps: vec![Step::new(s(&cli), vec!["compile".into(), "--fqbn".into(), boards::fqbn_for(c.board).into(), "--output-dir".into(), arduino_out(file), s(dir)])],
                ok_msg: format!("Compilação concluída sem erros. Arquivos gerados em {}", arduino_out(file)),
                tag: "arduino-cli".into(),
            }
        }
        Some(Lang::C) => {
            if c.board == "pic18f4550" {
                let Some(x) = xc8::find_xc8() else {
                    return Plan::Fail(xc8::XC8_MISSING.into(), None);
                };
                let mode = if c.pic_msd_drive.is_some() {
                    xc8::BootMode::Msd
                } else {
                    xc8::BootMode::Hid { boot_start: if c.hid_boot_start != 0 { c.hid_boot_start } else { 0x6300 } }
                };
                let (st, srcs) = xc8::compile_step(&x, c.board, file, &mode);
                let libs: Vec<String> = srcs.iter().skip(1).map(|p| p.file_name().unwrap().to_string_lossy().to_string()).collect();
                let hex = xc8::hex_path(file);
                let next = if c.pic_hid_ready {
                    "Bootloader HID detectado. Use Ctrl+E para gravar via HID."
                } else if c.pic_msd_drive.is_some() {
                    "Drive do bootloader detectado. Use Ctrl+E para gravar."
                } else {
                    "Para gravar: conecte o PIC em modo bootloader e use Ctrl+E."
                };
                let mut ok = format!("Compilação OK — {} gerado.\n  Hex: {}\n{next}", hex.file_name().unwrap().to_string_lossy(), hex.display());
                if !libs.is_empty() {
                    ok = format!("  Bibliotecas: {}\n{ok}", libs.join(", "));
                }
                return Plan::Steps { steps: vec![st], ok_msg: ok, tag: "XC8".into() };
            }
            let Some(gcc) = which("gcc") else {
                return Plan::Fail(
                    "gcc não encontrado. Instale MinGW/MSYS2 (Windows) ou build-essential (Linux) e ponha no PATH.".into(),
                    None,
                );
            };
            let out = file.with_extension(if cfg!(windows) { "exe" } else { "out" });
            let mut msg = "Compilação concluída sem erros.".to_string();
            if c.board.starts_with("esp32") {
                msg = "Sintaxe verificada com gcc local (compilação completa requer ESP-IDF).".into();
            }
            Plan::Steps {
                steps: vec![Step::new(s(&gcc), vec![s(file), "-o".into(), s(&out), "-Wall".into()]).cwd(file.parent().unwrap()).timeout(30)],
                ok_msg: msg,
                tag: "gcc".into(),
            }
        }
        None => Plan::Fail(format!("Não sei verificar {}.", file.display()), None),
    }
}

fn fpga_synth(file: &Path) -> Plan {
    let tools = fpga::find_tools();
    let missing: Vec<&str> = tools.iter().filter(|t| t.1.is_none()).map(|t| t.0).collect();
    if missing.iter().any(|m| *m != "openFPGALoader") {
        return Plan::Fail(format!("Ferramentas de FPGA ausentes: {}.", missing.join(", ")), Some(fpga::MSG_INSTALL.into()));
    }
    let Some(cst) = fpga::find_cst(file) else {
        return Plan::Fail("Arquivo de pinos .cst não encontrado ao lado do .v.".into(), Some("Crie <nome>.cst (o projeto novo de Tang Nano 9K já vem com um).".into()));
    };
    let top = fpga::top_module(&std::fs::read_to_string(file).unwrap_or_default());
    Plan::Steps {
        steps: fpga::synth_steps(file, &cst, &tools, &top),
        ok_msg: format!("Síntese OK — {} gerado. Ctrl+E grava.", file.with_extension("fs").file_name().unwrap().to_string_lossy()),
        tag: "FPGA".into(),
    }
}

/// Ctrl+E
pub fn run(c: &Ctx) -> Plan {
    let file = c.file;
    let lang = lang_of(file);
    let board = boards::board(c.board);
    if c.board == "pic18f4550" {
        let hex = if file.extension().is_some_and(|e| e == "hex") { file.to_path_buf() } else { xc8::hex_path(file) };
        if !hex.is_file() {
            return Plan::Fail(format!("{} não existe. Compile antes com Ctrl+R.", hex.display()), None);
        }
        if c.pic_hid_ready {
            return Plan::PicHid { hex };
        }
        if let Some(d) = c.pic_msd_drive {
            return Plan::PicMsd { hex, drive: d.to_string() };
        }
        return Plan::Fail(
            "PIC18F4550 não está em modo bootloader.".into(),
            Some("Conecte o USB segurando o botão de boot (ou resete o PIC): a IDE detecta o bootloader HID sozinha.".into()),
        );
    }
    if lang == Some(Lang::Verilog) {
        let fs = file.with_extension("fs");
        if !fs.is_file() {
            return Plan::Fail(format!("{} não existe. Sintetize antes com Ctrl+R.", fs.display()), None);
        }
        let tools = fpga::find_tools();
        if tools.iter().any(|t| t.0 == "openFPGALoader" && t.1.is_none()) {
            return Plan::Fail("openFPGALoader não encontrado.".into(), Some(fpga::MSG_INSTALL.into()));
        }
        return Plan::Steps {
            steps: vec![fpga::flash_step(&fs, &tools, c.fpga_flash)],
            ok_msg: "✓ FPGA gravada.".into(),
            tag: "openFPGALoader".into(),
        };
    }
    if lang == Some(Lang::Python) {
        if board.micropython {
            let Some(port) = c.port else {
                return Plan::Fail("Nenhuma porta selecionada. Conecte a placa e escolha a porta na barra inferior.".into(), None);
            };
            let Some(mp) = pip_tool("mpremote") else {
                return Plan::Fail("mpremote não instalado.".into(), Some("pip install mpremote (ou Ferramentas → Gerenciador de Placas na versão Python).".into()));
            };
            return Plan::Steps {
                steps: vec![Step::new(s(&mp), vec!["connect".into(), port.into(), "run".into(), s(file)]).timeout(3600)],
                ok_msg: "Script finalizado.".into(),
                tag: "mpremote".into(),
            };
        }
        return Plan::Steps {
            steps: vec![Step::new(python_exe(), vec![s(file)]).cwd(file.parent().unwrap()).timeout(3600)],
            ok_msg: "Execução finalizada.".into(),
            tag: "python".into(),
        };
    }
    // C / .ino
    match c.board {
        "rpi_pico" | "rpi_pico2" => {
            let Some(mp) = pip_tool("mpremote") else {
                return Plan::Fail("mpremote não instalado.".into(), None);
            };
            let mut args = vec![];
            if let Some(p) = c.port {
                args.extend(["connect".to_string(), p.to_string()]);
            }
            args.extend(["cp".to_string(), s(file), ":main.py".into()]);
            Plan::Steps { steps: vec![Step::new(s(&mp), args).timeout(120)], ok_msg: "Enviado como main.py.".into(), tag: "mpremote".into() }
        }
        "esp32" | "esp32s3" | "esp32c3" | "cardputer" | "arduino_r4_wifi" => {
            let Some(cli) = arduino_cli(c.arduino_cli_saved) else {
                return Plan::Fail("Arduino CLI não encontrado.".into(), Some("Instale o arduino-cli e ponha no PATH.".into()));
            };
            let Some(port) = c.port else {
                return Plan::Fail("Nenhuma porta selecionada.".into(), None);
            };
            let dir = s(file.parent().unwrap());
            let fqbn = boards::fqbn_for(c.board).to_string();
            let out = arduino_out(file);
            Plan::Steps {
                steps: vec![
                    Step::new(s(&cli), vec!["compile".into(), "--fqbn".into(), fqbn.clone(), "--output-dir".into(), out.clone(), dir.clone()]),
                    Step::new(s(&cli), vec!["upload".into(), "--fqbn".into(), fqbn, "--port".into(), port.into(), "--input-dir".into(), out, dir]).timeout(300),
                ],
                ok_msg: "✓ Upload concluído.".into(),
                tag: "arduino-cli".into(),
            }
        }
        _ => Plan::Fail("Esta placa não tem upload dedicado.".into(), None),
    }
}

/// Copia o .hex para o drive do bootloader USB-uC (firmware.hex).
pub fn pic_msd_copy(hex: &Path, drive: &str) -> Result<String, String> {
    let root = if drive.ends_with('\\') || drive.ends_with('/') { drive.to_string() } else { format!("{drive}\\") };
    if !Path::new(&root).exists() {
        return Err(format!("Drive {drive} não encontrado. O PIC saiu do modo bootloader?"));
    }
    let dest = Path::new(&root).join("firmware.hex");
    std::fs::copy(hex, &dest).map_err(|e| format!("Erro ao copiar: {e}"))?;
    Ok(format!("✓ Firmware gravado em {}. O bootloader está reiniciando a aplicação...", dest.display()))
}

/// Formatar Python com black (Ctrl+T).
pub fn format_step(file: &Path) -> Option<Step> {
    pip_tool("black").map(|b| Step::new(s(&b), vec!["-q".into(), s(file)]).timeout(60))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn pasta_do_sketch() {
        assert!(sketch_folder_ok(Path::new("/a/blink/blink.ino")));
        assert!(!sketch_folder_ok(Path::new("/a/proj/blink.ino")));
    }
}
