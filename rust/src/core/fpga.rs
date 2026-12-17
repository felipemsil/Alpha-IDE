//! FPGA Sipeed Tang Nano 9K (Gowin GW1NR-9) com OSS CAD Suite (porte de core/fpga_gowin.py).
//! yosys (synth_gowin) → nextpnr-himbaechel → gowin_pack ⇒ .fs; openFPGALoader grava.
use super::runner::{Step, which_in};
use regex::Regex;
use std::path::{Path, PathBuf};

pub const DEVICE: &str = "GW1NR-LV9QN88PC6/I5";
pub const FAMILY: &str = "GW1N-9C";
pub const LOADER_BOARD: &str = "tangnano9k";
pub const TOOLS: [&str; 4] = ["yosys", "nextpnr-himbaechel", "gowin_pack", "openFPGALoader"];

pub const MSG_INSTALL: &str = "Instale o OSS CAD Suite (github.com/YosysHQ/oss-cad-suite-build, pacote windows-x64),\nextraia em C:\\oss-cad-suite e rode C:\\oss-cad-suite\\environment.bat uma vez,\nou ponha C:\\oss-cad-suite\\bin no PATH. Depois reabra a IDE.";

fn extra_dirs() -> Vec<PathBuf> {
    let home = std::env::var_os("USERPROFILE").map(PathBuf::from).or_else(dirs::home_dir).unwrap_or_default();
    vec![PathBuf::from("C:/oss-cad-suite/bin"), home.join("oss-cad-suite").join("bin")]
}

/// (nome, caminho) de cada ferramenta; None = ausente.
pub fn find_tools() -> Vec<(&'static str, Option<PathBuf>)> {
    let extra = extra_dirs();
    TOOLS.iter().map(|n| (*n, which_in(n, &extra))).collect()
}

/// Nome do primeiro `module` (o topo do projeto), ou "top".
pub fn top_module(text: &str) -> String {
    let no_comments = Regex::new(r"(?s)/\*.*?\*/|//[^\n]*").unwrap().replace_all(text, "");
    Regex::new(r"(?m)^\s*module\s+([A-Za-z_]\w*)")
        .unwrap()
        .captures(&no_comments)
        .map(|c| c[1].to_string())
        .unwrap_or_else(|| "top".into())
}

/// <nome>.cst ao lado do .v; senão o único .cst da pasta.
pub fn find_cst(src: &Path) -> Option<PathBuf> {
    let own = src.with_extension("cst");
    if own.is_file() {
        return Some(own);
    }
    let dir = src.parent()?;
    let others: Vec<PathBuf> = std::fs::read_dir(dir)
        .ok()?
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x.eq_ignore_ascii_case("cst")))
        .collect();
    if others.len() == 1 { others.into_iter().next() } else { None }
}

fn sources(src: &Path) -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = src
        .parent()
        .and_then(|d| std::fs::read_dir(d).ok())
        .map(|rd| {
            rd.flatten()
                .map(|e| e.path())
                .filter(|p| p.extension().is_some_and(|x| x.eq_ignore_ascii_case("v") || x.eq_ignore_ascii_case("sv")))
                .collect()
        })
        .unwrap_or_default();
    v.sort();
    if v.is_empty() { vec![src.to_path_buf()] } else { v }
}

fn posix(p: &Path) -> String {
    p.display().to_string().replace('\\', "/")
}

/// Os três passos de síntese. Intermediários em build/, o .fs ao lado do .v.
pub fn synth_steps(src: &Path, cst: &Path, tools: &[(&str, Option<PathBuf>)], top: &str) -> Vec<Step> {
    let t = |n: &str| tools.iter().find(|x| x.0 == n).and_then(|x| x.1.clone()).map(|p| p.display().to_string()).unwrap_or(n.to_string());
    let stem = src.file_stem().unwrap_or_default().to_string_lossy().to_string();
    let build = src.parent().unwrap_or(Path::new(".")).join("build");
    let _ = std::fs::create_dir_all(&build);
    let json = build.join(format!("{stem}.json"));
    let pnr = build.join(format!("{stem}_pnr.json"));
    let fs = src.with_extension("fs");
    let read = sources(src).iter().map(|p| format!("read_verilog -sv \"{}\"", posix(p))).collect::<Vec<_>>().join("; ");
    vec![
        Step::new(t("yosys"), vec!["-q".into(), "-p".into(), format!("{read}; synth_gowin -top {top} -json \"{}\"", posix(&json))]),
        Step::new(
            t("nextpnr-himbaechel"),
            vec![
                "--json".into(), json.display().to_string(), "--write".into(), pnr.display().to_string(),
                "--device".into(), DEVICE.into(), "--vopt".into(), format!("family={FAMILY}"),
                "--vopt".into(), format!("cst={}", cst.display()),
            ],
        ),
        Step::new(t("gowin_pack"), vec!["-d".into(), FAMILY.into(), "-o".into(), fs.display().to_string(), pnr.display().to_string()]),
    ]
}

pub fn flash_step(fs: &Path, tools: &[(&str, Option<PathBuf>)], flash: bool) -> Step {
    let loader = tools.iter().find(|x| x.0 == "openFPGALoader").and_then(|x| x.1.clone()).map(|p| p.display().to_string()).unwrap_or("openFPGALoader".into());
    let mut args = vec!["-b".to_string(), LOADER_BOARD.into()];
    if flash {
        args.push("-f".into());
    }
    args.push(fs.display().to_string());
    Step::new(loader, args)
}

pub fn template_verilog(base: &str) -> String {
    format!(
        "// {base} -- Tang Nano 9K (Gowin GW1NR-9)\n// Clock de 27 MHz. Os 6 LEDs acendem em nível baixo.\n// O botão do pino 4 reinicia. Ctrl+R sintetiza, Ctrl+E grava.\n\nmodule top (\n    input  wire       clk,     // 27 MHz, pino 52\n    input  wire       rst_n,   // botão, pino 4 (solto = 1)\n    output reg  [5:0] led      // pinos 10, 11, 13, 14, 15, 16\n);\n    localparam MEIO_SEGUNDO = 24'd13_499_999;\n    reg [23:0] cont;\n\n    always @(posedge clk or negedge rst_n) begin\n        if (!rst_n) begin\n            cont <= 24'd0;\n            led  <= 6'b111110;\n        end else if (cont == MEIO_SEGUNDO) begin\n            cont <= 24'd0;\n            led  <= {{led[4:0], led[5]}};   // gira o LED aceso\n        end else begin\n            cont <= cont + 24'd1;\n        end\n    end\nendmodule\n"
    )
}

pub fn template_cst() -> String {
    let mut s = String::from("// Tang Nano 9K — pinos do modelo (nomes iguais às portas do módulo topo)\nIO_LOC \"clk\" 52;\nIO_PORT \"clk\" IO_TYPE=LVCMOS33 PULL_MODE=UP;\nIO_LOC \"rst_n\" 4;\nIO_PORT \"rst_n\" IO_TYPE=LVCMOS18 PULL_MODE=UP;\n");
    for (i, pin) in [10, 11, 13, 14, 15, 16].iter().enumerate() {
        s += &format!("IO_LOC \"led[{i}]\" {pin};\nIO_PORT \"led[{i}]\" IO_TYPE=LVCMOS18 PULL_MODE=UP DRIVE=8;\n");
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn topo() {
        assert_eq!(top_module("// module falso\n/* module x */\nmodule blink(input clk);"), "blink");
        assert_eq!(top_module(""), "top");
        assert_eq!(top_module(&template_verilog("a")), "top");
        assert!(template_cst().contains("IO_LOC \"led[5]\" 16;"));
    }
}
