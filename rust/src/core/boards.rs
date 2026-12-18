//! Placas suportadas, mapa VID:PID e dados de compilação por placa.

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Lang {
    Python,
    C,
    Ino,
    Verilog,
}

impl Lang {
    pub const ALL: [Lang; 4] = [Lang::Python, Lang::C, Lang::Ino, Lang::Verilog];
    pub fn id(self) -> &'static str {
        match self {
            Lang::Python => "python",
            Lang::C => "c",
            Lang::Ino => "ino",
            Lang::Verilog => "verilog",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Lang::Python => "Python",
            Lang::C => "C",
            Lang::Ino => "Arduino (.ino)",
            Lang::Verilog => "Verilog",
        }
    }
    pub fn ext(self) -> &'static str {
        match self {
            Lang::Python => "py",
            Lang::C => "c",
            Lang::Ino => "ino",
            Lang::Verilog => "v",
        }
    }
    pub fn from_id(s: &str) -> Option<Lang> {
        Lang::ALL.into_iter().find(|l| l.id() == s)
    }
    pub fn from_ext(ext: &str) -> Option<Lang> {
        match ext.to_ascii_lowercase().as_str() {
            "py" => Some(Lang::Python),
            "c" | "h" | "cpp" | "hpp" => Some(Lang::C),
            "ino" => Some(Lang::Ino),
            "v" | "sv" => Some(Lang::Verilog),
            _ => None,
        }
    }
    /// Comentário de linha usado no cabeçalho do projeto.
    pub fn comment(self) -> &'static str {
        if self == Lang::Python { "#" } else { "//" }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Board {
    pub id: &'static str,
    pub name: &'static str,
    pub chip: &'static str,
    pub default_lang: Lang,
    pub langs: &'static [Lang],
    /// Roda MicroPython (mpremote).
    pub micropython: bool,
    /// FQBN do arduino-cli, quando a placa compila sketches.
    pub fqbn: Option<&'static str>,
}

pub const BOARDS: &[Board] = &[
    Board { id: "rpi_pico", name: "Raspberry Pi Pico", chip: "RP2040", default_lang: Lang::Python,
            langs: &[Lang::Python, Lang::C, Lang::Ino], micropython: true, fqbn: Some("rp2040:rp2040:rpipico") },
    Board { id: "rpi_pico2", name: "Raspberry Pi Pico 2", chip: "RP2350", default_lang: Lang::Python,
            langs: &[Lang::Python, Lang::C], micropython: true, fqbn: None },
    Board { id: "esp32", name: "ESP32", chip: "Xtensa LX6", default_lang: Lang::C,
            langs: &[Lang::C, Lang::Python], micropython: true, fqbn: Some("esp32:esp32:esp32") },
    Board { id: "esp32s3", name: "ESP32-S3", chip: "Xtensa LX7", default_lang: Lang::C,
            langs: &[Lang::C, Lang::Python], micropython: true, fqbn: Some("esp32:esp32:esp32s3") },
    Board { id: "esp32c3", name: "ESP32-C3", chip: "RISC-V", default_lang: Lang::C,
            langs: &[Lang::C, Lang::Python], micropython: true, fqbn: Some("esp32:esp32:esp32c3") },
    Board { id: "cardputer", name: "M5Stack Cardputer", chip: "ESP32-S3", default_lang: Lang::Ino,
            langs: &[Lang::Ino], micropython: false, fqbn: Some("esp32:esp32:m5stack_cardputer") },
    Board { id: "arduino_r4_wifi", name: "Arduino UNO R4 WiFi", chip: "RA4M1 + ESP32-S3", default_lang: Lang::C,
            langs: &[Lang::C, Lang::Ino], micropython: false, fqbn: Some("arduino:renesas_uno:unor4wifi") },
    Board { id: "pic18f4550", name: "PIC18F4550", chip: "PIC18F4550", default_lang: Lang::C,
            langs: &[Lang::C], micropython: false, fqbn: None },
    Board { id: "tang_nano_9k", name: "Tang Nano 9K (FPGA)", chip: "Gowin GW1NR-9", default_lang: Lang::Verilog,
            langs: &[Lang::Verilog], micropython: false, fqbn: None },
];

pub fn board(id: &str) -> &'static Board {
    BOARDS.iter().find(|b| b.id == id).unwrap_or(&BOARDS[0])
}

/// FQBN para um id de placa (padrão arduino:avr:uno, como na versão Python).
pub fn fqbn_for(id: &str) -> &'static str {
    match id {
        "arduino_uno" => "arduino:avr:uno",
        _ => BOARDS.iter().find(|b| b.id == id).and_then(|b| b.fqbn).unwrap_or("arduino:avr:uno"),
    }
}

/// MCU para o xc8-cc: "pic18f4550" → "18F4550".
pub fn xc8_mcu(id: &str) -> String {
    id.to_ascii_uppercase().replace("PIC", "")
}

/// IDs HID do bootloader mikroE (El Profe Zurco e genéricos).
pub const MIKROE_HID_IDS: &[(u16, u16)] = &[(0x2DBC, 0x0001), (0x1234, 0x0001), (0x0001, 0x0001)];
pub const MIKROE_KEYWORDS: &[&str] = &["mikro", "bootloader", "zurco"];

/// (vid, pid, id da placa, descrição)
pub const VID_PID_MAP: &[(u16, u16, &str, &str)] = &[
    (0x2E8A, 0x0005, "rpi_pico", "Pico (MicroPython)"),
    (0x2E8A, 0x000A, "rpi_pico", "Pico (C SDK)"),
    (0x2E8A, 0x0003, "rpi_pico", "Pico (BOOTSEL)"),
    (0x2E8A, 0x000F, "rpi_pico2", "Pico 2"),
    (0x303A, 0x1001, "esp32s3", "ESP32-S3 USB-JTAG"),
    (0x303A, 0x0002, "esp32s3", "ESP32-S2"),
    (0x10C4, 0xEA60, "esp32", "CP2102"),
    (0x10C4, 0xEA63, "esp32", "CP2104"),
    (0x0403, 0x6001, "esp32", "FTDI"),
    (0x1A86, 0x55D4, "esp32", "CH9102F"),
    (0x1A86, 0x7523, "esp32", "CH340"),
    (0x2341, 0x0043, "arduino_uno", "Arduino UNO"),
    (0x2341, 0x1002, "arduino_r4_wifi", "UNO R4 WiFi"),
    (0x2341, 0x0069, "arduino_r4_wifi", "UNO R4 (bootloader)"),
    (0x04D8, 0xEB78, "pic18f4550", "PIC USB-uC"),
    (0x04D8, 0x003F, "pic18f4550", "PIC AN1310"),
    (0x04D8, 0x000A, "pic18f4550", "PIC CDC"),
    (0x04D8, 0x0000, "pic18f4550", "PIC app"),
    (0x2DBC, 0x0001, "pic18f4550", "PIC mikroE HID"),
    (0x1234, 0x0001, "pic18f4550", "PIC mikroE HID"),
];

pub fn lookup_vid_pid(vid: u16, pid: u16) -> Option<(&'static str, &'static str)> {
    VID_PID_MAP.iter().find(|e| e.0 == vid && e.1 == pid).map(|e| (e.2, e.3))
}

/// Rótulos de volume do bootloader MSD do PIC (Windows).
pub const PIC_MSD_LABELS: &[&str] =
    &["PIC18F4550", "PICX5550", "PICBOOT", "PIC_BOOT", "PIC BOOT", "USBUSC", "PIC18F4X", "USB_MSD"];

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn fqbn_e_mcu() {
        assert_eq!(fqbn_for("esp32s3"), "esp32:esp32:esp32s3");
        assert_eq!(fqbn_for("arduino_r4_wifi"), "arduino:renesas_uno:unor4wifi");
        assert_eq!(fqbn_for("cardputer"), "esp32:esp32:m5stack_cardputer");
        assert_eq!(fqbn_for("pic18f4550"), "arduino:avr:uno");
        assert_eq!(xc8_mcu("pic18f4550"), "18F4550");
        assert_eq!(lookup_vid_pid(0x1A86, 0x7523).unwrap().0, "esp32");
    }
}
