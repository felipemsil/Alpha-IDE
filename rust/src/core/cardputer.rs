//! M5Stack Cardputer ADV (ESP32-S3) pelo USB-C: gravação de .bin com o
//! espflash usado como biblioteca, numa thread que manda log e progresso.
//!
//! Mapa de flash do Alpha Launcher (firmware/cardputer/AlphaLauncher/partitions.csv):
//!   0x0000   bootloader          (só na imagem "merged")
//!   0x8000   tabela de partições (só na imagem "merged")
//!   0xE000   otadata  — apagar faz o chip voltar ao launcher
//!   0x10000  factory  — o launcher
//!   0x190000 ota_0    — o app instalado
use crossbeam_channel::{Receiver, unbounded};
use std::path::PathBuf;

pub const ESPRESSIF_VID: u16 = 0x303A;
pub const OTADATA_ADDR: u32 = 0xE000;
pub const OTADATA_SIZE: u32 = 0x2000;
pub const APP_SLOT_ADDR: u32 = 0x19_0000;
pub const APP_SLOT_SIZE: usize = 0x50_0000;
pub const FLASH_SIZE: usize = 8 * 1024 * 1024;
const IMG_MAGIC: u8 = 0xE9;
const CHIP_ID_ESP32S3: u16 = 0x0009;
/// Placa do launcher, com a memória de 8 MB do Cardputer ADV: sem `FlashSize=8M` o núcleo
/// ESP32 usa 4 MB, e a tabela de partições do launcher vai até 8 MB.
pub const FQBN: &str = "esp32:esp32:m5stack_cardputer:FlashSize=8M";
pub const ESP32_INDEX_URL: &str = "https://espressif.github.io/arduino-esp32/package_esp32_index.json";

/// Que tipo de .bin é.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum BinKind {
    /// Imagem completa (bootloader + partições + app), grava no 0x0.
    Merged,
    /// Só o app: vai para o espaço de app do launcher (ota_0).
    App,
}

/// Analisa o arquivo antes de gravar. Devolve o tipo e avisos.
pub fn classify(data: &[u8]) -> Result<(BinKind, Vec<String>), String> {
    let mut warn = Vec::new();
    if data.len() < 0x20 {
        return Err("arquivo pequeno demais para ser um firmware ESP32".into());
    }
    if data[0] != IMG_MAGIC {
        return Err(format!("não é uma imagem ESP32 (primeiro byte 0x{:02X}, esperado 0xE9)", data[0]));
    }
    let chip = u16::from_le_bytes([data[12], data[13]]);
    if data.len() > 0x8002 && data[0x8000] == 0xAA && data[0x8001] == 0x50 {
        if data.len() > FLASH_SIZE {
            return Err(format!("imagem de {} KB não cabe nos 8 MB do Cardputer", data.len() / 1024));
        }
        if chip != CHIP_ID_ESP32S3 {
            warn.push(format!("o bootloader diz chip 0x{chip:04X}, o Cardputer é ESP32-S3 (0x0009)"));
        }
        return Ok((BinKind::Merged, warn));
    }
    if chip != CHIP_ID_ESP32S3 {
        return Err(format!("feito para outro chip (id 0x{chip:04X}); o Cardputer é ESP32-S3"));
    }
    if data.len() > APP_SLOT_SIZE {
        return Err(format!(
            "app de {} KB não cabe no espaço de app ({} KB)",
            data.len() / 1024,
            APP_SLOT_SIZE / 1024
        ));
    }
    Ok((BinKind::App, warn))
}

/// Porta serial vista pela IDE; `esp` marca o USB nativo do ESP32-S3.
#[derive(Clone, Debug, PartialEq)]
pub struct Port {
    pub name: String,
    pub esp: bool,
    pub label: String,
}

pub fn list_ports() -> Vec<Port> {
    let mut v: Vec<Port> = serialport::available_ports()
        .unwrap_or_default()
        .into_iter()
        .filter_map(|p| match p.port_type {
            serialport::SerialPortType::UsbPort(u) => {
                let esp = u.vid == ESPRESSIF_VID;
                let label = if esp {
                    "Cardputer / ESP32-S3 (USB nativo)".to_string()
                } else {
                    u.product.clone().unwrap_or_else(|| format!("USB {:04X}:{:04X}", u.vid, u.pid))
                };
                Some(Port { name: p.port_name, esp, label })
            }
            _ if cfg!(windows) => Some(Port { name: p.port_name, esp: false, label: String::new() }),
            _ => None,
        })
        .collect();
    v.sort_by(|a, b| b.esp.cmp(&a.esp).then(a.name.cmp(&b.name)));
    v
}

#[derive(Clone, Debug)]
pub enum Job {
    /// Grava um .bin (o tipo é detectado pelo conteúdo).
    Flash(PathBuf),
    /// Apaga o otadata: na próxima partida roda o launcher.
    BackToLauncher,
    /// Só conecta e mostra chip, flash e MAC.
    Info,
}

#[derive(Clone, Debug)]
pub enum Event {
    Log(String),
    Warn(String),
    /// (etapa, feito, total) em bytes.
    Progress(String, usize, usize),
    Done(Result<String, String>),
}

/// Roda o trabalho numa thread. A porta não pode estar aberta no monitor serial.
pub fn spawn(port: String, job: Job, fast: bool) -> Receiver<Event> {
    let (tx, rx) = unbounded();
    std::thread::spawn(move || {
        let r = run(&port, &job, fast, &tx);
        let _ = tx.send(Event::Done(r));
    });
    rx
}

struct Prog<'a> {
    tx: &'a crossbeam_channel::Sender<Event>,
    stage: String,
    total: usize,
}

impl espflash::target::ProgressCallbacks for Prog<'_> {
    fn init(&mut self, addr: u32, total: usize) {
        self.total = total;
        self.stage = format!("Gravando em 0x{addr:06X}");
        let _ = self.tx.send(Event::Progress(self.stage.clone(), 0, total));
    }
    fn update(&mut self, current: usize) {
        let _ = self.tx.send(Event::Progress(self.stage.clone(), current, self.total));
    }
    fn verifying(&mut self) {
        let _ = self.tx.send(Event::Progress("Verificando".into(), self.total, self.total));
    }
    fn finish(&mut self, skipped: bool) {
        if skipped {
            let _ = self.tx.send(Event::Log("Conteúdo já era igual, pulado.".into()));
        }
    }
}

fn run(port: &str, job: &Job, fast: bool, tx: &crossbeam_channel::Sender<Event>) -> Result<String, String> {
    use espflash::connection::{Connection, ResetAfterOperation, ResetBeforeOperation};
    use espflash::flasher::Flasher;
    use espflash::image_format::Segment;
    use espflash::target::Chip;
    use serialport::{FlowControl, SerialPortType, UsbPortInfo};

    let log = |s: String| {
        let _ = tx.send(Event::Log(s));
    };

    // Lê e confere o arquivo antes de mexer no aparelho.
    let file = match job {
        Job::Flash(path) => {
            let data = std::fs::read(path).map_err(|e| format!("não consegui ler {}: {e}", path.display()))?;
            let (kind, warns) = classify(&data)?;
            for w in warns {
                let _ = tx.send(Event::Warn(w));
            }
            Some((data, kind))
        }
        _ => None,
    };

    let info = serialport::available_ports()
        .unwrap_or_default()
        .into_iter()
        .find(|p| p.port_name == port)
        .and_then(|p| match p.port_type {
            SerialPortType::UsbPort(u) => Some(u),
            _ => None,
        })
        .unwrap_or(UsbPortInfo {
            vid: 0,
            pid: 0,
            serial_number: None,
            manufacturer: None,
            product: None,
            #[cfg(target_os = "macos")]
            interface: None,
        });

    log(format!("Abrindo {port}..."));
    let serial = serialport::new(port, 115_200)
        .flow_control(FlowControl::None)
        .open_native()
        .map_err(|e| format!("não consegui abrir {port}: {e} (feche o monitor serial e outros programas)"))?;
    let conn = Connection::new(
        serial,
        info,
        ResetAfterOperation::HardReset,
        ResetBeforeOperation::DefaultReset,
        115_200,
    );
    log("Entrando no modo de gravação...".into());
    let baud = if fast { Some(921_600) } else { None };
    let mut flasher = Flasher::connect(conn, true, true, true, Some(Chip::Esp32s3), baud).map_err(|e| {
        format!(
            "o Cardputer não respondeu: {e}. Se continuar, segure o botão G0, aperte o reset (ou religue) e tente de novo."
        )
    })?;
    match flasher.device_info() {
        Ok(d) => log(format!(
            "Conectado: {} rev {} · flash {:?} · MAC {}",
            d.chip,
            d.revision.map(|(a, b)| format!("{a}.{b}")).unwrap_or("?".into()),
            d.flash_size,
            d.mac_address.unwrap_or_default()
        )),
        Err(e) => {
            let _ = tx.send(Event::Warn(format!("não li os dados do chip: {e}")));
        }
    }

    let mut prog = Prog { tx, stage: String::new(), total: 0 };
    let msg = match (job, file) {
        (Job::Info, _) => "Cardputer encontrado.".to_string(),
        (Job::BackToLauncher, _) => {
            log("Apagando a escolha de partida (otadata)...".into());
            flasher
                .erase_region(OTADATA_ADDR, OTADATA_SIZE)
                .map_err(|e| format!("falha ao apagar otadata: {e}"))?;
            "Pronto: o Cardputer volta para o Alpha Launcher.".to_string()
        }
        (Job::Flash(_), Some((data, BinKind::Merged))) => {
            log(format!("Imagem completa de {} KB, gravando a partir de 0x0.", data.len() / 1024));
            flasher
                .write_bins_to_flash(&[Segment { addr: 0, data: data.into() }], &mut prog)
                .map_err(|e| format!("falha na gravação: {e}"))?;
            "Firmware gravado e verificado.".to_string()
        }
        (Job::Flash(_), Some((data, BinKind::App))) => {
            log(format!(
                "App de {} KB: vai para o espaço de app do launcher (0x{APP_SLOT_ADDR:06X}).",
                data.len() / 1024
            ));
            flasher
                .write_bins_to_flash(&[Segment { addr: APP_SLOT_ADDR, data: data.into() }], &mut prog)
                .map_err(|e| format!("falha na gravação: {e}"))?;
            flasher
                .erase_region(OTADATA_ADDR, OTADATA_SIZE)
                .map_err(|e| format!("falha ao apagar otadata: {e}"))?;
            "App gravado. O Cardputer abre o launcher; o app aparece em Apps (Enter abre).".to_string()
        }
        (Job::Flash(_), None) => unreachable!(),
    };
    log("Reiniciando o Cardputer...".into());
    let chip = flasher.chip();
    if let Err(e) = flasher.connection().reset_after(true, chip) {
        let _ = tx.send(Event::Warn(format!("não consegui reiniciar sozinho ({e}); aperte o reset.")));
    }
    Ok(msg)
}

/// Procura a pasta do firmware do launcher perto do executável ou da pasta atual.
pub fn find_launcher_sketch() -> Option<PathBuf> {
    let rel = ["firmware", "cardputer", "AlphaLauncher"];
    let mut starts: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        starts.push(exe);
    }
    if let Ok(cwd) = std::env::current_dir() {
        starts.push(cwd);
    }
    for s in starts {
        for dir in s.ancestors() {
            let p = rel.iter().fold(dir.to_path_buf(), |p, r| p.join(r));
            if p.join("AlphaLauncher.ino").is_file() {
                return Some(p);
            }
        }
    }
    None
}

/// Depois de compilar: acha o .bin completo (ou o do app) na pasta build.
pub fn find_built_bin(build: &std::path::Path) -> Option<PathBuf> {
    let rd: Vec<PathBuf> = std::fs::read_dir(build).ok()?.flatten().map(|e| e.path()).collect();
    rd.iter()
        .find(|p| p.to_string_lossy().ends_with(".merged.bin"))
        .or_else(|| {
            rd.iter().find(|p| {
                let s = p.to_string_lossy();
                s.ends_with(".ino.bin") && !s.contains("bootloader") && !s.contains("partitions")
            })
        })
        .cloned()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn app(chip: u16, len: usize) -> Vec<u8> {
        let mut v = vec![0u8; len];
        v[0] = 0xE9;
        v[12..14].copy_from_slice(&chip.to_le_bytes());
        v
    }

    #[test]
    fn app_image() {
        assert_eq!(classify(&app(9, 4096)).unwrap().0, BinKind::App);
        assert!(classify(&app(5, 4096)).is_err());
        assert!(classify(&app(9, APP_SLOT_SIZE + 1)).is_err());
    }

    #[test]
    fn merged_image() {
        let mut v = app(9, 0x20000);
        v[0x8000] = 0xAA;
        v[0x8001] = 0x50;
        assert_eq!(classify(&v).unwrap().0, BinKind::Merged);
    }

    #[test]
    fn not_an_image() {
        assert!(classify(&[0u8; 64]).is_err());
        assert!(classify(&[0xE9; 4]).is_err());
    }
}
