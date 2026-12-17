"""
ui/tabbar.py — Barra de abas de arquivos abertos.
Visual idêntico ao HTML: fundo #141414, aba ativa com borda laranja no topo.
"""

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel, QScrollArea
from PyQt6.QtGui import QColor, QPainter, QPen, QFont
from PyQt6.QtCore import Qt, pyqtSignal, QSize

from core.theme import BG_TABBAR, BG_EDITOR, ACCENT, TEXT_DIM, TEXT_WHITE, BORDER_MID, FONT_MONO


class TabItem(QWidget):
    clicked = pyqtSignal(str)
    closed  = pyqtSignal(str)

    def __init__(self, name: str, active: bool = False, modified: bool = False, parent=None):
        super().__init__(parent)
        self.name     = name
        self._active  = active
        self._modified = modified
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(28)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 8, 0)
        lay.setSpacing(6)

        display = name + (" ●" if modified else "")
        self._label = QLabel(display)
        font = QFont()
        for f in ["SF Mono", "Cascadia Code", "Consolas", "Menlo", "Courier New"]:
            font.setFamily(f)
            break
        font.setPointSize(10)
        self._label.setFont(font)
        self._label.setStyleSheet(f"color: {'#dddddd' if active else '#666666'}; background: transparent;")

        self._close = QPushButton(self)
        self._close.setFixedSize(14, 14)
        self._close.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close.setToolTip("Fechar aba")
        self._close.setStyleSheet(
            "QPushButton { background: transparent; border: none;"
            " color: #444; font-size: 11px; padding: 0; border-radius: 2px; }"
            "QPushButton:hover { color: #ccc; background: #333; }"
        )
        self._close.setText("✕")
        self._close.clicked.connect(lambda: self.closed.emit(self.name))
        # Impede que o clique no botão fechar propague para o widget pai
        self._close.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        lay.addWidget(self._label)
        lay.addWidget(self._close)
        self._refresh()

    def _refresh(self):
        if self._active:
            self.setStyleSheet(
                f"background: {BG_EDITOR}; "
                f"border-top: 1.5px solid {ACCENT}; "
                f"border-right: 1px solid #1e1e1e;"
            )
        else:
            self.setStyleSheet(
                f"background: {BG_TABBAR}; "
                f"border-top: 1.5px solid transparent; "
                f"border-right: 1px solid #1e1e1e;"
            )

    def set_active(self, active: bool):
        self._active = active
        self._label.setStyleSheet(
            f"color: {'#dddddd' if active else '#666666'}; background: transparent;"
        )
        self._refresh()

    def set_modified(self, modified: bool):
        self._modified = modified
        display = self.name + (" ●" if modified else "")
        self._label.setText(display)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            # Só emite clicked se não foi no botão fechar
            if not self._close.geometry().contains(e.pos()):
                self.clicked.emit(self.name)


class TabBar(QWidget):
    tab_clicked = pyqtSignal(str)
    tab_closed  = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        self.setStyleSheet(f"background: {BG_TABBAR}; border-bottom: 1px solid {BORDER_MID};")
        self._tabs: dict[str, TabItem] = {}
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._layout.addStretch(1)

    def add_tab(self, name: str, active: bool = False):
        if name in self._tabs:
            return
        tab = TabItem(name, active)
        tab.clicked.connect(self.tab_clicked.emit)
        tab.closed.connect(self.tab_closed.emit)
        self._tabs[name] = tab
        # Inserir antes do stretch
        idx = self._layout.count() - 1
        self._layout.insertWidget(idx, tab)

    def remove_tab(self, name: str):
        if name in self._tabs:
            tab = self._tabs.pop(name)
            tab.hide()
            self._layout.removeWidget(tab)
            tab.deleteLater()

    def set_active(self, name: str):
        for n, tab in self._tabs.items():
            tab.set_active(n == name)

    def set_modified(self, name: str, modified: bool):
        if name in self._tabs:
            self._tabs[name].set_modified(modified)

    def has_tab(self, name: str) -> bool:
        return name in self._tabs

    def tabs(self) -> list:
        return list(self._tabs.keys())
