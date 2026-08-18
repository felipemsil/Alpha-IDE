"""
ui/welcome_screen.py — Tela inicial da IDE.
Exibida no lugar do editor quando nenhum projeto está aberto.
"""

from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
)
from PyQt6.QtCore import Qt, pyqtSignal

from core.theme import ACCENT, BG_APP, TEXT_MAIN


class WelcomeScreen(QWidget):
    new_project = pyqtSignal()
    open_file   = pyqtSignal()
    open_recent = pyqtSignal(str)   # caminho absoluto

    def __init__(self, parent=None):
        super().__init__(parent)
        self._recent_btns: list[QPushButton] = []
        self._build()

    def _build(self):
        self.setStyleSheet(f"background: {BG_APP};")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        center = QWidget()
        center.setFixedWidth(440)
        cl = QVBoxLayout(center)
        cl.setSpacing(0)
        cl.setContentsMargins(0, 0, 0, 0)

        # Título
        title = QLabel("GPIO IDE")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"color: {ACCENT}; font-size: 34px; font-weight: bold; padding-bottom: 6px;"
        )
        subtitle = QLabel("Orange Pi  ·  ESP32  ·  Pico  ·  Arduino  ·  PIC18")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet(
            "color: #3a3a3a; font-size: 12px; padding-bottom: 44px;"
        )
        cl.addWidget(title)
        cl.addWidget(subtitle)

        # Botões principais
        btn_new = QPushButton("＋  Novo Projeto")
        btn_new.setFixedHeight(46)
        btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_new.setStyleSheet(
            f"QPushButton {{"
            f"  background: {ACCENT}; color: #fff; border: none;"
            f"  border-radius: 6px; font-size: 14px; font-weight: bold;"
            f"}}"
            f"QPushButton:hover {{ background: #ff8c1a; }}"
            f"QPushButton:pressed {{ background: #c05808; }}"
        )
        btn_new.clicked.connect(self.new_project)

        btn_open = QPushButton("📂  Abrir Projeto...")
        btn_open.setFixedHeight(42)
        btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open.setStyleSheet(
            "QPushButton {"
            "  background: #1e1e1e; color: #aaa; border: 1px solid #333;"
            "  border-radius: 6px; font-size: 13px;"
            "}"
            "QPushButton:hover { background: #252525; color: #ddd; border-color: #555; }"
            "QPushButton:pressed { background: #181818; }"
        )
        btn_open.clicked.connect(self.open_file)

        cl.addWidget(btn_new)
        cl.addSpacing(10)
        cl.addWidget(btn_open)
        cl.addSpacing(40)

        # Recentes
        self._recent_title = QLabel("PROJETOS RECENTES")
        self._recent_title.setStyleSheet(
            "color: #333; font-size: 10px; letter-spacing: 0.1em; padding-bottom: 8px;"
        )
        self._recent_title.hide()
        cl.addWidget(self._recent_title)

        self._recent_container = QWidget()
        self._recent_lay = QVBoxLayout(self._recent_container)
        self._recent_lay.setContentsMargins(0, 0, 0, 0)
        self._recent_lay.setSpacing(2)
        cl.addWidget(self._recent_container)

        root.addWidget(center, 0, Qt.AlignmentFlag.AlignCenter)

    def update_recents(self, recents: list[str]):
        for btn in self._recent_btns:
            self._recent_lay.removeWidget(btn)
            btn.hide()
            btn.deleteLater()
        self._recent_btns.clear()

        visible = [p for p in recents if Path(p).exists()][:8]
        self._recent_title.setVisible(bool(visible))

        for path in visible:
            p = Path(path)
            btn = QPushButton(f"  {p.name}  —  {str(p.parent)}")
            btn.setFixedHeight(28)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton {"
                "  background: transparent; color: #555; border: none;"
                "  font-size: 11px; text-align: left; padding: 0 4px;"
                "  font-family: 'Consolas','Courier New',monospace;"
                "}"
                f"QPushButton:hover {{ color: {ACCENT}; background: #111; }}"
            )
            btn.clicked.connect(lambda _, p=path: self.open_recent.emit(p))
            self._recent_lay.addWidget(btn)
            self._recent_btns.append(btn)
