"""Consulta assíncrona do repositório local, sem alterar índice ou arquivos."""
from pathlib import Path
import shutil

from PyQt6.QtCore import QProcess, QProcessEnvironment, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget,
    QPlainTextEdit, QFileDialog,
)


class GitDialog(QDialog):
    refreshed = pyqtSignal()
    MAX_OUTPUT = 1_000_000

    def __init__(self, directory: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Git · Controle de versões")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(880, 620)
        self._directory = Path(directory)
        self._queue = []
        self._step = ""
        self._output = bytearray()
        self._truncated = False
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        title = QLabel("Controle de versões")
        title.setStyleSheet("font-size:18px;color:#eee;font-weight:600;")
        root.addWidget(title)
        row = QHBoxLayout()
        self._path = QLabel(str(self._directory))
        self._path.setWordWrap(True)
        self._path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._path.setStyleSheet("color:#aaa;padding:6px 0;")
        row.addWidget(self._path, 1)
        self._choose = QPushButton("Outra pasta…")
        self._choose.clicked.connect(self._choose_directory)
        row.addWidget(self._choose)
        self._refresh = QPushButton("Atualizar")
        self._refresh.clicked.connect(self.refresh)
        row.addWidget(self._refresh)
        root.addLayout(row)
        self._status = QLabel()
        self._status.setWordWrap(True)
        root.addWidget(self._status)
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet(
            "QTabWidget::pane{border:1px solid #333;}"
            "QTabBar::tab{background:#222;color:#aaa;padding:9px 16px;}"
            "QTabBar::tab:selected{background:#303030;color:#fff;}"
        )
        self._views = {}
        for key, label in [("status", "Alterações"), ("log", "Histórico"), ("diff", "Diferenças")]:
            view = QPlainTextEdit()
            view.setReadOnly(True)
            view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            view.setFont(QFont("Consolas", 10))
            view.setStyleSheet("background:#151515;color:#ccc;border:none;padding:8px;")
            self._tabs.addTab(view, label)
            self._views[key] = view
        root.addWidget(self._tabs, 1)
        note = QLabel("Exibe arquivos salvos em disco. ?? = novo · M = modificado · D = excluído.\n"
                      "Diferenças compara com o último commit; arquivos novos aparecem em Alterações.")
        note.setStyleSheet("color:#aaa;font-size:11px;")
        note.setWordWrap(True)
        root.addWidget(note)
        close = QPushButton("Fechar")
        close.clicked.connect(self.reject)
        root.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("GIT_OPTIONAL_LOCKS", "0")
        env.insert("GIT_TERMINAL_PROMPT", "0")
        self._process.setProcessEnvironment(env)
        self._process.readyReadStandardOutput.connect(self._read)
        self._process.finished.connect(self._finished)
        self._process.errorOccurred.connect(self._process_error)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(30000)
        self._timer.timeout.connect(self._timeout)
        self._stopping = False
        self.refresh()

    def _choose_directory(self):
        path = QFileDialog.getExistingDirectory(self, "Pasta do repositório", str(self._directory))
        if path:
            self._directory = Path(path)
            self._path.setText(path)
            self.refresh()

    def refresh(self):
        if self._process.state() != QProcess.ProcessState.NotRunning:
            return
        self._git = shutil.which("git")
        if not self._git:
            self._status.setText("Git não encontrado. Instale o Git e reabra a IDE.")
            return
        self._stopping = False
        for view in self._views.values():
            view.clear()
        self._refresh.setEnabled(False)
        self._choose.setEnabled(False)
        self._status.setText("Lendo repositório local…")
        self._queue = [
            ("root", ["rev-parse", "--show-toplevel"]),
            ("status", ["status", "--short", "--branch", "--untracked-files=normal"]),
            ("log", ["log", "-40", "--date=short", "--pretty=format:%h  %ad  %s%n    %an%d%n"]),
            ("diff", ["diff", "--no-ext-diff", "--no-textconv", "HEAD", "--"]),
        ]
        self._next()

    def _next(self):
        if not self._queue:
            self._end()
            return
        self._step, args = self._queue.pop(0)
        self._output = bytearray()
        self._truncated = False
        self._process.setProgram(self._git)
        self._process.setArguments(["--no-pager", "--no-optional-locks", "-c", "color.ui=false",
                                    "-c", "core.quotepath=false", "-C", str(self._directory), *args])
        self._process.start()
        self._timer.start()

    def _read(self):
        data = bytes(self._process.readAllStandardOutput())
        space = max(0, self.MAX_OUTPUT - len(self._output))
        self._output.extend(data[:space])
        self._truncated = self._truncated or len(data) > space

    def _finished(self, code, _exit_status):
        self._timer.stop()
        if self._stopping:
            return
        self._read()
        text = self._output.decode("utf-8", errors="replace").strip()
        if self._truncated:
            text += "\n\n[Exibição limitada a 1 MB. Consulte o restante pelo terminal.]"
        if self._step == "root":
            if code:
                self._views["status"].setPlainText(text)
                self._status.setText("Esta pasta não contém um repositório Git acessível.")
                self._queue.clear()
                self._end()
                return
            self._directory = Path(text)
            self._path.setText(text)
        else:
            if self._step == "status":
                self._status.setText(text.splitlines()[0].removeprefix("## ") if text else "Repositório local")
            if self._step == "log" and code:
                self._views["log"].setPlainText("Histórico indisponível (pode não haver commits ainda).\n\n" + text)
                # Repositório recém-inicializado: HEAD ainda não existe.
                self._queue = [("diff", ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--"])]
            else:
                self._views[self._step].setPlainText(text or "Nenhuma diferença em arquivos rastreados.")
        self._next()

    def _end(self):
        self._timer.stop()
        self._refresh.setEnabled(True)
        self._choose.setEnabled(True)
        self.refreshed.emit()

    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and not self._stopping:
            self._queue.clear()
            self._status.setText("Não foi possível executar o Git.")
            self._end()

    def _timeout(self):
        self._stopping = True
        self._queue.clear()
        self._process.kill()
        self._status.setText("A consulta demorou demais. Tente atualizar novamente.")
        self._end()

    def done(self, result):
        self._stopping = True
        self._timer.stop()
        self._queue.clear()
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(1000)
        super().done(result)
