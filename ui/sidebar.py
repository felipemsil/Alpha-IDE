"""
ui/sidebar.py — Barra lateral esquerda.
  • Seção "Recentes" com itens de arquivo
  • Botão "Abrir Terminal" (PowerShell/CMD no Windows, bash no Linux/Mac)
  • Sem seção de pinos GPIO (removida por solicitação)
"""

import sys
import subprocess
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QHBoxLayout,
    QPushButton, QSizePolicy, QStackedWidget
)
from PyQt6.QtGui import QPainter, QColor
from PyQt6.QtCore import Qt, pyqtSignal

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
        self.setFixedHeight(36)
        self.setStyleSheet(f"background: {BG_SIDEBAR};")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(6)

        # Ícone + label
        if sys.platform == "win32":
            icon, tip = "❯_", "Abrir PowerShell na pasta do projeto"
            label_txt = "PowerShell"
        elif sys.platform == "darwin":
            icon, tip = "❯_", "Abrir Terminal na pasta do projeto"
            label_txt = "Terminal"
        else:
            icon, tip = "❯_", "Abrir Bash na pasta do projeto"
            label_txt = "bash"

        btn = QPushButton(f"{icon}  {label_txt}", self)
        btn.setToolTip(tip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            f"QPushButton {{"
            f"  background: #1e1e1e; border: 1px solid #2a2a2a;"
            f"  color: #888; font-size: 11px; border-radius: 4px;"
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
                        ["powershell.exe", "-NoExit",
                         "-Command", f"Set-Location '{cwd}'"],
                        creationflags=subprocess.CREATE_NEW_CONSOLE
                    )
                except FileNotFoundError:
                    subprocess.Popen(
                        ["cmd.exe", "/K", f"cd /d \"{cwd}\""],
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

    def __init__(self, parent=None, project_dir_fn=None):
        super().__init__(parent)
        self.setFixedWidth(192)
        self.setStyleSheet(
            f"background: {BG_SIDEBAR}; border-right: 1px solid {BORDER_MID};"
        )
        self._file_items: dict[str, FileItem] = {}
        self._active = ""

        # Fallback se não receber project_dir_fn
        if project_dir_fn is None:
            project_dir_fn = lambda: Path.home() / "programas"
        self._get_dir = project_dir_fn

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Toggle header (Recentes / Sketchbook) ────────────────────────────
        hdr_toggle = QWidget(self)
        hdr_toggle.setFixedHeight(24)
        hdr_toggle.setStyleSheet(
            f"background: {BG_SIDEBAR_HDR}; border-bottom: 1px solid {BORDER_MID};"
        )
        hdr_lay = QHBoxLayout(hdr_toggle)
        hdr_lay.setContentsMargins(0, 0, 0, 0)
        hdr_lay.setSpacing(0)

        self._btn_recentes = QPushButton("RECENTES")
        self._btn_sketch   = QPushButton("SKETCHBOOK")
        for btn in (self._btn_recentes, self._btn_sketch):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(24)
        self._btn_recentes.clicked.connect(lambda: self._set_view(0))
        self._btn_sketch.clicked.connect(lambda: self._set_view(1))
        hdr_lay.addWidget(self._btn_recentes)
        hdr_lay.addWidget(self._btn_sketch)
        root.addWidget(hdr_toggle)

        # ── QStackedWidget: página 0=Recentes, página 1=Sketchbook ──────────
        self._stack = QStackedWidget(self)

        # Página 0 — Recentes
        page0 = QWidget()
        p0_lay = QVBoxLayout(page0)
        p0_lay.setContentsMargins(0, 0, 0, 0)
        p0_lay.setSpacing(0)

        self._file_container = QWidget(page0)
        self._file_container.setStyleSheet(f"background: {BG_SIDEBAR};")
        self._file_list = QVBoxLayout(self._file_container)
        self._file_list.setContentsMargins(0, 0, 0, 0)
        self._file_list.setSpacing(0)
        p0_lay.addWidget(self._file_container)

        self._empty_label = QLabel("Nenhum arquivo aberto")
        self._empty_label.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 10px; "
            f"padding: 8px 14px; font-family: sans-serif;"
        )
        self._empty_label.setWordWrap(True)
        p0_lay.addWidget(self._empty_label)
        p0_lay.addStretch(1)

        self._stack.addWidget(page0)

        # Página 1 — Sketchbook
        from ui.sketchbook_panel import SketchbookPanel
        self._sketchbook = SketchbookPanel(self._get_dir(), self)
        self._stack.addWidget(self._sketchbook)

        root.addWidget(self._stack, 1)
        self._set_view(0)

        # ── Terminal externo (parte inferior da sidebar) ───────────────────────
        sep = QWidget(self)
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {BORDER_MID};")
        root.addWidget(sep)

        root.addWidget(_section_title("Terminal"))
        root.addWidget(_TerminalButton(self._get_dir, self))

        # Padding inferior
        pad = QWidget(self)
        pad.setFixedHeight(6)
        root.addWidget(pad)

    def _set_view(self, idx: int):
        self._stack.setCurrentIndex(idx)
        _base = (
            "QPushButton {{ background: transparent; border: none; "
            "font-size: 10px; letter-spacing: 0.07em; padding: 0 8px; "
            "color: {color}; border-bottom: {border}; }}"
        )
        self._btn_recentes.setStyleSheet(
            _base.format(
                color="#ddd" if idx == 0 else TEXT_MUTED,
                border=f"1.5px solid {ACCENT}" if idx == 0 else "1.5px solid transparent",
            )
        )
        self._btn_sketch.setStyleSheet(
            _base.format(
                color="#ddd" if idx == 1 else TEXT_MUTED,
                border=f"1.5px solid {ACCENT}" if idx == 1 else "1.5px solid transparent",
            )
        )

    def set_files(self, names: list, active: str):
        for item in self._file_items.values():
            self._file_list.removeWidget(item)
            item.deleteLater()
        self._file_items.clear()
        self._active = active
        self._empty_label.setVisible(len(names) == 0)
        for name in names:
            item = FileItem(name, active=(name == active),
                            parent=self._file_container)
            item.clicked.connect(self.file_clicked.emit)
            item.rename_clicked.connect(self.file_rename.emit)
            item.close_clicked.connect(self.file_close.emit)
            self._file_items[name] = item
            self._file_list.addWidget(item)

    def set_active(self, name: str):
        for n, item in self._file_items.items():
            item.set_active(n == name)
        self._active = name
