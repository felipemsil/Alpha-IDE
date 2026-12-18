//! Projetos: projetos/<nome>/<arquivo> + alphaide.json, cabeçalho e modelos por placa.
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

pub fn read_meta(dir: &Path) -> Option<Meta> {
    let s = std::fs::read_to_string(dir.join("alphaide.json")).ok()?;
    serde_json::from_str(&s).ok()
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
    Ok(file)
}

/// Procura alphaide.json na pasta do arquivo ou na de cima (sketch .ino).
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
}
