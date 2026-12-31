//! Janela principal da Alpha IDE (egui).
use alpha_ide::core::boards::{self, Lang};
use alpha_ide::core::cardputer;
use alpha_ide::core::detect::DetectState;
use alpha_ide::core::edit;
use alpha_ide::core::highlight::{self, Syntax};
use alpha_ide::core::libraries::{self, Platform};
use alpha_ide::core::logging;
use alpha_ide::core::mikroe::{BootInfo, HidSession, SessionCmd, SessionEvent};
use alpha_ide::core::plotter::Plotter;
use alpha_ide::core::runner::{self, Done, Kind, Line, Step};
use alpha_ide::core::serial::{BAUDS, LineEnding, SerialConn, SerialEvent};
use alpha_ide::core::settings::Settings;
use alpha_ide::core::theme::*;
use alpha_ide::core::tools::{self, Plan};
use alpha_ide::core::{ai, detect, devfs, eletrosim, fpga, git, paths, project, snippets, update, xc8};
use crossbeam_channel::{Receiver, Sender, unbounded};
use eframe::egui::{
    self, Align, Color32, FontId, Key, KeyboardShortcut, Modifiers, RichText, TextEdit,
    text::CCursor, text::CCursorRange, text::LayoutJob,
};
use regex::Regex;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

mod chrome;
mod managers;
mod panels;
mod tabs;
mod titlebar;
mod view;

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
    /// Linha em que o depurador parou (faixa amarela).
    debug_line: Option<usize>,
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

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum BottomTab {
    Terminal,
    Errors,
    Serial,
    Plotter,
    Shell,
    Debugger,
    Device,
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
    CloseProject(usize),
    Quit,
    DeleteProject(PathBuf),
}

/// Estado da janela "Controle de versões" (lido do repositório ao abrir).
#[derive(Default)]
pub(crate) struct GitUi {
    pub installed: bool,
    pub repo: bool,
    pub identity: bool,
    pub branch: String,
    pub origin: String,
    pub remote_text: String,
    pub message: String,
    pub name: String,
    pub email: String,
}

/// Estado da janela "Ligação com o EletroSim".
#[derive(Default)]
pub(crate) struct EletroSimUi {
    pub open: bool,
    pub esquema: String,
    pub referencia: String,
    /// Microcontroladores do esquema aberto no EletroSim (`ref`, peça), do botão Consultar.
    pub mcus: Vec<(String, String)>,
    pub status: String,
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
    // Placas
    detect_rx: Receiver<DetectState>,
    /// Placa gravada no projeto aberto ("auto" = a que for conectada; vazio = sem projeto).
    project_board: String,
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
    /// Atualização automática pelo GitHub Releases (ver core/update.rs).
    updater: update::Updater,
    /// Último estado visto do Cardputer no USB (para avisar quando ele aparece).
    cp_on_usb: bool,
    /// Tela de carregamento: quando começou e o logo; `None` depois que ela some.
    splash: Option<(Instant, egui::TextureHandle)>,
    /// Nome do arquivo pedido na linha de comando (aparece na última etapa da tela de carregamento).
    startup_name: Option<String>,
    /// Logo da família, para a galeria e a barra de menus.
    logo_tex: egui::TextureHandle,
    /// Ícone do .alf nos cards da galeria.
    alf_tex: egui::TextureHandle,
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
    /// Painel do assistente à direita (botão da barra / Ctrl+Alt+A).
    ai_open: bool,
    ai_status: String,
    ai_blocks: Vec<String>,
    ai_block_sel: usize,
    ai_models_rx: Option<Receiver<Result<Vec<String>, String>>>,
    // Diálogos pequenos
    new_file_open: bool,
    new_file_name: String,
    git_open: bool,
    git: GitUi,
    /// Janela da ligação com o EletroSim (esquema e microcontrolador do projeto).
    esim: EletroSimUi,
    // Sketchbook (lateral)
    sketch_filter: String,
    sketch_sel: Option<PathBuf>,
    sketch_cache: Option<(Instant, Vec<view::SketchItem>)>,
    serial_port_text: String,
    save_status: String,
    err_re: Regex,
    py_err_re: Regex,
    // Abas de projeto (como num navegador)
    tabs: Vec<tabs::ProjTab>,
    cur_tab: Option<usize>,
    last_tab: Option<usize>,
    help_open: bool,
    // Shell, depurador, arquivos da placa e IA ao digitar
    shell: panels::ShellUi,
    dbg: panels::DebugUi,
    dev: panels::DeviceUi,
    confirm_device_delete: Option<devfs::Entry>,
    ghost: Option<panels::Ghost>,
    inline: panels::InlineAi,
    // Gerenciadores de placas e de bibliotecas
    bm: managers::BoardMgrUi,
    libs: managers::LibsUi,
    /// Última vez que as pastas de trabalho foram conferidas e gravadas de volta nos .alf.
    last_sync: std::time::Instant,
    /// Logo da barra de cima (feito uma vez).
    top_logo: Option<egui::TextureHandle>,
    /// Caixa de comando da barra de cima (Ctrl+L).
    palette: titlebar::Palette,
}

impl AlphaApp {
    pub fn new(cc: &eframe::CreationContext<'_>, args: Vec<PathBuf>) -> Self {
        egui_extras::install_image_loaders(&cc.egui_ctx);
        crate::look::install_fonts(&cc.egui_ctx);
        crate::look::apply_style(&cc.egui_ctx);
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
            detect_rx: detect::start(),
            project_board: String::new(),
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
                sketch: cardputer::find_launcher_sketch()
                    .map(|p| p.display().to_string())
                    .unwrap_or_default(),
                ..Default::default()
            },
            log_entries: vec![],
            log_seq: 0,
            log_level: log::Level::Info,
            log_filter: String::new(),
            toasts: vec![],
            crash_notice: logging::unseen_crash(),
            frames: 0,
            updater: update::Updater::default(),
            cp_on_usb: false,
            splash: Some((
                Instant::now(),
                alpha_ide::familia::splash::logo_texture(&cc.egui_ctx),
            )),
            startup_name: args
                .iter()
                .find(|p| p.is_file())
                .and_then(|p| p.file_name())
                .map(|n| n.to_string_lossy().into_owned()),
            logo_tex: alpha_ide::familia::splash::logo_texture(&cc.egui_ctx),
            alf_tex: cc.egui_ctx.load_texture(
                "alf",
                egui::ColorImage::from_rgba_unmultiplied(
                    [64, 64],
                    &alpha_ide::familia::logo::document_rgba(64),
                ),
                egui::TextureOptions::LINEAR,
            ),
            serial_ending: LineEnding::Nl,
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
            ai_open: false,
            ai_status: "Ollama local · arquivo e seleção como contexto".into(),
            ai_blocks: vec![],
            ai_block_sel: 0,
            ai_models_rx: None,
            new_file_open: false,
            new_file_name: String::new(),
            git_open: false,
            git: GitUi::default(),
            esim: EletroSimUi::default(),
            sketch_filter: String::new(),
            sketch_sel: None,
            sketch_cache: None,
            serial_port_text: String::new(),
            save_status: "Salvo".into(),
            err_re: Regex::new(r"^(?:\$ )?(.+?\.(?:c|h|cpp|ino|v|sv)):(\d+)(?::(\d+))?:").unwrap(),
            py_err_re: Regex::new(r#"File "(.+?)", line (\d+)"#).unwrap(),
            tabs: Vec::new(),
            cur_tab: None,
            last_tab: None,
            help_open: false,
            shell: Default::default(),
            dbg: Default::default(),
            dev: Default::default(),
            confirm_device_delete: None,
            ghost: None,
            inline: Default::default(),
            bm: Default::default(),
            libs: Default::default(),
            last_sync: std::time::Instant::now(),
            top_logo: None,
            palette: Default::default(),
        };
        log::info!("Alpha IDE (Rust) — raiz: {}", paths::ide_root().display());
        // Só a cópia instalada no Windows procura sozinha (a portátil fica como está).
        let now = chrono::Local::now().timestamp();
        if cfg!(windows)
            && app.settings.auto_update
            && update::configured()
            && update::is_installed()
            && now - app.settings.last_update_check > update::CHECK_INTERVAL_S
        {
            let ctx = cc.egui_ctx.clone();
            app.updater.check(false, move || ctx.request_repaint());
            app.settings.last_update_check = now;
            app.settings.save();
        }
        // Mesmas linhas iniciais do terminal da versão PyQt6.
        app.log("Alpha IDE — pronto", Kind::Muted);
        app.log(
            "Ctrl+N: Novo projeto  |  Ctrl+E: Executar  |  Ctrl+R: Verificar",
            Kind::Info,
        );
        app.log("Menu no logo, comandos com Ctrl+L  |  Exemplos e bibliotecas na faixa de ferramentas  |  Cada projeto abre numa aba (Ctrl+B volta ao Início)", Kind::Muted);
        // Como na versão PyQt6, começa na tela inicial; só abre o que vier na linha de comando.
        // Um .alf aberto com dois cliques chega aqui e abre o projeto.
        for p in args {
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
            } else if self.running.is_some()
                && l.kind != Kind::Info
                && self.parse_error_location(&l.text).is_some()
            {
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
            let msg = run
                .as_ref()
                .map(|r| (r.ok_msg.clone(), r.started.elapsed()));
            // Sem linhas marcadas como erro: leva a saída de erro desta execução para a aba Erros.
            if !d.ok && self.errors.is_empty() {
                if let Some(r) = &run {
                    let from = r.term_len.min(self.terminal.len());
                    let errs: Vec<Line> = self.terminal[from..]
                        .iter()
                        .filter(|l| {
                            matches!(l.kind, Kind::Warn | Kind::Err)
                                && !l.text.starts_with("Falhou")
                        })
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
                    Ok(t) => {
                        self.ai_blocks = ai::code_blocks(&t);
                        self.ai_block_sel = 0;
                        self.ai_status =
                            "Resposta pronta · revise e compile antes de gravar".into();
                        self.ai_history.push(ai::Msg {
                            role: "assistant".into(),
                            content: t,
                        });
                    }
                    Err(e) => {
                        self.ai_status = e.clone();
                        self.ai_history.push(ai::Msg {
                            role: "erro".into(),
                            content: e,
                        });
                    }
                }
            }
        }
        if let Some(rx) = &self.ai_models_rx {
            if let Ok(r) = rx.try_recv() {
                got = true;
                self.ai_models_rx = None;
                let model = self.settings.ollama_model.clone();
                self.ai_status = match r {
                    Ok(m)
                        if m.iter()
                            .any(|x| x == &model || x.trim_end_matches(":latest") == model) =>
                    {
                        format!("Conectado · {model}")
                    }
                    Ok(_) => format!("Modelo ausente. Execute: ollama pull {model}"),
                    Err(e) => e,
                };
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
        self.toasts
            .retain(|(_, t)| t.elapsed() < Duration::from_secs(12));
        // Cardputer
        let cp_events: Vec<cardputer::Event> = self
            .cp
            .rx
            .as_ref()
            .map(|rx| rx.try_iter().collect())
            .unwrap_or_default();
        for e in cp_events {
            got = true;
            self.on_cardputer_event(e);
        }
        if got {
            ctx.request_repaint();
        }
        // Threads em atividade: repinta periodicamente para ler os canais.
        let busy = self.running.is_some()
            || self.hid.is_some()
            || self.serial.is_some()
            || self.ai_rx.is_some()
            || self.hid_wait_until.is_some()
            || self.cp.rx.is_some()
            || !self.toasts.is_empty();
        ctx.request_repaint_after(Duration::from_millis(if busy { 50 } else { 500 }));
    }

    fn mark_error_line(&mut self, text: &str) {
        let Some((file, line)) = self.parse_error_location(text) else {
            return;
        };
        if let Some(d) = self
            .docs
            .iter_mut()
            .find(|d| d.path.as_ref().is_some_and(|p| same_file(p, &file)))
        {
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
        let Some((file, line)) = self.parse_error_location(text) else {
            return;
        };
        let path = if file.is_absolute() {
            file
        } else {
            // Relativo à pasta do arquivo ativo ou a build/
            let base = self
                .active_doc()
                .and_then(|d| d.path.clone())
                .and_then(|p| p.parent().map(Path::to_path_buf));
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
        let mut connected: Option<(&'static str, String)> = None;
        if st.hid.is_some() && self.det.hid.is_none() {
            let (v, p, label) = st.hid.clone().unwrap();
            self.log(
                format!("Bootloader HID detectado: {label} ({v:04X}:{p:04X})."),
                Kind::Info,
            );
            connected = Some(("pic18f4550", "bootloader HID".into()));
            if self.hid_pending_upload.is_some() && self.hid.is_none() {
                self.hid_wait_until = None;
                self.start_hid_session(v, p);
            }
        }
        if st.msd_drive.is_some() && self.det.msd_drive.is_none() {
            let d = st.msd_drive.clone().unwrap();
            self.log(
                format!("Drive do bootloader do PIC detectado: {d}"),
                Kind::Info,
            );
            connected = Some(("pic18f4550", format!("drive {d}")));
        }
        if let Some((d, id)) = &st.uf2_drive {
            if self.det.uf2_drive.as_ref().map(|x| &x.0) != Some(d) {
                connected = Some((id, format!("drive {d} (modo BOOTSEL)")));
            }
        }
        for p in &st.ports {
            if !self.det.ports.iter().any(|o| o.name == p.name) {
                match p.board_id {
                    Some(id) => {
                        if connected.is_none() {
                            connected = Some((id, p.name.clone()));
                        }
                    }
                    None => self.log(
                        format!("Conectado: {} — dispositivo serial ({})", p.name, p.desc),
                        Kind::Muted,
                    ),
                }
            }
        }
        let gone: Vec<String> = self
            .det
            .ports
            .iter()
            .filter(|o| !st.ports.iter().any(|p| p.name == o.name))
            .map(|o| {
                format!(
                    "🔌 Placa removida: {} ({})",
                    o.board_id
                        .map(|b| boards::board(b).name)
                        .unwrap_or("dispositivo serial"),
                    o.name
                )
            })
            .collect();
        for g in gone {
            self.log(g, Kind::Warn);
        }
        // Escolhe a porta automaticamente quando a atual some ou não há nenhuma.
        let still = self
            .port
            .as_ref()
            .is_some_and(|cur| st.ports.iter().any(|p| &p.name == cur));
        let new_port = connected
            .as_ref()
            .and_then(|(_, onde)| st.ports.iter().find(|p| &p.name == onde))
            .map(|p| p.name.clone());
        if new_port.is_some() {
            self.port = new_port;
        } else if !still {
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
        if let Some((id, onde)) = connected {
            self.on_board_connected(id, &onde);
        }
    }

    /// Há uma placa conectada (porta serial escolhida, bootloader do PIC ou drive UF2)?
    pub(crate) fn board_connected(&self) -> bool {
        self.port
            .as_ref()
            .is_some_and(|p| self.det.ports.iter().any(|x| &x.name == p))
            || self.det.hid.is_some()
            || self.det.msd_drive.is_some()
            || self.det.uf2_drive.is_some()
    }

    fn start_hid_session(&mut self, vid: u16, pid: u16) {
        self.log(
            "Conectando ao bootloader HID (INFO → BOOT → SYNC)...",
            Kind::Info,
        );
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
                self.save_status = if rc == 0 {
                    "Gravado".into()
                } else {
                    "Falha na gravação".into()
                };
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
        self.log(
            format!(
                "Gravando {} pelo bootloader HID...",
                hex.file_name().unwrap_or_default().to_string_lossy()
            ),
            Kind::Info,
        );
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
            debug_line: None,
            cursor: (0, 0),
        });
        self.active = self.docs.len() - 1;
    }

    fn open_path(&mut self, p: &Path) {
        if project::is_alf(p) || p.is_dir() {
            self.open_alf(p);
            return;
        }
        // Cada projeto abre na sua aba; um arquivo solto abre na aba atual (ou numa nova, no Início).
        if let Some(t) = self.tab_for(p) {
            self.switch_tab(t);
        } else if self.on_start() {
            match project::meta_for_file(p) {
                Some((dir, _)) => {
                    let title = project::display_name(&dir);
                    self.new_tab(Some(dir), title);
                }
                None => {
                    let title = p
                        .file_name()
                        .map(|n| n.to_string_lossy().into_owned())
                        .unwrap_or_default();
                    self.new_tab(None, title);
                }
            }
        }
        if let Some(i) = self
            .docs
            .iter()
            .position(|d| d.path.as_deref().is_some_and(|q| same_file(q, p)))
        {
            self.active = i;
            return;
        }
        match std::fs::read(p) {
            Ok(bytes) => {
                let text = String::from_utf8_lossy(&bytes).replace("\r\n", "\n");
                self.new_doc(Some(p.to_path_buf()), text);
                self.settings.push_recent(p.to_path_buf());
                if let Some((dir, meta)) = project::meta_for_file(p) {
                    self.apply_project_board(&meta.placa);
                    self.settings.project_dir = Some(dir);
                } else if let Some(parent) = p.parent() {
                    self.project_board.clear();
                    if self.settings.project_dir.is_none() {
                        self.settings.project_dir = Some(parent.to_path_buf());
                    }
                }
            }
            Err(e) => self.log(
                format!("Não foi possível abrir {}: {e}", p.display()),
                Kind::Err,
            ),
        }
    }

    /// Abre um projeto .alf (a pasta, o seu projeto.json, um .alf antigo ou a pasta de um projeto
    /// antigo, que vira .alf). Dois cliques no Windows, linha de comando, galeria ou Abrir projeto.
    pub(crate) fn open_alf(&mut self, p: &Path) {
        match project::open_project(p) {
            Ok((dir, meta, main)) => {
                // Já aberto: só passa para a aba dele.
                if let Some(t) = self.tab_for(&dir).filter(|&t| {
                    self.tabs[t]
                        .dir
                        .as_deref()
                        .is_some_and(|d| same_file(d, &dir))
                }) {
                    self.switch_tab(t);
                    if self.docs.is_empty() {
                        if let Some(f) = main {
                            self.open_path(&f);
                        }
                    }
                    return;
                }
                self.new_tab(Some(dir.clone()), project::display_name(&dir));
                self.apply_project_board(&meta.placa);
                self.settings.project_dir = Some(dir.clone());
                self.sketch_sel = Some(dir.clone());
                self.sketch_cache = None;
                self.settings.push_recent(project::location(&dir));
                log::info!(target: "alpha_ide::projeto", "Projeto aberto: {} ({}), pasta de trabalho {}", project::location(&dir).display(), meta.placa, dir.display());
                match main {
                    Some(f) => self.open_path(&f),
                    None => self.log(
                        format!(
                            "O projeto {} não tem arquivo .c, .py, .ino ou .v",
                            dir.display()
                        ),
                        Kind::Warn,
                    ),
                }
            }
            Err(e) => self.log(format!("Não consegui abrir o projeto: {e}"), Kind::Err),
        }
    }

    /// Placa do projeto aberto: a gravada nele, ou, em "Auto-selecionar", a que estiver conectada.
    fn apply_project_board(&mut self, placa: &str) {
        self.project_board = placa.to_string();
        if placa == project::AUTO_BOARD || placa.is_empty() {
            if let Some(id) = self.connected_board() {
                self.settings.board_id = id.to_string();
            }
        } else if boards::BOARDS.iter().any(|b| b.id == placa) {
            self.settings.board_id = placa.to_string();
        }
    }

    /// Placa reconhecida que está conectada agora (porta serial, bootloader do PIC ou drive UF2).
    fn connected_board(&self) -> Option<&'static str> {
        if self.det.hid.is_some() || self.det.msd_drive.is_some() {
            return Some("pic18f4550");
        }
        if let Some((_, id)) = &self.det.uf2_drive {
            return Some(id);
        }
        let cur = self.settings.board_id.as_str();
        self.det
            .ports
            .iter()
            .find(|p| p.board_id == Some(cur))
            .or(self.det.ports.iter().find(|p| p.board_id.is_some()))
            .and_then(|p| p.board_id)
    }

    /// Uma placa acabou de ser conectada: vira a placa alvo, a não ser que o projeto aberto seja de outra.
    fn on_board_connected(&mut self, id: &'static str, onde: &str) {
        let b = boards::board(id);
        let proj = self.project_board.clone();
        let auto = proj.is_empty() || proj == project::AUTO_BOARD || self.docs.is_empty();
        if auto || proj == id {
            let changed = self.settings.board_id != id;
            self.settings.board_id = id.to_string();
            if changed {
                self.settings.save();
            }
            self.log(
                format!("🔌 Placa detectada: {} ({}) → {onde}", b.name, b.chip),
                Kind::Ok,
            );
        } else {
            let alvo = boards::board(&proj).name;
            self.log(format!("⚠ Placa detectada ({}) ≠ placa do projeto ({alvo}). A compilação usa a placa do projeto.", b.name), Kind::Warn);
        }
    }

    fn open_dialog(&mut self) {
        let start = self
            .settings
            .project_dir
            .clone()
            .unwrap_or_else(paths::projects_root);
        if let Some(files) = rfd::FileDialog::new()
            .set_directory(start)
            .add_filter(
                "Código",
                &[
                    "py", "c", "h", "ino", "cpp", "v", "sv", "cst", "hex", "txt", "md", "json",
                ],
            )
            .add_filter("Todos", &["*"])
            .pick_files()
        {
            for f in files {
                self.open_path(&f);
            }
        }
    }

    /// Abrir projeto: escolhe o arquivo .alf.
    pub(crate) fn open_project_dialog(&mut self) {
        let start = paths::projects_root();
        if let Some(f) = rfd::FileDialog::new()
            .set_title("Abrir projeto .alf")
            .set_directory(start)
            .add_filter("Projeto da Alpha IDE", &[alpha_ide::familia::EXTENSAO_PROJETO])
            .pick_file()
        {
            self.open_alf(&f);
        }
    }

    fn save_doc(&mut self, i: usize) -> bool {
        let Some(d) = self.docs.get(i) else {
            return false;
        };
        let path = match &d.path {
            Some(p) => p.clone(),
            None => {
                let dir = self
                    .settings
                    .project_dir
                    .clone()
                    .unwrap_or_else(paths::projects_root);
                let ext = match d.syntax {
                    Syntax::Python => "py",
                    Syntax::Verilog => "v",
                    _ => "c",
                };
                match rfd::FileDialog::new()
                    .set_directory(dir)
                    .set_file_name(format!("sem_titulo.{ext}"))
                    .save_file()
                {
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
                self.sketch_cache = None;
                self.sync_packages(true);
                self.save_status = format!("Salvo {}", chrono::Local::now().format("%H:%M:%S"));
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
            self.log(
                "Já há uma tarefa em andamento. Aguarde ou clique em Parar.",
                Kind::Warn,
            );
            return;
        }
        let cancel = Arc::new(AtomicBool::new(false));
        self.running = Some(Running {
            tag: tag.clone(),
            ok_msg,
            cancel: cancel.clone(),
            started: Instant::now(),
            term_len: self.terminal.len(),
        });
        self.show_bottom = true;
        if self.bottom_tab == BottomTab::Errors {
            self.bottom_tab = BottomTab::Terminal;
        }
        runner::run_steps(
            steps,
            tag,
            self.log_tx.clone(),
            self.done_tx.clone(),
            cancel,
        );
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
        let Some(file) = self.active_file_saved() else {
            return;
        };
        self.log(
            format!(
                "── Verificar: {} · {}",
                file.file_name().unwrap_or_default().to_string_lossy(),
                self.board().name
            ),
            Kind::Info,
        );
        let plan = tools::verify(&self.ctx_for(&file));
        self.exec_plan(plan);
    }

    fn cmd_run(&mut self) {
        let Some(file) = self.active_file_saved() else {
            return;
        };
        let board = self.settings.board_id.clone();
        self.log(
            format!(
                "── Executar/gravar: {} · {}",
                file.file_name().unwrap_or_default().to_string_lossy(),
                self.board().name
            ),
            Kind::Info,
        );
        // PIC sem bootloader à vista: espera ele aparecer (resete o PIC).
        if board == "pic18f4550"
            && self.hid.is_none()
            && self.det.hid.is_none()
            && self.det.msd_drive.is_none()
        {
            let hex = if file.extension().is_some_and(|e| e == "hex") {
                file.clone()
            } else {
                xc8::hex_path(&file)
            };
            if !hex.is_file() {
                self.log(
                    format!("{} não existe. Compile antes com Ctrl+R.", hex.display()),
                    Kind::Err,
                );
                return;
            }
            self.hid_pending_upload = Some(hex);
            self.hid_wait_until = Some(Instant::now() + Duration::from_millis(7500));
            self.log(
                "Aguardando o bootloader HID... resete o PIC (ou reconecte o USB).",
                Kind::Info,
            );
            return;
        }
        // Libera a porta serial antes de mpremote/arduino-cli usarem.
        if let (Some(s), Some(p)) = (&self.serial, &self.port) {
            if &s.port == p {
                self.serial = None;
                self.log(
                    format!("Monitor serial desconectado para liberar {p}."),
                    Kind::Muted,
                );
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
            self.log(
                "Nenhuma sessão HID ativa (o PIC já está rodando o programa).",
                Kind::Muted,
            );
        }
    }

    fn cmd_upload_hex(&mut self) {
        let Some(hex) = rfd::FileDialog::new()
            .set_directory(
                self.settings
                    .project_dir
                    .clone()
                    .unwrap_or_else(paths::projects_root),
            )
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
            self.log(
                "Aguardando o bootloader HID... resete o PIC (ou reconecte o USB).",
                Kind::Info,
            );
        }
    }

    fn cmd_format(&mut self) {
        let Some(file) = self.active_file_saved() else {
            return;
        };
        let step = match Syntax::for_path(&file) {
            Syntax::Python => tools::format_step(&file),
            Syntax::C => runner::which("clang-format").map(|c| {
                Step::new(
                    c.display().to_string(),
                    vec!["-i".into(), file.display().to_string()],
                )
            }),
            _ => None,
        };
        match step {
            Some(st) => {
                self.after_done = Some(Box::new(|app: &mut AlphaApp, _ok| app.reload_clean_docs()));
                self.start_steps(vec![st], "formatar".into(), "Código formatado.".into());
            }
            None => self.log(
                "Formatador não encontrado (black para Python, clang-format para C).",
                Kind::Err,
            ),
        }
    }

    /// Abre a janela do Git com o estado do repositório do projeto aberto.
    pub(crate) fn open_git(&mut self) {
        self.git_open = true;
        self.refresh_git();
    }

    pub(crate) fn refresh_git(&mut self) {
        let installed = git::git_exe().is_some();
        let dir = self.settings.project_dir.clone();
        let repo = dir.as_deref().is_some_and(git::is_repo);
        let (identity, branch, origin) = match (&dir, installed && repo) {
            (Some(d), true) => (git::has_identity(d), git::branch(d).unwrap_or_default(), git::origin(d).unwrap_or_default()),
            _ => (false, String::new(), String::new()),
        };
        let g = &mut self.git;
        g.installed = installed;
        g.repo = repo;
        g.identity = identity;
        g.branch = branch;
        if g.remote_text.is_empty() || g.origin != origin {
            g.remote_text = origin.clone();
        }
        g.origin = origin;
    }

    /// Roda um pedido da janela do Git: status, log, diff, init, commit, identity, remote, push, pull.
    fn cmd_git(&mut self, what: &str) {
        let Some(dir) = self.settings.project_dir.clone() else {
            self.log("Abra um projeto primeiro.", Kind::Warn);
            return;
        };
        if !self.git.installed {
            self.log("Git não encontrado. Instale o Git para Windows (git-scm.com) e abra a IDE de novo.", Kind::Err);
            return;
        }
        let (steps, ok): (Result<Vec<Step>, String>, &str) = match what {
            "status" => (Ok(vec![git::status_step(&dir)]), "git concluído."),
            "log" => (Ok(vec![git::log_step(&dir)]), "git concluído."),
            "diff" => (Ok(vec![git::diff_step(&dir)]), "git concluído."),
            "init" => (
                git::init_steps(&dir).map_err(|e| format!("não consegui criar o .gitignore: {e}")),
                "Controle de versões ligado. O histórico fica dentro do .alf.",
            ),
            "commit" => {
                self.save_all();
                (git::commit_steps(&dir, &self.git.message), "Versão salva.")
            }
            "identity" => (git::identity_steps(&dir, &self.git.name, &self.git.email), "Nome e e-mail gravados neste projeto."),
            "remote" => (git::remote_step(&dir, &self.git.remote_text, !self.git.origin.is_empty()).map(|s| vec![s]), "Endereço do repositório gravado."),
            "push" => (Ok(vec![git::push_step(&dir)]), "Versões enviadas."),
            _ => (Ok(vec![git::pull_step(&dir)]), "Versões recebidas."),
        };
        let steps = match steps {
            Ok(s) => s,
            Err(e) => {
                self.log(e, Kind::Err);
                return;
            }
        };
        if self.running.is_some() {
            self.log("Já há uma tarefa em andamento. Aguarde ou clique em Parar.", Kind::Warn);
            return;
        }
        let what = what.to_string();
        self.after_done = Some(Box::new(move |app: &mut AlphaApp, ok| {
            if ok && what == "commit" {
                app.git.message.clear();
            }
            if what == "pull" {
                app.reload_clean_docs();
            }
            app.sync_packages(true);
            app.refresh_git();
        }));
        self.show_bottom = true;
        self.bottom_tab = BottomTab::Terminal;
        self.start_steps(steps, "git".into(), ok.into());
    }

    // ───────────── EletroSim ─────────────

    /// Ctrl+Shift+E: compila se precisar e manda o firmware para o EletroSim simular.
    pub(crate) fn cmd_simulate(&mut self) {
        if self.running.is_some() {
            self.log("Já há uma tarefa em andamento. Aguarde ou clique em Parar.", Kind::Warn);
            return;
        }
        let Some(file) = self.active_file_saved() else {
            return;
        };
        let dir = self.settings.project_dir.clone();
        let board = self.settings.board_id.clone();
        self.show_bottom = true;
        self.bottom_tab = BottomTab::Terminal;
        self.log(
            format!(
                "── Simular no EletroSim: {} · {}",
                file.file_name().unwrap_or_default().to_string_lossy(),
                self.board().name
            ),
            Kind::Info,
        );
        match eletrosim::firmware_for(&board, &file, dir.as_deref()) {
            Err(e) => self.log(e, Kind::Err),
            Ok(eletrosim::Firmware::Pronto(fw)) => self.send_to_eletrosim(fw),
            Ok(eletrosim::Firmware::DepoisDeCompilar(fw)) => match tools::verify(&self.ctx_for(&file)) {
                Plan::Steps { steps, ok_msg, tag } => {
                    self.after_done = Some(Box::new(move |app: &mut AlphaApp, ok| {
                        if ok {
                            app.send_to_eletrosim(fw);
                        } else {
                            app.log("A compilação falhou, então nada foi para o EletroSim.", Kind::Muted);
                        }
                    }));
                    self.start_steps(steps, tag, ok_msg);
                }
                other => self.exec_plan(other),
            },
        }
    }

    fn send_to_eletrosim(&mut self, firmware: PathBuf) {
        let lig = self.settings.project_dir.as_deref().and_then(project::read_eletrosim).unwrap_or_default();
        let esquema = self.settings.project_dir.as_deref().and_then(|d| eletrosim::esquema_path(d, &lig));
        self.log(
            format!("Mandando {} para o EletroSim...", firmware.file_name().unwrap_or_default().to_string_lossy()),
            Kind::Muted,
        );
        eletrosim::carregar_em_segundo_plano(firmware, esquema, lig.referencia, self.log_tx.clone());
    }

    /// Abre a janela da ligação com o EletroSim, com o que está gravado no projeto.
    pub(crate) fn open_eletrosim_link(&mut self) {
        let Some(dir) = self.settings.project_dir.clone() else {
            self.log("Abra um projeto primeiro.", Kind::Warn);
            return;
        };
        let lig = project::read_eletrosim(&dir).unwrap_or_default();
        self.esim = EletroSimUi {
            open: true,
            esquema: eletrosim::esquema_path(&dir, &lig).map(|p| p.display().to_string()).unwrap_or_default(),
            referencia: lig.referencia,
            ..Default::default()
        };
    }

    pub(crate) fn save_eletrosim_link(&mut self) {
        let Some(dir) = self.settings.project_dir.clone() else {
            return;
        };
        let lig = project::LigacaoEletroSim {
            esquema: self.esim.esquema.trim().to_string(),
            referencia: self.esim.referencia.trim().to_string(),
        };
        match project::write_eletrosim(&dir, Some(lig)) {
            Ok(()) => self.log("Ligação com o EletroSim gravada no projeto.", Kind::Ok),
            Err(e) => self.log(e, Kind::Err),
        }
    }

    fn fix_sketch(&mut self) {
        let Some(p) = self.active_doc().and_then(|d| d.path.clone()) else {
            return;
        };
        if tools::sketch_folder_ok(&p) {
            self.log("O sketch já está numa pasta com o mesmo nome.", Kind::Muted);
            return;
        }
        match tools::fix_sketch_folder(&p) {
            Ok(n) => {
                if let Some(d) = self.docs.get_mut(self.active) {
                    d.path = Some(n.clone());
                }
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
        let pressed = |m: Modifiers, k: Key| {
            ctx.input_mut(|i| i.consume_shortcut(&KeyboardShortcut::new(m, k)))
        };
        // Depurador primeiro: F5/F10/F11 valem para ele enquanto espera um comando.
        self.debug_keys(ctx);
        if pressed(cs, Key::S) {
            self.save_all();
        }
        if pressed(cs, Key::B) {
            self.open_board_manager();
        }
        if pressed(cs, Key::Space) {
            self.inline_request_now();
        }
        if pressed(Modifiers::NONE, Key::F6) {
            if self.dbg_running() {
                self.debug_stop();
            } else {
                self.debug_start();
            }
        }
        if pressed(cs, Key::M) {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Serial;
        }
        if pressed(cs, Key::P) {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Plotter;
        }
        if pressed(cs, Key::K) && self.cardputer_visible() {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Cardputer;
        }
        if pressed(cs, Key::E) {
            self.cmd_simulate();
        }
        if pressed(cs, Key::I) {
            self.libs_open = true;
        }
        if pressed(ca, Key::A) {
            self.ai_open = !self.ai_open;
        }
        if pressed(ca, Key::G) {
            self.open_git();
        }
        if pressed(ctrl, Key::N) {
            self.open_wizard();
        }
        if pressed(cs, Key::O) {
            self.open_project_dialog();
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
            self.toggle_home();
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
        let Some(d) = self.docs.get_mut(self.active) else {
            return;
        };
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
        let Some(d) = self.docs.get_mut(self.active) else {
            return;
        };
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
        let Some(d) = self.docs.get_mut(self.active) else {
            return;
        };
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
        // Placa conectada já vem escolhida; sem nenhuma, o projeto começa em "Auto-selecionar".
        let board = self
            .connected_board()
            .map(str::to_string)
            .unwrap_or_else(|| project::AUTO_BOARD.to_string());
        let lang = if board == project::AUTO_BOARD {
            Lang::C
        } else {
            boards::board(&board).default_lang
        };
        self.wizard = Wizard {
            open: true,
            name: "meu_projeto".into(),
            board: board.clone(),
            lang: Some(lang),
            folder: paths::projects_root().display().to_string(),
            file: project::default_name(&board, lang).into(),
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
        let file = if w.file.trim().is_empty() {
            project::default_name(&board, lang).to_string()
        } else {
            w.file.trim().to_string()
        };
        let dir = folder.join(format!("{name}.alf"));
        if dir.exists() {
            self.log(
                format!(
                    "O projeto {} já existe — escolha outro nome.",
                    dir.display()
                ),
                Kind::Err,
            );
            return;
        }
        match project::create(&folder, &name, &board, lang, &file) {
            Ok(_) => {
                self.wizard.open = false;
                self.open_alf(&dir);
                let placa = if board == project::AUTO_BOARD {
                    "Auto-selecionar".to_string()
                } else {
                    boards::board(&board).name.to_string()
                };
                self.log(
                    format!("Projeto: {name}.alf  |  {placa}  |  {}", lang.label()),
                    Kind::Info,
                );
            }
            Err(e) => self.log(format!("Erro ao criar o projeto: {e}"), Kind::Err),
        }
    }
}

/// Linguagens de um projeto sem placa definida.
const AUTO_LANGS: &[Lang] = &[Lang::C, Lang::Python, Lang::Ino];

fn same_file(a: &Path, b: &Path) -> bool {
    a == b
        || (std::fs::canonicalize(a).ok().is_some()
            && std::fs::canonicalize(a).ok() == std::fs::canonicalize(b).ok())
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

// ───────────────────────────── Interface ─────────────────────────────

impl eframe::App for AlphaApp {
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        if self.splash.is_some() {
            self.splash_screen(ui);
            return;
        }
        // Sem a moldura do sistema, as bordas da janela redimensionam (ver titlebar.rs).
        titlebar::resize_edges(&ctx);
        // Depois da tela de carregamento a janela maximiza: alguns gerenciadores de janela
        // ignoram o primeiro pedido, então repete nos primeiros quadros.
        if self.frames < 3 {
            self.frames += 1;
            if !ctx.input(|i| i.viewport().fullscreen.unwrap_or(false)) {
                ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(true));
            }
        }
        self.pump_channels(&ctx);
        self.panels_tick(&ctx);
        self.sync_packages(false);
        self.managers_pump();
        self.cardputer_watch();
        self.shortcuts(&ctx);
        self.handle_close(&ctx);
        self.update_title(&ctx);

        self.layout(ui);

        self.windows(&ctx);
        self.toasts_ui(&ctx);
        self.crash_window(&ctx);
    }

    fn on_exit(&mut self) {
        self.sync_packages(true);
        self.settings.open_files = self.all_open_files();
        self.debug_stop();
        self.shell_stop();
        self.settings.save();
        if let Some(h) = &self.hid {
            let _ = h.tx.send(SessionCmd::Stop);
        }
    }
}

impl AlphaApp {
    /// Tela de carregamento (código se escrevendo); no fim devolve as bordas e maximiza a janela.
    fn splash_screen(&mut self, ui: &mut egui::Ui) {
        use alpha_ide::familia::splash;
        let ctx = ui.ctx().clone();
        // Os canais (detecção de placas, logs) continuam andando por baixo.
        self.pump_channels(&ctx);
        let Some((start, logo)) = &self.splash else {
            return;
        };
        let progress = start.elapsed().as_secs_f32() / splash::MIN_SECONDS;
        let last = splash::STEPS[splash::STEPS.len() - 1];
        let step = match (&self.startup_name, splash::step_name(progress.min(1.0))) {
            (Some(n), s) if s == last => format!("Abrindo {n}"),
            (None, s) if s == last => "Pronto".to_owned(),
            (_, s) => s.to_owned(),
        };
        let skip = ctx.input(|i| i.pointer.any_click() || i.key_pressed(egui::Key::Escape));
        let time = ctx.input(|i| i.time);
        egui::CentralPanel::default()
            .frame(egui::Frame::new())
            .show(ui, |ui| {
                splash::paint(ui.painter(), ui.max_rect(), progress, &step, logo, time);
            });
        if progress < 1.0 && !skip {
            ctx.request_repaint();
            return;
        }
        self.splash = None;
        self.frames = 0;
        // A barra do app faz o papel da barra de título do Windows (sem a moldura do sistema).
        ctx.send_viewport_cmd(egui::ViewportCommand::Resizable(true));
        ctx.send_viewport_cmd(egui::ViewportCommand::MinInnerSize(egui::vec2(
            800.0, 560.0,
        )));
        // No Linux (X11) o limite máximo da janelinha da abertura fica preso; um teto alto desfaz isso.
        ctx.send_viewport_cmd(egui::ViewportCommand::MaxInnerSize(egui::vec2(16384.0, 16384.0)));
        // Tamanho e posição de reserva, centralizados, para quando a janela sair do modo maximizado.
        let monitor = ctx
            .input(|i| i.viewport().monitor_size)
            .filter(|m| m.x > 0.0 && m.y > 0.0);
        let size = monitor.map_or(egui::vec2(1280.0, 800.0), |m| {
            egui::vec2(1280.0f32.min(m.x * 0.9), 800.0f32.min(m.y * 0.85))
                .max(egui::vec2(800.0, 560.0))
        });
        if let Some(m) = monitor {
            ctx.send_viewport_cmd(egui::ViewportCommand::OuterPosition(
                (((m - size) / 2.0).max(egui::vec2(0.0, 0.0))).to_pos2(),
            ));
        }
        ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(size));
        ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(true));
        ctx.request_repaint();
    }

    /// A aba Cardputer só aparece com um Cardputer no USB (USB nativo da Espressif, VID 303A)
    /// ou num projeto feito para ele.
    pub(crate) fn cardputer_visible(&self) -> bool {
        self.settings.board_id == "cardputer" || self.det.ports.iter().any(|p| p.esp_native)
    }

    /// Avisa no Terminal quando o Cardputer aparece ou some no USB.
    fn cardputer_watch(&mut self) {
        let on_usb = self.det.ports.iter().any(|p| p.esp_native);
        if on_usb != self.cp_on_usb {
            self.cp_on_usb = on_usb;
            if on_usb {
                self.log(
                    "Cardputer conectado no USB-C: aba Cardputer disponível no painel de baixo.",
                    Kind::Info,
                );
            } else if self.bottom_tab == BottomTab::Cardputer && !self.cardputer_visible() {
                self.bottom_tab = BottomTab::Terminal;
            }
        }
    }

    pub(crate) fn update_banner_visible(&self) -> bool {
        if self.updater.dismissed {
            return false;
        }
        match self.updater.state() {
            update::State::Idle => false,
            update::State::Checking | update::State::UpToDate | update::State::Failed(_) => {
                self.updater.manual
            }
            _ => true,
        }
    }

    pub(crate) fn check_updates(&mut self, ctx: &egui::Context) {
        let c = ctx.clone();
        self.updater.check(true, move || c.request_repaint());
    }

    /// Faixa de atualização logo abaixo da barra de ícones.
    pub(crate) fn update_banner(&mut self, ui: &mut egui::Ui) {
        let ctx = ui.ctx().clone();
        let muted = TEXT_DIM;
        ui.horizontal_centered(|ui| {
            ui.add_space(10.0);
            ui.spacing_mut().item_spacing.x = 10.0;
            let (dot, _) = ui.allocate_exact_size(egui::vec2(10.0, 10.0), egui::Sense::hover());
            ui.painter().circle_filled(dot.center(), 4.0, Color32::from_rgb(0xc6, 0x28, 0x28));
            let t = |s: String| RichText::new(s).size(12.0).color(TEXT_WHITE);
            match self.updater.state() {
                update::State::Checking => {
                    ui.spinner();
                    ui.label(t("Procurando atualizações…".into()));
                }
                update::State::UpToDate => {
                    ui.label(t(format!("Você já tem a versão mais recente ({}).", env!("CARGO_PKG_VERSION"))));
                    if ui.button("Fechar").clicked() {
                        self.updater.reset();
                    }
                }
                update::State::Failed(e) => {
                    ui.label(t(format!("Não foi possível procurar atualizações: {e}")));
                    if ui.button("Fechar").clicked() {
                        self.updater.reset();
                    }
                }
                update::State::Available(r) => {
                    ui.label(RichText::new(format!("Alpha IDE {} disponível", r.version)).size(12.0).strong().color(TEXT_WHITE));
                    ui.label(RichText::new(format!("(você tem a {})", env!("CARGO_PKG_VERSION"))).size(12.0).color(muted));
                    if cfg!(windows) && ui.button("Atualizar e reiniciar").clicked() {
                        let c = ctx.clone();
                        self.updater.download(r.clone(), move || c.request_repaint());
                    }
                    if !r.page.is_empty() && ui.button("Novidades").clicked() {
                        ctx.open_url(egui::OpenUrl::new_tab(r.page.clone()));
                    }
                    if ui.button("Depois").clicked() {
                        self.updater.dismissed = true;
                    }
                }
                update::State::Downloading { done, total } => {
                    ui.spinner();
                    let pct = if total > 0 { done as f32 / total as f32 } else { 0.0 };
                    ui.label(t("Baixando a atualização…".into()));
                    ui.add(egui::ProgressBar::new(pct).desired_width(180.0).show_percentage());
                }
                update::State::Ready(path) => {
                    ui.label(t("Atualização baixada. A Alpha IDE vai fechar, instalar e abrir de novo.".into()));
                    if ui.button("Instalar agora").clicked() {
                        if self.any_dirty() {
                            self.log("Salve ou feche os arquivos com alterações antes de instalar a atualização.", Kind::Warn);
                        } else {
                            match update::run_installer(&path) {
                                Ok(()) => {
                                    log::info!(target: "alpha_ide::atualizacao", "Instalador iniciado; fechando para atualizar");
                                    self.allow_close = true;
                                    ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                                }
                                Err(e) => self.log(e, Kind::Err),
                            }
                        }
                    }
                    if ui.button("Depois").clicked() {
                        self.updater.dismissed = true;
                    }
                }
                update::State::Idle => {}
            }
        });
    }

    fn update_title(&self, ctx: &egui::Context) {
        let t = match self.active_doc() {
            Some(d) => format!(
                "{}{} — Alpha IDE",
                d.title(),
                if d.dirty() { " •" } else { "" }
            ),
            None => "Alpha IDE".into(),
        };
        ctx.send_viewport_cmd(egui::ViewportCommand::Title(t));
    }

    fn handle_close(&mut self, ctx: &egui::Context) {
        if ctx.input(|i| i.viewport().close_requested()) && !self.allow_close && self.any_dirty() {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            self.confirm = Some(Confirm::Quit);
        }
    }

    /// Teclas especiais do editor, tratadas antes do TextEdit as ver.
    fn editor_keys(&mut self, ctx: &egui::Context, idx: usize) {
        let id = self.docs[idx].editor_id();
        if !ctx.memory(|m| m.has_focus(id)) {
            return;
        }
        let Some(mut state) = TextEdit::load_state(ctx, id) else {
            return;
        };
        let Some(range) = state.cursor.char_range() else {
            return;
        };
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
            let accept = ctx.input_mut(|i| {
                i.consume_key(Modifiers::NONE, Key::Enter)
                    || i.consume_key(Modifiers::NONE, Key::Tab)
            });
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
        // Sugestão da IA em cinza: Tab aceita, Esc descarta.
        if new_sel.is_none() && self.completion.is_none() {
            new_sel = self.ghost_keys(ctx, idx, start, end).map(|c| (c, c));
        }
        let d = &mut self.docs[idx];
        if new_sel.is_none() {
            let cmd = Modifiers::COMMAND;
            if ctx.input_mut(|i| i.consume_key(cmd, Key::Space)) {
                let (ws, word) = edit::word_before(&d.text, end);
                let items = completions_for(&d.text, d.syntax, &word);
                if !items.is_empty() {
                    self.completion = Some(Completion {
                        word_start: ws,
                        items,
                        sel: 0,
                    });
                }
            } else if ctx.input_mut(|i| i.consume_key(cmd, Key::D)) {
                let c = edit::duplicate_line(&mut d.text, start, end);
                new_sel = Some((c, c));
            } else if ctx.input_mut(|i| i.consume_key(cmd, Key::Slash)) {
                let mark = if d.syntax == Syntax::Python {
                    "#"
                } else {
                    "//"
                };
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
            } else if start == end
                && ctx.input(|i| i.key_pressed(Key::Backspace) && i.modifiers.is_none())
            {
                if let Some(c) = edit::backspace_pair(&mut d.text, start) {
                    ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Backspace));
                    new_sel = Some((c, c));
                }
            } else {
                // Pares automáticos: intercepta o texto digitado
                let typed: Option<String> = ctx.input(|i| {
                    i.events.iter().find_map(|e| match e {
                        egui::Event::Text(t)
                            if t.chars().count() == 1 && "([{\"')]}".contains(t.as_str()) =>
                        {
                            Some(t.clone())
                        }
                        _ => None,
                    })
                });
                if let Some(t) = typed {
                    let c = t.chars().next().unwrap();
                    if let edit::Typed::Handled(nc) = edit::type_char(&mut d.text, start, end, c) {
                        ctx.input_mut(|i| {
                            i.events
                                .retain(|e| !matches!(e, egui::Event::Text(x) if x == &t))
                        });
                        new_sel = Some((nc, nc));
                    }
                }
            }
        }
        if let Some((s, e)) = new_sel {
            state
                .cursor
                .set_char_range(Some(CCursorRange::two(CCursor::new(s), CCursor::new(e))));
            TextEdit::store_state(ctx, id, state);
            self.docs[idx].error_line = None;
        }
    }

    // ───────────── Log da IDE, avisos e relatório ─────────────

    fn report_context(&self) -> String {
        let doc = self
            .docs
            .get(self.active)
            .and_then(|d| d.path.as_ref())
            .map(|p| p.display().to_string());
        let ports: Vec<String> = self
            .det
            .ports
            .iter()
            .map(|p| format!("{} ({})", p.name, p.desc))
            .collect();
        format!(
            "Placa: {}\nPorta: {}\nPortas vistas: {}\nCardputer: porta {}, arquivo {}\nArquivo aberto: {}\nTarefa em andamento: {}\nMonitor serial: {}",
            self.settings.board_id,
            self.port.as_deref().unwrap_or("nenhuma"),
            if ports.is_empty() {
                "nenhuma".into()
            } else {
                ports.join(", ")
            },
            self.cp.port.as_deref().unwrap_or("nenhuma"),
            if self.cp.file.is_empty() {
                "nenhum"
            } else {
                &self.cp.file
            },
            doc.unwrap_or_else(|| "nenhum".into()),
            self.running
                .as_ref()
                .map(|r| r.tag.as_str())
                .unwrap_or("nenhuma"),
            self.serial
                .as_ref()
                .map(|s| s.port.as_str())
                .unwrap_or("fechado"),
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
            let cur = levels
                .iter()
                .find(|l| l.0 == self.log_level)
                .map(|l| l.1)
                .unwrap_or("Normal");
            egui::ComboBox::from_id_salt("log_level")
                .selected_text(cur)
                .show_ui(ui, |ui| {
                    for (l, name) in levels {
                        ui.selectable_value(&mut self.log_level, l, name);
                    }
                });
            ui.add(
                TextEdit::singleline(&mut self.log_filter)
                    .desired_width(200.0)
                    .hint_text("filtrar..."),
            );
            if ui.button("Abrir pasta dos logs").clicked() {
                logging::open_folder(&logging::log_dir());
            }
            if ui.button("Copiar o que está visível").clicked() {
                let txt = self
                    .visible_log()
                    .iter()
                    .map(|e| e.line())
                    .collect::<Vec<_>>()
                    .join("\n");
                ui.ctx().copy_text(txt);
            }
            if ui
                .add(
                    egui::Button::new(RichText::new("Gerar relatório").color(TEXT_WHITE))
                        .fill(ACCENT),
                )
                .clicked()
            {
                let ctx = ui.ctx().clone();
                self.make_report(&ctx);
            }
            ui.label(
                RichText::new(logging::today_file().display().to_string())
                    .color(TEXT_DIM)
                    .size(11.0),
            );
        });
        ui.separator();
        let rows = self.visible_log();
        egui::ScrollArea::both()
            .id_salt("ide_log")
            .auto_shrink([false, false])
            .stick_to_bottom(true)
            .show_rows(ui, 16.0, rows.len(), |ui, range| {
                for e in &rows[range] {
                    let t = format!("{} {:<5} {}", &e.time[11..], e.level, e.msg);
                    ui.add(
                        egui::Label::new(
                            RichText::new(t)
                                .monospace()
                                .size(12.0)
                                .color(level_color(e.level)),
                        )
                        .extend(),
                    )
                    .on_hover_text(&e.target);
                }
            });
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
        let Some(path) = self.crash_notice.clone() else {
            return;
        };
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
                ui.label(
                    RichText::new(path.display().to_string())
                        .monospace()
                        .color(TEXT_DIM),
                );
                ui.label(
                    "Para eu corrigir, anexe esse arquivo na conversa ou cole o texto copiado.",
                );
                ui.horizontal(|ui| {
                    if ui
                        .add(
                            egui::Button::new(RichText::new("Copiar relatório").color(TEXT_WHITE))
                                .fill(ACCENT),
                        )
                        .clicked()
                    {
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
        let still_there = self
            .cp
            .port
            .as_ref()
            .is_some_and(|p| self.cp.ports.iter().any(|q| &q.name == p));
        if !still_there {
            self.cp.port = self
                .cp
                .ports
                .iter()
                .find(|p| p.esp)
                .or(self.cp.ports.first())
                .map(|p| p.name.clone());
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
            self.cp_log(
                "Nenhuma porta encontrada. Ligue o Cardputer pelo USB-C (cabo de dados).",
                Kind::Err,
            );
            return;
        };
        if self.serial.as_ref().is_some_and(|s| s.port == port) {
            self.serial = None;
            self.cp_log(
                format!("Monitor serial desconectado para liberar {port}."),
                Kind::Muted,
            );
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
            cardputer::Event::Progress(stage, cur, total) => {
                self.cp.progress = Some((stage, cur, total))
            }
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
                self.serial_lines
                    .push(format!("[log do Cardputer em {port} @ 115200]"));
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
                self.cp_log(
                    "arduino-cli não encontrado. Instale-o ou indique o caminho em Preferências.",
                    Kind::Err,
                );
                None
            }
        }
    }

    fn cp_install_deps(&mut self) {
        let Some(cli) = self.cp_arduino_steps() else {
            return;
        };
        let cli = cli.display().to_string();
        let url = cardputer::ESP32_INDEX_URL.to_string();
        let s = |a: &[&str]| {
            Step::new(cli.clone(), a.iter().map(|x| x.to_string()).collect()).timeout(1800)
        };
        let steps = vec![
            s(&["core", "update-index", "--additional-urls", &url]),
            s(&["core", "install", "esp32:esp32", "--additional-urls", &url]),
            s(&["lib", "install", "M5Cardputer"]),
        ];
        self.cp_log(
            "Instalando o núcleo ESP32 e a biblioteca M5Cardputer (veja o Terminal).",
            Kind::Info,
        );
        self.start_steps(
            steps,
            "Dependências do Cardputer".into(),
            "Dependências instaladas.".into(),
        );
    }

    fn cp_build_launcher(&mut self) {
        let Some(dir) = self.cp_sketch_dir() else {
            self.cp_log(
                "Escolha a pasta firmware/cardputer/AlphaLauncher do repositório.",
                Kind::Err,
            );
            return;
        };
        let Some(cli) = self.cp_arduino_steps() else {
            return;
        };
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
        self.cp_log(
            "Compilando o Alpha Launcher (a saída aparece no Terminal)...",
            Kind::Info,
        );
        self.start_steps(
            vec![step],
            "Compilar launcher".into(),
            "Launcher compilado.".into(),
        );
        self.after_done = Some(Box::new(move |app: &mut AlphaApp, ok| {
            app.bottom_tab = BottomTab::Cardputer;
            if !ok {
                app.cp_log(
                    "A compilação falhou; os erros estão no Terminal e na aba Erros.",
                    Kind::Err,
                );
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
        // O .bin do projeto aberto (gerado em <projeto>.alf/build) já vem escolhido.
        if self.cp.file.trim().is_empty() {
            if let Some(bin) = self
                .settings
                .project_dir
                .as_ref()
                .and_then(|d| cardputer::find_built_bin(&d.join(project::BUILD_DIR)))
            {
                self.cp.file = bin.display().to_string();
            }
        }
        let busy = self.cp_busy();
        if !busy
            && self
                .cp
                .last_scan
                .is_none_or(|t| t.elapsed() > Duration::from_secs(2))
        {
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
                let start = self.settings.project_dir.as_ref().map(|d| d.join(project::BUILD_DIR)).filter(|d| d.is_dir()).unwrap_or_else(paths::projects_root);
                if let Some(f) = rfd::FileDialog::new().set_directory(start).add_filter("Firmware ESP32", &["bin"]).pick_file() {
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
            if ui.add_enabled(!busy, egui::Button::new("Instalar dependências")).on_hover_text("Núcleo ESP32 e biblioteca M5Cardputer, pelo arduino-cli").clicked() {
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
            let f = if *total > 0 {
                *cur as f32 / *total as f32
            } else {
                0.0
            };
            ui.add(
                egui::ProgressBar::new(f)
                    .text(format!("{stage}: {} / {} KB", cur / 1024, total / 1024))
                    .animate(true),
            );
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
            ui.label(
                RichText::new(
                    "Formato: valor  ·  v1,v2  ·  nome:valor,outro:valor (pelo monitor serial)",
                )
                .color(TEXT_DIM)
                .small(),
            );
        });
        let plot = egui_plot::Plot::new("plotter")
            .legend(egui_plot::Legend::default())
            .allow_scroll(false);
        let series = &self.plotter.series;
        plot.show(ui, |p| {
            for (i, (name, vals)) in series.iter().enumerate() {
                let pts: Vec<[f64; 2]> = vals
                    .iter()
                    .enumerate()
                    .map(|(x, y)| [x as f64, *y])
                    .collect();
                p.line(
                    egui_plot::Line::new(name.clone(), pts)
                        .color(PLOT_COLORS[i % PLOT_COLORS.len()]),
                );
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
                    let auto = cur == project::AUTO_BOARD;
                    let shown = if auto { "Auto-selecionar" } else { boards::board(&cur).name };
                    egui::ComboBox::from_id_salt("wiz_board").selected_text(shown).width(240.0).show_ui(ui, |ui| {
                        if ui.selectable_label(auto, "Auto-selecionar (a placa que você conectar)").clicked() {
                            self.wizard.board = project::AUTO_BOARD.into();
                            let l = self.wizard.lang.filter(|l| AUTO_LANGS.contains(l)).unwrap_or(Lang::C);
                            self.wizard.lang = Some(l);
                            self.wizard.file = project::default_name(project::AUTO_BOARD, l).into();
                        }
                        ui.separator();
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
                        let langs = if self.wizard.board == project::AUTO_BOARD { AUTO_LANGS } else { boards::board(&self.wizard.board).langs };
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
                    ui.label("Salvar em");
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
                if self.wizard.board == project::AUTO_BOARD {
                    ui.label(RichText::new("Sem placa definida: a IDE usa a placa que estiver conectada (ou a escolhida na barra de baixo).").color(TEXT_DIM).small());
                }
                if self.wizard.board == "pic18f4550" {
                    ui.label(RichText::new("PIC18F4550: compila com XC8 e grava pelo bootloader HID (mikroE).").color(TEXT_DIM).small());
                }
                ui.label(RichText::new(format!("O projeto é a pasta {}.alf, com o código e os arquivos gerados (.bin, .hex) dentro.", self.wizard.name.trim())).color(TEXT_DIM).small());
                if self.wizard.lang == Some(Lang::Ino) {
                    ui.label(RichText::new("O sketch fica em <nome>.alf/<arquivo>/<arquivo>.ino, como o arduino-cli exige.").color(TEXT_DIM).small());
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
            egui::Window::new("Ir para linha")
                .open(&mut open)
                .collapsible(false)
                .resizable(false)
                .show(ctx, |ui| {
                    let r = ui.text_edit_singleline(&mut self.goto_text);
                    r.request_focus();
                    if (r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)))
                        || ui.button("Ir").clicked()
                    {
                        go = true;
                    }
                });
            if go {
                if let (Ok(n), Some(d)) = (
                    self.goto_text.trim().parse::<usize>(),
                    self.docs.get_mut(self.active),
                ) {
                    d.goto_line = Some(n);
                }
                self.goto_open = false;
            } else if !open || ctx.input(|i| i.key_pressed(Key::Escape)) {
                self.goto_open = false;
            }
        }

        if self.settings_open {
            let mut open = true;
            egui::Window::new("Configurações")
                .open(&mut open)
                .collapsible(false)
                .show(ctx, |ui| {
                    egui::Grid::new("cfg")
                        .num_columns(2)
                        .spacing([12.0, 8.0])
                        .show(ui, |ui| {
                            ui.label("Fonte do editor");
                            ui.add(
                                egui::Slider::new(&mut self.settings.font_size, 9.0..=28.0)
                                    .step_by(1.0),
                            );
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
                                format!(
                                    "0x{:04X} (lido do bootloader)",
                                    self.settings.pic_hid_bootstart
                                )
                            } else {
                                "0x6300 (padrão; lido na primeira conexão)".into()
                            });
                            ui.end_row();
                            ui.label("FPGA");
                            ui.checkbox(
                                &mut self.settings.fpga_flash,
                                "Gravar na flash (senão, só SRAM)",
                            );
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
            egui::Window::new("Ferramentas instaladas")
                .open(&mut open)
                .collapsible(false)
                .show(ctx, |ui| {
                    let row = |ui: &mut egui::Ui, name: &str, what: &str, p: Option<PathBuf>| {
                        let (mark, col) = if p.is_some() {
                            ("✔", TERM_OK)
                        } else {
                            ("✘", TERM_ERR)
                        };
                        ui.label(RichText::new(mark).color(col));
                        ui.label(RichText::new(name).strong());
                        ui.label(RichText::new(what).color(TEXT_DIM));
                        ui.label(
                            RichText::new(
                                p.map(|p| p.display().to_string())
                                    .unwrap_or_else(|| "não encontrado".into()),
                            )
                            .small()
                            .color(TEXT_DIM),
                        );
                        ui.end_row();
                    };
                    egui::Grid::new("tools")
                        .num_columns(4)
                        .spacing([10.0, 6.0])
                        .show(ui, |ui| {
                            row(ui, "xc8-cc", "Compilador XC8 (PIC18)", xc8::find_xc8());
                            row(
                                ui,
                                "arduino-cli",
                                "ESP32 / UNO R4",
                                tools::arduino_cli(&self.settings.arduino_cli_path),
                            );
                            row(
                                ui,
                                "mpremote",
                                "MicroPython (Pico, ESP32)",
                                tools::pip_tool("mpremote"),
                            );
                            row(ui, "esptool", "Gravação ESP32", tools::pip_tool("esptool"));
                            row(ui, "black", "Formatar Python", tools::pip_tool("black"));
                            row(ui, "gcc", "Verificar C local", runner::which("gcc"));
                            row(
                                ui,
                                "python",
                                "Executar / verificar Python",
                                runner::which(if cfg!(windows) { "python" } else { "python3" }),
                            );
                            row(ui, "git", "Git (somente leitura)", runner::which("git"));
                            for (n, p) in fpga::find_tools() {
                                row(ui, n, "FPGA Tang Nano 9K", p);
                            }
                        });
                    ui.label(
                        RichText::new(format!(
                            "Bootloader HID do PIC: {}",
                            if self.det.hid.is_some() {
                                "detectado"
                            } else {
                                "não conectado"
                            }
                        ))
                        .color(TEXT_DIM),
                    );
                });
            if !open {
                self.tools_open = false;
            }
        }

        if self.libs_open {
            self.libraries_window(ctx);
        }
        if self.bm.open {
            self.board_manager_window(ctx);
        }
        self.device_confirm(ctx);
        if self.help_open {
            self.help_window(ctx);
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

        if let Some(c) = self
            .confirm
            .as_ref()
            .filter(|c| !matches!(c, Confirm::DeleteProject(_)))
        {
            let msg = match c {
                Confirm::CloseTab(i) => format!(
                    "{} tem alterações não salvas.",
                    self.docs.get(*i).map(|d| d.title()).unwrap_or_default()
                ),
                Confirm::CloseProject(i) => format!(
                    "O projeto {} tem arquivos com alterações não salvas.",
                    self.tab_title(*i)
                ),
                Confirm::Quit => "Há arquivos com alterações não salvas.".into(),
                Confirm::DeleteProject(_) => String::new(),
            };
            let mut choice = 0;
            egui::Modal::new(egui::Id::unique("confirm")).show(ctx, |ui| {
                ui.label(RichText::new(msg).color(TEXT_WHITE));
                ui.horizontal(|ui| {
                    if ui
                        .add(
                            egui::Button::new(RichText::new("Salvar").color(TEXT_WHITE))
                                .fill(ACCENT),
                        )
                        .clicked()
                    {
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
                    (Confirm::CloseProject(i), 1) => {
                        self.switch_tab(i);
                        self.save_all();
                        if !self.tab_dirty(i) {
                            self.close_proj_tab(i, true);
                        }
                    }
                    (Confirm::CloseProject(i), 2) => self.close_proj_tab(i, true),
                    (Confirm::Quit, 1) => {
                        self.save_everything();
                        if !self.any_dirty() {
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

    /// Insere o #include depois dos outros includes (ou no topo do código).
    fn insert_include(&mut self, line: &str) {
        let Some(d) = self.docs.get_mut(self.active) else {
            self.log("Abra um arquivo para adicionar a biblioteca.", Kind::Warn);
            return;
        };
        if d.text.contains(line) {
            return;
        }
        // Python: depois dos outros import; C: depois dos outros #include.
        let py = line.starts_with("import ") || line.starts_with("from ");
        let mut pos = 0;
        let mut off = 0;
        for l in d.text.split_inclusive('\n') {
            off += l.len();
            let t = l.trim_start();
            let hit = if py {
                (t.starts_with("import ") || t.starts_with("from ")) && l.starts_with(t)
            } else {
                t.starts_with("#include")
            };
            if hit {
                pos = off;
            }
        }
        if pos == 0 {
            // depois do cabeçalho de comentários
            let mut o = 0;
            for l in d.text.split_inclusive('\n') {
                let t = l.trim_start();
                if t.starts_with("//")
                    || t.starts_with("/*")
                    || t.starts_with('*')
                    || t.is_empty()
                    || (py && (t.starts_with('#') || t.starts_with("\"\"\"")))
                {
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
    egui::ScrollArea::both()
        .id_salt(id)
        .auto_shrink([false, false])
        .stick_to_bottom(true)
        .show_rows(ui, 16.0, lines.len(), |ui, range| {
            for l in &lines[range] {
                let r = ui.add(
                    egui::Label::new(
                        RichText::new(&l.text)
                            .monospace()
                            .size(12.0)
                            .color(kind_color(l.kind)),
                    )
                    .sense(egui::Sense::click())
                    .extend(),
                );
                if r.double_clicked() || (r.clicked() && l.to_errors) {
                    *jump = Some(l.text.clone());
                }
            }
        });
}

fn completions_for(text: &str, syntax: Syntax, prefix: &str) -> Vec<(String, String)> {
    let p = prefix.to_lowercase();
    let mut out: Vec<(String, String)> = vec![];
    for s in snippets::SNIPPETS {
        if s.key.starts_with(&p) {
            out.push((s.key.to_string(), format!("snippet · {}", s.desc)));
        }
    }
    let list = if syntax == Syntax::Python {
        snippets::PY_COMPLETIONS
    } else {
        snippets::C_COMPLETIONS
    };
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
