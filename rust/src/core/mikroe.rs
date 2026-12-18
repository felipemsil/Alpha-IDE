//! Protocolo do bootloader HID mikroElektronika e sessão que "segura" o PIC
//! (porte de core/mikroe_uhb/* e core/mikroe_hid_session.py).
//!
//!   conectar:  INFO → BOOT → SYNC            (bootloader fica preso)
//!   gravar:    validar .hex (sem tocar na flash) → ERASE/WRITE bloco a bloco → REBOOT
//!   reiniciar: REBOOT
use super::pic18::{self, BootParams, FlashLink, HID_BUF_SIZE};
use super::runner::{Kind, Line};
use crossbeam_channel::{Receiver, Sender, unbounded};
use std::path::PathBuf;
use std::time::Duration;

pub const STX: u8 = 0x0f;
pub const SYNC: u8 = 1;
pub const INFO: u8 = 2;
pub const BOOT: u8 = 3;
pub const REBOOT: u8 = 4;
pub const WRITE: u8 = 11;
pub const ERASE: u8 = 21;
pub const READ_TIMEOUT_MS: i32 = 5000;

/// Comando de 64 bytes: `<BBLH` (stx, cmd, addr u32, counter u16) + zeros.
pub fn command_buf(cmd: u8, addr: u32, counter: u16) -> [u8; HID_BUF_SIZE] {
    let mut b = [0u8; HID_BUF_SIZE];
    b[0] = STX;
    b[1] = cmd;
    b[2..6].copy_from_slice(&addr.to_le_bytes());
    b[6..8].copy_from_slice(&counter.to_le_bytes());
    b
}

pub fn cmd_name(c: u8) -> &'static str {
    match c {
        SYNC => "SYNC",
        INFO => "INFO",
        BOOT => "BOOT",
        REBOOT => "REBOOT",
        WRITE => "WRITE",
        ERASE => "ERASE",
        _ => "?",
    }
}

fn mcu_type_name(v: u32) -> String {
    match v {
        1 => "PIC16", 2 => "PIC18", 3 => "PIC18FJ", 4 => "PIC24", 10 => "DSPIC", 11 => "DSPIC33",
        20 => "PIC32", 21 => "PIC32MZ", 30 => "ARM", 31 => "STELLARIS_M3", 32 => "STELLARIS_M4",
        33 => "STELLARIS", 34 => "STM32L1XX", 35 => "STM32F1XX", 36 => "STM32F2XX", 37 => "STM32F4XX",
        38 => "TIVA_M4",
        _ => return format!("{v}"),
    }
    .to_string()
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct BootInfo {
    pub mcu_type: String,
    pub mcu_id: u32,
    pub erase_block: u32,
    pub write_block: u32,
    pub boot_rev: u32,
    pub boot_start: u32,
    pub dev_dsc: String,
    pub mcu_size: u32,
}

impl BootInfo {
    /// Parser do pacote INFO (mesmas regras de alinhamento do mikroe-uhb).
    pub fn parse(buf: &[u8]) -> BootInfo {
        let mut bi = BootInfo::default();
        if buf.is_empty() {
            return bi;
        }
        let size = (buf[0] as usize).min(buf.len());
        let buf = &buf[..size];
        let mut pos = 1usize;
        let mut have_type = false;
        while pos < buf.len() {
            while pos < buf.len() && buf[pos] == 0 {
                pos += 1;
            }
            if pos >= buf.len() {
                break;
            }
            let ftype = buf[pos];
            let num_bytes: usize = match ftype {
                1 => 1, 2 => 4, 3 => 2, 4 => 2, 5 => 2, 6 => 4, 7 => 20, 8 => 4,
                _ => break,
            };
            let mut pad_bytes = num_bytes.min(4);
            if have_type {
                match bi.mcu_type.as_str() {
                    "PIC16" | "PIC18" | "PIC18FJ" => pad_bytes = 1,
                    "PIC24" | "DSPIC" | "DSPIC33" if ftype == 6 || ftype == 8 => pad_bytes = 2,
                    _ => {}
                }
            }
            pos += 1;
            if num_bytes <= 4 {
                pos += (pad_bytes - pos % pad_bytes) % pad_bytes;
            }
            let end = (pos + num_bytes).min(buf.len());
            let v = &buf[pos.min(end)..end];
            let num = |v: &[u8]| v.iter().rev().fold(0u32, |a, b| (a << 8) | *b as u32);
            match ftype {
                1 => {
                    bi.mcu_type = mcu_type_name(num(v));
                    have_type = true;
                }
                2 => bi.mcu_id = num(v),
                3 => bi.erase_block = num(v),
                4 => bi.write_block = num(v),
                5 => bi.boot_rev = num(v),
                6 => bi.boot_start = num(v),
                7 => {
                    let s = v.split(|b| *b == 0).next().unwrap_or(&[]);
                    bi.dev_dsc = String::from_utf8_lossy(s).to_string();
                }
                8 => bi.mcu_size = num(v),
                _ => {}
            }
            pos += num_bytes;
        }
        bi
    }

    pub fn params(&self) -> BootParams {
        BootParams {
            mcu_type: self.mcu_type.clone(),
            boot_start: self.boot_start,
            erase_block: self.erase_block,
            mcu_size: self.mcu_size,
        }
    }
}

/// Dispositivo HID aberto falando o protocolo.
pub struct Device {
    pub h: hidapi::HidDevice,
    pub log: Sender<Line>,
}

impl Device {
    fn write_raw(&self, data: &[u8; HID_BUF_SIZE]) -> Result<(), String> {
        let mut out = [0u8; HID_BUF_SIZE + 1]; // report id 0
        out[1..].copy_from_slice(data);
        self.h.write(&out).map_err(|e| e.to_string())?;
        Ok(())
    }
    fn read(&self) -> Result<[u8; HID_BUF_SIZE], String> {
        let mut b = [0u8; HID_BUF_SIZE];
        let n = self.h.read_timeout(&mut b, READ_TIMEOUT_MS).map_err(|e| e.to_string())?;
        if n == 0 {
            return Err(format!("bootloader não respondeu em {}s", READ_TIMEOUT_MS / 1000));
        }
        Ok(b)
    }
    pub fn send(&self, cmd: u8, addr: u32, counter: u16) -> Result<(), String> {
        self.write_raw(&command_buf(cmd, addr, counter))
    }
    /// Lê a resposta e confere o comando (como o original: só avisa se diferente).
    pub fn expect(&self, cmd: u8) -> Result<(), String> {
        let b = self.read()?;
        if b[1] != cmd {
            let _ = self.log.send(Line::new(
                format!("  Bootloader: esperava {}, recebeu {} ({})", cmd_name(cmd), b[1], cmd_name(b[1])),
                Kind::Warn,
            ));
        }
        Ok(())
    }
    pub fn simple(&self, cmd: u8) -> Result<(), String> {
        self.send(cmd, 0, 0)?;
        self.expect(cmd)
    }
    pub fn info(&self) -> Result<BootInfo, String> {
        self.send(INFO, 0, 0)?;
        Ok(BootInfo::parse(&self.read()?))
    }
}

impl FlashLink for Device {
    fn erase(&mut self, addr: u32, counter: u16) -> Result<(), String> {
        self.send(ERASE, addr, counter)?;
        self.expect(ERASE)
    }
    fn write_cmd(&mut self, addr: u32, len: u16) -> Result<(), String> {
        self.send(WRITE, addr, len)
    }
    fn send_data(&mut self, data: &[u8]) -> Result<(), String> {
        let mut b = [0xFFu8; HID_BUF_SIZE];
        b[..data.len()].copy_from_slice(data);
        self.write_raw(&b)
    }
    fn recv_write_ack(&mut self) -> Result<(), String> {
        self.expect(WRITE)
    }
}

pub enum SessionCmd {
    Upload(PathBuf),
    Reboot,
    Stop,
}

pub enum SessionEvent {
    Connected(BootInfo),
    Progress(usize, usize),
    UploadFinished(i32),
    /// Sessão terminou; true se terminou com REBOOT.
    Lost(bool),
}

/// Sessão HID em thread própria. Mensagens de log vão para `log`.
pub struct HidSession {
    pub tx: Sender<SessionCmd>,
    pub events: Receiver<SessionEvent>,
}

impl HidSession {
    pub fn start(vid: u16, pid: u16, log: Sender<Line>) -> HidSession {
        let (tx, rx) = unbounded();
        let (etx, events) = unbounded();
        std::thread::spawn(move || {
            let mut rebooted = false;
            run_session(vid, pid, &rx, &etx, &log, &mut rebooted);
            while let Ok(c) = rx.try_recv() {
                if matches!(c, SessionCmd::Upload(_)) {
                    let _ = etx.send(SessionEvent::UploadFinished(1));
                }
            }
            let _ = etx.send(SessionEvent::Lost(rebooted));
        });
        HidSession { tx, events }
    }
}

fn hid_present(api: &mut hidapi::HidApi, vid: u16, pid: u16) -> bool {
    let _ = api.refresh_devices();
    api.device_list().any(|d| d.vendor_id() == vid && d.product_id() == pid)
}

fn run_session(
    vid: u16,
    pid: u16,
    rx: &Receiver<SessionCmd>,
    etx: &Sender<SessionEvent>,
    log: &Sender<Line>,
    rebooted: &mut bool,
) {
    let say = |m: String, k: Kind| {
        let _ = log.send(Line::new(m, k));
    };
    let mut api = match hidapi::HidApi::new() {
        Ok(a) => a,
        Err(e) => return say(format!("hidapi indisponível: {e}"), Kind::Err),
    };
    let h = match api.open(vid, pid) {
        Ok(h) => h,
        Err(e) => {
            return say(
                format!("Falha ao abrir HID: {e}\n  Se o mikroBootloader.exe estiver aberto, feche-o."),
                Kind::Err,
            );
        }
    };
    let _ = h.set_blocking_mode(true);
    let mut dev = Device { h, log: log.clone() };
    let bi = match dev.info().and_then(|bi| dev.simple(BOOT).and_then(|_| dev.simple(SYNC)).map(|_| bi)) {
        Ok(bi) => bi,
        Err(e) => {
            return say(
                format!("Bootloader não respondeu ao conectar: {e}\n  Resete o PIC — a IDE conecta assim que ele enumerar."),
                Kind::Err,
            );
        }
    };
    let _ = etx.send(SessionEvent::Connected(bi.clone()));
    loop {
        let cmd = match rx.recv_timeout(Duration::from_secs(1)) {
            Ok(c) => c,
            Err(crossbeam_channel::RecvTimeoutError::Timeout) => {
                if !hid_present(&mut api, vid, pid) {
                    say("PIC18F4550 desconectado do USB.".into(), Kind::Warn);
                    return;
                }
                continue;
            }
            Err(_) => return,
        };
        match cmd {
            SessionCmd::Stop => return,
            SessionCmd::Reboot => {
                say("Liberando PIC (REBOOT) — executando o programa gravado.".into(), Kind::Info);
                let _ = dev.send(REBOOT, 0, 0);
                *rebooted = true;
                return;
            }
            SessionCmd::Upload(path) => {
                let (rc, keep) = do_upload(&mut dev, &bi, &path, etx, &say);
                let _ = etx.send(SessionEvent::UploadFinished(rc));
                if rc == 0 {
                    *rebooted = true;
                }
                if !keep {
                    return;
                }
            }
        }
    }
}

fn do_upload(
    dev: &mut Device,
    bi: &BootInfo,
    path: &std::path::Path,
    etx: &Sender<SessionEvent>,
    say: &dyn Fn(String, Kind),
) -> (i32, bool) {
    let plan = match pic18::build_plan_from_file(&bi.params(), path) {
        Ok(p) => p,
        Err(e) => {
            say(format!("Gravação recusada — nada foi apagado.\n  {e}"), Kind::Err);
            return (1, true);
        }
    };
    for w in &plan.warnings {
        say(format!("  {w}"), Kind::Warn);
    }
    let name = path.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    say(
        format!(
            "  {name}: 0x{:04X}–0x{:04X}, entrada 0x{:04X}, {} bloco(s).",
            plan.app_min, plan.app_max, plan.app_entry, plan.block_count()
        ),
        Kind::Muted,
    );
    if let Err(e) = dev.simple(SYNC) {
        say(format!("Bootloader não respondeu (nada foi apagado): {e}"), Kind::Err);
        return (1, false);
    }
    say(format!("Gravando {} bloco(s)...", plan.block_count()), Kind::Info);
    let _ = etx.send(SessionEvent::Progress(0, plan.block_count()));
    if let Err(e) = pic18::transfer(&plan, dev, |d, t| {
        let _ = etx.send(SessionEvent::Progress(d, t));
    }) {
        say(
            format!(
                "Erro durante a gravação: {e}\n  O vetor de reset já aponta para o bootloader: resete o PIC\n  e grave de novo (Ctrl+E). Não é preciso ICSP."
            ),
            Kind::Err,
        );
        return (1, false);
    }
    let _ = dev.send(REBOOT, 0, 0);
    say("✓ Gravação concluída — PIC reiniciando no programa.".into(), Kind::Ok);
    (0, false)
}

/// Procura o bootloader mikroE entre os dispositivos HID: por VID:PID conhecido
/// ou por palavras no fabricante/produto.
pub fn find_mikroe(api: &hidapi::HidApi) -> Option<(u16, u16, String)> {
    for d in api.device_list() {
        let (v, p) = (d.vendor_id(), d.product_id());
        let man = d.manufacturer_string().unwrap_or("").to_lowercase();
        let prod = d.product_string().unwrap_or("").to_lowercase();
        let by_id = super::boards::MIKROE_HID_IDS.contains(&(v, p));
        let by_kw = super::boards::MIKROE_KEYWORDS.iter().any(|k| man.contains(k) || prod.contains(k));
        if by_id || by_kw {
            let label = d.product_string().unwrap_or("mikroE HID bootloader").to_string();
            return Some((v, p, label));
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn comando_empacotado() {
        let b = command_buf(ERASE, 0x62C0, 1);
        assert_eq!(&b[..8], &[0x0f, 21, 0xC0, 0x62, 0, 0, 1, 0]);
        assert!(b[8..].iter().all(|x| *x == 0));
    }
    #[test]
    fn bootinfo_pic18() {
        // Pacote típico do PIC18F4550 (campos com alinhamento de 1 byte)
        let mut b = vec![0u8; 64];
        let fields: Vec<u8> = vec![
            1, 2, // McuType PIC18
            8, 0x00, 0x80, 0x00, 0x00, // McuSize 0x8000
            3, 64, 0, // EraseBlock 64
            4, 32, 0, // WriteBlock 32
            5, 0x02, 0x12, // BootRev
            6, 0x00, 0x63, 0x00, 0x00, // BootStart 0x6300
            7, b'P', b'1', b'8', b'F', b'4', b'5', b'5', b'0', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        ];
        b[1..1 + fields.len()].copy_from_slice(&fields);
        b[0] = (1 + fields.len()) as u8;
        let bi = BootInfo::parse(&b);
        assert_eq!(bi.mcu_type, "PIC18");
        assert_eq!(bi.mcu_size, 0x8000);
        assert_eq!(bi.erase_block, 64);
        assert_eq!(bi.write_block, 32);
        assert_eq!(bi.boot_start, 0x6300);
        assert_eq!(bi.dev_dsc, "P18F4550");
    }
}
