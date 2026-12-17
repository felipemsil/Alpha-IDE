"""
ui/sidebar.py — Barra lateral esquerda.
  • Sketchbook (lista de projetos salvos)
  • Botão "Abrir Terminal" (PowerShell/CMD no Windows, bash no Linux/Mac)
"""

import sys
import subprocess
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QHBoxLayout,
    QPushButton, QSizePolicy, QStackedWidget
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize
from core.icons import icon_terminal

from core.theme import (
    BG_SIDEBAR, BG_SIDEBAR_HDR, TEXT_MUTED,
    BORDER_MID, ACCENT, FONT_MONO
)


# ── Item de arquivo ───────────────────────────────────────────────────────────
class FileItem(QWidget):
    clicked        = pyqtSignal(str)
    rename_clicked = pyqtSignal(str)
    close_clicked  = pyqtSignal(str)

    def __init__(self, name: str, active: bool = False, parent=None):
        super().__init__(parent)
        self.name    = name
        self._active = active
        self.setFixedHeight(26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 6, 0)
        layout.setSpacing(4)

        self._label = QLabel(name)
        self._label.setStyleSheet(
            f"font-size: 12px; font-family: {FONT_MONO}; "
            f"color: {'#fff' if active else '#888'};"
        )
        self._label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        self._btn_rename = self._make_action_btn("✎", "Renomear")
        self._btn_close  = self._make_action_btn("✕", "Fechar")
        self._btn_rename.clicked.connect(lambda: self.rename_clicked.emit(self.name))
        self._btn_close.clicked.connect(lambda: self.close_clicked.emit(self.name))

        layout.addWidget(self._label)
        layout.addWidget(self._btn_rename)
        layout.addWidget(self._btn_close)
        self._btn_rename.hide()
        self._btn_close.hide()
        self._refresh_style()

    def _make_action_btn(self, text: str, tip: str) -> QPushButton:
        btn = QPushButton(text, self)
        btn.setFixedSize(18, 18)
        btn.setToolTip(tip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton { background: transparent; border: none;"
            " color: #555; font-size: 11px; padding: 0; border-radius: 3px; }"
            "QPushButton:hover { background: #333; color: #ccc; }"
        )
        return btn

    def set_active(self, active: bool):
        self._active = active
        self._refresh_style()
        self._label.setStyleSheet(
            f"font-size: 12px; font-family: {FONT_MONO}; "
            f"color: {'#fff' if active else '#888'};"
        )

    def _refresh_style(self):
        if self._active:
            self.setStyleSheet(
                f"background: #222222; border-left: 2px solid {ACCENT};"
            )
        else:
            self.setStyleSheet(
                f"background: {BG_SIDEBAR}; border-left: 2px solid transparent;"
            )

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.name)

    def enterEvent(self, e):
        if not self._active:
            self.setStyleSheet("background: #1e1e1e; border-left: 2px solid transparent;")
        self._label.setStyleSheet(
            f"font-size: 12px; font-family: {FONT_MONO}; color: #ccc;"
        )
        self._btn_rename.show()
        self._btn_close.show()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._refresh_style()
        self._label.setStyleSheet(
            f"font-size: 12px; font-family: {FONT_MONO}; "
            f"color: {'#fff' if self._active else '#888'};"
        )
        self._btn_rename.hide()
        self._btn_close.hide()
        super().leaveEvent(e)


# ── Título de seção ───────────────────────────────────────────────────────────
def _section_title(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setFixedHeight(24)
    lbl.setStyleSheet(
        f"background: {BG_SIDEBAR_HDR}; color: {TEXT_MUTED}; "
        f"font-size: 10px; letter-spacing: 0.07em; padding: 0 10px; "
        f"border-bottom: 1px solid {BORDER_MID};"
    )
    return lbl


# ── Botão de terminal externo ─────────────────────────────────────────────────
class _TerminalButton(QWidget):
    """
    Abre o terminal nativo do sistema na pasta do projeto:
      Windows: PowerShell (fallback: CMD)
      Linux:   bash
      macOS:   Terminal.app
    """
    def __init__(self, project_dir_fn, parent=None):
        """project_dir_fn: callable que retorna Path do projeto atual"""
        super().__init__(parent)
        self._get_dir = project_dir_fn
        self.setFixedHeight(50)
        self.setStyleSheet(f"background: {BG_SIDEBAR};")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(6)

        # Ícone + label
        if sys.platform == "win32":
            tip = "Abrir PowerShell na pasta do projeto"
            label_txt = "PowerShell"
        elif sys.platform == "darwin":
            tip = "Abrir Terminal na pasta do projeto"
            label_txt = "Terminal"
        else:
            tip = "Abrir Bash na pasta do projeto"
            label_txt = "bash"

        btn = QPushButton(f"Abrir {label_txt}", self)
        btn.setIcon(icon_terminal())
        btn.setIconSize(QSize(18, 18))
        btn.setMinimumHeight(32)
        btn.setToolTip(tip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            f"QPushButton {{"
            f"  background: #1e1e1e; border: 1px solid #2a2a2a;"
            f"  color: #bbb; font-size: 12px; border-radius: 4px;"
            f"  padding: 4px 10px; text-align: left;"
            f"  font-family: {FONT_MONO};"
            f"}}"
            f"QPushButton:hover {{ background: #252525; color: #ccc;"
            f"  border-color: {ACCENT}; }}"
            f"QPushButton:pressed {{ background: #181818; }}"
        )
        btn.clicked.connect(self._open_terminal)
        lay.addWidget(btn)

    def _open_terminal(self):
        cwd = str(self._get_dir())
        try:
            if sys.platform == "win32":
                # Tenta PowerShell primeiro, fallback para CMD
                try:
                    subprocess.Popen(
                        ["powershell.exe", "-NoExit"], cwd=cwd,
                        creationflags=subprocess.CREATE_NEW_CONSOLE
                    )
                except FileNotFoundError:
                    subprocess.Popen(
                        ["cmd.exe", "/K"], cwd=cwd,
                        creationflags=subprocess.CREATE_NEW_CONSOLE
                    )
            elif sys.platform == "darwin":
                subprocess.Popen(
                    ["open", "-a", "Terminal", cwd]
                )
            else:
                # Linux — tenta terminais comuns
                for term in ["x-terminal-emulator", "gnome-terminal",
                             "xterm", "konsole", "xfce4-terminal"]:
                    try:
                        subprocess.Popen([term, "--working-directory", cwd])
                        break
                    except FileNotFoundError:
                        continue
        except Exception as e:
            print(f"[sidebar] Erro ao abrir terminal: {e}")


# ── Sidebar ───────────────────────────────────────────────────────────────────
class Sidebar(QWidget):
    file_clicked   = pyqtSignal(str)
    file_rename    = pyqtSignal(str)
    file_close     = pyqtSignal(str)

    _TAB_BTN_SS = (
        "QPushButton{background:transparent;border:none;"
        "border-radius:0;"
        "border-bottom:2px solid transparent;"
        "color:#999;font-size:11px;"
        "padding:6px 10px;}"
        "QPushButton:checked{color:#eee;border-bottom:2px solid #b74444;}"
        "QPushButton:hover{color:#fff;background:#222;}"
    )

    def __init__(self, parent=None, project_dir_fn=None):
        super().__init__(parent)
        self.setObjectName("projectSidebar")
        self.setMinimumWidth(240)
        self.setMaximumWidth(440)
        self.setStyleSheet(
            f"QWidget#projectSidebar {{ background: {BG_SIDEBAR}; border-right: 1px solid {BORDER_MID}; }}"
        )

        if project_dir_fn is None:
            from core.paths import projects_root
            project_dir_fn = projects_root
        self._get_dir = project_dir_fn

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Tab toggle header ─────────────────────────────────────────────────
        tab_bar = QWidget(self)
        tab_bar.setFixedHeight(36)
        tab_bar.setStyleSheet(
            f"background:{BG_SIDEBAR_HDR};border-bottom:1px solid {BORDER_MID};"
        )
        tbl = QHBoxLayout(tab_bar)
        tbl.setContentsMargins(0, 0, 0, 0)
        tbl.setSpacing(0)

        self._btn_sketch = QPushButton("SKETCHBOOK", tab_bar)
        self._btn_sketch.setCheckable(True)
        self._btn_sketch.setChecked(True)
        self._btn_sketch.setStyleSheet(self._TAB_BTN_SS)
        self._btn_sketch.clicked.connect(self._switch_to_sketchbook)

        self._btn_device = QPushButton("DISPOSITIVO", tab_bar)
        self._btn_device.setCheckable(True)
        self._btn_device.setChecked(False)
        self._btn_device.setStyleSheet(self._TAB_BTN_SS)
        self._btn_device.clicked.connect(self._switch_to_device)
        self._btn_device.hide()   # oculto até que MicroPython seja detectado

        tbl.addWidget(self._btn_sketch)
        tbl.addWidget(self._btn_device)
        tbl.addStretch(1)
        root.addWidget(tab_bar)

        # ── Conteúdo em pilha ─────────────────────────────────────────────────
        self._stack = QStackedWidget(self)

        from ui.sketchbook_panel import SketchbookPanel
        self._sketchbook = SketchbookPanel(self._get_dir(), self)
        self._stack.addWidget(self._sketchbook)   # índice 0

        from ui.device_file_manager import DeviceFileManager
        self._device_mgr = DeviceFileManager(self)
        self._stack.addWidget(self._device_mgr)   # índice 1

        root.addWidget(self._stack, 1)

        # ── Terminal externo (parte inferior da sidebar) ───────────────────────
        sep = QWidget(self)
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {BORDER_MID};")
        root.addWidget(sep)

        root.addWidget(_TerminalButton(self._get_dir, self))

    # ── Navegação entre abas ──────────────────────────────────────────────────

    def _switch_to_sketchbook(self):
        self._stack.setCurrentIndex(0)
        self._btn_sketch.setChecked(True)
        self._btn_device.setChecked(False)

    def _switch_to_device(self):
        self._stack.setCurrentIndex(1)
        self._btn_sketch.setChecked(False)
        self._btn_device.setChecked(True)
        self._device_mgr.refresh_local()

    # ── API pública ───────────────────────────────────────────────────────────

    def show_device_tab(self, visible: bool):
        """Mostra ou oculta o botão/aba Dispositivo conforme Task 55."""
        self._btn_device.setVisible(visible)
        if not visible and self._stack.currentIndex() == 1:
            self._switch_to_sketchbook()

    def set_device_port(self, port: str):
        self._device_mgr.set_port(port)

    def set_device_local_dir(self, path: Path):
        self._device_mgr.set_local_dir(path)

    def set_files(self, names: list, active: str):
        """Mantido para compatibilidade — sem efeito visual."""
        pass

    def set_active(self, name: str):
        """Mantido para compatibilidade — sem efeito visual."""
        pass
