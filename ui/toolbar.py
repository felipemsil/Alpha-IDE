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
    icon_gpio_map, icon_terminal, icon_settings,
    icon_board_select,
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
            "  border-radius: 4px;"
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
    gpio_map    = pyqtSignal()
    terminal    = pyqtSignal()
    settings    = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setStyleSheet(f"background: {BG_TOOLBAR}; border-bottom: 1px solid {BORDER};")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(1)

        # Arquivo
        self._btn_new    = ToolbarButton(icon_new_file(),   "Novo arquivo (Ctrl+N)")
        self._btn_open   = ToolbarButton(icon_open_file(),  "Abrir arquivo (Ctrl+O)")
        self._btn_save   = ToolbarButton(icon_save(),       "Salvar (Ctrl+S)")
        # Compilar / Upload
        self._btn_verify = ToolbarButton(icon_verify(),     "Verificar (Ctrl+R)")
        self._btn_upload = ToolbarButton(icon_upload(),     "Upload via SSH")
        # Ferramentas
        self._btn_gpio   = ToolbarButton(icon_gpio_map(),   "Mapa GPIO")
        self._btn_term   = ToolbarButton(icon_terminal(),   "Terminal")
        self._btn_cfg    = ToolbarButton(icon_settings(),   "Configurações")

        self._btn_new.clicked.connect(self.new_file)
        self._btn_open.clicked.connect(self.open_file)
        self._btn_save.clicked.connect(self.save_file)
        self._btn_verify.clicked.connect(self.verify)
        self._btn_upload.clicked.connect(self.upload)
        self._btn_gpio.clicked.connect(self.gpio_map)
        self._btn_term.clicked.connect(self.terminal)
        self._btn_cfg.clicked.connect(self.settings)

        for w in [
            self._btn_new, self._btn_open, self._btn_save,
            _sep(),
            self._btn_verify, self._btn_upload,
            _sep(),
            self._btn_gpio, self._btn_term, self._btn_cfg,
        ]:
            lay.addWidget(w)

        # Badge autosave
        self._badge = QLabel("autosave: aguardando")
        self._badge.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; margin-left: 6px;")
        lay.addStretch(1)
        lay.addWidget(self._badge)

    def set_verify_busy(self, busy: bool):
        self._btn_verify.setEnabled(not busy)
        self._badge.setText("verificando..." if busy else "autosave: aguardando")

    def set_autosave_badge(self, text: str, saved: bool = False):
        color = "#4a9a4a" if saved else TEXT_MUTED
        self._badge.setText(text)
        self._badge.setStyleSheet(f"color: {color}; font-size: 10px; margin-left: 6px;")

    def set_gpio_map_enabled(self, enabled: bool):
        """Habilita/desabilita o botão de mapa GPIO conforme a placa selecionada."""
        self._btn_gpio.setEnabled(enabled)
        self._btn_gpio.setToolTip(
            "Mapa GPIO — Orange Pi 4 Pro" if enabled
            else "Mapa GPIO indisponível para esta placa"
        )
        opacity = "1.0" if enabled else "0.3"
        self._btn_gpio.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none;"
            f" border-radius: 4px; padding: 0; opacity: {opacity}; }}"
            "QPushButton:hover { background: #2a2a2a; }"
            "QPushButton:disabled { background: transparent; }"
        )
