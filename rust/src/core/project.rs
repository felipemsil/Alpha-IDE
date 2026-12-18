//! Projetos: projetos/<nome>/<arquivo> + <nome>.alf (e alphaide.json, que a versão PyQt6 lê),
//! cabeçalho e modelos por placa.
use super::boards::{self, Lang};
use super::fpga;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

#[derive(Serialize, Deserialize, Clone, Debug, Default, PartialEq)]
pub struct Meta {
    #[serde(default)]
    pub nome: String,
    #[serde(default)]
    pub linguagem: String,
    #[serde(default)]
    pub placa: String,
    #[serde(default)]
    pub bootloader: String,
}

/// Identificação gravada em todo arquivo .alf.
pub const ALF_FORMAT: &str = "alpha-ide";
pub const ALF_VERSION: u32 = 1;

/// Conteúdo de um arquivo de projeto .alf (JSON).
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Alf {
    pub format: String,
    pub version: u32,
    #[serde(flatten)]
    pub meta: Meta,
    /// Arquivo principal, relativo à pasta do projeto (com `/`).
    #[serde(default)]
    pub principal: String,
}

impl Alf {
    pub fn new(meta: Meta, principal: String) -> Self {
        Self { format: ALF_FORMAT.into(), version: ALF_VERSION, meta, principal }
    }
}

/// É um arquivo .alf?
pub fn is_alf(p: &Path) -> bool {
    p.extension().is_some_and(|e| e.eq_ignore_ascii_case(crate::familia::EXTENSAO_PROJETO))
}

/// Lê e confere um .alf.
pub fn read_alf(path: &Path) -> Result<Alf, String> {
    let s = std::fs::read_to_string(path).map_err(|e| format!("não consegui ler {}: {e}", path.display()))?;
    let a: Alf = serde_json::from_str(&s).map_err(|e| format!("{} não é um projeto .alf válido: {e}", path.display()))?;
    if a.format != ALF_FORMAT {
        return Err(format!("{} não é um projeto da Alpha IDE (formato \"{}\")", path.display(), a.format));
    }
    if a.version > ALF_VERSION {
        return Err(format!("{} foi salvo por uma Alpha IDE mais nova (versão {} do formato)", path.display(), a.version));
    }
    Ok(a)
}

/// O .alf da pasta: <pasta>.alf, senão o primeiro .alf que houver.
pub fn find_alf(dir: &Path) -> Option<PathBuf> {
    let name = dir.file_name()?.to_string_lossy().to_string();
    let own = dir.join(format!("{name}.{}", crate::familia::EXTENSAO_PROJETO));
    if own.is_file() {
        return Some(own);
    }
    let mut v: Vec<PathBuf> = std::fs::read_dir(dir).ok()?.flatten().map(|e| e.path()).filter(|p| p.is_file() && is_alf(p)).collect();
    v.sort();
    v.into_iter().next()
}

fn write_alf_file(dir: &Path, alf: &Alf) -> std::io::Result<PathBuf> {
    let name = if alf.meta.nome.is_empty() { dir.file_name().unwrap_or_default().to_string_lossy().to_string() } else { alf.meta.nome.clone() };
    let path = dir.join(format!("{name}.{}", crate::familia::EXTENSAO_PROJETO));
    std::fs::write(&path, serde_json::to_string_pretty(alf).unwrap() + "\n")?;
    Ok(path)
}

fn rel(dir: &Path, file: &Path) -> String {
    file.strip_prefix(dir).unwrap_or(file).to_string_lossy().replace('\\', "/")
}

/// Meta do projeto: do .alf se houver, senão do alphaide.json (projetos da versão PyQt6).
pub fn read_meta(dir: &Path) -> Option<Meta> {
    if let Some(a) = find_alf(dir).and_then(|p| read_alf(&p).ok()) {
        return Some(a.meta);
    }
    let s = std::fs::read_to_string(dir.join("alphaide.json")).ok()?;
    serde_json::from_str(&s).ok()
}

/// Arquivo principal do projeto: o que o .alf indica, senão nome.c/.py/.ino/.v, senão o primeiro desses.
pub fn main_file(dir: &Path) -> Option<PathBuf> {
    if let Some(a) = find_alf(dir).and_then(|p| read_alf(&p).ok()) {
        if !a.principal.is_empty() {
            let p = dir.join(&a.principal);
            if p.is_file() {
                return Some(p);
            }
        }
    }
    let name = dir.file_name()?.to_string_lossy().to_string();
    for ext in ["c", "py", "ino", "v"] {
        for p in [dir.join(format!("{name}.{ext}")), dir.join(&name).join(format!("{name}.{ext}"))] {
            if p.is_file() {
                return Some(p);
            }
        }
    }
    let mut files: Vec<PathBuf> = std::fs::read_dir(dir)
        .ok()?
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.is_file() && matches!(p.extension().and_then(|e| e.to_str()), Some("c" | "py" | "ino" | "v")))
        .collect();
    files.sort();
    files.into_iter().next()
}

/// Garante que um projeto antigo (só com alphaide.json) ganhe o seu .alf. Não mexe em nada mais.
pub fn ensure_alf(dir: &Path) -> Option<PathBuf> {
    if let Some(p) = find_alf(dir) {
        return Some(p);
    }
    let s = std::fs::read_to_string(dir.join("alphaide.json")).ok()?;
    let mut meta: Meta = serde_json::from_str(&s).ok()?;
    if meta.nome.is_empty() {
        meta.nome = dir.file_name()?.to_string_lossy().to_string();
    }
    let principal = main_file(dir).map(|f| rel(dir, &f)).unwrap_or_default();
    match write_alf_file(dir, &Alf::new(meta, principal)) {
        Ok(p) => {
            log::info!(target: "alpha_ide::projeto", "Projeto {} ganhou o arquivo {}", dir.display(), p.display());
            Some(p)
        }
        Err(e) => {
            log::warn!(target: "alpha_ide::projeto", "Não consegui criar o .alf em {}: {e}", dir.display());
            None
        }
    }
}

/// Abre um .alf: devolve a pasta, a meta e o arquivo principal (se achar).
pub fn open_alf(path: &Path) -> Result<(PathBuf, Meta, Option<PathBuf>), String> {
    let a = read_alf(path)?;
    let dir = path.parent().map(Path::to_path_buf).unwrap_or_default();
    let main = main_file(&dir);
    Ok((dir, a.meta, main))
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

/// Cria a pasta do projeto, alphaide.json e o arquivo principal. Retorna o caminho do arquivo.
pub fn create(folder: &Path, name: &str, board_id: &str, lang: Lang, file_stem: &str) -> std::io::Result<PathBuf> {
    let dir = folder.join(name);
    std::fs::create_dir_all(&dir)?;
    let meta = Meta {
        nome: name.to_string(),
        linguagem: lang.id().to_string(),
        placa: board_id.to_string(),
        bootloader: if board_id == "pic18f4550" { "mikroe_hid".into() } else { String::new() },
    };
    // alphaide.json continua para a versão PyQt6 abrir o mesmo projeto.
    std::fs::write(dir.join("alphaide.json"), serde_json::to_string_pretty(&meta).unwrap())?;
    // arduino-cli: <pasta>/<nome>/<nome>.ino
    let file_dir = if lang == Lang::Ino { dir.join(file_stem) } else { dir.clone() };
    std::fs::create_dir_all(&file_dir)?;
    let file = file_dir.join(format!("{file_stem}.{}", lang.ext()));
    let b = boards::board(board_id);
    let body = if lang == Lang::Verilog {
        stub(board_id, lang, &file.file_name().unwrap().to_string_lossy())
    } else {
        header(lang, b.name, name) + &stub(board_id, lang, &file.file_name().unwrap().to_string_lossy())
    };
    std::fs::write(&file, body)?;
    if lang == Lang::Verilog {
        std::fs::write(file.with_extension("cst"), fpga::template_cst())?;
    }
    std::fs::create_dir_all(dir.join("build"))?;
    write_alf_file(&dir, &Alf::new(meta, rel(&dir, &file)))?;
    Ok(file)
}

/// Procura o .alf (ou alphaide.json) na pasta do arquivo ou na de cima (sketch .ino).
pub fn meta_for_file(file: &Path) -> Option<(PathBuf, Meta)> {
    let mut d = file.parent();
    for _ in 0..2 {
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
    fn cria_projeto_pic_e_ino() {
        let root = std::env::temp_dir().join(format!("alpha_proj_{}", std::process::id()));
        let f = create(&root, "pisca", "pic18f4550", Lang::C, "main").unwrap();
        assert!(f.ends_with("pisca/main.c"));
        let txt = std::fs::read_to_string(&f).unwrap();
        assert!(txt.starts_with("// Projeto: pisca\n// Linguagem: C\n// Placa: PIC18F4550"));
        assert!(txt.contains("#include <xc.h>"));
        let m = read_meta(&root.join("pisca")).unwrap();
        assert_eq!(m.bootloader, "mikroe_hid");
        let f = create(&root, "r4", "arduino_r4_wifi", Lang::Ino, "sketch").unwrap();
        assert!(f.ends_with("r4/sketch/sketch.ino"));
        assert_eq!(meta_for_file(&f).unwrap().1.placa, "arduino_r4_wifi");
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn alf_criado_lido_e_migrado() {
        let root = std::env::temp_dir().join(format!("alpha_alf_{}", std::process::id()));
        let f = create(&root, "pisca", "rpi_pico", Lang::Python, "main").unwrap();
        let dir = root.join("pisca");
        let alf = dir.join("pisca.alf");
        assert!(alf.is_file());
        let a = read_alf(&alf).unwrap();
        assert_eq!(a.format, "alpha-ide");
        assert_eq!(a.principal, "main.py");
        assert_eq!(a.meta.placa, "rpi_pico");
        let (d, m, main) = open_alf(&alf).unwrap();
        assert_eq!(d, dir);
        assert_eq!(m.linguagem, "python");
        assert_eq!(main.unwrap(), f);
        // projeto antigo, só com alphaide.json: ganha o .alf ao abrir
        std::fs::remove_file(&alf).unwrap();
        assert!(find_alf(&dir).is_none());
        assert_eq!(read_meta(&dir).unwrap().placa, "rpi_pico");
        let novo = ensure_alf(&dir).unwrap();
        assert_eq!(novo, alf);
        assert_eq!(read_alf(&novo).unwrap().principal, "main.py");
        // .alf de outro programa é recusado
        let falso = dir.join("x.alf");
        std::fs::write(&falso, r#"{"format":"outro","version":1}"#).unwrap();
        assert!(read_alf(&falso).is_err());
        let _ = std::fs::remove_dir_all(&root);
    }
}
