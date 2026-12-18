//! Plano de gravação SEGURO para PIC18 via bootloader HID mikroE
//! (porte fiel de core/pic18_hid_flash.py).
//!
//! Tudo é verificado ANTES de enviar qualquer ERASE: se algo falhar, nada é
//! apagado e o bootloader continua com a aplicação antiga.
//!   1. Nenhum byte do .hex pode cair em [BootStart-4, fim da flash).
//!   2. O .hex precisa começar com GOTO em 0x0000 apontando abaixo do slot.
//!   3. ERASE bloco a bloco (counter=1), nunca um ERASE de N blocos.
//!   4. Depois do fix_bootloader o modelo é conferido.
//!   5. Blocos gravados em ordem crescente (bloco 0 = GOTO BootStart primeiro).
use std::collections::BTreeMap;

pub const JUMP_SLOT_LEN: u32 = 4;
pub const HID_BUF_SIZE: usize = 64;
const ID_REGION: (u32, u32) = (0x200000, 0x200008);
const CONFIG_REGION: (u32, u32) = (0x300000, 0x30000E);
const EEPROM_REGION: (u32, u32) = (0xF00000, 0xF00100);

/// Gravação recusada — mensagem pronta para o usuário.
#[derive(Debug, Clone, PartialEq)]
pub struct PlanError(pub String);
impl std::fmt::Display for PlanError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}
impl std::error::Error for PlanError {}

fn err<T>(s: impl Into<String>) -> Result<T, PlanError> {
    Err(PlanError(s.into()))
}

pub fn decode_goto(b: &[u8]) -> Option<u32> {
    if b.len() != 4 {
        return None;
    }
    let w1 = u16::from_le_bytes([b[0], b[1]]) as u32;
    let w2 = u16::from_le_bytes([b[2], b[3]]) as u32;
    if (w1 & 0xFF00) != 0xEF00 || (w2 & 0xF000) != 0xF000 {
        return None;
    }
    Some((((w2 & 0x0FFF) << 8) | (w1 & 0x00FF)) << 1)
}

pub fn encode_goto(addr: u32) -> [u8; 4] {
    let k = addr >> 1;
    let w1 = (0xEF00 | (k & 0xFF)) as u16;
    let w2 = (0xF000 | ((k >> 8) & 0x0FFF)) as u16;
    let a = w1.to_le_bytes();
    let b = w2.to_le_bytes();
    [a[0], a[1], b[0], b[1]]
}

/// Lê Intel HEX. Retorna ({endereço: byte} da flash de programa, avisos).
pub fn parse_hex(text: &str, name: &str) -> Result<(BTreeMap<u32, u8>, Vec<String>), PlanError> {
    let mut program = BTreeMap::new();
    let mut ignored: Vec<(&str, usize)> = Vec::new();
    let mut bump = |what: &'static str| {
        if let Some(e) = ignored.iter_mut().find(|e| e.0 == what) {
            e.1 += 1;
        } else {
            ignored.push((what, 1));
        }
    };
    if !text.is_ascii() {
        return err(format!("Não foi possível ler {name}: arquivo não é ASCII"));
    }
    let mut base: u32 = 0;
    for (i, line) in text.lines().enumerate() {
        let n = i + 1;
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        let Some(hexpart) = line.strip_prefix(':') else {
            return err(format!("HEX inválido (linha {n}): não começa com ':'"));
        };
        if hexpart.len() % 2 != 0 || !hexpart.bytes().all(|c| c.is_ascii_hexdigit()) {
            return err(format!("HEX inválido (linha {n}): caracteres não hexadecimais"));
        }
        let raw: Vec<u8> = (0..hexpart.len())
            .step_by(2)
            .map(|j| u8::from_str_radix(&hexpart[j..j + 2], 16).unwrap())
            .collect();
        if raw.len() < 5 || raw.len() != raw[0] as usize + 5 {
            return err(format!("HEX inválido (linha {n}): tamanho incorreto"));
        }
        if raw.iter().fold(0u8, |a, b| a.wrapping_add(*b)) != 0 {
            return err(format!("HEX inválido (linha {n}): checksum incorreto"));
        }
        let count = raw[0] as usize;
        let addr = ((raw[1] as u32) << 8) | raw[2] as u32;
        let rtype = raw[3];
        let data = &raw[4..4 + count];
        match rtype {
            0x00 => {
                let start = base + addr;
                for (k, byte) in data.iter().enumerate() {
                    let a = start + k as u32;
                    if a < 0x200000 {
                        program.insert(a, *byte);
                    } else if (ID_REGION.0..ID_REGION.1).contains(&a) {
                        bump("ID");
                    } else if (CONFIG_REGION.0..CONFIG_REGION.1).contains(&a) {
                        bump("config bits");
                    } else if (EEPROM_REGION.0..EEPROM_REGION.1).contains(&a) {
                        bump("EEPROM");
                    } else {
                        return err(format!(
                            "HEX tem dados em endereço desconhecido 0x{a:06X} (linha {n})."
                        ));
                    }
                }
            }
            0x01 => break,
            0x04 => {
                if count != 2 {
                    return err(format!("HEX inválido (linha {n}): registro 04 malformado"));
                }
                base = (((data[0] as u32) << 8) | data[1] as u32) << 16;
            }
            0x02 => {
                if count < 2 {
                    return err(format!("HEX inválido (linha {n}): registro 02 malformado"));
                }
                base = (((data[0] as u32) << 8) | data[1] as u32) << 4;
            }
            0x03 | 0x05 => {}
            t => return err(format!("HEX inválido (linha {n}): registro tipo {t}")),
        }
    }
    let warnings = ignored
        .into_iter()
        .map(|(what, c)| format!("{what} no .hex ignorados ({c} bytes) — o bootloader não grava essa área."))
        .collect();
    Ok((program, warnings))
}

/// Informações do BootInfo usadas no plano.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct BootParams {
    pub mcu_type: String,
    pub boot_start: u32,
    pub erase_block: u32,
    pub mcu_size: u32,
}

/// Modelo da flash: blocos de EraseBlock bytes abaixo de BootStart, criados sob demanda.
#[derive(Clone, Debug)]
pub struct FlashModel {
    pub boot_start: u32,
    pub erase_block: u32,
    pub blocks: BTreeMap<u32, Vec<u8>>, // índice do bloco -> dados
}

impl FlashModel {
    pub fn new(boot_start: u32, erase_block: u32) -> Self {
        Self { boot_start, erase_block, blocks: BTreeMap::new() }
    }
    fn block_count_total(&self) -> u32 {
        self.boot_start / self.erase_block
    }
    pub fn block_range(&self, blk: u32) -> (u32, u32) {
        let s = blk * self.erase_block;
        (s, s + self.erase_block)
    }
    pub fn write_phy(&mut self, addr: u32, data: &[u8]) -> Result<(), PlanError> {
        for (i, b) in data.iter().enumerate() {
            let a = addr + i as u32;
            let blk = a / self.erase_block;
            if blk >= self.block_count_total() {
                return err(format!("bloco inválido no endereço 0x{a:x}"));
            }
            let eb = self.erase_block as usize;
            let v = self.blocks.entry(blk).or_insert_with(|| vec![0xFF; eb]);
            v[(a % self.erase_block) as usize] = *b;
        }
        Ok(())
    }
    pub fn read_phy(&self, addr: u32, size: u32) -> Vec<u8> {
        (addr..addr + size)
            .map(|a| {
                let blk = a / self.erase_block;
                self.blocks.get(&blk).map(|v| v[(a % self.erase_block) as usize]).unwrap_or(0xFF)
            })
            .collect()
    }
    /// PIC18DevKit.write: ignora escritas a partir de 0x300000 (config).
    pub fn write(&mut self, addr: u32, data: &[u8]) -> Result<(), PlanError> {
        if addr < 0x300000 { self.write_phy(addr, data) } else { Ok(()) }
    }
    /// GOTO BootStart em 0x0000 e o reset original em BootStart-4.
    pub fn fix_bootloader(&mut self) -> Result<(), PlanError> {
        let jump = self.read_phy(0, 4);
        self.write_phy(0, &encode_goto(self.boot_start))?;
        self.write_phy(self.boot_start - jump.len() as u32, &jump)
    }
}

#[derive(Clone, Debug)]
pub struct FlashPlan {
    pub model: FlashModel,
    pub boot_start: u32,
    pub app_entry: u32,
    pub app_min: u32,
    pub app_max: u32,
    pub warnings: Vec<String>,
}

impl FlashPlan {
    pub fn block_count(&self) -> usize {
        self.model.blocks.len()
    }
}

/// Primeiro byte que a APLICAÇÃO não pode usar (inclui o slot de salto).
pub fn safe_rom_exclusion_start(boot_start: u32, erase_block: u32) -> u32 {
    ((boot_start - JUMP_SLOT_LEN) / erase_block) * erase_block
}

/// Valida bootinfo + .hex e monta o modelo de flash. Não fala com o dispositivo.
pub fn build_plan(bi: &BootParams, hex_text: &str, hex_name: &str) -> Result<FlashPlan, PlanError> {
    let (boot_start, eb, size) = (bi.boot_start, bi.erase_block, bi.mcu_size);
    if bi.mcu_type != "PIC18" && bi.mcu_type != "PIC18FJ" {
        return err(format!("Bootloader informou MCU '{}' — esperado PIC18.", bi.mcu_type));
    }
    if eb == 0 || eb as usize % HID_BUF_SIZE != 0 {
        return err(format!("EraseBlock inválido informado pelo bootloader: {eb}."));
    }
    if size == 0 {
        return err("Bootloader não informou o tamanho da flash (McuSize).");
    }
    if !(eb * 2 <= boot_start && boot_start < size) || boot_start % eb != 0 {
        return err(format!(
            "BootStart inválido informado pelo bootloader: 0x{boot_start:X} (flash 0x{size:X}, bloco {eb}). Gravação recusada."
        ));
    }
    let (program, warnings) = parse_hex(hex_text, hex_name)?;
    let (Some((&app_min, _)), Some((&app_max, _))) = (program.first_key_value(), program.last_key_value()) else {
        return err(format!("{hex_name} não contém código."));
    };
    let slot = boot_start - JUMP_SLOT_LEN;
    if app_max >= slot {
        let rom_from = safe_rom_exclusion_start(boot_start, eb);
        let over: Vec<u32> = program.keys().copied().filter(|a| *a >= slot).collect();
        return err(format!(
            "O .hex usa 0x{:04X}–0x{:04X}, área reservada (slot de salto 0x{slot:04X} + bootloader 0x{boot_start:04X}).\n  Gravar isso corromperia a aplicação ou o bootloader.\n  Recompile com Ctrl+R (a IDE usa -mrom=default,-{rom_from:x}-{:x}).",
            over[0], over[over.len() - 1], size - 1
        ));
    }
    let reset: Vec<u8> = (0..4).map(|a| *program.get(&a).unwrap_or(&0xFF)).collect();
    let Some(app_entry) = decode_goto(&reset) else {
        let bytes: Vec<String> = reset.iter().map(|b| format!("{b:02x}")).collect();
        return err(format!(
            "O .hex não começa com GOTO em 0x0000 (bytes {}).\n  O bootloader precisa realocar esse salto; gravação recusada.",
            bytes.join(" ")
        ));
    };
    if app_entry >= slot {
        return err(format!(
            "O reset do .hex salta para 0x{app_entry:04X}, dentro da área reservada (>= 0x{slot:04X}). Recompile com Ctrl+R."
        ));
    }
    if app_entry != 0 && !program.contains_key(&app_entry) {
        return err(format!("O reset do .hex salta para 0x{app_entry:04X}, onde não há código."));
    }
    let mut model = FlashModel::new(boot_start, eb);
    for (a, b) in &program {
        model.write(*a, &[*b])?;
    }
    model.fix_bootloader()?;
    // Conferência final
    if model.read_phy(0, 4) != encode_goto(boot_start) {
        return err("Falha interna: vetor de reset não aponta para o bootloader.");
    }
    if decode_goto(&model.read_phy(slot, 4)) != Some(app_entry) {
        return err("Falha interna: slot de salto da aplicação incorreto.");
    }
    if model.blocks.keys().any(|b| model.block_range(*b).1 > boot_start) {
        return err("Falha interna: bloco além de BootStart no plano.");
    }
    Ok(FlashPlan { model, boot_start, app_entry, app_min, app_max, warnings })
}

/// Comandos do protocolo mikroE que a gravação usa (para testar sem hardware).
pub trait FlashLink {
    /// Envia ERASE(addr, counter) e espera o ACK.
    fn erase(&mut self, addr: u32, counter: u16) -> Result<(), String>;
    /// Envia WRITE(addr, len).
    fn write_cmd(&mut self, addr: u32, len: u16) -> Result<(), String>;
    /// Envia um pacote de dados (<= 64 bytes; preenchido com 0xFF).
    fn send_data(&mut self, data: &[u8]) -> Result<(), String>;
    /// Espera o ACK de WRITE.
    fn recv_write_ack(&mut self) -> Result<(), String>;
}

/// Grava os blocos do plano: ERASE de UM bloco, WRITE, pacotes de 64 bytes,
/// ACK a cada EraseBlock bytes. Ordem crescente; progresso por bloco.
pub fn transfer(
    plan: &FlashPlan,
    link: &mut dyn FlashLink,
    mut on_progress: impl FnMut(usize, usize),
) -> Result<(), String> {
    let total = plan.model.blocks.len();
    let eb = plan.model.erase_block as usize;
    for (done, (blk, data)) in plan.model.blocks.iter().enumerate() {
        let (start, end) = plan.model.block_range(*blk);
        if end > plan.boot_start {
            return Err(format!("Bloco 0x{start:04X} invade o bootloader — gravação abortada."));
        }
        link.erase(start, 1)?;
        link.write_cmd(start, data.len() as u16)?;
        let mut rem = eb;
        for pkt in data.chunks(HID_BUF_SIZE) {
            link.send_data(pkt)?;
            rem -= pkt.len();
            if rem == 0 {
                link.recv_write_ack()?;
                rem = eb;
            }
        }
        if rem != eb {
            link.recv_write_ack()?;
        }
        on_progress(done + 1, total);
    }
    Ok(())
}

/// Lê o .hex do disco e monta o plano.
pub fn build_plan_from_file(bi: &BootParams, path: &std::path::Path) -> Result<FlashPlan, PlanError> {
    let name = path.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    let text = std::fs::read_to_string(path).map_err(|e| PlanError(format!("Não foi possível ler {name}: {e}")))?;
    build_plan(bi, &text, &name)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rec(addr: u16, rtype: u8, data: &[u8]) -> String {
        let mut raw = vec![data.len() as u8, (addr >> 8) as u8, addr as u8, rtype];
        raw.extend_from_slice(data);
        let sum = raw.iter().fold(0u8, |a, b| a.wrapping_add(*b));
        raw.push(sum.wrapping_neg());
        let s: String = raw.iter().map(|b| format!("{b:02X}")).collect();
        format!(":{s}")
    }

    fn bi() -> BootParams {
        BootParams { mcu_type: "PIC18".into(), boot_start: 0x6300, erase_block: 64, mcu_size: 0x8000 }
    }

    fn hex_with_goto(entry: u32, extra: &[(u16, &[u8])]) -> String {
        let mut lines = vec![rec(0, 0, &encode_goto(entry))];
        for (a, d) in extra {
            lines.push(rec(*a, 0, d));
        }
        lines.push(":00000001FF".into());
        lines.join("\n")
    }

    #[test]
    fn goto_ida_e_volta() {
        for a in [0u32, 0x20, 0x1000, 0x6300, 0x7FFE] {
            assert_eq!(decode_goto(&encode_goto(a)), Some(a));
        }
        assert_eq!(decode_goto(&[0xFF; 4]), None);
    }

    #[test]
    fn exclusao_rom() {
        assert_eq!(safe_rom_exclusion_start(0x6300, 64), 0x62C0);
    }

    #[test]
    fn checksum_errado_recusa() {
        let r = parse_hex(":0400000000EF00F01E\n", "x.hex");
        assert!(r.unwrap_err().0.contains("checksum"));
    }

    #[test]
    fn plano_ok() {
        let h = hex_with_goto(0x40, &[(0x40, &[0x12, 0x34, 0x56, 0x78])]);
        let p = build_plan(&bi(), &h, "a.hex").unwrap();
        assert_eq!(p.app_entry, 0x40);
        assert_eq!(p.model.read_phy(0, 4), encode_goto(0x6300).to_vec());
        assert_eq!(decode_goto(&p.model.read_phy(0x62FC, 4)), Some(0x40));
        // blocos: 0, 1 e o do slot (0x62C0)
        assert_eq!(p.model.blocks.keys().copied().collect::<Vec<_>>(), vec![0, 1, 0x62C0 / 64]);
    }

    #[test]
    fn hex_no_slot_recusa() {
        let h = hex_with_goto(0x40, &[(0x40, &[1]), (0x62FC, &[1, 2])]);
        let e = build_plan(&bi(), &h, "a.hex").unwrap_err().0;
        assert!(e.contains("área reservada") && e.contains("-62c0-7fff"), "{e}");
    }

    #[test]
    fn sem_goto_recusa() {
        let h = [rec(0, 0, &[1, 2, 3, 4]), ":00000001FF".into()].join("\n");
        assert!(build_plan(&bi(), &h, "a.hex").unwrap_err().0.contains("não começa com GOTO"));
    }

    #[test]
    fn entrada_sem_codigo_recusa() {
        let h = hex_with_goto(0x100, &[]);
        assert!(build_plan(&bi(), &h, "a.hex").unwrap_err().0.contains("onde não há código"));
    }

    #[test]
    fn bootinfo_invalido_recusa() {
        let mut b = bi();
        b.mcu_type = "PIC24".into();
        assert!(build_plan(&b, "", "a").is_err());
        let mut b = bi();
        b.boot_start = 0x6310;
        assert!(build_plan(&b, "", "a").unwrap_err().0.contains("BootStart inválido"));
    }

    #[test]
    fn config_ignorada_com_aviso() {
        let text = [
            rec(0, 0, &encode_goto(0)),
            rec(0, 4, &[0x00, 0x30]),
            rec(0, 0, &[0xFF, 0xFF]),
            ":00000001FF".to_string(),
        ]
        .join("\n");
        let p = build_plan(&bi(), &text, "a.hex").unwrap();
        assert_eq!(p.warnings.len(), 1);
        assert!(p.warnings[0].contains("config bits"));
    }

    struct Fake {
        log: Vec<String>,
    }
    impl FlashLink for Fake {
        fn erase(&mut self, a: u32, c: u16) -> Result<(), String> {
            self.log.push(format!("E{a:x}/{c}"));
            Ok(())
        }
        fn write_cmd(&mut self, a: u32, l: u16) -> Result<(), String> {
            self.log.push(format!("W{a:x}/{l}"));
            Ok(())
        }
        fn send_data(&mut self, d: &[u8]) -> Result<(), String> {
            self.log.push(format!("D{}", d.len()));
            Ok(())
        }
        fn recv_write_ack(&mut self) -> Result<(), String> {
            self.log.push("A".into());
            Ok(())
        }
    }

    #[test]
    fn transferencia_bloco_a_bloco() {
        let h = hex_with_goto(0x40, &[(0x40, &[1, 2, 3, 4])]);
        let p = build_plan(&bi(), &h, "a.hex").unwrap();
        let mut f = Fake { log: vec![] };
        let mut prog = vec![];
        transfer(&p, &mut f, |d, t| prog.push((d, t))).unwrap();
        assert_eq!(
            f.log,
            vec!["E0/1", "W0/64", "D64", "A", "E40/1", "W40/64", "D64", "A", "E62c0/1", "W62c0/64", "D64", "A"]
        );
        assert_eq!(prog, vec![(1, 3), (2, 3), (3, 3)]);
    }
}
