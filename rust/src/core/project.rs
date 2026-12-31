//! Projetos .alf: cada projeto é um arquivo `Nome.alf` (um .zip, ver `pacote`) com tudo dentro —
//! o código (.c, .py, .ino, .v), o `projeto.json` (placa, linguagem, arquivo principal) e os
//! arquivos gerados (.bin, .hex, .uf2) em `build/`. Aberto, ele vira uma pasta de trabalho da IDE.
//! Projetos antigos (pasta `Nome.alf/`, ou `Nome/` com um arquivo `Nome.alf` ou `alphaide.json`)
//! viram arquivo .alf na primeira vez que são abertos.
use super::boards::{self, Lang};
use super::fpga;
use super::pacote;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

#[derive(Serialize, Deserialize, Clone, Debug, Default, PartialEq)]
pub struct Meta {
    #[serde(default)]
    pub nome: String,
    #[serde(default)]
    pub linguagem: String,
    /// Id da placa, ou `auto` para usar a placa que for conectada.
    #[serde(default)]
    pub placa: String,
    #[serde(default)]
    pub bootloader: String,
}

/// Identificação gravada em todo projeto .alf.
pub const ALF_FORMAT: &str = "alpha-ide";
/// 2: o projeto é a pasta .alf (1: arquivo .alf dentro de uma pasta comum).
pub const ALF_VERSION: u32 = 2;
/// Arquivo com os dados do projeto, dentro da pasta .alf.
pub const MANIFEST: &str = "projeto.json";
/// Pasta dos arquivos gerados (.bin, .hex, .uf2), dentro da pasta .alf.
pub const BUILD_DIR: &str = "build";
/// Placa "Auto-selecionar": a IDE usa a placa que estiver conectada.
pub const AUTO_BOARD: &str = "auto";

/// Conteúdo do `projeto.json` (e do antigo arquivo .alf, que tinha o mesmo JSON).
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Alf {
    pub format: String,
    pub version: u32,
    #[serde(flatten)]
    pub meta: Meta,
    /// Arquivo principal, relativo à pasta do projeto (com `/`).
    #[serde(default)]
    pub principal: String,
    /// Ligação com o EletroSim (esquema e microcontrolador), se o projeto tiver.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub eletrosim: Option<LigacaoEletroSim>,
}

/// `"eletrosim": {"esquema": "placa.esim", "ref": "U1"}` no `projeto.json`.
/// O esquema é relativo à pasta do projeto quando está dentro dele; senão, o caminho inteiro.
#[derive(Serialize, Deserialize, Clone, Debug, Default, PartialEq)]
pub struct LigacaoEletroSim {
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub esquema: String,
    #[serde(default, rename = "ref", skip_serializing_if = "String::is_empty")]
    pub referencia: String,
}

impl Alf {
    pub fn new(meta: Meta, principal: String) -> Self {
        Self { format: ALF_FORMAT.into(), version: ALF_VERSION, meta, principal, eletrosim: None }
    }
}

/// Ligação com o EletroSim gravada no projeto aberto.
pub fn read_eletrosim(dir: &Path) -> Option<LigacaoEletroSim> {
    read_alf(&dir.join(MANIFEST)).ok()?.eletrosim
}

/// Grava (ou apaga, com `None` ou tudo vazio) a ligação com o EletroSim no `projeto.json`.
/// Um esquema dentro da pasta do projeto fica gravado relativo a ela.
pub fn write_eletrosim(dir: &Path, lig: Option<LigacaoEletroSim>) -> Result<(), String> {
    let path = dir.join(MANIFEST);
    let mut a = read_alf(&path)?;
    a.eletrosim = lig
        .map(|mut l| {
            if !l.esquema.is_empty() {
                let p = Path::new(&l.esquema);
                if p.is_absolute() && p.starts_with(dir) {
                    l.esquema = rel(dir, p);
                }
            }
            l.referencia = l.referencia.trim().to_string();
            l
        })
        .filter(|l| !l.esquema.is_empty() || !l.referencia.is_empty());
    write_manifest(dir, &a).map(|_| ()).map_err(|e| format!("não consegui gravar {MANIFEST}: {e}"))
}

fn has_alf_ext(p: &Path) -> bool {
    p.extension().is_some_and(|e| e.eq_ignore_ascii_case(crate::familia::EXTENSAO_PROJETO))
}

/// É um projeto .alf? (a pasta `Nome.alf`, o seu `projeto.json` ou um .alf antigo).
pub fn is_alf(p: &Path) -> bool {
    has_alf_ext(p) || (p.file_name().is_some_and(|n| n == MANIFEST) && p.parent().is_some_and(has_alf_ext))
}

/// Nome do projeto para mostrar: a pasta sem o `.alf`.
pub fn display_name(dir: &Path) -> String {
    let n = dir.file_name().unwrap_or_default().to_string_lossy().to_string();
    if has_alf_ext(dir) { dir.file_stem().unwrap_or_default().to_string_lossy().to_string() } else { n }
}

/// Lê e confere um `projeto.json` (ou .alf antigo).
pub fn read_alf(path: &Path) -> Result<Alf, String> {
    let s = std::fs::read_to_string(path).map_err(|e| format!("não consegui ler {}: {e}", path.display()))?;
    parse_alf(path, &s)
}

fn parse_alf(path: &Path, s: &str) -> Result<Alf, String> {
    let a: Alf = serde_json::from_str(s).map_err(|e| format!("{} não é um projeto .alf válido: {e}", path.display()))?;
    if a.format != ALF_FORMAT {
        return Err(format!("{} não é um projeto da Alpha IDE (formato \"{}\")", path.display(), a.format));
    }
    if a.version > ALF_VERSION {
        return Err(format!("{} foi salvo por uma Alpha IDE mais nova (versão {} do formato)", path.display(), a.version));
    }
    Ok(a)
}

/// Arquivo .alf antigo dentro de uma pasta comum: <pasta>.alf, senão o primeiro .alf que houver.
fn legacy_alf(dir: &Path) -> Option<PathBuf> {
    let name = dir.file_name()?.to_string_lossy().to_string();
    let own = dir.join(format!("{name}.{}", crate::familia::EXTENSAO_PROJETO));
    if own.is_file() {
        return Some(own);
    }
    let mut v: Vec<PathBuf> = std::fs::read_dir(dir).ok()?.flatten().map(|e| e.path()).filter(|p| p.is_file() && has_alf_ext(p)).collect();
    v.sort();
    v.into_iter().next()
}

/// O arquivo com os dados do projeto: `projeto.json`, senão o .alf antigo.
pub fn find_alf(dir: &Path) -> Option<PathBuf> {
    let m = dir.join(MANIFEST);
    if m.is_file() { Some(m) } else { legacy_alf(dir) }
}

fn write_manifest(dir: &Path, alf: &Alf) -> std::io::Result<PathBuf> {
    let path = dir.join(MANIFEST);
    std::fs::write(&path, serde_json::to_string_pretty(alf).unwrap() + "\n")?;
    Ok(path)
}

fn rel(dir: &Path, file: &Path) -> String {
    file.strip_prefix(dir).unwrap_or(file).to_string_lossy().replace('\\', "/")
}

/// Meta do projeto: do `projeto.json` (ou .alf antigo), senão do alphaide.json (versão PyQt6).
pub fn read_meta(dir: &Path) -> Option<Meta> {
    if let Some(a) = find_alf(dir).and_then(|p| read_alf(&p).ok()) {
        return Some(a.meta);
    }
    let s = std::fs::read_to_string(dir.join("alphaide.json")).ok()?;
    serde_json::from_str(&s).ok()
}

/// Arquivo principal do projeto: o que o `projeto.json` indica, senão nome.c/.py/.ino/.v, senão o primeiro desses.
pub fn main_file(dir: &Path) -> Option<PathBuf> {
    if let Some(a) = find_alf(dir).and_then(|p| read_alf(&p).ok()) {
        if !a.principal.is_empty() {
            let p = dir.join(&a.principal);
            if p.is_file() {
                return Some(p);
            }
        }
    }
    let name = display_name(dir);
    for ext in ["c", "py", "ino", "v"] {
        for p in [dir.join(format!("{name}.{ext}")), dir.join(&name).join(format!("{name}.{ext}"))] {
            if p.is_file() {
                return Some(p);
            }
        }
    }
    let code = |p: &Path| p.is_file() && matches!(p.extension().and_then(|e| e.to_str()), Some("c" | "py" | "ino" | "v"));
    let mut files: Vec<PathBuf> = std::fs::read_dir(dir).ok()?.flatten().map(|e| e.path()).filter(|p| code(p)).collect();
    if files.is_empty() {
        // sketch do arduino-cli: <projeto>/<nome>/<nome>.ino
        for sub in std::fs::read_dir(dir).ok()?.flatten().map(|e| e.path()).filter(|p| p.is_dir()) {
            files.extend(std::fs::read_dir(&sub).into_iter().flatten().flatten().map(|e| e.path()).filter(|p| code(p) && p.extension().is_some_and(|e| e == "ino")));
        }
    }
    files.sort();
    files.into_iter().next()
}

/// Pasta dos arquivos gerados do projeto (criada se faltar).
pub fn build_dir(dir: &Path) -> PathBuf {
    let b = dir.join(BUILD_DIR);
    let _ = std::fs::create_dir_all(&b);
    b
}

/// Transforma um projeto antigo (`Nome/` com `Nome.alf` ou `alphaide.json`) em pasta `Nome.alf/`
/// com `projeto.json`. Nada do código muda de lugar dentro da pasta. Devolve a pasta nova.
pub fn migrate(dir: &Path) -> Result<PathBuf, String> {
    if has_alf_ext(dir) && dir.join(MANIFEST).is_file() {
        return Ok(dir.to_path_buf());
    }
    let meta = read_meta(dir).ok_or_else(|| format!("{} não é um projeto da Alpha IDE", dir.display()))?;
    let name = display_name(dir);
    let target = if has_alf_ext(dir) {
        dir.to_path_buf()
    } else {
        let t = dir.with_file_name(format!("{name}.{}", crate::familia::EXTENSAO_PROJETO));
        if t.exists() {
            return Err(format!("já existe {} — renomeie uma das duas pastas", t.display()));
        }
        std::fs::rename(dir, &t).map_err(|e| format!("não consegui renomear {} para {}: {e}", dir.display(), t.display()))?;
        t
    };
    let old = legacy_alf(&target);
    let mut meta = meta;
    if meta.nome.is_empty() {
        meta.nome = name;
    }
    let principal = main_file(&target).map(|f| rel(&target, &f)).unwrap_or_default();
    write_manifest(&target, &Alf::new(meta, principal)).map_err(|e| format!("não consegui gravar {MANIFEST}: {e}"))?;
    if let Some(o) = old {
        let _ = std::fs::remove_file(o);
    }
    let _ = std::fs::create_dir_all(target.join(BUILD_DIR));
    log::info!(target: "alpha_ide::projeto", "Projeto {} virou {}", dir.display(), target.display());
    Ok(target)
}

/// Pasta do projeto a partir do que foi aberto: a pasta .alf, o seu `projeto.json`, um .alf antigo
/// ou a pasta de um projeto antigo.
pub fn project_dir_of(p: &Path) -> PathBuf {
    if p.is_dir() {
        return p.to_path_buf();
    }
    p.parent().map(Path::to_path_buf).unwrap_or_default()
}

/// O `projeto.json` de dentro de um arquivo .alf, conferido.
pub fn read_package(alf: &Path) -> Result<Alf, String> {
    let b = pacote::read_entry(alf, MANIFEST, 1 << 20).ok_or_else(|| format!("{} não tem {MANIFEST}: não é um projeto da Alpha IDE", alf.display()))?;
    parse_alf(alf, &String::from_utf8_lossy(&b))
}

/// Placa/linguagem e as primeiras linhas do arquivo principal de um .alf, sem abrir (para a galeria).
pub fn peek(alf: &Path) -> Option<(Meta, String)> {
    let a = read_package(alf).ok()?;
    let preview = pacote::read_entry(alf, &a.principal, 2048).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    Some((a.meta, preview))
}

/// O arquivo .alf de um projeto aberto (a pasta de trabalho), senão a própria pasta.
pub fn location(dir: &Path) -> PathBuf {
    pacote::origin_of(dir).unwrap_or_else(|| dir.to_path_buf())
}

/// Abre um projeto: o arquivo .alf, ou um projeto antigo, que vira arquivo .alf. Devolve a pasta
/// de trabalho, a meta e o arquivo principal.
pub fn open_project(p: &Path) -> Result<(PathBuf, Meta, Option<PathBuf>), String> {
    let alf = if pacote::is_package(p) {
        read_package(p)?;
        p.to_path_buf()
    } else if let Some(o) = pacote::origin_of(&project_dir_of(p)).filter(|o| o.is_file()) {
        o // um arquivo de dentro de uma pasta de trabalho
    } else {
        let dir = migrate(&project_dir_of(p))?;
        read_alf(&dir.join(MANIFEST))?;
        pacote::from_folder(&dir)?
    };
    let dir = pacote::open(&alf)?;
    let a = read_alf(&dir.join(MANIFEST))?;
    let main = main_file(&dir);
    Ok((dir, a.meta, main))
}

/// No Windows, a pasta .alf mostra o ícone do .alf no Explorador (desktop.ini apontando para o
/// ícone dentro do AlphaIDE.exe). Em outros sistemas não faz nada.
pub fn set_folder_icon(dir: &Path) {
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        use windows_sys::Win32::Storage::FileSystem::{
            FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_READONLY, FILE_ATTRIBUTE_SYSTEM, GetFileAttributesW, SetFileAttributesW,
        };
        let Ok(exe) = std::env::current_exe() else { return };
        let idx = match crate::familia::logo::ICONE_ARQUIVO {
            crate::familia::logo::IconeArquivo::Chip => -2,
            crate::familia::logo::IconeArquivo::Codigo => -3,
        };
        let ini = dir.join("desktop.ini");
        let body = format!("[.ShellClassInfo]\r\nIconResource={},{idx}\r\nInfoTip=Projeto da Alpha IDE\r\n", exe.display());
        if std::fs::read_to_string(&ini).ok().as_deref() == Some(body.as_str()) {
            return;
        }
        let wide = |p: &Path| p.as_os_str().encode_wide().chain(Some(0)).collect::<Vec<u16>>();
        unsafe { SetFileAttributesW(wide(&ini).as_ptr(), 0x80) }; // NORMAL, para poder regravar
        if std::fs::write(&ini, body).is_ok() {
            unsafe {
                SetFileAttributesW(wide(&ini).as_ptr(), FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM);
                let d = wide(dir);
                let a = GetFileAttributesW(d.as_ptr());
                if a != u32::MAX {
                    SetFileAttributesW(d.as_ptr(), a | FILE_ATTRIBUTE_READONLY);
                }
            }
        }
    }
    #[cfg(not(windows))]
    let _ = dir;
}

pub fn header(lang: Lang, board_label: &str, project: &str) -> String {
    let c = lang.comment();
    format!(
        "{c} Projeto: {project}\n{c} Linguagem: {}\n{c} Placa: {board_label}\n{c} Gerado por Alpha IDE\n\n\n",
        lang.label()
    )
}

/// Código inicial de cada placa (mesmos modelos da versão PyQt6).
pub fn stub(board_id: &str, lang: Lang, file_name: &str) -> String {
    let base = Path::new(file_name).file_stem().unwrap_or_default().to_string_lossy().to_string();
    match lang {
        Lang::Verilog => fpga::template_verilog(&base),
        Lang::Python => match board_id {
            "rpi_pico" => format!("# -*- coding: utf-8 -*-\n# {base} -- Raspberry Pi Pico (MicroPython)\n\nfrom machine import Pin\nfrom time import sleep\n\nled = Pin(25, Pin.OUT)\n\nwhile True:\n    led.on()\n    sleep(0.5)\n    led.off()\n    sleep(0.5)\n"),
            "rpi_pico2" => format!("# -*- coding: utf-8 -*-\n# {base} -- Raspberry Pi Pico 2 (MicroPython)\n\nfrom machine import Pin\nfrom time import sleep\n\nled = Pin(25, Pin.OUT)\n\nwhile True:\n    led.toggle()\n    sleep(0.5)\n"),
            AUTO_BOARD => format!("# -*- coding: utf-8 -*-\n# {base} -- MicroPython (a placa é a que você conectar)\n\nfrom machine import Pin\nfrom time import sleep\n\nwhile True:\n    sleep(1)\n"),
            _ => format!("#!/usr/bin/env python\n# {base}\n\n"),
        },
        Lang::C | Lang::Ino => match board_id {
            "esp32" => format!("/* {base} -- ESP32 (ESP-IDF) */\n#include <stdio.h>\n#include \"freertos/FreeRTOS.h\"\n#include \"freertos/task.h\"\n#include \"driver/gpio.h\"\n#include \"esp_log.h\"\n\nstatic const char *TAG = \"app\";\n\nvoid app_main(void) {{\n    ESP_LOGI(TAG, \"Iniciando...\");\n}}\n"),
            "esp32s3" => format!("/* {base} -- ESP32-S3 (ESP-IDF) */\n#include \"freertos/FreeRTOS.h\"\n#include \"driver/gpio.h\"\n\nvoid app_main(void) {{\n}}\n"),
            "esp32c3" => format!("/* {base} -- ESP32-C3 (ESP-IDF) */\n#include \"freertos/FreeRTOS.h\"\n\nvoid app_main(void) {{\n}}\n"),
            "cardputer" => format!("/* {base} -- M5Stack Cardputer (ESP32-S3) */\n#include <M5Cardputer.h>\n\nvoid setup() {{\n    auto cfg = M5.config();\n    M5Cardputer.begin(cfg, true);\n    M5Cardputer.Display.setRotation(1);\n    M5Cardputer.Display.setTextSize(2);\n    M5Cardputer.Display.drawString(\"Alpha IDE\", 10, 10);\n}}\n\nvoid loop() {{\n    M5Cardputer.update();\n}}\n"),
            "arduino_r4_wifi" => format!("/* {base} -- Arduino UNO R4 WiFi */\n\nvoid setup() {{\n    Serial.begin(9600);\n    pinMode(LED_BUILTIN, OUTPUT);\n}}\n\nvoid loop() {{\n    digitalWrite(LED_BUILTIN, HIGH); delay(500);\n    digitalWrite(LED_BUILTIN, LOW);  delay(500);\n}}\n"),
            "pic18f4550" => format!("/* {base} -- PIC18F4550 (XC8)\n * Bootloader: mikroElektronika HID\n * Cristal: 8 MHz\n *\n * NAO incluir #pragma config — os config bits ja foram gravados\n * pelo bootloader via ICSP.\n *\n * Gravar: Ctrl+R (compilar) -> Ctrl+E (gravar .hex via bootloader HID)\n */\n\n#include <xc.h>\n#define _XTAL_FREQ 8000000UL   /* cristal real: 8 MHz */\n\nvoid main(void) {{\n    TRISDbits.TRISD0 = 0;   /* RD0 como saida (LED) */\n    LATDbits.LATD0   = 0;\n\n    while (1) {{\n        /* seu codigo aqui */\n    }}\n}}\n"),
            _ if lang == Lang::Ino => format!("/* {base} */\n\nvoid setup() {{\n    Serial.begin(9600);\n}}\n\nvoid loop() {{\n}}\n"),
            _ => format!("/* {base} */\nvoid main(void) {{\n}}\n"),
        },
    }
}

/// Nome padrão do arquivo principal.
pub fn default_name(board_id: &str, lang: Lang) -> &'static str {
    match (board_id, lang) {
        (_, Lang::Ino) => "sketch",
        (_, Lang::Verilog) => "top",
        ("esp32" | "esp32s3" | "esp32c3", Lang::C) => "app_main",
        _ => "main",
    }
}

/// Cria o arquivo `Nome.alf` com o `projeto.json`, o arquivo principal e `build/`.
/// Retorna o caminho do .alf.
pub fn create(folder: &Path, name: &str, board_id: &str, lang: Lang, file_stem: &str) -> std::io::Result<PathBuf> {
    let alf = folder.join(format!("{name}.{}", crate::familia::EXTENSAO_PROJETO));
    let stage = std::env::temp_dir().join(format!("alpha-novo-{}-{}", std::process::id(), chrono::Local::now().format("%H%M%S%f"))).join(name);
    let r = fill_new(&stage, name, board_id, lang, file_stem).and_then(|_| pacote::pack(&stage, &alf).map_err(std::io::Error::other));
    let _ = std::fs::remove_dir_all(stage.parent().unwrap_or(&stage));
    r.map(|_| alf)
}

fn fill_new(dir: &Path, name: &str, board_id: &str, lang: Lang, file_stem: &str) -> std::io::Result<()> {
    let dir = dir.to_path_buf();
    std::fs::create_dir_all(&dir)?;
    let meta = Meta {
        nome: name.to_string(),
        linguagem: lang.id().to_string(),
        placa: board_id.to_string(),
        bootloader: if board_id == "pic18f4550" { "mikroe_hid".into() } else { String::new() },
    };
    // arduino-cli: <projeto>/<arquivo>/<arquivo>.ino
    let file_dir = if lang == Lang::Ino { dir.join(file_stem) } else { dir.clone() };
    std::fs::create_dir_all(&file_dir)?;
    let file = file_dir.join(format!("{file_stem}.{}", lang.ext()));
    let label = if board_id == AUTO_BOARD { "Auto-selecionar (a placa conectada)" } else { boards::board(board_id).name };
    let body = if lang == Lang::Verilog {
        stub(board_id, lang, &file.file_name().unwrap().to_string_lossy())
    } else {
        header(lang, label, name) + &stub(board_id, lang, &file.file_name().unwrap().to_string_lossy())
    };
    std::fs::write(&file, body)?;
    if lang == Lang::Verilog {
        std::fs::write(file.with_extension("cst"), fpga::template_cst())?;
    }
    std::fs::create_dir_all(dir.join(BUILD_DIR))?;
    write_manifest(&dir, &Alf::new(meta, rel(&dir, &file)))?;
    Ok(())
}

/// Procura o projeto na pasta do arquivo ou nas de cima (sketch .ino, subpastas).
pub fn meta_for_file(file: &Path) -> Option<(PathBuf, Meta)> {
    let mut d = file.parent();
    for _ in 0..3 {
        let dir = d?;
        if let Some(m) = read_meta(dir) {
            return Some((dir.to_path_buf(), m));
        }
        d = dir.parent();
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ligacao_com_o_eletrosim_fica_no_projeto() {
        let root = std::env::temp_dir().join(format!("alpha_esim_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let dir = root.join("pisca.alf");
        std::fs::create_dir_all(&dir).unwrap();
        write_manifest(&dir, &Alf::new(Meta { nome: "pisca".into(), linguagem: "c".into(), placa: "pic18f4550".into(), bootloader: String::new() }, "main.c".into())).unwrap();
        assert_eq!(read_eletrosim(&dir), None);
        let esquema = dir.join("placa.esim").display().to_string();
        write_eletrosim(&dir, Some(LigacaoEletroSim { esquema, referencia: " U2 ".into() })).unwrap();
        let l = read_eletrosim(&dir).unwrap();
        assert_eq!(l.esquema, "placa.esim");
        assert_eq!(l.referencia, "U2");
        let txt = std::fs::read_to_string(dir.join(MANIFEST)).unwrap();
        assert!(txt.contains("\"eletrosim\"") && txt.contains("\"ref\": \"U2\""));
        write_eletrosim(&dir, Some(LigacaoEletroSim::default())).unwrap();
        assert!(!std::fs::read_to_string(dir.join(MANIFEST)).unwrap().contains("eletrosim"));
        let _ = std::fs::remove_dir_all(&root);
    }
    #[test]
    fn cria_projeto_pic_e_ino() {
        let root = std::env::temp_dir().join(format!("alpha_proj_{}", std::process::id()));
        let alf = create(&root, "pisca", "pic18f4550", Lang::C, "main").unwrap();
        assert_eq!(alf, root.join("pisca.alf"));
        assert!(pacote::is_package(&alf));
        let (dir, meta, main) = open_project(&alf).unwrap();
        let f = main.unwrap();
        assert!(f.ends_with("pisca/main.c"));
        let txt = std::fs::read_to_string(&f).unwrap();
        assert!(txt.starts_with("// Projeto: pisca\n// Linguagem: C\n// Placa: PIC18F4550"));
        assert!(txt.contains("#include <xc.h>"));
        assert!(dir.join("projeto.json").is_file() && dir.join("build").is_dir());
        assert_eq!(meta.bootloader, "mikroe_hid");
        assert_eq!(display_name(&dir), "pisca");
        assert_eq!(display_name(&alf), "pisca");
        assert_eq!(location(&dir), std::fs::canonicalize(&alf).unwrap());
        let (m, prev) = peek(&alf).unwrap();
        assert_eq!(m.placa, "pic18f4550");
        assert!(prev.contains("#include <xc.h>"));
        let alf2 = create(&root, "r4", "arduino_r4_wifi", Lang::Ino, "sketch").unwrap();
        let (d2, _, main) = open_project(&alf2).unwrap();
        let f = main.unwrap();
        assert!(f.ends_with("r4/sketch/sketch.ino"));
        assert_eq!(meta_for_file(&f).unwrap().1.placa, "arduino_r4_wifi");
        let alf3 = create(&root, "livre", AUTO_BOARD, Lang::Python, "main").unwrap();
        assert_eq!(peek(&alf3).unwrap().0.placa, "auto");
        for d in [dir, d2] {
            let _ = std::fs::remove_dir_all(d.parent().unwrap());
        }
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn alf_aberto_e_antigo_migrado() {
        let root = std::env::temp_dir().join(format!("alpha_alf_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        // pasta .alf da versão anterior (2): vira arquivo
        let pasta = root.join("pisca.alf");
        std::fs::create_dir_all(pasta.join("build")).unwrap();
        std::fs::write(pasta.join("main.py"), "print(1)").unwrap();
        std::fs::write(pasta.join(MANIFEST), r#"{"format":"alpha-ide","version":2,"nome":"pisca","linguagem":"python","placa":"rpi_pico","principal":"main.py"}"#).unwrap();
        let (d, m, main) = open_project(&pasta).unwrap();
        assert!(pacote::is_package(&pasta));
        assert_eq!(m.linguagem, "python");
        assert_eq!(main.unwrap(), d.join("main.py"));
        // um arquivo de dentro da pasta de trabalho abre o mesmo projeto
        assert_eq!(open_project(&d.join("main.py")).unwrap().0, d);
        // projeto da versão 1: pasta comum com Nome.alf (arquivo JSON) dentro
        let old = root.join("velho");
        std::fs::create_dir_all(&old).unwrap();
        std::fs::write(old.join("main.c"), "void main(void){}").unwrap();
        std::fs::write(old.join("velho.alf"), r#"{"format":"alpha-ide","version":1,"nome":"velho","linguagem":"c","placa":"esp32","principal":"main.c"}"#).unwrap();
        let (d1, m, main) = open_project(&old.join("velho.alf")).unwrap();
        assert!(!old.exists() && pacote::is_package(&root.join("velho.alf")));
        assert!(d1.join(MANIFEST).is_file() && !d1.join("velho.alf").exists());
        assert_eq!(m.placa, "esp32");
        assert_eq!(main.unwrap(), d1.join("main.c"));
        // projeto da versão PyQt6: só alphaide.json
        let py = root.join("antigo");
        std::fs::create_dir_all(&py).unwrap();
        std::fs::write(py.join("antigo.py"), "print(1)").unwrap();
        std::fs::write(py.join("alphaide.json"), r#"{"nome":"antigo","linguagem":"python","placa":"rpi_pico"}"#).unwrap();
        let (d2, _, main) = open_project(&py).unwrap();
        assert!(pacote::is_package(&root.join("antigo.alf")));
        assert_eq!(read_alf(&d2.join(MANIFEST)).unwrap().principal, "antigo.py");
        assert_eq!(main.unwrap(), d2.join("antigo.py"));
        // .alf de outro programa é recusado e fica como está
        let falso = root.join("x.alf");
        std::fs::create_dir_all(&falso).unwrap();
        std::fs::write(falso.join(MANIFEST), r#"{"format":"outro","version":1}"#).unwrap();
        assert!(open_project(&falso).is_err());
        assert!(falso.is_dir());
        for d in [d, d1, d2] {
            let _ = std::fs::remove_dir_all(d.parent().unwrap());
        }
        let _ = std::fs::remove_dir_all(&root);
    }
}
