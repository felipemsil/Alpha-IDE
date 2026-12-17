"""
core/mikroe_hid_uploader.py — Upload via bootloader HID mikroElektronika.

QThread com sinais de progresso e log em tempo real.
Usa hidapi (driver HID nativo do Windows) — NÃO usa pyusb/libusb.

VID=0x1234 / PID=0x0001 — padrão do bootloader mikroElektronika para PIC18.
"""

from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal

from core.board_detector import MIKROE_HID_IDS, _find_mikroe_hid


def _hex_max_addr(hex_path: Path) -> int | None:
    """Retorna o maior endereço de byte de programa no HEX (< 0x10000), ou None."""
    upper = 0
    max_addr = None
    try:
        with open(hex_path, "r", encoding="ascii", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line[0] != ":":
                    continue
                length   = int(line[1:3],  16)
                addr16   = int(line[3:7],  16)
                rec_type = int(line[7:9],  16)
                if rec_type == 0x00:
                    abs_addr = (upper << 16) | addr16
                    if abs_addr < 0x10000:
                        end = abs_addr + length - 1
                        if max_addr is None or end > max_addr:
                            max_addr = end
                elif rec_type == 0x04:
                    upper = int(line[9:13], 16)
                elif rec_type == 0x01:
                    break
    except Exception:
        pass
    return max_addr


class MikroeHidUploaderThread(QThread):
    """
    Faz upload de um .hex no PIC18F4550 via bootloader HID mikroElektronika.

    Sinais:
        log_line(str, str)      — (mensagem, level) para o terminal da IDE
        progress(int, int)      — (blocos_gravados, total_blocos)
        boot_start_ready(int)   — BOOTSTART lido do dispositivo (byte address)
        finished_upload(int)    — 0 = sucesso, !=0 = erro
    """

    log_line         = pyqtSignal(str, str)
    progress         = pyqtSignal(int, int)
    boot_start_ready = pyqtSignal(int)
    finished_upload  = pyqtSignal(int)

    def __init__(self, hex_path: Path, connect_timeout: float = 10.0, parent=None):
        super().__init__(parent)
        self._hex_path = hex_path
        self._connect_timeout = connect_timeout

    def run(self):
        try:
            self._upload()
        except Exception as exc:
            self.log_line.emit(f"Erro inesperado no upload HID: {exc}", "err")
            self.finished_upload.emit(1)

    # ── Implementação interna ─────────────────────────────────────────────────

    def _upload(self):
        # 1. hidapi disponível?
        try:
            import hid as _hid
        except ImportError:
            self.log_line.emit(
                "hidapi não instalado. Execute: pip install hidapi\n"
                "  Ou abra Ferramentas → Gerenciador de Bibliotecas.",
                "err"
            )
            self.finished_upload.emit(-1)
            return

        # 2. Dispositivo presente? — testa todos os IDs conhecidos + fallback por string
        found_vid, found_pid = _find_mikroe_hid()
        if not found_vid:
            _ids = ", ".join(f"0x{v:04X}:0x{p:04X}" for v, p in MIKROE_HID_IDS)
            self.log_line.emit(
                f"Dispositivo HID não detectado.\n"
                f"  IDs testados: {_ids}\n"
                "  Conecte o PIC em modo bootloader e tente novamente.",
                "err"
            )
            self.finished_upload.emit(1)
            return

        # Avisa se encontrado via fallback de string (VID/PID não estava na lista)
        if not any(found_vid == v and found_pid == p for v, p in MIKROE_HID_IDS):
            self.log_line.emit(
                f"  Bootloader detectado via string (VID=0x{found_vid:04X}, PID=0x{found_pid:04X}).\n"
                f"  Adicione este par a MIKROE_HID_IDS em core/board_detector.py.",
                "warn"
            )

        # 3. Hex existe?
        if not self._hex_path.exists():
            self.log_line.emit(f"Arquivo não encontrado: {self._hex_path}", "err")
            self.finished_upload.emit(1)
            return
        if self._hex_path.suffix.lower() != ".hex":
            self.log_line.emit(
                f"Esperado .hex, recebido {self._hex_path.suffix}. Compile primeiro (Ctrl+R).",
                "err"
            )
            self.finished_upload.emit(1)
            return

        from core.mikroe_uhb.hid.generic import open_dev
        from core.mikroe_uhb.device import Device
        from core.mikroe_uhb import hexfile as hexfile_mod
        from core.mikroe_uhb import devkit as devkit_mod

        # 4. Conectar e ler BootInfo
        self.log_line.emit(
            f"Abrindo dispositivo HID (VID=0x{found_vid:04X}, PID=0x{found_pid:04X})...", "muted"
        )
        try:
            dev_file = open_dev(found_vid, found_pid, timeout_s=self._connect_timeout)
        except IOError as exc:
            self.log_line.emit(f"Falha ao abrir HID: {exc}", "err")
            self.finished_upload.emit(1)
            return

        dev = Device(dev_file)

        self.log_line.emit("Lendo informações do bootloader...", "muted")
        try:
            bootinfo = dev.cmd_info()
        except Exception as exc:
            self.log_line.emit(f"Erro ao ler BootInfo: {exc}", "err")
            self.finished_upload.emit(1)
            return

        mcu_type   = bootinfo.get("McuType",    "?")
        boot_start = bootinfo.get("BootStart",  0)
        mcu_size   = bootinfo.get("McuSize",    0)
        erase_blk  = bootinfo.get("EraseBlock", 0)
        write_blk  = bootinfo.get("WriteBlock", 0)
        boot_rev   = bootinfo.get("BootRev",    0)

        self.log_line.emit(
            f"  MCU: {mcu_type}  |  BootStart: 0x{boot_start:04X}  |  "
            f"Flash: 0x{mcu_size:04X}  |  EraseBlock: {erase_blk}B  |  "
            f"WriteBlock: {write_blk}B  |  BootRev: {boot_rev}",
            "info"
        )
        self.boot_start_ready.emit(boot_start)

        # 5. Validar hex contra BOOTSTART real
        hex_max = _hex_max_addr(self._hex_path)
        if hex_max is not None and boot_start > 0 and hex_max >= boot_start:
            # Alinha BOOTSTART ao bloco de erase para a mensagem
            blk = erase_blk if erase_blk else 64
            aligned = (boot_start // blk) * blk
            self.log_line.emit(
                f"ERRO: hex tem dados em 0x{hex_max:04X} >= BOOTSTART (0x{boot_start:04X}).\n"
                f"  Recompile com: -mrom=default,-{aligned:04x}-7fff\n"
                f"  Na IDE, isso é aplicado automaticamente se o PIC estava conectado\n"
                f"  durante a compilação (Ctrl+R com HID detectado).",
                "err"
            )
            self.finished_upload.emit(1)
            return

        # 6. Entrar em modo de gravação
        self.log_line.emit("Entrando em modo de gravação (BOOT + SYNC)...", "info")
        try:
            dev.cmd_boot()
            dev.cmd_sync()
        except Exception as exc:
            self.log_line.emit(f"Erro na sequência BOOT/SYNC: {exc}", "err")
            self.finished_upload.emit(1)
            return

        # 7. Carregar hex no modelo do devkit
        kit = devkit_mod.factory(bootinfo)
        self.log_line.emit(f"Carregando {self._hex_path.name}...", "muted")
        try:
            with open(str(self._hex_path), "r") as hexf:
                hexfile_mod.load(hexf, kit)
        except Exception as exc:
            self.log_line.emit(f"Erro ao parsear HEX: {exc}", "err")
            self.finished_upload.emit(1)
            return

        kit.fix_bootloader()

        # 8. Gravar com progresso
        total_blocks = len(kit.blocks)
        self.log_line.emit(f"Gravando {total_blocks} bloco(s) na flash...", "info")
        self.progress.emit(0, total_blocks)

        def _on_progress(done, total):
            self.log_line.emit(
                f"  Bloco {done}/{total} gravado (0x{kit.blockaddr[list(sorted(kit.blocks.keys()))[done-1]][0]:04X})",
                "muted"
            )
            self.progress.emit(done, total)

        try:
            kit.transfer(dev, on_progress=_on_progress)
        except Exception as exc:
            self.log_line.emit(f"Erro durante gravação: {exc}", "err")
            self.finished_upload.emit(1)
            return

        # 9. Reboot
        try:
            dev.cmd_reboot()
        except Exception:
            pass  # reboot pode fechar a conexão — é esperado

        self.log_line.emit("✓ Firmware gravado com sucesso. PIC reiniciando...", "ok")
        self.log_line.emit(
            f"  (Reset vector em 0x0000 — bootloader em 0x{boot_start:04X})",
            "muted"
        )
        self.finished_upload.emit(0)
