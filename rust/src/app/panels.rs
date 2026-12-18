//! Abas novas do painel de baixo, como na versão PyQt6: Shell (python -i), Debugger (pdb) e
//! Dispositivo (arquivos da placa MicroPython), mais as sugestões da IA enquanto digita.
use super::*;
use crate::look::hex;
use alpha_ide::core::devfs;
use alpha_ide::core::interactive::{self, Interactive, Out};
use eframe::egui::{Stroke, vec2};

const MAX_LINES: usize = 3000;

fn push(lines: &mut Vec<Line>, text: impl Into<String>, kind: Kind) {
    lines.push(Line::new(text, kind));
    if lines.len() > MAX_LINES {
        let n = lines.len() - MAX_LINES;
        lines.drain(..n);
    }
}

fn console(ui: &mut egui::Ui, id: &str, lines: &[Line], height: f32) {
    let font = FontId::monospace(12.5);
    let row_h = ui.fonts_mut(|f| f.row_height(&font)) + 1.0;
    egui::ScrollArea::both()
        .id_salt(id)
        .max_height(height)
        .min_scrolled_height(8.0)
        .auto_shrink([false, false])
        .stick_to_bottom(true)
        .show_rows(ui, row_h, lines.len(), |ui, range| {
            for l in &lines[range] {
                ui.add(
                    egui::Label::new(
                        RichText::new(&l.text)
                            .font(font.clone())
                            .color(kind_color(l.kind)),
                    )
                    .extend(),
                );
            }
        });
}

fn small_button(ui: &mut egui::Ui, text: &str, enabled: bool) -> egui::Response {
    ui.add_enabled(
        enabled,
        egui::Button::new(RichText::new(text).size(11.5))
            .fill(hex(0x1c1c1c))
            .stroke(Stroke::new(1.0, hex(0x2c2c2c)))
            .corner_radius(4.0)
            .min_size(vec2(0.0, 24.0)),
    )
}

// ───────────────────────────── Shell ─────────────────────────────

#[derive(Default)]
pub(super) struct ShellUi {
    proc: Option<Interactive>,
    lines: Vec<Line>,
    input: String,
    history: Vec<String>,
    hist_pos: Option<usize>,
    /// Último prompt visto: ">>> " ou "... " (continuação de bloco).
    cont: bool,
    started: bool,
    focus: bool,
}

// ───────────────────────────── Debugger ─────────────────────────────

#[derive(Default)]
pub(super) struct DebugUi {
    proc: Option<Interactive>,
    #[allow(dead_code)]
    file: Option<PathBuf>,
    lines: Vec<Line>,
    vars: Vec<(String, String, String)>,
    visited: Vec<String>,
    expr: String,
    at: Option<(PathBuf, usize)>,
    /// Pedido de variáveis em andamento (a resposta "@@VARS" não aparece no console).
    asked_vars: bool,
    /// O pdb está parado esperando um comando.
    ready: bool,
}

// ───────────────────────────── Dispositivo ─────────────────────────────

pub(super) struct DeviceUi {
    tx: Sender<devfs::Reply>,
    rx: Receiver<devfs::Reply>,
    cwd: String,
    entries: Vec<devfs::Entry>,
    sel_remote: Option<usize>,
    sel_local: Option<PathBuf>,
    busy: bool,
    status: String,
    loaded_for: Option<String>,
    new_dir: String,
}

impl Default for DeviceUi {
    fn default() -> Self {
        let (tx, rx) = unbounded();
        DeviceUi {
            tx,
            rx,
            cwd: "/".into(),
            entries: vec![],
            sel_remote: None,
            sel_local: None,
            busy: false,
            status: String::new(),
            loaded_for: None,
            new_dir: String::new(),
        }
    }
}

// ───────────────────────────── IA enquanto digita ─────────────────────────────

/// Texto cinza depois do cursor; Tab aceita, Esc descarta.
pub(super) struct Ghost {
    pub uid: u64,
    pub at: usize,
    pub text: String,
}

pub(super) struct InlineAi {
    tx: Sender<(u64, Result<String, String>)>,
    rx: Receiver<(u64, Result<String, String>)>,
    seq: u64,
    last_hash: u64,
    last_edit: Option<Instant>,
    /// (seq, uid, cursor) do pedido em andamento.
    asked: Option<(u64, u64, usize)>,
    /// Ctrl+Shift+Space: pede agora, mesmo no meio da linha.
    manual: bool,
    pub status: String,
    /// Quando o Ollama falha: não pede sozinho até esse instante (o pedido manual continua valendo).
    down_until: Option<Instant>,
    status_at: Option<Instant>,
}

impl Default for InlineAi {
    fn default() -> Self {
        let (tx, rx) = unbounded();
        InlineAi {
            tx,
            rx,
            seq: 0,
            last_hash: 0,
            last_edit: None,
            asked: None,
            manual: false,
            status: String::new(),
            down_until: None,
            status_at: None,
        }
    }
}

const INLINE_DEBOUNCE: Duration = Duration::from_millis(1400);

impl AlphaApp {
    pub(super) fn panels_tick(&mut self, ctx: &egui::Context) {
        self.shell_pump();
        self.debug_pump();
        self.device_pump();
        self.inline_tick(ctx);
        if self.shell.proc.is_some()
            || self.dbg.proc.is_some()
            || self.dev.busy
            || self.inline.asked.is_some()
        {
            ctx.request_repaint_after(Duration::from_millis(80));
        }
    }

    pub(super) fn device_visible(&self) -> bool {
        let python = match self.active_doc() {
            Some(d) => d.syntax == Syntax::Python,
            None => self.board().default_lang == Lang::Python,
        };
        python && devfs::is_micropython_board(&self.settings.board_id)
    }

    // ───────────── Shell ─────────────

    fn shell_start(&mut self) {
        let py = tools::python_exe();
        let cwd = self.settings.project_dir.clone();
        match Interactive::spawn(&py, &["-i", "-u", "-q"], cwd.as_deref()) {
            Ok(p) => {
                self.shell.proc = Some(p);
                push(
                    &mut self.shell.lines,
                    format!("Python ({py}) — Enter executa, ↑↓ histórico, Ctrl+L limpa"),
                    Kind::Muted,
                );
            }
            Err(e) => push(
                &mut self.shell.lines,
                format!("Não consegui abrir o Python: {e}. Instale o Python 3 e deixe-o no PATH."),
                Kind::Err,
            ),
        }
        self.shell.started = true;
    }

    fn shell_pump(&mut self) {
        let Some(p) = &mut self.shell.proc else {
            return;
        };
        let mut ended = None;
        while let Ok(o) = p.rx.try_recv() {
            match o {
                Out::Line(l) => {
                    let mut rest = l.as_str();
                    // Prompts no começo da linha: guardam o estado e somem da tela.
                    loop {
                        if let Some(r) = rest.strip_prefix(">>> ") {
                            self.shell.cont = false;
                            rest = r;
                        } else if let Some(r) = rest.strip_prefix("... ") {
                            self.shell.cont = true;
                            rest = r;
                        } else {
                            break;
                        }
                    }
                    if !rest.is_empty() {
                        let kind = if rest.starts_with("Traceback") || rest.contains("Error:") {
                            Kind::Err
                        } else {
                            Kind::Normal
                        };
                        push(&mut self.shell.lines, rest, kind);
                    }
                }
                Out::Exit(c) => ended = Some(c),
            }
        }
        if ended.is_none() {
            ended = p.exited();
        }
        if let Some(c) = ended {
            self.shell.proc = None;
            push(
                &mut self.shell.lines,
                format!(
                    "Shell encerrado ({}) — reiniciando.",
                    c.map(|c| c.to_string()).unwrap_or("-".into())
                ),
                Kind::Muted,
            );
            self.shell.started = false;
        }
    }

    pub(super) fn shell_tab(&mut self, ui: &mut egui::Ui) {
        if !self.shell.started && self.shell.proc.is_none() {
            self.shell_start();
        }
        let input_h = 30.0;
        ui.horizontal(|ui| {
            if small_button(ui, "Limpar", true)
                .on_hover_text("Ctrl+L")
                .clicked()
            {
                self.shell.lines.clear();
            }
            if small_button(ui, "Reiniciar", true)
                .on_hover_text("Fecha e abre o Python de novo (interrompe o que estiver rodando)")
                .clicked()
            {
                self.shell.proc = None;
                self.shell.started = false;
                push(&mut self.shell.lines, "Reiniciando…", Kind::Muted);
            }
        });
        let h = (ui.available_height() - input_h - 4.0).max(30.0);
        console(ui, "shell_console", &self.shell.lines, h);
        ui.horizontal(|ui| {
            let prompt = if self.shell.cont { "..." } else { ">>>" };
            ui.label(
                RichText::new(prompt)
                    .font(FontId::monospace(12.5))
                    .color(ACCENT_TEXT),
            );
            let id = egui::Id::unique("shell_input");
            let focused = ui.ctx().memory(|m| m.has_focus(id));
            if focused {
                let (up, down, clear) = ui.input_mut(|i| {
                    (
                        i.consume_key(Modifiers::NONE, Key::ArrowUp),
                        i.consume_key(Modifiers::NONE, Key::ArrowDown),
                        i.consume_key(Modifiers::COMMAND, Key::L),
                    )
                });
                if clear {
                    self.shell.lines.clear();
                }
                let n = self.shell.history.len();
                if up && n > 0 {
                    let i = self.shell.hist_pos.map_or(n - 1, |i| i.saturating_sub(1));
                    self.shell.hist_pos = Some(i);
                    self.shell.input = self.shell.history[i].clone();
                }
                if down {
                    match self.shell.hist_pos {
                        Some(i) if i + 1 < n => {
                            self.shell.hist_pos = Some(i + 1);
                            self.shell.input = self.shell.history[i + 1].clone();
                        }
                        _ => {
                            self.shell.hist_pos = None;
                            self.shell.input.clear();
                        }
                    }
                }
            }
            let r = ui.add(
                TextEdit::singleline(&mut self.shell.input)
                    .id(id)
                    .font(FontId::monospace(12.5))
                    .desired_width(f32::INFINITY)
                    .hint_text("comando Python")
                    .background_color(hex(0x141414)),
            );
            if self.shell.focus {
                r.request_focus();
                self.shell.focus = false;
            }
            if r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)) {
                let line = std::mem::take(&mut self.shell.input);
                let prompt = if self.shell.cont { "... " } else { ">>> " };
                push(&mut self.shell.lines, format!("{prompt}{line}"), Kind::Info);
                if !line.trim().is_empty() && self.shell.history.last() != Some(&line) {
                    self.shell.history.push(line.clone());
                }
                self.shell.hist_pos = None;
                if let Some(p) = &mut self.shell.proc {
                    p.send(&format!("{line}\n"));
                }
                self.shell.focus = true;
            }
        });
    }

    // ───────────── Debugger ─────────────

    /// F6 / Depurar: roda o arquivo Python aberto no pdb.
    pub(super) fn debug_start(&mut self) {
        self.show_bottom = true;
        self.bottom_tab = BottomTab::Debugger;
        let Some(file) = self.active_file_saved() else {
            return;
        };
        if Syntax::for_path(&file) != Syntax::Python {
            push(
                &mut self.dbg.lines,
                "O depurador passo a passo roda arquivos Python (.py) no computador. Abra um .py e tente de novo.",
                Kind::Warn,
            );
            return;
        }
        self.debug_stop();
        let py = tools::python_exe();
        let path = file.display().to_string();
        match Interactive::spawn(&py, &["-m", "pdb", &path], file.parent()) {
            Ok(p) => {
                self.dbg = DebugUi {
                    proc: Some(p),
                    file: Some(file.clone()),
                    lines: std::mem::take(&mut self.dbg.lines),
                    ..Default::default()
                };
                push(
                    &mut self.dbg.lines,
                    format!(
                        "$ python -m pdb {}",
                        file.file_name().unwrap_or_default().to_string_lossy()
                    ),
                    Kind::Info,
                );
            }
            Err(e) => push(
                &mut self.dbg.lines,
                format!("Não consegui abrir o Python: {e}"),
                Kind::Err,
            ),
        }
    }

    pub(super) fn debug_stop(&mut self) {
        if let Some(mut p) = self.dbg.proc.take() {
            p.send("q\n");
            p.kill();
        }
        self.dbg.at = None;
        self.dbg.ready = false;
        for d in self.docs.iter_mut() {
            d.debug_line = None;
        }
    }

    pub(super) fn shell_stop(&mut self) {
        if let Some(mut p) = self.shell.proc.take() {
            p.kill();
        }
    }

    pub(super) fn dbg_running(&self) -> bool {
        self.dbg.proc.is_some()
    }

    pub(super) fn dbg_ready(&self) -> bool {
        self.dbg.proc.is_some() && self.dbg.ready
    }

    pub(super) fn debug_cmd(&mut self, cmd: &str) {
        if self.dbg_ready() {
            self.debug_send(cmd);
        }
    }

    fn debug_send(&mut self, cmd: &str) {
        if let Some(p) = &mut self.dbg.proc {
            push(&mut self.dbg.lines, format!("(Pdb) {cmd}"), Kind::Muted);
            p.send(&format!("{cmd}\n"));
            self.dbg.ready = false;
        }
    }

    fn debug_pump(&mut self) {
        let Some(p) = &mut self.dbg.proc else { return };
        let mut ended = None;
        let mut moved: Option<(PathBuf, usize)> = None;
        let mut prompt = false;
        while let Ok(o) = p.rx.try_recv() {
            match o {
                Out::Line(l) => {
                    let mut rest = l.as_str();
                    while let Some(r) = rest.strip_prefix("(Pdb) ") {
                        rest = r;
                        prompt = true;
                    }
                    if l.trim_end() == "(Pdb)" {
                        prompt = true;
                        continue;
                    }
                    if rest.is_empty() {
                        continue;
                    }
                    if let Some(v) = interactive::parse_vars(rest) {
                        self.dbg.vars = v;
                        continue;
                    }
                    if let Some((f, n)) = interactive::pdb_location(rest) {
                        moved = Some((PathBuf::from(f), n));
                        let name = moved
                            .as_ref()
                            .map(|(f, _)| {
                                f.file_name()
                                    .unwrap_or_default()
                                    .to_string_lossy()
                                    .into_owned()
                            })
                            .unwrap_or_default();
                        self.dbg.visited.push(format!("{name} : linha {n}"));
                        if self.dbg.visited.len() > 20 {
                            self.dbg.visited.remove(0);
                        }
                        continue;
                    }
                    let kind = if rest.starts_with("Traceback") || rest.contains("Error") {
                        Kind::Err
                    } else if rest.starts_with("-> ") {
                        Kind::Info
                    } else {
                        Kind::Normal
                    };
                    if rest.contains("The program finished") {
                        push(
                            &mut self.dbg.lines,
                            "O programa terminou. Clique em ▶ Iniciar para rodar de novo.",
                            Kind::Ok,
                        );
                    } else {
                        push(&mut self.dbg.lines, rest, kind);
                    }
                }
                Out::Exit(c) => ended = Some(c),
            }
        }
        if ended.is_none() {
            ended = p.exited();
        }
        if let Some((f, n)) = moved {
            self.dbg.at = Some((f.clone(), n));
            self.dbg.asked_vars = false;
            self.show_debug_line(&f, n);
        }
        if prompt {
            self.dbg.ready = true;
            // Parou: pede as variáveis locais (resposta "@@VARS", fora do console).
            if !self.dbg.asked_vars {
                if let Some(p) = &mut self.dbg.proc {
                    p.send(interactive::PDB_VARS);
                    self.dbg.asked_vars = true;
                    self.dbg.ready = false;
                }
            }
        }
        if ended.is_some() {
            self.dbg.proc = None;
            push(&mut self.dbg.lines, "Depuração terminada.", Kind::Muted);
            self.debug_stop();
        }
    }

    fn show_debug_line(&mut self, f: &Path, n: usize) {
        if !f.is_file() {
            return;
        }
        for d in self.docs.iter_mut() {
            d.debug_line = None;
        }
        self.open_path(f);
        if let Some(d) = self.docs.get_mut(self.active) {
            d.debug_line = Some(n);
            d.goto_line = Some(n);
        }
    }

    pub(super) fn debugger_tab(&mut self, ui: &mut egui::Ui) {
        let running = self.dbg.proc.is_some();
        let ready = running && self.dbg.ready;
        ui.horizontal(|ui| {
            if small_button(ui, "▶ Iniciar", true)
                .on_hover_text("Roda o arquivo .py aberto no depurador (F6)")
                .clicked()
            {
                self.debug_start();
            }
            for (label, cmd, tip) in [
                ("→ Próximo", "n", "Executa a linha e para na próxima (F10)"),
                ("↓ Entrar", "s", "Entra na função chamada (F11)"),
                ("↑ Sair", "r", "Roda até sair da função atual (Shift+F11)"),
                (
                    "⏩ Continuar",
                    "c",
                    "Roda até o próximo ponto de parada (F5)",
                ),
            ] {
                if small_button(ui, label, ready).on_hover_text(tip).clicked() {
                    self.debug_send(cmd);
                }
            }
            if small_button(ui, "■ Parar", running).clicked() {
                self.debug_stop();
                push(&mut self.dbg.lines, "Depuração parada.", Kind::Muted);
            }
            ui.add_space(8.0);
            let line = self
                .active_doc()
                .map(|d| edit::line_col(&d.text, d.cursor.1).0)
                .unwrap_or(1);
            if small_button(ui, &format!("● Parar na linha {line}"), ready)
                .on_hover_text("Cria um ponto de parada na linha do cursor")
                .clicked()
            {
                if let Some(path) = self.active_doc().and_then(|d| d.path.clone()) {
                    self.debug_send(&format!("b {}:{line}", path.display()));
                }
            }
        });
        ui.add_space(4.0);
        // Altura que sobra para console/variáveis, descontando botões, rótulos e a linha
        // de expressão (medido: ~104 px). Passar disso faz o painel de baixo crescer sozinho.
        let h = (ui.available_height() - 48.0).max(16.0);
        ui.horizontal_top(|ui| {
            let w = ui.available_width();
            ui.vertical(|ui| {
                ui.set_width(w * 0.55);
                console(ui, "dbg_console", &self.dbg.lines, h);
            });
            // Linha divisória com a altura do console (ui.separator() ocuparia toda a altura
            // restante e empurraria a linha de expressão para fora do painel).
            let (sep, _) = ui.allocate_exact_size(vec2(9.0, h), egui::Sense::hover());
            ui.painter().vline(
                sep.center().x,
                sep.y_range(),
                Stroke::new(1.0, hex(0x2a2a2a)),
            );
            ui.vertical(|ui| {
                // Variáveis e linhas visitadas numa coluna só, que rola junto.
                egui::ScrollArea::vertical()
                    .id_salt("dbg_side")
                    .max_height(h)
                    .min_scrolled_height(8.0)
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        ui.label(RichText::new("Variáveis").size(11.0).color(TEXT_DIM));
                        egui::Grid::new("dbg_vars_grid")
                            .striped(true)
                            .num_columns(3)
                            .spacing([12.0, 2.0])
                            .show(ui, |ui| {
                                for (head, c) in [
                                    ("Variável", TEXT_DIM),
                                    ("Tipo", TEXT_DIM),
                                    ("Valor", TEXT_DIM),
                                ] {
                                    ui.label(RichText::new(head).size(10.5).color(c));
                                }
                                ui.end_row();
                                for (n, t, v) in &self.dbg.vars {
                                    ui.label(
                                        RichText::new(n).monospace().size(11.5).color(SYN_INC),
                                    );
                                    ui.label(
                                        RichText::new(t).monospace().size(11.5).color(SYN_TYPE),
                                    );
                                    ui.add(
                                        egui::Label::new(
                                            RichText::new(v)
                                                .monospace()
                                                .size(11.5)
                                                .color(TEXT_MAIN),
                                        )
                                        .truncate(),
                                    );
                                    ui.end_row();
                                }
                            });
                        ui.add_space(6.0);
                        ui.label(
                            RichText::new("Linhas por onde passou")
                                .size(11.0)
                                .color(TEXT_DIM),
                        );
                        let n = self.dbg.visited.len();
                        for s in &self.dbg.visited[n.saturating_sub(30)..] {
                            ui.label(RichText::new(s).monospace().size(11.0).color(TEXT_MAIN));
                        }
                    });
            });
        });
        ui.horizontal(|ui| {
            let r = ui.add_enabled(
                ready,
                TextEdit::singleline(&mut self.dbg.expr)
                    .hint_text("Avaliar expressão… (Enter)")
                    .font(FontId::monospace(12.0))
                    .desired_width(f32::INFINITY),
            );
            if r.lost_focus()
                && ui.input(|i| i.key_pressed(Key::Enter))
                && !self.dbg.expr.trim().is_empty()
            {
                let e = std::mem::take(&mut self.dbg.expr);
                self.debug_send(&format!("p {e}"));
                r.request_focus();
            }
        });
    }

    /// Teclas do depurador (como no PyQt6: F5, F10, F11, Shift+F11).
    pub(super) fn debug_keys(&mut self, ctx: &egui::Context) {
        if self.dbg.proc.is_none() || !self.dbg.ready {
            return;
        }
        let cmd = ctx.input_mut(|i| {
            if i.consume_key(Modifiers::SHIFT, Key::F11) {
                Some("r")
            } else if i.consume_key(Modifiers::NONE, Key::F10) {
                Some("n")
            } else if i.consume_key(Modifiers::NONE, Key::F11) {
                Some("s")
            } else if i.consume_key(Modifiers::NONE, Key::F5) {
                Some("c")
            } else {
                None
            }
        });
        if let Some(c) = cmd {
            self.debug_send(c);
        }
    }

    // ───────────── Dispositivo ─────────────

    fn device_port(&self) -> Option<String> {
        self.port.clone().or_else(|| {
            let id = self.settings.board_id.as_str();
            self.det
                .ports
                .iter()
                .find(|p| p.board_id == Some(id))
                .map(|p| p.name.clone())
        })
    }

    fn device_op(&mut self, op: devfs::Op) {
        let Some(port) = self.device_port() else {
            self.dev.status = "Nenhuma placa conectada. Conecte a placa pelo USB.".into();
            return;
        };
        // A porta não pode estar aberta no monitor serial ao mesmo tempo.
        if self.serial.as_ref().is_some_and(|s| s.port == port) {
            self.serial = None;
            self.log(
                format!("Monitor serial fechado para usar {port} na aba Dispositivo."),
                Kind::Muted,
            );
        }
        self.dev.busy = true;
        self.dev.status = "Falando com a placa…".into();
        devfs::start(port, op, self.dev.tx.clone());
    }

    fn device_refresh(&mut self) {
        let dir = self.dev.cwd.clone();
        self.device_op(devfs::Op::List(dir));
    }

    fn device_pump(&mut self) {
        let mut refresh = false;
        while let Ok(r) = self.dev.rx.try_recv() {
            self.dev.busy = false;
            match r {
                devfs::Reply::Listed(dir, entries) => {
                    self.dev.cwd = dir;
                    self.dev.status = format!("{} itens em {}", entries.len(), self.dev.cwd);
                    self.dev.entries = entries;
                    self.dev.sel_remote = None;
                }
                devfs::Reply::Done(msg) => {
                    self.dev.status = msg.clone();
                    self.log(msg, Kind::Ok);
                    refresh = true;
                }
                devfs::Reply::Failed(msg) => {
                    self.dev.status = msg.clone();
                    self.log(msg, Kind::Err);
                }
            }
        }
        if refresh {
            self.device_refresh();
            self.sketch_cache = None;
        }
    }

    pub(super) fn device_tab(&mut self, ui: &mut egui::Ui) {
        let port = self.device_port();
        let key = format!("{:?}", port);
        if port.is_some() && self.dev.loaded_for.as_deref() != Some(&key) && !self.dev.busy {
            self.dev.loaded_for = Some(key);
            self.device_refresh();
        }
        let busy = self.dev.busy;
        let local_dir = self.settings.project_dir.clone();
        ui.horizontal(|ui| {
            ui.label(
                RichText::new(format!(
                    "Placa: {}",
                    port.as_deref().unwrap_or("não conectada")
                ))
                .size(11.5)
                .color(TEXT_DIM),
            );
            ui.add_space(8.0);
            if small_button(ui, "↻ Atualizar", port.is_some() && !busy).clicked() {
                self.device_refresh();
            }
            if busy {
                ui.spinner();
            }
            ui.label(RichText::new(&self.dev.status).size(11.0).color(TEXT_DIM));
        });
        ui.add_space(4.0);
        let h = ui.available_height() - 16.0;
        let mut send: Option<PathBuf> = None;
        let mut action: Option<devfs::Op> = None;
        let mut go_dir: Option<String> = None;
        ui.horizontal_top(|ui| {
            let w = (ui.available_width() - 90.0) / 2.0;
            // Projeto (computador)
            ui.vertical(|ui| {
                ui.set_width(w);
                ui.label(
                    RichText::new("Projeto (computador)")
                        .size(11.0)
                        .color(TEXT_DIM),
                );
                egui::Frame::new()
                    .fill(hex(0x121212))
                    .stroke(Stroke::new(1.0, hex(0x262626)))
                    .inner_margin(4)
                    .show(ui, |ui| {
                        egui::ScrollArea::vertical()
                            .id_salt("dev_local")
                            .max_height((h - 30.0).max(8.0))
                            .min_scrolled_height(8.0)
                            .auto_shrink([false, false])
                            .show(ui, |ui| {
                                let files: Vec<PathBuf> = local_dir
                                    .as_ref()
                                    .and_then(|d| std::fs::read_dir(d).ok())
                                    .map(|rd| {
                                        let mut v: Vec<PathBuf> = rd
                                            .flatten()
                                            .map(|e| e.path())
                                            .filter(|p| {
                                                let n = p
                                                    .file_name()
                                                    .unwrap_or_default()
                                                    .to_string_lossy();
                                                !n.starts_with('.')
                                                    && n != "build"
                                                    && n != "__pycache__"
                                                    && n != "projeto.json"
                                            })
                                            .collect();
                                        v.sort();
                                        v
                                    })
                                    .unwrap_or_default();
                                if files.is_empty() {
                                    ui.label(
                                        RichText::new("Abra um projeto para ver os arquivos.")
                                            .size(11.0)
                                            .color(TEXT_MUTED),
                                    );
                                }
                                for f in files {
                                    let name = f
                                        .file_name()
                                        .unwrap_or_default()
                                        .to_string_lossy()
                                        .into_owned();
                                    let label = if f.is_dir() {
                                        format!("📁 {name}")
                                    } else {
                                        format!("📄 {name}")
                                    };
                                    let sel = self.dev.sel_local.as_ref() == Some(&f);
                                    let r = ui.selectable_label(
                                        sel,
                                        RichText::new(label).monospace().size(11.5),
                                    );
                                    if r.clicked() {
                                        self.dev.sel_local = Some(f.clone());
                                    }
                                    if r.double_clicked() {
                                        send = Some(f);
                                    }
                                }
                            });
                    });
            });
            // Botões do meio
            ui.vertical(|ui| {
                ui.set_width(80.0);
                ui.add_space(20.0);
                // Rola se o painel estiver baixo, em vez de esticar o painel de baixo.
                egui::ScrollArea::vertical()
                    .id_salt("dev_mid")
                    .max_height((h - 20.0).max(8.0))
                    .min_scrolled_height(8.0)
                    .auto_shrink([false, true])
                    .show(ui, |ui| {
                        let can = port.is_some() && !busy;
                        if small_button(ui, "Enviar →", can && self.dev.sel_local.is_some())
                            .on_hover_text(
                                "Copia o arquivo do projeto para a pasta aberta na placa",
                            )
                            .clicked()
                        {
                            send = self.dev.sel_local.clone();
                        }
                        let sel = self
                            .dev
                            .sel_remote
                            .and_then(|i| self.dev.entries.get(i))
                            .cloned();
                        if small_button(
                            ui,
                            "← Baixar",
                            can && sel.as_ref().is_some_and(|e| !e.dir) && local_dir.is_some(),
                        )
                        .on_hover_text("Copia o arquivo da placa para a pasta do projeto")
                        .clicked()
                        {
                            if let (Some(e), Some(d)) = (&sel, &local_dir) {
                                action = Some(devfs::Op::Receive(e.path.clone(), d.clone()));
                            }
                        }
                        if small_button(ui, "Apagar", can && sel.is_some())
                            .on_hover_text("Apaga da placa (pede confirmação)")
                            .clicked()
                        {
                            if let Some(e) = &sel {
                                self.confirm_device_delete = Some(e.clone());
                            }
                        }
                        ui.add_space(8.0);
                        ui.add(
                            TextEdit::singleline(&mut self.dev.new_dir)
                                .hint_text("nova pasta")
                                .desired_width(70.0),
                        );
                        if small_button(
                            ui,
                            "Criar pasta",
                            can && !self.dev.new_dir.trim().is_empty(),
                        )
                        .clicked()
                        {
                            let name = std::mem::take(&mut self.dev.new_dir);
                            action = Some(devfs::Op::Mkdir(format!(
                                "{}/{}",
                                self.dev.cwd.trim_end_matches('/'),
                                name.trim()
                            )));
                        }
                    });
            });
            // Placa
            ui.vertical(|ui| {
                ui.set_width(w);
                ui.label(
                    RichText::new(format!("Placa  {}", self.dev.cwd))
                        .size(11.0)
                        .color(TEXT_DIM),
                );
                egui::Frame::new()
                    .fill(hex(0x121212))
                    .stroke(Stroke::new(1.0, hex(0x262626)))
                    .inner_margin(4)
                    .show(ui, |ui| {
                        egui::ScrollArea::vertical()
                            .id_salt("dev_remote")
                            .max_height((h - 30.0).max(8.0))
                            .min_scrolled_height(8.0)
                            .auto_shrink([false, false])
                            .show(ui, |ui| {
                                if self.dev.cwd != "/"
                                    && ui
                                        .selectable_label(
                                            false,
                                            RichText::new("📁 ..").monospace().size(11.5),
                                        )
                                        .double_clicked()
                                {
                                    let parent = self
                                        .dev
                                        .cwd
                                        .trim_end_matches('/')
                                        .rsplit_once('/')
                                        .map(|(a, _)| a)
                                        .unwrap_or("");
                                    go_dir = Some(if parent.is_empty() {
                                        "/".into()
                                    } else {
                                        parent.into()
                                    });
                                }
                                for (i, e) in self.dev.entries.iter().enumerate() {
                                    let size =
                                        e.size.map(|s| format!("   {s} B")).unwrap_or_default();
                                    let label = if e.dir {
                                        format!("📁 {}", e.name)
                                    } else {
                                        format!("📄 {}{size}", e.name)
                                    };
                                    let r = ui.selectable_label(
                                        self.dev.sel_remote == Some(i),
                                        RichText::new(label).monospace().size(11.5),
                                    );
                                    if r.clicked() {
                                        self.dev.sel_remote = Some(i);
                                    }
                                    if r.double_clicked() && e.dir {
                                        go_dir = Some(e.path.clone());
                                    }
                                }
                            });
                    });
            });
        });
        if let Some(f) = send {
            let dest = self.dev.cwd.clone();
            self.device_op(devfs::Op::Send(f, dest));
        } else if let Some(op) = action {
            self.device_op(op);
        } else if let Some(d) = go_dir {
            self.device_op(devfs::Op::List(d));
        }
    }

    pub(super) fn device_confirm(&mut self, ctx: &egui::Context) {
        let Some(e) = self.confirm_device_delete.clone() else {
            return;
        };
        let mut close = false;
        let mut go = false;
        egui::Modal::new(egui::Id::unique("dev_delete")).show(ctx, |ui| {
            ui.set_width(340.0);
            ui.label(
                RichText::new(format!("Apagar {} da placa?", e.path))
                    .size(13.0)
                    .strong(),
            );
            ui.label(
                RichText::new(if e.dir {
                    "A pasta e tudo dentro dela saem da placa."
                } else {
                    "O arquivo sai da placa; a cópia do projeto não muda."
                })
                .size(11.5)
                .color(TEXT_DIM),
            );
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if ui.button("Apagar").clicked() {
                    go = true;
                }
                if ui.button("Cancelar").clicked() {
                    close = true;
                }
            });
        });
        if go {
            self.device_op(devfs::Op::Delete(e.path.clone(), e.dir));
        }
        if go || close {
            self.confirm_device_delete = None;
        }
    }

    // ───────────── IA enquanto digita ─────────────

    pub(super) fn inline_request_now(&mut self) {
        self.inline.manual = true;
        self.inline.last_edit = Some(Instant::now() - INLINE_DEBOUNCE);
    }

    fn inline_tick(&mut self, ctx: &egui::Context) {
        // Respostas
        while let Ok((seq, r)) = self.inline.rx.try_recv() {
            let Some((aseq, uid, at)) = self.inline.asked else {
                continue;
            };
            if seq != aseq {
                continue;
            }
            self.inline.asked = None;
            match r {
                Ok(t) if !t.trim().is_empty() => {
                    let still = self
                        .docs
                        .get(self.active)
                        .is_some_and(|d| d.uid == uid && d.cursor == (at, at));
                    if still {
                        self.ghost = Some(Ghost { uid, at, text: t });
                        self.inline.status.clear();
                    }
                }
                Ok(_) => {}
                Err(e) => {
                    log::warn!("sugestão da IA falhou: {e}");
                    self.inline.status = "Sugestão da IA: o Ollama não respondeu (abra o Ollama ou desligue \"IA ao digitar\")".into();
                    self.inline.status_at = Some(Instant::now());
                    self.inline.down_until = Some(Instant::now() + Duration::from_secs(60));
                }
            }
        }
        if self
            .inline
            .status_at
            .is_some_and(|t| t.elapsed() > Duration::from_secs(10))
        {
            self.inline.status.clear();
            self.inline.status_at = None;
        }
        if !(self.settings.ai_inline && self.settings.ai_enabled) || self.on_start() {
            self.ghost = None;
            return;
        }
        let Some(d) = self.docs.get(self.active) else {
            return;
        };
        if !matches!(d.syntax, Syntax::Python | Syntax::C) {
            return;
        }
        let (uid, (a, b)) = (d.uid, d.cursor);
        // A sugestão some quando o cursor sai do lugar.
        if self
            .ghost
            .as_ref()
            .is_some_and(|g| g.uid != uid || g.at != b || a != b)
        {
            self.ghost = None;
        }
        let h = hash_str(&d.text) ^ (b as u64).rotate_left(32);
        if h != self.inline.last_hash {
            self.inline.last_hash = h;
            self.inline.last_edit = Some(Instant::now());
            self.inline.seq += 1;
            self.inline.asked = None;
            if !self.inline.manual {
                self.ghost = None;
            }
        }
        let focused = ctx.memory(|m| m.has_focus(d.editor_id()));
        let Some(t0) = self.inline.last_edit else {
            return;
        };
        if self.ghost.is_some() || self.inline.asked.is_some() || !focused || a != b {
            return;
        }
        let wait = INLINE_DEBOUNCE.saturating_sub(t0.elapsed());
        if !wait.is_zero() {
            ctx.request_repaint_after(wait);
            return;
        }
        // Só no fim da linha (a não ser no pedido manual).
        let bi = edit::byte_of(&d.text, b);
        let at_eol = d.text[bi..]
            .split('\n')
            .next()
            .is_some_and(|rest| rest.trim().is_empty());
        let line_start = edit::line_start(&d.text, bi);
        let line_has_text = !d.text[line_start..bi].trim().is_empty();
        let down = self.inline.down_until.is_some_and(|t| Instant::now() < t);
        if !self.inline.manual && (!at_eol || !line_has_text || down) {
            self.inline.last_edit = None;
            return;
        }
        self.inline.manual = false;
        self.inline.last_edit = None;
        let mut ps = bi.saturating_sub(5000);
        while !d.text.is_char_boundary(ps) {
            ps += 1;
        }
        let mut se = (bi + 1500).min(d.text.len());
        while !d.text.is_char_boundary(se) {
            se -= 1;
        }
        let prefix = d.text[ps..bi].to_string();
        let suffix = d.text[bi..se].to_string();
        self.inline.asked = Some((self.inline.seq, uid, b));
        ai::complete(
            self.settings.ollama_url.clone(),
            self.settings.ollama_model.clone(),
            prefix,
            suffix,
            self.inline.tx.clone(),
            self.inline.seq,
        );
    }

    /// Tab aceita a sugestão; Esc descarta. Devolve a nova posição do cursor se aceitou.
    pub(super) fn ghost_keys(
        &mut self,
        ctx: &egui::Context,
        idx: usize,
        start: usize,
        end: usize,
    ) -> Option<usize> {
        let g = self.ghost.as_ref()?;
        if g.uid != self.docs[idx].uid || g.at != end || start != end {
            return None;
        }
        if ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Escape)) {
            self.ghost = None;
            return None;
        }
        if !ctx.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Tab)) {
            return None;
        }
        let g = self.ghost.take()?;
        let d = &mut self.docs[idx];
        let bi = edit::byte_of(&d.text, end);
        d.text.insert_str(bi, &g.text);
        Some(end + g.text.chars().count())
    }
}

/// Desenha a sugestão em cinza a partir do cursor (a primeira linha depois do cursor, as outras na margem).
pub(super) fn paint_ghost(
    p: &egui::Painter,
    cursor_top_left: egui::Pos2,
    text_left: f32,
    row_h: f32,
    font: &FontId,
    text: &str,
) {
    let color = hex(0x5c5c5c);
    for (i, l) in text.split('\n').enumerate() {
        let pos = if i == 0 {
            cursor_top_left
        } else {
            egui::pos2(text_left, cursor_top_left.y + i as f32 * row_h)
        };
        p.text(
            pos,
            egui::Align2::LEFT_TOP,
            l.replace('\t', "    "),
            font.clone(),
            color,
        );
    }
}

/// Cor clara para o prompt ">>>".
const ACCENT_TEXT: Color32 = hex(0xb74444);
