//! Prévia da tela de carregamento da Alpha IDE, em loop (o programa mostra a mesma ao abrir).
//!
//!     cargo run --release --example tela_de_carregamento
//!
//! Com `PREVIA_PROGRESSO=0.6` a animação para nesse ponto (para capturas de tela).
use alpha_ide::familia::{logo, splash};
use eframe::egui;
use std::time::Instant;

fn main() -> eframe::Result {
    let fixed: Option<f32> = std::env::var("PREVIA_PROGRESSO").ok().and_then(|v| v.parse().ok());
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("Alpha IDE · tela de carregamento")
            .with_icon(logo::window_icon())
            .with_decorations(false)
            .with_resizable(false)
            .with_inner_size(splash::SIZE),
        centered: true,
        ..Default::default()
    };
    let start = Instant::now();
    let mut tex = None;
    eframe::run_ui_native("Alpha IDE", options, move |ui, _| {
        let ctx = ui.ctx().clone();
        let tex = tex.get_or_insert_with(|| splash::logo_texture(&ctx));
        let time = ctx.input(|i| i.time);
        egui::CentralPanel::default().frame(egui::Frame::new()).show(ui, |ui| {
            let t = start.elapsed().as_secs_f32();
            let progress = fixed.unwrap_or(((t / (splash::MIN_SECONDS + 0.8)) % 1.0).min(1.0));
            splash::paint(ui.painter(), ui.max_rect(), progress, splash::step_name(progress), tex, time);
        });
        if fixed.is_none() {
            ctx.request_repaint();
        }
    })
}
