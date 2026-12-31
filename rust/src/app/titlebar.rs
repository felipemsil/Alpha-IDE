//! Barra única do topo, no lugar da barra de título do Windows (mesmo desenho do PneumaCAD
//! 0.10.1, com as cores e o logo da Alpha IDE): logo + "Alpha IDE" (abre o menu, com "Início"),
//! as abas dos projetos, a caixa de comando no meio (Ctrl+L), desfazer|refazer, ajuda e os botões
//! de minimizar, maximizar e fechar. Arrastar o fundo move a janela, dois cliques maximizam e as
//! bordas redimensionam.
use super::chrome::{self, Glyph};
use super::*;
use crate::look;
use eframe::egui::{Color32, CornerRadius, FontId, Layout, Margin, Rect, Sense, Stroke, pos2, vec2};

/// O que a caixa de comando sabe fazer.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Cmd {
    Home,
    NewProject,
    OpenProject,
    OpenFile,
    NewFile,
    Save,
    SaveAll,
    Verify,
    Run,
    Stop,
    Format,
    Simulate,
    EletroSimLink,
    Find,
    GotoLine,
    Serial,
    Plotter,
    Boards,
    Libraries,
    Debug,
    Shell,
    Terminal,
    Ai,
    Git,
    Settings,
    Shortcuts,
    Updates,
    Log,
}

/// Nome, atalho, se precisa de um projeto aberto e a ação.
const COMMANDS: &[(&str, &str, bool, Cmd)] = &[
    ("Início (seus projetos)", "Ctrl+B", false, Cmd::Home),
    ("Novo projeto", "Ctrl+N", false, Cmd::NewProject),
    ("Abrir projeto .alf", "Ctrl+Shift+O", false, Cmd::OpenProject),
    ("Abrir arquivo", "Ctrl+O", false, Cmd::OpenFile),
    ("Novo arquivo no projeto", "", true, Cmd::NewFile),
    ("Salvar", "Ctrl+S", true, Cmd::Save),
    ("Salvar tudo", "Ctrl+Shift+S", true, Cmd::SaveAll),
    ("Verificar / compilar", "Ctrl+R", true, Cmd::Verify),
    ("Executar / gravar na placa", "Ctrl+E", true, Cmd::Run),
    ("Simular no EletroSim", "Ctrl+Shift+E", true, Cmd::Simulate),
    ("Ligação com o EletroSim (esquema e microcontrolador)", "", true, Cmd::EletroSimLink),
    ("Parar", "", true, Cmd::Stop),
    ("Autoformatação", "Ctrl+T", true, Cmd::Format),
    ("Localizar e substituir", "Ctrl+F", true, Cmd::Find),
    ("Ir para a linha", "Ctrl+G", true, Cmd::GotoLine),
    ("Monitor serial", "", true, Cmd::Serial),
    ("Plotter serial", "", true, Cmd::Plotter),
    ("Gerenciador de Placas", "Ctrl+Shift+B", false, Cmd::Boards),
    ("Bibliotecas", "", false, Cmd::Libraries),
    ("Depurar o arquivo .py", "F6", true, Cmd::Debug),
    ("Shell Python", "", true, Cmd::Shell),
    ("Terminal", "", true, Cmd::Terminal),
    ("Assistente de IA", "", true, Cmd::Ai),
    ("Controle de versões (Git)", "Ctrl+Alt+G", false, Cmd::Git),
    ("Configurações", "", false, Cmd::Settings),
    ("Atalhos do teclado", "", false, Cmd::Shortcuts),
    ("Procurar atualizações", "", false, Cmd::Updates),
    ("Log da IDE", "", true, Cmd::Log),
];

#[derive(Clone, Debug, PartialEq)]
pub(super) enum Pick {
    Cmd(Cmd),
    Project(PathBuf),
    Line(usize),
}

/// Estado da caixa de comando.
#[derive(Default)]
pub(super) struct Palette {
    pub text: String,
    pub sel: usize,
    pub focus: bool,
    /// Tinha o foco no quadro anterior (ao perder o foco, o texto some).
    pub had_focus: bool,
}

/// Sem acentos e em minúsculas, para "configuracoes" achar "Configurações".
fn fold(s: &str) -> String {
    s.chars()
        .map(|c| match c {
            'á' | 'à' | 'â' | 'ã' | 'Á' | 'À' | 'Â' | 'Ã' => 'a',
            'é' | 'ê' | 'É' | 'Ê' => 'e',
            'í' | 'Í' => 'i',
            'ó' | 'ô' | 'õ' | 'Ó' | 'Ô' | 'Õ' => 'o',
            'ú' | 'Ú' => 'u',
            'ç' | 'Ç' => 'c',
            c => c.to_ascii_lowercase(),
        })
        .collect()
}

/// Cada palavra digitada aparece no nome (em qualquer ordem).
fn matches(query: &str, name: &str) -> bool {
    let n = fold(name);
    fold(query).split_whitespace().all(|w| n.contains(w))
}

/// "12", ":12", "linha 12" ou "l 12" pedem para ir à linha.
fn line_query(q: &str) -> Option<usize> {
    let t = fold(q.trim());
    let t = t.strip_prefix("linha").or_else(|| t.strip_prefix(':')).or_else(|| t.strip_prefix("l ")).unwrap_or(&t);
    t.trim().parse().ok().filter(|&n| n > 0)
}

impl AlphaApp {
    /// Itens da caixa de comando para o texto digitado (no máximo 8).
    fn palette_items(&mut self) -> Vec<(String, String, Pick)> {
        let q = self.palette.text.trim().to_string();
        let mut out = Vec::new();
        let has_project = !self.on_start();
        if let Some(n) = line_query(&q).filter(|_| has_project && !self.docs.is_empty()) {
            out.push((format!("Ir para a linha {n}"), String::new(), Pick::Line(n)));
        }
        for (name, keys, needs, cmd) in COMMANDS {
            if (*needs && !has_project) || !matches(&q, name) {
                continue;
            }
            out.push((name.to_string(), keys.to_string(), Pick::Cmd(*cmd)));
        }
        if !q.is_empty() {
            for (name, path) in self.project_list() {
                if matches(&q, &name) || matches(&q.replace("abrir", ""), &name) {
                    out.push((format!("Abrir projeto {name}"), "projeto".into(), Pick::Project(path)));
                }
            }
        }
        out.truncate(8);
        out
    }

    fn run_pick(&mut self, ctx: &egui::Context, p: Pick) {
        match p {
            Pick::Line(n) => {
                if let Some(d) = self.docs.get_mut(self.active) {
                    d.goto_line = Some(n);
                }
            }
            Pick::Project(path) => self.open_alf(&path),
            Pick::Cmd(c) => match c {
                Cmd::Home => self.go_home(),
                Cmd::NewProject => self.open_wizard(),
                Cmd::OpenProject => self.open_project_dialog(),
                Cmd::OpenFile => self.open_dialog(),
                Cmd::NewFile => {
                    self.new_file_open = true;
                    self.new_file_name.clear();
                }
                Cmd::Save => {
                    if !self.docs.is_empty() {
                        let i = self.active;
                        self.save_doc(i);
                    }
                }
                Cmd::SaveAll => self.save_all(),
                Cmd::Verify => self.cmd_verify(),
                Cmd::Run => self.cmd_run(),
                Cmd::Stop => self.cmd_stop(),
                Cmd::Format => self.cmd_format(),
                Cmd::Simulate => self.cmd_simulate(),
                Cmd::EletroSimLink => self.open_eletrosim_link(),
                Cmd::Find => {
                    self.find_open = true;
                    self.find_focus = true;
                }
                Cmd::GotoLine => {
                    self.goto_open = true;
                    self.goto_text.clear();
                }
                Cmd::Serial => self.toggle_bottom(BottomTab::Serial),
                Cmd::Plotter => self.toggle_bottom(BottomTab::Plotter),
                Cmd::Boards => self.open_board_manager(),
                Cmd::Libraries => self.libs_open = true,
                Cmd::Debug => self.debug_start(),
                Cmd::Shell => self.toggle_bottom(BottomTab::Shell),
                Cmd::Terminal => self.toggle_bottom(BottomTab::Terminal),
                Cmd::Ai => self.ai_open = !self.ai_open,
                Cmd::Git => self.git_open = true,
                Cmd::Settings => self.settings_open = true,
                Cmd::Shortcuts => self.help_open = true,
                Cmd::Updates => self.check_updates(ctx),
                Cmd::Log => {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Log;
                }
            },
        }
    }

    /// A barra de cima inteira.
    pub(super) fn header(&mut self, ui: &mut egui::Ui) {
        let ctx = ui.ctx().clone();
        let bar = ui.max_rect();
        let bg = ui.interact(bar, egui::Id::unique("barra_janela"), Sense::click_and_drag());
        let maximized = ctx.input(|i| i.viewport().maximized).unwrap_or(false);
        if bg.double_clicked() {
            ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(!maximized));
        } else if bg.drag_started_by(egui::PointerButton::Primary) {
            ctx.send_viewport_cmd(egui::ViewportCommand::StartDrag);
        }
        ui.horizontal_centered(|ui| {
            ui.spacing_mut().item_spacing.x = 4.0;
            ui.add_space(6.0);
            self.header_left(ui);
            self.header_right(ui, maximized, bar.center().x);
        });
    }

    /// Logo e nome (abrem o menu), as abas dos projetos e o "+".
    fn header_left(&mut self, ui: &mut egui::Ui) {
        let ctx = ui.ctx().clone();
        let logo = self
            .top_logo
            .get_or_insert_with(|| {
                use alpha_ide::familia::logo;
                let image = egui::ColorImage::from_rgba_unmultiplied([64, 64], &logo::render(64, logo::badge_small));
                ctx.load_texture("logo-topo", image, egui::TextureOptions::LINEAR)
            })
            .clone();
        let brand = ui.add(BrandButton { logo: &logo }).on_hover_text("Menu");
        egui::Popup::menu(&brand).show(|ui| self.main_menu(ui, &ctx));
        if !self.tabs.is_empty() {
            ui.add_space(2.0);
            ui.label(RichText::new("/").color(chrome::DISABLED).size(16.0));
            ui.add_space(2.0);
        }
        let mut select = None;
        let mut close = None;
        for i in 0..self.tabs.len() {
            let title = format!("{}{}", self.tab_title(i), if self.tab_dirty(i) { " •" } else { "" });
            let tip = self.tabs[i]
                .dir
                .as_ref()
                .map(|d| project::location(d).display().to_string())
                .unwrap_or_else(|| "Arquivos soltos".into());
            let active = self.cur_tab == Some(i);
            let (r, x) = chrome::header_tab(ui, &title, active, true, egui::Id::unique(("tab_proj", i)));
            let r = r.on_hover_text(if active { format!("{tip}\nClique para salvar, fechar ou voltar ao Início") } else { tip });
            if x {
                close = Some(i);
            } else if r.clicked() && !active {
                select = Some(i);
            }
            // Na aba aberta, o clique abre o menu do projeto; nas outras, o botão direito.
            let popup = if active { egui::Popup::menu(&r) } else { egui::Popup::context_menu(&r) };
            popup.show(|ui| {
                look::menu_style(ui);
                ui.set_min_width(210.0);
                if look::menu_item(ui, "Salvar", "Ctrl+S").clicked() {
                    if active && !self.docs.is_empty() {
                        let a = self.active;
                        self.save_doc(a);
                    }
                    ui.close();
                }
                if look::menu_item(ui, "Salvar tudo", "Ctrl+Shift+S").clicked() {
                    self.save_everything();
                    ui.close();
                }
                ui.separator();
                if look::menu_item(ui, "Voltar ao Início", "Ctrl+B").clicked() {
                    self.go_home();
                    ui.close();
                }
                if look::menu_item(ui, "Novo projeto", "Ctrl+N").clicked() {
                    self.open_wizard();
                    ui.close();
                }
                if look::menu_item(ui, "Fechar projeto", "").clicked() {
                    close = Some(i);
                    ui.close();
                }
            });
        }
        if let Some(i) = select {
            self.switch_tab(i);
        }
        if let Some(i) = close {
            self.close_proj_tab(i, false);
        }
        if ui
            .add(egui::Button::new(RichText::new("+").size(15.0).color(chrome::MUTED)).frame(false))
            .on_hover_text("Novo projeto (Ctrl+N)")
            .clicked()
        {
            self.open_wizard();
        }
    }

    /// Menu principal (no logo e no nome).
    fn main_menu(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        look::menu_style(ui);
        ui.set_min_width(230.0);
        if ui.add_enabled(!self.on_start(), egui::Button::new(RichText::new("Início").size(12.5))).clicked() {
            self.go_home();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Novo projeto...", "Ctrl+N").clicked() {
            self.open_wizard();
            ui.close();
        }
        if look::menu_item(ui, "Abrir projeto .alf...", "Ctrl+Shift+O").clicked() {
            self.open_project_dialog();
            ui.close();
        }
        if look::menu_item(ui, "Abrir arquivo...", "Ctrl+O").clicked() {
            self.open_dialog();
            ui.close();
        }
        ui.separator();
        for (name, which) in [("Arquivo", 0), ("Editar", 1), ("Debug", 2), ("Ferramentas", 3), ("Git", 4)] {
            ui.menu_button(RichText::new(name).size(12.0), |ui| {
                look::menu_style(ui);
                match which {
                    0 => self.menu_arquivo(ui),
                    1 => self.menu_editar(ui),
                    2 => self.menu_debug(ui),
                    3 => self.menu_ferramentas(ui),
                    _ => {
                        if look::menu_item(ui, "Controle de versões…", "Ctrl+Alt+G").clicked() {
                            self.git_open = true;
                            ui.close();
                        }
                    }
                }
            });
        }
        ui.separator();
        if look::menu_item(ui, "Configurações", "").clicked() {
            self.settings_open = true;
            ui.close();
        }
        if look::menu_item(ui, "Sair", "").clicked() {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            ui.close();
        }
    }

    /// Direita: botões da janela, ajuda, desfazer|refazer e, no meio da barra, a caixa de comando.
    fn header_right(&mut self, ui: &mut egui::Ui, maximized: bool, bar_center: f32) {
        let ctx = ui.ctx().clone();
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.spacing_mut().item_spacing.x = 0.0;
            if ui.add(WindowButton(WindowAction::Close)).on_hover_text("Fechar").clicked() {
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
            let (kind, tip) = if maximized { (WindowAction::Restore, "Restaurar") } else { (WindowAction::Maximize, "Maximizar") };
            if ui.add(WindowButton(kind)).on_hover_text(tip).clicked() {
                ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(!maximized));
            }
            if ui.add(WindowButton(WindowAction::Minimize)).on_hover_text("Minimizar").clicked() {
                ctx.send_viewport_cmd(egui::ViewportCommand::Minimized(true));
            }
            ui.add_space(14.0);
            ui.spacing_mut().item_spacing.x = 8.0;
            let help = ui.add(HelpButton).on_hover_text("Ajuda");
            egui::Popup::menu(&help).show(|ui| self.help_menu(ui));
            // Desfazer | refazer numa pílula só.
            let has_doc = !self.on_start() && !self.docs.is_empty();
            let (undo, redo) = ui
                .allocate_ui_with_layout(vec2(66.0, 30.0), Layout::right_to_left(Align::Center), |ui| {
                    egui::Frame::new()
                        .fill(FIELD)
                        .stroke(Stroke::new(1.0, EDGE))
                        .corner_radius(CornerRadius::same(15))
                        .inner_margin(Margin::symmetric(3, 1))
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing.x = 0.0;
                            let redo = chrome::icon_button(ui, Glyph::Redo, has_doc).on_hover_text("Refazer (Ctrl+Y)");
                            let (r, _) = ui.allocate_exact_size(vec2(7.0, 26.0), Sense::hover());
                            ui.painter().vline(r.center().x, r.shrink2(vec2(0.0, 6.0)).y_range(), Stroke::new(1.0, EDGE));
                            let undo = chrome::icon_button(ui, Glyph::Undo, has_doc).on_hover_text("Desfazer (Ctrl+Z)");
                            (undo, redo)
                        })
                        .inner
                })
                .inner;
            if undo.clicked() {
                self.undo_redo(&ctx, true);
            }
            if redo.clicked() {
                self.undo_redo(&ctx, false);
            }
            if self.running.is_some() || self.hid_wait_until.is_some() {
                ui.add_space(4.0);
                ui.spinner().on_hover_text("Processando…");
            }
            // Caixa de comando centrada na barra inteira, encolhendo se faltar espaço.
            let free = ui.available_rect_before_wrap();
            let half = (bar_center - free.left() - 16.0).min(free.right() - bar_center - 16.0);
            let width = (2.0 * half).min(460.0);
            if width >= 200.0 {
                let rect = Rect::from_center_size(pos2(bar_center, free.center().y), vec2(width, 32.0));
                ui.scope_builder(egui::UiBuilder::new().max_rect(rect).layout(Layout::left_to_right(Align::Center)), |ui| {
                    self.command_box(ui, width)
                });
            } else if free.width() > 160.0 {
                let width = (free.width() - 24.0).max(140.0);
                self.command_box(ui, width);
            }
        });
    }

    fn help_menu(&mut self, ui: &mut egui::Ui) {
        look::menu_style(ui);
        ui.set_min_width(220.0);
        if look::menu_item(ui, "Atalhos", "").clicked() {
            self.help_open = true;
            ui.close();
        }
        if look::menu_item(ui, "Log da IDE", "").clicked() {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Log;
            ui.close();
        }
        if look::menu_item(ui, "Abrir pasta de registros", "").clicked() {
            logging::open_folder(&logging::log_dir());
            ui.close();
        }
        if look::menu_item(ui, "Gerar relatório de erro", "").clicked() {
            self.make_report(ui.ctx());
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Procurar atualizações", "").clicked() {
            let c = ui.ctx().clone();
            self.check_updates(&c);
            ui.close();
        }
        if ui.checkbox(&mut self.settings.auto_update, RichText::new("Procurar ao abrir").size(12.0)).changed() {
            self.settings.save();
        }
        ui.separator();
        if look::menu_item(ui, "Sobre", "").clicked() {
            self.about_open = true;
            ui.close();
        }
        ui.label(RichText::new(format!("Alpha IDE {} · versão em Rust", env!("CARGO_PKG_VERSION"))).size(11.0).color(TEXT_MUTED));
    }

    /// Caixa de comando: digite um comando, o nome de um projeto ou um número de linha.
    fn command_box(&mut self, ui: &mut egui::Ui, width: f32) {
        let ctx = ui.ctx().clone();
        let id = egui::Id::unique("caixa_comando");
        if ctx.input_mut(|i| i.consume_key(egui::Modifiers::COMMAND, egui::Key::L)) || self.palette.focus {
            ctx.memory_mut(|m| m.request_focus(id));
            self.palette.focus = false;
        }
        let focused = ctx.memory(|m| m.has_focus(id));
        if self.palette.had_focus && !focused {
            self.palette.text.clear();
            self.palette.sel = 0;
        }
        self.palette.had_focus = focused;
        let items = if focused { self.palette_items() } else { Vec::new() };
        let mut run = None;
        if focused {
            let n = items.len();
            if ctx.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::ArrowDown)) && n > 0 {
                self.palette.sel = (self.palette.sel + 1) % n;
            }
            if ctx.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::ArrowUp)) && n > 0 {
                self.palette.sel = (self.palette.sel + n - 1) % n;
            }
            self.palette.sel = self.palette.sel.min(n.saturating_sub(1));
            if ctx.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::Enter)) {
                run = items.get(self.palette.sel).map(|x| x.2.clone());
            }
            if ctx.input_mut(|i| i.consume_key(egui::Modifiers::NONE, egui::Key::Escape)) {
                self.palette.text.clear();
                ctx.memory_mut(|m| m.surrender_focus(id));
            }
        }
        let frame = egui::Frame::new()
            .fill(FIELD)
            .stroke(Stroke::new(1.0, if focused { chrome::RED } else { EDGE }))
            .corner_radius(CornerRadius::same(15))
            .inner_margin(Margin { left: 12, right: 6, top: 4, bottom: 4 })
            .show(ui, |ui| {
                ui.allocate_ui_with_layout(vec2(width - 18.0, 22.0), Layout::left_to_right(Align::Center), |ui| {
                    ui.label(RichText::new(">").color(chrome::RED).strong().size(13.0));
                    ui.add_space(4.0);
                    let before = self.palette.text.clone();
                    ui.add(
                        TextEdit::singleline(&mut self.palette.text)
                            .id(id)
                            .frame(egui::Frame::NONE)
                            .hint_text("Comando, projeto ou linha")
                            .desired_width(width - 100.0),
                    );
                    if self.palette.text != before {
                        self.palette.sel = 0;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        egui::Frame::new()
                            .fill(chrome::RIBBON)
                            .stroke(Stroke::new(1.0, EDGE))
                            .corner_radius(CornerRadius::same(5))
                            .inner_margin(Margin::symmetric(6, 1))
                            .show(ui, |ui| ui.label(RichText::new("Ctrl+L").monospace().size(11.0).color(TEXT_MUTED)));
                    });
                });
            });
        // Lista do que dá para fazer, logo abaixo da caixa.
        if focused && !items.is_empty() {
            let r = frame.response.rect;
            egui::Area::new(egui::Id::unique("caixa_comando_lista"))
                .order(egui::Order::Foreground)
                .fixed_pos(r.left_bottom() + vec2(0.0, 4.0))
                .show(&ctx, |ui| {
                    egui::Frame::new()
                        .fill(chrome::RIBBON)
                        .stroke(Stroke::new(1.0, EDGE))
                        .corner_radius(CornerRadius::same(8))
                        .inner_margin(Margin::same(4))
                        .show(ui, |ui| {
                            ui.set_width(r.width() - 8.0);
                            for (k, (name, keys, pick)) in items.iter().enumerate() {
                                let sel = k == self.palette.sel;
                                let (row, resp) = ui.allocate_exact_size(vec2(r.width() - 8.0, 26.0), Sense::click());
                                if sel || resp.hovered() {
                                    ui.painter().rect_filled(row, 5.0, chrome::HOVER);
                                }
                                ui.painter().text(row.left_center() + vec2(10.0, 0.0), egui::Align2::LEFT_CENTER, name, FontId::proportional(12.5), if sel { TEXT_MAIN } else { TEXT_DIM });
                                if !keys.is_empty() {
                                    ui.painter().text(row.right_center() - vec2(10.0, 0.0), egui::Align2::RIGHT_CENTER, keys, FontId::monospace(10.5), TEXT_MUTED);
                                }
                                if resp.clicked() {
                                    run = Some(pick.clone());
                                }
                            }
                        });
                });
        }
        if let Some(p) = run {
            self.palette.text.clear();
            self.palette.sel = 0;
            ctx.memory_mut(|m| m.surrender_focus(id));
            self.run_pick(&ctx, p);
        }
    }
}

const FIELD: Color32 = look::hex(0x191919);
const EDGE: Color32 = look::hex(0x2c2c2c);

/// Sem a moldura do Windows, a janela se redimensiona pelas bordas: perto delas o cursor
/// muda e o clique passa o arraste ao sistema. Maximizada ou em tela cheia, não há o que fazer.
pub(super) fn resize_edges(ctx: &egui::Context) {
    use egui::{CursorIcon, ResizeDirection as D};
    const GRIP: f32 = 5.0;
    let (maximized, full, pos, pressed) = ctx.input(|i| {
        (
            i.viewport().maximized.unwrap_or(false),
            i.viewport().fullscreen.unwrap_or(false),
            i.pointer.hover_pos(),
            i.pointer.primary_pressed(),
        )
    });
    let Some(p) = pos else { return };
    if maximized || full {
        return;
    }
    let r = ctx.content_rect();
    let (l, rt, t, b) = (p.x - r.left() < GRIP, r.right() - p.x < GRIP, p.y - r.top() < GRIP, r.bottom() - p.y < GRIP);
    let dir = match (l, rt, t, b) {
        (true, _, true, _) => D::NorthWest,
        (_, true, true, _) => D::NorthEast,
        (true, _, _, true) => D::SouthWest,
        (_, true, _, true) => D::SouthEast,
        (true, ..) => D::West,
        (_, true, ..) => D::East,
        (_, _, true, _) => D::North,
        (.., true) => D::South,
        _ => return,
    };
    let cursor = match dir {
        D::North | D::South => CursorIcon::ResizeVertical,
        D::East | D::West => CursorIcon::ResizeHorizontal,
        D::NorthWest | D::SouthEast => CursorIcon::ResizeNwSe,
        D::NorthEast | D::SouthWest => CursorIcon::ResizeNeSw,
    };
    ctx.set_cursor_icon(cursor);
    if pressed {
        ctx.send_viewport_cmd(egui::ViewportCommand::BeginResize(dir));
    }
}

/// Logo e nome do app no começo da barra; o clique abre o menu principal.
struct BrandButton<'a> {
    logo: &'a egui::TextureHandle,
}

impl egui::Widget for BrandButton<'_> {
    fn ui(self, ui: &mut egui::Ui) -> egui::Response {
        let galley = ui.painter().layout_no_wrap("Alpha IDE".into(), FontId::proportional(14.0), TEXT_MAIN);
        let size = vec2(galley.size().x + 44.0, 32.0);
        let (rect, resp) = ui.allocate_exact_size(size, Sense::click());
        let p = ui.painter();
        if resp.hovered() {
            p.rect_filled(rect, 6.0, chrome::HOVER);
        }
        let icon = Rect::from_center_size(pos2(rect.left() + 17.0, rect.center().y), vec2(22.0, 22.0));
        p.image(self.logo.id(), icon, Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)), Color32::WHITE);
        let color = if resp.hovered() { TEXT_MAIN } else { TEXT_DIM };
        p.galley(pos2(rect.left() + 34.0, rect.center().y - galley.size().y / 2.0), galley, color);
        resp.on_hover_cursor(egui::CursorIcon::PointingHand)
    }
}

/// "?" num círculo, que abre a ajuda.
struct HelpButton;

impl egui::Widget for HelpButton {
    fn ui(self, ui: &mut egui::Ui) -> egui::Response {
        let (rect, resp) = ui.allocate_exact_size(vec2(30.0, 30.0), Sense::click());
        let p = ui.painter();
        let c = rect.center();
        p.circle(c, 13.0, if resp.hovered() { chrome::HOVER } else { FIELD }, Stroke::new(1.0, EDGE));
        p.text(c, egui::Align2::CENTER_CENTER, "?", FontId::proportional(13.0), if resp.hovered() { TEXT_MAIN } else { TEXT_MUTED });
        resp
    }
}

#[derive(Clone, Copy, PartialEq)]
enum WindowAction {
    Minimize,
    Maximize,
    Restore,
    Close,
}

/// Botões da janela no canto direito, como os do Windows: largos, sem moldura; fechar fica vermelho.
struct WindowButton(WindowAction);

impl egui::Widget for WindowButton {
    fn ui(self, ui: &mut egui::Ui) -> egui::Response {
        let h = ui.available_height().max(32.0);
        let (rect, resp) = ui.allocate_exact_size(vec2(46.0, h), Sense::click());
        let p = ui.painter();
        let close = self.0 == WindowAction::Close;
        if resp.hovered() {
            p.rect_filled(rect, 0.0, if close { Color32::from_rgb(0xc4, 0x2b, 0x1c) } else { chrome::HOVER });
        }
        let ink = if resp.hovered() { Color32::WHITE } else { TEXT_DIM };
        let s = Stroke::new(1.0, ink);
        let c = rect.center();
        match self.0 {
            WindowAction::Minimize => {
                p.hline(c.x - 5.0..=c.x + 5.0, c.y, s);
            }
            WindowAction::Maximize => {
                p.rect_stroke(Rect::from_center_size(c, vec2(10.0, 10.0)), 1.0, s, egui::StrokeKind::Middle);
            }
            WindowAction::Restore => {
                p.rect_stroke(Rect::from_center_size(c + vec2(-1.5, 1.5), vec2(8.0, 8.0)), 1.0, s, egui::StrokeKind::Middle);
                p.line(vec![c + vec2(-2.5, -2.5), c + vec2(-2.5, -4.5), c + vec2(5.5, -4.5), c + vec2(5.5, 3.5), c + vec2(3.5, 3.5)], s);
            }
            WindowAction::Close => {
                p.line_segment([c + vec2(-5.0, -5.0), c + vec2(5.0, 5.0)], s);
                p.line_segment([c + vec2(5.0, -5.0), c + vec2(-5.0, 5.0)], s);
            }
        }
        resp
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn caixa_de_comando_acha_sem_acento_e_linha() {
        assert!(matches("configuracoes", "Configurações"));
        assert!(matches("placas gerenc", "Gerenciador de Placas"));
        assert!(!matches("gravar xyz", "Executar / gravar na placa"));
        assert_eq!(line_query("linha 12"), Some(12));
        assert_eq!(line_query(":7"), Some(7));
        assert_eq!(line_query("30"), Some(30));
        assert_eq!(line_query("salvar"), None);
    }
}
