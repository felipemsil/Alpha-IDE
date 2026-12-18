//! Detecção de placas: portas seriais USB (VID:PID), bootloader HID mikroE e
//! drive MSD do bootloader do PIC (Windows). Roda numa thread e manda o estado.
use super::boards;
use crossbeam_channel::{Receiver, unbounded};
use std::time::{Duration, Instant};

#[derive(Clone, Debug, PartialEq)]
pub struct PortInfo {
    pub name: String,
    pub board_id: Option<&'static str>,
    pub desc: String,
    /// USB nativo da Espressif (VID 303A): é como o Cardputer aparece.
    pub esp_native: bool,
}

#[derive(Clone, Debug, PartialEq, Default)]
pub struct DetectState {
    pub ports: Vec<PortInfo>,
    /// Bootloader HID mikroE presente: (vid, pid, rótulo).
    pub hid: Option<(u16, u16, String)>,
    /// Drive do bootloader MSD do PIC (ex.: "E:").
    pub msd_drive: Option<String>,
    /// Pico em modo BOOTSEL (drive RPI-RP2 ou RP2350): (drive, id da placa).
    pub uf2_drive: Option<(String, &'static str)>,
}

pub fn scan_ports() -> Vec<PortInfo> {
    let mut v: Vec<PortInfo> = serialport::available_ports()
        .unwrap_or_default()
        .into_iter()
        .map(|p| match p.port_type {
            serialport::SerialPortType::UsbPort(u) => {
                let known = boards::lookup_vid_pid(u.vid, u.pid);
                let desc = known
                    .map(|k| k.1.to_string())
                    .or(u.product.clone())
                    .unwrap_or_else(|| format!("USB {:04X}:{:04X}", u.vid, u.pid));
                PortInfo { name: p.port_name, board_id: known.map(|k| k.0), desc, esp_native: u.vid == super::cardputer::ESPRESSIF_VID }
            }
            _ => PortInfo { name: p.port_name, board_id: None, desc: String::new(), esp_native: false },
        })
        .filter(|p| cfg!(windows) || p.board_id.is_some() || p.name.contains("USB") || p.name.contains("ACM"))
        .collect();
    v.sort_by(|a, b| a.name.cmp(&b.name));
    v
}

/// Drive do bootloader do PIC (rótulos de PIC_MSD_LABELS).
pub fn scan_msd() -> Option<String> {
    scan_drives().into_iter().find(|(_, l)| boards::PIC_MSD_LABELS.contains(&l.as_str())).map(|(d, _)| d)
}

/// Drive de um Pico em modo BOOTSEL.
pub fn scan_uf2() -> Option<(String, &'static str)> {
    scan_drives().into_iter().find_map(|(d, l)| match l.as_str() {
        "RPI-RP2" => Some((d, "rpi_pico")),
        "RP2350" => Some((d, "rpi_pico2")),
        _ => None,
    })
}

/// Drives removíveis com o rótulo do volume em maiúsculas.
#[cfg(windows)]
fn scan_drives() -> Vec<(String, String)> {
    let mut out = vec![];
    use windows_sys::Win32::Storage::FileSystem::{GetDriveTypeW, GetLogicalDrives, GetVolumeInformationW};
    let mask = unsafe { GetLogicalDrives() };
    for i in 0..26u32 {
        if mask & (1 << i) == 0 {
            continue;
        }
        let letter = (b'A' + i as u8) as char;
        if letter == 'A' || letter == 'B' || letter == 'C' {
            continue;
        }
        let root: Vec<u16> = format!("{letter}:\\").encode_utf16().chain(Some(0)).collect();
        let t = unsafe { GetDriveTypeW(root.as_ptr()) };
        if t != 2 && t != 3 {
            continue;
        }
        let mut name = [0u16; 261];
        let ok = unsafe {
            GetVolumeInformationW(root.as_ptr(), name.as_mut_ptr(), 261, std::ptr::null_mut(), std::ptr::null_mut(), std::ptr::null_mut(), std::ptr::null_mut(), 0)
        };
        if ok == 0 {
            continue;
        }
        let len = name.iter().position(|c| *c == 0).unwrap_or(0);
        let label = String::from_utf16_lossy(&name[..len]).to_uppercase();
        out.push((format!("{letter}:"), label));
    }
    out
}

/// Linux/macOS: pastas de montagem com o nome do volume.
#[cfg(not(windows))]
fn scan_drives() -> Vec<(String, String)> {
    let user = std::env::var("USER").unwrap_or_default();
    let mut out = vec![];
    for base in [format!("/media/{user}"), format!("/run/media/{user}"), "/Volumes".into()] {
        if let Ok(rd) = std::fs::read_dir(&base) {
            for e in rd.flatten() {
                out.push((e.path().display().to_string(), e.file_name().to_string_lossy().to_uppercase()));
            }
        }
    }
    out
}

/// Thread de detecção: HID a cada 500 ms, serial e MSD a cada 2 s.
pub fn start() -> Receiver<DetectState> {
    let (tx, rx) = unbounded();
    std::thread::spawn(move || {
        let mut api = hidapi::HidApi::new().ok();
        let mut st = DetectState::default();
        let mut last_slow = Instant::now() - Duration::from_secs(10);
        let mut first = true;
        loop {
            let mut new = st.clone();
            if let Some(a) = api.as_mut() {
                let _ = a.refresh_devices();
                new.hid = super::mikroe::find_mikroe(a);
            }
            if last_slow.elapsed() >= Duration::from_secs(2) {
                last_slow = Instant::now();
                new.ports = scan_ports();
                new.msd_drive = scan_msd();
                new.uf2_drive = scan_uf2();
            }
            if new != st || first {
                first = false;
                st = new;
                if tx.send(st.clone()).is_err() {
                    break;
                }
            }
            std::thread::sleep(Duration::from_millis(500));
        }
    });
    rx
}
