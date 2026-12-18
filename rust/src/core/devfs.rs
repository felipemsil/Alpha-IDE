//! Arquivos da placa MicroPython (aba Dispositivo): listar, enviar, baixar, apagar e criar
//! pastas com `mpremote fs`, numa thread. Porte de ui/device_file_manager.py.
use super::tools;
use crossbeam_channel::Sender;
use std::path::{Path, PathBuf};
use std::process::Command;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Entry {
    /// Caminho na placa, começando com "/".
    pub path: String,
    pub name: String,
    pub dir: bool,
    pub size: Option<u64>,
}

#[derive(Clone, Debug)]
pub enum Op {
    List(String),
    Send(PathBuf, String),
    Receive(String, PathBuf),
    Delete(String, bool),
    Mkdir(String),
}

pub enum Reply {
    Listed(String, Vec<Entry>),
    Done(String),
    Failed(String),
}

/// Saída do `mpremote fs ls <pasta>`: "        139 boot.py" e "          0 lib/".
pub fn parse_ls(dir: &str, out: &str) -> Vec<Entry> {
    let base = if dir.ends_with('/') {
        dir.to_string()
    } else {
        format!("{dir}/")
    };
    let mut v = vec![];
    for line in out.lines() {
        let t = line.trim();
        if t.is_empty() || t.starts_with("ls ") {
            continue;
        }
        let (size, name) = match t.split_once(char::is_whitespace) {
            Some((a, b)) if a.chars().all(|c| c.is_ascii_digit()) => (a.parse().ok(), b.trim()),
            _ => (None, t),
        };
        let dir = name.ends_with('/');
        let name = name.trim_end_matches('/').to_string();
        if name.is_empty() {
            continue;
        }
        v.push(Entry {
            path: format!("{base}{name}"),
            name,
            dir,
            size: if dir { None } else { size },
        });
    }
    v.sort_by(|a, b| {
        b.dir
            .cmp(&a.dir)
            .then(a.name.to_lowercase().cmp(&b.name.to_lowercase()))
    });
    v
}

fn run(port: &str, args: &[String]) -> Result<String, String> {
    let mp = tools::pip_tool("mpremote")
        .ok_or("mpremote não encontrado. Instale em Ferramentas › Gerenciador de Placas (Raspberry Pi Pico / ESP32 MicroPython).")?;
    let mut cmd = Command::new(mp);
    cmd.arg("connect").arg(port).arg("fs").args(args);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let out = cmd
        .output()
        .map_err(|e| format!("Falha ao rodar mpremote: {e}"))?;
    let so = String::from_utf8_lossy(&out.stdout).to_string();
    if out.status.success() {
        Ok(so)
    } else {
        let se = String::from_utf8_lossy(&out.stderr).trim().to_string();
        Err(if se.is_empty() {
            format!("mpremote falhou (código {:?})", out.status.code())
        } else {
            se
        })
    }
}

fn name_of(p: &Path) -> String {
    p.file_name()
        .map(|n| n.to_string_lossy().to_string())
        .unwrap_or_default()
}

pub fn start(port: String, op: Op, tx: Sender<Reply>) {
    std::thread::spawn(move || {
        let r = match &op {
            Op::List(dir) => run(&port, &["ls".into(), format!(":{dir}")])
                .map(|o| Reply::Listed(dir.clone(), parse_ls(dir, &o))),
            Op::Send(local, dest_dir) => {
                let dest = format!(":{}/{}", dest_dir.trim_end_matches('/'), name_of(local));
                let mut args = vec!["cp".to_string()];
                if local.is_dir() {
                    args.push("-r".into());
                }
                args.push(local.display().to_string());
                args.push(dest);
                run(&port, &args)
                    .map(|_| Reply::Done(format!("{} enviado para a placa.", name_of(local))))
            }
            Op::Receive(remote, local_dir) => {
                let name = remote.rsplit('/').next().unwrap_or(remote).to_string();
                let dest = local_dir.join(&name);
                run(
                    &port,
                    &[
                        "cp".into(),
                        format!(":{remote}"),
                        dest.display().to_string(),
                    ],
                )
                .map(|_| Reply::Done(format!("{name} baixado para o projeto.")))
            }
            Op::Delete(remote, dir) => {
                let args = if *dir {
                    vec!["rm".into(), "-r".into(), format!(":{remote}")]
                } else {
                    vec!["rm".into(), format!(":{remote}")]
                };
                run(&port, &args).map(|_| Reply::Done(format!("{remote} apagado da placa.")))
            }
            Op::Mkdir(remote) => run(&port, &["mkdir".into(), format!(":{remote}")])
                .map(|_| Reply::Done(format!("Pasta {remote} criada."))),
        };
        let _ = tx.send(r.unwrap_or_else(Reply::Failed));
    });
}

/// Placas que rodam MicroPython (a aba Dispositivo só aparece com elas e código Python).
pub fn is_micropython_board(id: &str) -> bool {
    matches!(
        id,
        "rpi_pico" | "rpi_pico2" | "esp32" | "esp32s3" | "esp32c3"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lista_da_placa() {
        let out = "ls :/\n         139 boot.py\n           0 lib/\n        2048 main.py\n";
        let v = parse_ls("/", out);
        assert_eq!(
            v[0],
            Entry {
                path: "/lib".into(),
                name: "lib".into(),
                dir: true,
                size: None
            }
        );
        assert_eq!(v[1].name, "boot.py");
        assert_eq!(v[1].size, Some(139));
        assert_eq!(v[2].path, "/main.py");
        let sub = parse_ls("/lib", "  10 a.py\n");
        assert_eq!(sub[0].path, "/lib/a.py");
    }
}
