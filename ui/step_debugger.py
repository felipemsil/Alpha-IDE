"""
ui/step_debugger.py — Debugger passo a passo via bdb em subprocesso.
Inspirado no Thonny Debugger educacional.
"""

import sys
import json

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QTextEdit, QLabel, QLineEdit
)
from PyQt6.QtCore import Qt, QProcess, pyqtSignal
from PyQt6.QtGui import QTextCursor, QTextCharFormat, QColor


class StepDebugger(QWidget):
    """
    Debugger de linha em linha usando bdb em subprocesso.

    Protocolo stdin/stdout:
      IDE → proc: "step" | "continue" | "stop"
      proc → IDE: "__STEP__<json>" | "__DONE__<rc>"
    """

    line_reached   = pyqtSignal(int)
    vars_updated   = pyqtSignal(dict)
    debug_finished = pyqtSignal(int)

    BTN_STYLE = (
        "QPushButton{background:#1e1e1e;border:1px solid #333;color:#888;"
        "border-radius:3px;padding:3px 10px;font-size:11px;}"
        "QPushButton:hover{background:#252525;color:#fff;}"
        "QPushButton:disabled{color:#333;border-color:#222;}"
    )
    BTN_ACTIVE = (
        "QPushButton{background:#1a3a1a;border:1px solid #2a6a2a;color:#6dba6d;"
        "border-radius:3px;padding:3px 10px;font-size:11px;}"
        "QPushButton:hover{background:#1e4a1e;}"
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._running = False
        self._script_path: str = ""
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        ctrl = QWidget()
        ctrl.setFixedHeight(34)
        ctrl.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(8, 5, 8, 5)
        cl.setSpacing(6)

        self._btn_start    = QPushButton("▶ Depurar")
        self._btn_step     = QPushButton("→ Próximo")
        self._btn_step_in  = QPushButton("↓ Entrar")
        self._btn_continue = QPushButton("⏩ Continuar")
        self._btn_stop     = QPushButton("■ Parar")

        for btn in [self._btn_start, self._btn_step, self._btn_step_in,
                    self._btn_continue, self._btn_stop]:
            btn.setStyleSheet(self.BTN_STYLE)
            cl.addWidget(btn)
        cl.addStretch(1)

        self._line_lbl = QLabel("Linha —")
        self._line_lbl.setStyleSheet("color:#555; font-size:10px;")
        cl.addWidget(self._line_lbl)

        self._btn_start.clicked.connect(lambda: self.start_debug())
        self._btn_step.clicked.connect(lambda: self._send_cmd("step"))
        self._btn_step_in.clicked.connect(lambda: self._send_cmd("step"))
        self._btn_continue.clicked.connect(lambda: self._send_cmd("continue"))
        self._btn_stop.clicked.connect(self.stop_debug)

        self._set_buttons_enabled(False)
        root.addWidget(ctrl)

        self._output = QTextEdit()
        self._output.setReadOnly(True)
        self._output.setStyleSheet(
            "QTextEdit{background:#0e0e0e;color:#888;border:none;"
            "padding:6px 12px;font-family:monospace;font-size:11px;}"
        )
        root.addWidget(self._output, 1)

    def start_debug(self, script_path: str | None = None):
        if script_path:
            self._script_path = script_path
        if not self._script_path:
            return
        self.stop_debug()

        safe_path = self._script_path.replace("\\", "\\\\")
        wrapper_code = (
            'import sys, json, bdb, traceback\n'
            'class _Tracer(bdb.Bdb):\n'
            '    def user_line(self, frame):\n'
            '        info = {\n'
            '            "line": frame.f_lineno,\n'
            '            "file": frame.f_code.co_filename,\n'
            '            "locals": {k: repr(v)[:60]\n'
            '                       for k, v in frame.f_locals.items()\n'
            '                       if not k.startswith("__")}\n'
            '        }\n'
            '        print("__STEP__" + json.dumps(info), flush=True)\n'
            '        cmd = sys.stdin.readline().strip()\n'
            '        if cmd == "stop":\n'
            '            self.set_quit()\n'
            '        elif cmd == "continue":\n'
            '            self.set_continue()\n'
            '_t = _Tracer()\n'
            'try:\n'
            f'    _t.run(open(r"{safe_path}").read(),'
            f' {{"__file__": r"{safe_path}"}})\n'
            'except bdb.BdbQuit:\n'
            '    pass\n'
            'except Exception:\n'
            '    traceback.print_exc()\n'
            'print("__DONE__0", flush=True)\n'
        )

        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.readyReadStandardOutput.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.start(sys.executable, ["-c", wrapper_code])
        self._running = True
        self._set_buttons_enabled(True)
        self._btn_start.setEnabled(False)
        self._log(f"Iniciando depuração: {self._script_path}", "#5aaaee")
        self._log("Clique '→ Próximo' para avançar linha a linha.", "#555")

    def _on_output(self):
        data = self._proc.readAll().data().decode("utf-8", errors="replace")
        for line in data.splitlines():
            if line.startswith("__STEP__"):
                try:
                    info = json.loads(line[8:])
                    lnum = info.get("line", 0)
                    self._line_lbl.setText(f"Linha {lnum}")
                    self.line_reached.emit(lnum)
                    local_vars = info.get("locals", {})
                    self.vars_updated.emit(local_vars)
                    self._log(f"→ Linha {lnum}", "#5aaaee")
                except Exception:
                    pass
            elif line.startswith("__DONE__"):
                pass
            elif line:
                self._log(line, "#e87060")

    def _on_finished(self, code: int):
        self._running = False
        self._set_buttons_enabled(False)
        self._btn_start.setEnabled(True)
        self._line_lbl.setText("Linha —")
        self.debug_finished.emit(code)
        self._log("Depuração concluída.", "#6dba6d")

    def _send_cmd(self, cmd: str):
        if self._proc and self._running:
            self._proc.write((cmd + "\n").encode())

    def stop_debug(self):
        if self._proc and self._running:
            self._send_cmd("stop")
        if self._proc:
            self._proc.kill()
            self._proc = None
        self._running = False
        self._set_buttons_enabled(False)
        self._btn_start.setEnabled(True)
        self._line_lbl.setText("Linha —")

    def _set_buttons_enabled(self, enabled: bool):
        for btn in [self._btn_step, self._btn_step_in,
                    self._btn_continue, self._btn_stop]:
            btn.setEnabled(enabled)

    def _log(self, text: str, color: str = "#666"):
        cur = self._output.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cur.insertText(text + "\n", fmt)
        self._output.setTextCursor(cur)
        self._output.ensureCursorVisible()
