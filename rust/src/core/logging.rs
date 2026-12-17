//! Logs da IDE: arquivo por dia com rotação, memória recente para a aba Log,
//! fila de erros para os avisos na tela e relatório de falha (panic).
//!
//! Pasta: `<config>/AlphaIDE/logs` (no Windows, `%APPDATA%\AlphaIDE\logs`).
//!   alpha-ide-AAAA-MM-DD.log      log do dia (passa de 5 MB → vira .1.log)
//!   falha-AAAAMMDD-HHMMSS.txt     relatório quando a IDE quebra
//!   relatorio-AAAAMMDD-HHMMSS.txt relatório gerado pelo botão da aba Log
use log::{Level, LevelFilter, Log, Metadata, Record};
use std::collections::VecDeque;
use std::fs::{File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};

const MAX_FILE: u64 = 5 * 1024 * 1024;
const KEEP_FILES: usize = 14;
const RING: usize = 5000;
/// Alvo das linhas de saída de ferramentas (compilador etc.): vão para o
/// arquivo, mas não viram aviso na tela.
pub const TARGET_OUTPUT: &str = "alpha_ide::saida";

#[derive(Clone, Debug)]
pub struct Entry {
    pub seq: u64,
    pub time: String,
    pub level: Level,
    pub target: String,
    pub msg: String,
}

impl Entry {
    pub fn line(&self) -> String {
        format!("{} {:<5} [{}] {}", self.time, self.level, self.target, self.msg)
    }
}

struct Logger {
    dir: PathBuf,
    file: Mutex<Option<(File, PathBuf, u64)>>,
    ring: Mutex<VecDeque<Entry>>,
    toasts: Mutex<Vec<Entry>>,
    seq: AtomicU64,
}

static LOGGER: OnceLock<Logger> = OnceLock::new();

fn now() -> String {
    chrono::Local::now().format("%Y-%m-%d %H:%M:%S%.3f").to_string()
}

fn stamp() -> String {
    chrono::Local::now().format("%Y%m%d-%H%M%S").to_string()
}

pub fn log_dir() -> PathBuf {
    match LOGGER.get() {
        Some(l) => l.dir.clone(),
        None => super::paths::config_dir().join("logs"),
    }
}

/// Arquivo de log de hoje.
pub fn today_file() -> PathBuf {
    log_dir().join(format!("alpha-ide-{}.log", chrono::Local::now().format("%Y-%m-%d")))
}

impl Logger {
    fn write_file(&self, line: &str) {
        let Ok(mut g) = self.file.lock() else { return };
        let want = today_file();
        let reopen = match &*g {
            Some((_, p, size)) => p != &want || *size > MAX_FILE,
            None => true,
        };
        if reopen {
            if let Some((_, p, size)) = g.take() {
                if p == want && size > MAX_FILE {
                    let _ = std::fs::rename(&p, p.with_extension("1.log"));
                }
            }
            if let Ok(f) = OpenOptions::new().create(true).append(true).open(&want) {
                let size = f.metadata().map(|m| m.len()).unwrap_or(0);
                *g = Some((f, want, size));
            }
        }
        if let Some((f, _, size)) = g.as_mut() {
            if f.write_all(line.as_bytes()).and_then(|_| f.write_all(b"\n")).is_ok() {
                *size += line.len() as u64 + 1;
            }
            if line.contains(" ERROR ") {
                let _ = f.flush();
            }
        }
    }
}

impl Log for Logger {
    fn enabled(&self, m: &Metadata) -> bool {
        let t = m.target();
        if t.starts_with("alpha_ide") || t.starts_with("espflash") {
            m.level() <= Level::Debug
        } else {
            m.level() <= Level::Warn
        }
    }

    fn log(&self, r: &Record) {
        if !self.enabled(r.metadata()) {
            return;
        }
        let e = Entry {
            seq: self.seq.fetch_add(1, Ordering::Relaxed) + 1,
            time: now(),
            level: r.level(),
            target: r.target().to_string(),
            msg: r.args().to_string(),
        };
        self.write_file(&e.line());
        if e.level == Level::Error && e.target != TARGET_OUTPUT {
            if let Ok(mut t) = self.toasts.lock() {
                t.push(e.clone());
            }
        }
        if let Ok(mut ring) = self.ring.lock() {
            if ring.len() >= RING {
                ring.pop_front();
            }
            ring.push_back(e);
        }
    }

    fn flush(&self) {
        if let Ok(mut g) = self.file.lock() {
            if let Some((f, _, _)) = g.as_mut() {
                let _ = f.flush();
            }
        }
    }
}

/// Liga o log e o relatório de falha. Chame uma vez, no início do main.
pub fn init() {
    let dir = super::paths::config_dir().join("logs");
    let _ = std::fs::create_dir_all(&dir);
    prune(&dir);
    let logger = LOGGER.get_or_init(|| Logger {
        dir,
        file: Mutex::new(None),
        ring: Mutex::new(VecDeque::new()),
        toasts: Mutex::new(Vec::new()),
        seq: AtomicU64::new(0),
    });
    if log::set_logger(logger).is_ok() {
        log::set_max_level(LevelFilter::Debug);
    }
    install_panic_hook();
    log::info!(
        target: "alpha_ide",
        "Alpha IDE {} iniciada · {} {} · raiz {} · logs {}",
        env!("CARGO_PKG_VERSION"),
        std::env::consts::OS,
        std::env::consts::ARCH,
        super::paths::ide_root().display(),
        log_dir().display()
    );
}

/// Apaga os arquivos mais antigos, deixando os últimos KEEP_FILES de cada tipo.
fn prune(dir: &Path) {
    let Ok(rd) = std::fs::read_dir(dir) else { return };
    let mut by_kind: std::collections::HashMap<&'static str, Vec<PathBuf>> = Default::default();
    for e in rd.flatten() {
        let name = e.file_name().to_string_lossy().to_string();
        let kind = if name.starts_with("alpha-ide-") {
            "log"
        } else if name.starts_with("falha-") {
            "falha"
        } else if name.starts_with("relatorio-") {
            "rel"
        } else {
            continue;
        };
        by_kind.entry(kind).or_default().push(e.path());
    }
    for (_, mut v) in by_kind {
        v.sort();
        while v.len() > KEEP_FILES {
            let _ = std::fs::remove_file(v.remove(0));
        }
    }
}

/// Entradas novas desde `seq` (para a aba Log).
pub fn since(seq: u64) -> Vec<Entry> {
    let Some(l) = LOGGER.get() else { return vec![] };
    let Ok(ring) = l.ring.lock() else { return vec![] };
    ring.iter().filter(|e| e.seq > seq).cloned().collect()
}

/// Erros novos para mostrar como aviso na tela.
pub fn take_toasts() -> Vec<Entry> {
    LOGGER.get().and_then(|l| l.toasts.lock().ok().map(|mut t| std::mem::take(&mut *t))).unwrap_or_default()
}

fn recent_lines(n: usize) -> String {
    let Some(l) = LOGGER.get() else { return String::new() };
    let Ok(ring) = l.ring.lock() else { return String::new() };
    let skip = ring.len().saturating_sub(n);
    ring.iter().skip(skip).map(|e| e.line()).collect::<Vec<_>>().join("\n")
}

fn header(title: &str) -> String {
    format!(
        "{title}\nData: {}\nAlpha IDE {}\nSistema: {} {} ({})\nRaiz da IDE: {}\nLogs: {}\n",
        now(),
        env!("CARGO_PKG_VERSION"),
        std::env::consts::OS,
        std::env::consts::ARCH,
        std::env::consts::FAMILY,
        super::paths::ide_root().display(),
        log_dir().display()
    )
}

fn install_panic_hook() {
    std::panic::set_hook(Box::new(|info| {
        let thread = std::thread::current().name().unwrap_or("sem nome").to_string();
        let bt = std::backtrace::Backtrace::force_capture();
        let mut txt = header("RELATÓRIO DE FALHA DA ALPHA IDE");
        txt.push_str(&format!("Thread: {thread}\nErro: {info}\n\nPilha:\n{bt}\n\nÚltimas linhas do log:\n{}\n", recent_lines(300)));
        let path = log_dir().join(format!("falha-{}.txt", stamp()));
        let _ = std::fs::write(&path, &txt);
        // Mantém o arquivo antigo, como na versão PyQt6.
        let old = super::paths::config_dir().join("alpha_ide_errors.log");
        if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(old) {
            let _ = writeln!(f, "{} {info}", now());
        }
        log::error!(target: "alpha_ide::falha", "Falha na thread {thread}: {info}. Relatório em {}", path.display());
        log::logger().flush();
        eprintln!("{info}");
    }));
}

/// Relatório de falhas de execuções anteriores que ainda não foram mostradas.
pub fn unseen_crash() -> Option<PathBuf> {
    let dir = log_dir();
    let seen_file = dir.join(".falhas_vistas");
    let seen = std::fs::read_to_string(&seen_file).unwrap_or_default();
    let mut v: Vec<PathBuf> = std::fs::read_dir(&dir)
        .ok()?
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.file_name().is_some_and(|n| n.to_string_lossy().starts_with("falha-")))
        .collect();
    v.sort();
    let last = v.pop()?;
    let name = last.file_name()?.to_string_lossy().to_string();
    if seen.lines().any(|l| l == name) {
        return None;
    }
    let _ = std::fs::write(&seen_file, format!("{seen}{name}\n"));
    Some(last)
}

/// Gera um relatório com o sistema, o contexto da IDE e o log recente.
/// Não leva chaves nem senhas: só o que vem em `context`.
pub fn make_report(context: &str) -> std::io::Result<PathBuf> {
    let mut txt = header("RELATÓRIO DA ALPHA IDE");
    txt.push_str(&format!("\nContexto:\n{context}\n"));
    if let Some(c) = latest_crash() {
        txt.push_str(&format!("\nÚltima falha registrada: {}\n", c.display()));
    }
    txt.push_str(&format!("\nÚltimas linhas do log:\n{}\n", recent_lines(1500)));
    let path = log_dir().join(format!("relatorio-{}.txt", stamp()));
    std::fs::write(&path, txt)?;
    log::info!(target: "alpha_ide", "Relatório salvo em {}", path.display());
    Ok(path)
}

fn latest_crash() -> Option<PathBuf> {
    let mut v: Vec<PathBuf> = std::fs::read_dir(log_dir())
        .ok()?
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.file_name().is_some_and(|n| n.to_string_lossy().starts_with("falha-")))
        .collect();
    v.sort();
    v.pop()
}

/// Abre a pasta no gerenciador de arquivos do sistema.
pub fn open_folder(p: &Path) {
    let prog = if cfg!(windows) {
        "explorer"
    } else if cfg!(target_os = "macos") {
        "open"
    } else {
        "xdg-open"
    };
    if let Err(e) = std::process::Command::new(prog).arg(p).spawn() {
        log::error!(target: "alpha_ide", "Não abri a pasta {}: {e}", p.display());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn entry_line_format() {
        let e = Entry { seq: 1, time: "2026-12-17 10:00:00.000".into(), level: Level::Error, target: "alpha_ide".into(), msg: "x".into() };
        assert_eq!(e.line(), "2026-12-17 10:00:00.000 ERROR [alpha_ide] x");
    }

    #[test]
    fn prune_keeps_newest() {
        let d = std::env::temp_dir().join(format!("alpha_log_test_{}", std::process::id()));
        let _ = std::fs::create_dir_all(&d);
        for i in 0..20 {
            std::fs::write(d.join(format!("alpha-ide-2026-01-{:02}.log", i + 1)), "x").unwrap();
        }
        std::fs::write(d.join("outro.txt"), "x").unwrap();
        prune(&d);
        let n = std::fs::read_dir(&d).unwrap().count();
        assert_eq!(n, KEEP_FILES + 1);
        assert!(d.join("alpha-ide-2026-01-20.log").exists());
        assert!(!d.join("alpha-ide-2026-01-01.log").exists());
        let _ = std::fs::remove_dir_all(&d);
    }
}
