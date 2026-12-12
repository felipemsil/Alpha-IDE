"""
ui/bottom_panel.py — Painel inferior com Terminal, Erros, Saída Serial, Shell e extras.
"""

import re
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTextEdit, QPushButton, QFrame
)
from PyQt6.QtGui import QColor, QFont, QTextCursor, QTextCharFormat, QPainter
from PyQt6.QtCore import Qt, pyqtSignal

from core.theme import (
    BG_BOTTOM, BG_TOPBAR, BORDER_MID, ACCENT,
    TEXT_MUTED, TEXT_DIM, FONT_MONO,
    TERM_OK, TERM_ERR, TERM_INFO, TERM_MUTED, TERM_PROMPT, TERM_WARN
)

LEVEL_COLORS = {
    "ok":     TERM_OK,
    "err":    TERM_ERR,
    "error":  TERM_ERR,
    "info":   TERM_INFO,
    "muted":  TERM_MUTED,
    "prompt": TERM_PROMPT,
    "warn":   TERM_WARN,
}


class TerminalOutput(QTextEdit):
    error_line_clicked = pyqtSignal(str, int)  # (filename, line_number)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setStyleSheet(f"""
            QTextEdit {{
                background: {BG_BOTTOM};
                color: {TERM_MUTED};
                border: none;
                padding: 7px 13px;
                selection-background-color: #333;
            }}
        """)
        font = QFont()
        for f in ["SF Mono", "Cascadia Code", "Consolas", "Menlo", "Courier New"]:
            font.setFamily(f)
            break
        font.setPointSize(10)
        self.setFont(font)
        self.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)

        self.log("Alpha IDE — pronto", "muted")
        self.log("Ctrl+N: Novo projeto  |  Ctrl+E: Executar  |  Ctrl+R: Verificar", "info")
        self.log("Templates: menu Debug  |  Gerenciadores: menu Ferramentas  |  Versões: menu Git", "muted")

    def log(self, message: str, level: str = "muted"):
        color = LEVEL_COLORS.get(level, TERM_MUTED)
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.insertText(message + "\n", fmt)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
        doc = self.document()
        if doc.blockCount() > 2000:
            trim = QTextCursor(doc.begin())
            trim.select(QTextCursor.SelectionType.BlockUnderCursor)
            trim.removeSelectedText()
            trim.deleteChar()

    def clear_output(self):
        self.clear()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            anchor = self.anchorAt(event.pos())
            if anchor.startswith("err:"):
                tail = anchor[4:]
                parts = tail.rsplit(":", 1)
                if len(parts) == 2:
                    try:
                        self.error_line_clicked.emit(parts[0], int(parts[1]))
                        return
                    except ValueError:
                        pass
        super().mousePressEvent(event)

    def log_error_parsed(self, message: str):
        """Loga erro e insere link clicável se contiver número de linha."""
        _PATTERNS = [
            re.compile(r'File "([^"]+)", line (\d+)'),
            re.compile(r'([^\s:]+\.[ch](?:pp)?):(\d+):\d+:'),
            re.compile(r'([^\s:]+\.py):(\d+):'),
        ]
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        err_fmt = QTextCharFormat()
        err_fmt.setForeground(QColor(TERM_ERR))
        cursor.insertText(message + "\n", err_fmt)

        for pat in _PATTERNS:
            m = pat.search(message)
            if m:
                fname, lineno = m.group(1), int(m.group(2))
                link_fmt = QTextCharFormat()
                link_fmt.setForeground(QColor("#5aaaee"))
                link_fmt.setAnchor(True)
                link_fmt.setAnchorHref(f"err:{fname}:{lineno}")
                link_fmt.setFontUnderline(True)
                cursor.insertText(
                    f"  ↳ {Path(fname).name} : linha {lineno}\n", link_fmt
                )
                break

        self.setTextCursor(cursor)
        self.ensureCursorVisible()


class _ResizeHandle(QWidget):
    """Faixa arrastável no topo do painel inferior."""
    def __init__(self, panel: "BottomPanel", parent=None):
        super().__init__(parent)
        self._panel    = panel
        self._dragging = False
        self._start_y  = 0
        self._start_h  = 0
        self.setFixedHeight(5)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setStyleSheet("background: transparent;")

    def enterEvent(self, e):
        self.setStyleSheet(f"background: {ACCENT}; opacity: 0.5;")
        super().enterEvent(e)

    def leaveEvent(self, e):
        if not self._dragging:
            self.setStyleSheet("background: transparent;")
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._start_y  = e.globalPosition().toPoint().y()
            self._start_h  = self._panel.height()

    def mouseMoveEvent(self, e):
        if self._dragging:
            delta = self._start_y - e.globalPosition().toPoint().y()
            new_h = max(80, min(600, self._start_h + delta))
            self._panel.setFixedHeight(new_h)

    def mouseReleaseEvent(self, e):
        self._dragging = False
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = self.width() // 2
        cy = self.height() // 2
        p.setBrush(QColor("#333333"))
        p.setPen(Qt.PenStyle.NoPen)
        for dx in (-8, 0, 8):
            p.drawEllipse(cx + dx - 2, cy - 2, 4, 4)
        p.end()


class BottomPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(80)
        self.setFixedHeight(200)
        self.setStyleSheet(f"background: {BG_BOTTOM}; border-top: 1px solid {BORDER_MID};")

        self._root_lay = QVBoxLayout(self)
        self._root_lay.setContentsMargins(0, 0, 0, 0)
        self._root_lay.setSpacing(0)

        self._handle = _ResizeHandle(self)
        self._root_lay.addWidget(self._handle)

        # Tab bar
        self._tab_bar = QWidget()
        self._tab_bar.setFixedHeight(24)
        self._tab_bar.setStyleSheet(
            f"background: {BG_TOPBAR}; border-bottom: 1px solid #1e1e1e;"
        )
        self._tab_lay = QHBoxLayout(self._tab_bar)
        self._tab_lay.setContentsMargins(0, 0, 0, 0)
        self._tab_lay.setSpacing(0)

        self._tabs: dict[int, QPushButton] = {}
        self._panels: list[QWidget] = []
        self._extra_tab_names: dict[str, int] = {}

        # Painéis fixos
        self._terminal = TerminalOutput()
        self._errors   = TerminalOutput()

        from ui.serial_monitor_widget import SerialMonitorWidget
        self._serial = SerialMonitorWidget()

        for idx, (label, panel) in enumerate([
            ("Terminal",     self._terminal),
            ("Erros",        self._errors),
            ("Saída Serial", self._serial),
        ]):
            btn = self._make_ptab(label, active=(idx == 0))
            btn.clicked.connect(lambda _, i=idx: self._switch(i))
            self._tabs[idx] = btn
            self._tab_lay.addWidget(btn)
            self._panels.append(panel)

        # Stretch no final da barra de abas
        self._tab_lay.addStretch(1)

        self._root_lay.addWidget(self._tab_bar)
        for i, p in enumerate(self._panels):
            p.setVisible(i == 0)
            self._root_lay.addWidget(p)

        # Shell REPL (sempre presente)
        from ui.repl_panel import ReplPanel
        self._repl = ReplPanel(self)
        self._add_panel_tab("Shell", self._repl)

        # Serial Plotter
        from ui.serial_plotter import SerialPlotter
        self._plotter = SerialPlotter()
        self._add_panel_tab("Plotter", self._plotter)
        # Linhas do monitor serial alimentam o plotter em tempo real
        self._serial.line_received.connect(self._plotter.add_data_line)

        # Debugger pdb
        from ui.debugger_panel import DebuggerPanel
        self._debugger = DebuggerPanel()
        self._add_panel_tab("Debugger", self._debugger)

        # Bluetooth (BLE) — envio de .bin ao Cardputer ADV
        from ui.bluetooth_panel import BluetoothPanel
        self._bluetooth = BluetoothPanel()
        self._add_panel_tab("Bluetooth", self._bluetooth)
        self._bluetooth.message.connect(self.log)

    # ── Gestão dinâmica de abas ───────────────────────────────────────────────

    def _add_panel_tab(self, label: str, widget: QWidget):
        """Adiciona um painel como nova aba. Insere botão antes do stretch."""
        idx = len(self._panels)
        btn = self._make_ptab(label, active=False)
        btn.clicked.connect(lambda _, i=idx: self._switch(i))
        self._tabs[idx] = btn
        # Inserir antes do último item do layout (o stretch)
        self._tab_lay.insertWidget(self._tab_lay.count() - 1, btn)
        self._panels.append(widget)
        self._extra_tab_names[label] = idx
        widget.setVisible(False)
        self._root_lay.addWidget(widget)

    def add_extra_tab(self, label: str, widget: QWidget):
        """API pública: adiciona uma aba extra ao painel inferior."""
        self._add_panel_tab(label, widget)

    def open_extra(self, label: str):
        """Muda para uma aba extra pelo nome."""
        idx = self._extra_tab_names.get(label)
        if idx is not None:
            self._switch(idx)

    def open_repl(self):
        """Abre a aba Shell e retorna o ReplPanel."""
        self.open_extra("Shell")
        return self._repl

    # ── Estilo de abas ────────────────────────────────────────────────────────

    def _make_ptab(self, text: str, active: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_ptab_style(btn, active)
        return btn

    def _apply_ptab_style(self, btn: QPushButton, active: bool):
        color  = "#bbbbbb" if active else TEXT_MUTED
        border = (
            f"border-bottom: 1.5px solid {ACCENT};" if active
            else "border-bottom: 1.5px solid transparent;"
        )
        btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 0; {border}"
            f" color: {color}; font-size: 11px; padding: 0 13px; height: 24px; }}"
            f"QPushButton:hover {{ color: #bbb; }}"
        )

    def _switch(self, idx: int):
        for i, btn in self._tabs.items():
            self._apply_ptab_style(btn, i == idx)
        for i, panel in enumerate(self._panels):
            panel.setVisible(i == idx)

    # ── API pública de logging ────────────────────────────────────────────────

    def log(self, message: str, level: str = "muted"):
        self._terminal.log(message, level)

    def log_error(self, message: str):
        self._errors.log_error_parsed(message)
        self._switch(1)

    def log_serial(self, message: str):
        self._serial.append_line(message)
        plotter_idx = self._extra_tab_names.get("Plotter")
        if plotter_idx is not None:
            plotter = self._panels[plotter_idx]
            if hasattr(plotter, "add_data_line"):
                plotter.add_data_line(message)

    def set_serial_port(self, port: str, baud: int = None):
        """Notifica o monitor serial sobre a porta da placa detectada."""
        self._serial.set_port(port, baud)

    def stop_serial(self):
        """Para o monitor serial (ex: placa desconectada)."""
        self._serial.stop_monitor()

    def serial_connected_port(self) -> str:
        """Porta aberta pelo monitor serial, ou '' se desconectado."""
        return self._serial.connected_port()
