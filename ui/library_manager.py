"""
ui/library_manager.py — Gerenciador de bibliotecas estilo Arduino IDE.
"""

import subprocess
import sys

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QLineEdit,
    QTextEdit, QWidget, QScrollArea, QFrame, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject


# ── Pip worker ────────────────────────────────────────────────────────────────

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


# ── Verificador de status em background ───────────────────────────────────────

class _StatusChecker(QObject):
    status_ready = pyqtSignal(str, str)   # (name, version ou "")
    all_done     = pyqtSignal()

    def __init__(self, names: list):
        super().__init__()
        self._names = names

    def run(self):
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        for name in self._names:
            try:
                r = subprocess.run(
                    [sys.executable, "-m", "pip", "show", name],
                    capture_output=True, text=True, timeout=5, creationflags=flags,
                )
                version = ""
                if r.returncode == 0:
                    for line in r.stdout.splitlines():
                        if line.startswith("Version:"):
                            version = line.split(":", 1)[1].strip()
                            break
                self.status_ready.emit(name, version)
            except Exception:
                self.status_ready.emit(name, "")
        self.all_done.emit()


# ── Card de biblioteca ────────────────────────────────────────────────────────

class _LibraryCard(QFrame):
    install_requested   = pyqtSignal(object)
    uninstall_requested = pyqtSignal(object)

    def __init__(self, lib: dict, parent=None):
        super().__init__(parent)
        self._lib     = lib
        self._version = None   # None=verificando, ""=não instalado, "x.y.z"=instalado
        self._build()

    def _build(self):
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setObjectName("LibCard")
        self.setStyleSheet(
            "#LibCard { background: #1e1e1e; border: 1px solid #2a2a2a; border-radius: 4px; }"
            "#LibCard:hover { border-color: #3a3a3a; }"
        )
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)

        # Linha 1: nome + autor
        row1 = QHBoxLayout()
        row1.setSpacing(10)
        self._name_lbl = QLabel(self._lib["name"])
        self._name_lbl.setStyleSheet(
            "color:#e8e8e8; font-size:13px; font-weight:bold;"
            " background:transparent; border:none;"
        )
        author = self._lib.get("author", "—")
        self._author_lbl = QLabel(f"by {author}")
        self._author_lbl.setStyleSheet(
            "color:#555; font-size:11px; background:transparent; border:none;"
        )
        row1.addWidget(self._name_lbl)
        row1.addWidget(self._author_lbl)
        row1.addStretch(1)
        lay.addLayout(row1)

        # Linha 2: descrição
        self._desc_lbl = QLabel(self._lib["desc"])
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setStyleSheet(
            "color:#888; font-size:11px; background:transparent; border:none;"
        )
        lay.addWidget(self._desc_lbl)

        # Linha 3: tags
        tags_text = "  ".join(f"[{t}]" for t in self._lib["tags"])
        tags_lbl = QLabel(tags_text)
        tags_lbl.setStyleSheet(
            "color:#e8720c; font-size:10px; background:transparent; border:none;"
        )
        lay.addWidget(tags_lbl)

        # Linha 4: status + botão
        row4 = QHBoxLayout()
        row4.setSpacing(8)
        self._status_lbl = QLabel("Verificando instalação...")
        self._status_lbl.setStyleSheet(
            "color:#555; font-size:10px; background:transparent; border:none;"
        )
        self._btn = QPushButton("...")
        self._btn.setFixedSize(90, 26)
        self._btn.setEnabled(False)
        self._btn.clicked.connect(self._on_btn)
        self._style_btn_neutral()
        row4.addWidget(self._status_lbl)
        row4.addStretch(1)
        row4.addWidget(self._btn)
        lay.addLayout(row4)

    # ── API pública ───────────────────────────────────────────────────────────

    def set_status(self, version: str):
        self._version = version
        if version:
            self._status_lbl.setText(f"versão {version} instalada")
            self._status_lbl.setStyleSheet(
                "color:#6dba6d; font-size:10px; background:transparent; border:none;"
            )
            self._btn.setText("Remover")
            self._btn.setEnabled(True)
            self._style_btn_remove()
        else:
            self._status_lbl.setText("Não instalado")
            self._status_lbl.setStyleSheet(
                "color:#555; font-size:10px; background:transparent; border:none;"
            )
            self._btn.setText("Instalar")
            self._btn.setEnabled(True)
            self._style_btn_install()

    def set_busy(self, busy: bool):
        self._btn.setEnabled(not busy)
        if busy:
            self._btn.setText("...")
            self._style_btn_neutral()

    def is_installed(self) -> bool:
        return bool(self._version)

    # ── Internos ──────────────────────────────────────────────────────────────

    def _on_btn(self):
        if self._version:
            self.uninstall_requested.emit(self._lib)
        else:
            self.install_requested.emit(self._lib)

    def _style_btn_install(self):
        self._btn.setStyleSheet(
            "QPushButton { background:#1a3a1a; color:#6dba6d; border:none;"
            " border-radius:3px; font-size:11px; }"
            "QPushButton:hover { background:#1e4a1e; }"
            "QPushButton:disabled { background:#222; color:#555; }"
        )

    def _style_btn_remove(self):
        self._btn.setStyleSheet(
            "QPushButton { background:#3a1a1a; color:#f66; border:none;"
            " border-radius:3px; font-size:11px; }"
            "QPushButton:hover { background:#4a1a1a; }"
            "QPushButton:disabled { background:#222; color:#555; }"
        )

    def _style_btn_neutral(self):
        self._btn.setStyleSheet(
            "QPushButton { background:#222; color:#555; border:none;"
            " border-radius:3px; font-size:11px; }"
        )


# ── Dialog principal ──────────────────────────────────────────────────────────

class LibraryManagerDialog(QDialog):
    """
    Gerenciador de bibliotecas estilo Arduino IDE.
    Cards pesquisáveis com nome, autor, descrição, versão e botões de ação.
    Visual: dark, 720×580px, não-bloqueante (WindowModal).
    """

    CATALOG = [
        {"name": "OPi.GPIO",        "author": "solderparty",              "desc": "GPIO para Orange Pi (drop-in RPi.GPIO)",       "tags": ["gpio", "orangepi"]},
        {"name": "OrangePi.GPIO",   "author": "Torxgewinde",              "desc": "GPIO alternativo para Orange Pi",              "tags": ["gpio", "orangepi"]},
        {"name": "smbus2",          "author": "Karl-Petter Lindegaard",   "desc": "Comunicação I2C via smbus",                    "tags": ["i2c", "sensor"]},
        {"name": "spidev",          "author": "LeMaker",                  "desc": "Comunicação SPI nativa Linux",                 "tags": ["spi"]},
        {"name": "pyserial",        "author": "Chris Liechti",            "desc": "Comunicação serial USB/UART",                  "tags": ["serial", "uart"]},
        {"name": "mpremote",        "author": "MicroPython",              "desc": "Upload e REPL para MicroPython via USB",       "tags": ["pico", "esp32", "micropython"]},
        {"name": "esptool",         "author": "Espressif Systems",        "desc": "Flash de firmware para ESP32/ESP8266",         "tags": ["esp32", "flash"]},
        {"name": "rshell",          "author": "Dave Hylands",             "desc": "Shell remoto para MicroPython",                "tags": ["pico", "esp32", "micropython"]},
        {"name": "adafruit-blinka", "author": "Adafruit Industries",      "desc": "Compatibilidade CircuitPython no Linux",       "tags": ["sensor", "i2c"]},
        {"name": "RPi.GPIO",        "author": "Ben Croston",              "desc": "GPIO Raspberry Pi (referência)",               "tags": ["gpio"]},
        {"name": "paho-mqtt",       "author": "Eclipse Foundation",       "desc": "Cliente MQTT para IoT",                       "tags": ["iot", "mqtt", "wifi"]},
        {"name": "flask",           "author": "Pallets",                  "desc": "Servidor web leve para API GPIO",              "tags": ["web", "api"]},
        {"name": "requests",        "author": "Kenneth Reitz",            "desc": "HTTP cliente Python",                          "tags": ["http", "wifi"]},
        {"name": "black",           "author": "Python Software Foundation","desc": "Formatação automática Python",                 "tags": ["dev", "tools"]},
        {"name": "pyflakes",        "author": "PyCQA",                    "desc": "Linting estático Python",                     "tags": ["dev", "tools"]},
        {"name": "luma.oled",       "author": "Richard Hull",             "desc": "Driver display OLED SSD1306 via I2C",         "tags": ["display", "i2c"]},
        {"name": "Pillow",          "author": "Alex Clark",               "desc": "Processamento de imagem",                     "tags": ["image", "display"]},
    ]

    _FILTER_ALL       = 0
    _FILTER_INSTALLED = 1
    _FILTER_UPDATE    = 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gerenciador de Bibliotecas — GPIO IDE")
        self.setMinimumSize(720, 580)
        self.resize(720, 580)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet("QDialog { background:#1a1a1a; color:#ccc; }")
        self._threads: list        = []
        self._cards:  dict         = {}   # name → _LibraryCard
        self._active_filter        = self._FILTER_ALL
        self._build()
        self._start_status_check()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        hdr = QWidget()
        hdr.setFixedHeight(48)
        hdr.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 0, 16, 0)
        title = QLabel("Gerenciador de Bibliotecas")
        title.setStyleSheet("color:#eee; font-size:14px;")
        hl.addWidget(title)
        hl.addStretch(1)
        root.addWidget(hdr)

        # Busca
        search_bar = QWidget()
        search_bar.setFixedHeight(40)
        search_bar.setStyleSheet("background:#161616; border-bottom:1px solid #222;")
        sl = QHBoxLayout(search_bar)
        sl.setContentsMargins(12, 6, 12, 6)
        self._search = QLineEdit()
        self._search.setPlaceholderText("Buscar por nome, autor ou tag...")
        self._search.setStyleSheet(
            "QLineEdit { background:#0e0e0e; color:#ccc; border:1px solid #333;"
            " border-radius:3px; padding:3px 10px; font-size:11px; }"
            "QLineEdit:focus { border-color:#e8720c; }"
        )
        self._search.textChanged.connect(self._apply_filter)
        sl.addWidget(self._search)
        root.addWidget(search_bar)

        # Abas de filtro
        filter_bar = QWidget()
        filter_bar.setFixedHeight(34)
        filter_bar.setStyleSheet("background:#141414; border-bottom:1px solid #222;")
        fl = QHBoxLayout(filter_bar)
        fl.setContentsMargins(12, 0, 12, 0)
        fl.setSpacing(0)

        self._filter_btns: list[QPushButton] = []
        for i, label in enumerate(["Todas", "Instaladas", "Atualização disponível"]):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.setFixedHeight(34)
            btn.setProperty("filter_idx", i)
            btn.clicked.connect(self._on_filter_tab)
            self._style_filter_btn(btn, i == 0)
            fl.addWidget(btn)
            self._filter_btns.append(btn)

        fl.addStretch(1)
        self._count_lbl = QLabel(f"0 de {len(self.CATALOG)} bibliotecas")
        self._count_lbl.setStyleSheet("color:#555; font-size:10px;")
        fl.addWidget(self._count_lbl)
        root.addWidget(filter_bar)

        # Área de scroll com cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background:#1a1a1a; border:none; }"
            "QScrollBar:vertical { background:#111; width:8px; border:none; }"
            "QScrollBar::handle:vertical { background:#333; border-radius:4px; min-height:20px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }"
        )

        cards_container = QWidget()
        cards_container.setStyleSheet("background:#1a1a1a;")
        self._cards_layout = QVBoxLayout(cards_container)
        self._cards_layout.setContentsMargins(12, 10, 12, 10)
        self._cards_layout.setSpacing(8)

        for lib in self.CATALOG:
            card = _LibraryCard(lib)
            card.install_requested.connect(self._on_install)
            card.uninstall_requested.connect(self._on_uninstall)
            self._cards[lib["name"]] = card
            self._cards_layout.addWidget(card)

        # Placeholder para lista vazia
        self._empty_lbl = QLabel("Nenhuma biblioteca encontrada.")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("color:#444; font-size:12px;")
        self._empty_lbl.hide()
        self._cards_layout.addWidget(self._empty_lbl)
        self._cards_layout.addStretch(1)

        scroll.setWidget(cards_container)
        root.addWidget(scroll, 1)

        # Log collapsível (visível durante instalação)
        self._log_container = QWidget()
        self._log_container.setStyleSheet("background:#0e0e0e;")
        self._log_container.hide()
        log_lay = QVBoxLayout(self._log_container)
        log_lay.setContentsMargins(0, 0, 0, 0)
        log_lay.setSpacing(0)

        log_hdr = QWidget()
        log_hdr.setFixedHeight(24)
        log_hdr.setStyleSheet("background:#111; border-top:1px solid #2a2a2a;")
        lhl = QHBoxLayout(log_hdr)
        lhl.setContentsMargins(12, 0, 12, 0)
        lhl.setSpacing(0)
        lhl.addWidget(QLabel("Output"))
        lhl.addStretch(1)
        btn_hide_log = QPushButton("×")
        btn_hide_log.setFixedSize(18, 18)
        btn_hide_log.setStyleSheet(
            "QPushButton { background:transparent; color:#555; border:none; font-size:13px; }"
            "QPushButton:hover { color:#aaa; }"
        )
        btn_hide_log.clicked.connect(lambda: self._log_container.hide())
        lhl.addWidget(btn_hide_log)
        log_lay.addWidget(log_hdr)

        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setFixedHeight(100)
        self._log.setStyleSheet(
            "QTextEdit { background:#0e0e0e; color:#888; border:none;"
            " font-size:10px; font-family:monospace; padding:4px 12px; }"
        )
        log_lay.addWidget(self._log)
        root.addWidget(self._log_container)

        # Rodapé
        foot = QWidget()
        foot.setFixedHeight(44)
        foot.setStyleSheet("background:#111; border-top:1px solid #2a2a2a;")
        ftl = QHBoxLayout(foot)
        ftl.setContentsMargins(14, 8, 14, 8)
        ftl.addStretch(1)
        btn_close = QPushButton("Fechar")
        btn_close.setStyleSheet(
            "QPushButton { background:#2a2a2a; color:#aaa; border:none;"
            " border-radius:3px; padding:4px 14px; font-size:12px; }"
            "QPushButton:hover { background:#333; color:#fff; }"
        )
        btn_close.clicked.connect(self.accept)
        ftl.addWidget(btn_close)
        root.addWidget(foot)

        self._apply_filter()

    # ── Abas de filtro ────────────────────────────────────────────────────────

    def _style_filter_btn(self, btn: QPushButton, active: bool):
        if active:
            btn.setStyleSheet(
                "QPushButton { background:transparent; color:#e8720c; border:none;"
                " border-bottom:2px solid #e8720c; border-radius:0; padding:0 12px;"
                " font-size:11px; }"
            )
        else:
            btn.setStyleSheet(
                "QPushButton { background:transparent; color:#555; border:none;"
                " border-bottom:2px solid transparent; border-radius:0; padding:0 12px;"
                " font-size:11px; }"
                "QPushButton:hover { color:#888; }"
            )

    def _on_filter_tab(self):
        btn = self.sender()
        idx = btn.property("filter_idx")
        self._active_filter = idx
        for i, b in enumerate(self._filter_btns):
            b.setChecked(i == idx)
            self._style_filter_btn(b, i == idx)
        self._apply_filter()

    # ── Busca / filtro ────────────────────────────────────────────────────────

    def _apply_filter(self):
        text = self._search.text().lower()
        visible = 0

        for lib in self.CATALOG:
            card = self._cards[lib["name"]]
            show = True

            if text:
                haystack = (
                    lib["name"].lower()
                    + lib.get("author", "").lower()
                    + lib["desc"].lower()
                    + " ".join(lib["tags"])
                )
                if text not in haystack:
                    show = False

            if show:
                if self._active_filter == self._FILTER_INSTALLED:
                    show = card.is_installed()
                elif self._active_filter == self._FILTER_UPDATE:
                    show = False   # verificação de versão remota não disponível

            card.setVisible(show)
            if show:
                visible += 1

        if self._active_filter == self._FILTER_UPDATE and visible == 0:
            self._empty_lbl.setText(
                "Verificação de atualizações requer conexão com PyPI.\n"
                "Use  pip list --outdated  no terminal."
            )
        elif visible == 0:
            self._empty_lbl.setText("Nenhuma biblioteca encontrada.")

        self._empty_lbl.setVisible(visible == 0)
        self._count_lbl.setText(f"{visible} de {len(self.CATALOG)} bibliotecas")

    # ── Verificação de status em background ───────────────────────────────────

    def _start_status_check(self):
        names   = [lib["name"] for lib in self.CATALOG]
        checker = _StatusChecker(names)
        thread  = QThread()
        checker.moveToThread(thread)
        thread.started.connect(checker.run)
        checker.status_ready.connect(self._on_status_ready)
        checker.all_done.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()

    def _on_status_ready(self, name: str, version: str):
        card = self._cards.get(name)
        if card:
            card.set_status(version)
        self._apply_filter()

    # ── Instalação / remoção ──────────────────────────────────────────────────

    def _on_install(self, lib: dict):
        self._run_pip(lib, install=True)

    def _on_uninstall(self, lib: dict):
        self._run_pip(lib, install=False)

    def _run_pip(self, lib: dict, install: bool):
        name = lib["name"]
        card = self._cards.get(name)
        if card:
            card.set_busy(True)

        cmd = [sys.executable, "-m", "pip",
               "install" if install else "uninstall", "-y", name]
        self._log.clear()
        self._log.append(f"$ {' '.join(cmd)}")
        self._log_container.show()

        thread = QThread()
        worker = _PipWorker(cmd)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.line_ready.connect(self._log.append)
        worker.finished.connect(lambda rc: self._on_pip_done(rc, name))
        worker.finished.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()

    def _on_pip_done(self, rc: int, name: str):
        if rc == 0:
            self._log.append("\n✓ Operação concluída com sucesso.")
            self._recheck(name)
        else:
            self._log.append(f"\n✗ Falhou (código {rc}).")
            card = self._cards.get(name)
            if card:
                card.set_busy(False)

    def _recheck(self, name: str):
        checker = _StatusChecker([name])
        thread  = QThread()
        checker.moveToThread(thread)
        thread.started.connect(checker.run)
        checker.status_ready.connect(self._on_status_ready)
        checker.all_done.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._threads.append(thread)
        thread.start()
