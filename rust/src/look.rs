//! Visual igual ao da versão PyQt6: ícones SVG (core/icons.py), fontes,
//! estilo global (GLOBAL_QSS de core/theme.py) e pequenos widgets reutilizados.
use alpha_ide::core::theme::*;
use eframe::egui::{
    self, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Rect, Response, RichText, Sense, Stroke, TextStyle, Vec2,
};
use std::sync::{Arc, LazyLock};

pub const fn hex(c: u32) -> Color32 {
    Color32::from_rgb((c >> 16) as u8, (c >> 8) as u8, c as u8)
}

/// Vermelho claro usado em abas marcadas e na barra da lateral (#b74444).
pub const ACCENT_LIGHT: Color32 = hex(0xb74444);
pub const BORDER_MID: Color32 = hex(0x222222);
pub const MENU_BG: Color32 = hex(0x1e1e1e);
pub const MENU_BORDER: Color32 = hex(0x3a3a3a);
pub const HOVER_BG: Color32 = hex(0x2a2a2a);

// ───────────────────────────── Ícones (core/icons.py) ─────────────────────────────

const BG: &str = "#2c2c2c";
const BORDER_C: &str = "#565656";
const HILIGHT: &str = "#686868";
const DARK: &str = "#1a1a1a";
const MID: &str = "#363636";
const DIM: &str = "#484848";
const TEXT: &str = "#c0c0c0";
const GREEN: &str = "#6dba6d";
const GREEN_D: &str = "#2a6a2a";
const GREEN_BG: &str = "#1a3a1a";

fn doc(body: String) -> String {
    format!(r#"<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20">{body}</svg>"#)
}

fn bg_rect() -> String {
    format!(
        r#"<rect x="0.5" y="0.5" width="19" height="19" rx="2.5" ry="2.5" fill="{BG}" stroke="{BORDER_C}" stroke-width="0.6"/><line x1="1.3" y1="1.3" x2="18.7" y2="1.3" stroke="{HILIGHT}" stroke-width="0.45" stroke-linecap="round"/>"#
    )
}

fn svg_new_file() -> String {
    doc(format!(
        r#"<path d="M3 1.2 H12.5 L17.5 6.5 V18.5 Q17.5 19.5 16.5 19.5 H3.5 Q2.5 19.5 2.5 18.5 V2.2 Q2.5 1.2 3 1.2 Z" fill="{BG}" stroke="{BORDER_C}" stroke-width="0.65" stroke-linejoin="round"/><path d="M12.5 1.2 L17.5 6.5 H12.5 Z" fill="{DARK}" stroke="{DIM}" stroke-width="0.55" stroke-linejoin="round"/><line x1="5" y1="10.5" x2="15" y2="10.5" stroke="{DIM}" stroke-width="0.8" stroke-linecap="round"/><line x1="5" y1="13" x2="12.5" y2="13" stroke="{DIM}" stroke-width="0.8" stroke-linecap="round"/><line x1="5" y1="15.5" x2="14" y2="15.5" stroke="{DIM}" stroke-width="0.8" stroke-linecap="round"/><circle cx="5.5" cy="5.5" r="4" fill="{GREEN_BG}" stroke="{GREEN_D}" stroke-width="0.75"/><line x1="5.5" y1="3.1" x2="5.5" y2="7.9" stroke="{GREEN}" stroke-width="1.3" stroke-linecap="round"/><line x1="3.1" y1="5.5" x2="7.9" y2="5.5" stroke="{GREEN}" stroke-width="1.3" stroke-linecap="round"/>"#
    ))
}

fn svg_open_file() -> String {
    doc(format!(
        r##"<rect x="1" y="7.5" width="18" height="11" rx="2" fill="{BG}" stroke="{BORDER_C}" stroke-width="0.65"/><path d="M1 8.5 V5.5 Q1 3.5 3 3.5 H8 Q10.5 3.5 11.5 5.5 L12.5 8.5 Z" fill="{MID}" stroke="{BORDER_C}" stroke-width="0.6" stroke-linejoin="round"/><path d="M1 10 L3.5 4.5 H19.5 L19 18.5 H1 Z" fill="#3a3a3a" stroke="{BORDER_C}" stroke-width="0.55" stroke-linejoin="round"/><line x1="3.5" y1="5" x2="19.5" y2="5" stroke="{HILIGHT}" stroke-width="0.45" stroke-linecap="round"/><line x1="6" y1="10.5" x2="15.5" y2="10.5" stroke="{DIM}" stroke-width="0.9" stroke-linecap="round"/><line x1="6" y1="13.5" x2="13.5" y2="13.5" stroke="{DIM}" stroke-width="0.9" stroke-linecap="round"/>"##
    ))
}

fn svg_save() -> String {
    doc(format!(
        r##"{}<rect x="3.5" y="1.6" width="9.5" height="7" rx="1" fill="{DARK}" stroke="{DIM}" stroke-width="0.55"/><rect x="13.5" y="1.6" width="3" height="7" rx="1" fill="{MID}" stroke="{DIM}" stroke-width="0.55"/><line x1="5" y1="4.5" x2="11.5" y2="4.5" stroke="{DIM}" stroke-width="0.75" stroke-linecap="round"/><line x1="5" y1="6.5" x2="10" y2="6.5" stroke="{DIM}" stroke-width="0.75" stroke-linecap="round"/><rect x="3.5" y="11" width="13" height="7.5" rx="1.5" fill="{DARK}" stroke="{DIM}" stroke-width="0.55"/><circle cx="10" cy="14.75" r="2.6" fill="#171717" stroke="{DIM}" stroke-width="0.65"/><circle cx="10" cy="14.75" r="0.95" fill="{MID}"/>"##,
        bg_rect()
    ))
}

fn svg_verify() -> String {
    doc(format!(
        r#"{}<polyline points="4.5,10.5 8.5,14.5 15.5,6" fill="none" stroke="{GREEN}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>"#,
        bg_rect()
    ))
}

fn svg_upload() -> String {
    doc(format!(
        r#"{}<line x1="10" y1="5" x2="10" y2="14.5" stroke="{TEXT}" stroke-width="1.4" stroke-linecap="round"/><polyline points="6.5,9 10,5 13.5,9" fill="none" stroke="{TEXT}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/><line x1="6.5" y1="15.5" x2="13.5" y2="15.5" stroke="{TEXT}" stroke-width="1.4" stroke-linecap="round"/>"#,
        bg_rect()
    ))
}

fn svg_terminal() -> String {
    doc(format!(
        r##"{}<polyline points="4,7.5 9,11 4,14.5" fill="none" stroke="{GREEN}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><line x1="11" y1="14.5" x2="16.5" y2="14.5" stroke="#a0a0a0" stroke-width="1.1" stroke-linecap="round"/><rect x="11" y="12.3" width="1.3" height="2.4" fill="#808080" rx="0.2"/>"##,
        bg_rect()
    ))
}

fn svg_settings() -> String {
    let mut body = bg_rect();
    for (cx, cy) in [("9.5", "7.5"), ("13.5", "11.5"), ("6.5", "15.5")] {
        body += &format!(
            r##"<line x1="2.5" y1="{cy}" x2="17.5" y2="{cy}" stroke="{DIM}" stroke-width="0.9" stroke-linecap="round"/><circle cx="{cx}" cy="{cy}" r="2.3" fill="{BG}" stroke="#9a9a9a" stroke-width="0.75"/><circle cx="{cx}" cy="{cy}" r="0.7" fill="#aaaaaa"/>"##
        );
    }
    doc(body)
}

fn svg_ai_chat() -> String {
    doc(format!(
        r#"{}<path d="M4 4.5 H16 V13.5 H10 L6 16.5 V13.5 H4 Z" fill="{DARK}" stroke="{GREEN}" stroke-width="0.9" stroke-linejoin="round"/><path d="M8 7 L6 9 L8 11 M12 7 L14 9 L12 11" fill="none" stroke="{TEXT}" stroke-width="1" stroke-linecap="round" stroke-linejoin="round"/>"#,
        bg_rect()
    ))
}

fn svg_refresh() -> String {
    doc(r##"<path d="M15.5 6.5 A6 6 0 1 0 16 12" fill="none" stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="round"/><path d="M15.5 2.8 V7 H11.3" fill="none" stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>"##.to_string())
}

fn svg_add() -> String {
    doc(r##"<path d="M10 4 V16 M4 10 H16" fill="none" stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="square"/>"##.to_string())
}

fn svg_close() -> String {
    doc(r##"<path d="M5 5 L15 15 M15 5 L5 15" fill="none" stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="square"/>"##.to_string())
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Icon {
    NewFile,
    OpenFile,
    Save,
    Verify,
    Upload,
    Terminal,
    Settings,
    AiChat,
    Refresh,
    Add,
    Close,
}

struct IconSet {
    svgs: Vec<(Icon, &'static str, String)>,
}

static ICONS: LazyLock<IconSet> = LazyLock::new(|| IconSet {
    svgs: vec![
        (Icon::NewFile, "bytes://alpha/new_file.svg", svg_new_file()),
        (Icon::OpenFile, "bytes://alpha/open_file.svg", svg_open_file()),
        (Icon::Save, "bytes://alpha/save.svg", svg_save()),
        (Icon::Verify, "bytes://alpha/verify.svg", svg_verify()),
        (Icon::Upload, "bytes://alpha/upload.svg", svg_upload()),
        (Icon::Terminal, "bytes://alpha/terminal.svg", svg_terminal()),
        (Icon::Settings, "bytes://alpha/settings.svg", svg_settings()),
        (Icon::AiChat, "bytes://alpha/ai_chat.svg", svg_ai_chat()),
        (Icon::Refresh, "bytes://alpha/refresh.svg", svg_refresh()),
        (Icon::Add, "bytes://alpha/add.svg", svg_add()),
        (Icon::Close, "bytes://alpha/close.svg", svg_close()),
    ],
});

/// Imagem do ícone, no tamanho lógico pedido.
pub fn icon(i: Icon, size: f32) -> egui::Image<'static> {
    let (_, uri, svg) = ICONS.svgs.iter().find(|(k, _, _)| *k == i).expect("ícone");
    egui::Image::from_bytes(*uri, svg.as_bytes()).fit_to_exact_size(Vec2::splat(size))
}

/// Pinta o ícone centrado no retângulo.
pub fn paint_icon(ui: &egui::Ui, i: Icon, rect: Rect) {
    icon(i, rect.width()).paint_at(ui, rect);
}

// ───────────────────────────── Fontes ─────────────────────────────

/// Usa as fontes do Windows que a versão PyQt6 usa (Segoe UI no texto,
/// Cascadia Code/Consolas no código); fora do Windows mantém as do egui.
pub fn install_fonts(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    let dir = std::env::var_os("WINDIR").map(|w| std::path::PathBuf::from(w).join("Fonts"));
    let load = |names: &[&str]| -> Option<(String, Vec<u8>)> {
        let dir = dir.as_ref()?;
        names.iter().find_map(|n| std::fs::read(dir.join(n)).ok().map(|b| (n.to_string(), b)))
    };
    if let Some((name, bytes)) = load(&["segoeui.ttf"]) {
        fonts.font_data.insert(name.clone(), Arc::new(FontData::from_owned(bytes)));
        fonts.families.entry(FontFamily::Proportional).or_default().insert(0, name);
    }
    if let Some((name, bytes)) = load(&["CascadiaCode.ttf", "CascadiaMono.ttf", "consola.ttf"]) {
        fonts.font_data.insert(name.clone(), Arc::new(FontData::from_owned(bytes)));
        fonts.families.entry(FontFamily::Monospace).or_default().insert(0, name);
    }
    // Emojis da barra de status e da tela inicial (🫐 ⚡ 🐍 📂…), depois das do egui.
    if let Some((name, bytes)) = load(&["seguiemj.ttf", "seguisym.ttf"]) {
        fonts.font_data.insert(name.clone(), Arc::new(FontData::from_owned(bytes)));
        for fam in [FontFamily::Proportional, FontFamily::Monospace] {
            fonts.families.entry(fam).or_default().push(name.clone());
        }
    }
    // Família "bold" (títulos em negrito: "Alpha IDE", "+ Novo Projeto").
    let mut bold = vec![];
    if let Some((name, bytes)) = load(&["segoeuib.ttf"]) {
        fonts.font_data.insert(name.clone(), Arc::new(FontData::from_owned(bytes)));
        bold.push(name);
    }
    bold.extend(fonts.families.get(&FontFamily::Proportional).cloned().unwrap_or_default());
    fonts.families.insert(FontFamily::Name("bold".into()), bold);
    ctx.set_fonts(fonts);
}

/// Fonte em negrito (Segoe UI Bold no Windows).
pub fn bold(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("bold".into()))
}

// ───────────────────────────── Estilo global ─────────────────────────────

pub fn apply_style(ctx: &egui::Context) {
    apply(ctx);
    ctx.global_style_mut(|s| {
        use FontFamily::*;
        s.text_styles = [
            (TextStyle::Small, FontId::new(11.0, Proportional)),
            (TextStyle::Body, FontId::new(13.0, Proportional)),
            (TextStyle::Button, FontId::new(12.0, Proportional)),
            (TextStyle::Heading, FontId::new(15.0, Proportional)),
            (TextStyle::Monospace, FontId::new(13.0, Monospace)),
        ]
        .into();
        s.spacing.item_spacing = egui::vec2(6.0, 4.0);
        s.spacing.button_padding = egui::vec2(12.0, 4.0);
        s.spacing.interact_size.y = 24.0;
        s.spacing.menu_margin = egui::Margin::symmetric(0, 4);
        s.spacing.scroll = egui::style::ScrollStyle {
            bar_width: 8.0,
            bar_inner_margin: 2.0,
            handle_min_length: 20.0,
            dormant_handle_opacity: 1.0,
            active_handle_opacity: 1.0,
            interact_handle_opacity: 1.0,
            ..egui::style::ScrollStyle::solid()
        };
        let v = &mut s.visuals;
        v.panel_fill = BG_APP;
        v.window_fill = MENU_BG;
        v.window_stroke = Stroke::new(1.0, MENU_BORDER);
        v.window_corner_radius = CornerRadius::same(4);
        v.menu_corner_radius = CornerRadius::same(4);
        v.window_shadow = egui::epaint::Shadow { offset: [0, 4], blur: 12, spread: 0, color: Color32::from_black_alpha(120) };
        v.popup_shadow = egui::epaint::Shadow { offset: [0, 3], blur: 8, spread: 0, color: Color32::from_black_alpha(110) };
        v.extreme_bg_color = hex(0x111111);
        v.text_edit_bg_color = Some(hex(0x111111));
        v.faint_bg_color = BG_TOOLBAR;
        v.override_text_color = None;
        v.selection.bg_fill = SELECTION;
        // Também é a borda do campo de texto com foco (QLineEdit:focus).
        v.selection.stroke = Stroke::new(1.0, ACCENT_LIGHT);
        v.hyperlink_color = TERM_INFO;
        // Rótulos
        v.widgets.noninteractive.fg_stroke = Stroke::new(1.0, TEXT_MAIN);
        v.widgets.noninteractive.bg_stroke = Stroke::new(1.0, BORDER_MID);
        v.widgets.noninteractive.bg_fill = MENU_BG;
        v.widgets.noninteractive.weak_bg_fill = MENU_BG;
        // Botões (QPushButton do GLOBAL_QSS): transparente, borda #3a3a3a, texto #888.
        let r4 = CornerRadius::same(4);
        v.widgets.inactive.weak_bg_fill = Color32::TRANSPARENT;
        v.widgets.inactive.bg_fill = hex(0x333333);
        v.widgets.inactive.bg_stroke = Stroke::new(1.0, MENU_BORDER);
        v.widgets.inactive.fg_stroke = Stroke::new(1.0, TEXT_DIM);
        v.widgets.inactive.corner_radius = r4;
        v.widgets.inactive.expansion = 0.0;
        v.widgets.hovered.weak_bg_fill = HOVER_BG;
        v.widgets.hovered.bg_fill = hex(0x444444);
        v.widgets.hovered.bg_stroke = Stroke::new(1.0, MENU_BORDER);
        v.widgets.hovered.fg_stroke = Stroke::new(1.0, Color32::WHITE);
        v.widgets.hovered.corner_radius = r4;
        v.widgets.hovered.expansion = 0.0;
        v.widgets.active.weak_bg_fill = hex(0x333333);
        v.widgets.active.bg_fill = hex(0x444444);
        v.widgets.active.bg_stroke = Stroke::new(1.0, MENU_BORDER);
        v.widgets.active.fg_stroke = Stroke::new(1.0, Color32::WHITE);
        v.widgets.active.corner_radius = r4;
        v.widgets.active.expansion = 0.0;
        v.widgets.open.weak_bg_fill = HOVER_BG;
        v.widgets.open.bg_fill = HOVER_BG;
        v.widgets.open.bg_stroke = Stroke::new(1.0, MENU_BORDER);
        v.widgets.open.fg_stroke = Stroke::new(1.0, Color32::WHITE);
        v.widgets.open.corner_radius = r4;
    });
}

/// Estilo dos menus suspensos (QMenu do menubar.py): fundo #1e1e1e, item 5/36/5/16,
/// selecionado #2a2a2a com texto branco.
pub fn menu_style(ui: &mut egui::Ui) {
    let s = ui.style_mut();
    s.spacing.button_padding = egui::vec2(16.0, 5.0);
    s.spacing.item_spacing.y = 0.0;
    s.spacing.menu_width = 220.0;
    let w = &mut s.visuals.widgets;
    w.inactive.fg_stroke = Stroke::new(1.0, TEXT_MAIN);
    w.inactive.bg_stroke = Stroke::NONE;
    w.inactive.corner_radius = CornerRadius::ZERO;
    for st in [&mut w.hovered, &mut w.active, &mut w.open] {
        st.weak_bg_fill = HOVER_BG;
        st.bg_stroke = Stroke::NONE;
        st.fg_stroke = Stroke::new(1.0, Color32::WHITE);
        st.corner_radius = CornerRadius::ZERO;
    }
    s.visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0, BORDER);
    s.visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0, TEXT_MUTED);
}

/// Item de menu com atalho à direita, como uma QAction.
pub fn menu_item(ui: &mut egui::Ui, text: &str, shortcut: &str) -> Response {
    let mut b = egui::Button::new(RichText::new(text).size(12.0));
    if !shortcut.is_empty() {
        b = b.shortcut_text(RichText::new(shortcut).size(12.0));
    }
    ui.add(b)
}

/// Item desativado (como `setEnabled(False)`), com explicação no tooltip.
pub fn menu_item_off(ui: &mut egui::Ui, text: &str, shortcut: &str, why: &str) {
    let mut b = egui::Button::new(RichText::new(text).size(12.0));
    if !shortcut.is_empty() {
        b = b.shortcut_text(RichText::new(shortcut).size(12.0));
    }
    ui.add_enabled(false, b).on_disabled_hover_text(why);
}

// ───────────────────────────── Widgets pequenos ─────────────────────────────

/// Botão só com ícone da barra de ferramentas (ToolbarButton: 28×28, ícone 18).
pub fn tool_button(ui: &mut egui::Ui, i: Icon, tip: &str, checked: bool) -> Response {
    let (rect, resp) = ui.allocate_exact_size(egui::vec2(28.0, 28.0), Sense::click());
    let bg = if resp.is_pointer_button_down_on() {
        Some(hex(0x333333))
    } else if checked {
        Some(hex(0x243329))
    } else if resp.hovered() {
        Some(HOVER_BG)
    } else {
        None
    };
    if let Some(c) = bg {
        ui.painter().rect_filled(rect, 4.0, c);
    }
    paint_icon(ui, i, Rect::from_center_size(rect.center(), Vec2::splat(18.0)));
    resp.on_hover_text(tip)
}

/// Botão pequeno de ícone (QToolButton 26×26, ícone 16) do Sketchbook e do Assistente.
pub fn small_icon_button(ui: &mut egui::Ui, i: Icon, tip: &str) -> Response {
    let (rect, resp) = ui.allocate_exact_size(egui::vec2(26.0, 26.0), Sense::click());
    if resp.is_pointer_button_down_on() {
        ui.painter().rect_filled(rect, 4.0, hex(0x373737));
    } else if resp.hovered() {
        ui.painter().rect_filled(rect, 4.0, hex(0x333333));
    }
    paint_icon(ui, i, Rect::from_center_size(rect.center(), Vec2::splat(16.0)));
    resp.on_hover_text(tip)
}

/// Separador vertical da barra de ferramentas (VLine 1×18 #2d2d2d, margem 0 4px).
pub fn vsep(ui: &mut egui::Ui, h: f32, color: Color32) {
    let (rect, _) = ui.allocate_exact_size(egui::vec2(9.0, h), Sense::hover());
    ui.painter().vline(rect.center().x, rect.y_range(), Stroke::new(1.0, color));
}

/// Botão com cores próprias (fundo, texto, hover), sem borda — usado nos
/// botões coloridos do monitor serial e da tela inicial.
pub fn color_button(ui: &mut egui::Ui, text: &str, font: FontId, color: Color32, size: Vec2, fill: Color32, hover: Color32, radius: f32, stroke: Stroke) -> Response {
    let (rect, resp) = ui.allocate_exact_size(size, Sense::click());
    let f = if resp.hovered() { hover } else { fill };
    ui.painter().rect(rect, radius, f, stroke, egui::StrokeKind::Inside);
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, color);
    ui.painter().galley(rect.center() - galley.size() / 2.0, galley, color);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// Aba de texto com sublinhado vermelho (abas do painel inferior e da lateral).
pub fn underline_tab(ui: &mut egui::Ui, text: &str, active: bool, height: f32, pad: f32, size: f32, on: Color32, off: Color32, line: Color32, line_w: f32) -> Response {
    let font = FontId::proportional(size);
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, Color32::WHITE);
    let (rect, resp) = ui.allocate_exact_size(egui::vec2(galley.size().x + pad * 2.0, height), Sense::click());
    let color = if active || resp.hovered() { on } else { off };
    ui.painter().galley(egui::pos2(rect.min.x + pad, rect.center().y - galley.size().y / 2.0), galley, color);
    if active {
        let r = Rect::from_min_max(egui::pos2(rect.min.x, rect.max.y - line_w), rect.max);
        ui.painter().rect_filled(r, 0.0, line);
    }
    resp
}

/// Linha horizontal de 1px na borda de baixo (ou de cima) de um retângulo.
pub fn hline_at(painter: &egui::Painter, rect: Rect, bottom: bool, color: Color32) {
    let y = if bottom { rect.max.y - 0.5 } else { rect.min.y + 0.5 };
    painter.hline(rect.x_range(), y, Stroke::new(1.0, color));
}

/// Linha vertical de 1px na borda direita (ou esquerda) de um retângulo.
pub fn vline_at(painter: &egui::Painter, rect: Rect, right: bool, color: Color32) {
    let x = if right { rect.max.x - 0.5 } else { rect.min.x + 0.5 };
    painter.vline(x, rect.y_range(), Stroke::new(1.0, color));
}

/// Texto encurtado com reticências para caber na largura.
pub fn elide(ui: &egui::Ui, text: &str, font: &FontId, width: f32) -> String {
    let w = |s: &str| ui.painter().layout_no_wrap(s.to_string(), font.clone(), Color32::WHITE).size().x;
    if w(text) <= width {
        return text.to_string();
    }
    let chars: Vec<char> = text.chars().collect();
    let (mut lo, mut hi) = (0usize, chars.len());
    while lo < hi {
        let mid = (lo + hi).div_ceil(2);
        let s: String = chars[..mid].iter().collect::<String>() + "…";
        if w(&s) <= width {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    chars[..lo].iter().collect::<String>() + "…"
}

#[cfg(test)]
mod tests {
    #[test]
    fn icones_sao_svg_validos() {
        for (_, uri, svg) in &super::ICONS.svgs {
            assert!(uri.ends_with(".svg"));
            assert!(svg.starts_with("<svg") && svg.ends_with("</svg>"));
            assert_eq!(svg.matches('"').count() % 2, 0, "{uri}");
        }
    }
}
