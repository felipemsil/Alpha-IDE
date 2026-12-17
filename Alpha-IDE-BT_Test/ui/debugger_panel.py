"""
ui/debugger_panel.py — Painel de depuração Python via pdb em subprocesso.
"""

import re
import sys
import subprocess

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLineEdit, QTreeWidget, QTreeWidgetItem, QListWidget,
    QListWidgetItem, QSplitter,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, QObject
from PyQt6.QtGui import QColor


class _PdbReaderThread(QThread):
    line_ready   = pyqtSignal(str)
    step_reached = pyqtSignal(int)   # linha atual (1-based)

    _LINE_RE = re.compile(r'> [^\(]+\((\d+)\)')

    def __init__(self, proc):
        super().__init__()
        self._proc = proc

    def run(self):
        for line in iter(self._proc.stdout.readline, ""):
            self.line_ready.emit(line.rstrip())
            m = self._LINE_RE.search(line)
            if m:
                self.step_reached.emit(int(m.group(1)))


class DebuggerPanel(QWidget):
    """
    Painel de depuração com botões de controle, variáveis e stack trace.
    """

    step_reached = pyqtSignal(int)

    CMD_CONTINUE = "c\n"
    CMD_NEXT     = "n\n"
    CMD_STEP     = "s\n"
    CMD_RETURN   = "r\n"
    CMD_QUIT     = "q\n"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc:   subprocess.Popen | None = None
        self._reader: _PdbReaderThread | None = None
        self._current_script: str = ""
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra de botões
        btn_bar = QWidget()
        btn_bar.setFixedHeight(32)
        btn_bar.setStyleSheet("background:#111;border-bottom:1px solid #2a2a2a;")
        bl = QHBoxLayout(btn_bar)
        bl.setContentsMargins(6, 4, 6, 4)
        bl.setSpacing(4)

        defs = [
            ("▶", "Iniciar",   self._btn_start),
            ("→", "Próximo",   lambda: self._send(self.CMD_NEXT)),
            ("↓", "Entrar",    lambda: self._send(self.CMD_STEP)),
            ("↑", "Sair",      lambda: self._send(self.CMD_RETURN)),
            ("⏩", "Continuar", lambda: self._send(self.CMD_CONTINUE)),
            ("■", "Parar",     self.stop_debug),
        ]
        self._btns: dict[str, QPushButton] = {}
        for icon, tip, slot in defs:
            btn = QPushButton(icon)
            btn.setFixedSize(26, 24)
            btn.setToolTip(tip)
            btn.setStyleSheet(
                "QPushButton{background:#222;border:none;color:#aaa;"
                "border-radius:3px;font-size:12px;}"
                "QPushButton:hover{background:#333;color:#fff;}"
            )
            btn.clicked.connect(slot)
            bl.addWidget(btn)
            self._btns[tip] = btn
        bl.addStretch(1)

        self._expr = QLineEdit()
        self._expr.setPlaceholderText("Avaliar expressão...")
        self._expr.setFixedWidth(180)
        self._expr.setStyleSheet(
            "background:#1e1e1e;color:#ddd;border:1px solid #333;"
            "border-radius:3px;padding:2px 6px;font-size:11px;"
        )
        self._expr.returnPressed.connect(self._eval_expr)
        bl.addWidget(self._expr)
        root.addWidget(btn_bar)

        # Splitter: variáveis | stack
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("QSplitter::handle{background:#1a1a1a;width:1px;}")

        self._vars = QTreeWidget()
        self._vars.setHeaderLabels(["Variável", "Tipo", "Valor"])
        self._vars.setColumnWidth(0, 100)
        self._vars.setColumnWidth(1, 60)
        self._vars.setStyleSheet(
            "QTreeWidget{background:#1a1a1a;border:none;color:#aaa;"
            "font-size:11px;font-family:monospace;}"
            "QTreeWidget::item:selected{background:#264f78;}"
        )
        self._vars.header().setStyleSheet(
            "QHeaderView::section{background:#141414;color:#666;border:none;"
            "padding:3px 6px;font-size:10px;}"
        )

        self._stack = QListWidget()
        self._stack.setStyleSheet(
            "QListWidget{background:#1a1a1a;border:none;color:#888;"
            "font-size:10px;font-family:monospace;}"
            "QListWidget::item:selected{background:#264f78;}"
        )

        splitter.addWidget(self._vars)
        splitter.addWidget(self._stack)
        splitter.setSizes([280, 200])
        root.addWidget(splitter, 1)

    def start_debug(self, script_path: str):
        self._current_script = script_path
        self.stop_debug()
        cmd = [sys.executable, "-m", "pdb", script_path]
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
            creationflags=flags,
        )
        self._reader = _PdbReaderThread(self._proc)
        self._reader.step_reached.connect(self._on_step)
        self._reader.line_ready.connect(self._on_pdb_line)
        self._reader.start()

    def _btn_start(self):
        if self._current_script:
            self.start_debug(self._current_script)

    def _on_step(self, line: int):
        self.step_reached.emit(line)
        self._send("p locals()\n")

    def _on_pdb_line(self, line: str):
        # Parseia output "locals()" para popular variáveis
        if line.startswith("{") and line.endswith("}"):
            try:
                import ast
                data = ast.literal_eval(line)
                self._vars.clear()
                for k, v in data.items():
                    item = QTreeWidgetItem([str(k), type(v).__name__, repr(v)[:80]])
                    self._vars.addTopLevelItem(item)
            except Exception:
                pass
        elif line.startswith(">") and ".py(" in line:
            # Frame do stack trace
            if self._stack.count() > 20:
                self._stack.takeItem(0)
            self._stack.addItem(QListWidgetItem(line))

    def _send(self, cmd: str):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.stdin.write(cmd)
                self._proc.stdin.flush()
            except Exception:
                pass

    def _eval_expr(self):
        expr = self._expr.text().strip()
        if expr:
            self._send(f"p {expr}\n")
            self._expr.clear()

    def stop_debug(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._send(self.CMD_QUIT)
                self._proc.wait(timeout=2)
            except Exception:
                self._proc.kill()
        if self._reader and self._reader.isRunning():
            self._reader.quit()
            self._reader.wait(1000)
        self._proc = None
        self._reader = None
        self._vars.clear()
        self._stack.clear()
