"""
core/uploader.py — Upload de firmware/scripts para placas suportadas.

Cada Uploader segue o contrato de callbacks do ScriptRunner:
    on_output(linha: str, level: str)
    on_finish(return_code: int)

Factory:
    get_uploader(board_id, script_path, port, on_output, on_finish)
    → retorna o uploader correto ou None (Orange Pi — execução local)
"""

import shutil
import sys
import subprocess
import threading
from pathlib import Path
from typing import Callable


def _resolve_pip_tool(name: str) -> str | None:
    """Retorna o caminho fixo da ferramenta na venv da IDE, ou None se não instalada."""
    from core.tools_paths import tool_path
    p = tool_path(name)
    return str(p) if p.exists() else None


def _resolve_esptool() -> str | None:
    """Resolve esptool na venv da IDE."""
    return _resolve_pip_tool("esptool")


def _resolve_arduino_cli() -> str | None:
    """Retorna o caminho do arduino-cli: PATH primeiro, depois QSettings."""
    path = shutil.which("arduino-cli")
    if path:
        return path
    try:
        from PyQt6.QtCore import QSettings
        saved = QSettings("WolfPi0IDE", "IDE").value("tools/arduino_cli_path", "")
        if saved and Path(saved).exists():
            return str(saved)
    except Exception:
        pass
    return None


class _BaseUploader:
    def __init__(self,
                 script_path: Path,
                 port: str,
                 on_output: Callable[[str, str], None],
                 on_finish: Callable[[int], None]):
        self._path      = script_path
        self._port      = port
        self._on_output = on_output
        self._on_finish = on_finish

    def _run_cmd(self, cmd: list, timeout: int = 120):
        self._on_output(f"$ {' '.join(cmd)}", "prompt")
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=(
                    subprocess.CREATE_NO_WINDOW
                    if sys.platform == "win32" else 0
                ),
            )
            for line in iter(proc.stdout.readline, ""):
                self._on_output(line.rstrip(), "muted")
            proc.stdout.close()
            rc = proc.wait(timeout=timeout)
            self._on_finish(rc)
        except FileNotFoundError as e:
            self._on_output(f"Ferramenta não encontrada: {e}", "err")
            self._on_finish(-1)
        except Exception as e:
            self._on_output(str(e), "err")
            self._on_finish(-1)

    def upload(self):
        raise NotImplementedError


_MPREMOTE_NOT_FOUND = (
    "mpremote não está instalado.\n"
    "Abra Ferramentas → Gerenciador de Placas e instale\n"
    "'Raspberry Pi Pico (MicroPython)' antes de rodar scripts MicroPython."
)

_ESPTOOL_NOT_FOUND = (
    "esptool não está instalado.\n"
    "Abra Ferramentas → Gerenciador de Placas e instale\n"
    "'ESP32 (esptool + mpremote)' antes de fazer flash."
)


class MpremoteRunner(_BaseUploader):
    """
    Executa um .py diretamente na placa MicroPython via 'mpremote run'.
    Equivalente ao Ctrl+E para Pico/ESP32 com MicroPython — roda uma vez
    e exibe a saída no terminal, sem gravar permanentemente na placa.
    """
    def upload(self):
        def _run():
            exe = _resolve_pip_tool("mpremote")
            if not exe:
                self._on_output(_MPREMOTE_NOT_FOUND, "err")
                self._on_finish(-1)
                return
            if self._port:
                self._run_cmd([exe, "connect", self._port, "run", str(self._path)])
            else:
                self._run_cmd([exe, "run", str(self._path)])
        threading.Thread(target=_run, daemon=True).start()


class MpremoteUploader(_BaseUploader):
    """Upload de .py para Pico/ESP32 com MicroPython via mpremote cp → main.py."""
    def upload(self):
        def _run():
            exe = _resolve_pip_tool("mpremote")
            if not exe:
                self._on_output(_MPREMOTE_NOT_FOUND, "err")
                self._on_finish(-1)
                return
            self._on_output(
                f"Enviando {self._path.name} para a placa via mpremote...", "info"
            )
            if self._port:
                self._run_cmd([exe, "connect", self._port, "cp", str(self._path), ":main.py"])
            else:
                self._run_cmd([exe, "cp", str(self._path), ":main.py"])
        threading.Thread(target=_run, daemon=True).start()


class EsptoolFlasher(_BaseUploader):
    """Flash de firmware .bin para ESP32 via esptool."""
    def __init__(self, firmware_path: Path, port: str,
                 chip: str = "esp32", **kwargs):
        super().__init__(firmware_path, port, **kwargs)
        self._chip = chip

    def upload(self):
        def _run():
            exe = _resolve_esptool()
            if not exe:
                self._on_output(_ESPTOOL_NOT_FOUND, "err")
                self._on_finish(-1)
                return
            self._on_output("Apagando flash ESP32...", "info")
            self._run_cmd([
                exe, "--chip", self._chip,
                "--port", self._port, "erase_flash"
            ])
        threading.Thread(target=_run, daemon=True).start()


class ArduinoCliUploader(_BaseUploader):
    """Compila e faz upload usando arduino-cli."""
    FQBN_MAP = {
        "esp32":           "esp32:esp32:esp32",
        "esp32s3":         "esp32:esp32:esp32s3",
        "esp32c3":         "esp32:esp32:esp32c3",
        "rpi_pico":        "rp2040:rp2040:rpipico",
        "arduino_uno":     "arduino:avr:uno",
        "arduino_r4_wifi": "arduino:renesas_uno:unor4wifi",
    }

    def __init__(self, script_path: Path, port: str, fqbn: str, **kwargs):
        super().__init__(script_path, port, **kwargs)
        self._fqbn = fqbn

    def upload(self):
        def _run():
            cli = _resolve_arduino_cli()
            if cli is None:
                self._on_output(
                    "Arduino CLI não encontrado. Instale via Ferramentas → Gerenciador de Placas.",
                    "err",
                )
                self._on_finish(-1)
                return
            sketch_dir = self._path.parent
            self._on_output(f"Compilando {self._path.name}...", "info")
            r = subprocess.run(
                [cli, "compile", "--fqbn", self._fqbn, str(sketch_dir)],
                capture_output=True, text=True
            )
            if r.returncode != 0:
                for line in r.stderr.splitlines():
                    self._on_output(line, "err")
                self._on_finish(r.returncode)
                return
            self._on_output("Compilação OK — enviando para a placa...", "ok")
            self._run_cmd([
                cli, "upload",
                "--fqbn", self._fqbn,
                "--port", self._port,
                str(sketch_dir)
            ])
        threading.Thread(target=_run, daemon=True).start()


class PicMsdUploader(_BaseUploader):
    """
    Grava .hex no PIC18F4550 copiando para o drive MSD do bootloader USB-uC.

    O bootloader apaga a flash, grava o firmware e reinicia automaticamente.
    'port' é reutilizado aqui como letra do drive (ex: "E:").
    """

    HEX_FILENAME = "firmware.hex"   # nome esperado pelo bootloader USB-uC

    def upload(self):
        def _run():
            drive = self._port
            hex_src = self._path

            if not hex_src.exists():
                self._on_output(f"Arquivo não encontrado: {hex_src}", "err")
                self._on_finish(1)
                return

            if not drive:
                self._on_output(
                    "Drive do bootloader USB-uC não detectado.\n"
                    "  Conecte o PIC18F4550 em modo bootloader (segure o botão "
                    "de boot ao conectar o USB).",
                    "err"
                )
                self._on_finish(1)
                return

            import shutil as _shutil
            root = drive if drive.endswith("\\") else drive + "\\"
            if not Path(root).exists():
                self._on_output(
                    f"Drive {drive} não encontrado. "
                    "O PIC saiu do modo bootloader?",
                    "err"
                )
                self._on_finish(1)
                return

            dest = Path(root) / self.HEX_FILENAME
            try:
                self._on_output(f"Copiando {hex_src.name} → {dest} ...", "info")
                _shutil.copy2(str(hex_src), str(dest))
                self._on_output(
                    "✓ Firmware gravado. O bootloader está reiniciando a aplicação...",
                    "ok"
                )
                self._on_output(
                    "(O drive pode desaparecer brevemente — isso é normal.)",
                    "muted"
                )
                self._on_finish(0)
            except Exception as e:
                self._on_output(f"Erro ao copiar: {e}", "err")
                self._on_finish(1)

        threading.Thread(target=_run, daemon=True).start()


class PicHexUploader(_BaseUploader):
    """
    Upload de .hex para PIC18F4550 via bootloader USB CDC.
    Delega para core/pic_uploader.py (PicUploader).

    O arquivo pode ser:
      - .hex (gerado pelo MPLAB X / XC8) — upload direto
      - .c   — loga instrução de como compilar no MPLAB X
    """
    def upload(self):
        path = self._path

        # Se for .c, não há .hex ainda — orienta o usuário
        if path.suffix.lower() == ".c":
            self._on_output(
                "Para gravar no PIC18F4550:\n"
                "  1. Abra o projeto no MPLAB X IDE\n"
                "  2. Compile (Build) para gerar o .hex\n"
                "  3. Selecione o .hex gerado e clique em Upload novamente\n"
                "  Ou configure o pós-build no MPLAB X para chamar pic_uploader.py",
                "info"
            )
            self._on_output(
                f"  Comando pós-build MPLAB X:\n"
                f'  python "core/pic_uploader.py" "${{ImagePath}}"',
                "muted"
            )
            self._on_finish(0)
            return

        # Se for .hex — upload direto via bootloader
        if path.suffix.lower() != ".hex":
            self._on_output(
                f"PIC18F4550 espera um arquivo .hex (recebido: {path.suffix})", "err"
            )
            self._on_finish(1)
            return

        from core.pic_uploader import PicUploader
        uploader = PicUploader(
            hex_path  = path,
            port      = self._port or None,
            on_output = self._on_output,
            on_finish = self._on_finish,
        )
        uploader.upload()


# ── Factory ───────────────────────────────────────────────────────────────────

def get_uploader(board_id: str,
                 script_path: Path,
                 port: str,
                 on_output: Callable[[str, str], None],
                 on_finish:  Callable[[int], None]) -> _BaseUploader | None:
    """
    Retorna o uploader correto para a placa.
    Retorna None para placas sem upload dedicado.
    """
    if board_id in ("rpi_pico", "rpi_pico2"):
        return MpremoteUploader(script_path, port, on_output, on_finish)

    if board_id in ("esp32", "esp32s3", "esp32c3"):
        fqbn = ArduinoCliUploader.FQBN_MAP.get(board_id, "esp32:esp32:esp32")
        return ArduinoCliUploader(script_path, port, fqbn, on_output=on_output, on_finish=on_finish)

    if board_id == "arduino_r4_wifi":
        return ArduinoCliUploader(
            script_path, port,
            fqbn="arduino:renesas_uno:unor4wifi",
            on_output=on_output, on_finish=on_finish
        )

    if board_id == "pic18f4550":
        # Porta como "E:" → drive MSD (USB-uC); "COM7" → bootloader serial CDC
        if len(port) == 2 and port[0].isalpha() and port[1] == ':':
            return PicMsdUploader(script_path, port, on_output, on_finish)
        return PicHexUploader(script_path, port, on_output, on_finish)

    # Orange Pi — sem upload dedicado
    return None
