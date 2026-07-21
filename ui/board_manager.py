"""
ui/board_manager.py — Gerenciador de placas e ferramentas.
"""

import shutil
import subprocess
import sys

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QLineEdit, QTextEdit, QWidget, QSplitter,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject
from PyQt6.QtGui import QColor


class _InstallWorker(QObject):
    line_ready = pyqtSignal(str)
    finished   = pyqtSignal(int)

    def __init__(self, cmd: list):
        super().__init__()
        self._cmd = cmd

    def run(self):
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            proc = subprocess.Popen(
                self._cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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


class BoardManagerDialog(QDialog):
    """
    Gerenciador de pacotes de placa.
    Visual: dark, modal, 640×480px.
    """

    PLATFORMS = [
        {"name": "Orange Pi (OPi.GPIO)",          "id": "orangepi",
         "desc": "Suporte GPIO para Orange Pi 4 Pro via OPi.GPIO",
         "install": ["pip", "install", "OPi.GPIO"], "check": "OPi.GPIO",       "icon": "🟠"},
        {"name": "Raspberry Pi Pico (MicroPython)", "id": "rpi_pico_mp",
         "desc": "MicroPython para Pico — instala mpremote + esptool",
         "install": ["pip", "install", "mpremote", "esptool"], "check": "mpremote", "icon": "🫐"},
        {"name": "ESP32 (esptool + mpremote)",     "id": "esp32_tools",
         "desc": "Ferramentas de flash para ESP32 com MicroPython",
         "install": ["pip", "install", "esptool", "mpremote"], "check": "esptool",  "icon": "⚡"},
        {"name": "ESP-IDF (ESP32 C/C++)",          "id": "esp_idf",
         "desc": "Framework oficial Espressif — instalação via script",
         "install": None, "check": "idf.py",       "icon": "⚡"},
        {"name": "Arduino CLI",                    "id": "arduino_cli",
         "desc": "CLI oficial Arduino — compila e faz upload de sketches",
         "install": None, "check": "arduino-cli",  "icon": "🔵"},
        {"name": "black (formatador Python)",      "id": "black",
         "desc": "Autoformatação de código Python",
         "install": ["pip", "install", "black"],    "check": "black",           "icon": "🐍"},
        {"name": "pyflakes (linter Python)",       "id": "pyflakes",
         "desc": "Análise estática de código Python",
         "install": ["pip", "install", "pyflakes"], "check": "pyflakes",        "icon": "🐍"},
    ]

    board_installed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gerenciador de Placas e Ferramentas")
        self.setFixedSize(640, 480)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet("QDialog{background:#1a1a1a;color:#ccc;} QLabel{color:#ccc;}")
        self._threads: list = []
        self._build()
        self._check_all_installed()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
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

        # Corpo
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
            item.setData(Qt.ItemDataRole.UserRole, p)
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

        # Rodapé
        foot = QWidget()
        foot.setFixedHeight(44)
        foot.setStyleSheet("background:#111;border-top:1px solid #2a2a2a;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 14, 8)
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

    def _is_installed(self, p: dict) -> bool:
        if shutil.which(p["check"]):
            return True
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            r = subprocess.run(
                [sys.executable, "-m", "pip", "show", p["check"]],
                capture_output=True, text=True, timeout=5, creationflags=flags,
            )
            return r.returncode == 0
        except Exception:
            return False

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

    def _on_select(self, row: int):
        if row < 0:
            return
        p = self._list.item(row).data(Qt.ItemDataRole.UserRole)
        self._desc_lbl.setText(p["desc"])
        ok = self._is_installed(p)
        if ok:
            self._status_lbl.setText("✓ Instalado")
            self._status_lbl.setStyleSheet("color:#6dba6d;font-size:11px;")
        else:
            self._status_lbl.setText("– Não instalado")
            self._status_lbl.setStyleSheet("color:#888;font-size:11px;")
        if p["install"] is not None:
            self._btn_action.setText("Instalar")
            self._btn_action.setEnabled(not ok)
        else:
            self._btn_action.setText("Verificar")
            self._btn_action.setEnabled(True)

    def _on_action(self):
        row = self._list.currentRow()
        if row < 0:
            return
        p = self._list.item(row).data(Qt.ItemDataRole.UserRole)

        if p["install"] is None:
            path = shutil.which(p["check"])
            if path:
                self._log.append(f"✓ Encontrado em: {path}")
                self._status_lbl.setText("✓ Encontrado")
                self._status_lbl.setStyleSheet("color:#6dba6d;font-size:11px;")
            else:
                check = p["check"]
                if check == "idf.py":
                    self._log.append(
                        "ESP-IDF não encontrado.\n"
                        "Instale via: docs.espressif.com/projects/esp-idf/en/latest/"
                    )
                elif check == "arduino-cli":
                    self._log.append(
                        "Arduino CLI não encontrado.\n"
                        "Baixe em: arduino.github.io/arduino-cli/latest/installation/"
                    )
                else:
                    self._log.append(f"{check} não encontrado no PATH.")
            return

        self._btn_action.setEnabled(False)
        self._log.clear()
        self._log.append(f"$ {' '.join(p['install'])}\n")

        thread = QThread()
        worker = _InstallWorker(p["install"])
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.line_ready.connect(self._log.append)
        worker.finished.connect(lambda rc, pid=p["id"]: self._on_install_done(rc, pid))
        worker.finished.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()

    def _on_install_done(self, rc: int, pid: str):
        if rc == 0:
            self._log.append("\n✓ Instalação concluída.")
            self._check_all_installed()
            self.board_installed.emit(pid)
        else:
            self._log.append(f"\n✗ Falhou (código {rc}).")
            self._btn_action.setEnabled(True)
