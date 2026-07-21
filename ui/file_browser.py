"""
ui/file_browser.py — Navegador de arquivos local + remoto (placa MicroPython).
Inspirado no Thonny Files pane.
"""

import subprocess
from pathlib import Path
from typing import Callable

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QMenu
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor


class FileBrowser(QWidget):
    """
    Navegador de arquivos em duas seções (como Thonny):
    - ESTE COMPUTADOR: diretório local
    - DISPOSITIVO:     arquivos na placa MicroPython via mpremote
    """

    file_open     = pyqtSignal(str)
    file_upload   = pyqtSignal(str)
    file_download = pyqtSignal(str)

    def __init__(self, project_dir: Path, port_fn: Callable[[], str] | None = None,
                 parent=None):
        super().__init__(parent)
        self._project_dir = project_dir
        self._get_port = port_fn or (lambda: "")
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._make_header("📁 Este Computador"))

        self._local_tree = QTreeWidget()
        self._local_tree.setHeaderHidden(True)
        self._local_tree.setStyleSheet("""
            QTreeWidget { background:#161616; border:none; color:#aaa;
                          font-size:11px; font-family:monospace; }
            QTreeWidget::item { padding:3px 6px; border-bottom:1px solid #1a1a1a; }
            QTreeWidget::item:selected { background:#264f78; color:#fff; }
            QTreeWidget::item:hover { background:#1e1e1e; }
        """)
        self._local_tree.itemDoubleClicked.connect(self._on_local_double)
        self._local_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._local_tree.customContextMenuRequested.connect(self._local_context)
        root.addWidget(self._local_tree, 1)

        root.addWidget(self._make_header("🔌 Dispositivo (MicroPython)"))

        ctrl = QWidget()
        ctrl.setFixedHeight(26)
        ctrl.setStyleSheet("background:#0e0e0e; border-bottom:1px solid #1e1e1e;")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(6, 3, 6, 3)
        cl.setSpacing(6)
        self._status_lbl = QLabel("Desconectado")
        self._status_lbl.setStyleSheet("color:#555; font-size:10px;")
        btn_refresh = QPushButton("↻")
        btn_refresh.setFixedSize(20, 20)
        btn_refresh.setStyleSheet(
            "QPushButton{background:#1e1e1e;border:1px solid #333;color:#666;border-radius:3px;}"
            "QPushButton:hover{color:#aaa;}"
        )
        btn_refresh.clicked.connect(self.refresh_remote)
        cl.addWidget(self._status_lbl)
        cl.addStretch(1)
        cl.addWidget(btn_refresh)
        root.addWidget(ctrl)

        self._remote_tree = QTreeWidget()
        self._remote_tree.setHeaderHidden(True)
        self._remote_tree.setStyleSheet(self._local_tree.styleSheet())
        self._remote_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._remote_tree.customContextMenuRequested.connect(self._remote_context)
        root.addWidget(self._remote_tree, 1)

        self.refresh_local()

    def _make_header(self, text: str) -> QWidget:
        w = QWidget()
        w.setFixedHeight(22)
        w.setStyleSheet("background:#111; border-bottom:1px solid #1e1e1e;")
        l = QHBoxLayout(w)
        l.setContentsMargins(8, 0, 8, 0)
        lbl = QLabel(text)
        lbl.setStyleSheet("color:#666; font-size:10px; letter-spacing:0.05em;")
        l.addWidget(lbl)
        return w

    def refresh_local(self):
        self._local_tree.clear()
        try:
            icon_map = {".py": "🐍 ", ".c": "⚙ ", ".h": "📎 ",
                        ".json": "📋 ", ".md": "📄 ", ".txt": "📄 ", ".ino": "🔵 "}
            entries = sorted(
                self._project_dir.iterdir(),
                key=lambda p: (p.is_dir(), p.name.lower())
            )
            for p in entries:
                if p.name.startswith("."):
                    continue
                icon = "📁 " if p.is_dir() else icon_map.get(p.suffix.lower(), "📄 ")
                item = QTreeWidgetItem([f"{icon}{p.name}"])
                item.setData(0, Qt.ItemDataRole.UserRole, str(p))
                color = "#e8720c" if p.suffix == ".py" else (
                    "#9cdcfe" if p.suffix in (".h", ".c") else "#aaa"
                )
                item.setForeground(0, QColor(color))
                self._local_tree.addTopLevelItem(item)
        except Exception:
            pass

    def refresh_remote(self):
        port = self._get_port()
        if not port:
            self._status_lbl.setText("Sem porta serial")
            return
        self._remote_tree.clear()
        self._status_lbl.setText(f"Conectando a {port}...")
        try:
            r = subprocess.run(
                ["mpremote", f"connect={port}", "ls"],
                capture_output=True, text=True, timeout=10
            )
            self._status_lbl.setText(f"{port} — OK")
            for line in r.stdout.splitlines():
                line = line.strip()
                if not line or line.startswith("ls"):
                    continue
                parts = line.split()
                name = parts[-1] if parts else line
                icon = "🐍 " if name.endswith(".py") else "📄 "
                item = QTreeWidgetItem([f"{icon}{name}"])
                item.setData(0, Qt.ItemDataRole.UserRole, name)
                item.setForeground(0, QColor("#dcdcaa" if name.endswith(".py") else "#aaa"))
                self._remote_tree.addTopLevelItem(item)
        except FileNotFoundError:
            self._status_lbl.setText("mpremote não instalado")
        except subprocess.TimeoutExpired:
            self._status_lbl.setText("Timeout — placa sem resposta")
        except Exception as e:
            self._status_lbl.setText(f"Erro: {str(e)[:30]}")

    def _on_local_double(self, item):
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if path and Path(path).is_file():
            self.file_open.emit(path)

    def _local_context(self, pos):
        item = self._local_tree.itemAt(pos)
        if not item:
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        menu = self._dark_menu()
        act_open   = menu.addAction("Abrir")
        act_upload = menu.addAction("Enviar para placa →")
        menu.addSeparator()
        act_del = menu.addAction("Excluir")
        action = menu.exec(self._local_tree.viewport().mapToGlobal(pos))
        if action == act_open and path and Path(path).is_file():
            self.file_open.emit(path)
        elif action == act_upload and path:
            self.file_upload.emit(path)
        elif action == act_del and path:
            p = Path(path)
            if p.exists() and p.is_file():
                p.unlink()
                self.refresh_local()

    def _remote_context(self, pos):
        item = self._remote_tree.itemAt(pos)
        if not item:
            return
        remote_name = item.data(0, Qt.ItemDataRole.UserRole)
        menu = self._dark_menu()
        act_dl  = menu.addAction("← Baixar para computador")
        act_del = menu.addAction("Excluir da placa")
        action = menu.exec(self._remote_tree.viewport().mapToGlobal(pos))
        if action == act_dl:
            self.file_download.emit(remote_name)
        elif action == act_del:
            port = self._get_port()
            if port:
                try:
                    subprocess.run(
                        ["mpremote", f"connect={port}", "rm", f":{remote_name}"],
                        timeout=5, capture_output=True
                    )
                except Exception:
                    pass
                self.refresh_remote()

    def _dark_menu(self) -> QMenu:
        m = QMenu(self)
        m.setStyleSheet(
            "QMenu{background:#1e1e1e;color:#ccc;border:1px solid #3a3a3a;"
            "border-radius:4px;padding:4px 0;font-size:12px;}"
            "QMenu::item{padding:5px 16px;}"
            "QMenu::item:selected{background:#2a2a2a;color:#fff;}"
        )
        return m
