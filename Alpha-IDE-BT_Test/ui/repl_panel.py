"""
ui/repl_panel.py — Shell Python interativo (REPL) embutido.
Inspirado no Thonny Shell.
"""

import sys
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTextEdit
)
from PyQt6.QtCore import Qt, QProcess, QEvent, QTimer
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QColor

from core.theme import BG_BOTTOM, ACCENT, FONT_MONO, TERM_MUTED, TERM_INFO, TERM_WARN


class ReplPanel(QWidget):
    """
    Shell Python interativo — como o Thonny Shell.
    Usa QProcess para rodar python -i em background.
    Campo de input com histórico (setas ↑↓).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._history: list[str] = []
        self._hist_idx: int = 0
        self._multiline_buffer: list[str] = []
        self._proc: QProcess | None = None
        self._build()
        self._start_python()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._output = QTextEdit()
        self._output.setReadOnly(True)
        self._output.setStyleSheet(
            f"QTextEdit {{ background: {BG_BOTTOM}; color: {TERM_MUTED};"
            f" border: none; padding: 6px 12px; font-family: {FONT_MONO};"
            f" font-size: 11px; }}"
        )
        self._output.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        root.addWidget(self._output, 1)

        input_bar = QWidget()
        input_bar.setFixedHeight(28)
        input_bar.setStyleSheet("background: #0a0a0a; border-top: 1px solid #1e1e1e;")
        il = QHBoxLayout(input_bar)
        il.setContentsMargins(8, 3, 8, 3)
        il.setSpacing(6)

        self._prompt_lbl = QLabel(">>>")
        self._prompt_lbl.setStyleSheet(
            f"color: {ACCENT}; font-family: {FONT_MONO}; font-size: 11px;"
        )
        self._prompt_lbl.setFixedWidth(28)

        self._input = QLineEdit()
        self._input.setStyleSheet(
            f"background: transparent; border: none; color: #ddd;"
            f" font-family: {FONT_MONO}; font-size: 11px;"
        )
        self._input.returnPressed.connect(self._send_input)
        self._input.installEventFilter(self)

        il.addWidget(self._prompt_lbl)
        il.addWidget(self._input)
        root.addWidget(input_bar)

    def _start_python(self):
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.readyRead.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.start(sys.executable, ["-i", "-u", "-q"])
        self._write_output("Python Shell — digite código Python abaixo\n", TERM_MUTED)
        self._write_output("Ctrl+C interrompe  |  Ctrl+L limpa\n", TERM_MUTED)

    def _send_input(self):
        text = self._input.text()
        self._input.clear()
        if not text.strip() and not self._multiline_buffer:
            return

        if text and (not self._history or self._history[0] != text):
            self._history.insert(0, text)
            if len(self._history) > 100:
                self._history.pop()
        self._hist_idx = 0

        prompt = "..." if self._multiline_buffer else ">>>"
        self._write_output(f"{prompt} {text}\n", ACCENT)

        stripped = text.rstrip()
        if stripped.endswith(":") or (self._multiline_buffer and stripped != ""):
            self._multiline_buffer.append(text)
            self._prompt_lbl.setText("...")
        elif stripped == "" and self._multiline_buffer:
            full = "\n".join(self._multiline_buffer) + "\n\n"
            self._multiline_buffer.clear()
            self._prompt_lbl.setText(">>>")
            self._send_to_proc(full)
        else:
            self._send_to_proc(text + "\n")

    def _send_to_proc(self, text: str):
        if self._proc and self._proc.state() == QProcess.ProcessState.Running:
            self._proc.write(text.encode("utf-8"))

    def _on_output(self):
        data = self._proc.readAll().data().decode("utf-8", errors="replace")
        for line in data.split("\n"):
            clean = line.rstrip("\r")
            if clean in (">>>", "...", ">>> ", "... "):
                continue
            if clean:
                self._write_output(clean + "\n", TERM_INFO)

    def _on_finished(self):
        self._write_output("\n[Python encerrado — reiniciando...]\n", TERM_WARN)
        QTimer.singleShot(1000, self._start_python)

    def _write_output(self, text: str, color: str):
        cur = self._output.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cur.insertText(text, fmt)
        self._output.setTextCursor(cur)
        self._output.ensureCursorVisible()

    def eventFilter(self, obj, event):
        if obj is self._input and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Up and self._history:
                self._hist_idx = min(self._hist_idx + 1, len(self._history))
                self._input.setText(self._history[self._hist_idx - 1])
                return True
            if key == Qt.Key.Key_Down:
                self._hist_idx = max(self._hist_idx - 1, 0)
                self._input.setText(
                    self._history[self._hist_idx - 1] if self._hist_idx > 0 else ""
                )
                return True
            if key == Qt.Key.Key_C and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self._send_to_proc("\x03")
                return True
            if key == Qt.Key.Key_L and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self._output.clear()
                return True
        return super().eventFilter(obj, event)

    def run_code(self, code: str):
        """Executa código enviado pelo editor."""
        label = (f"# {code[:60]}...\n" if len(code) > 60 else f"# {code}\n")
        self._write_output(label, TERM_MUTED)
        self._send_to_proc(code + "\n")

    def restart(self):
        if self._proc:
            self._proc.kill()
        self._multiline_buffer.clear()
        self._prompt_lbl.setText(">>>")

    def focus_input(self):
        self._input.setFocus()
