//! Ponte com o EletroSim: manda o firmware do projeto para o microcontrolador do esquema aberto
//! no EletroSim e começa a simular.
//!
//! O EletroSim aberto escuta em `127.0.0.1:47321` (só a própria máquina). Cada conexão manda uma
//! linha de JSON e recebe uma linha de resposta (ver `docs/INTEGRACAO_ALPHA_IDE.md` no repositório
//! do EletroSim):
//!
//! ```text
//! → {"cmd": "carregar", "firmware": "C:\\proj\\build\\main.hex", "ref": "U1", "esquema": "C:\\proj\\placa.esim"}
//! ← {"ok": true, "ref": "U1", "mensagem": "Firmware main.hex recebido em U1; simulação iniciada."}
//! ```
//!
//! Se o EletroSim não estiver aberto, a IDE roda `eletrosim carregar …`, que abre o programa e
//! espera por ele. Quando a IDE recompila por cima do mesmo arquivo, o EletroSim reinicia a
//! simulação sozinho com o firmware novo.
use super::boards::Lang;
use super::project::{self, LigacaoEletroSim};
use super::runner::{Kind, Line};
use crossbeam_channel::Sender;
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::time::Duration;

pub const PORT: u16 = 47321;
/// Tempo que o EletroSim leva para responder (ele espera até 20 s pela própria interface).
const RESPOSTA: Duration = Duration::from_secs(25);

/// O que mandar para o EletroSim a partir do arquivo aberto.
#[derive(Debug, Clone, PartialEq)]
pub enum Firmware {
    /// Já dá para mandar este arquivo (um .hex, ou um sketch .ino que o EletroSim roda sem compilar).
    Pronto(PathBuf),
    /// Compilar antes (Ctrl+R) e mandar este arquivo, que a compilação gera.
    DepoisDeCompilar(PathBuf),
}

/// Escolhe o arquivo que o EletroSim aceita para a placa e o arquivo do projeto, ou explica por
/// que essa combinação ainda não simula.
pub fn firmware_for(board: &str, file: &Path, project_dir: Option<&Path>) -> Result<Firmware, String> {
    let ext = file.extension().and_then(|e| e.to_str()).unwrap_or("").to_ascii_lowercase();
    let lang = Lang::from_ext(&ext);
    match board {
        "pic18f4550" => match ext.as_str() {
            "hex" => Ok(Firmware::Pronto(file.to_path_buf())),
            "c" => Ok(Firmware::DepoisDeCompilar(super::xc8::hex_path(file))),
            _ => Err("No PIC18F4550, o EletroSim recebe o .hex que sai do código em C.".into()),
        },
        "rpi_pico" => match lang {
            Some(Lang::Ino) => {
                let stem = file.file_stem().unwrap_or_default().to_string_lossy().to_string();
                let dir = project_dir.map(Path::to_path_buf).unwrap_or_else(|| file.parent().unwrap_or(Path::new(".")).to_path_buf());
                Ok(Firmware::DepoisDeCompilar(dir.join(project::BUILD_DIR).join(format!("{stem}.ino.uf2"))))
            }
            Some(Lang::Python) => Err("O EletroSim ainda não roda MicroPython. No Pico, ele simula o .uf2 de um sketch do Arduino (.ino).".into()),
            _ => Err("No Pico, o EletroSim simula o .uf2 de um sketch do Arduino (.ino).".into()),
        },
        "arduino_r4_wifi" | "esp32" => match lang {
            Some(Lang::Ino) => Ok(Firmware::Pronto(file.to_path_buf())),
            _ => Err("No Arduino UNO R4 e no ESP32, o EletroSim roda o próprio sketch .ino.".into()),
        },
        _ => Err(format!(
            "O EletroSim ainda não simula a placa {}. Hoje ele simula PIC18F4550, Raspberry Pi Pico, Arduino UNO R4 e ESP32.",
            super::boards::board(board).name
        )),
    }
}

/// Caminho do esquema gravado no projeto, como o EletroSim precisa (caminho inteiro).
pub fn esquema_path(dir: &Path, lig: &LigacaoEletroSim) -> Option<PathBuf> {
    if lig.esquema.is_empty() {
        return None;
    }
    let p = Path::new(&lig.esquema);
    Some(if p.is_absolute() { p.to_path_buf() } else { dir.join(p) })
}

/// A linha de JSON do pedido `carregar`.
pub fn pedido_carregar(firmware: &Path, esquema: Option<&Path>, referencia: &str) -> Value {
    let mut v = json!({"cmd": "carregar", "firmware": firmware.display().to_string(), "simular": true});
    if let Some(e) = esquema {
        v["esquema"] = json!(e.display().to_string());
    }
    if !referencia.trim().is_empty() {
        v["ref"] = json!(referencia.trim());
    }
    v
}

fn addr(port: u16) -> SocketAddr {
    SocketAddr::from(([127, 0, 0, 1], port))
}

/// Manda um pedido para o EletroSim aberto. Erro de conexão quer dizer que ele não está aberto.
pub fn send(body: &Value) -> std::io::Result<Value> {
    send_to(PORT, body, RESPOSTA)
}

fn send_to(port: u16, body: &Value, timeout: Duration) -> std::io::Result<Value> {
    let mut s = TcpStream::connect_timeout(&addr(port), Duration::from_millis(800))?;
    s.set_read_timeout(Some(timeout))?;
    writeln!(s, "{body}")?;
    let mut line = String::new();
    BufReader::new(s).read_line(&mut line)?;
    serde_json::from_str(line.trim()).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))
}

/// Texto para mostrar a partir da resposta do EletroSim, e se deu certo.
pub fn ler_resposta(v: &Value) -> (bool, String) {
    let ok = v["ok"].as_bool().unwrap_or(false);
    let text = if ok {
        v["mensagem"].as_str().map(str::to_string).unwrap_or_else(|| "Firmware enviado ao EletroSim.".into())
    } else {
        v["erro"].as_str().map(str::to_string).unwrap_or_else(|| "O EletroSim recusou o pedido.".into())
    };
    (ok, text)
}

/// Microcontroladores do esquema aberto no EletroSim (`ref`, peça), pelo pedido `status`.
pub fn status() -> Result<(Option<String>, Vec<(String, String)>), String> {
    let v = send_to(PORT, &json!({"cmd": "status"}), Duration::from_secs(5)).map_err(|_| "O EletroSim não está aberto.".to_string())?;
    let (ok, msg) = ler_resposta(&v);
    if !ok {
        return Err(msg);
    }
    let esquema = v["esquema"].as_str().filter(|s| !s.is_empty()).map(str::to_string);
    let mcus = v["microcontroladores"]
        .as_array()
        .map(|a| {
            a.iter()
                .map(|m| (m["ref"].as_str().unwrap_or("").to_string(), m["peca"].as_str().unwrap_or("").to_string()))
                .filter(|(r, _)| !r.is_empty())
                .collect()
        })
        .unwrap_or_default();
    Ok((esquema, mcus))
}

/// Acha o `eletrosim.exe`: no PATH, na pasta que o instalador grava no registro
/// (`HKCU\Software\EletroSim\InstallDir`) ou na pasta padrão do instalador.
pub fn find_exe() -> Option<PathBuf> {
    if let Some(p) = super::runner::which("eletrosim") {
        return Some(p);
    }
    let name = if cfg!(windows) { "eletrosim.exe" } else { "eletrosim" };
    let mut dirs: Vec<PathBuf> = vec![];
    if let Some(d) = install_dir_from_registry() {
        dirs.push(d);
    }
    if let Some(local) = dirs::data_local_dir() {
        dirs.push(local.join("Programs").join("EletroSim"));
    }
    dirs.into_iter().map(|d| d.join(name)).find(|p| p.is_file())
}

#[cfg(windows)]
fn install_dir_from_registry() -> Option<PathBuf> {
    use std::os::windows::process::CommandExt;
    let out = std::process::Command::new("reg")
        .args(["query", r"HKCU\Software\EletroSim", "/v", "InstallDir"])
        .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
        .output()
        .ok()?;
    parse_reg_query(&String::from_utf8_lossy(&out.stdout))
}

#[cfg(not(windows))]
fn install_dir_from_registry() -> Option<PathBuf> {
    None
}

/// Tira a pasta da saída de `reg query … /v InstallDir`.
#[cfg_attr(not(windows), allow(dead_code))]
fn parse_reg_query(out: &str) -> Option<PathBuf> {
    out.lines().find_map(|l| {
        let l = l.trim();
        let rest = l.strip_prefix("InstallDir")?.trim_start();
        let rest = rest.strip_prefix("REG_EXPAND_SZ").or_else(|| rest.strip_prefix("REG_SZ"))?;
        let p = rest.trim();
        (!p.is_empty()).then(|| PathBuf::from(p))
    })
}

/// Manda o firmware numa thread: pela ponte se o EletroSim está aberto, senão pela linha de
/// comando, que abre o EletroSim. O resultado vai para o Terminal da IDE.
pub fn carregar_em_segundo_plano(firmware: PathBuf, esquema: Option<PathBuf>, referencia: String, out: Sender<Line>) {
    std::thread::spawn(move || {
        let nome = firmware.file_name().unwrap_or_default().to_string_lossy().to_string();
        let say = |t: String, k: Kind| {
            log::info!(target: "alpha_ide::eletrosim", "{t}");
            let _ = out.send(Line::new(t, k));
        };
        if !firmware.is_file() {
            say(format!("{} não existe. Compile antes com Ctrl+R.", firmware.display()), Kind::Err);
            return;
        }
        let body = pedido_carregar(&firmware, esquema.as_deref(), &referencia);
        match send(&body) {
            Ok(v) => {
                let (ok, msg) = ler_resposta(&v);
                say(format!("EletroSim: {msg}"), if ok { Kind::Ok } else { Kind::Err });
                return;
            }
            Err(e) if is_not_running(&e) => {}
            Err(e) => {
                say(format!("O EletroSim não respondeu: {e}"), Kind::Err);
                return;
            }
        }
        let Some(exe) = find_exe() else {
            say(
                "O EletroSim não está aberto e não achei o eletrosim.exe. Abra o EletroSim e clique de novo, ou instale pelo instalador dele.".into(),
                Kind::Err,
            );
            return;
        };
        say(format!("Abrindo o EletroSim para simular {nome}..."), Kind::Info);
        let mut cmd = std::process::Command::new(&exe);
        cmd.arg("carregar").arg(&firmware);
        if !referencia.trim().is_empty() {
            cmd.arg("--ref").arg(referencia.trim());
        }
        if let Some(e) = &esquema {
            cmd.arg("--esquema").arg(e);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        match cmd.output() {
            Ok(o) => {
                let text = |b: &[u8]| String::from_utf8_lossy(b).trim().to_string();
                let (so, se) = (text(&o.stdout), text(&o.stderr));
                if o.status.success() {
                    say(format!("EletroSim: {}", if so.is_empty() { format!("{nome} carregado.") } else { so }), Kind::Ok);
                } else {
                    let msg = if !se.is_empty() { se } else if !so.is_empty() { so } else { "não consegui carregar o firmware.".into() };
                    say(format!("EletroSim: {msg}"), Kind::Err);
                }
            }
            Err(e) => say(format!("Não consegui rodar {}: {e}", exe.display()), Kind::Err),
        }
    });
}

fn is_not_running(e: &std::io::Error) -> bool {
    use std::io::ErrorKind::*;
    matches!(e.kind(), ConnectionRefused | TimedOut | ConnectionReset | AddrNotAvailable)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    #[test]
    fn arquivo_certo_para_cada_placa() {
        let f = Path::new("/p/pisca/main.c");
        assert_eq!(firmware_for("pic18f4550", f, None), Ok(Firmware::DepoisDeCompilar(PathBuf::from("/p/pisca/main.hex"))));
        let h = Path::new("/p/x.hex");
        assert_eq!(firmware_for("pic18f4550", h, None), Ok(Firmware::Pronto(h.to_path_buf())));
        let ino = Path::new("/p/Blink/Blink.ino");
        assert_eq!(firmware_for("arduino_r4_wifi", ino, None), Ok(Firmware::Pronto(ino.to_path_buf())));
        assert_eq!(firmware_for("esp32", ino, None), Ok(Firmware::Pronto(ino.to_path_buf())));
        assert_eq!(
            firmware_for("rpi_pico", ino, Some(Path::new("/p"))),
            Ok(Firmware::DepoisDeCompilar(PathBuf::from("/p/build/Blink.ino.uf2")))
        );
        assert!(firmware_for("rpi_pico", Path::new("/p/main.py"), None).unwrap_err().contains("MicroPython"));
        assert!(firmware_for("tang_nano_9k", Path::new("/p/top.v"), None).is_err());
    }

    #[test]
    fn pedido_tem_ref_e_esquema_so_quando_dados() {
        let v = pedido_carregar(Path::new("/p/main.hex"), None, " ");
        assert_eq!(v["cmd"], "carregar");
        assert!(v.get("ref").is_none() && v.get("esquema").is_none());
        let v = pedido_carregar(Path::new("/p/main.hex"), Some(Path::new("/p/placa.esim")), "U2");
        assert_eq!(v["ref"], "U2");
        assert_eq!(v["esquema"], "/p/placa.esim");
    }

    #[test]
    fn esquema_relativo_ao_projeto() {
        let l = LigacaoEletroSim { esquema: "placa.esim".into(), referencia: String::new() };
        assert_eq!(esquema_path(Path::new("/p"), &l), Some(PathBuf::from("/p/placa.esim")));
        assert_eq!(esquema_path(Path::new("/p"), &LigacaoEletroSim::default()), None);
    }

    #[test]
    fn le_resposta_do_eletrosim() {
        assert_eq!(ler_resposta(&json!({"ok": true, "mensagem": "carregado"})), (true, "carregado".into()));
        assert_eq!(ler_resposta(&json!({"ok": false, "erro": "qual?"})), (false, "qual?".into()));
    }

    #[test]
    fn pasta_do_registro() {
        let out = "\r\nHKEY_CURRENT_USER\\Software\\EletroSim\r\n    InstallDir    REG_SZ    C:\\Users\\f\\AppData\\Local\\Programs\\EletroSim\r\n\r\n";
        assert_eq!(parse_reg_query(out), Some(PathBuf::from(r"C:\Users\f\AppData\Local\Programs\EletroSim")));
        assert_eq!(parse_reg_query("ERRO: nada"), None);
    }

    #[test]
    fn conversa_de_uma_linha_com_um_eletrosim_falso() {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = l.local_addr().unwrap().port();
        std::thread::spawn(move || {
            let (s, _) = l.accept().unwrap();
            let mut line = String::new();
            BufReader::new(s.try_clone().unwrap()).read_line(&mut line).unwrap();
            let v: Value = serde_json::from_str(line.trim()).unwrap();
            let mut s = s;
            writeln!(s, "{}", json!({"ok": true, "ref": "U1", "mensagem": format!("recebi {}", v["firmware"].as_str().unwrap())})).unwrap();
        });
        let r = send_to(port, &pedido_carregar(Path::new("/p/main.hex"), None, ""), Duration::from_secs(5)).unwrap();
        assert_eq!(ler_resposta(&r), (true, "recebi /p/main.hex".into()));
    }

    /// Com um EletroSim de verdade aberto: `ALPHA_TESTE_ESIM=pasta/dos/exemplos cargo test -- --ignored ponte_real`.
    #[test]
    #[ignore]
    fn ponte_real() {
        let dir = PathBuf::from(std::env::var("ALPHA_TESTE_ESIM").expect("ALPHA_TESTE_ESIM"));
        let fw = dir.join("firmware/pisca_led.hex");
        let esq = dir.join("07_pic_pisca_led.esim");
        let (ok, msg) = ler_resposta(&send(&pedido_carregar(&fw, Some(&esq), "")).unwrap());
        assert!(ok, "{msg}");
        let (aberto, mcus) = status().unwrap();
        eprintln!("carregar: {msg}\nstatus: {aberto:?} {mcus:?}");
        assert!(!mcus.is_empty());
    }

    #[test]
    fn sem_eletrosim_aberto_e_erro_de_conexao() {
        // porta livre: pega uma e solta
        let port = TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
        let e = send_to(port, &json!({"cmd": "status"}), Duration::from_secs(1)).unwrap_err();
        assert!(is_not_running(&e), "{e:?}");
    }
}
