//! Processo interativo com entrada e saída por canal: o Shell Python (python -i) e o
//! depurador (python -m pdb). Lê a saída em pedaços, para que o prompt "(Pdb) " (que não
//! termina em nova linha) também chegue à interface.
use crossbeam_channel::{Receiver, Sender, unbounded};
use std::io::{Read, Write};
use std::path::Path;
use std::process::{Child, ChildStdin, Command, Stdio};

pub enum Out {
    /// Uma linha (ou um prompt sem nova linha).
    Line(String),
    /// O processo terminou (código de saída, se houver).
    Exit(Option<i32>),
}

pub struct Interactive {
    child: Child,
    stdin: Option<ChildStdin>,
    pub rx: Receiver<Out>,
}

/// Prompts que chegam sem nova linha e precisam aparecer logo.
const PROMPTS: [&str; 3] = ["(Pdb) ", ">>> ", "... "];

fn reader(mut r: impl Read + Send + 'static, tx: Sender<Out>) {
    std::thread::spawn(move || {
        let mut buf = [0u8; 4096];
        let mut pending: Vec<u8> = vec![];
        loop {
            match r.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    pending.extend_from_slice(&buf[..n]);
                    while let Some(i) = pending.iter().position(|&b| b == b'\n') {
                        let line: Vec<u8> = pending.drain(..=i).collect();
                        let s = String::from_utf8_lossy(&line)
                            .trim_end_matches(['\n', '\r'])
                            .to_string();
                        let _ = tx.send(Out::Line(s));
                    }
                    let s = String::from_utf8_lossy(&pending).to_string();
                    if PROMPTS.iter().any(|p| s.ends_with(p)) {
                        pending.clear();
                        let _ = tx.send(Out::Line(s));
                    }
                }
            }
        }
        if !pending.is_empty() {
            let _ = tx.send(Out::Line(String::from_utf8_lossy(&pending).to_string()));
        }
    });
}

impl Interactive {
    pub fn spawn(program: &str, args: &[&str], cwd: Option<&Path>) -> Result<Interactive, String> {
        let mut cmd = Command::new(program);
        cmd.args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .env("PYTHONIOENCODING", "utf-8")
            .env("PYTHONUNBUFFERED", "1");
        if let Some(c) = cwd {
            cmd.current_dir(c);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        let mut child = cmd.spawn().map_err(|e| {
            if e.kind() == std::io::ErrorKind::NotFound {
                format!("Programa não encontrado: {program}. O Python está instalado e no PATH?")
            } else {
                format!("Falha ao iniciar {program}: {e}")
            }
        })?;
        let (tx, rx) = unbounded();
        reader(child.stdout.take().unwrap(), tx.clone());
        reader(child.stderr.take().unwrap(), tx);
        let stdin = child.stdin.take();
        Ok(Interactive { child, stdin, rx })
    }

    pub fn send(&mut self, text: &str) -> bool {
        match self.stdin.as_mut() {
            Some(w) => w.write_all(text.as_bytes()).and_then(|_| w.flush()).is_ok(),
            None => false,
        }
    }

    /// Código de saída se já terminou.
    pub fn exited(&mut self) -> Option<Option<i32>> {
        match self.child.try_wait() {
            Ok(Some(st)) => Some(st.code()),
            Ok(None) => None,
            Err(_) => Some(None),
        }
    }

    pub fn kill(&mut self) {
        self.stdin = None;
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

impl Drop for Interactive {
    fn drop(&mut self) {
        self.kill();
    }
}

// ───────────────────────────── Depurador (pdb) ─────────────────────────────

/// Linha "> caminho(12)funcao()" do pdb: caminho e número da linha.
pub fn pdb_location(line: &str) -> Option<(String, usize)> {
    static RE: std::sync::LazyLock<regex::Regex> =
        std::sync::LazyLock::new(|| regex::Regex::new(r"^> (.+)\((\d+)\)[^()]*\(\)\s*$").unwrap());
    let c = RE.captures(line.trim_start_matches("(Pdb) "))?;
    Some((c[1].to_string(), c[2].parse().ok()?))
}

/// Comando do pdb que imprime as variáveis locais como JSON numa linha marcada.
pub const PDB_VARS: &str = "!print('@@VARS', __import__('json').dumps(list(map(lambda kv: (kv[0], type(kv[1]).__name__, repr(kv[1])[:120]), locals().items()))))\n";

/// Lê a linha "@@VARS [...]": (nome, tipo, valor), sem os nomes internos ("__x__", "__pdb_…").
pub fn parse_vars(line: &str) -> Option<Vec<(String, String, String)>> {
    let json = line.trim_start_matches("(Pdb) ").strip_prefix("@@VARS ")?;
    let v: Vec<(String, String, String)> = serde_json::from_str(json).ok()?;
    Some(
        v.into_iter()
            .filter(|(k, _, _)| !k.starts_with("__"))
            .collect(),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn local_do_pdb() {
        assert_eq!(
            pdb_location("> /tmp/a b/x.py(12)<module>()"),
            Some(("/tmp/a b/x.py".into(), 12))
        );
        assert_eq!(
            pdb_location(r"> C:\Users\f\pisca.alf\main.py(3)loop()"),
            Some((r"C:\Users\f\pisca.alf\main.py".into(), 3))
        );
        assert_eq!(pdb_location("-> x = 1"), None);
    }

    #[test]
    fn variaveis_do_pdb() {
        let v =
            parse_vars(r#"@@VARS [["__name__", "str", "'__main__'"], ["x", "int", "3"]]"#).unwrap();
        assert_eq!(v, vec![("x".into(), "int".into(), "3".into())]);
        assert!(parse_vars("(Pdb) @@VARS []").unwrap().is_empty());
        assert!(parse_vars("outra coisa").is_none());
    }

    #[test]
    fn processo_interativo() {
        let py = if cfg!(windows) { "python" } else { "python3" };
        let Ok(mut p) = Interactive::spawn(
            py,
            &[
                "-u",
                "-c",
                "import sys; print(sys.stdin.readline().strip()[::-1])",
            ],
            None,
        ) else {
            return;
        };
        assert!(p.send("abc\n"));
        // O primeiro Python de uma máquina nova (como a do GitHub Actions no Windows) pode levar
        // mais de 5 s para abrir; espera até 60 s pela resposta.
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(60);
        let mut got = String::new();
        while got.is_empty() {
            let left = deadline.saturating_duration_since(std::time::Instant::now());
            match p.rx.recv_timeout(left) {
                Ok(Out::Line(l)) => got = l,
                Ok(Out::Exit(_)) | Err(_) => break,
            }
        }
        assert_eq!(got, "cba");
    }
}
