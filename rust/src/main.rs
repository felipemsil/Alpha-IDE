//! Alpha IDE em Rust — ponto de entrada.
#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]

mod app;

fn main() -> eframe::Result<()> {
    // Erros inesperados vão para alpha_ide_errors.log (como na versão PyQt6).
    std::panic::set_hook(Box::new(|info| {
        let log = alpha_ide::core::paths::config_dir().join("alpha_ide_errors.log");
        let _ = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(log)
            .and_then(|mut f| std::io::Write::write_all(&mut f, format!("{info}\n").as_bytes()));
        eprintln!("{info}");
    }));
    let options = eframe::NativeOptions {
        viewport: eframe::egui::ViewportBuilder::default()
            .with_title("Alpha IDE")
            .with_app_id("AlphaIDE.App")
            .with_inner_size([1280.0, 800.0])
            .with_min_inner_size([800.0, 500.0]),
        ..Default::default()
    };
    let args: Vec<std::path::PathBuf> = std::env::args().skip(1).map(Into::into).collect();
    eframe::run_native("Alpha IDE", options, Box::new(move |cc| Ok(Box::new(app::AlphaApp::new(cc, args)))))
}
