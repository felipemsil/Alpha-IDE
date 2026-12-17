"""
ui/board_manager.py — Gerenciador de placas e ferramentas.
"""

import subprocess
import sys
import shutil
from pathlib import Path

from PyQt6.QtCore import QObject, QSettings, QThread, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QSplitter, QTextEdit, QVBoxLayout, QWidget,
)

# Instalação centralizada — compartilhada com o startup automático
from core.tool_installer import ToolInstallWorker, is_tool_installed


# ── Workers para instalação individual por card ───────────────────────────────
# (Mantidos aqui porque oferecem log linha-a-linha no painel do diálogo,
#  diferente do ToolInstallWorker que emite só mensagens de alto nível.)

import json
import os
import socket
import urllib.error
import urllib.request
import zipfile


class _WorkerBase(QObject):
    line_ready = pyqtSignal(str)
    finished   = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)


class _PipInstallWorker(_WorkerBase):
    def __init__(self, packages: list):
        super().__init__()
        self._packages = packages

    def run(self):
        from core.tools_paths import ensure_venv, VENV_PIP
        self.line_ready.emit("Preparando ambiente de ferramentas da IDE...")
        if not ensure_venv():
            self.line_ready.emit(
                "Erro: nao foi possivel criar o ambiente de ferramentas.\n"
                "Verifique permissoes em %LOCALAPPDATA%\\AlphaIDE\\tools_venv\\"
            )
            self.finished.emit(-1)
            return
        cmd = [str(VENV_PIP), "install"] + self._packages
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, creationflags=flags,
            )
            for line in iter(proc.stdout.readline, ""):
                self.line_ready.emit(line.rstrip())
            proc.stdout.close()
            rc = proc.wait()
            self.finished.emit(rc)
        except Exception as e:
            self.line_ready.emit(str(e))
            self.finished.emit(-1)


class _ArduinoCliInstallWorker(QThread):
    """
    Download e instalação do Arduino CLI em thread separada.
    Estende QThread diretamente para garantir que run() executa fora da main
    thread sem depender do event loop interno do QThread (evita freeze de UI
    causado por urlretrieve sem timeout rodando em slot de queued connection).
    """

    progress    = pyqtSignal(str)
    finished_ok = pyqtSignal(str)
    failed      = pyqtSignal(str)

    def run(self):
        try:
            self.progress.emit("Conectando ao GitHub para buscar a versão mais recente...")
            api_url = "https://api.github.com/repos/arduino/arduino-cli/releases/latest"
            req = urllib.request.Request(api_url, headers={"User-Agent": "WolfPi0IDE/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())

            version = data.get("tag_name", "latest")
            asset_url = None
            asset_name = None
            for asset in data.get("assets", []):
                name = asset["name"]
                nl = name.lower()
                if "windows" in nl and "64bit" in nl and nl.endswith(".zip"):
                    asset_url = asset["browser_download_url"]
                    asset_name = name
                    break

            if not asset_url:
                self.failed.emit(
                    "Asset Windows 64bit não encontrado na release mais recente.\n"
                    "Baixe manualmente em: https://arduino.github.io/arduino-cli/latest/installation/"
                )
                return

            self.progress.emit(f"Versão: {version}")
            self.progress.emit(f"Baixando: {asset_name}  (~30 MB, aguarde...)")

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
                            if pct != last_pct and pct % 10 == 0:
                                last_pct = pct
                                self.progress.emit(f"  Progresso: {pct}%")

            self.progress.emit("Download concluído. Extraindo arduino-cli.exe...")

            exe_path = None
            with zipfile.ZipFile(zip_path) as zf:
                for entry in zf.namelist():
                    basename = entry.split("/")[-1].lower()
                    if basename in ("arduino-cli.exe", "arduino_cli.exe"):
                        exe_bytes = zf.read(entry)
                        exe_path = tools_dir / "arduino-cli.exe"
                        exe_path.write_bytes(exe_bytes)
                        break
                if exe_path is None:
                    zf.extractall(tools_dir)
                    for f in tools_dir.rglob("arduino-cli.exe"):
                        exe_path = f
                        break

            zip_path.unlink(missing_ok=True)

            if exe_path is None or not exe_path.exists():
                self.failed.emit("arduino-cli.exe não encontrado no arquivo ZIP.")
                return

            QSettings("WolfPi0IDE", "IDE").setValue("tools/arduino_cli_path", str(exe_path))
            self.finished_ok.emit(str(exe_path))

        except (TimeoutError, socket.timeout, urllib.error.URLError) as e:
            self.failed.emit(
                f"Timeout ou erro de rede: {e}\n"
                "Verifique sua conexão e tente novamente."
            )
        except Exception as e:
            self.failed.emit(f"Erro inesperado: {e}")


class _Xc8CheckWorker(_WorkerBase):
    """Verifica instalação do XC8 e exibe instruções se não encontrado."""

    def run(self):
        self.line_ready.emit("Verificando MPLAB XC8 Compiler (Microchip)...")
        xc8 = shutil.which("xc8-cc") or shutil.which("xc8")

        if xc8 is None and sys.platform == "win32":
            from pathlib import Path
            for base in [
                r"C:\Program Files\Microchip\xc8",
                r"C:\Program Files (x86)\Microchip\xc8",
            ]:
                bp = Path(base)
                if bp.exists():
                    for v in sorted(bp.iterdir(), key=lambda x: x.name, reverse=True):
                        cand = v / "bin" / "xc8-cc.exe"
                        if cand.exists():
                            xc8 = str(cand)
                            break
                if xc8:
                    break

        if xc8:
            self.line_ready.emit(f"✓ XC8 encontrado: {xc8}")
            try:
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                r = subprocess.run(
                    [xc8, "--version"],
                    capture_output=True, text=True, timeout=5, creationflags=flags,
                )
                for line in (r.stdout or r.stderr).strip().splitlines()[:3]:
                    if line.strip():
                        self.line_ready.emit(f"  {line}")
            except Exception:
                pass
            self.finished.emit(0)
        else:
            self.line_ready.emit("✗ XC8 não encontrado no sistema.")
            self.line_ready.emit("")
            self.line_ready.emit("Para instalar o MPLAB XC8 Compiler (gratuito):")
            self.line_ready.emit("  1. Acesse: microchip.com/en-us/tools-resources/develop/mplab-xc-compilers")
            self.line_ready.emit("  2. Baixe 'MPLAB XC8 Compiler' para Windows")
            self.line_ready.emit("  3. Execute o instalador (.exe) — siga as instruções")
            self.line_ready.emit("  4. Caminho padrao: C:\\Program Files\\Microchip\\xc8\\vX.XX\\bin\\")
            self.line_ready.emit("  5. Reinicie a IDE após instalar")
            self.finished.emit(1)


class _EspIdfInstallWorker(_WorkerBase):
    def run(self):
        try:
            self.line_ready.emit("Verificando dependência: git...")
            git_path = shutil.which("git")
            if not git_path:
                self.line_ready.emit(
                    "✗ Git não encontrado no sistema.\n"
                    "ESP-IDF requer Git instalado. Baixe em: https://git-scm.com\n"
                    "Após instalar o Git, reinicie a IDE e tente novamente."
                )
                self.finished.emit(-1)
                return

            self.line_ready.emit(f"✓ Git encontrado: {git_path}")
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            idf_dir = Path.home() / "esp" / "esp-idf"
            idf_dir.parent.mkdir(exist_ok=True)

            if idf_dir.exists():
                self.line_ready.emit(f"Diretório já existe: {idf_dir}")
                self.line_ready.emit("Atualizando submódulos...")
                proc = subprocess.Popen(
                    ["git", "-C", str(idf_dir), "submodule", "update", "--init", "--recursive"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, creationflags=flags,
                )
            else:
                self.line_ready.emit(f"Clonando ESP-IDF para: {idf_dir}")
                self.line_ready.emit("(Este processo pode levar vários minutos e ~3 GB de espaço...)")
                proc = subprocess.Popen(
                    ["git", "clone", "--recursive",
                     "https://github.com/espressif/esp-idf.git", str(idf_dir)],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, creationflags=flags,
                )

            for line in iter(proc.stdout.readline, ""):
                stripped = line.rstrip()
                if stripped:
                    self.line_ready.emit(stripped)
            proc.stdout.close()
            rc = proc.wait()

            if rc != 0:
                self.line_ready.emit(f"✗ git falhou (código {rc}).")
                self.finished.emit(rc)
                return

            install_bat = idf_dir / "install.bat"
            if not install_bat.exists():
                self.line_ready.emit(f"✗ install.bat não encontrado em {idf_dir}.")
                self.finished.emit(-1)
                return

            self.line_ready.emit("\nExecutando install.bat esp32...")
            self.line_ready.emit("(Instalação das ferramentas pode levar vários minutos...)")
            proc2 = subprocess.Popen(
                ["cmd", "/c", str(install_bat), "esp32"],
                cwd=str(idf_dir),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, creationflags=flags,
            )
            for line in iter(proc2.stdout.readline, ""):
                stripped = line.rstrip()
                if stripped:
                    self.line_ready.emit(stripped)
            proc2.stdout.close()
            rc2 = proc2.wait()

            if rc2 != 0:
                self.line_ready.emit(f"✗ install.bat falhou (código {rc2}).")
                self.finished.emit(rc2)
                return

            QSettings("WolfPi0IDE", "IDE").setValue("tools/esp_idf_path", str(idf_dir))
            self.line_ready.emit(f"\n✓ ESP-IDF instalado em: {idf_dir}")
            self.line_ready.emit("Para usar no terminal: execute export.bat na pasta do ESP-IDF.")
            self.finished.emit(0)

        except Exception as e:
            self.line_ready.emit(f"✗ Erro: {e}")
            self.finished.emit(-1)


# ── Diálogo principal ─────────────────────────────────────────────────────────

class BoardManagerDialog(QDialog):
    """
    Gerenciador de pacotes de placa.
    Visual: dark, modal, 640×480px.
    """

    PLATFORMS = [
        {
            "name": "XC8 Compiler (Microchip PIC18)", "id": "xc8_compiler",
            "desc": (
                "Compilador C para PIC18F4550 — MPLAB XC8 (gratuito).\n"
                "Requer instalação manual via instalador oficial Microchip.\n"
                "Clique em 'Verificar' para checar o status e ver instruções."
            ),
            "type": "manual_xc8", "packages": [], "check": "xc8-cc", "icon": "🔴",
        },
        {
            "name": "OSS CAD Suite (FPGA Tang Nano 9K)", "id": "oss_cad_suite",
            "desc": (
                "yosys + nextpnr-himbaechel + gowin_pack + openFPGALoader.\n"
                "Instalação manual (pacote windows-x64 do oss-cad-suite-build).\n"
                "Clique em 'Verificar' para ver o que falta e como instalar."
            ),
            "type": "manual_fpga", "packages": [], "check": "yosys", "icon": "🟩",
        },
        {
            "name": "Raspberry Pi Pico (MicroPython)", "id": "rpi_pico_mp",
            "desc": "MicroPython para Pico — instala mpremote + esptool via pip",
            "type": "pip", "packages": ["mpremote", "esptool"], "check": "mpremote", "icon": "🫐",
        },
        {
            "name": "ESP32 (esptool + mpremote)", "id": "esp32_tools",
            "desc": "Ferramentas de flash para ESP32 com MicroPython",
            "type": "pip", "packages": ["esptool", "mpremote"], "check": "esptool", "icon": "⚡",
        },
        {
            "name": "ESP-IDF (ESP32 C/C++)", "id": "esp_idf",
            "desc": "Framework oficial Espressif — clone via Git + install.bat (requer Git, ~3 GB, vários minutos)",
            "type": "git_esp_idf", "packages": [], "check": "idf.py", "icon": "⚡",
        },
        {
            "name": "Arduino CLI", "id": "arduino_cli",
            "desc": "CLI oficial Arduino — download automático do GitHub Releases (binário único ~30 MB)",
            "type": "download_arduino_cli", "packages": [], "check": "arduino-cli", "icon": "🔵",
        },
        {
            "name": "black (formatador Python)", "id": "black",
            "desc": "Autoformatação de código Python",
            "type": "pip", "packages": ["black"], "check": "black", "icon": "🐍",
        },
        {
            "name": "pyflakes (linter Python)", "id": "pyflakes",
            "desc": "Análise estática de código Python",
            "type": "pip", "packages": ["pyflakes"], "check": "pyflakes", "icon": "🐍",
        },
    ]

    board_installed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gerenciador de Placas e Ferramentas")
        self.setFixedSize(640, 480)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet("QDialog{background:#1a1a1a;color:#ccc;} QLabel{color:#ccc;}")
        self._threads: list = []
        self._current_platform: dict | None = None
        self._build()
        self._check_all_installed()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        hdr = QWidget()
        hdr.setFixedHeight(48)
        hdr.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 0, 14, 0)
        title = QLabel("Gerenciador de Placas e Ferramentas")
        title.setStyleSheet("color:#eee; font-size:14px;")
        self._search = QLineEdit()
        self._search.setPlaceholderText("Filtrar...")
        self._search.setFixedWidth(180)
        self._search.setStyleSheet(
            "background:#1e1e1e;color:#ccc;border:1px solid #333;"
            "border-radius:3px;padding:3px 8px;font-size:11px;"
        )
        self._search.textChanged.connect(self._filter)
        hl.addWidget(title)
        hl.addStretch(1)
        hl.addWidget(self._search)
        root.addWidget(hdr)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("QSplitter::handle{background:#111;width:1px;}")

        self._list = QListWidget()
        self._list.setStyleSheet(
            "QListWidget{background:#161616;border:none;color:#ccc;}"
            "QListWidget::item{padding:8px 12px;border-bottom:1px solid #1e1e1e;}"
            "QListWidget::item:selected{background:#264f78;color:#fff;}"
            "QListWidget::item:hover{background:#1e1e1e;}"
        )
        self._list.currentRowChanged.connect(self._on_select)
        self._list.setMinimumWidth(240)
        for p in self.PLATFORMS:
            item = QListWidgetItem(f"{p['icon']}  {p['name']}")
            item.setData(Qt.ItemDataRole.UserRole, p["id"])
            self._list.addItem(item)

        right = QWidget()
        right.setStyleSheet("background:#141414;")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 14, 14, 14)
        rl.setSpacing(8)

        self._desc_lbl = QLabel("Selecione uma plataforma.")
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setStyleSheet("color:#aaa;font-size:12px;")
        self._status_lbl = QLabel("")
        self._status_lbl.setStyleSheet("color:#6dba6d;font-size:11px;")
        self._btn_action = QPushButton("Instalar")
        self._btn_action.setFixedWidth(110)
        self._btn_action.setEnabled(False)
        self._btn_action.setStyleSheet(
            "QPushButton{background:#1a3a1a;color:#6dba6d;border:none;border-radius:3px;"
            "padding:4px 12px;font-size:12px;}"
            "QPushButton:hover{background:#1e4a1e;}"
            "QPushButton:disabled{background:#222;color:#555;}"
        )
        self._btn_action.clicked.connect(self._on_action)
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setStyleSheet(
            "background:#0e0e0e;color:#888;border:none;"
            "font-size:11px;font-family:monospace;"
        )
        rl.addWidget(self._desc_lbl)
        rl.addWidget(self._status_lbl)
        rl.addWidget(self._btn_action)
        rl.addWidget(self._log, 1)

        splitter.addWidget(self._list)
        splitter.addWidget(right)
        splitter.setSizes([240, 400])
        root.addWidget(splitter, 1)

        foot = QWidget()
        foot.setFixedHeight(44)
        foot.setStyleSheet("background:#111;border-top:1px solid #2a2a2a;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 14, 8)
        self._btn_install_all = QPushButton("Instalar Tudo")
        self._btn_install_all.setStyleSheet(
            "QPushButton{background:#1a2a3a;color:#5aaaee;border:none;border-radius:3px;"
            "padding:4px 14px;font-size:12px;}"
            "QPushButton:hover{background:#1e3a4e;}"
            "QPushButton:disabled{background:#222;color:#555;}"
        )
        self._btn_install_all.clicked.connect(self._start_install_all)
        fl.addWidget(self._btn_install_all)
        fl.addStretch(1)
        btn_close = QPushButton("Fechar")
        btn_close.setStyleSheet(
            "QPushButton{background:#2a2a2a;color:#aaa;border:none;border-radius:3px;"
            "padding:4px 14px;font-size:12px;}"
            "QPushButton:hover{background:#333;color:#fff;}"
        )
        btn_close.clicked.connect(self.accept)
        fl.addWidget(btn_close)
        root.addWidget(foot)

    # ------------------------------------------------------------------ helpers

    def _platform_by_id(self, pid: str) -> dict | None:
        for p in self.PLATFORMS:
            if p["id"] == pid:
                return p
        return None

    def _is_installed(self, p: dict) -> bool:
        return is_tool_installed(p)

    def _check_all_installed(self):
        for i, p in enumerate(self.PLATFORMS):
            ok = self._is_installed(p)
            item = self._list.item(i)
            if ok:
                item.setText(f"{p['icon']}  {p['name']}  ✓")
                item.setForeground(QColor("#6dba6d"))
            else:
                item.setText(f"{p['icon']}  {p['name']}  –")
                item.setForeground(QColor("#888888"))

    def _filter(self, text: str):
        for i in range(self._list.count()):
            item = self._list.item(i)
            item.setHidden(text.lower() not in item.text().lower())

    # ------------------------------------------------------------------ UI slots

    def _on_select(self, row: int):
        if row < 0:
            return
        pid = self._list.item(row).data(Qt.ItemDataRole.UserRole)
        p = self._platform_by_id(pid)
        if p is None:
            return
        self._current_platform = p
        self._desc_lbl.setText(p["desc"])
        ok = self._is_installed(p)
        if ok:
            self._status_lbl.setText("✓ Instalado")
            self._status_lbl.setStyleSheet("color:#6dba6d;font-size:11px;")
        else:
            self._status_lbl.setText("– Não instalado")
            self._status_lbl.setStyleSheet("color:#888;font-size:11px;")
        if p.get("type", "").startswith("manual"):
            self._btn_action.setText("Verificar")
            self._btn_action.setEnabled(True)
        else:
            self._btn_action.setText("Instalar")
            self._btn_action.setEnabled(not ok)

    def _on_action(self):
        p = self._current_platform
        if p is None:
            return
        self._btn_action.setEnabled(False)
        self._log.clear()
        self._run_install(p)

    # ------------------------------------------------------------------ per-card install

    def _run_install(self, p: dict):
        ptype = p.get("type", "pip")
        pid   = p["id"]

        if ptype == "download_arduino_cli":
            w = _ArduinoCliInstallWorker()
            w.progress.connect(self._log.append)
            w.finished_ok.connect(lambda path, _pid=pid: self._on_arduino_cli_ok(path, _pid))
            w.failed.connect(self._on_arduino_cli_fail)
            self._threads.append(w)
            w.start()
            return

        if ptype == "manual_fpga":
            from core import fpga_gowin
            ferramentas = fpga_gowin.achar_ferramentas()
            for nome, caminho in ferramentas.items():
                self._log.append(f"{'✓' if caminho else '✗'} {nome}: {caminho or 'não encontrado'}")
            faltam = fpga_gowin.faltando(ferramentas)
            if faltam:
                self._log.append("\n" + fpga_gowin.MSG_INSTALAR.format(faltam=", ".join(faltam)))
            self._check_all_installed()
            self._btn_action.setEnabled(True)
            return

        if ptype == "pip":
            packages = p.get("packages", [])
            self._log.append(f"$ {sys.executable} -m pip install {' '.join(packages)}")
            worker: _WorkerBase = _PipInstallWorker(packages)
        elif ptype == "git_esp_idf":
            worker = _EspIdfInstallWorker()
        elif ptype == "manual_xc8":
            worker = _Xc8CheckWorker()
        else:
            self._btn_action.setEnabled(True)
            return

        thread = QThread()
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.line_ready.connect(self._log.append)
        worker.finished.connect(lambda rc, _pid=pid: self._on_install_done(rc, _pid))
        worker.finished.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()

    def _on_arduino_cli_ok(self, path: str, pid: str):
        self._log.append(f"\n✓ Arduino CLI instalado em: {path}")
        self._check_all_installed()
        self.board_installed.emit(pid)
        row = self._list.currentRow()
        if row >= 0:
            self._on_select(row)

    def _on_arduino_cli_fail(self, msg: str):
        self._log.append(f"\n✗ {msg}")
        self._btn_action.setEnabled(True)

    def _on_install_done(self, rc: int, pid: str):
        if rc == 0:
            self._log.append("\n✓ Instalação concluída.")
            self._check_all_installed()
            self.board_installed.emit(pid)
            row = self._list.currentRow()
            if row >= 0:
                self._on_select(row)
        else:
            self._log.append(f"\n✗ Falhou (código {rc}).")
            self._btn_action.setEnabled(True)

    # ------------------------------------------------------------------ "Instalar Tudo"

    def _start_install_all(self):
        pending = [
            p for p in self.PLATFORMS
            if not self._is_installed(p) and not p.get("type", "").startswith("manual")
        ]
        if not pending:
            self._log.clear()
            self._log.append("Todas as ferramentas automáticas já estão instaladas.")
            return

        self._log.clear()
        self._log.append(
            f"Instalando {len(pending)} ferramenta(s) em sequência — aguarde...\n"
        )
        self._btn_install_all.setEnabled(False)
        self._btn_action.setEnabled(False)

        w = ToolInstallWorker()
        w.progress.connect(self._log.append)
        w.tool_done.connect(self._on_batch_tool_done)
        w.all_done.connect(self._on_batch_all_done)
        self._threads.append(w)
        w.start()

    def _on_batch_tool_done(self, name: str, ok: bool, detail: str):
        icon = "✓" if ok else "✗"
        suffix = " instalado" if ok else f": {detail}"
        self._log.append(f"{icon} {name}{suffix}")

    def _on_batch_all_done(self):
        self._log.append("\nConcluído.")
        self._check_all_installed()
        self._btn_install_all.setEnabled(True)
        row = self._list.currentRow()
        if row >= 0:
            self._on_select(row)

    # ------------------------------------------------------------------ close

    def closeEvent(self, event):
        # Desconecta sinais do worker de download para evitar callbacks em
        # widgets ocultos; threads de subprocess continuam em background.
        for t in self._threads:
            if isinstance(t, (_ArduinoCliInstallWorker, ToolInstallWorker)) and t.isRunning():
                try:
                    t.disconnect()
                except Exception:
                    pass
        event.accept()
