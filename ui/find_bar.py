"""
ui/find_bar.py — Barra de busca/substituição inline.
Fica entre o editor e o bottom_panel, oculta por padrão.
"""

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLineEdit, QPushButton, QLabel
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut


_QSS = """
QWidget#FindBar {
    background: #1e1e1e;
    border-top: 1px solid #2a2a2a;
    border-bottom: 1px solid #1a1a1a;
}
QLabel {
    color: #888;
    font-size: 11px;
    background: transparent;
}
QLineEdit {
    background: #2a2a2a;
    color: #cccccc;
    border: 1px solid #3a3a3a;
    border-radius: 3px;
    padding: 3px 6px;
    font-size: 12px;
}
QLineEdit:focus {
    border: 1px solid #e8720c;
}
QPushButton {
    background: transparent;
    color: #888;
    border: 1px solid #3a3a3a;
    border-radius: 3px;
    padding: 2px 8px;
    font-size: 11px;
    min-width: 22px;
}
QPushButton:hover {
    background: #2a2a2a;
    color: #ccc;
}
QPushButton#BtnClose {
    border: none;
    color: #666;
    font-size: 12px;
    min-width: 18px;
}
QPushButton#BtnClose:hover {
    color: #ccc;
    background: #2a2a2a;
}
"""


class FindBar(QWidget):
    find_next   = pyqtSignal(str, bool)   # (text, forward)
    replace_one = pyqtSignal(str, str)    # (find_text, replace_text)
    replace_all = pyqtSignal(str, str)    # (find_text, replace_text)
    closed      = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FindBar")
        self.setFixedHeight(40)
        self.setStyleSheet(_QSS)
        self.hide()
        self._build_ui()

        esc = QShortcut(QKeySequence("Escape"), self)
        esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.activated.connect(self.close_bar)

    def _build_ui(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(6)

        self._find_input = QLineEdit()
        self._find_input.setPlaceholderText("Localizar...")
        self._find_input.setFixedWidth(180)
        self._find_input.returnPressed.connect(self._on_next)
        self._find_input.textChanged.connect(self._on_text_changed)

        self._replace_input = QLineEdit()
        self._replace_input.setPlaceholderText("Substituir por...")
        self._replace_input.setFixedWidth(160)

        btn_prev    = QPushButton("←")
        btn_next    = QPushButton("→")
        btn_replace = QPushButton("Substituir")
        btn_all     = QPushButton("Tudo")
        btn_close   = QPushButton("✕")
        btn_close.setObjectName("BtnClose")

        self._info = QLabel("")
        self._info.setFixedWidth(90)

        btn_prev.clicked.connect(self._on_prev)
        btn_next.clicked.connect(self._on_next)
        btn_replace.clicked.connect(self._on_replace)
        btn_all.clicked.connect(self._on_replace_all)
        btn_close.clicked.connect(self.close_bar)

        lay.addWidget(QLabel("Buscar:"))
        lay.addWidget(self._find_input)
        lay.addWidget(btn_prev)
        lay.addWidget(btn_next)
        lay.addWidget(self._info)
        lay.addSpacing(8)
        lay.addWidget(QLabel("Substituir:"))
        lay.addWidget(self._replace_input)
        lay.addWidget(btn_replace)
        lay.addWidget(btn_all)
        lay.addStretch(1)
        lay.addWidget(btn_close)

    # ── API pública ───────────────────────────────────────────────────────────
    def open_bar(self):
        self.show()
        self._find_input.setFocus()
        self._find_input.selectAll()

    def close_bar(self):
        self.hide()
        self.closed.emit()

    def set_match_info(self, text: str):
        self._info.setText(text)
        style = "color: #c04040;" if "Não" in text else "color: #666;"
        self._info.setStyleSheet(style + " font-size: 10px; background: transparent;")

    # ── Slots internos ────────────────────────────────────────────────────────
    def _on_text_changed(self, text: str):
        if text:
            self.find_next.emit(text, True)
        else:
            self.set_match_info("")
            self.find_next.emit("", True)

    def _on_next(self):
        t = self._find_input.text()
        if t:
            self.find_next.emit(t, True)

    def _on_prev(self):
        t = self._find_input.text()
        if t:
            self.find_next.emit(t, False)

    def _on_replace(self):
        self.replace_one.emit(
            self._find_input.text(), self._replace_input.text()
        )

    def _on_replace_all(self):
        self.replace_all.emit(
            self._find_input.text(), self._replace_input.text()
        )
