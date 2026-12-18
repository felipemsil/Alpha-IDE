//! Embute os ícones no .exe do Windows: 1 = Alpha IDE (Explorer, atalhos, barra de tarefas);
//! 2 e 3 = as duas versões do ícone dos arquivos .alf (o instalador escolhe uma).
fn main() {
    for f in ["assets/alpha-ide.ico", "assets/alf-chip.ico", "assets/alf-codigo.ico", "assets/alpha-ide.rc"] {
        println!("cargo:rerun-if-changed={f}");
    }
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        embed_resource::compile("assets/alpha-ide.rc", embed_resource::NONE).manifest_optional().unwrap();
    }
}
