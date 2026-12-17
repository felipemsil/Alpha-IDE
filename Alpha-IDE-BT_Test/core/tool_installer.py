"""
core/tool_installer.py — Verificação e instalação automática de ferramentas.

Usado tanto pelo BoardManagerDialog (botão "Instalar Tudo") quanto pelo
startup automático da MainWindow.  Não depende de nenhum widget de diálogo.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from PyQt6.QtCore import QSettings, QThread, pyqtSignal


# Ferramentas suportadas (subconjunto funcional de PLATFORMS do board_manager).
# XC8 omitido — requer instalador manual, não pode ser auto-instalado.
TOOLS: list[dict] = [
    {
        "id": "rpi_pico_mp", "name": "Raspberry Pi Pico (MicroPython)",
        "type": "pip", "packages": ["mpremote", "esptool"], "check": "mpremote",
    },
    {
        "id": "esp32_tools", "name": "ESP32 (esptool + mpremote)",
        "type": "pip", "packages": ["esptool", "mpremote"], "check": "esptool",
    },
    {
        "id": "esp_idf", "name": "ESP-IDF (ESP32 C/C++)",
        "type": "git_esp_idf", "packages": [], "check": "idf.py",
    },
    {
        "id": "arduino_cli", "name": "Arduino CLI",
        "type": "download_arduino_cli", "packages": [], "check": "arduino-cli",
    },
    {
        "id": "black", "name": "black (formatador Python)",
        "type": "pip", "packages": ["black"], "check": "black",
    },
    {
        "id": "pyflakes", "name": "pyflakes (linter Python)",
        "type": "pip", "packages": ["pyflakes"], "check": "pyflakes",
    },
]


def is_tool_installed(tool: dict) -> bool:
    """Verifica se uma ferramenta está instalada.  Aceita entradas de TOOLS ou
    de PLATFORMS (ambos têm os campos 'id', 'check', 'type')."""
    tid = tool.get("id", "")
    check = tool.get("check", "")

    if tid == "xc8_compiler":
        if shutil.which("xc8-cc") or shutil.which("xc8"):
            return True
        if sys.platform == "win32":
            for base in [
                r"C:\Program Files\Microchip\xc8",
                r"C:\Program Files (x86)\Microchip\xc8",
            ]:
                bp = Path(base)
                if bp.exists():
                    for v in sorted(bp.iterdir(), key=lambda x: x.name, reverse=True):
                        if v.is_dir() and (v / "bin" / "xc8-cc.exe").exists():
                            return True
        return False

    if tid == "oss_cad_suite":
        from core import fpga_gowin
        return not fpga_gowin.faltando(fpga_gowin.achar_ferramentas())

    if tid == "arduino_cli":
        saved = QSettings("WolfPi0IDE", "IDE").value("tools/arduino_cli_path", "")
        if saved and Path(saved).exists():
            return True

    if tid == "esp_idf":
        saved = QSettings("WolfPi0IDE", "IDE").value("tools/esp_idf_path", "")
        if saved and Path(saved).exists() and (Path(saved) / "export.bat").exists():
            return True

    # Ferramentas pip: verificar na venv da IDE primeiro
    if tool.get("type") == "pip" and check:
        from core.tools_paths import tool_path
        if tool_path(check).exists():
            return True
        # Fallback: instalação manual no PATH do sistema
        return bool(shutil.which(check))

    if check and shutil.which(check):
        return True

    return False


class ToolInstallWorker(QThread):
    """
    Instala em sequência todas as ferramentas de TOOLS que ainda não estão
    presentes.  Não bloqueia a UI — roda inteiramente em background.

    Sinais:
        progress(str)          — linha de log de progresso
        tool_done(str,bool,str) — (nome, ok, detalhe) ao terminar cada ferramenta
        all_done()             — quando a fila inteira foi processada
    """

    progress  = pyqtSignal(str)             # linha de log
    tool_done = pyqtSignal(str, bool, str)  # (nome, ok, detalhe)
    all_done  = pyqtSignal()

    def run(self):
        pending = [t for t in TOOLS if not is_tool_installed(t)]
        if not pending:
            self.all_done.emit()
            return

        total = len(pending)
        for idx, tool in enumerate(pending, 1):
            name  = tool["name"]
            ptype = tool["type"]

            self.progress.emit(f"[{idx}/{total}] {name}...")

            # Pré-requisito: ESP-IDF requer Git — não tenta clone sem Git presente
            if ptype == "git_esp_idf" and not shutil.which("git"):
                self.progress.emit(
                    "ESP-IDF: aguardando Git ser instalado no sistema."
                )
                self.tool_done.emit(name, False, "Git não encontrado")
                continue

            try:
                if ptype == "pip":
                    ok, detail = self._install_pip(tool["packages"])
                elif ptype == "download_arduino_cli":
                    ok, detail = self._install_arduino_cli()
                elif ptype == "git_esp_idf":
                    ok, detail = self._install_esp_idf()
                else:
                    ok, detail = False, "tipo desconhecido"
            except Exception as e:
                ok, detail = False, str(e)

            self.tool_done.emit(name, ok, detail)

        self.all_done.emit()

    # ------------------------------------------------------------------ installers

    def _install_pip(self, packages: list[str]) -> tuple[bool, str]:
        from core.tools_paths import ensure_venv, VENV_PIP
        if not ensure_venv():
            return False, "nao foi possivel criar o ambiente de ferramentas da IDE"
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            r = subprocess.run(
                [str(VENV_PIP), "install"] + packages,
                capture_output=True, text=True, timeout=180, creationflags=flags,
            )
            if r.returncode == 0:
                return True, "instalado via pip"
            stderr = (r.stderr or r.stdout or "").strip()
            last_line = stderr.splitlines()[-1] if stderr else f"codigo {r.returncode}"
            return False, last_line
        except subprocess.TimeoutExpired:
            return False, "timeout"
        except Exception as e:
            return False, str(e)

    def _install_arduino_cli(self) -> tuple[bool, str]:
        try:
            api_url = "https://api.github.com/repos/arduino/arduino-cli/releases/latest"
            req = urllib.request.Request(api_url, headers={"User-Agent": "WolfPi0IDE/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())

            asset_url = None
            asset_name = None
            for asset in data.get("assets", []):
                nl = asset["name"].lower()
                if "windows" in nl and "64bit" in nl and nl.endswith(".zip"):
                    asset_url = asset["browser_download_url"]
                    asset_name = asset["name"]
                    break

            if not asset_url:
                return False, "asset Windows 64bit não encontrado"

            self.progress.emit(f"  Baixando: {asset_name}")
            tools_dir = (
                Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
                / "WolfPi0IDE" / "tools" / "arduino-cli"
            )
            tools_dir.mkdir(parents=True, exist_ok=True)
            zip_path = tools_dir / asset_name

            req_dl = urllib.request.Request(
                asset_url, headers={"User-Agent": "WolfPi0IDE/1.0"}
            )
            with urllib.request.urlopen(req_dl, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                last_pct = -1
                with open(zip_path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(100, downloaded * 100 // total)
                            if pct != last_pct and pct % 20 == 0:
                                last_pct = pct
                                self.progress.emit(f"  Arduino CLI: {pct}%")

            self.progress.emit("  Extraindo arduino-cli.exe...")
            exe_path = None
            with zipfile.ZipFile(zip_path) as zf:
                for entry in zf.namelist():
                    if entry.split("/")[-1].lower() in ("arduino-cli.exe", "arduino_cli.exe"):
                        exe_path = tools_dir / "arduino-cli.exe"
                        exe_path.write_bytes(zf.read(entry))
                        break
                if exe_path is None:
                    zf.extractall(tools_dir)
                    for f in tools_dir.rglob("arduino-cli.exe"):
                        exe_path = f
                        break

            zip_path.unlink(missing_ok=True)

            if exe_path and exe_path.exists():
                QSettings("WolfPi0IDE", "IDE").setValue(
                    "tools/arduino_cli_path", str(exe_path)
                )
                return True, str(exe_path)
            return False, "exe não encontrado após extração"

        except (TimeoutError, socket.timeout, urllib.error.URLError) as e:
            return False, f"erro de rede: {e}"
        except Exception as e:
            return False, str(e)

    def _install_esp_idf(self) -> tuple[bool, str]:
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            idf_dir = Path.home() / "esp" / "esp-idf"
            idf_dir.parent.mkdir(exist_ok=True)

            if idf_dir.exists():
                self.progress.emit("  ESP-IDF: atualizando submódulos...")
                cmd = [
                    "git", "-C", str(idf_dir),
                    "submodule", "update", "--init", "--recursive",
                ]
            else:
                self.progress.emit(
                    "  ESP-IDF: clonando repositório (~3 GB, vários minutos)..."
                )
                cmd = [
                    "git", "clone", "--recursive",
                    "https://github.com/espressif/esp-idf.git", str(idf_dir),
                ]

            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, creationflags=flags,
            )
            for line in iter(proc.stdout.readline, ""):
                stripped = line.rstrip()
                if stripped:
                    self.progress.emit(f"  {stripped}")
            proc.stdout.close()
            rc = proc.wait()

            if rc != 0:
                return False, f"git falhou (código {rc})"

            install_bat = idf_dir / "install.bat"
            if not install_bat.exists():
                return False, "install.bat não encontrado"

            self.progress.emit("  ESP-IDF: executando install.bat esp32...")
            proc2 = subprocess.Popen(
                ["cmd", "/c", str(install_bat), "esp32"],
                cwd=str(idf_dir),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, creationflags=flags,
            )
            for line in iter(proc2.stdout.readline, ""):
                stripped = line.rstrip()
                if stripped:
                    self.progress.emit(f"  {stripped}")
            proc2.stdout.close()
            rc2 = proc2.wait()

            if rc2 != 0:
                return False, f"install.bat falhou (código {rc2})"

            QSettings("WolfPi0IDE", "IDE").setValue("tools/esp_idf_path", str(idf_dir))
            return True, str(idf_dir)

        except Exception as e:
            return False, str(e)
