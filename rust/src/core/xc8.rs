//! Compilação para PIC18 com MPLAB XC8 (porte de _verify_xc8 e core/xc8_sources.py).
use super::{boards, libraries, pic18, runner::Step};
use regex::Regex;
use std::collections::{HashSet, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

fn include_re() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r#"(?m)^[ \t]*#[ \t]*include[ \t]*"([^"]+)""#).unwrap())
}

/// O .c principal + os .c das bibliotecas usadas (via `#include "x.h"`, em cascata).
pub fn collect_sources(main: &Path, include_dirs: &[PathBuf]) -> Vec<PathBuf> {
    let key = |p: &Path| std::fs::canonicalize(p).unwrap_or_else(|_| p.to_path_buf());
    let mut sources = vec![main.to_path_buf()];
    let mut seen: HashSet<PathBuf> = HashSet::from([key(main)]);
    let mut queue: VecDeque<PathBuf> = VecDeque::from([main.to_path_buf()]);
    while let Some(cur) = queue.pop_front() {
        let Ok(bytes) = std::fs::read(&cur) else { continue };
        let text = String::from_utf8_lossy(&bytes);
        for cap in include_re().captures_iter(&text) {
            let name = &cap[1];
            let mut dirs: Vec<PathBuf> = cur.parent().map(|p| vec![p.to_path_buf()]).unwrap_or_default();
            dirs.extend(include_dirs.iter().cloned());
            let Some(header) = dirs.iter().map(|d| d.join(name)).find(|p| p.is_file()) else { continue };
            if seen.insert(key(&header)) {
                queue.push_back(header.clone());
            }
            let c = header.with_extension("c");
            if c.is_file() && seen.insert(key(&c)) {
                sources.push(c.clone());
                queue.push_back(c);
            }
        }
    }
    sources
}

/// xc8-cc no PATH ou na instalação padrão do Windows (versão mais nova).
pub fn find_xc8() -> Option<PathBuf> {
    if let Some(p) = super::runner::which("xc8-cc").or_else(|| super::runner::which("xc8")) {
        return Some(p);
    }
    if cfg!(windows) {
        for base in [r"C:\Program Files\Microchip\xc8", r"C:\Program Files (x86)\Microchip\xc8"] {
            let Ok(rd) = std::fs::read_dir(base) else { continue };
            let mut vers: Vec<PathBuf> = rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()).collect();
            vers.sort();
            vers.reverse();
            for v in vers {
                let cand = v.join("bin").join("xc8-cc.exe");
                if cand.is_file() {
                    return Some(cand);
                }
            }
        }
    }
    None
}

pub const XC8_MISSING: &str = "XC8 não encontrado. Instale o MPLAB XC8 Compiler (gratuito):\n  microchip.com/en-us/tools-resources/develop/mplab-xc-compilers\n  Caminho padrão: C:\\Program Files\\Microchip\\xc8\\vX.XX\\bin\\xc8-cc.exe";

/// .hex ao lado do .c.
pub fn hex_path(src: &Path) -> PathBuf {
    src.with_extension("hex")
}

/// Memória da aplicação conforme o bootloader.
pub enum BootMode {
    /// Bootloader MSD (USB-uC): app a partir de 0x2000 (word).
    Msd,
    /// Bootloader HID mikroE: exclui o slot de salto e o bootloader.
    Hid { boot_start: u32 },
}

/// Monta o passo de compilação. Cria `build/` ao lado do fonte.
pub fn compile_step(xc8: &Path, board_id: &str, src: &Path, mode: &BootMode) -> (Step, Vec<PathBuf>) {
    let mcu = boards::xc8_mcu(board_id);
    let dirs = libraries::pic18_include_dirs();
    let sources = collect_sources(src, &dirs);
    let mut args = vec![format!("-mcpu={mcu}")];
    match mode {
        BootMode::Msd => args.push("-mcodeoffset=0x2000".into()),
        BootMode::Hid { boot_start } => {
            let a = pic18::safe_rom_exclusion_start(*boot_start, 64);
            args.push(format!("-mrom=default,-{a:04x}-7fff"));
        }
    }
    args.extend(dirs.iter().map(|d| format!("-I{}", d.display())));
    args.extend(sources.iter().map(|s| s.display().to_string()));
    args.push("-o".into());
    args.push(hex_path(src).display().to_string());
    let build = src.parent().unwrap_or(Path::new(".")).join("build");
    let _ = std::fs::create_dir_all(&build);
    let mut st = Step::new(xc8.display().to_string(), args).cwd(build).timeout(120);
    st.quiet_success = true;
    // "(520) function never called" das bibliotecas: funções não usadas
    st.hide = Some(|l| l.contains("(520)") && l.contains("bibliotecas"));
    (st, sources)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn fontes_em_cascata() {
        let d = std::env::temp_dir().join(format!("alpha_xc8_{}", std::process::id()));
        let lib = d.join("lib");
        std::fs::create_dir_all(&lib).unwrap();
        std::fs::write(d.join("main.c"), "#include <xc.h>\n#include \"lcd.h\"\nvoid main(){}\n").unwrap();
        std::fs::write(lib.join("lcd.h"), "#include \"delay.h\"\n").unwrap();
        std::fs::write(lib.join("lcd.c"), "#include \"lcd.h\"\n").unwrap();
        std::fs::write(lib.join("delay.h"), "").unwrap();
        std::fs::write(lib.join("delay.c"), "").unwrap();
        let s = collect_sources(&d.join("main.c"), &[lib.clone()]);
        let names: Vec<String> = s.iter().map(|p| p.file_name().unwrap().to_string_lossy().to_string()).collect();
        assert_eq!(names, vec!["main.c", "lcd.c", "delay.c"]);
        let _ = std::fs::remove_dir_all(&d);
    }
    #[test]
    fn flags_hid() {
        let d = std::env::temp_dir().join(format!("alpha_xc8b_{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("main.c"), "").unwrap();
        let (st, _) = compile_step(Path::new("xc8-cc"), "pic18f4550", &d.join("main.c"), &BootMode::Hid { boot_start: 0x6300 });
        assert_eq!(st.args[0], "-mcpu=18F4550");
        assert_eq!(st.args[1], "-mrom=default,-62c0-7fff");
        assert!(st.args.last().unwrap().ends_with("main.hex"));
        assert!((st.hide.unwrap())("x.c:3:: (520) function never called bibliotecas"));
        let _ = std::fs::remove_dir_all(&d);
    }
}
