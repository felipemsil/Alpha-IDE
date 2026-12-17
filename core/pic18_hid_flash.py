"""
core/pic18_hid_flash.py — Plano de gravação SEGURO para PIC18 via bootloader HID mikroE.

Tudo aqui é verificado ANTES de enviar BOOT ao dispositivo. Se qualquer
verificação falhar, nada é apagado nem gravado: o bootloader expira sozinho
e executa a aplicação que já estava na flash.

Regras que protegem o bootloader:
  1. Nenhum byte do .hex pode cair em [BootStart-4, fim da flash).
     BootStart-4..BootStart-1 é o "slot" onde a IDE grava o salto para a
     aplicação; se o .hex usar esse espaço, a aplicação fica corrompida
     (ex.: XC8 com -mrom=default,-6300-7fff põe o goto de start em 0x62FC).
  2. O .hex precisa começar com GOTO em 0x0000 apontando para baixo do slot.
  3. ERASE é enviado bloco a bloco (counter=1). O mikroe-uhb original manda
     um ERASE com o endereço do ÚLTIMO bloco e counter=N, assumindo que o
     firmware apaga para baixo. Se um firmware compatível apagar para cima,
     esse comando apagaria N-1 blocos do próprio bootloader. Com counter=1,
     as duas interpretações apagam exatamente o mesmo bloco.
  4. Depois do fix_bootloader, o modelo é conferido: 0x0000 = GOTO BootStart,
     slot = GOTO da aplicação, nenhum bloco >= BootStart.
  5. Blocos são gravados em ordem crescente: o bloco 0 (GOTO BootStart) é o
     primeiro. Se a gravação for interrompida, o reset continua indo para o
     bootloader.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from binascii import unhexlify

from core.mikroe_uhb.devkit import PIC18DevKit
from core.mikroe_uhb.device import Command, Device, HID_buf_size

JUMP_SLOT_LEN = 4

# Regiões fora da flash de programa que o bootloader não grava
_ID_REGION     = (0x200000, 0x200008)
_CONFIG_REGION = (0x300000, 0x30000E)
_EEPROM_REGION = (0xF00000, 0xF00100)


class FlashPlanError(Exception):
    """Gravação recusada — mensagem pronta para o usuário."""


def decode_goto(b: bytes) -> int | None:
    """Decodifica um GOTO PIC18 (2 words). Retorna o endereço em bytes ou None."""
    if len(b) != 4:
        return None
    w1, w2 = struct.unpack("<HH", b)
    if (w1 & 0xFF00) != 0xEF00 or (w2 & 0xF000) != 0xF000:
        return None
    return (((w2 & 0x0FFF) << 8) | (w1 & 0x00FF)) << 1


def encode_goto(addr: int) -> bytes:
    k = addr >> 1
    return struct.pack("<HH", 0xEF00 | (k & 0xFF), 0xF000 | ((k >> 8) & 0x0FFF))


def parse_hex(path: Path) -> tuple[dict[int, int], list[str]]:
    """Lê Intel HEX. Retorna ({endereço: byte} da flash de programa, avisos)."""
    program: dict[int, int] = {}
    ignored: dict[str, int] = {}
    base = 0
    try:
        lines = Path(path).read_text(encoding="ascii", errors="strict").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise FlashPlanError(f"Não foi possível ler {Path(path).name}: {exc}")

    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise FlashPlanError(f"HEX inválido (linha {n}): não começa com ':'")
        try:
            raw = unhexlify(line[1:])
        except Exception:
            raise FlashPlanError(f"HEX inválido (linha {n}): caracteres não hexadecimais")
        if len(raw) < 5 or len(raw) != raw[0] + 5:
            raise FlashPlanError(f"HEX inválido (linha {n}): tamanho incorreto")
        if sum(raw) & 0xFF:
            raise FlashPlanError(f"HEX inválido (linha {n}): checksum incorreto")
        count, addr, rtype = raw[0], (raw[1] << 8) | raw[2], raw[3]
        data = raw[4:4 + count]
        if rtype == 0x00:
            start = base + addr
            for i, byte in enumerate(data):
                a = start + i
                if a < 0x200000:
                    program[a] = byte
                elif _ID_REGION[0] <= a < _ID_REGION[1]:
                    ignored["ID"] = ignored.get("ID", 0) + 1
                elif _CONFIG_REGION[0] <= a < _CONFIG_REGION[1]:
                    ignored["config bits"] = ignored.get("config bits", 0) + 1
                elif _EEPROM_REGION[0] <= a < _EEPROM_REGION[1]:
                    ignored["EEPROM"] = ignored.get("EEPROM", 0) + 1
                else:
                    raise FlashPlanError(
                        f"HEX tem dados em endereço desconhecido 0x{a:06X} (linha {n})."
                    )
        elif rtype == 0x01:
            break
        elif rtype == 0x04:
            if count != 2:
                raise FlashPlanError(f"HEX inválido (linha {n}): registro 04 malformado")
            base = ((data[0] << 8) | data[1]) << 16
        elif rtype == 0x02:
            base = ((data[0] << 8) | data[1]) << 4
        elif rtype not in (0x03, 0x05):
            raise FlashPlanError(f"HEX inválido (linha {n}): registro tipo {rtype}")

    warnings = [
        f"{what} no .hex ignorados ({count} bytes) — o bootloader não grava essa área."
        for what, count in ignored.items()
    ]
    return program, warnings


class SafePIC18DevKit(PIC18DevKit):
    """PIC18DevKit que apaga um bloco por comando e nunca passa de BootStart."""

    def _blk_interval(self, dev, start, end):
        assert isinstance(dev, Device)
        dev_buf_size = self.EraseBlock
        for blk in range(start, end):
            blk_start, blk_end = self.blockaddr[blk]
            if blk_end > self.BootStart:
                raise FlashPlanError(
                    f"Bloco 0x{blk_start:04X} invade o bootloader — gravação abortada."
                )
            dev.send(Command.from_attr(Command.ERASE, self._erase_addr(blk), 1))
            dev.recv().expect(Command.ERASE)
            data = self.blocks[blk]
            dev.send(Command.from_attr(Command.WRITE, self._write_addr(blk), len(data)))
            dev_buf_rem = dev_buf_size
            for i in range(0, len(data), HID_buf_size):
                pkt = data[i:i + HID_buf_size]
                dev.send_data(pkt)
                dev_buf_rem -= len(pkt)
                if dev_buf_rem == 0:
                    dev.recv().expect(Command.WRITE)
                    dev_buf_rem = dev_buf_size
            if dev_buf_rem != dev_buf_size:
                dev.recv().expect(Command.WRITE)

    def transfer(self, dev, on_progress=None):
        blocks = sorted(self.blocks.keys())
        total = len(blocks)
        for done, blk in enumerate(blocks, 1):
            self._blk_interval(dev, blk, blk + 1)
            if on_progress:
                on_progress(done, total)


@dataclass
class FlashPlan:
    kit: SafePIC18DevKit
    boot_start: int
    app_entry: int
    app_min: int
    app_max: int
    warnings: list[str] = field(default_factory=list)

    @property
    def block_count(self) -> int:
        return len(self.kit.blocks)


def safe_rom_exclusion_start(boot_start: int, erase_block: int = 64) -> int:
    """Primeiro byte que a APLICAÇÃO não pode usar (inclui o slot de salto)."""
    return ((boot_start - JUMP_SLOT_LEN) // erase_block) * erase_block


def build_plan(bootinfo: dict, hex_path: Path) -> FlashPlan:
    """Valida bootinfo + .hex e monta o modelo de flash. Não fala com o device."""
    mcu        = bootinfo.get("McuType")
    boot_start = int(bootinfo.get("BootStart") or 0)
    erase_blk  = int(bootinfo.get("EraseBlock") or 0)
    mcu_size   = int(bootinfo.get("McuSize") or 0)

    if mcu not in ("PIC18", "PIC18FJ"):
        raise FlashPlanError(f"Bootloader informou MCU '{mcu}' — esperado PIC18.")
    if erase_blk <= 0 or erase_blk % HID_buf_size:
        raise FlashPlanError(f"EraseBlock inválido informado pelo bootloader: {erase_blk}.")
    if mcu_size <= 0:
        raise FlashPlanError("Bootloader não informou o tamanho da flash (McuSize).")
    if not (erase_blk * 2 <= boot_start < mcu_size) or boot_start % erase_blk:
        raise FlashPlanError(
            f"BootStart inválido informado pelo bootloader: 0x{boot_start:X} "
            f"(flash 0x{mcu_size:X}, bloco {erase_blk}). Gravação recusada."
        )

    program, warnings = parse_hex(hex_path)
    if not program:
        raise FlashPlanError(f"{Path(hex_path).name} não contém código.")

    slot = boot_start - JUMP_SLOT_LEN
    app_min, app_max = min(program), max(program)
    if app_max >= slot:
        rom_from = safe_rom_exclusion_start(boot_start, erase_blk)
        overlap = sorted(a for a in program if a >= slot)
        raise FlashPlanError(
            f"O .hex usa 0x{overlap[0]:04X}–0x{overlap[-1]:04X}, área reservada "
            f"(slot de salto 0x{slot:04X} + bootloader 0x{boot_start:04X}).\n"
            f"  Gravar isso corromperia a aplicação ou o bootloader.\n"
            f"  Recompile com Ctrl+R (a IDE usa -mrom=default,-{rom_from:x}-{mcu_size - 1:x})."
        )

    reset = bytes(program.get(a, 0xFF) for a in range(4))
    app_entry = decode_goto(reset)
    if app_entry is None:
        raise FlashPlanError(
            f"O .hex não começa com GOTO em 0x0000 (bytes {reset.hex(' ')}).\n"
            "  O bootloader precisa realocar esse salto; gravação recusada."
        )
    if app_entry >= slot:
        raise FlashPlanError(
            f"O reset do .hex salta para 0x{app_entry:04X}, dentro da área reservada "
            f"(>= 0x{slot:04X}). Recompile com Ctrl+R."
        )
    if app_entry != 0 and app_entry not in program:
        raise FlashPlanError(
            f"O reset do .hex salta para 0x{app_entry:04X}, onde não há código."
        )

    kit = SafePIC18DevKit(bootinfo)
    for addr in sorted(program):
        kit.write(addr, bytes([program[addr]]))
    kit.fix_bootloader(disable_bootloader=False)

    # Conferência final do modelo que será gravado
    if kit._read_phy(0, 4) != encode_goto(boot_start):
        raise FlashPlanError("Falha interna: vetor de reset não aponta para o bootloader.")
    if decode_goto(kit._read_phy(slot, 4)) != app_entry:
        raise FlashPlanError("Falha interna: slot de salto da aplicação incorreto.")
    for blk in kit.blocks:
        if kit.blockaddr[blk][1] > boot_start:
            raise FlashPlanError("Falha interna: bloco além de BootStart no plano.")

    return FlashPlan(kit, boot_start, app_entry, app_min, app_max, warnings)
