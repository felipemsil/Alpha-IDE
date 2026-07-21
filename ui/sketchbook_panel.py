"""
ui/sketchbook_panel.py — Painel lateral de projetos (Sketchbook).
"""

import shutil
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor


class SketchbookPanel(QWidget):
    """
    Lista todos os projetos em ~/programas (ou diretório configurado).
    Permite abrir, duplicar e excluir projetos.
    """

    project_open = pyqtSignal(str)   # caminho absoluto do arquivo

    def __init__(self, project_dir: Path, parent=None):
        super().__init__(parent)
        self._project_dir = project_dir
        self._build()
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        hdr = QWidget()
        hdr.setFixedHeight(28)
        hdr.setStyleSheet("background:#131313;border-bottom:1px solid #222;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(8, 0, 8, 0)
        hl.setSpacing(4)
        lbl = QLabel("SKETCHBOOK")
        lbl.setStyleSheet("color:#555;font-size:10px;letter-spacing:0.07em;")
        btn_ref = QPushButton("↻")
        btn_ref.setFixedSize(20, 20)
        btn_ref.setToolTip("Atualizar")
        btn_ref.setStyleSheet(
            "QPushButton{background:#222;border:none;color:#555;border-radius:3px;}"
            "QPushButton:hover{color:#aaa;}"
        )
        btn_ref.clicked.connect(self.refresh)
        hl.addWidget(lbl)
        hl.addStretch(1)
        hl.addWidget(btn_ref)
        root.addWidget(hdr)

        # Busca
        self._search = QLineEdit()
        self._search.setPlaceholderText("Filtrar projetos...")
        self._search.setStyleSheet(
            "background:#0e0e0e;color:#aaa;border:none;"
            "border-bottom:1px solid #2a2a2a;padding:4px 10px;font-size:11px;"
        )
        self._search.setFixedHeight(28)
        self._search.textChanged.connect(self._filter)
        root.addWidget(self._search)

        # Lista de projetos
        self._list = QListWidget()
        self._list.setStyleSheet(
            "QListWidget{background:#161616;border:none;color:#aaa;}"
            "QListWidget::item{padding:6px 10px;border-bottom:1px solid #1a1a1a;}"
            "QListWidget::item:selected{background:#264f78;color:#fff;}"
            "QListWidget::item:hover{background:#1e1e1e;}"
        )
        self._list.itemDoubleClicked.connect(self._on_open)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._context_menu)
        root.addWidget(self._list, 1)

    def refresh(self):
        self._list.clear()
        try:
            files = sorted(
                list(self._project_dir.rglob("*.py")) +
                list(self._project_dir.rglob("*.c")),
                key=lambda f: f.stat().st_mtime,
                reverse=True,
            )
        except Exception:
            return

        icons = {".py": "🐍", ".c": "⚙"}
        for f in files[:50]:
            try:
                rel = f.relative_to(self._project_dir)
            except ValueError:
                rel = Path(f.name)
            icon  = icons.get(f.suffix, "📄")
            mtime = datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m %H:%M")
            item  = QListWidgetItem(f"{icon} {rel}  ·  {mtime}")
            item.setData(Qt.ItemDataRole.UserRole, str(f))
            color = "#e8720c" if f.suffix == ".py" else "#9cdcfe"
            item.setForeground(QColor(color))
            self._list.addItem(item)

    def _filter(self, text: str):
        for i in range(self._list.count()):
            item = self._list.item(i)
            item.setHidden(text.lower() not in item.text().lower())

    def _on_open(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.project_open.emit(path)

    def _context_menu(self, pos):
        item = self._list.itemAt(pos)
        if not item:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#1e1e1e;color:#ccc;border:1px solid #3a3a3a;"
            "border-radius:4px;padding:4px 0;}"
            "QMenu::item{padding:5px 16px;}"
            "QMenu::item:selected{background:#2a2a2a;}"
        )
        act_open = menu.addAction("Abrir")
        act_dup  = menu.addAction("Duplicar")
        menu.addSeparator()
        act_del  = menu.addAction("Excluir")
        action   = menu.exec(self._list.viewport().mapToGlobal(pos))
        if action == act_open:
            self.project_open.emit(path)
        elif action == act_dup:
            p = Path(path)
            new_path = p.parent / (p.stem + "_copia" + p.suffix)
            shutil.copy(p, new_path)
            self.refresh()
        elif action == act_del:
            p = Path(path)
            if p.exists():
                p.unlink()
                self.refresh()
