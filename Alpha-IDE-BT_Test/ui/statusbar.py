"""
ui/statusbar.py — Barra de status inferior.
Fundo preto com detalhes na cor de destaque da IDE.

Contém:
  _BoardButton  — seletor de placa (Raspberry Pi Pico, ESP32, ...)
  _LangButton   — seletor de linguagem (Python, C)
  StatusBar     — widget principal
"""

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QFrame, QMenu
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QIcon
from core.theme import BG_STATUSBAR, ACCENT, TEXT_STATUS

# ── Definição de placas ───────────────────────────────────────────────────────
BOARDS = [
    {
        "id":       "rpi_pico",
        "label":    "Raspberry Pi Pico",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "Python",
    },
    {
        "id":       "rpi_pico2",
        "label":    "Raspberry Pi Pico 2",
        "chip":     "RP2350",
        "icon":     "🫐",
        "lang":     "Python",
    },
    {
        "id":       "esp32",
        "label":    "ESP32",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
    },
    {
        "id":       "esp32s3",
        "label":    "ESP32-S3",
        "chip":     "Xtensa LX7",
        "icon":     "⚡",
        "lang":     "C",
    },
    {
        "id":       "esp32c3",
        "label":    "ESP32-C3",
        "chip":     "RISC-V",
        "icon":     "⚡",
        "lang":     "C",
    },
    {
        "id":       "arduino_r4_wifi",
        "label":    "Arduino UNO R4 WiFi",
        "chip":     "RA4M1 + ESP32-S3",
        "icon":     "🔵",
        "lang":     "C",
    },
    {
        "id":       "pic18f4550",
        "label":    "PIC18F4550",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
    },
    {
        "id":       "tang_nano_9k",
        "label":    "Tang Nano 9K",
        "chip":     "Gowin GW1NR-9 (FPGA)",
        "icon":     "🟩",
        "lang":     "Verilog",
    },
]

BOARD_BY_ID = {b["id"]: b for b in BOARDS}
DEFAULT_BOARD = BOARDS[0]

_MENU_QSS = (
    "QMenu { background: #1e1e1e; color: #ccc; border: 1px solid #3a3a3a;"
    "        border-radius: 4px; padding: 4px 0; font-size: 12px;"
    "        font-family: 'SF Mono','Cascadia Code','Consolas',monospace; }"
    "QMenu::item { padding: 5px 18px; }"
    "QMenu::item:selected { background: #2a2a2a; color: #fff; }"
    "QMenu::item:disabled { color: #444; }"
    "QMenu::separator { height: 1px; background: #2a2a2a; margin: 3px 0; }"
)


# ── Seletor de placa ──────────────────────────────────────────────────────────
class _BoardButton(QLabel):
    board_changed = pyqtSignal(dict)   # emite o dict da placa escolhida
    remap_port    = pyqtSignal()       # clique direito → "Trocar placa desta porta..."

    def __init__(self, parent=None):
        super().__init__(parent)
        self._board = DEFAULT_BOARD
        self._remap_enabled = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Clique para trocar a placa alvo  |  Botão direito para reatribuir porta")
        self._refresh()

    def _refresh(self):
        b = self._board
        self.setText(f"{b['icon']} {b['label']}  ·  {b['chip']}")
        self.setStyleSheet(
            f"color: {ACCENT}; font-size: 11px; padding: 0 8px;"
            f"font-family: 'SF Mono','Cascadia Code','Consolas',monospace;"
        )

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self._show_context_menu()
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        menu = QMenu(self)
        menu.setStyleSheet(_MENU_QSS)
        for board in BOARDS:
            act = menu.addAction(f"{board['icon']}  {board['label']}  ·  {board['chip']}")
            act.setData(board["id"])
            if board["id"] == self._board["id"]:
                act.setEnabled(False)
        chosen = menu.exec(QCursor.pos())
        if chosen and chosen.data():
            self._board = BOARD_BY_ID[chosen.data()]
            self._refresh()
            self.board_changed.emit(self._board)

    def _show_context_menu(self):
        if not self._remap_enabled:
            return
        menu = QMenu(self)
        menu.setStyleSheet(_MENU_QSS)
        act = menu.addAction("🔄  Trocar placa desta porta...")
        if menu.exec(QCursor.pos()) == act:
            self.remap_port.emit()

    def set_remap_enabled(self, enabled: bool):
        self._remap_enabled = enabled

    def set_board(self, board_id: str):
        if board_id in BOARD_BY_ID:
            self._board = BOARD_BY_ID[board_id]
            self._refresh()

    @property
    def current_board(self) -> dict:
        return self._board


# ── Seletor de linguagem ──────────────────────────────────────────────────────
class _LangButton(QLabel):
    language_changed = pyqtSignal(str)

    LANGUAGES = ["Python", "C", "Verilog"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current = "Python"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Clique para trocar a linguagem de highlight")
        self._refresh()

    def _refresh(self):
        icons = {"Python": "🐍", "C": "⚙", "Verilog": "🟩"}
        icon = icons.get(self._current, "📄")
        self.setText(f"{icon} {self._current}")
        self.setStyleSheet(
            f"color: {ACCENT}; font-size: 11px; padding: 0 8px;"
            f"font-family: 'SF Mono','Cascadia Code','Consolas',monospace;"
            f"border-bottom: 1px solid {ACCENT};"
        )

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        menu = QMenu(self)
        menu.setStyleSheet(_MENU_QSS)
        icons = {"Python": "🐍", "C": "⚙", "Verilog": "🟩"}
        for lang in self.LANGUAGES:
            act = menu.addAction(f"{icons[lang]}  {lang}")
            act.setData(lang)
            if lang == self._current:
                act.setEnabled(False)
        chosen = menu.exec(QCursor.pos())
        if chosen and chosen.data():
            self._current = chosen.data()
            self._refresh()
            self.language_changed.emit(self._current)

    def set_language(self, lang: str):
        if lang in self.LANGUAGES:
            self._current = lang
            self._refresh()


# ── StatusBar ─────────────────────────────────────────────────────────────────
class StatusBar(QWidget):
    board_changed    = pyqtSignal(dict)
    language_changed = pyqtSignal(str)
    remap_port       = pyqtSignal()   # forwarded de _BoardButton.remap_port

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(22)
        self.setObjectName("ideStatusBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            f"QWidget#ideStatusBar {{ background: {BG_STATUSBAR};"
            " border-top: 1px solid #1e1e1e; }"
            "QWidget#ideStatusBar QLabel { background: transparent; }"
        )

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 12, 0)
        lay.setSpacing(0)

        def _lbl(text: str) -> QLabel:
            l = QLabel(text)
            l.setStyleSheet(
                "color: #666666; font-size: 11px; padding: 0 8px;"
                "font-family: 'SF Mono','Cascadia Code','Consolas',monospace;"
            )
            return l

        def _sep() -> QFrame:
            f = QFrame()
            f.setFrameShape(QFrame.Shape.VLine)
            f.setFixedHeight(12)
            f.setFixedWidth(1)
            f.setStyleSheet("background: #2a2a2a; border: none; margin: 0 2px;")
            return f

        # Seletor de placa (à esquerda, destaque)
        self._board_btn = _BoardButton(self)
        self._board_btn.board_changed.connect(self._on_board_changed)
        self._board_btn.remap_port.connect(self.remap_port)

        self._conn   = _lbl("Desconectado")
        self._save   = _lbl("Salvo")
        self._lang   = _LangButton(self)
        self._lang.language_changed.connect(self.language_changed)
        self._cursor = _lbl("Ln 1, Col 1")

        lay.addWidget(self._board_btn)
        lay.addWidget(_sep())
        lay.addWidget(self._conn)
        lay.addWidget(_sep())
        lay.addWidget(self._save)
        lay.addStretch(1)
        lay.addWidget(self._lang)
        lay.addWidget(_sep())
        lay.addWidget(self._cursor)

        # Estado inicial: nenhum dispositivo físico detectado ainda
        self.set_connection(False)

    def _on_board_changed(self, board: dict):
        # Força linguagem da placa
        self._lang.set_language(board["lang"])
        self.language_changed.emit(board["lang"])
        self.board_changed.emit(board)

    # ── API pública ───────────────────────────────────────────────────────────
    def set_board(self, board_id: str):
        """Define a placa ativa programaticamente (ex: detecção automática)."""
        self._board_btn.set_board(board_id)

    def set_save_status(self, text: str):
        self._save.setText(text)

    def set_cursor(self, line: int, col: int):
        self._cursor.setText(f"Ln {line}, Col {col}")

    def set_connection(self, connected: bool):
        self._conn.setText("Conectado" if connected else "Desconectado")
        color = "#666666" if connected else "#664444"
        self._conn.setStyleSheet(
            f"color: {color}; font-size: 11px; padding: 0 8px;"
            "font-family: 'SF Mono','Cascadia Code','Consolas',monospace;"
        )

    def set_language(self, lang: str):
        self._lang.set_language(lang)

    def set_remap_port_enabled(self, enabled: bool):
        """Habilita/desabilita a opção 'Trocar placa desta porta' no botão de placa."""
        self._board_btn.set_remap_enabled(enabled)

    @property
    def current_board(self) -> dict:
        return self._board_btn.current_board

    @property
    def current_language(self) -> str:
        return self._lang._current
