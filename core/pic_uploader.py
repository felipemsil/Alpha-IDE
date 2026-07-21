"""
core/pic_uploader.py — Upload de firmware para PIC18F4550 via bootloader USB CDC.

Baseado no documento bootloader-ide-integration.md.
Fluxo: .hex gerado (MPLAB X ou XC8) → parse Intel HEX → envia via USB CDC → PIC grava na flash.

VID/PID padrão Microchip: 04D8:000A
Protocolo: endereço 4B big-endian + tamanho 1B + dados → PIC responde b"OK\\r\\n"

Uso standalone:
    python core/pic_uploader.py firmware.hex --port COM7
    python core/pic_uploader.py firmware.hex   # auto-detecta porta

Uso na IDE:
    uploader = PicUploader(
        hex_path  = "firmware.hex",
        port      = "COM7",   # ou None para auto-detectar
        on_output = lambda msg, level: ...,
        on_finish = lambda rc: ...,
    )
    uploader.upload()   # não bloqueia
"""

import sys
import time
import threading
from pathlib import Path
from typing import Callable


# ── Constantes do protocolo ───────────────────────────────────────────────────
BOOTLOADER_VID  = 0x04D8      # Microchip Technology
BOOTLOADER_PIDS = {
    0x000A: "CDC Demo / Bootloader",
    0x003F: "HID Bootloader AN1310",
    0x0000: "PICDEM FS USB",
}
BAUD             = 115200
TIMEOUT_S        = 3.0
ACK              = b"OK\r\n"
APP_START_ADDR   = 0x2000     # região protegida do bootloader (0x0000–0x1FFF)
BOOT_CMD         = b"BOOT\r\n"


# ── Utilitários ───────────────────────────────────────────────────────────────

def find_bootloader_port() -> str | None:
    """
    Procura automaticamente a porta COM do PIC18F4550 em modo bootloader.
    Retorna a string da porta (ex: "COM7" ou "/dev/ttyACM0") ou None.
    """
    try:
        import serial.tools.list_ports
    except ImportError:
        return None

    for port in serial.tools.list_ports.comports():
        if port.vid == BOOTLOADER_VID and port.pid in BOOTLOADER_PIDS:
            return port.device
    return None


def parse_hex(path: str | Path, app_start: int = APP_START_ADDR) -> list[tuple[int, bytes]]:
    """
    Lê um arquivo Intel HEX e retorna lista de (endereço, dados).
    Filtra automaticamente endereços abaixo de app_start (região do bootloader).

    Suporta registros:
      00 — Dados
      01 — EOF
      04 — Extended Linear Address

    Raises:
      FileNotFoundError  — arquivo não encontrado
      ValueError         — HEX malformado
    """
    records: list[tuple[int, bytes]] = []
    base_addr = 0

    with open(path, "r") as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line:
                continue
            if not line.startswith(":"):
                raise ValueError(f"Linha {lineno}: formato Intel HEX inválido")

            byte_count  = int(line[1:3],  16)
            address     = int(line[3:7],  16) + base_addr
            record_type = int(line[7:9],  16)
            data        = bytes.fromhex(line[9:9 + byte_count * 2])

            # Verifica checksum
            checksum_byte = int(line[9 + byte_count * 2 : 11 + byte_count * 2], 16)
            calc = (-(sum(int(line[i:i+2], 16) for i in range(1, 9 + byte_count * 2, 2)))) & 0xFF
            if calc != checksum_byte:
                raise ValueError(f"Linha {lineno}: checksum inválido (esperado {calc:#04x}, lido {checksum_byte:#04x})")

            if record_type == 0x00:   # Data
                if address >= app_start:
                    records.append((address, data))
                # Endereços abaixo de app_start são silenciosamente ignorados (bootloader)

            elif record_type == 0x04:  # Extended Linear Address
                base_addr = int.from_bytes(data, "big") << 16

            elif record_type == 0x01:  # EOF
                break

    return records


# ── Uploader principal ────────────────────────────────────────────────────────

class PicUploader:
    """
    Envia firmware .hex para o PIC18F4550 via bootloader USB CDC.
    Segue o mesmo contrato de callbacks do ScriptRunner da IDE:
        on_output(mensagem: str, level: str)
        on_finish(return_code: int)

    Não bloqueia a UI — executa em thread daemon.
    """

    def __init__(self,
                 hex_path:  str | Path,
                 port:      str | None,
                 on_output: Callable[[str, str], None],
                 on_finish: Callable[[int], None],
                 baud:      int = BAUD,
                 app_start: int = APP_START_ADDR):
        self._hex_path  = Path(hex_path)
        self._port      = port
        self._on_output = on_output
        self._on_finish = on_finish
        self._baud      = baud
        self._app_start = app_start

    def upload(self):
        """Inicia o upload em thread daemon — retorna imediatamente."""
        t = threading.Thread(target=self._run, daemon=True)
        t.start()

    # ── Execução interna ──────────────────────────────────────────────────────

    def _run(self):
        try:
            import serial
        except ImportError:
            self._out("pyserial não instalado. Execute: pip install pyserial", "err")
            self._on_finish(1)
            return

        # 1. Resolver porta
        port = self._port or find_bootloader_port()
        if not port:
            self._out(
                "Bootloader PIC18F4550 não encontrado.\n"
                "  • Verifique se o PIC está conectado via USB\n"
                "  • Segure o botão RB0 durante o reset para entrar em modo bootloader\n"
                f"  • VID esperado: {BOOTLOADER_VID:#06x} ({BOOTLOADER_VID:04X})",
                "err"
            )
            self._on_finish(1)
            return

        # 2. Parsear HEX
        self._out(f"Analisando {self._hex_path.name}...", "info")
        try:
            records = parse_hex(self._hex_path, self._app_start)
        except FileNotFoundError:
            self._out(f"Arquivo não encontrado: {self._hex_path}", "err")
            self._on_finish(1)
            return
        except ValueError as e:
            self._out(f"Erro no arquivo HEX: {e}", "err")
            self._on_finish(1)
            return

        if not records:
            self._out(
                f"Nenhum dado encontrado acima de 0x{self._app_start:04X}.\n"
                "  Verifique o linker script — a aplicação deve começar em 0x2000.",
                "err"
            )
            self._on_finish(1)
            return

        total_bytes = sum(len(d) for _, d in records)
        self._out(
            f"HEX válido: {len(records)} blocos, {total_bytes} bytes "
            f"(0x{records[0][0]:04X} – 0x{records[-1][0]:04X})",
            "ok"
        )

        # 3. Enviar via USB CDC
        self._out(f"Conectando em {port} @ {self._baud} baud...", "info")
        try:
            with serial.Serial(port, self._baud, timeout=TIMEOUT_S) as ser:
                time.sleep(0.5)
                ser.reset_input_buffer()

                for i, (addr, data) in enumerate(records):
                    # Protocolo: addr(4B) + len(1B) + data
                    packet = (
                        addr.to_bytes(4, "big") +
                        len(data).to_bytes(1, "big") +
                        data
                    )
                    ser.write(packet)

                    ack = ser.read(len(ACK))
                    if ack != ACK:
                        self._out(
                            f"Sem ACK no bloco {i+1}/{len(records)} "
                            f"(addr=0x{addr:06X}). Recebido: {ack!r}",
                            "err"
                        )
                        self._on_finish(1)
                        return

                    # Progresso
                    pct   = int((i + 1) / len(records) * 40)
                    bar   = "█" * pct + "░" * (40 - pct)
                    pct_n = int((i + 1) / len(records) * 100)
                    self._out(
                        f"  [{bar}] {i+1}/{len(records)}  ({pct_n}%)",
                        "prompt"
                    )

                # Comando de boot
                self._out("Enviando comando BOOT...", "info")
                ser.write(BOOT_CMD)
                time.sleep(0.3)

        except serial.SerialException as e:
            self._out(f"Erro serial: {e}", "err")
            self._on_finish(1)
            return

        self._out(
            f"✓ Firmware gravado com sucesso! ({total_bytes} bytes em {len(records)} blocos)",
            "ok"
        )
        self._out("PIC reiniciando e executando a aplicação...", "muted")
        self._on_finish(0)

    def _out(self, msg: str, level: str):
        self._on_output(msg, level)


# ── Uploader para get_uploader() factory ────────────────────────────────────

class _PicUploaderAdapter:
    """
    Wrapper para compatibilidade com a factory get_uploader() em core/uploader.py.
    """
    def __init__(self, hex_path, port, on_output, on_finish):
        self._inner = PicUploader(hex_path, port, on_output, on_finish)

    def upload(self):
        self._inner.upload()


# ── CLI standalone ────────────────────────────────────────────────────────────

def _cli():
    import argparse

    parser = argparse.ArgumentParser(
        description="Gravador USB para PIC18F4550 via bootloader CDC/HID"
    )
    parser.add_argument("hex", help="Arquivo .hex gerado pelo MPLAB X / XC8")
    parser.add_argument("--port", help="Porta COM (ex: COM7 ou /dev/ttyACM0). "
                                       "Auto-detecta se omitido.")
    parser.add_argument("--baud", type=int, default=BAUD,
                        help=f"Baud rate (padrão: {BAUD})")
    parser.add_argument("--app-start", type=lambda x: int(x, 0),
                        default=APP_START_ADDR,
                        help=f"Endereço de início da aplicação (padrão: {APP_START_ADDR:#06x})")
    args = parser.parse_args()

    import sys as _sys

    done = threading.Event()
    result = [0]

    def out(msg, level):
        colors = {
            "ok": "\033[32m", "err": "\033[31m", "warn": "\033[33m",
            "info": "\033[36m", "prompt": "\033[33m", "muted": "\033[90m",
        }
        reset = "\033[0m"
        print(f"{colors.get(level, '')}{msg}{reset}")

    def finish(rc):
        result[0] = rc
        done.set()

    up = PicUploader(
        hex_path  = args.hex,
        port      = args.port,
        on_output = out,
        on_finish = finish,
        baud      = args.baud,
        app_start = args.app_start,
    )
    up.upload()
    done.wait(timeout=60)
    _sys.exit(result[0])


if __name__ == "__main__":
    _cli()
