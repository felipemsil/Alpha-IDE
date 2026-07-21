"""
ui/library_manager.py — Gerenciador de bibliotecas Python/C.
"""

import subprocess
import sys

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QLineEdit, QTextEdit, QWidget, QSplitter,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject
from PyQt6.QtGui import QColor, QFont


class _PipWorker(QObject):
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


class LibraryManagerDialog(QDialog):
    """
    Gerenciador de bibliotecas para as placas suportadas.
    Visual: dark, 700×500px, não-bloqueante (WindowModal).
    """

    CATALOG = [
        {"name": "OPi.GPIO",        "desc": "GPIO para Orange Pi (drop-in RPi.GPIO)",       "tags": ["gpio", "orangepi"]},
        {"name": "OrangePi.GPIO",   "desc": "GPIO alternativo para Orange Pi",              "tags": ["gpio", "orangepi"]},
        {"name": "smbus2",          "desc": "Comunicação I2C via smbus",                    "tags": ["i2c", "sensor"]},
        {"name": "spidev",          "desc": "Comunicação SPI nativa Linux",                 "tags": ["spi"]},
        {"name": "pyserial",        "desc": "Comunicação serial USB/UART",                  "tags": ["serial", "uart"]},
        {"name": "mpremote",        "desc": "Upload e REPL para MicroPython via USB",       "tags": ["pico", "esp32", "micropython"]},
        {"name": "esptool",         "desc": "Flash de firmware para ESP32/ESP8266",         "tags": ["esp32", "flash"]},
        {"name": "rshell",          "desc": "Shell remoto para MicroPython",                "tags": ["pico", "esp32", "micropython"]},
        {"name": "adafruit-blinka", "desc": "Compatibilidade CircuitPython no Linux",       "tags": ["sensor", "i2c"]},
        {"name": "RPi.GPIO",        "desc": "GPIO Raspberry Pi (referência)",               "tags": ["gpio"]},
        {"name": "paho-mqtt",       "desc": "Cliente MQTT para IoT",                       "tags": ["iot", "mqtt", "wifi"]},
        {"name": "flask",           "desc": "Servidor web leve para API GPIO",              "tags": ["web", "api"]},
        {"name": "requests",        "desc": "HTTP para ESP32/Pico com MicroPython",         "tags": ["http", "wifi"]},
        {"name": "black",           "desc": "Formatação automática Python",                 "tags": ["dev", "tools"]},
        {"name": "pyflakes",        "desc": "Linting estático Python",                     "tags": ["dev", "tools"]},
        {"name": "luma.oled",       "desc": "Driver display OLED SSD1306 via I2C",         "tags": ["display", "i2c"]},
        {"name": "Pillow",          "desc": "Processamento de imagem",                     "tags": ["image", "display"]},
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gerenciador de Bibliotecas")
        self.setMinimumSize(700, 500)
        self.resize(700, 500)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet("QDialog{background:#1a1a1a;color:#ccc;} QLabel{color:#ccc;}")
        self._threads: list = []
        self._current_lib: dict | None = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        hdr = QWidget()
        hdr.setFixedHeight(48)
        hdr.setStyleSheet("background:#111;border-bottom:1px solid #2a2a2a;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 0, 14, 0)
        title = QLabel("Gerenciador de Bibliotecas")
        title.setStyleSheet("color:#eee;font-size:14px;")
        hl.addWidget(title)
        hl.addStretch(1)
        root.addWidget(hdr)

        # Corpo: 2 colunas
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("QSplitter::handle{background:#111;width:1px;}")

        # Coluna esquerda
        left = QWidget()
        left.setStyleSheet("background:#161616;")
        left.setFixedWidth(300)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Buscar bibliotecas...")
        self._search.setStyleSheet(
            "background:#0e0e0e;color:#aaa;border:none;"
            "border-bottom:1px solid #2a2a2a;padding:6px 12px;font-size:11px;"
        )
        self._search.setFixedHeight(32)
        self._search.textChanged.connect(self._filter)
        ll.addWidget(self._search)

        self._list = QListWidget()
        self._list.setStyleSheet(
            "QListWidget{background:#161616;border:none;color:#ccc;}"
            "QListWidget::item{padding:8px 12px;border-bottom:1px solid #1a1a1a;}"
            "QListWidget::item:selected{background:#264f78;color:#fff;}"
            "QListWidget::item:hover{background:#1e1e1e;}"
        )
        self._list.currentRowChanged.connect(self._on_select)
        self._populate_list()
        ll.addWidget(self._list, 1)

        # Coluna direita
        right = QWidget()
        right.setStyleSheet("background:#141414;")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(8)

        self._name_lbl = QLabel("Selecione uma biblioteca")
        self._name_lbl.setStyleSheet("color:#eee;font-size:15px;")
        self._version_lbl = QLabel("")
        self._version_lbl.setStyleSheet("color:#6dba6d;font-size:11px;")
        self._desc_lbl = QLabel("")
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setStyleSheet("color:#aaa;font-size:12px;")
        self._tags_lbl = QLabel("")
        self._tags_lbl.setStyleSheet("color:#e8720c;font-size:11px;")

        self._btn_install = QPushButton("Instalar")
        self._btn_install.setFixedWidth(100)
        self._btn_install.setEnabled(False)
        self._btn_install.setStyleSheet(
            "QPushButton{background:#1a3a1a;color:#6dba6d;border:none;border-radius:3px;"
            "padding:4px 12px;font-size:12px;}"
            "QPushButton:hover{background:#1e4a1e;}"
            "QPushButton:disabled{background:#222;color:#555;}"
        )
        self._btn_install.clicked.connect(self._on_install)

        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setStyleSheet(
            "background:#0e0e0e;color:#888;border:none;"
            "font-size:11px;font-family:monospace;"
        )

        rl.addWidget(self._name_lbl)
        rl.addWidget(self._version_lbl)
        rl.addWidget(self._desc_lbl)
        rl.addWidget(self._tags_lbl)
        rl.addWidget(self._btn_install)
        rl.addWidget(self._log, 1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([300, 400])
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

    def _populate_list(self, filter_text: str = ""):
        self._list.clear()
        for lib in self.CATALOG:
            text = filter_text.lower()
            if text and text not in lib["name"].lower() and \
               text not in lib["desc"].lower() and \
               not any(text in t for t in lib["tags"]):
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, lib)
            item.setText(f"{lib['name']}")
            self._list.addItem(item)

    def _filter(self, text: str):
        self._populate_list(text)

    def _get_installed_version(self, name: str) -> str | None:
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            r = subprocess.run(
                [sys.executable, "-m", "pip", "show", name],
                capture_output=True, text=True, timeout=5, creationflags=flags,
            )
            if r.returncode == 0:
                for line in r.stdout.splitlines():
                    if line.startswith("Version:"):
                        return line.split(":", 1)[1].strip()
        except Exception:
            pass
        return None

    def _on_select(self, row: int):
        if row < 0:
            return
        item = self._list.item(row)
        if not item:
            return
        lib = item.data(Qt.ItemDataRole.UserRole)
        self._current_lib = lib
        self._name_lbl.setText(lib["name"])
        self._desc_lbl.setText(lib["desc"])
        self._tags_lbl.setText("  ".join(f"[{t}]" for t in lib["tags"]))

        version = self._get_installed_version(lib["name"])
        if version:
            self._version_lbl.setText(f"v{version} instalado")
            self._btn_install.setText("Desinstalar")
            self._btn_install.setStyleSheet(
                "QPushButton{background:#3a1a1a;color:#f44;border:none;border-radius:3px;"
                "padding:4px 12px;font-size:12px;}"
                "QPushButton:hover{background:#4a1a1a;}"
            )
        else:
            self._version_lbl.setText("Não instalado")
            self._btn_install.setText("Instalar")
            self._btn_install.setStyleSheet(
                "QPushButton{background:#1a3a1a;color:#6dba6d;border:none;border-radius:3px;"
                "padding:4px 12px;font-size:12px;}"
                "QPushButton:hover{background:#1e4a1e;}"
            )
        self._btn_install.setEnabled(True)

    def _on_install(self):
        if not self._current_lib:
            return
        lib = self._current_lib
        installing = self._btn_install.text() == "Instalar"
        cmd = [sys.executable, "-m", "pip",
               "install" if installing else "uninstall", "-y", lib["name"]]

        self._btn_install.setEnabled(False)
        self._log.clear()
        self._log.append(f"$ {' '.join(cmd)}\n")

        thread = QThread()
        worker = _PipWorker(cmd)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.line_ready.connect(self._log.append)
        worker.finished.connect(lambda rc: self._on_pip_done(rc, lib["name"]))
        worker.finished.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()

    def _on_pip_done(self, rc: int, name: str):
        if rc == 0:
            self._log.append("\n✓ Operação concluída.")
        else:
            self._log.append(f"\n✗ Falhou (código {rc}).")
        # Atualiza o painel direito com o novo status
        if self._current_lib and self._current_lib["name"] == name:
            self._on_select(self._list.currentRow())
        else:
            self._btn_install.setEnabled(True)
