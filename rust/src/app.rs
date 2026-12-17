//! Janela principal da Alpha IDE (egui).
use alpha_ide::core::boards::{self, Lang};
use alpha_ide::core::cardputer;
use alpha_ide::core::logging;
use alpha_ide::core::detect::DetectState;
use alpha_ide::core::edit;
use alpha_ide::core::highlight::{self, Syntax};
use alpha_ide::core::libraries::{self, Platform};
use alpha_ide::core::mikroe::{BootInfo, HidSession, SessionCmd, SessionEvent};
use alpha_ide::core::plotter::Plotter;
use alpha_ide::core::runner::{self, Done, Kind, Line, Step};
use alpha_ide::core::serial::{BAUDS, LineEnding, SerialConn, SerialEvent};
use alpha_ide::core::settings::Settings;
use alpha_ide::core::theme::*;
use alpha_ide::core::tools::{self, Plan};
use alpha_ide::core::{ai, detect, fpga, paths, project, snippets, xc8};
use crossbeam_channel::{Receiver, Sender, unbounded};
use eframe::egui::{
    self, Align, Color32, FontId, Key, KeyboardShortcut, Modifiers, RichText, TextEdit, text::CCursor, text::CCursorRange,
    text::LayoutJob,
};
use regex::Regex;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

const MAX_TERMINAL_LINES: usize = 5000;
const MAX_SERIAL_LINES: usize = 5000;

// ───────────────────────────── Documento ─────────────────────────────

struct Doc {
    uid: u64,
    path: Option<PathBuf>,
    text: String,
    saved: String,
    syntax: Syntax,
    /// Linha para onde rolar/posicionar o cursor no próximo quadro.
    goto_line: Option<usize>,
    /// Seleção a aplicar no próximo quadro (caracteres).
    set_sel: Option<(usize, usize)>,
    /// Linha marcada com erro de compilação.
    error_line: Option<usize>,
    /// Cache do realce: (hash do texto, job).
    hl: Option<(u64, f32, LayoutJob)>,
    cursor: (usize, usize),
}

impl Doc {
    fn title(&self) -> String {
        self.path
            .as_ref()
            .and_then(|p| p.file_name())
            .map(|s| s.to_string_lossy().to_string())
            .unwrap_or_else(|| "sem_titulo".into())
    }
    fn dirty(&self) -> bool {
        self.text != self.saved
    }
    fn editor_id(&self) -> egui::Id {
        egui::Id::unique(("alpha_editor", self.uid))
    }
}

fn hash_str(s: &str) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    s.hash(&mut h);
    h.finish()
}

// ───────────────────────────── Abas de baixo ─────────────────────────────

#[derive(Clone, Copy, PartialEq, Eq)]
enum BottomTab {
    Terminal,
    Errors,
    Serial,
    Plotter,
    Ai,
    Cardputer,
    Log,
}

/// Estado da aba Cardputer (gravação pelo USB-C).
#[derive(Default)]
struct CardputerUi {
    ports: Vec<cardputer::Port>,
    port: Option<String>,
    file: String,
    sketch: String,
    fast: bool,
    rx: Option<Receiver<cardputer::Event>>,
    log: Vec<Line>,
    progress: Option<(String, usize, usize)>,
    last_scan: Option<Instant>,
}

struct Running {
    tag: String,
    ok_msg: String,
    cancel: Arc<AtomicBool>,
    started: Instant,
    term_len: usize,
}

#[derive(Default)]
struct Wizard {
    open: bool,
    name: String,
    board: String,
    lang: Option<Lang>,
    folder: String,
    file: String,
}

struct Completion {
    word_start: usize,
    items: Vec<(String, String)>,
    sel: usize,
}

enum Confirm {
    CloseTab(usize),
    Quit,
}

pub struct AlphaApp {
    settings: Settings,
    docs: Vec<Doc>,
    active: usize,
    next_uid: u64,
    // Terminal / erros
    log_tx: Sender<Line>,
    log_rx: Receiver<Line>,
    terminal: Vec<Line>,
    errors: Vec<Line>,
    done_tx: Sender<Done>,
    done_rx: Receiver<Done>,
    running: Option<Running>,
    after_done: Option<Box<dyn FnOnce(&mut AlphaApp, bool)>>,
    bottom_tab: BottomTab,
    show_bottom: bool,
    show_sidebar: bool,
    // Placas
    detect_rx: Receiver<DetectState>,
    det: DetectState,
    port: Option<String>,
    // PIC HID
    hid: Option<HidSession>,
    hid_info: Option<BootInfo>,
    hid_pending_upload: Option<PathBuf>,
    hid_wait_until: Option<Instant>,
    progress: Option<(usize, usize)>,
    // Serial
    serial: Option<SerialConn>,
    serial_lines: Vec<String>,
    serial_input: String,
    serial_ending: LineEnding,
    serial_autoscroll: bool,
    serial_timestamps: bool,
    plotter: Plotter,
    cp: CardputerUi,
    // Log da IDE
    log_entries: Vec<logging::Entry>,
    log_seq: u64,
    log_level: log::Level,
    log_filter: String,
    toasts: Vec<(logging::Entry, Instant)>,
    crash_notice: Option<PathBuf>,
    /// Quadros desenhados; nos primeiros, pede a janela maximizada.
    frames: u32,
    // Busca
    find_open: bool,
    find_text: String,
    replace_text: String,
    find_case: bool,
    find_focus: bool,
    goto_open: bool,
    goto_text: String,
    // Completions
    completion: Option<Completion>,
    // Janelas
    wizard: Wizard,
    settings_open: bool,
    tools_open: bool,
    libs_open: bool,
    libs_search: String,
    about_open: bool,
    confirm: Option<Confirm>,
    allow_close: bool,
    // IA
    ai_history: Vec<ai::Msg>,
    ai_input: String,
    ai_with_file: bool,
    ai_rx: Option<Receiver<Result<String, String>>>,
    // Árvore lateral
    tree_cache: Option<(PathBuf, Instant, Vec<TreeEntry>)>,
    err_re: Regex,
    py_err_re: Regex,
}

#[derive(Clone)]
struct TreeEntry {
    depth: usize,
    path: PathBuf,
    is_dir: bool,
}

impl AlphaApp {
    pub fn new(cc: &eframe::CreationContext<'_>, args: Vec<PathBuf>) -> Self {
        apply_theme(&cc.egui_ctx);
        let settings = Settings::load();
        let (log_tx, log_rx) = unbounded();
        let (done_tx, done_rx) = unbounded();
        let mut app = AlphaApp {
            settings,
            docs: vec![],
            active: 0,
            next_uid: 1,
            log_tx,
            log_rx,
            terminal: vec![],
            errors: vec![],
            done_tx,
            done_rx,
            running: None,
            after_done: None,
            bottom_tab: BottomTab::Terminal,
            show_bottom: true,
            show_sidebar: true,
            detect_rx: detect::start(),
            det: DetectState::default(),
            port: None,
            hid: None,
            hid_info: None,
            hid_pending_upload: None,
            hid_wait_until: None,
            progress: None,
            serial: None,
            serial_lines: vec![],
            serial_input: String::new(),
            cp: CardputerUi {
                fast: true,
                sketch: cardputer::find_launcher_sketch().map(|p| p.display().to_string()).unwrap_or_default(),
                ..Default::default()
            },
            log_entries: vec![],
            log_seq: 0,
            log_level: log::Level::Info,
            log_filter: String::new(),
            toasts: vec![],
            crash_notice: logging::unseen_crash(),
            frames: 0,
            serial_ending: LineEnding::Nl,
            serial_autoscroll: true,
            serial_timestamps: false,
            plotter: Plotter::default(),
            find_open: false,
            find_text: String::new(),
            replace_text: String::new(),
            find_case: false,
            find_focus: false,
            goto_open: false,
            goto_text: String::new(),
            completion: None,
            wizard: Wizard::default(),
            settings_open: false,
            tools_open: false,
            libs_open: false,
            libs_search: String::new(),
            about_open: false,
            confirm: None,
            allow_close: false,
            ai_history: vec![],
            ai_input: String::new(),
            ai_with_file: true,
            ai_rx: None,
            tree_cache: None,
            err_re: Regex::new(r"^(?:\$ )?(.+?\.(?:c|h|cpp|ino|v|sv)):(\d+)(?::(\d+))?:").unwrap(),
            py_err_re: Regex::new(r#"File "(.+?)", line (\d+)"#).unwrap(),
        };
        app.log(format!("Alpha IDE (Rust) — raiz: {}", paths::ide_root().display()), Kind::Muted);
        let mut to_open: Vec<PathBuf> = args;
        if to_open.is_empty() {
            to_open = app.settings.open_files.clone();
        }
        for p in to_open {
            if p.is_file() {
                app.open_path(&p);
            }
        }
        app
    }

    // ───────────── Terminal ─────────────

    fn log(&mut self, text: impl Into<String>, kind: Kind) {
        let text = text.into();
        forward_log("alpha_ide::app", &text, kind);
        for l in text.split('\n') {
            self.terminal.push(Line::new(l, kind));
        }
        if self.terminal.len() > MAX_TERMINAL_LINES {
            let n = self.terminal.len() - MAX_TERMINAL_LINES;
            self.terminal.drain(..n);
        }
    }

    fn pump_channels(&mut self, ctx: &egui::Context) {
        let mut got = false;
        while let Ok(l) = self.log_rx.try_recv() {
            got = true;
            forward_log(logging::TARGET_OUTPUT, &l.text, l.kind);
            if l.to_errors {
                self.errors.push(l.clone());
                self.mark_error_line(&l.text);
            } else if self.running.is_some() && l.kind != Kind::Info && self.parse_error_location(&l.text).is_some() {
                self.mark_error_line(&l.text);
            }
            if l.kind == Kind::Err && !l.to_errors && !l.text.starts_with("Falhou") {
                self.errors.push(l.clone());
            }
            self.terminal.push(l);
        }
        if self.terminal.len() > MAX_TERMINAL_LINES {
            let n = self.terminal.len() - MAX_TERMINAL_LINES;
            self.terminal.drain(..n);
        }
        while let Ok(d) = self.done_rx.try_recv() {
            got = true;
            let run = self.running.take();
            let msg = run.as_ref().map(|r| (r.ok_msg.clone(), r.started.elapsed()));
            // Sem linhas marcadas como erro: leva a saída de erro desta execução para a aba Erros.
            if !d.ok && self.errors.is_empty() {
                if let Some(r) = &run {
                    let from = r.term_len.min(self.terminal.len());
                    let errs: Vec<Line> = self.terminal[from..]
                        .iter()
                        .filter(|l| matches!(l.kind, Kind::Warn | Kind::Err) && !l.text.starts_with("Falhou"))
                        .cloned()
                        .collect();
                    self.errors.extend(errs);
                }
            }
            if d.ok {
                if let Some((m, el)) = msg {
                    self.log(format!("{m}  ({:.1}s)", el.as_secs_f32()), Kind::Ok);
                }
            } else {
                self.log(format!("{} terminou com erro.", d.tag), Kind::Err);
                if !self.errors.is_empty() {
                    self.bottom_tab = BottomTab::Errors;
                }
            }
            if let Some(f) = self.after_done.take() {
                f(self, d.ok);
            }
        }
        // Detecção de placas
        while let Ok(st) = self.detect_rx.try_recv() {
            got = true;
            self.on_detect(st);
        }
        // Sessão HID
        let mut events = vec![];
        if let Some(h) = &self.hid {
            while let Ok(e) = h.events.try_recv() {
                events.push(e);
            }
        }
        for e in events {
            got = true;
            self.on_hid_event(e);
        }
        if let Some(t) = self.hid_wait_until {
            if Instant::now() > t {
                self.hid_wait_until = None;
                self.hid_pending_upload = None;
                self.log("Bootloader HID não apareceu. Resete o PIC (ou reconecte o USB) e tente de novo com Ctrl+E.", Kind::Err);
            }
        }
        // Serial
        let mut closed = false;
        if let Some(s) = &self.serial {
            while let Ok(e) = s.events.try_recv() {
                got = true;
                match e {
                    SerialEvent::Line(l) => {
                        self.plotter.add_line(&l);
                        let l = if self.serial_timestamps {
                            format!("{} → {l}", chrono_now())
                        } else {
                            l
                        };
                        self.serial_lines.push(l);
                    }
                    SerialEvent::Error(e) => self.serial_lines.push(format!("[erro] {e}")),
                    SerialEvent::Closed => closed = true,
                }
            }
        }
        if self.serial_lines.len() > MAX_SERIAL_LINES {
            let n = self.serial_lines.len() - MAX_SERIAL_LINES;
            self.serial_lines.drain(..n);
        }
        if closed {
            self.serial = None;
            self.serial_lines.push("[porta fechada]".into());
        }
        // IA
        if let Some(rx) = &self.ai_rx {
            if let Ok(r) = rx.try_recv() {
                got = true;
                self.ai_rx = None;
                match r {
                    Ok(t) => self.ai_history.push(ai::Msg { role: "assistant".into(), content: t }),
                    Err(e) => self.ai_history.push(ai::Msg { role: "erro".into(), content: e }),
                }
            }
        }
        // Log da IDE e avisos de erro na tela
        let new = logging::since(self.log_seq);
        if let Some(last) = new.last() {
            self.log_seq = last.seq;
            self.log_entries.extend(new);
            if self.log_entries.len() > 5000 {
                let n = self.log_entries.len() - 5000;
                self.log_entries.drain(..n);
            }
            got = true;
        }
        for e in logging::take_toasts() {
            got = true;
            if !self.toasts.iter().any(|(t, _)| t.msg == e.msg) {
                self.toasts.push((e, Instant::now()));
            }
        }
        if self.toasts.len() > 4 {
            let n = self.toasts.len() - 4;
            self.toasts.drain(..n);
        }
        self.toasts.retain(|(_, t)| t.elapsed() < Duration::from_secs(12));
        // Cardputer
        let cp_events: Vec<cardputer::Event> = self.cp.rx.as_ref().map(|rx| rx.try_iter().collect()).unwrap_or_default();
        for e in cp_events {
            got = true;
            self.on_cardputer_event(e);
        }
        if got {
            ctx.request_repaint();
        }
        // Threads em atividade: repinta periodicamente para ler os canais.
        let busy = self.running.is_some() || self.hid.is_some() || self.serial.is_some() || self.ai_rx.is_some() || self.hid_wait_until.is_some() || self.cp.rx.is_some() || !self.toasts.is_empty();
        ctx.request_repaint_after(Duration::from_millis(if busy { 50 } else { 500 }));
    }

    fn mark_error_line(&mut self, text: &str) {
        let Some((file, line)) = self.parse_error_location(text) else { return };
        if let Some(d) = self.docs.iter_mut().find(|d| d.path.as_ref().is_some_and(|p| same_file(p, &file))) {
            if d.error_line.is_none() {
                d.error_line = Some(line);
            }
        }
    }

    fn parse_error_location(&self, text: &str) -> Option<(PathBuf, usize)> {
        if let Some(c) = self.err_re.captures(text.trim()) {
            return Some((PathBuf::from(&c[1]), c[2].parse().ok()?));
        }
        if let Some(c) = self.py_err_re.captures(text) {
            return Some((PathBuf::from(&c[1]), c[2].parse().ok()?));
        }
        None
    }

    fn jump_to_error(&mut self, text: &str) {
        let Some((file, line)) = self.parse_error_location(text) else { return };
        let path = if file.is_absolute() {
            file
        } else {
            // Relativo à pasta do arquivo ativo ou a build/
            let base = self.active_doc().and_then(|d| d.path.clone()).and_then(|p| p.parent().map(Path::to_path_buf));
            match base {
                Some(b) if b.join(&file).is_file() => b.join(&file),
                Some(b) if b.join("build").join(&file).is_file() => b.join("build").join(&file),
                Some(b) => b.join(file.file_name().unwrap_or_default()),
                None => file,
            }
        };
        if path.is_file() {
            self.open_path(&path);
            if let Some(d) = self.docs.get_mut(self.active) {
                d.goto_line = Some(line);
                d.error_line = Some(line);
            }
        }
    }

    // ───────────── Placas ─────────────

    fn on_detect(&mut self, st: DetectState) {
        if st.hid.is_some() && self.det.hid.is_none() {
            let (v, p, label) = st.hid.clone().unwrap();
            self.log(format!("Bootloader HID detectado: {label} ({v:04X}:{p:04X})."), Kind::Info);
            if self.hid_pending_upload.is_some() && self.hid.is_none() {
                self.hid_wait_until = None;
                self.start_hid_session(v, p);
            }
        }
        if st.msd_drive.is_some() && self.det.msd_drive.is_none() {
            self.log(format!("Drive do bootloader do PIC detectado: {}", st.msd_drive.clone().unwrap()), Kind::Info);
        }
        for p in &st.ports {
            if !self.det.ports.iter().any(|o| o.name == p.name) {
                let b = p.board_id.map(|b| boards::board(b).name).unwrap_or("dispositivo serial");
                self.log(format!("Conectado: {} — {} ({})", p.name, b, p.desc), Kind::Muted);
            }
        }
        // Escolhe a porta automaticamente quando a atual some ou não há nenhuma.
        let still = self.port.as_ref().is_some_and(|cur| st.ports.iter().any(|p| &p.name == cur));
        if !still {
            let board = self.settings.board_id.clone();
            self.port = st
                .ports
                .iter()
                .find(|p| p.board_id == Some(board.as_str()))
                .or(st.ports.iter().find(|p| p.board_id.is_some()))
                .or(st.ports.first())
                .map(|p| p.name.clone());
        }
        self.det = st;
    }

    fn start_hid_session(&mut self, vid: u16, pid: u16) {
        self.log("Conectando ao bootloader HID (INFO → BOOT → SYNC)...", Kind::Info);
        self.hid = Some(HidSession::start(vid, pid, self.log_tx.clone()));
    }

    fn on_hid_event(&mut self, e: SessionEvent) {
        match e {
            SessionEvent::Connected(bi) => {
                self.log(
                    format!(
                        "PIC segurado no bootloader: {} BootStart 0x{:04X}, flash 0x{:X}, bloco {} B.",
                        bi.mcu_type, bi.boot_start, bi.mcu_size, bi.erase_block
                    ),
                    Kind::Ok,
                );
                if bi.boot_start != 0 && self.settings.pic_hid_bootstart != bi.boot_start {
                    self.settings.pic_hid_bootstart = bi.boot_start;
                    self.settings.save();
                    self.log("  BootStart salvo: recompile (Ctrl+R) se o .hex foi gerado com outro valor.", Kind::Muted);
                }
                self.hid_info = Some(bi);
                if let Some(hex) = self.hid_pending_upload.take() {
                    self.send_hid_upload(hex);
                }
            }
            SessionEvent::Progress(d, t) => self.progress = Some((d, t)),
            SessionEvent::UploadFinished(rc) => {
                self.progress = None;
                if rc != 0 {
                    self.bottom_tab = BottomTab::Terminal;
                }
            }
            SessionEvent::Lost(rebooted) => {
                self.hid = None;
                self.hid_info = None;
                self.progress = None;
                if !rebooted {
                    self.log("Sessão HID encerrada.", Kind::Muted);
                }
            }
        }
    }

    fn send_hid_upload(&mut self, hex: PathBuf) {
        self.log(format!("Gravando {} pelo bootloader HID...", hex.file_name().unwrap_or_default().to_string_lossy()), Kind::Info);
        if let Some(h) = &self.hid {
            let _ = h.tx.send(SessionCmd::Upload(hex));
        }
    }

    // ───────────── Arquivos ─────────────

    fn active_doc(&self) -> Option<&Doc> {
        self.docs.get(self.active)
    }

    fn new_doc(&mut self, path: Option<PathBuf>, text: String) {
        let syntax = path.as_deref().map(Syntax::for_path).unwrap_or(Syntax::C);
        let uid = self.next_uid;
        self.next_uid += 1;
        self.docs.push(Doc {
            uid,
            path,
            saved: text.clone(),
            text,
            syntax,
            goto_line: None,
            set_sel: None,
            error_line: None,
            hl: None,
            cursor: (0, 0),
        });
        self.active = self.docs.len() - 1;
    }

    fn open_path(&mut self, p: &Path) {
        if let Some(i) = self.docs.iter().position(|d| d.path.as_deref().is_some_and(|q| same_file(q, p))) {
            self.active = i;
            return;
        }
        match std::fs::read(p) {
            Ok(bytes) => {
                let text = String::from_utf8_lossy(&bytes).replace("\r\n", "\n");
                self.new_doc(Some(p.to_path_buf()), text);
                self.settings.push_recent(p.to_path_buf());
                if let Some((dir, meta)) = project::meta_for_file(p) {
                    if !meta.placa.is_empty() && boards::BOARDS.iter().any(|b| b.id == meta.placa) {
                        self.settings.board_id = meta.placa.clone();
                    }
                    self.settings.project_dir = Some(dir);
                } else if let Some(parent) = p.parent() {
                    if self.settings.project_dir.is_none() {
                        self.settings.project_dir = Some(parent.to_path_buf());
                    }
                }
            }
            Err(e) => self.log(format!("Não foi possível abrir {}: {e}", p.display()), Kind::Err),
        }
    }

    fn open_dialog(&mut self) {
        let start = self.settings.project_dir.clone().unwrap_or_else(paths::projects_root);
        if let Some(files) = rfd::FileDialog::new()
            .set_directory(start)
            .add_filter("Código", &["py", "c", "h", "ino", "cpp", "v", "sv", "cst", "hex", "txt", "md", "json"])
            .add_filter("Todos", &["*"])
            .pick_files()
        {
            for f in files {
                self.open_path(&f);
            }
        }
    }

    fn open_folder_dialog(&mut self) {
        if let Some(d) = rfd::FileDialog::new().set_directory(paths::projects_root()).pick_folder() {
            if let Some(meta) = project::read_meta(&d) {
                self.settings.board_id = meta.placa.clone();
            }
            self.settings.project_dir = Some(d.clone());
            self.tree_cache = None;
            // Abre o arquivo principal, se houver
            if let Ok(rd) = std::fs::read_dir(&d) {
                let mut files: Vec<PathBuf> = rd.flatten().map(|e| e.path()).filter(|p| p.is_file() && is_code(p)).collect();
                files.sort();
                if let Some(f) = files.first() {
                    self.open_path(f);
                }
            }
        }
    }

    fn save_doc(&mut self, i: usize) -> bool {
        let Some(d) = self.docs.get(i) else { return false };
        let path = match &d.path {
            Some(p) => p.clone(),
            None => {
                let dir = self.settings.project_dir.clone().unwrap_or_else(paths::projects_root);
                let ext = match d.syntax {
                    Syntax::Python => "py",
                    Syntax::Verilog => "v",
                    _ => "c",
                };
                match rfd::FileDialog::new().set_directory(dir).set_file_name(format!("sem_titulo.{ext}")).save_file() {
                    Some(p) => p,
                    None => return false,
                }
            }
        };
        let text = self.docs[i].text.clone();
        match std::fs::write(&path, &text) {
            Ok(_) => {
                let d = &mut self.docs[i];
                d.saved = text;
                if d.path.is_none() {
                    d.syntax = Syntax::for_path(&path);
                    d.hl = None;
                }
                d.path = Some(path.clone());
                self.settings.push_recent(path);
                self.tree_cache = None;
                true
            }
            Err(e) => {
                self.log(format!("Erro ao salvar {}: {e}", path.display()), Kind::Err);
                false
            }
        }
    }

    fn save_all(&mut self) {
        for i in 0..self.docs.len() {
            if self.docs[i].dirty() && self.docs[i].path.is_some() {
                self.save_doc(i);
            }
        }
    }

    fn close_tab(&mut self, i: usize, force: bool) {
        if i >= self.docs.len() {
            return;
        }
        if !force && self.docs[i].dirty() {
            self.confirm = Some(Confirm::CloseTab(i));
            return;
        }
        self.docs.remove(i);
        if self.active >= self.docs.len() {
            self.active = self.docs.len().saturating_sub(1);
        }
        self.completion = None;
    }

    /// Recarrega do disco os arquivos abertos que não têm alterações (depois de formatar).
    fn reload_clean_docs(&mut self) {
        for d in self.docs.iter_mut() {
            if let Some(p) = &d.path {
                if !d.dirty() {
                    if let Ok(t) = std::fs::read_to_string(p) {
                        let t = t.replace("\r\n", "\n");
                        if t != d.text {
                            d.text = t.clone();
                            d.saved = t;
                            d.hl = None;
                        }
                    }
                }
            }
        }
    }

    // ───────────── Compilar / gravar ─────────────

    fn board(&self) -> &'static boards::Board {
        boards::board(&self.settings.board_id)
    }

    fn start_steps(&mut self, steps: Vec<Step>, tag: String, ok_msg: String) {
        if self.running.is_some() {
            self.log("Já há uma tarefa em andamento. Aguarde ou clique em Parar.", Kind::Warn);
            return;
        }
        let cancel = Arc::new(AtomicBool::new(false));
        self.running = Some(Running { tag: tag.clone(), ok_msg, cancel: cancel.clone(), started: Instant::now(), term_len: self.terminal.len() });
        self.show_bottom = true;
        if self.bottom_tab == BottomTab::Errors {
            self.bottom_tab = BottomTab::Terminal;
        }
        runner::run_steps(steps, tag, self.log_tx.clone(), self.done_tx.clone(), cancel);
    }

    fn ctx_for<'a>(&'a self, file: &'a Path) -> tools::Ctx<'a> {
        tools::Ctx {
            board: &self.settings.board_id,
            file,
            port: self.port.as_deref(),
            arduino_cli_saved: &self.settings.arduino_cli_path,
            hid_boot_start: self.settings.pic_hid_bootstart,
            pic_msd_drive: self.det.msd_drive.as_deref(),
            pic_hid_ready: self.hid_info.is_some() || self.det.hid.is_some(),
            fpga_flash: self.settings.fpga_flash,
        }
    }

    fn active_file_saved(&mut self) -> Option<PathBuf> {
        if self.docs.is_empty() {
            self.log("Abra ou crie um arquivo primeiro (Ctrl+N).", Kind::Warn);
            return None;
        }
        self.save_all();
        let i = self.active;
        if self.docs[i].path.is_none() && !self.save_doc(i) {
            return None;
        }
        for d in self.docs.iter_mut() {
            d.error_line = None;
        }
        self.errors.clear();
        self.docs[i].path.clone()
    }

    fn cmd_verify(&mut self) {
        let Some(file) = self.active_file_saved() else { return };
        self.log(format!("── Verificar: {} · {}", file.file_name().unwrap_or_default().to_string_lossy(), self.board().name), Kind::Info);
        let plan = tools::verify(&self.ctx_for(&file));
        self.exec_plan(plan);
    }

    fn cmd_run(&mut self) {
        let Some(file) = self.active_file_saved() else { return };
        let board = self.settings.board_id.clone();
        self.log(format!("── Executar/gravar: {} · {}", file.file_name().unwrap_or_default().to_string_lossy(), self.board().name), Kind::Info);
        // PIC sem bootloader à vista: espera ele aparecer (resete o PIC).
        if board == "pic18f4550" && self.hid.is_none() && self.det.hid.is_none() && self.det.msd_drive.is_none() {
            let hex = if file.extension().is_some_and(|e| e == "hex") { file.clone() } else { xc8::hex_path(&file) };
            if !hex.is_file() {
                self.log(format!("{} não existe. Compile antes com Ctrl+R.", hex.display()), Kind::Err);
                return;
            }
            self.hid_pending_upload = Some(hex);
            self.hid_wait_until = Some(Instant::now() + Duration::from_millis(7500));
            self.log("Aguardando o bootloader HID... resete o PIC (ou reconecte o USB).", Kind::Info);
            return;
        }
        // Libera a porta serial antes de mpremote/arduino-cli usarem.
        if let (Some(s), Some(p)) = (&self.serial, &self.port) {
            if &s.port == p {
                self.serial = None;
                self.log(format!("Monitor serial desconectado para liberar {p}."), Kind::Muted);
            }
        }
        let plan = tools::run(&self.ctx_for(&file));
        self.exec_plan(plan);
    }

    fn exec_plan(&mut self, plan: Plan) {
        match plan {
            Plan::Steps { steps, ok_msg, tag } => self.start_steps(steps, tag, ok_msg),
            Plan::PicHid { hex } => {
                if self.hid_info.is_some() {
                    self.send_hid_upload(hex);
                } else if let Some((v, p, _)) = self.det.hid.clone() {
                    self.hid_pending_upload = Some(hex);
                    if self.hid.is_none() {
                        self.start_hid_session(v, p);
                    }
                }
            }
            Plan::PicMsd { hex, drive } => match tools::pic_msd_copy(&hex, &drive) {
                Ok(m) => self.log(m, Kind::Ok),
                Err(e) => self.log(e, Kind::Err),
            },
            Plan::Fail(msg, hint) => {
                self.log(msg, Kind::Err);
                if let Some(h) = hint {
                    self.log(h, Kind::Muted);
                }
            }
        }
    }

    fn cmd_stop(&mut self) {
        if let Some(r) = &self.running {
            r.cancel.store(true, Ordering::Relaxed);
        }
        if self.hid_wait_until.take().is_some() {
            self.hid_pending_upload = None;
            self.log("Espera pelo bootloader cancelada.", Kind::Muted);
        }
    }

    fn cmd_pic_reboot(&mut self) {
        if let Some(h) = &self.hid {
            let _ = h.tx.send(SessionCmd::Reboot);
        } else {
            self.log("Nenhuma sessão HID ativa (o PIC já está rodando o programa).", Kind::Muted);
        }
    }

    fn cmd_upload_hex(&mut self) {
        let Some(hex) = rfd::FileDialog::new()
            .set_directory(self.settings.project_dir.clone().unwrap_or_else(paths::projects_root))
            .add_filter("Intel HEX", &["hex"])
            .pick_file()
        else {
            return;
        };
        self.settings.board_id = "pic18f4550".into();
        if self.hid_info.is_some() {
            self.send_hid_upload(hex);
        } else if let Some((v, p, _)) = self.det.hid.clone() {
            self.hid_pending_upload = Some(hex);
            if self.hid.is_none() {
                self.start_hid_session(v, p);
            }
        } else if let Some(d) = self.det.msd_drive.clone() {
            self.exec_plan(Plan::PicMsd { hex, drive: d });
        } else {
            self.hid_pending_upload = Some(hex);
            self.hid_wait_until = Some(Instant::now() + Duration::from_millis(7500));
            self.log("Aguardando o bootloader HID... resete o PIC (ou reconecte o USB).", Kind::Info);
        }
    }

    fn cmd_format(&mut self) {
        let Some(file) = self.active_file_saved() else { return };
        let step = match Syntax::for_path(&file) {
            Syntax::Python => tools::format_step(&file),
            Syntax::C => runner::which("clang-format").map(|c| Step::new(c.display().to_string(), vec!["-i".into(), file.display().to_string()])),
            _ => None,
        };
        match step {
            Some(st) => {
                self.after_done = Some(Box::new(|app: &mut AlphaApp, _ok| app.reload_clean_docs()));
                self.start_steps(vec![st], "formatar".into(), "Código formatado.".into());
            }
            None => self.log("Formatador não encontrado (black para Python, clang-format para C).", Kind::Err),
        }
    }

    fn cmd_git(&mut self, what: &str) {
        let Some(dir) = self.settings.project_dir.clone() else {
            self.log("Abra um projeto primeiro.", Kind::Warn);
            return;
        };
        let args: Vec<String> = match what {
            "status" => vec!["status", "--short", "--branch"],
            "log" => vec!["log", "--oneline", "-20"],
            _ => vec!["diff", "--stat"],
        }
        .into_iter()
        .map(String::from)
        .collect();
        self.start_steps(vec![Step::new("git", args).cwd(dir).timeout(30)], "git".into(), "git concluído.".into());
    }

    fn fix_sketch(&mut self) {
        let Some(p) = self.active_doc().and_then(|d| d.path.clone()) else { return };
        if tools::sketch_folder_ok(&p) {
            self.log("O sketch já está numa pasta com o mesmo nome.", Kind::Muted);
            return;
        }
        match tools::fix_sketch_folder(&p) {
            Ok(n) => {
                if let Some(d) = self.docs.get_mut(self.active) {
                    d.path = Some(n.clone());
                }
                self.tree_cache = None;
                self.log(format!("Sketch movido para {}", n.display()), Kind::Ok);
            }
            Err(e) => self.log(format!("Não foi possível mover: {e}"), Kind::Err),
        }
    }

    // ───────────── Atalhos ─────────────

    fn shortcuts(&mut self, ctx: &egui::Context) {
        let ctrl = Modifiers::COMMAND;
        let cs = Modifiers::COMMAND | Modifiers::SHIFT;
        let ca = Modifiers::COMMAND | Modifiers::ALT;
        let pressed = |m: Modifiers, k: Key| ctx.input_mut(|i| i.consume_shortcut(&KeyboardShortcut::new(m, k)));
        if pressed(cs, Key::S) {
            self.save_all();
        }
        if pressed(cs, Key::M) {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Serial;
        }
        if pressed(cs, Key::P) {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Plotter;
        }
        if pressed(cs, Key::K) {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Cardputer;
        }
        if pressed(cs, Key::I) {
            self.libs_open = true;
        }
        if pressed(ca, Key::A) {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Ai;
        }
        if pressed(ctrl, Key::N) {
            self.open_wizard();
        }
        if pressed(ctrl, Key::O) {
            self.open_dialog();
        }
        if pressed(ctrl, Key::S) {
            let i = self.active;
            self.save_doc(i);
        }
        if pressed(ctrl, Key::W) {
            let i = self.active;
            self.close_tab(i, false);
        }
        if pressed(ctrl, Key::F) {
            self.find_open = true;
            self.find_focus = true;
            if let Some(d) = self.active_doc() {
                let (a, b) = (d.cursor.0.min(d.cursor.1), d.cursor.0.max(d.cursor.1));
                if a != b {
                    let (ba, bb) = (edit::byte_of(&d.text, a), edit::byte_of(&d.text, b));
                    let sel = d.text[ba..bb].to_string();
                    if !sel.contains('\n') {
                        self.find_text = sel;
                    }
                }
            }
        }
        if pressed(ctrl, Key::H) {
            self.find_open = true;
            self.find_focus = true;
        }
        if pressed(ctrl, Key::G) {
            self.goto_open = true;
        }
        if pressed(ctrl, Key::R) {
            self.cmd_verify();
        }
        if pressed(ctrl, Key::E) {
            self.cmd_run();
        }
        if pressed(ctrl, Key::U) {
            self.cmd_upload_hex();
        }
        if pressed(ctrl, Key::T) {
            self.cmd_format();
        }
        if pressed(ctrl, Key::Comma) {
            self.settings_open = true;
        }
        if pressed(ctrl, Key::B) {
            self.show_sidebar = !self.show_sidebar;
        }
        if pressed(ctrl, Key::J) {
            self.show_bottom = !self.show_bottom;
        }
        if pressed(Modifiers::NONE, Key::F11) {
            toggle_fullscreen(ctx);
        }
        if pressed(Modifiers::NONE, Key::F3) {
            self.find_next(true);
        }
        if pressed(ctrl, Key::Tab) && !self.docs.is_empty() {
            self.active = (self.active + 1) % self.docs.len();
        }
    }

    // ───────────── Busca ─────────────

    fn find_next(&mut self, forward: bool) {
        let needle = self.find_text.clone();
        let case = self.find_case;
        let Some(d) = self.docs.get_mut(self.active) else { return };
        let hits = edit::find_all(&d.text, &needle, case);
        if hits.is_empty() {
            return;
        }
        let cur = d.cursor.0.max(d.cursor.1);
        let curmin = d.cursor.0.min(d.cursor.1);
        let hit = if forward {
            hits.iter().find(|h| h.0 >= cur).or(hits.first())
        } else {
            hits.iter().rev().find(|h| h.1 <= curmin).or(hits.last())
        };
        if let Some(&(a, b)) = hit {
            d.set_sel = Some((a, b));
            d.cursor = (a, b);
        }
    }

    fn replace_one(&mut self) {
        let needle = self.find_text.clone();
        let rep = self.replace_text.clone();
        let case = self.find_case;
        let Some(d) = self.docs.get_mut(self.active) else { return };
        let (a, b) = (d.cursor.0.min(d.cursor.1), d.cursor.0.max(d.cursor.1));
        let hits = edit::find_all(&d.text, &needle, case);
        if hits.contains(&(a, b)) {
            let (ba, bb) = (edit::byte_of(&d.text, a), edit::byte_of(&d.text, b));
            d.text.replace_range(ba..bb, &rep);
            let e = a + rep.chars().count();
            d.cursor = (e, e);
            d.set_sel = Some((e, e));
        }
        self.find_next(true);
    }

    fn replace_all(&mut self) {
        let needle = self.find_text.clone();
        let rep = self.replace_text.clone();
        let case = self.find_case;
        let Some(d) = self.docs.get_mut(self.active) else { return };
        let hits = edit::find_all(&d.text, &needle, case);
        let n = hits.len();
        for (a, b) in hits.into_iter().rev() {
            let (ba, bb) = (edit::byte_of(&d.text, a), edit::byte_of(&d.text, b));
            d.text.replace_range(ba..bb, &rep);
        }
        self.log(format!("{n} ocorrência(s) substituída(s)."), Kind::Muted);
    }

    // ───────────── Assistente de novo projeto ─────────────

    fn open_wizard(&mut self) {
        let board = self.settings.board_id.clone();
        let b = boards::board(&board);
        self.wizard = Wizard {
            open: true,
            name: "meu_projeto".into(),
            board: board.clone(),
            lang: Some(b.default_lang),
            folder: paths::projects_root().display().to_string(),
            file: project::default_name(&board, b.default_lang).into(),
        };
    }

    fn create_project(&mut self) {
        let w = &self.wizard;
        let name = w.name.trim().to_string();
        if name.is_empty() || name.contains(['/', '\\', ':', '*', '?', '"', '<', '>', '|']) {
            self.log("Nome de projeto inválido.", Kind::Err);
            return;
        }
        let lang = w.lang.unwrap_or(Lang::C);
        let folder = PathBuf::from(&w.folder);
        let board = w.board.clone();
        let file = if w.file.trim().is_empty() { project::default_name(&board, lang).to_string() } else { w.file.trim().to_string() };
        if folder.join(&name).exists() {
            self.log(format!("A pasta {} já existe — escolha outro nome.", folder.join(&name).display()), Kind::Err);
            return;
        }
        match project::create(&folder, &name, &board, lang, &file) {
            Ok(f) => {
                self.settings.board_id = board.clone();
                self.wizard.open = false;
                self.open_path(&f);
                self.settings.project_dir = Some(folder.join(&name));
                self.tree_cache = None;
                self.log(format!("Projeto: {name}  |  {}  |  {}", boards::board(&board).name, lang.label()), Kind::Info);
            }
            Err(e) => self.log(format!("Erro ao criar o projeto: {e}"), Kind::Err),
        }
    }
}

fn same_file(a: &Path, b: &Path) -> bool {
    a == b || (std::fs::canonicalize(a).ok().is_some() && std::fs::canonicalize(a).ok() == std::fs::canonicalize(b).ok())
}

fn is_code(p: &Path) -> bool {
    matches!(
        p.extension().map(|e| e.to_string_lossy().to_ascii_lowercase()).as_deref(),
        Some("py" | "c" | "h" | "ino" | "cpp" | "v" | "sv")
    )
}

fn chrono_now() -> String {
    chrono::Local::now().format("%H:%M:%S%.3f").to_string()
}

/// Alterna a tela cheia sem bordas (F11); ao sair, volta maximizada.
fn toggle_fullscreen(ctx: &egui::Context) {
    let full = ctx.input(|i| i.viewport().fullscreen.unwrap_or(false));
    ctx.send_viewport_cmd(egui::ViewportCommand::Fullscreen(!full));
    if full {
        ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(true));
    }
    log::info!(target: "alpha_ide::app", "Tela cheia: {}", !full);
}

/// Manda uma linha da IDE para o log em arquivo, no nível do tipo da linha.
fn forward_log(target: &str, text: &str, kind: Kind) {
    let text = text.trim_end();
    if text.is_empty() {
        return;
    }
    match kind {
        Kind::Err => log::error!(target: target, "{text}"),
        Kind::Warn => log::warn!(target: target, "{text}"),
        Kind::Muted => log::debug!(target: target, "{text}"),
        _ => log::info!(target: target, "{text}"),
    }
}

fn level_color(l: log::Level) -> Color32 {
    match l {
        log::Level::Error => TERM_ERR,
        log::Level::Warn => TERM_WARN,
        log::Level::Info => TEXT_MAIN,
        _ => TERM_MUTED,
    }
}

fn kind_color(k: Kind) -> Color32 {
    match k {
        Kind::Normal => TEXT_MAIN,
        Kind::Info => TERM_INFO,
        Kind::Ok => TERM_OK,
        Kind::Warn => TERM_WARN,
        Kind::Err => TERM_ERR,
        Kind::Muted => TERM_MUTED,
    }
}

fn apply_theme(ctx: &egui::Context) {
    alpha_ide::core::theme::apply(ctx);
    ctx.global_style_mut(|s| {
        s.spacing.item_spacing = egui::vec2(6.0, 4.0);
        s.spacing.button_padding = egui::vec2(8.0, 3.0);
    });
}

// ───────────────────────────── Interface ─────────────────────────────

impl eframe::App for AlphaApp {
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        // Abre maximizada: alguns gerenciadores de janela ignoram o pedido feito
        // antes de a janela aparecer, então repete nos primeiros quadros.
        if self.frames < 3 {
            self.frames += 1;
            if !ctx.input(|i| i.viewport().fullscreen.unwrap_or(false)) {
                ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(true));
            }
        }
        self.pump_channels(&ctx);
        self.shortcuts(&ctx);
        self.handle_close(&ctx);
        self.update_title(&ctx);

        egui::Panel::top("menubar")
            .frame(egui::Frame::new().fill(BG_TOPBAR).inner_margin(egui::Margin::symmetric(6, 3)))
            .show(ui, |ui| self.menu_bar(ui));
        egui::Panel::top("toolbar")
            .frame(egui::Frame::new().fill(BG_TOOLBAR).inner_margin(egui::Margin::symmetric(8, 4)))
            .show(ui, |ui| self.toolbar(ui));
        egui::Panel::bottom("statusbar")
            .frame(egui::Frame::new().fill(BG_STATUSBAR).inner_margin(egui::Margin::symmetric(8, 2)))
            .show(ui, |ui| self.status_bar(ui));
        if self.show_bottom {
            egui::Panel::bottom("bottom")
                .resizable(true)
                .default_size(220.0)
                .size_range(80.0..=900.0)
                .frame(egui::Frame::new().fill(BG_BOTTOM).inner_margin(egui::Margin::same(4)))
                .show(ui, |ui| self.bottom_panel(ui));
        }
        if self.show_sidebar {
            egui::Panel::left("sidebar")
                .resizable(true)
                .default_size(220.0)
                .frame(egui::Frame::new().fill(BG_SIDEBAR).inner_margin(egui::Margin::same(6)))
                .show(ui, |ui| self.sidebar(ui));
        }
        egui::CentralPanel::default()
            .frame(egui::Frame::new().fill(BG_EDITOR))
            .show(ui, |ui| self.central(ui));

        self.windows(&ctx);
        self.toasts_ui(&ctx);
        self.crash_window(&ctx);
    }

    fn on_exit(&mut self) {
        self.settings.open_files = self.docs.iter().filter_map(|d| d.path.clone()).collect();
        self.settings.save();
        if let Some(h) = &self.hid {
            let _ = h.tx.send(SessionCmd::Stop);
        }
    }
}

impl AlphaApp {
    fn update_title(&self, ctx: &egui::Context) {
        let t = match self.active_doc() {
            Some(d) => format!("{}{} — Alpha IDE", d.title(), if d.dirty() { " •" } else { "" }),
            None => "Alpha IDE".into(),
        };
        ctx.send_viewport_cmd(egui::ViewportCommand::Title(t));
    }

    fn handle_close(&mut self, ctx: &egui::Context) {
        if ctx.input(|i| i.viewport().close_requested()) && !self.allow_close && self.docs.iter().any(|d| d.dirty()) {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            self.confirm = Some(Confirm::Quit);
        }
    }

    fn menu_bar(&mut self, ui: &mut egui::Ui) {
        egui::MenuBar::new().ui(ui, |ui| {
            ui.label(RichText::new("α").color(ACCENT).strong().size(16.0));
            ui.menu_button("Arquivo", |ui| {
                if ui.add(egui::Button::new("Novo projeto…").shortcut_text("Ctrl+N")).clicked() {
                    self.open_wizard();
                    ui.close();
                }
                if ui.button("Novo arquivo").clicked() {
                    let syn = if self.board().default_lang == Lang::Python { Syntax::Python } else { Syntax::C };
                    self.new_doc(None, String::new());
                    if let Some(d) = self.docs.last_mut() {
                        d.syntax = syn;
                    }
                    ui.close();
                }
                if ui.add(egui::Button::new("Abrir arquivo…").shortcut_text("Ctrl+O")).clicked() {
                    self.open_dialog();
                    ui.close();
                }
                if ui.button("Abrir pasta de projeto…").clicked() {
                    self.open_folder_dialog();
                    ui.close();
                }
                ui.menu_button("Recentes", |ui| {
                    let rec = self.settings.recents.clone();
                    if rec.is_empty() {
                        ui.label(RichText::new("(nenhum)").color(TEXT_DIM));
                    }
                    for r in rec {
                        if ui.button(r.display().to_string()).clicked() {
                            self.open_path(&r);
                            ui.close();
                        }
                    }
                });
                ui.separator();
                if ui.add(egui::Button::new("Salvar").shortcut_text("Ctrl+S")).clicked() {
                    let i = self.active;
                    self.save_doc(i);
                    ui.close();
                }
                if ui.add(egui::Button::new("Salvar tudo").shortcut_text("Ctrl+Shift+S")).clicked() {
                    self.save_all();
                    ui.close();
                }
                if ui.add(egui::Button::new("Fechar aba").shortcut_text("Ctrl+W")).clicked() {
                    let i = self.active;
                    self.close_tab(i, false);
                    ui.close();
                }
                ui.separator();
                if ui.add(egui::Button::new("Configurações…").shortcut_text("Ctrl+,")).clicked() {
                    self.settings_open = true;
                    ui.close();
                }
                if ui.button("Sair").clicked() {
                    ui.ctx().send_viewport_cmd(egui::ViewportCommand::Close);
                    ui.close();
                }
            });
            ui.menu_button("Editar", |ui| {
                if ui.add(egui::Button::new("Localizar").shortcut_text("Ctrl+F")).clicked() {
                    self.find_open = true;
                    self.find_focus = true;
                    ui.close();
                }
                if ui.add(egui::Button::new("Substituir").shortcut_text("Ctrl+H")).clicked() {
                    self.find_open = true;
                    ui.close();
                }
                if ui.add(egui::Button::new("Ir para linha…").shortcut_text("Ctrl+G")).clicked() {
                    self.goto_open = true;
                    ui.close();
                }
                ui.separator();
                ui.label(RichText::new("No editor: Ctrl+D duplica · Ctrl+/ comenta · Ctrl+Espaço completa · Tab expande snippet").color(TEXT_DIM));
                ui.separator();
                if ui.add(egui::Button::new("Formatar código").shortcut_text("Ctrl+T")).clicked() {
                    self.cmd_format();
                    ui.close();
                }
            });
            ui.menu_button("Sketch", |ui| {
                if ui.add(egui::Button::new("Verificar / compilar").shortcut_text("Ctrl+R")).clicked() {
                    self.cmd_verify();
                    ui.close();
                }
                if ui.add(egui::Button::new("Executar / gravar").shortcut_text("Ctrl+E")).clicked() {
                    self.cmd_run();
                    ui.close();
                }
                if ui.button("Parar").clicked() {
                    self.cmd_stop();
                    ui.close();
                }
                ui.separator();
                if ui.button("Mover sketch .ino para pasta própria").clicked() {
                    self.fix_sketch();
                    ui.close();
                }
                if ui.checkbox(&mut self.settings.fpga_flash, "FPGA: gravar na flash (senão, só SRAM)").changed() {
                    self.settings.save();
                }
            });
            ui.menu_button("PIC", |ui| {
                if ui.add(egui::Button::new("Gravar .hex no PIC…").shortcut_text("Ctrl+U")).clicked() {
                    self.cmd_upload_hex();
                    ui.close();
                }
                if ui.button("Reiniciar PIC (sair do bootloader)").clicked() {
                    self.cmd_pic_reboot();
                    ui.close();
                }
                if ui.button("Verificar ferramentas").clicked() {
                    self.tools_open = true;
                    ui.close();
                }
            });
            ui.menu_button("Ferramentas", |ui| {
                if ui.add(egui::Button::new("Bibliotecas…").shortcut_text("Ctrl+Shift+I")).clicked() {
                    self.libs_open = true;
                    ui.close();
                }
                if ui.add(egui::Button::new("Monitor serial").shortcut_text("Ctrl+Shift+M")).clicked() {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Serial;
                    ui.close();
                }
                if ui.add(egui::Button::new("Plotter serial").shortcut_text("Ctrl+Shift+P")).clicked() {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Plotter;
                    ui.close();
                }
                if ui.add(egui::Button::new("Assistente de IA").shortcut_text("Ctrl+Alt+A")).clicked() {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Ai;
                    ui.close();
                }
                if ui.add(egui::Button::new("Cardputer (USB-C)").shortcut_text("Ctrl+Shift+K")).clicked() {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Cardputer;
                    ui.close();
                }
                if ui.button("Log da IDE").clicked() {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Log;
                    ui.close();
                }
                if ui.button("Gerar relatório de erro").clicked() {
                    self.make_report(ui.ctx());
                    ui.close();
                }
                if ui.button("Verificar ferramentas instaladas").clicked() {
                    self.tools_open = true;
                    ui.close();
                }
                ui.menu_button("Git (somente leitura)", |ui| {
                    for (k, l) in [("status", "Status"), ("log", "Histórico"), ("diff", "Diferenças")] {
                        if ui.button(l).clicked() {
                            self.cmd_git(k);
                            ui.close();
                        }
                    }
                });
            });
            ui.menu_button("Exibir", |ui| {
                ui.checkbox(&mut self.show_sidebar, "Painel lateral (Ctrl+B)");
                ui.checkbox(&mut self.show_bottom, "Painel inferior (Ctrl+J)");
                if ui.add(egui::Button::new("Tela cheia").shortcut_text("F11")).clicked() {
                    toggle_fullscreen(ui.ctx());
                    ui.close();
                }
                ui.horizontal(|ui| {
                    ui.label("Fonte do editor");
                    if ui.add(egui::Slider::new(&mut self.settings.font_size, 9.0..=28.0).step_by(1.0)).changed() {
                        for d in self.docs.iter_mut() {
                            d.hl = None;
                        }
                    }
                });
            });
            ui.menu_button("Ajuda", |ui| {
                if ui.button("Sobre a Alpha IDE").clicked() {
                    self.about_open = true;
                    ui.close();
                }
            });
        });
    }

    fn toolbar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            let busy = self.running.is_some();
            let b = |t: &str| egui::Button::new(RichText::new(t).size(15.0).color(TEXT_WHITE)).fill(ACCENT).min_size(egui::vec2(34.0, 28.0));
            if ui.add_enabled(!busy, b("✔")).on_hover_text("Verificar / compilar (Ctrl+R)").clicked() {
                self.cmd_verify();
            }
            if ui.add_enabled(!busy, b("➜")).on_hover_text("Executar / gravar (Ctrl+E)").clicked() {
                self.cmd_run();
            }
            if ui.add_enabled(busy || self.hid_wait_until.is_some(), b("■")).on_hover_text("Parar").clicked() {
                self.cmd_stop();
            }
            ui.separator();
            if ui.button("Novo").on_hover_text("Novo projeto (Ctrl+N)").clicked() {
                self.open_wizard();
            }
            if ui.button("Abrir").on_hover_text("Abrir arquivo (Ctrl+O)").clicked() {
                self.open_dialog();
            }
            if ui.button("Salvar").on_hover_text("Salvar (Ctrl+S)").clicked() {
                let i = self.active;
                self.save_doc(i);
            }
            ui.separator();
            // Placa
            let cur = self.settings.board_id.clone();
            egui::ComboBox::from_id_salt("board_combo")
                .selected_text(format!("{}  ·  {}", boards::board(&cur).name, boards::board(&cur).chip))
                .width(230.0)
                .show_ui(ui, |ui| {
                    for bd in boards::BOARDS {
                        if ui.selectable_label(cur == bd.id, format!("{}  ({})", bd.name, bd.chip)).clicked() {
                            self.settings.board_id = bd.id.to_string();
                        }
                    }
                });
            // Porta
            let ports = self.det.ports.clone();
            let label = self.port.clone().unwrap_or_else(|| "sem porta".into());
            egui::ComboBox::from_id_salt("port_combo").selected_text(label).width(130.0).show_ui(ui, |ui| {
                if ports.is_empty() {
                    ui.label(RichText::new("Nenhuma porta serial").color(TEXT_DIM));
                }
                for p in ports {
                    let txt = format!("{}  {}", p.name, p.desc);
                    if ui.selectable_label(self.port.as_deref() == Some(&p.name), txt).clicked() {
                        self.port = Some(p.name.clone());
                    }
                }
            });
            if busy {
                ui.add(egui::Spinner::new());
                if let Some(r) = &self.running {
                    ui.label(RichText::new(&r.tag).color(TEXT_DIM));
                }
            }
            if let Some((d, t)) = self.progress {
                ui.add(egui::ProgressBar::new(if t > 0 { d as f32 / t as f32 } else { 0.0 }).desired_width(160.0).text(format!("{d}/{t} blocos")));
            }
        });
    }

    fn status_bar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            let b = self.board();
            ui.label(RichText::new(format!("{} · {}", b.name, b.chip)).color(TEXT_WHITE).small());
            if let Some(d) = self.active_doc() {
                let lang = match d.syntax {
                    Syntax::Python => "Python",
                    Syntax::C => "C",
                    Syntax::Verilog => "Verilog",
                    Syntax::Plain => "Texto",
                };
                ui.label(RichText::new(lang).color(TEXT_DIM).small());
                let (l, c) = edit::line_col(&d.text, d.cursor.1);
                ui.label(RichText::new(format!("Ln {l}, Col {c}")).color(TEXT_DIM).small());
            }
            ui.separator();
            if let Some(bi) = &self.hid_info {
                ui.label(RichText::new(format!("● PIC no bootloader HID (BootStart 0x{:04X})", bi.boot_start)).color(TERM_OK).small());
            } else if self.det.hid.is_some() {
                ui.label(RichText::new("● Bootloader HID detectado").color(TERM_INFO).small());
            } else if let Some(d) = &self.det.msd_drive {
                ui.label(RichText::new(format!("● Bootloader MSD em {d}")).color(TERM_INFO).small());
            }
            if self.hid_wait_until.is_some() {
                ui.label(RichText::new("Aguardando o bootloader… resete o PIC").color(TERM_WARN).small());
            }
            if let Some(s) = &self.serial {
                ui.label(RichText::new(format!("Serial {} @ {}", s.port, s.baud)).color(TERM_OK).small());
            }
            ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new(format!("{} porta(s)", self.det.ports.len())).color(TEXT_MUTED).small());
            });
        });
    }

    // ───────────── Painel lateral ─────────────

    fn sidebar(&mut self, ui: &mut egui::Ui) {
        ui.label(RichText::new("PROJETO").color(TEXT_DIM).small().strong());
        let dir = self.settings.project_dir.clone();
        let mut open: Option<PathBuf> = None;
        egui::ScrollArea::vertical().id_salt("side_scroll").auto_shrink([false, false]).show(ui, |ui| {
            if let Some(dir) = &dir {
                ui.label(RichText::new(dir.file_name().unwrap_or_default().to_string_lossy()).color(TEXT_WHITE).strong());
                let refresh = match &self.tree_cache {
                    Some((d, t, _)) => d != dir || t.elapsed() > Duration::from_secs(3),
                    None => true,
                };
                if refresh {
                    self.tree_cache = Some((dir.clone(), Instant::now(), build_tree(dir)));
                }
                let entries = self.tree_cache.as_ref().map(|c| c.2.clone()).unwrap_or_default();
                let active = self.active_doc().and_then(|d| d.path.clone());
                for e in entries {
                    let name = e.path.file_name().unwrap_or_default().to_string_lossy().to_string();
                    let indent = "    ".repeat(e.depth);
                    if e.is_dir {
                        ui.label(RichText::new(format!("{indent}▸ {name}")).color(TEXT_DIM));
                    } else {
                        let is_active = active.as_ref() == Some(&e.path);
                        let r = ui.selectable_label(is_active, format!("{indent}  {name}"));
                        if r.clicked() {
                            open = Some(e.path.clone());
                        }
                    }
                }
            } else {
                ui.label(RichText::new("Nenhum projeto aberto.").color(TEXT_DIM));
            }
            ui.add_space(10.0);
            ui.label(RichText::new("SKETCHBOOK").color(TEXT_DIM).small().strong());
            let root = paths::projects_root();
            let mut projs: Vec<PathBuf> = std::fs::read_dir(&root)
                .map(|rd| rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()).collect())
                .unwrap_or_default();
            projs.sort();
            for p in projs {
                let name = p.file_name().unwrap_or_default().to_string_lossy().to_string();
                let board = project::read_meta(&p).map(|m| boards::board(&m.placa).name).unwrap_or("");
                let r = ui.selectable_label(dir.as_ref() == Some(&p), format!("📁 {name}")).on_hover_text(board);
                if r.clicked() {
                    if let Some(m) = project::read_meta(&p) {
                        if !m.placa.is_empty() {
                            self.settings.board_id = m.placa;
                        }
                    }
                    self.settings.project_dir = Some(p.clone());
                    self.tree_cache = None;
                }
            }
            if ui.small_button("+ Novo projeto").clicked() {
                self.open_wizard();
            }
        });
        if let Some(p) = open {
            self.open_path(&p);
        }
    }

    // ───────────── Área central ─────────────

    fn central(&mut self, ui: &mut egui::Ui) {
        // Abas
        egui::Frame::new().fill(BG_TABBAR).inner_margin(egui::Margin::symmetric(4, 2)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            egui::ScrollArea::horizontal().id_salt("tabs").show(ui, |ui| {
                ui.horizontal(|ui| {
                    let mut close = None;
                    let mut select = None;
                    for (i, d) in self.docs.iter().enumerate() {
                        let active = i == self.active;
                        let title = format!("{}{}", d.title(), if d.dirty() { " •" } else { "" });
                        let fill = if active { BG_EDITOR } else { BG_TABBAR };
                        egui::Frame::new().fill(fill).inner_margin(egui::Margin::symmetric(8, 3)).show(ui, |ui| {
                            ui.horizontal(|ui| {
                                let col = if active { TEXT_WHITE } else { TEXT_DIM };
                                let r = ui.add(egui::Label::new(RichText::new(title).color(col)).sense(egui::Sense::click()));
                                if r.clicked() {
                                    select = Some(i);
                                }
                                if r.middle_clicked() {
                                    close = Some(i);
                                }
                                if ui.add(egui::Button::new(RichText::new("×").color(TEXT_DIM)).frame(false)).clicked() {
                                    close = Some(i);
                                }
                            });
                        });
                        if active {
                            let r = ui.min_rect();
                            let _ = r;
                        }
                    }
                    if let Some(i) = select {
                        self.active = i;
                        self.completion = None;
                    }
                    if let Some(i) = close {
                        self.close_tab(i, false);
                    }
                });
            });
        });
        if self.find_open {
            self.find_bar(ui);
        }
        if self.docs.is_empty() {
            self.welcome(ui);
            return;
        }
        self.editor(ui);
    }

    fn welcome(&mut self, ui: &mut egui::Ui) {
        ui.vertical_centered(|ui| {
            ui.add_space(60.0);
            ui.label(RichText::new("α").size(64.0).color(ACCENT));
            ui.label(RichText::new("Alpha IDE").size(28.0).color(TEXT_WHITE));
            ui.label(RichText::new("PIC18F4550 · Raspberry Pi Pico · ESP32 · Arduino UNO R4 · Tang Nano 9K").color(TEXT_DIM));
            ui.add_space(20.0);
            if ui.add(egui::Button::new(RichText::new("Novo projeto  (Ctrl+N)").color(TEXT_WHITE)).fill(ACCENT)).clicked() {
                self.open_wizard();
            }
            if ui.button("Abrir arquivo  (Ctrl+O)").clicked() {
                self.open_dialog();
            }
            if ui.button("Abrir pasta de projeto").clicked() {
                self.open_folder_dialog();
            }
            ui.add_space(20.0);
            if !self.settings.recents.is_empty() {
                ui.label(RichText::new("Recentes").color(TEXT_DIM));
                for r in self.settings.recents.clone().into_iter().take(8) {
                    if ui.link(r.display().to_string()).clicked() {
                        self.open_path(&r);
                    }
                }
            }
        });
    }

    fn find_bar(&mut self, ui: &mut egui::Ui) {
        egui::Frame::new().fill(BG_TOOLBAR).inner_margin(egui::Margin::symmetric(8, 4)).show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label("Localizar");
                let r = ui.add(TextEdit::singleline(&mut self.find_text).desired_width(200.0));
                if self.find_focus {
                    r.request_focus();
                    self.find_focus = false;
                }
                if r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)) {
                    let back = ui.input(|i| i.modifiers.shift);
                    self.find_next(!back);
                    r.request_focus();
                }
                if ui.button("▲").on_hover_text("Anterior (Shift+Enter)").clicked() {
                    self.find_next(false);
                }
                if ui.button("▼").on_hover_text("Próximo (Enter / F3)").clicked() {
                    self.find_next(true);
                }
                ui.checkbox(&mut self.find_case, "Aa");
                if let Some(d) = self.active_doc() {
                    let n = edit::find_all(&d.text, &self.find_text, self.find_case).len();
                    ui.label(RichText::new(format!("{n} resultado(s)")).color(TEXT_DIM));
                }
                ui.separator();
                ui.label("Substituir");
                ui.add(TextEdit::singleline(&mut self.replace_text).desired_width(160.0));
                if ui.button("Substituir").clicked() {
                    self.replace_one();
                }
                if ui.button("Todos").clicked() {
                    self.replace_all();
                }
                if ui.button("×").clicked() || ui.input(|i| i.key_pressed(Key::Escape)) {
                    self.find_open = false;
                }
            });
        });
    }

    /// Teclas especiais do editor, tratadas antes do TextEdit as ver.
    fn editor_keys(&mut self, ctx: &egui::Context, idx: usize) {
        let id = self.docs[idx].editor_id();
        if !ctx.memory(|m| m.has_focus(id)) {
            return;
        }
        let Some(mut state) = TextEdit::load_state(ctx, id) else { return };
        let Some(range) = state.cursor.char_range() else { return };
        let [a, b] = range.sorted_cursors();
        let (start, end) = (a.index.0, b.index.0);
        let mut new_sel: Option<(usize, usize)> = None;

        // Popup de completions aberto: navegação
        if let Some(comp) = &mut self.completion {
            let n = comp.items.len();
            let up = ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::ArrowUp));
            let down = ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::ArrowDown));
            if up && n > 0 {
                comp.sel = (comp.sel + n - 1) % n;
            }
            if down && n > 0 {
                comp.sel = (comp.sel + 1) % n;
            }
            let accept = ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Enter) || i.consume_key(Modifiers::NONE, Key::Tab));
            let esc = ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Escape));
            if accept && n > 0 {
                let (txt, _) = comp.items[comp.sel].clone();
                let ws = comp.word_start;
                let d = &mut self.docs[idx];
                let (bs, be) = (edit::byte_of(&d.text, ws), edit::byte_of(&d.text, end));
                if let Some(sn) = snippets::find(&txt) {
                    let c = edit::expand_snippet(&mut d.text, ws, end, sn.body);
                    new_sel = Some((c, c));
                } else {
                    d.text.replace_range(bs..be, &txt);
                    let c = ws + txt.chars().count();
                    new_sel = Some((c, c));
                }
                self.completion = None;
            } else if esc || accept {
                self.completion = None;
            }
        }
        let d = &mut self.docs[idx];
        if new_sel.is_none() {
            let cmd = Modifiers::COMMAND;
            if ctx.input_mut(|i| i.consume_key(cmd, Key::Space)) {
                let (ws, word) = edit::word_before(&d.text, end);
                let items = completions_for(&d.text, d.syntax, &word);
                if !items.is_empty() {
                    self.completion = Some(Completion { word_start: ws, items, sel: 0 });
                }
            } else if ctx.input_mut(|i| i.consume_key(cmd, Key::D)) {
                let c = edit::duplicate_line(&mut d.text, start, end);
                new_sel = Some((c, c));
            } else if ctx.input_mut(|i| i.consume_key(cmd, Key::Slash)) {
                let mark = if d.syntax == Syntax::Python { "#" } else { "//" };
                new_sel = Some(edit::toggle_comment(&mut d.text, start, end, mark));
            } else if ctx.input_mut(|i| i.consume_key(Modifiers::SHIFT, Key::Tab)) {
                new_sel = Some(edit::indent_lines(&mut d.text, start, end, true));
            } else if ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Tab)) {
                let multi = {
                    let (bs, be) = (edit::byte_of(&d.text, start), edit::byte_of(&d.text, end));
                    d.text[bs..be].contains('\n')
                };
                if multi {
                    new_sel = Some(edit::indent_lines(&mut d.text, start, end, false));
                } else {
                    let (ws, word) = edit::word_before(&d.text, end);
                    if let Some(sn) = (start == end).then(|| snippets::find(&word)).flatten() {
                        let c = edit::expand_snippet(&mut d.text, ws, end, sn.body);
                        new_sel = Some((c, c));
                    } else {
                        let (bs, be) = (edit::byte_of(&d.text, start), edit::byte_of(&d.text, end));
                        d.text.replace_range(bs..be, edit::INDENT);
                        let c = start + edit::INDENT.len();
                        new_sel = Some((c, c));
                    }
                }
            } else if ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Enter)) {
                let c = edit::newline(&mut d.text, start, end);
                new_sel = Some((c, c));
            } else if start == end && ctx.input(|i| i.key_pressed(Key::Backspace) && i.modifiers.is_none()) {
                if let Some(c) = edit::backspace_pair(&mut d.text, start) {
                    ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Backspace));
                    new_sel = Some((c, c));
                }
            } else {
                // Pares automáticos: intercepta o texto digitado
                let typed: Option<String> = ctx.input(|i| {
                    i.events.iter().find_map(|e| match e {
                        egui::Event::Text(t) if t.chars().count() == 1 && "([{\"')]}".contains(t.as_str()) => Some(t.clone()),
                        _ => None,
                    })
                });
                if let Some(t) = typed {
                    let c = t.chars().next().unwrap();
                    if let edit::Typed::Handled(nc) = edit::type_char(&mut d.text, start, end, c) {
                        ctx.input_mut(|i| i.events.retain(|e| !matches!(e, egui::Event::Text(x) if x == &t)));
                        new_sel = Some((nc, nc));
                    }
                }
            }
        }
        if let Some((s, e)) = new_sel {
            state.cursor.set_char_range(Some(CCursorRange::two(CCursor::new(s), CCursor::new(e))));
            TextEdit::store_state(ctx, id, state);
            self.docs[idx].error_line = None;
        }
    }

    fn editor(&mut self, ui: &mut egui::Ui) {
        let idx = self.active.min(self.docs.len() - 1);
        self.active = idx;
        let ctx = ui.ctx().clone();
        self.editor_keys(&ctx, idx);

        let font = FontId::monospace(self.settings.font_size);
        let row_h = ui.fonts_mut(|f| f.row_height(&font));
        let d = &mut self.docs[idx];
        let id = d.editor_id();

        // Seleção/linha pedida de fora (busca, ir para linha, erro)
        if let Some(line) = d.goto_line.take() {
            let c = edit::line_to_char(&d.text, line);
            d.set_sel = Some((c, c));
        }
        if let Some((s, e)) = d.set_sel.take() {
            let mut st = TextEdit::load_state(&ctx, id).unwrap_or_default();
            st.cursor.set_char_range(Some(CCursorRange::two(CCursor::new(s), CCursor::new(e))));
            TextEdit::store_state(&ctx, id, st);
            ctx.memory_mut(|m| m.request_focus(id));
        }

        let syntax = d.syntax;
        let mut hl = d.hl.take();
        let fsize = self.settings.font_size;
        let mut layouter = |ui: &egui::Ui, buf: &dyn egui::TextBuffer, _wrap: f32| {
            let text = buf.as_str();
            let h = hash_str(text);
            let job = match &hl {
                Some((hh, fs, job)) if *hh == h && *fs == fsize => job.clone(),
                _ => {
                    let mut job = highlight::layout(text, syntax, font.clone());
                    job.wrap.max_width = f32::INFINITY;
                    hl = Some((h, fsize, job.clone()));
                    job
                }
            };
            ui.fonts_mut(|f| f.layout_job(job))
        };

        let lines = d.text.matches('\n').count() + 1;
        let digits = lines.to_string().len().max(3);
        let err_line = d.error_line;
        let mut out_cursor = None;
        let mut galley_info = None;
        egui::ScrollArea::both().id_salt(("editor_scroll", d.uid)).auto_shrink([false, false]).show(ui, |ui| {
            ui.horizontal_top(|ui| {
                // Números de linha
                let mut nums = String::with_capacity(lines * (digits + 1));
                for n in 1..=lines {
                    nums.push_str(&format!("{n:>digits$}\n"));
                }
                let mut job = LayoutJob::default();
                job.append(&nums, 0.0, egui::TextFormat { font_id: font.clone(), color: TEXT_MUTED, ..Default::default() });
                let (rect, _) = ui.allocate_exact_size(egui::vec2((digits as f32 + 1.5) * row_h * 0.6, lines as f32 * row_h + 4.0), egui::Sense::hover());
                let galley = ui.fonts_mut(|f| f.layout_job(job));
                ui.painter().galley(rect.min + egui::vec2(4.0, 2.0), galley, TEXT_MUTED);
                if let Some(l) = err_line {
                    let y = rect.min.y + 2.0 + (l.saturating_sub(1)) as f32 * row_h;
                    ui.painter().rect_filled(egui::Rect::from_min_size(egui::pos2(rect.min.x, y), egui::vec2(3.0, row_h)), 0.0, TERM_ERR);
                }
                let output = TextEdit::multiline(&mut d.text)
                    .id(id)
                    .font(font.clone())
                    .code_editor()
                    .lock_focus(true)
                    .frame(egui::Frame::NONE)
                    .desired_width(f32::INFINITY)
                    .desired_rows(40)
                    .layouter(&mut layouter)
                    .show(ui);
                if let Some(l) = err_line {
                    let y = output.galley_pos.y + (l.saturating_sub(1)) as f32 * row_h;
                    let r = egui::Rect::from_min_size(egui::pos2(output.galley_pos.x, y), egui::vec2(output.response.rect.width(), row_h));
                    ui.painter().rect_filled(r, 0.0, Color32::from_rgba_unmultiplied(255, 60, 60, 28));
                }
                if let Some(cr) = output.cursor_range {
                    let [a, b] = cr.sorted_cursors();
                    out_cursor = Some((a.index.0, b.index.0, cr.primary));
                    let pos = output.galley.pos_from_cursor(cr.primary);
                    galley_info = Some(output.galley_pos + pos.left_bottom().to_vec2());
                }
            });
        });
        d.hl = hl;
        if let Some((a, b, _)) = out_cursor {
            d.cursor = (a, b);
        }
        // Popup de completions
        if let (Some(comp), Some(pos)) = (&self.completion, galley_info) {
            let mut clicked = None;
            egui::Area::new(egui::Id::unique("completion_popup")).fixed_pos(pos).order(egui::Order::Foreground).show(&ctx, |ui| {
                egui::Frame::popup(ui.style()).fill(BG_MODAL).show(ui, |ui| {
                    ui.set_max_width(420.0);
                    for (i, (t, desc)) in comp.items.iter().enumerate().take(12) {
                        let r = ui.selectable_label(i == comp.sel, RichText::new(format!("{t}   {desc}")).monospace().size(12.0));
                        if r.clicked() {
                            clicked = Some(i);
                        }
                    }
                });
            });
            if let Some(i) = clicked {
                if let Some(c) = &mut self.completion {
                    c.sel = i;
                }
            }
        }
        if self.completion.is_some() && !ctx.memory(|m| m.has_focus(id)) {
            self.completion = None;
        }
    }

    // ───────────── Painel inferior ─────────────

    fn bottom_panel(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            let tabs = [
                (BottomTab::Terminal, "Terminal".to_string()),
                (BottomTab::Errors, format!("Erros ({})", self.errors.len())),
                (BottomTab::Serial, "Monitor serial".to_string()),
                (BottomTab::Plotter, "Plotter".to_string()),
                (BottomTab::Ai, "Assistente IA".to_string()),
                (BottomTab::Cardputer, "Cardputer".to_string()),
                (BottomTab::Log, "Log".to_string()),
            ];
            for (t, label) in tabs {
                let sel = self.bottom_tab == t;
                let txt = RichText::new(label).color(if sel { TEXT_WHITE } else { TEXT_DIM });
                if ui.selectable_label(sel, txt).clicked() {
                    self.bottom_tab = t;
                }
            }
            ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                if ui.small_button("Limpar").clicked() {
                    match self.bottom_tab {
                        BottomTab::Terminal => self.terminal.clear(),
                        BottomTab::Errors => self.errors.clear(),
                        BottomTab::Serial => self.serial_lines.clear(),
                        BottomTab::Plotter => self.plotter.clear(),
                        BottomTab::Ai => self.ai_history.clear(),
                        BottomTab::Cardputer => self.cp.log.clear(),
                        BottomTab::Log => self.log_entries.clear(),
                    }
                }
            });
        });
        ui.separator();
        match self.bottom_tab {
            BottomTab::Terminal => {
                let lines = std::mem::take(&mut self.terminal);
                let mut jump = None;
                log_view(ui, "term", &lines, &mut jump);
                self.terminal = lines;
                if let Some(t) = jump {
                    self.jump_to_error(&t);
                }
            }
            BottomTab::Errors => {
                if self.errors.is_empty() {
                    ui.label(RichText::new("Sem erros.").color(TEXT_DIM));
                }
                let lines = std::mem::take(&mut self.errors);
                let mut jump = None;
                log_view(ui, "errs", &lines, &mut jump);
                self.errors = lines;
                if let Some(t) = jump {
                    self.jump_to_error(&t);
                }
            }
            BottomTab::Serial => self.serial_tab(ui),
            BottomTab::Plotter => self.plotter_tab(ui),
            BottomTab::Ai => self.ai_tab(ui),
            BottomTab::Cardputer => self.cardputer_tab(ui),
            BottomTab::Log => self.log_tab(ui),
        }
    }

    fn serial_tab(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            let connected = self.serial.is_some();
            ui.label("Porta");
            ui.label(RichText::new(self.port.clone().unwrap_or_else(|| "—".into())).color(TEXT_WHITE));
            egui::ComboBox::from_id_salt("baud").selected_text(format!("{} baud", self.settings.serial_baud)).show_ui(ui, |ui| {
                for b in BAUDS {
                    ui.selectable_value(&mut self.settings.serial_baud, b, b.to_string());
                }
            });
            if connected {
                if ui.button("Desconectar").clicked() {
                    self.serial = None;
                    self.serial_lines.push("[desconectado]".into());
                }
            } else if ui.add(egui::Button::new(RichText::new("Conectar").color(TEXT_WHITE)).fill(ACCENT)).clicked() {
                match &self.port {
                    Some(p) => match SerialConn::open(p, self.settings.serial_baud) {
                        Ok(s) => {
                            self.serial_lines.push(format!("[conectado a {p} @ {}]", self.settings.serial_baud));
                            self.serial = Some(s);
                        }
                        Err(e) => self.serial_lines.push(format!("[erro] {e}")),
                    },
                    None => self.serial_lines.push("[escolha uma porta na barra de ferramentas]".into()),
                }
            }
            ui.checkbox(&mut self.serial_autoscroll, "Rolagem automática");
            ui.checkbox(&mut self.serial_timestamps, "Hora");
        });
        let input_h = 28.0;
        egui::ScrollArea::vertical()
            .id_salt("serial_scroll")
            .auto_shrink([false, false])
            .max_height((ui.available_height() - input_h).max(40.0))
            .stick_to_bottom(self.serial_autoscroll)
            .show_rows(ui, 16.0, self.serial_lines.len(), |ui, range| {
                for l in &self.serial_lines[range] {
                    ui.label(RichText::new(l).monospace().color(TEXT_MAIN));
                }
            });
        ui.horizontal(|ui| {
            let r = ui.add(TextEdit::singleline(&mut self.serial_input).hint_text("Mensagem (Enter envia)").desired_width(ui.available_width() - 260.0));
            let enter = r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter));
            egui::ComboBox::from_id_salt("ending").selected_text(self.serial_ending.label()).show_ui(ui, |ui| {
                for e in LineEnding::ALL {
                    ui.selectable_value(&mut self.serial_ending, e, e.label());
                }
            });
            if (ui.button("Enviar").clicked() || enter) && !self.serial_input.is_empty() {
                if let Some(s) = &self.serial {
                    let mut data = self.serial_input.clone().into_bytes();
                    data.extend_from_slice(self.serial_ending.bytes());
                    s.send(&data);
                    self.serial_lines.push(format!("» {}", self.serial_input));
                    self.serial_input.clear();
                } else {
                    self.serial_lines.push("[não conectado]".into());
                }
                r.request_focus();
            }
        });
    }

    // ───────────── Log da IDE, avisos e relatório ─────────────

    fn report_context(&self) -> String {
        let doc = self.docs.get(self.active).and_then(|d| d.path.as_ref()).map(|p| p.display().to_string());
        let ports: Vec<String> = self.det.ports.iter().map(|p| format!("{} ({})", p.name, p.desc)).collect();
        format!(
            "Placa: {}\nPorta: {}\nPortas vistas: {}\nCardputer: porta {}, arquivo {}\nArquivo aberto: {}\nTarefa em andamento: {}\nMonitor serial: {}",
            self.settings.board_id,
            self.port.as_deref().unwrap_or("nenhuma"),
            if ports.is_empty() { "nenhuma".into() } else { ports.join(", ") },
            self.cp.port.as_deref().unwrap_or("nenhuma"),
            if self.cp.file.is_empty() { "nenhum" } else { &self.cp.file },
            doc.unwrap_or_else(|| "nenhum".into()),
            self.running.as_ref().map(|r| r.tag.as_str()).unwrap_or("nenhuma"),
            self.serial.as_ref().map(|s| s.port.as_str()).unwrap_or("fechado"),
        )
    }

    fn make_report(&mut self, ctx: &egui::Context) {
        match logging::make_report(&self.report_context()) {
            Ok(p) => {
                if let Ok(t) = std::fs::read_to_string(&p) {
                    ctx.copy_text(t);
                }
                self.log(
                    format!("Relatório salvo em {} e copiado. Anexe o arquivo (ou cole o texto) na conversa.", p.display()),
                    Kind::Ok,
                );
            }
            Err(e) => self.log(format!("Não consegui salvar o relatório: {e}"), Kind::Err),
        }
    }

    fn log_tab(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.label("Mostrar:");
            let levels = [
                (log::Level::Error, "Só erros"),
                (log::Level::Warn, "Erros e avisos"),
                (log::Level::Info, "Normal"),
                (log::Level::Debug, "Tudo (depuração)"),
            ];
            let cur = levels.iter().find(|l| l.0 == self.log_level).map(|l| l.1).unwrap_or("Normal");
            egui::ComboBox::from_id_salt("log_level").selected_text(cur).show_ui(ui, |ui| {
                for (l, name) in levels {
                    ui.selectable_value(&mut self.log_level, l, name);
                }
            });
            ui.add(TextEdit::singleline(&mut self.log_filter).desired_width(200.0).hint_text("filtrar..."));
            if ui.button("Abrir pasta dos logs").clicked() {
                logging::open_folder(&logging::log_dir());
            }
            if ui.button("Copiar o que está visível").clicked() {
                let txt = self.visible_log().iter().map(|e| e.line()).collect::<Vec<_>>().join("\n");
                ui.ctx().copy_text(txt);
            }
            if ui.add(egui::Button::new(RichText::new("Gerar relatório").color(TEXT_WHITE)).fill(ACCENT)).clicked() {
                let ctx = ui.ctx().clone();
                self.make_report(&ctx);
            }
            ui.label(RichText::new(logging::today_file().display().to_string()).color(TEXT_DIM).size(11.0));
        });
        ui.separator();
        let rows = self.visible_log();
        egui::ScrollArea::both().id_salt("ide_log").auto_shrink([false, false]).stick_to_bottom(true).show_rows(
            ui,
            16.0,
            rows.len(),
            |ui, range| {
                for e in &rows[range] {
                    let t = format!("{} {:<5} {}", &e.time[11..], e.level, e.msg);
                    ui.add(egui::Label::new(RichText::new(t).monospace().size(12.0).color(level_color(e.level))).extend())
                        .on_hover_text(&e.target);
                }
            },
        );
    }

    fn visible_log(&self) -> Vec<logging::Entry> {
        let f = self.log_filter.to_lowercase();
        self.log_entries
            .iter()
            .filter(|e| e.level <= self.log_level)
            .filter(|e| f.is_empty() || e.msg.to_lowercase().contains(&f) || e.target.contains(&f))
            .cloned()
            .collect()
    }

    /// Erros como avisos no canto da tela, com atalho para o log.
    fn toasts_ui(&mut self, ctx: &egui::Context) {
        let mut close = None;
        let mut open_log = false;
        for (i, (e, _)) in self.toasts.iter().enumerate().rev() {
            let n = self.toasts.len() - 1 - i;
            egui::Area::new(egui::Id::unique(("toast", e.seq)))
                .anchor(egui::Align2::RIGHT_BOTTOM, [-16.0, -40.0 - n as f32 * 86.0])
                .order(egui::Order::Foreground)
                .show(ctx, |ui| {
                    egui::Frame::new()
                        .fill(BG_TOPBAR)
                        .stroke(egui::Stroke::new(1.0, TERM_ERR))
                        .corner_radius(6.0)
                        .inner_margin(egui::Margin::same(10))
                        .show(ui, |ui| {
                            ui.set_max_width(380.0);
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Erro").strong().color(TERM_ERR));
                                ui.label(RichText::new(&e.time[11..19]).color(TEXT_DIM).size(11.0));
                                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                    if ui.small_button("×").clicked() {
                                        close = Some(i);
                                    }
                                    if ui.small_button("Ver log").clicked() {
                                        open_log = true;
                                        close = Some(i);
                                    }
                                });
                            });
                            let msg: String = e.msg.chars().take(220).collect();
                            ui.label(RichText::new(msg).color(TEXT_MAIN));
                        });
                });
        }
        if let Some(i) = close {
            self.toasts.remove(i);
        }
        if open_log {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Log;
            self.log_level = log::Level::Warn;
        }
    }

    /// Aviso, na abertura, de que a IDE fechou com erro da última vez.
    fn crash_window(&mut self, ctx: &egui::Context) {
        let Some(path) = self.crash_notice.clone() else { return };
        let mut open = true;
        let mut done = false;
        egui::Window::new("A IDE fechou com erro da última vez")
            .min_width(460.0)
            .collapsible(false)
            .resizable(false)
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .open(&mut open)
            .show(ctx, |ui| {
                ui.label("Um relatório com o erro e o log daquele momento foi salvo em:");
                ui.label(RichText::new(path.display().to_string()).monospace().color(TEXT_DIM));
                ui.label("Para eu corrigir, anexe esse arquivo na conversa ou cole o texto copiado.");
                ui.horizontal(|ui| {
                    if ui.add(egui::Button::new(RichText::new("Copiar relatório").color(TEXT_WHITE)).fill(ACCENT)).clicked() {
                        if let Ok(t) = std::fs::read_to_string(&path) {
                            ui.ctx().copy_text(t);
                        }
                    }
                    if ui.button("Abrir pasta").clicked() {
                        logging::open_folder(&logging::log_dir());
                    }
                    if ui.button("Fechar").clicked() {
                        done = true;
                    }
                });
            });
        if !open || done {
            self.crash_notice = None;
        }
    }

    // ───────────── Cardputer (USB-C) ─────────────

    fn cp_log(&mut self, text: impl Into<String>, kind: Kind) {
        let text = text.into();
        self.log(format!("[Cardputer] {text}"), kind);
        self.cp.log.push(Line::new(text, kind));
        if self.cp.log.len() > MAX_TERMINAL_LINES {
            let n = self.cp.log.len() - MAX_TERMINAL_LINES;
            self.cp.log.drain(..n);
        }
    }

    fn cp_scan(&mut self) {
        self.cp.ports = cardputer::list_ports();
        self.cp.last_scan = Some(Instant::now());
        let still_there = self.cp.port.as_ref().is_some_and(|p| self.cp.ports.iter().any(|q| &q.name == p));
        if !still_there {
            self.cp.port = self.cp.ports.iter().find(|p| p.esp).or(self.cp.ports.first()).map(|p| p.name.clone());
        }
    }

    fn cp_busy(&self) -> bool {
        self.cp.rx.is_some() || self.running.is_some()
    }

    fn cp_start(&mut self, job: cardputer::Job) {
        if self.cp_busy() {
            self.cp_log("Já há uma tarefa em andamento. Aguarde.", Kind::Warn);
            return;
        }
        self.cp_scan();
        let Some(port) = self.cp.port.clone() else {
            self.cp_log("Nenhuma porta encontrada. Ligue o Cardputer pelo USB-C (cabo de dados).", Kind::Err);
            return;
        };
        if self.serial.as_ref().is_some_and(|s| s.port == port) {
            self.serial = None;
            self.cp_log(format!("Monitor serial desconectado para liberar {port}."), Kind::Muted);
        }
        self.show_bottom = true;
        self.bottom_tab = BottomTab::Cardputer;
        self.cp.progress = None;
        self.cp.rx = Some(cardputer::spawn(port, job, self.cp.fast));
    }

    fn on_cardputer_event(&mut self, e: cardputer::Event) {
        match e {
            cardputer::Event::Log(t) => self.cp_log(t, Kind::Normal),
            cardputer::Event::Warn(t) => self.cp_log(format!("Aviso: {t}"), Kind::Warn),
            cardputer::Event::Progress(stage, cur, total) => self.cp.progress = Some((stage, cur, total)),
            cardputer::Event::Done(r) => {
                self.cp.rx = None;
                self.cp.progress = None;
                match r {
                    Ok(m) => self.cp_log(m, Kind::Ok),
                    Err(m) => self.cp_log(m, Kind::Err),
                }
            }
        }
    }

    fn cp_open_serial_log(&mut self) {
        let Some(port) = self.cp.port.clone() else {
            self.cp_log("Nenhuma porta do Cardputer encontrada.", Kind::Err);
            return;
        };
        self.serial = None;
        self.port = Some(port.clone());
        self.settings.serial_baud = 115_200;
        match SerialConn::open(&port, 115_200) {
            Ok(s) => {
                self.serial_lines.push(format!("[log do Cardputer em {port} @ 115200]"));
                self.serial = Some(s);
                self.show_bottom = true;
                self.bottom_tab = BottomTab::Serial;
            }
            Err(e) => self.cp_log(format!("Não abri {port}: {e}"), Kind::Err),
        }
    }

    fn cp_sketch_dir(&self) -> Option<PathBuf> {
        let p = PathBuf::from(self.cp.sketch.trim());
        p.join("AlphaLauncher.ino").is_file().then_some(p)
    }

    fn cp_arduino_steps(&mut self) -> Option<PathBuf> {
        match tools::arduino_cli(&self.settings.arduino_cli_path) {
            Some(c) => Some(c),
            None => {
                self.cp_log("arduino-cli não encontrado. Instale-o ou indique o caminho em Preferências.", Kind::Err);
                None
            }
        }
    }

    fn cp_install_deps(&mut self) {
        let Some(cli) = self.cp_arduino_steps() else { return };
        let cli = cli.display().to_string();
        let url = cardputer::ESP32_INDEX_URL.to_string();
        let s = |a: &[&str]| Step::new(cli.clone(), a.iter().map(|x| x.to_string()).collect()).timeout(1800);
        let steps = vec![
            s(&["core", "update-index", "--additional-urls", &url]),
            s(&["core", "install", "esp32:esp32", "--additional-urls", &url]),
            s(&["lib", "install", "M5Cardputer", "NimBLE-Arduino"]),
        ];
        self.cp_log("Instalando o núcleo ESP32 e as bibliotecas M5Cardputer e NimBLE-Arduino (veja o Terminal).", Kind::Info);
        self.start_steps(steps, "Dependências do Cardputer".into(), "Dependências instaladas.".into());
    }

    fn cp_build_launcher(&mut self) {
        let Some(dir) = self.cp_sketch_dir() else {
            self.cp_log("Escolha a pasta firmware/cardputer/AlphaLauncher do repositório.", Kind::Err);
            return;
        };
        let Some(cli) = self.cp_arduino_steps() else { return };
        let build = dir.join("build");
        let step = Step::new(
            cli.display().to_string(),
            vec![
                "compile".into(),
                "-b".into(),
                cardputer::FQBN.into(),
                "--output-dir".into(),
                build.display().to_string(),
                dir.display().to_string(),
            ],
        )
        .timeout(1800);
        self.cp_log("Compilando o Alpha Launcher (a saída aparece no Terminal)...", Kind::Info);
        self.start_steps(vec![step], "Compilar launcher".into(), "Launcher compilado.".into());
        self.after_done = Some(Box::new(move |app: &mut AlphaApp, ok| {
            app.bottom_tab = BottomTab::Cardputer;
            if !ok {
                app.cp_log("A compilação falhou; os erros estão no Terminal e na aba Erros.", Kind::Err);
                return;
            }
            match cardputer::find_built_bin(&build) {
                Some(bin) => {
                    app.cp.file = bin.display().to_string();
                    app.cp_log(format!("Gravando {}...", bin.display()), Kind::Info);
                    app.cp_start(cardputer::Job::Flash(bin));
                }
                None => app.cp_log("Compilou, mas não achei o .bin na pasta build.", Kind::Err),
            }
        }));
    }

    fn cardputer_tab(&mut self, ui: &mut egui::Ui) {
        let busy = self.cp_busy();
        if !busy && self.cp.last_scan.is_none_or(|t| t.elapsed() > Duration::from_secs(2)) {
            self.cp_scan();
        }
        ui.horizontal(|ui| {
            ui.label("Porta:");
            let sel = self
                .cp
                .port
                .as_ref()
                .map(|p| match self.cp.ports.iter().find(|q| &q.name == p) {
                    Some(q) if !q.label.is_empty() => format!("{} — {}", q.name, q.label),
                    _ => p.clone(),
                })
                .unwrap_or_else(|| "nenhuma".into());
            egui::ComboBox::from_id_salt("cp_port").width(300.0).selected_text(sel).show_ui(ui, |ui| {
                for q in &self.cp.ports {
                    let label = if q.label.is_empty() { q.name.clone() } else { format!("{} — {}", q.name, q.label) };
                    ui.selectable_value(&mut self.cp.port, Some(q.name.clone()), label);
                }
            });
            if ui.small_button("↻").on_hover_text("Procurar portas de novo").clicked() {
                self.cp_scan();
            }
            ui.checkbox(&mut self.cp.fast, "Rápido (921600 baud)");
            if !self.cp.ports.iter().any(|p| p.esp) {
                ui.label(
                    RichText::new("Cardputer não visto. Use um cabo de dados; se não aparecer, segure G0 e religue.")
                        .color(TEXT_DIM),
                );
            }
        });
        ui.horizontal(|ui| {
            ui.label("Arquivo .bin:");
            ui.add(TextEdit::singleline(&mut self.cp.file).desired_width(380.0).hint_text("firmware completo ou só o app"));
            if ui.button("Escolher…").clicked() {
                if let Some(f) = rfd::FileDialog::new().add_filter("Firmware ESP32", &["bin"]).pick_file() {
                    self.cp.file = f.display().to_string();
                }
            }
            let can = !busy && !self.cp.file.trim().is_empty();
            if ui
                .add_enabled(can, egui::Button::new(RichText::new("Gravar no Cardputer").color(TEXT_WHITE)).fill(ACCENT))
                .on_hover_text("Imagem completa grava no 0x0. Só o app vai para o espaço de app e o launcher o mostra em Apps.")
                .clicked()
            {
                let f = PathBuf::from(self.cp.file.trim());
                self.cp_start(cardputer::Job::Flash(f));
            }
        });
        ui.horizontal(|ui| {
            ui.label("Alpha Launcher:");
            ui.add(TextEdit::singleline(&mut self.cp.sketch).desired_width(300.0).hint_text("pasta firmware/cardputer/AlphaLauncher"));
            if ui.button("…").on_hover_text("Escolher a pasta do launcher").clicked() {
                if let Some(d) = rfd::FileDialog::new().pick_folder() {
                    self.cp.sketch = d.display().to_string();
                }
            }
            if ui.add_enabled(!busy, egui::Button::new("Instalar dependências")).on_hover_text("Núcleo ESP32 e bibliotecas M5Cardputer e NimBLE-Arduino, pelo arduino-cli").clicked() {
                self.cp_install_deps();
            }
            if ui.add_enabled(!busy, egui::Button::new("Compilar e gravar o launcher")).clicked() {
                self.cp_build_launcher();
            }
            if ui.add_enabled(!busy, egui::Button::new("Voltar ao launcher")).on_hover_text("Apaga só a escolha de partida; o app continua gravado").clicked() {
                self.cp_start(cardputer::Job::BackToLauncher);
            }
            if ui.add_enabled(!busy, egui::Button::new("Ler informações")).clicked() {
                self.cp_start(cardputer::Job::Info);
            }
            if ui
                .add_enabled(!busy, egui::Button::new("Ver log do Cardputer"))
                .on_hover_text("Abre o monitor serial a 115200: o launcher escreve o log ali (e em /alpha/logs no microSD)")
                .clicked()
            {
                self.cp_open_serial_log();
            }
        });
        if let Some((stage, cur, total)) = &self.cp.progress {
            let f = if *total > 0 { *cur as f32 / *total as f32 } else { 0.0 };
            ui.add(egui::ProgressBar::new(f).text(format!("{stage}: {} / {} KB", cur / 1024, total / 1024)).animate(true));
        } else if busy {
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label(RichText::new("Trabalhando...").color(TEXT_DIM));
            });
        }
        ui.separator();
        let lines = std::mem::take(&mut self.cp.log);
        let mut jump = None;
        log_view(ui, "cp_log", &lines, &mut jump);
        self.cp.log = lines;
    }

    fn plotter_tab(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.checkbox(&mut self.plotter.paused, "Pausar");
            ui.label(RichText::new("Formato: valor  ·  v1,v2  ·  nome:valor,outro:valor (pelo monitor serial)").color(TEXT_DIM).small());
        });
        let plot = egui_plot::Plot::new("plotter").legend(egui_plot::Legend::default()).allow_scroll(false);
        let series = &self.plotter.series;
        plot.show(ui, |p| {
            for (i, (name, vals)) in series.iter().enumerate() {
                let pts: Vec<[f64; 2]> = vals.iter().enumerate().map(|(x, y)| [x as f64, *y]).collect();
                p.line(egui_plot::Line::new(name.clone(), pts).color(PLOT_COLORS[i % PLOT_COLORS.len()]));
            }
        });
    }

    fn ai_tab(&mut self, ui: &mut egui::Ui) {
        let input_h = 34.0;
        egui::ScrollArea::vertical()
            .id_salt("ai_scroll")
            .auto_shrink([false, false])
            .max_height((ui.available_height() - input_h).max(40.0))
            .stick_to_bottom(true)
            .show(ui, |ui| {
                if self.ai_history.is_empty() {
                    ui.label(RichText::new(format!(
                        "Assistente local via Ollama ({} em {}). Pergunte sobre o código aberto.",
                        self.settings.ollama_model, self.settings.ollama_url
                    ))
                    .color(TEXT_DIM));
                }
                for m in &self.ai_history {
                    let (who, col) = match m.role.as_str() {
                        "user" => ("Você", TERM_INFO),
                        "assistant" => ("IA", TERM_OK),
                        _ => ("Erro", TERM_ERR),
                    };
                    ui.label(RichText::new(who).color(col).strong());
                    ui.label(RichText::new(&m.content).color(TEXT_MAIN));
                    ui.add_space(6.0);
                }
                if self.ai_rx.is_some() {
                    ui.add(egui::Spinner::new());
                }
            });
        ui.horizontal(|ui| {
            let r = ui.add(TextEdit::singleline(&mut self.ai_input).hint_text("Pergunte algo (Enter envia)").desired_width(ui.available_width() - 200.0));
            let enter = r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter));
            ui.checkbox(&mut self.ai_with_file, "Incluir arquivo");
            if (ui.button("Enviar").clicked() || enter) && !self.ai_input.trim().is_empty() && self.ai_rx.is_none() {
                self.ai_history.push(ai::Msg { role: "user".into(), content: std::mem::take(&mut self.ai_input) });
                let history: Vec<ai::Msg> = self.ai_history.iter().filter(|m| m.role != "erro").cloned().collect();
                let ctxt = if self.ai_with_file {
                    self.active_doc().map(|d| d.text.chars().take(12000).collect()).unwrap_or_default()
                } else {
                    String::new()
                };
                let (tx, rx) = unbounded();
                ai::chat(self.settings.ollama_url.clone(), self.settings.ollama_model.clone(), history, ctxt, tx);
                self.ai_rx = Some(rx);
                r.request_focus();
            }
        });
    }

    // ───────────── Janelas ─────────────

    fn windows(&mut self, ctx: &egui::Context) {
        if self.wizard.open {
            let mut open = true;
            let mut create = false;
            egui::Window::new("Novo projeto").open(&mut open).collapsible(false).resizable(false).show(ctx, |ui| {
                egui::Grid::new("wiz").num_columns(2).spacing([12.0, 8.0]).show(ui, |ui| {
                    ui.label("Nome");
                    ui.text_edit_singleline(&mut self.wizard.name);
                    ui.end_row();
                    ui.label("Placa");
                    let cur = self.wizard.board.clone();
                    egui::ComboBox::from_id_salt("wiz_board").selected_text(boards::board(&cur).name).width(240.0).show_ui(ui, |ui| {
                        for b in boards::BOARDS {
                            if ui.selectable_label(cur == b.id, format!("{} ({})", b.name, b.chip)).clicked() {
                                self.wizard.board = b.id.into();
                                self.wizard.lang = Some(b.default_lang);
                                self.wizard.file = project::default_name(b.id, b.default_lang).into();
                            }
                        }
                    });
                    ui.end_row();
                    ui.label("Linguagem");
                    ui.horizontal(|ui| {
                        let langs = boards::board(&self.wizard.board).langs;
                        for l in langs {
                            if ui.selectable_label(self.wizard.lang == Some(*l), l.label()).clicked() {
                                self.wizard.lang = Some(*l);
                                self.wizard.file = project::default_name(&self.wizard.board, *l).into();
                            }
                        }
                    });
                    ui.end_row();
                    ui.label("Arquivo principal");
                    ui.horizontal(|ui| {
                        ui.text_edit_singleline(&mut self.wizard.file);
                        ui.label(format!(".{}", self.wizard.lang.unwrap_or(Lang::C).ext()));
                    });
                    ui.end_row();
                    ui.label("Pasta");
                    ui.horizontal(|ui| {
                        ui.add(TextEdit::singleline(&mut self.wizard.folder).desired_width(260.0));
                        if ui.button("…").clicked() {
                            if let Some(d) = rfd::FileDialog::new().set_directory(&self.wizard.folder).pick_folder() {
                                self.wizard.folder = d.display().to_string();
                            }
                        }
                    });
                    ui.end_row();
                });
                ui.add_space(6.0);
                if self.wizard.board == "pic18f4550" {
                    ui.label(RichText::new("PIC18F4550: compila com XC8 e grava pelo bootloader HID (mikroE).").color(TEXT_DIM).small());
                }
                if self.wizard.lang == Some(Lang::Ino) {
                    ui.label(RichText::new("O sketch fica em <pasta>/<nome>/<arquivo>/<arquivo>.ino, como o arduino-cli exige.").color(TEXT_DIM).small());
                }
                ui.add_space(6.0);
                if ui.add(egui::Button::new(RichText::new("Criar projeto").color(TEXT_WHITE)).fill(ACCENT)).clicked() {
                    create = true;
                }
            });
            if create {
                self.create_project();
            }
            if !open {
                self.wizard.open = false;
            }
        }

        if self.goto_open {
            let mut open = true;
            let mut go = false;
            egui::Window::new("Ir para linha").open(&mut open).collapsible(false).resizable(false).show(ctx, |ui| {
                let r = ui.text_edit_singleline(&mut self.goto_text);
                r.request_focus();
                if (r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter))) || ui.button("Ir").clicked() {
                    go = true;
                }
            });
            if go {
                if let (Ok(n), Some(d)) = (self.goto_text.trim().parse::<usize>(), self.docs.get_mut(self.active)) {
                    d.goto_line = Some(n);
                }
                self.goto_open = false;
            } else if !open || ctx.input(|i| i.key_pressed(Key::Escape)) {
                self.goto_open = false;
            }
        }

        if self.settings_open {
            let mut open = true;
            egui::Window::new("Configurações").open(&mut open).collapsible(false).show(ctx, |ui| {
                egui::Grid::new("cfg").num_columns(2).spacing([12.0, 8.0]).show(ui, |ui| {
                    ui.label("Fonte do editor");
                    ui.add(egui::Slider::new(&mut self.settings.font_size, 9.0..=28.0).step_by(1.0));
                    ui.end_row();
                    ui.label("arduino-cli (se não estiver no PATH)");
                    ui.text_edit_singleline(&mut self.settings.arduino_cli_path);
                    ui.end_row();
                    ui.label("Ollama URL");
                    ui.text_edit_singleline(&mut self.settings.ollama_url);
                    ui.end_row();
                    ui.label("Modelo de IA");
                    ui.text_edit_singleline(&mut self.settings.ollama_model);
                    ui.end_row();
                    ui.label("BootStart do PIC (HID)");
                    ui.label(if self.settings.pic_hid_bootstart != 0 {
                        format!("0x{:04X} (lido do bootloader)", self.settings.pic_hid_bootstart)
                    } else {
                        "0x6300 (padrão; lido na primeira conexão)".into()
                    });
                    ui.end_row();
                    ui.label("FPGA");
                    ui.checkbox(&mut self.settings.fpga_flash, "Gravar na flash (senão, só SRAM)");
                    ui.end_row();
                    ui.label("Pasta da IDE");
                    ui.label(paths::ide_root().display().to_string());
                    ui.end_row();
                    ui.label("Configurações em");
                    ui.label(paths::config_dir().display().to_string());
                    ui.end_row();
                });
                if ui.button("Salvar").clicked() {
                    self.settings.save();
                    for d in self.docs.iter_mut() {
                        d.hl = None;
                    }
                }
            });
            if !open {
                self.settings.save();
                self.settings_open = false;
            }
        }

        if self.tools_open {
            let mut open = true;
            egui::Window::new("Ferramentas instaladas").open(&mut open).collapsible(false).show(ctx, |ui| {
                let row = |ui: &mut egui::Ui, name: &str, what: &str, p: Option<PathBuf>| {
                    let (mark, col) = if p.is_some() { ("✔", TERM_OK) } else { ("✘", TERM_ERR) };
                    ui.label(RichText::new(mark).color(col));
                    ui.label(RichText::new(name).strong());
                    ui.label(RichText::new(what).color(TEXT_DIM));
                    ui.label(RichText::new(p.map(|p| p.display().to_string()).unwrap_or_else(|| "não encontrado".into())).small().color(TEXT_DIM));
                    ui.end_row();
                };
                egui::Grid::new("tools").num_columns(4).spacing([10.0, 6.0]).show(ui, |ui| {
                    row(ui, "xc8-cc", "Compilador XC8 (PIC18)", xc8::find_xc8());
                    row(ui, "arduino-cli", "ESP32 / UNO R4", tools::arduino_cli(&self.settings.arduino_cli_path));
                    row(ui, "mpremote", "MicroPython (Pico, ESP32)", tools::pip_tool("mpremote"));
                    row(ui, "esptool", "Gravação ESP32", tools::pip_tool("esptool"));
                    row(ui, "black", "Formatar Python", tools::pip_tool("black"));
                    row(ui, "gcc", "Verificar C local", runner::which("gcc"));
                    row(ui, "python", "Executar / verificar Python", runner::which(if cfg!(windows) { "python" } else { "python3" }));
                    row(ui, "git", "Git (somente leitura)", runner::which("git"));
                    for (n, p) in fpga::find_tools() {
                        row(ui, n, "FPGA Tang Nano 9K", p);
                    }
                });
                ui.label(RichText::new(format!("Bootloader HID do PIC: {}", if self.det.hid.is_some() { "detectado" } else { "não conectado" })).color(TEXT_DIM));
            });
            if !open {
                self.tools_open = false;
            }
        }

        if self.libs_open {
            self.libraries_window(ctx);
        }

        if self.about_open {
            let mut open = true;
            egui::Window::new("Sobre").open(&mut open).collapsible(false).resizable(false).show(ctx, |ui| {
                ui.label(RichText::new("Alpha IDE").size(22.0).color(TEXT_WHITE));
                ui.label(format!("Versão Rust {}", env!("CARGO_PKG_VERSION")));
                ui.label("IDE para microcontroladores: PIC18F4550 (XC8 + bootloader HID), Raspberry Pi Pico, ESP32, Arduino UNO R4 WiFi e FPGA Tang Nano 9K.");
                ui.label(RichText::new("Interface em egui/eframe · um único executável nativo.").color(TEXT_DIM));
            });
            if !open {
                self.about_open = false;
            }
        }

        if let Some(c) = &self.confirm {
            let msg = match c {
                Confirm::CloseTab(i) => format!("{} tem alterações não salvas.", self.docs.get(*i).map(|d| d.title()).unwrap_or_default()),
                Confirm::Quit => "Há arquivos com alterações não salvas.".into(),
            };
            let mut choice = 0;
            egui::Modal::new(egui::Id::unique("confirm")).show(ctx, |ui| {
                ui.label(RichText::new(msg).color(TEXT_WHITE));
                ui.horizontal(|ui| {
                    if ui.add(egui::Button::new(RichText::new("Salvar").color(TEXT_WHITE)).fill(ACCENT)).clicked() {
                        choice = 1;
                    }
                    if ui.button("Descartar").clicked() {
                        choice = 2;
                    }
                    if ui.button("Cancelar").clicked() {
                        choice = 3;
                    }
                });
            });
            if choice != 0 {
                let c = self.confirm.take().unwrap();
                match (c, choice) {
                    (Confirm::CloseTab(i), 1) => {
                        if self.save_doc(i) {
                            self.close_tab(i, true);
                        }
                    }
                    (Confirm::CloseTab(i), 2) => self.close_tab(i, true),
                    (Confirm::Quit, 1) => {
                        self.save_all();
                        if !self.docs.iter().any(|d| d.dirty()) {
                            self.allow_close = true;
                            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                        }
                    }
                    (Confirm::Quit, 2) => {
                        self.allow_close = true;
                        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                    }
                    _ => {}
                }
            }
        }
    }

    fn libraries_window(&mut self, ctx: &egui::Context) {
        let mut open = true;
        let python = self.active_doc().map(|d| d.syntax == Syntax::Python).unwrap_or(self.board().default_lang == Lang::Python);
        let platform = libraries::platform_for(&self.settings.board_id, python);
        let mut insert: Option<String> = None;
        let mut run: Option<(Vec<Step>, String)> = None;
        egui::Window::new("Bibliotecas").open(&mut open).default_width(560.0).show(ctx, |ui| {
            let Some(pl) = platform else {
                ui.label("Esta placa/linguagem não tem gerenciador de bibliotecas.");
                return;
            };
            ui.label(RichText::new(pl.title()).color(TEXT_WHITE).strong());
            ui.separator();
            match pl {
                Platform::Pic18Xc8 => {
                    let libs = libraries::pic18_list();
                    if libs.is_empty() {
                        ui.label(format!("Nenhuma biblioteca em {}", libraries::pic18_root().display()));
                    }
                    egui::ScrollArea::vertical().max_height(380.0).show(ui, |ui| {
                        for l in libs {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(&l.name).strong().color(TEXT_WHITE));
                                ui.label(RichText::new(&l.version).color(TEXT_DIM).small());
                                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                    if !l.include.is_empty() && ui.button("Adicionar ao código").clicked() {
                                        insert = Some(l.include.clone());
                                    }
                                });
                            });
                            if !l.description.is_empty() {
                                ui.label(RichText::new(&l.description).color(TEXT_DIM));
                            }
                            ui.separator();
                        }
                    });
                    ui.label(RichText::new("O Ctrl+R encontra sozinho os .c das bibliotecas usadas com #include \"x.h\".").color(TEXT_DIM).small());
                }
                Platform::Arduino => {
                    let cli = tools::arduino_cli(&self.settings.arduino_cli_path);
                    ui.horizontal(|ui| {
                        ui.add(TextEdit::singleline(&mut self.libs_search).hint_text("nome da biblioteca").desired_width(260.0));
                        if let Some(cli) = &cli {
                            let c = cli.display().to_string();
                            if ui.button("Buscar").clicked() && !self.libs_search.trim().is_empty() {
                                run = Some((vec![Step::new(c.clone(), vec!["lib".into(), "search".into(), self.libs_search.trim().into()]).timeout(180)], "Busca concluída.".into()));
                            }
                            if ui.button("Instalar").clicked() && !self.libs_search.trim().is_empty() {
                                run = Some((vec![Step::new(c.clone(), vec!["lib".into(), "install".into(), self.libs_search.trim().into()])], "Biblioteca instalada.".into()));
                            }
                            if ui.button("Instaladas").clicked() {
                                run = Some((vec![Step::new(c, vec!["lib".into(), "list".into()]).timeout(120)], "Lista concluída.".into()));
                            }
                        } else {
                            ui.label(RichText::new("arduino-cli não encontrado").color(TERM_ERR));
                        }
                    });
                    ui.label(RichText::new("O resultado aparece no Terminal.").color(TEXT_DIM).small());
                }
                Platform::MicroPython => {
                    let mp = tools::pip_tool("mpremote");
                    let port = self.port.clone();
                    ui.label(RichText::new("Instala em /lib da placa conectada (mpremote mip install).").color(TEXT_DIM));
                    for (name, desc) in libraries::MICROPYTHON_LIB {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(*name).strong().color(TEXT_WHITE));
                            ui.label(RichText::new(*desc).color(TEXT_DIM));
                            ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                if ui.add_enabled(mp.is_some() && port.is_some(), egui::Button::new("Instalar")).clicked() {
                                    run = Some((
                                        vec![Step::new(mp.clone().unwrap().display().to_string(), vec!["connect".into(), port.clone().unwrap(), "mip".into(), "install".into(), name.to_string()]).timeout(180)],
                                        format!("{name} instalada na placa."),
                                    ));
                                }
                            });
                        });
                    }
                    if mp.is_none() {
                        ui.label(RichText::new("mpremote não instalado (pip install mpremote).").color(TERM_ERR));
                    } else if port.is_none() {
                        ui.label(RichText::new("Conecte a placa e escolha a porta.").color(TERM_WARN));
                    }
                }
            }
        });
        if let Some(line) = insert {
            self.insert_include(&line);
        }
        if let Some((steps, ok)) = run {
            if let Some((s, _)) = self.serial.as_ref().map(|s| (s.port.clone(), ())) {
                if self.port.as_deref() == Some(s.as_str()) {
                    self.serial = None;
                }
            }
            self.start_steps(steps, "bibliotecas".into(), ok);
        }
        if !open {
            self.libs_open = false;
        }
    }

    /// Insere o #include depois dos outros includes (ou no topo do código).
    fn insert_include(&mut self, line: &str) {
        let Some(d) = self.docs.get_mut(self.active) else {
            self.log("Abra um arquivo para adicionar a biblioteca.", Kind::Warn);
            return;
        };
        if d.text.contains(line) {
            return;
        }
        let mut pos = 0;
        let mut off = 0;
        for l in d.text.split_inclusive('\n') {
            off += l.len();
            if l.trim_start().starts_with("#include") {
                pos = off;
            }
        }
        if pos == 0 {
            // depois do cabeçalho de comentários
            let mut o = 0;
            for l in d.text.split_inclusive('\n') {
                let t = l.trim_start();
                if t.starts_with("//") || t.starts_with("/*") || t.starts_with('*') || t.is_empty() {
                    o += l.len();
                } else {
                    break;
                }
            }
            pos = o;
        }
        d.text.insert_str(pos, &format!("{line}\n"));
        self.log(format!("Adicionado: {line}"), Kind::Ok);
    }
}

fn log_view(ui: &mut egui::Ui, id: &str, lines: &[Line], jump: &mut Option<String>) {
    egui::ScrollArea::both().id_salt(id).auto_shrink([false, false]).stick_to_bottom(true).show_rows(ui, 16.0, lines.len(), |ui, range| {
        for l in &lines[range] {
            let r = ui.add(egui::Label::new(RichText::new(&l.text).monospace().size(12.0).color(kind_color(l.kind))).sense(egui::Sense::click()).extend());
            if r.double_clicked() || (r.clicked() && l.to_errors) {
                *jump = Some(l.text.clone());
            }
        }
    });
}

fn build_tree(dir: &Path) -> Vec<TreeEntry> {
    fn walk(dir: &Path, depth: usize, out: &mut Vec<TreeEntry>) {
        if depth > 4 || out.len() > 500 {
            return;
        }
        let Ok(rd) = std::fs::read_dir(dir) else { return };
        let mut items: Vec<PathBuf> = rd.flatten().map(|e| e.path()).collect();
        items.sort_by(|a, b| (!a.is_dir(), a.file_name()).cmp(&(!b.is_dir(), b.file_name())));
        for p in items {
            let name = p.file_name().unwrap_or_default().to_string_lossy().to_string();
            if name.starts_with('.') || name == "build" || name == "__pycache__" || name == "target" {
                continue;
            }
            if p.is_dir() {
                out.push(TreeEntry { depth, path: p.clone(), is_dir: true });
                walk(&p, depth + 1, out);
            } else {
                out.push(TreeEntry { depth, path: p, is_dir: false });
            }
        }
    }
    let mut v = vec![];
    walk(dir, 0, &mut v);
    v
}

fn completions_for(text: &str, syntax: Syntax, prefix: &str) -> Vec<(String, String)> {
    let p = prefix.to_lowercase();
    let mut out: Vec<(String, String)> = vec![];
    for s in snippets::SNIPPETS {
        if s.key.starts_with(&p) {
            out.push((s.key.to_string(), format!("snippet · {}", s.desc)));
        }
    }
    let list = if syntax == Syntax::Python { snippets::PY_COMPLETIONS } else { snippets::C_COMPLETIONS };
    for (t, d) in list {
        if p.is_empty() || t.to_lowercase().contains(&p) {
            out.push((t.to_string(), d.to_string()));
        }
    }
    // Palavras do próprio arquivo
    if !p.is_empty() {
        let mut seen = std::collections::BTreeSet::new();
        for w in text.split(|c: char| !(c.is_alphanumeric() || c == '_')) {
            if w.len() > p.len() && w.to_lowercase().starts_with(&p) && seen.insert(w) {
                out.push((w.to_string(), "no arquivo".into()));
            }
        }
    }
    out.truncate(40);
    out
}
