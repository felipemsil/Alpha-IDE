//! Moldura da janela no mesmo layout do PneumaCAD (com as cores da Alpha): cabeçalho com ☰,
//! abas de projeto (como num navegador), "+" e, à direita, ajuda, refazer e desfazer; a faixa de
//! ferramentas em grupos; e a barra de baixo com a placa e o local do projeto.
use super::*;
use crate::look::{self, hex};
use eframe::egui::{CornerRadius, Layout, Pos2, Rect, Sense, Shape, Stroke, Vec2, pos2, vec2};

pub(super) const CHROME: Color32 = hex(0x111111);
pub(super) const RIBBON: Color32 = hex(0x1c1c1c);
pub(super) const RIBBON_LINE: Color32 = hex(0x262626);
pub(super) const STATUS: Color32 = hex(0x0b0b0b);
pub(super) const RED: Color32 = hex(0xc62828);
const HOVER: Color32 = hex(0x232323);
const TEXT: Color32 = hex(0xdddddd);
const MUTED: Color32 = hex(0x8a8a8a);
const DISABLED: Color32 = hex(0x444444);

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Group {
    Code,
    Board,
    Debug,
    Tools,
}

impl Group {
    const ALL: [Group; 4] = [Group::Code, Group::Board, Group::Debug, Group::Tools];
    fn name(self) -> &'static str {
        match self {
            Group::Code => "Código",
            Group::Board => "Placa",
            Group::Debug => "Depurar",
            Group::Tools => "Ferramentas",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Glyph {
    Menu,
    Undo,
    Redo,
    NewFile,
    OpenFolder,
    OpenFile,
    Save,
    SaveAll,
    Verify,
    Upload,
    Stop,
    Format,
    Find,
    Serial,
    Plot,
    Device,
    Cardputer,
    Boards,
    PicUpload,
    PicReset,
    Check,
    Debug,
    StepOver,
    StepInto,
    StepOut,
    Continue,
    Shell,
    Library,
    AddLibrary,
    Ai,
    Terminal,
    Git,
    Settings,
    Log,
}

/// Ícone de traço, desenhado no centro `c` (cabe num quadrado de ~22 px).
pub(super) fn paint_glyph(p: &egui::Painter, c: Pos2, g: Glyph, color: Color32) {
    let s = Stroke::new(1.5, color);
    let line = |a: Vec2, b: Vec2| p.line_segment([c + a, c + b], s);
    let poly = |pts: &[Vec2], closed: bool| {
        let pts: Vec<Pos2> = pts.iter().map(|v| c + *v).collect();
        p.add(if closed {
            Shape::closed_line(pts, s)
        } else {
            Shape::line(pts, s)
        });
    };
    let rect = |min: Vec2, max: Vec2, r: f32| {
        p.rect_stroke(
            Rect::from_min_max(c + min, c + max),
            r,
            s,
            egui::StrokeKind::Middle,
        )
    };
    let arc = |center: Vec2, r: f32, a0: f32, a1: f32| -> Vec<Vec2> {
        (0..=16)
            .map(|i| {
                let a = a0 + (a1 - a0) * i as f32 / 16.0;
                center + vec2(a.cos(), a.sin()) * r
            })
            .collect()
    };
    let doc = |dx: f32| {
        poly(
            &[
                vec2(-6.0 + dx, -8.0),
                vec2(2.0 + dx, -8.0),
                vec2(6.0 + dx, -4.0),
                vec2(6.0 + dx, 8.0),
                vec2(-6.0 + dx, 8.0),
            ],
            true,
        );
        poly(
            &[
                vec2(2.0 + dx, -8.0),
                vec2(2.0 + dx, -4.0),
                vec2(6.0 + dx, -4.0),
            ],
            false,
        );
    };
    let chip = |w: f32, h: f32| {
        rect(vec2(-w, -h), vec2(w, h), 2.0);
        let mut y = -h + 3.0;
        while y <= h - 2.5 {
            line(vec2(-w - 3.0, y), vec2(-w, y));
            line(vec2(w, y), vec2(w + 3.0, y));
            y += 3.5;
        }
    };
    let arrow_down = |x: f32, y0: f32, y1: f32| {
        line(vec2(x, y0), vec2(x, y1));
        line(vec2(x, y1), vec2(x - 3.5, y1 - 3.5));
        line(vec2(x, y1), vec2(x + 3.5, y1 - 3.5));
    };
    let arrow_up = |x: f32, y0: f32, y1: f32| {
        line(vec2(x, y0), vec2(x, y1));
        line(vec2(x, y1), vec2(x - 3.5, y1 + 3.5));
        line(vec2(x, y1), vec2(x + 3.5, y1 + 3.5));
    };
    match g {
        Glyph::Menu => {
            for y in [-5.0, 0.0, 5.0] {
                line(vec2(-7.0, y), vec2(7.0, y));
            }
        }
        Glyph::Undo | Glyph::Redo => {
            let flip = if g == Glyph::Undo { 1.0 } else { -1.0 };
            let pts: Vec<Vec2> = arc(vec2(0.0, 1.0), 6.0, -2.6, 1.6)
                .into_iter()
                .map(|v| vec2(v.x * flip, v.y))
                .collect();
            let head = pts[0];
            poly(&pts, false);
            line(head, head + vec2(0.5 * flip, -5.0));
            line(head, head + vec2(5.0 * flip, 0.5));
        }
        Glyph::NewFile => {
            doc(0.0);
            line(vec2(-2.5, 2.5), vec2(3.5, 2.5));
            line(vec2(0.5, -0.5), vec2(0.5, 5.5));
        }
        Glyph::OpenFolder => {
            poly(
                &[
                    vec2(-9.0, -6.0),
                    vec2(-3.0, -6.0),
                    vec2(-1.0, -4.0),
                    vec2(8.0, -4.0),
                    vec2(8.0, 7.0),
                    vec2(-9.0, 7.0),
                ],
                true,
            );
            poly(
                &[
                    vec2(-9.0, 7.0),
                    vec2(-6.0, -1.0),
                    vec2(10.0, -1.0),
                    vec2(8.0, 7.0),
                ],
                false,
            );
        }
        Glyph::OpenFile => {
            doc(0.0);
            arrow_up(0.0, 5.0, -3.0);
        }
        Glyph::Save => {
            poly(
                &[
                    vec2(-8.0, -8.0),
                    vec2(5.0, -8.0),
                    vec2(8.0, -5.0),
                    vec2(8.0, 8.0),
                    vec2(-8.0, 8.0),
                ],
                true,
            );
            rect(vec2(-4.5, -8.0), vec2(3.5, -3.0), 0.0);
            rect(vec2(-5.0, 2.0), vec2(5.0, 8.0), 0.0);
        }
        Glyph::SaveAll => {
            poly(
                &[
                    vec2(-6.0, -6.0),
                    vec2(5.0, -6.0),
                    vec2(8.0, -3.0),
                    vec2(8.0, 9.0),
                    vec2(-6.0, 9.0),
                ],
                true,
            );
            rect(vec2(-3.0, 3.0), vec2(5.0, 9.0), 0.0);
            poly(&[vec2(-9.0, 6.0), vec2(-9.0, -9.0), vec2(4.0, -9.0)], false);
        }
        Glyph::Verify | Glyph::Check => {
            if g == Glyph::Verify {
                poly(&arc(Vec2::ZERO, 8.5, 0.0, std::f32::consts::TAU), true);
            } else {
                chip(6.0, 6.0);
            }
            poly(&[vec2(-4.0, 0.5), vec2(-1.0, 3.5), vec2(4.5, -3.0)], false);
        }
        Glyph::Upload => {
            line(vec2(-8.0, 8.0), vec2(8.0, 8.0));
            arrow_up(0.0, 4.5, -8.0);
            line(vec2(-8.0, 4.0), vec2(-8.0, 8.0));
            line(vec2(8.0, 4.0), vec2(8.0, 8.0));
        }
        Glyph::Stop => {
            rect(vec2(-6.0, -6.0), vec2(6.0, 6.0), 1.5);
        }
        Glyph::Format => {
            for (y, x0, x1) in [
                (-6.0, -8.0, 8.0),
                (-2.0, -4.0, 8.0),
                (2.0, -4.0, 6.0),
                (6.0, -8.0, 4.0),
            ] {
                line(vec2(x0, y), vec2(x1, y));
            }
        }
        Glyph::Find => {
            poly(
                &arc(vec2(-2.0, -2.0), 5.5, 0.0, std::f32::consts::TAU),
                true,
            );
            line(vec2(2.0, 2.0), vec2(8.0, 8.0));
        }
        Glyph::Serial => {
            rect(vec2(-9.0, -7.0), vec2(9.0, 5.0), 1.5);
            line(vec2(-3.0, 9.0), vec2(3.0, 9.0));
            line(vec2(0.0, 5.0), vec2(0.0, 9.0));
            line(vec2(-6.0, -3.0), vec2(1.0, -3.0));
            line(vec2(-6.0, 0.5), vec2(4.0, 0.5));
        }
        Glyph::Plot => {
            line(vec2(-9.0, 8.0), vec2(9.0, 8.0));
            line(vec2(-9.0, 8.0), vec2(-9.0, -8.0));
            let pts: Vec<Vec2> = (0..=20)
                .map(|i| vec2(-7.0 + i as f32 * 0.8, 1.0 - 5.0 * (i as f32 * 0.55).sin()))
                .collect();
            poly(&pts, false);
        }
        Glyph::Device => {
            chip(4.5, 5.5);
            line(vec2(-1.5, -1.5), vec2(1.5, -1.5));
            line(vec2(-1.5, 1.5), vec2(1.5, 1.5));
            // pasta pequena em cima à direita
            poly(
                &[
                    vec2(3.5, -9.5),
                    vec2(6.0, -9.5),
                    vec2(7.0, -8.5),
                    vec2(10.0, -8.5),
                    vec2(10.0, -4.5),
                    vec2(3.5, -4.5),
                ],
                true,
            );
        }
        Glyph::Cardputer => {
            rect(vec2(-9.0, -7.0), vec2(9.0, 7.0), 2.0);
            rect(vec2(-6.0, -4.5), vec2(6.0, 0.0), 0.0);
            for x in [-5.0, -2.0, 1.0, 4.0] {
                line(vec2(x, 3.5), vec2(x + 1.5, 3.5));
            }
        }
        Glyph::Boards => {
            chip(6.0, 7.0);
            arrow_down(0.0, -3.5, 3.5);
        }
        Glyph::PicUpload => {
            chip(5.0, 7.0);
            p.text(
                c,
                egui::Align2::CENTER_CENTER,
                "H",
                FontId::monospace(9.0),
                color,
            );
        }
        Glyph::PicReset => {
            let pts = arc(Vec2::ZERO, 7.0, -0.9, 4.6);
            let head = *pts.last().unwrap();
            poly(&pts, false);
            line(head, head + vec2(4.0, 0.5));
            line(head, head + vec2(0.0, 4.0));
        }
        Glyph::Debug => {
            p.add(Shape::ellipse_stroke(c + vec2(0.0, 1.5), vec2(5.0, 6.5), s));
            poly(
                &arc(
                    vec2(0.0, -5.0),
                    3.0,
                    std::f32::consts::PI,
                    std::f32::consts::TAU,
                ),
                false,
            );
            line(vec2(0.0, -4.5), vec2(0.0, 8.0));
            for y in [-2.0, 2.0, 6.0] {
                line(vec2(-5.0, y - 0.5), vec2(-9.0, y - 2.0));
                line(vec2(5.0, y - 0.5), vec2(9.0, y - 2.0));
            }
        }
        Glyph::StepOver => {
            let pts = arc(
                vec2(0.0, 2.0),
                7.0,
                std::f32::consts::PI,
                std::f32::consts::TAU,
            );
            let head = *pts.last().unwrap();
            poly(&pts, false);
            line(head, head + vec2(-3.5, -2.0));
            line(head, head + vec2(1.0, -4.0));
            p.circle_filled(c + vec2(0.0, 7.5), 1.8, color);
        }
        Glyph::StepInto => {
            arrow_down(0.0, -8.0, 3.0);
            p.circle_filled(c + vec2(0.0, 7.5), 1.8, color);
        }
        Glyph::StepOut => {
            arrow_up(0.0, 4.0, -8.0);
            p.circle_filled(c + vec2(0.0, 7.5), 1.8, color);
        }
        Glyph::Continue => {
            poly(&[vec2(-6.0, -7.0), vec2(5.0, 0.0), vec2(-6.0, 7.0)], true);
            line(vec2(8.0, -7.0), vec2(8.0, 7.0));
        }
        Glyph::Shell => {
            rect(vec2(-9.0, -7.0), vec2(9.0, 7.0), 2.0);
            poly(&[vec2(-6.0, -3.0), vec2(-2.5, 0.0), vec2(-6.0, 3.0)], false);
            line(vec2(0.0, 3.5), vec2(5.5, 3.5));
        }
        Glyph::Library => {
            rect(vec2(-9.0, -7.0), vec2(-5.0, 8.0), 0.5);
            rect(vec2(-4.0, -7.0), vec2(0.0, 8.0), 0.5);
            poly(
                &[
                    vec2(2.0, -6.0),
                    vec2(5.5, -7.0),
                    vec2(9.0, 7.0),
                    vec2(5.5, 8.0),
                ],
                true,
            );
        }
        Glyph::AddLibrary => {
            rect(vec2(-9.0, -7.0), vec2(-5.0, 8.0), 0.5);
            rect(vec2(-4.0, -7.0), vec2(0.0, 8.0), 0.5);
            line(vec2(3.0, 0.5), vec2(10.0, 0.5));
            line(vec2(6.5, -3.0), vec2(6.5, 4.0));
        }
        Glyph::Ai => {
            let star = |cx: f32, cy: f32, r: f32| {
                poly(
                    &[
                        vec2(cx, cy - r),
                        vec2(cx + r * 0.28, cy - r * 0.28),
                        vec2(cx + r, cy),
                        vec2(cx + r * 0.28, cy + r * 0.28),
                        vec2(cx, cy + r),
                        vec2(cx - r * 0.28, cy + r * 0.28),
                        vec2(cx - r, cy),
                        vec2(cx - r * 0.28, cy - r * 0.28),
                    ],
                    true,
                );
            };
            star(-1.5, 1.5, 7.0);
            star(6.0, -6.0, 3.0);
        }
        Glyph::Terminal => {
            rect(vec2(-9.0, -7.0), vec2(9.0, 7.0), 1.0);
            line(vec2(-9.0, -3.5), vec2(9.0, -3.5));
            p.text(
                c + vec2(-5.5, 2.0),
                egui::Align2::LEFT_CENTER,
                "$_",
                FontId::monospace(8.5),
                color,
            );
        }
        Glyph::Git => {
            p.circle_stroke(c + vec2(-4.0, -6.5), 2.0, s);
            p.circle_stroke(c + vec2(-4.0, 6.5), 2.0, s);
            p.circle_stroke(c + vec2(5.0, -2.5), 2.0, s);
            line(vec2(-4.0, -4.5), vec2(-4.0, 4.5));
            poly(&[vec2(5.0, -0.5), vec2(5.0, 1.0), vec2(-4.0, 4.0)], false);
        }
        Glyph::Settings => {
            p.circle_stroke(c, 3.0, s);
            for i in 0..8 {
                let a = i as f32 * std::f32::consts::TAU / 8.0;
                let d = vec2(a.cos(), a.sin());
                line(d * 5.5, d * 8.5);
            }
            p.circle_stroke(c, 6.0, s);
        }
        Glyph::Log => {
            for y in [-6.0, -2.0, 2.0, 6.0] {
                p.circle_filled(c + vec2(-7.0, y), 1.2, color);
                line(vec2(-4.0, y), vec2(8.0, y));
            }
        }
    }
}

/// Botão da faixa: só o ícone, sem fundo nem borda; o ativo fica vermelho.
fn strip_button(
    ui: &mut egui::Ui,
    g: Glyph,
    tip: &str,
    active: bool,
    enabled: bool,
) -> egui::Response {
    let (rect, resp) = ui.allocate_exact_size(
        vec2(30.0, 32.0),
        if enabled {
            Sense::click()
        } else {
            Sense::hover()
        },
    );
    if ui.is_rect_visible(rect) {
        let ink = if !enabled {
            DISABLED
        } else if active {
            RED
        } else if resp.hovered() {
            TEXT
        } else {
            hex(0xa0a0a0)
        };
        if enabled && resp.hovered() {
            ui.painter().rect_filled(rect.shrink(2.0), 6.0, HOVER);
        }
        paint_glyph(ui.painter(), rect.center(), g, ink);
    }
    let resp = resp.on_hover_text(tip);
    if enabled {
        resp.on_hover_cursor(egui::CursorIcon::PointingHand)
    } else {
        resp
    }
}

/// Divisória entre grupos da faixa, da altura dos botões e do nome.
fn group_divider(ui: &mut egui::Ui) {
    let (rect, _) = ui.allocate_exact_size(vec2(11.0, 46.0), Sense::hover());
    ui.painter().vline(rect.center().x, rect.y_range(), Stroke::new(1.0, RIBBON_LINE));
}

fn strip_separator(ui: &mut egui::Ui) {
    let (rect, _) = ui.allocate_exact_size(vec2(7.0, 24.0), Sense::hover());
    ui.painter().vline(
        rect.center().x,
        rect.y_range(),
        Stroke::new(1.0, RIBBON_LINE),
    );
}

/// Botão de ícone do cabeçalho (26×26).
fn icon_button(ui: &mut egui::Ui, g: Glyph, enabled: bool) -> egui::Response {
    let (rect, resp) = ui.allocate_exact_size(
        vec2(26.0, 26.0),
        if enabled {
            Sense::click()
        } else {
            Sense::hover()
        },
    );
    if enabled && resp.hovered() {
        ui.painter().rect_filled(rect, 5.0, HOVER);
    }
    let color = if !enabled {
        DISABLED
    } else if resp.hovered() {
        TEXT
    } else {
        MUTED
    };
    paint_glyph(ui.painter(), rect.center(), g, color);
    resp
}

/// Aba do cabeçalho (como a do PneumaCAD): ativa com fundo e sublinhado vermelho; com × para fechar.
/// Devolve (clicou na aba, clicou no ×).
fn header_tab(
    ui: &mut egui::Ui,
    title: &str,
    active: bool,
    closable: bool,
    id: egui::Id,
) -> (egui::Response, bool) {
    let galley = ui
        .painter()
        .layout_no_wrap(title.to_string(), FontId::proportional(13.0), TEXT);
    let text_w = galley.size().x.min(220.0);
    let extra = if closable { 20.0 } else { 0.0 };
    let size = vec2(text_w + 28.0 + extra, 30.0);
    let (rect, resp) = ui.allocate_exact_size(size, Sense::click());
    let p = ui.painter().with_clip_rect(rect);
    if active {
        p.rect_filled(
            rect,
            CornerRadius {
                nw: 6,
                ne: 6,
                sw: 0,
                se: 0,
            },
            RIBBON,
        );
        p.line_segment(
            [
                rect.left_bottom() + vec2(8.0, -1.0),
                rect.right_bottom() + vec2(-8.0, -1.0),
            ],
            Stroke::new(2.0, RED),
        );
    } else if resp.hovered() {
        p.rect_filled(rect, 6.0, HOVER);
    }
    let color = if active { TEXT } else { MUTED };
    let tpos = pos2(rect.min.x + 14.0, rect.center().y - galley.size().y / 2.0);
    p.with_clip_rect(Rect::from_min_size(tpos, vec2(text_w, 30.0)))
        .galley(tpos, galley, color);
    let mut close = false;
    if closable {
        let cr =
            Rect::from_center_size(pos2(rect.max.x - 16.0, rect.center().y), Vec2::splat(16.0));
        let cresp = ui.interact(cr, id.with("x"), Sense::click());
        let show = active || resp.hovered() || cresp.hovered();
        if cresp.hovered() {
            p.rect_filled(cr, 3.0, hex(0x333333));
        }
        if show {
            let c = cr.center();
            let col = if cresp.hovered() { TEXT } else { MUTED };
            let st = Stroke::new(1.3, col);
            p.line_segment([c + vec2(-3.5, -3.5), c + vec2(3.5, 3.5)], st);
            p.line_segment([c + vec2(3.5, -3.5), c + vec2(-3.5, 3.5)], st);
        }
        close = cresp.clicked() || resp.middle_clicked();
    }
    (resp, close)
}

impl AlphaApp {
    // ───────────────────────────── Cabeçalho ─────────────────────────────

    pub(super) fn header(&mut self, ui: &mut egui::Ui) {
        let ctx = ui.ctx().clone();
        ui.horizontal_centered(|ui| {
            ui.spacing_mut().item_spacing.x = 4.0;
            let menu = icon_button(ui, Glyph::Menu, true).on_hover_text("Menu");
            egui::Popup::menu(&menu).show(|ui| {
                look::menu_style(ui);
                ui.set_min_width(230.0);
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
                for (name, which) in [
                    ("Arquivo", 0),
                    ("Editar", 1),
                    ("Debug", 2),
                    ("Ferramentas", 3),
                    ("Git", 4),
                ] {
                    ui.menu_button(RichText::new(name).size(12.0), |ui| {
                        look::menu_style(ui);
                        match which {
                            0 => self.menu_arquivo(ui),
                            1 => self.menu_editar(ui),
                            2 => self.menu_debug(ui),
                            3 => self.menu_ferramentas(ui),
                            _ => {
                                if look::menu_item(ui, "Controle de versões…", "Ctrl+Alt+G")
                                    .clicked()
                                {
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
            });
            // Abas: Início e um projeto por aba.
            let (home, _) = header_tab(
                ui,
                "Início",
                self.on_start(),
                false,
                egui::Id::unique("tab_home"),
            );
            if home.clicked() {
                self.go_home();
            }
            let mut select = None;
            let mut close = None;
            for i in 0..self.tabs.len() {
                let title = format!(
                    "{}{}",
                    self.tab_title(i),
                    if self.tab_dirty(i) { " •" } else { "" }
                );
                let tip = self.tabs[i]
                    .dir
                    .as_ref()
                    .map(|d| project::location(d).display().to_string())
                    .unwrap_or_else(|| "Arquivos soltos".into());
                let (r, x) = header_tab(
                    ui,
                    &title,
                    self.cur_tab == Some(i),
                    true,
                    egui::Id::unique(("tab_proj", i)),
                );
                let r = r.on_hover_text(tip);
                if x {
                    close = Some(i);
                } else if r.clicked() {
                    select = Some(i);
                }
            }
            if let Some(i) = select {
                self.switch_tab(i);
            }
            if let Some(i) = close {
                self.close_proj_tab(i, false);
            }
            if ui
                .add(egui::Button::new(RichText::new("+").size(15.0).color(MUTED)).frame(false))
                .on_hover_text("Novo projeto (Ctrl+N)")
                .clicked()
            {
                self.open_wizard();
            }
            // Direita: ajuda, refazer e desfazer.
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.spacing_mut().item_spacing.x = 4.0;
                let help = ui.add(
                    egui::Button::new(RichText::new("?").size(15.0).color(MUTED))
                        .frame(false)
                        .min_size(vec2(26.0, 26.0)),
                );
                egui::Popup::menu(&help).show(|ui| {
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
                    if ui
                        .checkbox(
                            &mut self.settings.auto_update,
                            RichText::new("Procurar ao abrir").size(12.0),
                        )
                        .changed()
                    {
                        self.settings.save();
                    }
                    ui.separator();
                    if look::menu_item(ui, "Sobre", "").clicked() {
                        self.about_open = true;
                        ui.close();
                    }
                    ui.label(
                        RichText::new(format!(
                            "Alpha IDE {} · versão em Rust",
                            env!("CARGO_PKG_VERSION")
                        ))
                        .size(11.0)
                        .color(TEXT_MUTED),
                    );
                });
                let has_doc = !self.on_start() && !self.docs.is_empty();
                if icon_button(ui, Glyph::Redo, has_doc)
                    .on_hover_text("Refazer (Ctrl+Y)")
                    .clicked()
                {
                    self.undo_redo(&ctx, false);
                }
                if icon_button(ui, Glyph::Undo, has_doc)
                    .on_hover_text("Desfazer (Ctrl+Z)")
                    .clicked()
                {
                    self.undo_redo(&ctx, true);
                }
                if self.running.is_some() || self.hid_wait_until.is_some() {
                    ui.add_space(10.0);
                    ui.label(RichText::new("Processando…").size(11.0).color(MUTED));
                    ui.spinner();
                }
            });
        });
    }

    // ───────────────────────────── Faixa ─────────────────────────────

    /// Faixa de ferramentas: todos os grupos abertos lado a lado, cada um com o nome embaixo
    /// (Código, Placa, Depurar, Ferramentas), como uma faixa de opções.
    pub(super) fn strip(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_centered(|ui| {
            ui.spacing_mut().item_spacing.x = 2.0;
            ui.add_space(6.0);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.spacing_mut().item_spacing.x = 6.0;
                ui.add_space(6.0);
                self.strip_menus(ui);
                ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                    egui::ScrollArea::horizontal()
                        .id_salt("faixa_icones")
                        .scroll_bar_visibility(
                            egui::scroll_area::ScrollBarVisibility::AlwaysHidden,
                        )
                        .show(ui, |ui| {
                            ui.horizontal_centered(|ui| {
                                ui.spacing_mut().item_spacing.x = 1.0;
                                for (n, g) in Group::ALL.into_iter().enumerate() {
                                    if n > 0 {
                                        group_divider(ui);
                                    }
                                    self.strip_group_block(ui, g);
                                }
                            });
                        });
                });
            });
        });
    }

    /// Um grupo da faixa: os botões e, embaixo, o nome do grupo.
    fn strip_group_block(&mut self, ui: &mut egui::Ui, g: Group) {
        ui.vertical(|ui| {
            ui.spacing_mut().item_spacing.y = 1.0;
            let row = ui
                .horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 1.0;
                    self.strip_tools(ui, g);
                })
                .response;
            let (cap, _) = ui.allocate_exact_size(vec2(row.rect.width(), 13.0), Sense::hover());
            ui.painter().text(
                cap.center(),
                egui::Align2::CENTER_CENTER,
                g.name(),
                FontId::proportional(10.5),
                MUTED,
            );
        });
    }

    /// Menus de texto à direita da faixa (em ordem inversa por causa do layout da direita).
    fn strip_menus(&mut self, ui: &mut egui::Ui) {
        let title = |t: &str| RichText::new(t).size(12.0).color(MUTED);
        // Um embaixo do outro, para sobrar largura para as ferramentas.
        let h = ui.available_height();
        ui.allocate_ui_with_layout(vec2(92.0, h), Layout::top_down_justified(Align::Center), |ui| {
            ui.set_width(92.0);
            ui.add_space(((h - 46.0) / 2.0).max(0.0));
            ui.spacing_mut().item_spacing.y = 3.0;
            ui.spacing_mut().button_padding = vec2(8.0, 1.0);
            ui.menu_button(title("Exemplos ▾"), |ui| {
                look::menu_style(ui);
                self.templates_menu(ui);
            });
            ui.menu_button(title("Bibliotecas ▾"), |ui| {
                look::menu_style(ui);
                self.menu_add_library(ui);
            });
        });
    }

    fn strip_tools(&mut self, ui: &mut egui::Ui, group: Group) {
        let running = self.running.is_some();
        let has_doc = !self.docs.is_empty();
        match group {
            Group::Code => {
                if strip_button(ui, Glyph::NewFile, "Novo arquivo no projeto", false, true)
                    .clicked()
                {
                    self.new_file_open = true;
                    self.new_file_name.clear();
                }
                if strip_button(
                    ui,
                    Glyph::OpenFolder,
                    "Abrir projeto .alf (Ctrl+Shift+O)",
                    false,
                    true,
                )
                .clicked()
                {
                    self.open_project_dialog();
                }
                if strip_button(ui, Glyph::OpenFile, "Abrir arquivo (Ctrl+O)", false, true)
                    .clicked()
                {
                    self.open_dialog();
                }
                if strip_button(ui, Glyph::Save, "Salvar (Ctrl+S)", false, has_doc).clicked() {
                    let i = self.active;
                    self.save_doc(i);
                }
                if strip_button(
                    ui,
                    Glyph::SaveAll,
                    "Salvar tudo (Ctrl+Shift+S)",
                    false,
                    has_doc,
                )
                .clicked()
                {
                    self.save_all();
                }
                strip_separator(ui);
                if strip_button(
                    ui,
                    Glyph::Verify,
                    "Verificar / compilar (Ctrl+R)",
                    false,
                    has_doc && !running,
                )
                .clicked()
                {
                    self.cmd_verify();
                }
                if strip_button(
                    ui,
                    Glyph::Upload,
                    "Gravar / executar (Ctrl+E)",
                    false,
                    has_doc && !running,
                )
                .clicked()
                {
                    self.cmd_run();
                }
                if strip_button(ui, Glyph::Stop, "Parar", false, running).clicked() {
                    self.cmd_stop();
                }
                strip_separator(ui);
                if strip_button(ui, Glyph::Format, "Autoformatação (Ctrl+T)", false, has_doc)
                    .clicked()
                {
                    self.cmd_format();
                }
                if strip_button(
                    ui,
                    Glyph::Find,
                    "Localizar (Ctrl+F)",
                    self.find_open,
                    has_doc,
                )
                .clicked()
                {
                    self.find_open = !self.find_open;
                    self.find_focus = self.find_open;
                }
            }
            Group::Board => {
                let tab = |s: &Self, t: BottomTab| s.show_bottom && s.bottom_tab == t;
                if strip_button(
                    ui,
                    Glyph::Serial,
                    "Monitor serial (Ctrl+Shift+M)",
                    tab(self, BottomTab::Serial),
                    true,
                )
                .clicked()
                {
                    self.toggle_bottom(BottomTab::Serial);
                }
                if strip_button(
                    ui,
                    Glyph::Plot,
                    "Plotter serial",
                    tab(self, BottomTab::Plotter),
                    true,
                )
                .clicked()
                {
                    self.toggle_bottom(BottomTab::Plotter);
                }
                if self.device_visible()
                    && strip_button(
                        ui,
                        Glyph::Device,
                        "Arquivos da placa (Dispositivo)",
                        tab(self, BottomTab::Device),
                        true,
                    )
                    .clicked()
                {
                    self.toggle_bottom(BottomTab::Device);
                }
                if self.cardputer_visible()
                    && strip_button(
                        ui,
                        Glyph::Cardputer,
                        "Cardputer pelo USB-C (Ctrl+Shift+K)",
                        tab(self, BottomTab::Cardputer),
                        true,
                    )
                    .clicked()
                {
                    self.toggle_bottom(BottomTab::Cardputer);
                }
                strip_separator(ui);
                if strip_button(
                    ui,
                    Glyph::Boards,
                    "Gerenciador de Placas (Ctrl+Shift+B)",
                    self.bm.open,
                    true,
                )
                .clicked()
                {
                    self.open_board_manager();
                }
                if self.settings.board_id == "pic18f4550" {
                    strip_separator(ui);
                    if strip_button(
                        ui,
                        Glyph::PicUpload,
                        "Upload .hex → PIC18F4550 (Ctrl+U)",
                        false,
                        !running,
                    )
                    .clicked()
                    {
                        self.cmd_upload_hex();
                    }
                    if strip_button(
                        ui,
                        Glyph::PicReset,
                        "Reiniciar o PIC (sem gravar)",
                        false,
                        !running,
                    )
                    .clicked()
                    {
                        self.cmd_pic_reboot();
                    }
                    if strip_button(
                        ui,
                        Glyph::Check,
                        "Verificar ferramentas PIC18 (XC8/pk2cmd)",
                        self.tools_open,
                        true,
                    )
                    .clicked()
                    {
                        self.tools_open = true;
                    }
                }
            }
            Group::Debug => {
                let on = self.dbg_running();
                let ready = self.dbg_ready();
                if strip_button(ui, Glyph::Debug, "Depurar o arquivo .py (F6)", on, has_doc)
                    .clicked()
                {
                    self.debug_start();
                }
                if strip_button(ui, Glyph::StepOver, "Próximo (F10)", false, ready).clicked() {
                    self.debug_cmd("n");
                }
                if strip_button(ui, Glyph::StepInto, "Entrar (F11)", false, ready).clicked() {
                    self.debug_cmd("s");
                }
                if strip_button(
                    ui,
                    Glyph::StepOut,
                    "Sair da função (Shift+F11)",
                    false,
                    ready,
                )
                .clicked()
                {
                    self.debug_cmd("r");
                }
                if strip_button(ui, Glyph::Continue, "Continuar (F5)", false, ready).clicked() {
                    self.debug_cmd("c");
                }
                if strip_button(ui, Glyph::Stop, "Parar a depuração", false, on).clicked() {
                    self.debug_stop();
                }
                strip_separator(ui);
                if strip_button(
                    ui,
                    Glyph::Shell,
                    "Shell Python",
                    self.show_bottom && self.bottom_tab == BottomTab::Shell,
                    true,
                )
                .clicked()
                {
                    self.toggle_bottom(BottomTab::Shell);
                }
                if strip_button(
                    ui,
                    Glyph::Terminal,
                    "Terminal da IDE",
                    self.show_bottom && self.bottom_tab == BottomTab::Terminal,
                    true,
                )
                .clicked()
                {
                    self.toggle_bottom(BottomTab::Terminal);
                }
            }
            Group::Tools => {
                if strip_button(
                    ui,
                    Glyph::Library,
                    "Gerenciador de Bibliotecas (Ctrl+Shift+I)",
                    self.libs_open,
                    true,
                )
                .clicked()
                {
                    self.libs_open = true;
                }
                if strip_button(
                    ui,
                    Glyph::AddLibrary,
                    "Instalar biblioteca (.zip)",
                    false,
                    true,
                )
                .clicked()
                {
                    self.install_library_manual(false);
                }
                strip_separator(ui);
                if strip_button(
                    ui,
                    Glyph::Ai,
                    "Assistente local · Qwen (Ctrl+Alt+A)",
                    self.ai_open,
                    true,
                )
                .clicked()
                {
                    self.ai_open = !self.ai_open;
                }
                if strip_button(ui, Glyph::Terminal, terminal_button_label(), false, true).clicked()
                {
                    self.open_project_terminal();
                }
                if strip_button(
                    ui,
                    Glyph::Git,
                    "Controle de versões (Ctrl+Alt+G)",
                    self.git_open,
                    true,
                )
                .clicked()
                {
                    self.git_open = true;
                }
                strip_separator(ui);
                if strip_button(
                    ui,
                    Glyph::Settings,
                    "Configurações",
                    self.settings_open,
                    true,
                )
                .clicked()
                {
                    self.settings_open = true;
                }
                if strip_button(
                    ui,
                    Glyph::Log,
                    "Log da IDE",
                    self.show_bottom && self.bottom_tab == BottomTab::Log,
                    true,
                )
                .clicked()
                {
                    self.toggle_bottom(BottomTab::Log);
                }
            }
        }
    }

    pub(super) fn toggle_bottom(&mut self, t: BottomTab) {
        if self.show_bottom && self.bottom_tab == t {
            self.show_bottom = false;
        } else {
            self.show_bottom = true;
            self.bottom_tab = t;
        }
    }

    // ───────────────────────────── Barra de baixo ─────────────────────────────

    pub(super) fn status_bar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_centered(|ui| {
            ui.spacing_mut().item_spacing.x = 6.0;
            let small = |s: &str, c: Color32| RichText::new(s).size(11.5).color(c);
            // Placa (clique troca)
            let b = self.board();
            let auto = self.project_board == project::AUTO_BOARD;
            let txt = format!("{} {}{}", board_glyph(b.id), b.name, if auto { "  (auto)" } else { "" });
            let resp = ui.add(egui::Button::new(small(&txt, TEXT)).frame(false)).on_hover_text(format!("{} · {}\nClique para trocar a placa", b.name, b.chip));
            egui::Popup::menu(&resp).show(|ui| {
                look::menu_style(ui);
                let cur = self.settings.board_id.clone();
                for bd in boards::BOARDS {
                    let label = format!("{}  ·  {}", bd.name, bd.chip);
                    let r = ui.add_enabled(bd.id != cur, egui::Button::new(RichText::new(label).size(12.0)));
                    if r.clicked() {
                        self.settings.board_id = bd.id.to_string();
                        self.settings.save();
                        ui.close();
                    }
                }
            });
            ui.separator();
            // Conexão e porta
            let connected = self.board_connected();
            let (t, c) = match (&self.port, connected) {
                (Some(p), true) => (format!("● {p}"), TERM_OK),
                (Some(p), false) => (format!("○ {p}"), MUTED),
                (None, true) => ("● Conectada".to_string(), TERM_OK),
                (None, false) => ("○ Desconectada".to_string(), hex(0x8a5a5a)),
            };
            let mut tip = String::from("Clique para escolher a porta");
            if let Some(bi) = &self.hid_info {
                tip.push_str(&format!("\nPIC no bootloader HID (BootStart 0x{:04X})", bi.boot_start));
            } else if let Some(d) = &self.det.msd_drive {
                tip.push_str(&format!("\nBootloader MSD em {d}"));
            } else if let Some((d, _)) = &self.det.uf2_drive {
                tip.push_str(&format!("\nPico em modo BOOTSEL ({d})"));
            }
            if let Some(s) = &self.serial {
                tip.push_str(&format!("\nSerial {} @ {}", s.port, s.baud));
            }
            let conn = ui.add(egui::Button::new(small(&t, c)).frame(false)).on_hover_text(tip);
            egui::Popup::menu(&conn).show(|ui| self.port_menu(ui));
            ui.separator();
            // Mensagem
            let msg = if let Some((d, t)) = self.progress {
                let pct = if t > 0 { d * 100 / t } else { 0 };
                format!("Gravando HID {pct}% ({d}/{t})")
            } else if self.hid_wait_until.is_some() {
                "Aguardando o bootloader… resete o PIC".to_string()
            } else if let Some(r) = &self.running {
                format!("{}… {}s", r.tag, r.started.elapsed().as_secs())
            } else if !self.inline.status.is_empty() {
                self.inline.status.clone()
            } else {
                self.save_status.clone()
            };
            let room = (ui.available_width() - 520.0).max(120.0);
            ui.scope(|ui| {
                ui.set_max_width(room);
                ui.add(egui::Label::new(small(&msg, MUTED)).truncate());
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let (l, c) = self.active_doc().map(|d| edit::line_col(&d.text, d.cursor.1)).unwrap_or((1, 1));
                ui.label(RichText::new(format!("Ln {l}, Col {c}")).monospace().size(11.0).color(MUTED));
                ui.separator();
                let python = match self.active_doc() {
                    Some(d) => d.syntax == Syntax::Python,
                    None => self.board().default_lang == Lang::Python,
                };
                let lang = match self.active_doc().map(|d| d.syntax) {
                    Some(Syntax::Verilog) => "Verilog",
                    _ if python => "Python",
                    _ => "C",
                };
                let r = ui.add(egui::Button::new(small(lang, TEXT)).frame(false)).on_hover_text("Linguagem do arquivo (clique para trocar)");
                egui::Popup::menu(&r).show(|ui| {
                    look::menu_style(ui);
                    for (name, syn) in [("Python", Syntax::Python), ("C", Syntax::C)] {
                        if look::menu_item(ui, name, "").clicked() {
                            if let Some(d) = self.docs.get_mut(self.active) {
                                d.syntax = syn;
                                d.hl = None;
                            }
                            ui.close();
                        }
                    }
                });
                ui.separator();
                if self.settings.ai_enabled {
                    let on = self.settings.ai_inline;
                    let r = ui
                        .add(egui::Button::new(small("IA ao digitar", if on { RED } else { DISABLED })).frame(false))
                        .on_hover_text("Sugestões em cinza enquanto digita (Tab aceita, Esc descarta, Ctrl+Shift+Espaço pede agora). Clique para ligar/desligar.");
                    if r.clicked() {
                        self.settings.ai_inline = !on;
                        self.settings.save();
                        self.ghost = None;
                    }
                    ui.separator();
                }
                // Local do projeto: o arquivo .alf (clique abre a pasta onde ele está)
                let dir = self.settings.project_dir.as_deref().map(project::location);
                let label = match &dir {
                    Some(d) => format!("Local: {}", short_path(d)),
                    None => "Local: sem pasta".into(),
                };
                let r = ui.add(egui::Button::new(small(&label, MUTED)).frame(false)).on_hover_text(match &dir {
                    Some(d) => format!("{}\nClique para abrir a pasta onde ele está", d.display()),
                    None => "Arquivo fora de um projeto".into(),
                });
                if r.clicked() {
                    if let Some(d) = &dir {
                        let folder = if d.is_file() { d.parent().unwrap_or(d) } else { d.as_path() };
                        logging::open_folder(folder);
                    }
                }
            });
        });
    }
}

/// Caminho curto para a barra: "…\Alpha IDE\projetos\blink.alf".
fn short_path(p: &Path) -> String {
    let parts: Vec<String> = p
        .components()
        .map(|c| c.as_os_str().to_string_lossy().into_owned())
        .filter(|s| s != "/" && s != "\\")
        .collect();
    let sep = std::path::MAIN_SEPARATOR;
    if parts.len() <= 3 {
        p.display().to_string()
    } else {
        format!("…{sep}{}", parts[parts.len() - 3..].join(&sep.to_string()))
    }
}

/// Bolinha colorida da família da placa (no lugar dos emojis da versão PyQt6).
fn board_glyph(id: &str) -> &'static str {
    if id.starts_with("rpi_pico") {
        "◆"
    } else if id.starts_with("esp32") || id == "cardputer" {
        "▲"
    } else if id.starts_with("arduino") {
        "●"
    } else if id.starts_with("pic") {
        "■"
    } else {
        "◇"
    }
}

fn terminal_button_label() -> &'static str {
    if cfg!(windows) {
        "Abrir PowerShell na pasta do projeto"
    } else {
        "Abrir o terminal na pasta do projeto"
    }
}

const SHORTCUTS: &[(&str, &str)] = &[
    ("Ctrl+N", "Novo projeto"),
    ("Ctrl+Shift+O", "Abrir projeto .alf"),
    ("Ctrl+O", "Abrir arquivo"),
    ("Ctrl+B", "Ir para o Início / voltar ao projeto"),
    ("Ctrl+S / Ctrl+Shift+S", "Salvar / salvar tudo"),
    ("Ctrl+W", "Fechar o arquivo"),
    ("Ctrl+Tab", "Próximo arquivo"),
    ("Ctrl+F / Ctrl+H / F3", "Localizar / substituir / próximo"),
    ("Ctrl+G", "Ir para a linha"),
    ("Ctrl+Espaço", "Completar código"),
    (
        "Ctrl+Shift+Espaço",
        "Pedir sugestão da IA agora (Tab aceita, Esc descarta)",
    ),
    ("Ctrl+D / Ctrl+/", "Duplicar linha / comentar"),
    ("Ctrl+R / Ctrl+E", "Verificar / gravar ou executar"),
    ("Ctrl+U", "Upload .hex → PIC18F4550"),
    ("Ctrl+T", "Autoformatação"),
    ("F6", "Iniciar ou parar a depuração"),
    (
        "F10 / F11 / Shift+F11 / F5",
        "Próximo / entrar / sair / continuar (depurando)",
    ),
    ("Ctrl+J", "Mostrar ou esconder o painel de baixo"),
    ("Ctrl+Shift+M / Ctrl+Shift+P", "Monitor serial / plotter"),
    ("Ctrl+Shift+B", "Gerenciador de Placas"),
    ("Ctrl+Shift+I", "Gerenciador de Bibliotecas"),
    ("Ctrl+Alt+A", "Assistente local"),
    ("Ctrl+Alt+G", "Controle de versões"),
    ("F11", "Tela cheia"),
];

impl AlphaApp {
    pub(super) fn help_window(&mut self, ctx: &egui::Context) {
        let mut open = true;
        egui::Window::new("Atalhos")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .show(ctx, |ui| {
                egui::Grid::new("atalhos")
                    .num_columns(2)
                    .spacing([18.0, 5.0])
                    .striped(true)
                    .show(ui, |ui| {
                        for (k, v) in SHORTCUTS {
                            ui.label(RichText::new(*k).monospace().size(11.5).color(TEXT));
                            ui.label(RichText::new(*v).size(12.0).color(MUTED));
                            ui.end_row();
                        }
                    });
            });
        if !open {
            self.help_open = false;
        }
    }
}
