//! Execução de ferramentas externas (xc8-cc, arduino-cli, mpremote, gcc...) numa
//! thread, mandando cada linha de saída para a interface por canal.
use crossbeam_channel::Sender;
use std::io::{BufRead, BufReader, Read};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Normal,
    Info,
    Ok,
    Warn,
    Err,
    Muted,
}

#[derive(Clone, Debug)]
pub struct Line {
    pub text: String,
    pub kind: Kind,
    /// Também vai para a aba Erros.
    pub to_errors: bool,
}

impl Line {
    pub fn new(text: impl Into<String>, kind: Kind) -> Line {
        Line { text: text.into(), kind, to_errors: false }
    }
}

/// Um passo: programa + argumentos + pasta de trabalho.
#[derive(Clone, Debug)]
pub struct Step {
    pub program: String,
    pub args: Vec<String>,
    pub cwd: Option<PathBuf>,
    pub timeout: Duration,
    /// Linhas para as quais isto devolve true não aparecem.
    pub hide: Option<fn(&str) -> bool>,
    /// Saída de sucesso aparece apagada (como no compilador XC8).
    pub quiet_success: bool,
}

impl Step {
    pub fn new(program: impl Into<String>, args: Vec<String>) -> Step {
        Step {
            program: program.into(),
            args,
            cwd: None,
            timeout: Duration::from_secs(600),
            hide: None,
            quiet_success: false,
        }
    }
    pub fn cwd(mut self, p: impl Into<PathBuf>) -> Step {
        self.cwd = Some(p.into());
        self
    }
    pub fn timeout(mut self, s: u64) -> Step {
        self.timeout = Duration::from_secs(s);
        self
    }
    pub fn command_line(&self) -> String {
        let q = |s: &str| if s.contains(' ') { format!("\"{s}\"") } else { s.to_string() };
        std::iter::once(q(&self.program)).chain(self.args.iter().map(|a| q(a))).collect::<Vec<_>>().join(" ")
    }
}

/// Resultado final de uma sequência de passos.
#[derive(Clone, Debug)]
pub struct Done {
    pub ok: bool,
    pub tag: String,
}

/// Roda os passos em sequência numa thread. Para no primeiro erro.
/// `cancel` interrompe (mata o processo atual).
pub fn run_steps(
    steps: Vec<Step>,
    tag: String,
    out: Sender<Line>,
    done: Sender<Done>,
    cancel: Arc<AtomicBool>,
) {
    std::thread::spawn(move || {
        let mut ok = true;
        for st in steps {
            let _ = out.send(Line::new(format!("$ {}", st.command_line()), Kind::Info));
            match run_one(&st, &out, &cancel) {
                Ok(true) => {}
                Ok(false) => {
                    ok = false;
                    break;
                }
                Err(e) => {
                    let _ = out.send(Line { text: e, kind: Kind::Err, to_errors: true });
                    ok = false;
                    break;
                }
            }
        }
        let _ = done.send(Done { ok, tag });
    });
}

fn run_one(st: &Step, out: &Sender<Line>, cancel: &AtomicBool) -> Result<bool, String> {
    let mut cmd = Command::new(&st.program);
    cmd.args(&st.args).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    if let Some(c) = &st.cwd {
        cmd.current_dir(c);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let mut child = cmd.spawn().map_err(|e| {
        if e.kind() == std::io::ErrorKind::NotFound {
            format!("Programa não encontrado: {}", st.program)
        } else {
            format!("Falha ao iniciar {}: {e}", st.program)
        }
    })?;
    // stdout e stderr lidos ao vivo; stderr guardado para decidir a cor no fim.
    let so = child.stdout.take().unwrap();
    let se = child.stderr.take().unwrap();
    let (ltx, lrx) = crossbeam_channel::unbounded::<(bool, String)>();
    let t1 = {
        let ltx = ltx.clone();
        std::thread::spawn(move || pump(so, false, ltx))
    };
    let t2 = std::thread::spawn(move || pump(se, true, ltx));
    let start = Instant::now();
    let mut buffered: Vec<(bool, String)> = vec![];
    let status = loop {
        while let Ok(l) = lrx.try_recv() {
            if st.quiet_success {
                buffered.push(l);
            } else if !hidden(&l.1, &st.hide) {
                let _ = out.send(Line::new(l.1, if l.0 { Kind::Warn } else { Kind::Normal }));
            }
        }
        if cancel.load(Ordering::Relaxed) {
            let _ = child.kill();
            let _ = out.send(Line::new("Interrompido.", Kind::Warn));
            return Ok(false);
        }
        if start.elapsed() > st.timeout {
            let _ = child.kill();
            return Err(format!("Tempo esgotado ({}s): {}", st.timeout.as_secs(), st.program));
        }
        match child.try_wait() {
            Ok(Some(s)) => break s,
            Ok(None) => std::thread::sleep(Duration::from_millis(30)),
            Err(e) => return Err(e.to_string()),
        }
    };
    let _ = t1.join();
    let _ = t2.join();
    while let Ok(l) = lrx.try_recv() {
        if st.quiet_success {
            buffered.push(l);
        } else if !hidden(&l.1, &st.hide) {
            let _ = out.send(Line::new(l.1, if l.0 { Kind::Warn } else { Kind::Normal }));
        }
    }
    let ok = status.success();
    for (is_err, text) in buffered {
        if hidden(&text, &st.hide) {
            continue;
        }
        let kind = if ok { if is_err { Kind::Warn } else { Kind::Muted } } else { Kind::Err };
        let _ = out.send(Line { text, kind, to_errors: !ok });
    }
    if !ok {
        let _ = out.send(Line {
            text: format!("Falhou (código {}).", status.code().unwrap_or(-1)),
            kind: Kind::Err,
            to_errors: false,
        });
    }
    Ok(ok)
}

fn hidden(line: &str, hide: &Option<fn(&str) -> bool>) -> bool {
    hide.map(|f| f(line)).unwrap_or(false)
}

fn pump(r: impl Read, is_err: bool, tx: crossbeam_channel::Sender<(bool, String)>) {
    let mut br = BufReader::new(r);
    let mut buf = Vec::new();
    loop {
        buf.clear();
        match br.read_until(b'\n', &mut buf) {
            Ok(0) | Err(_) => break,
            Ok(_) => {
                let s = String::from_utf8_lossy(&buf).trim_end_matches(['\r', '\n']).to_string();
                let _ = tx.send((is_err, s));
            }
        }
    }
}

/// Procura um programa no PATH (com .exe no Windows).
pub fn which(name: &str) -> Option<PathBuf> {
    let exts: &[&str] = if cfg!(windows) { &[".exe", ".cmd", ".bat", ""] } else { &[""] };
    let path = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path) {
        for e in exts {
            let p = dir.join(format!("{name}{e}"));
            if p.is_file() {
                return Some(p);
            }
        }
    }
    None
}

/// Procura em PATH e depois nas pastas extras.
pub fn which_in(name: &str, extra: &[PathBuf]) -> Option<PathBuf> {
    which(name).or_else(|| {
        let exts: &[&str] = if cfg!(windows) { &[".exe", ".cmd", ".bat", ""] } else { &[""] };
        extra.iter().flat_map(|d| exts.iter().map(move |e| d.join(format!("{name}{e}")))).find(|p| p.is_file())
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn roda_e_captura() {
        if cfg!(windows) {
            return;
        }
        let (tx, rx) = crossbeam_channel::unbounded();
        let (dtx, drx) = crossbeam_channel::unbounded();
        run_steps(
            vec![Step::new("sh", vec!["-c".into(), "echo oi; echo ruim 1>&2; exit 3".into()])],
            "t".into(),
            tx,
            dtx,
            Arc::new(AtomicBool::new(false)),
        );
        let d = drx.recv_timeout(Duration::from_secs(10)).unwrap();
        assert!(!d.ok);
        let lines: Vec<String> = rx.try_iter().map(|l| l.text).collect();
        assert!(lines.iter().any(|l| l == "oi"));
        assert!(lines.iter().any(|l| l == "ruim"));
    }
}
