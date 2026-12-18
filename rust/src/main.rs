//! Alpha IDE em Rust — ponto de entrada.
#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]

mod app;
mod look;

fn main() -> eframe::Result<()> {
    // Log em arquivo, aba Log e relatório de falha (ver core/logging.rs).
    alpha_ide::core::logging::init();
    // Só em build de depuração: testa o relatório de falha.
    #[cfg(debug_assertions)]
    if std::env::var_os("ALPHA_IDE_TESTE_FALHA").is_some() {
        log::warn!(target: "alpha_ide", "teste de falha pedido");
        panic!("falha de teste pedida por ALPHA_IDE_TESTE_FALHA");
    }
    let options = eframe::NativeOptions {
        viewport: eframe::egui::ViewportBuilder::default()
            .with_title("Alpha IDE")
            .with_app_id("AlphaIDE.App")
            // Abre maximizada (ocupa a tela, com barra de título); F11 alterna tela cheia.
            .with_maximized(true)
            .with_inner_size([1280.0, 800.0])
            .with_min_inner_size([800.0, 560.0]),
        ..Default::default()
    };
    let args: Vec<std::path::PathBuf> = std::env::args().skip(1).map(Into::into).collect();
    let r = eframe::run_native("Alpha IDE", options, Box::new(move |cc| Ok(Box::new(app::AlphaApp::new(cc, args)))));
    match &r {
        Ok(()) => log::info!(target: "alpha_ide", "Alpha IDE fechada"),
        Err(e) => log::error!(target: "alpha_ide", "A janela não abriu: {e}"),
    }
    log::logger().flush();
    r
}
