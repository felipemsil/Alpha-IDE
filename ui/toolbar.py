"""
ui/toolbar.py — Barra de ferramentas com ícones SVG customizados.
"""

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel, QFrame
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, pyqtSignal, QSize

from core.theme import BG_TOOLBAR, BORDER, TEXT_MUTED
from core.icons import (
    icon_new_file, icon_open_file, icon_save,
    icon_verify, icon_upload,
    icon_terminal, icon_settings,
    icon_ai_chat,
)


class ToolbarButton(QPushButton):
    def __init__(self, icon: QIcon, tooltip: str, parent=None):
        super().__init__(parent)
        self.setIcon(icon)
        self.setIconSize(QSize(18, 18))
        self.setFixedSize(28, 28)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QPushButton {"
            "  background: transparent;"
            "  border: none;"
            "  border-radius: 0;"
            "  padding: 0;"
            "}"
            "QPushButton:hover {"
            "  background: #2a2a2a;"
            "}"
            "QPushButton:pressed {"
            "  background: #333333;"
            "}"
            "QPushButton:disabled {"
            "  background: transparent;"
            "}"
        )


def _sep() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.VLine)
    f.setFixedSize(1, 18)
    f.setStyleSheet("color: #2d2d2d; background: #2d2d2d; margin: 0 4px;")
    return f


class Toolbar(QWidget):
    # Sinais
    new_file    = pyqtSignal()
    open_file   = pyqtSignal()
    save_file   = pyqtSignal()
    verify      = pyqtSignal()
    upload      = pyqtSignal()
    terminal    = pyqtSignal()
    settings    = pyqtSignal()
    ai_chat     = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setStyleSheet(f"background: {BG_TOOLBAR}; border-bottom: 1px solid {BORDER};")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(1)

        # Arquivo
        self._btn_new    = ToolbarButton(icon_new_file(),   "Novo projeto (Ctrl+N)")
        self._btn_open   = ToolbarButton(icon_open_file(),  "Abrir arquivo (Ctrl+O)")
        self._btn_save   = ToolbarButton(icon_save(),       "Salvar (Ctrl+S)")
        # Compilar / Upload
        self._btn_verify = ToolbarButton(icon_verify(),     "Verificar (Ctrl+R)")
        self._btn_upload = ToolbarButton(icon_upload(),     "Gravar / Executar (Ctrl+E)")
        # Ferramentas
        self._btn_term   = ToolbarButton(icon_terminal(),   "Terminal")
        self._btn_cfg    = ToolbarButton(icon_settings(),   "Configurações")
        self._btn_ai     = ToolbarButton(icon_ai_chat(), "Assistente local · Qwen (Ctrl+Alt+A)")
        self._btn_ai.setCheckable(True)
        self._btn_ai.setStyleSheet(self._btn_ai.styleSheet() +
                                  "QPushButton:checked { background:#243329; }")

        self._btn_new.clicked.connect(self.new_file)
        self._btn_open.clicked.connect(self.open_file)
        self._btn_save.clicked.connect(self.save_file)
        self._btn_verify.clicked.connect(self.verify)
        self._btn_upload.clicked.connect(self.upload)
        self._btn_term.clicked.connect(self.terminal)
        self._btn_cfg.clicked.connect(self.settings)
        self._btn_ai.clicked.connect(self.ai_chat)

        for w in [
            self._btn_new, self._btn_open, self._btn_save,
            _sep(),
            self._btn_verify, self._btn_upload,
            _sep(),
            self._btn_term, self._btn_cfg, _sep(), self._btn_ai,
        ]:
            lay.addWidget(w)

        self._activity = QLabel("Processando…")
        self._activity.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; margin-left: 6px;")
        self._activity.hide()
        lay.addStretch(1)
        lay.addWidget(self._activity)

    def set_verify_busy(self, busy: bool):
        self._btn_verify.setEnabled(not busy)
        self._activity.setVisible(busy)
