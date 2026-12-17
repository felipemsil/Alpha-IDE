//! Paleta da Alpha IDE (mesmas cores de core/theme.py).
use eframe::egui::{self, Color32};

const fn hex(c: u32) -> Color32 {
    Color32::from_rgb((c >> 16) as u8, (c >> 8) as u8, c as u8)
}

pub const ACCENT: Color32 = hex(0x6B1414);
pub const ACCENT_DIM: Color32 = hex(0x4f1616);
pub const BG_APP: Color32 = hex(0x1a1a1a);
pub const BG_TOPBAR: Color32 = hex(0x111111);
pub const BG_TOOLBAR: Color32 = hex(0x181818);
pub const BG_SIDEBAR: Color32 = hex(0x161616);
pub const BG_SIDEBAR_HDR: Color32 = hex(0x131313);
pub const BG_EDITOR: Color32 = hex(0x1e1e1e);
pub const BG_TABBAR: Color32 = hex(0x141414);
pub const BG_BOTTOM: Color32 = hex(0x0e0e0e);
pub const BG_STATUSBAR: Color32 = hex(0x000000);
pub const BG_MODAL: Color32 = hex(0x1e1e1e);
pub const BORDER: Color32 = hex(0x2a2a2a);
pub const BORDER_LIGHT: Color32 = hex(0x333333);
pub const TEXT_MAIN: Color32 = hex(0xcccccc);
pub const TEXT_DIM: Color32 = hex(0x888888);
pub const TEXT_MUTED: Color32 = hex(0x555555);
pub const TEXT_WHITE: Color32 = hex(0xdddddd);
pub const SYN_KW: Color32 = hex(0xc586c0);
pub const SYN_FN: Color32 = hex(0xdcdcaa);
pub const SYN_STR: Color32 = hex(0xce9178);
pub const SYN_NUM: Color32 = hex(0xb5cea8);
pub const SYN_CMT: Color32 = hex(0x6a9955);
pub const SYN_TYPE: Color32 = hex(0x4ec9b0);
pub const SYN_GPIO: Color32 = hex(0x6B1414);
pub const SYN_INC: Color32 = hex(0x9cdcfe);
pub const TERM_OK: Color32 = hex(0x6dba6d);
pub const TERM_ERR: Color32 = hex(0xff4444);
pub const TERM_INFO: Color32 = hex(0x5aaaee);
pub const TERM_MUTED: Color32 = hex(0x666666);
pub const TERM_WARN: Color32 = hex(0xd08a3a);
pub const SELECTION: Color32 = hex(0x264f78);

pub const PLOT_COLORS: [Color32; 8] = [
    hex(0xe8720c),
    hex(0x5aaaee),
    hex(0x6dba6d),
    hex(0xc586c0),
    hex(0xdcdcaa),
    hex(0x4ec9b0),
    hex(0xce9178),
    hex(0xff6666),
];

/// Aplica o tema escuro com vermelho da Alpha IDE ao contexto egui.
pub fn apply(ctx: &egui::Context) {
    let mut v = egui::Visuals::dark();
    v.panel_fill = BG_APP;
    v.window_fill = BG_MODAL;
    v.extreme_bg_color = BG_EDITOR;
    v.faint_bg_color = BG_TOOLBAR;
    v.override_text_color = Some(TEXT_MAIN);
    v.selection.bg_fill = SELECTION;
    v.selection.stroke = egui::Stroke::new(1.0, TEXT_WHITE);
    v.hyperlink_color = TERM_INFO;
    v.widgets.noninteractive.bg_stroke = egui::Stroke::new(1.0, BORDER);
    v.widgets.inactive.weak_bg_fill = BG_TOOLBAR;
    v.widgets.inactive.bg_fill = BG_TOOLBAR;
    v.widgets.hovered.weak_bg_fill = ACCENT_DIM;
    v.widgets.hovered.bg_fill = ACCENT_DIM;
    v.widgets.active.weak_bg_fill = ACCENT;
    v.widgets.active.bg_fill = ACCENT;
    v.window_stroke = egui::Stroke::new(1.0, BORDER_LIGHT);
    ctx.set_visuals(v);
}
