"""
ui/sketchbook_panel.py — Painel lateral de projetos (Sketchbook).

Lista subpastas de projects_root() como entradas de projeto.
Uma pasta = um projeto. Duplo clique abre o arquivo principal.
"""

import json
import shutil
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QToolButton,
    QStyledItemDelegate, QStyle,
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QRect
from PyQt6.QtGui import QColor, QFont
from core.icons import icon_refresh, icon_open_file


class ProjectDelegate(QStyledItemDelegate):
    """Duas linhas com elipse; nomes longos não alargam a lista."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._icon = icon_open_file()

    def sizeHint(self, option, index):
        return QSize(0, 54)

    def paint(self, painter, option, index):
        painter.save()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.fillRect(option.rect, QColor("#29333d" if selected else "#222" if hovered else "#161616"))
        if selected:
            painter.fillRect(QRect(option.rect.left(), option.rect.top(), 2, option.rect.height()), QColor("#b74444"))
        self._icon.paint(painter, QRect(option.rect.left() + 10, option.rect.top() + 11, 18, 18))
        left = option.rect.left() + 36
        width = max(0, option.rect.width() - 46)
        font = QFont(option.font)
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(QColor("#eee" if selected else "#ccc"))
        name = painter.fontMetrics().elidedText(index.data() or "", Qt.TextElideMode.ElideRight, width)
        painter.drawText(QRect(left, option.rect.top() + 6, width, 22), Qt.AlignmentFlag.AlignVCenter, name)
        font.setPointSize(8)
        painter.setFont(font)
        painter.setPen(QColor("#9ba8b3"))
        detail = index.data(Qt.ItemDataRole.UserRole + 2) or ""
        detail = painter.fontMetrics().elidedText(detail, Qt.TextElideMode.ElideRight, width)
        painter.drawText(QRect(left, option.rect.top() + 29, width, 18), Qt.AlignmentFlag.AlignVCenter, detail)
        painter.restore()


def _find_main_file(project_dir: Path) -> Path | None:
    """
    Retorna o arquivo principal de um projeto:
    1. Arquivo com o mesmo stem do diretório (blink_led.c, blink_led.py, blink_led.ino)
    2. Qualquer .c / .py / .ino na raiz da pasta
    3. None se não encontrar
    """
    for ext in (".c", ".py", ".ino"):
        candidate = project_dir / (project_dir.name + ext)
        if candidate.exists():
            return candidate
    for ext in (".c", ".py", ".ino"):
        hits = list(project_dir.glob(f"*{ext}"))
        if hits:
            return hits[0]
    return None


def _read_meta(project_dir: Path) -> dict:
    """Lê alphaide.json do projeto, retorna {} se ausente ou inválido."""
    meta_path = project_dir / "alphaide.json"
    if meta_path.exists():
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


class SketchbookPanel(QWidget):
    """
    Lista projetos de projects_root() por pasta.
    Cada entrada representa um diretório de projeto.
    """

    project_open = pyqtSignal(str)   # caminho absoluto do arquivo principal

    def __init__(self, project_dir: Path, parent=None):
        super().__init__(parent)
        self._project_dir = project_dir
        self._build()
        self.refresh()

    def set_project_dir(self, path: Path):
        self._project_dir = path
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        hdr = QWidget()
        hdr.setFixedHeight(34)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(12, 0, 8, 0)
        hl.setSpacing(4)
        lbl = QLabel("Projetos")
        lbl.setStyleSheet("color:#bbb;font-size:12px;")
        self._count = QLabel()
        self._count.setStyleSheet("color:#999;font-size:11px;padding:0 4px;")
        btn_ref = QToolButton()
        btn_ref.setIcon(icon_refresh())
        btn_ref.setIconSize(QSize(16, 16))
        btn_ref.setFixedSize(26, 26)
        btn_ref.setToolTip("Atualizar projetos")
        btn_ref.setAccessibleName("Atualizar projetos")
        btn_ref.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ref.setStyleSheet(
            "QToolButton{background:transparent;border:none;padding:0;border-radius:4px;}"
            "QToolButton:hover{background:#333;}"
        )
        btn_ref.clicked.connect(self.refresh)
        hl.addWidget(lbl)
        hl.addWidget(self._count)
        hl.addStretch(1)
        hl.addWidget(btn_ref)
        root.addWidget(hdr)

        # Busca
        self._search = QLineEdit()
        self._search.setPlaceholderText("Filtrar projetos...")
        self._search.setClearButtonEnabled(True)
        self._search.setAccessibleName("Filtrar projetos por nome ou placa")
        self._search.setStyleSheet(
            "QLineEdit{background:#202020;color:#ddd;border:1px solid #3b3b3b;"
            "border-radius:4px;padding:4px 8px;font-size:12px;}"
            "QLineEdit:focus{border-color:#9b4848;}"
        )
        self._search.setFixedHeight(32)
        self._search.textChanged.connect(self._filter)
        search_row = QHBoxLayout()
        search_row.setContentsMargins(10, 2, 10, 10)
        search_row.addWidget(self._search)
        root.addLayout(search_row)

        # Lista
        self._list = QListWidget()
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setItemDelegate(ProjectDelegate(self._list))
        self._list.setUniformItemSizes(True)
        self._list.setMouseTracking(True)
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
        self._empty = QLabel("Nenhum projeto nesta pasta")
        self._empty.setWordWrap(True)
        self._empty.setStyleSheet("color:#999;padding:12px;font-size:12px;")
        root.addWidget(self._empty)

    def refresh(self):
        self._list.clear()
        try:
            entries = sorted(
                [d for d in self._project_dir.iterdir() if d.is_dir()],
                key=lambda d: d.stat().st_mtime,
                reverse=True,
            )
        except Exception:
            self._filter(self._search.text())
            return

        for proj_dir in entries[:50]:
            if proj_dir.name.startswith(".") or proj_dir.name in {"build", "__pycache__"}:
                continue
            main_file = _find_main_file(proj_dir)
            meta = _read_meta(proj_dir)

            lang  = meta.get("linguagem", "")
            board = meta.get("placa", "")

            try:
                mtime = datetime.fromtimestamp(proj_dir.stat().st_mtime).strftime("%d/%m %H:%M")
            except Exception:
                mtime = ""

            item = QListWidgetItem(proj_dir.name)
            # Armazena caminho do arquivo principal (ou da pasta se não achar)
            item.setData(Qt.ItemDataRole.UserRole, str(main_file) if main_file else str(proj_dir))
            item.setData(Qt.ItemDataRole.UserRole + 1, str(proj_dir))  # pasta do projeto
            detail = " · ".join(s for s in (board, {"python": "Python", "c": "C / XC8" if board == "pic18f4550" else "C", "ino": "Arduino"}.get(lang, lang)) if s)
            item.setData(Qt.ItemDataRole.UserRole + 2, detail or "Projeto local")
            item.setToolTip(f"{proj_dir.name}\n{detail}\nAtualizado: {mtime}\n{proj_dir}")
            self._list.addItem(item)
        self._filter(self._search.text())

    def _filter(self, text: str):
        for i in range(self._list.count()):
            item = self._list.item(i)
            searchable = item.text() + " " + (item.data(Qt.ItemDataRole.UserRole + 2) or "")
            item.setHidden(text.casefold() not in searchable.casefold())
        count = sum(not self._list.item(i).isHidden() for i in range(self._list.count()))
        self._count.setText(str(count))
        self._empty.setText("Nenhum projeto encontrado" if text else "Nenhum projeto nesta pasta")
        self._empty.setVisible(count == 0)
        self._list.setVisible(count > 0)

    def _on_open(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.project_open.emit(path)

    def _context_menu(self, pos):
        item = self._list.itemAt(pos)
        if not item:
            return
        file_path  = item.data(Qt.ItemDataRole.UserRole)
        proj_dir   = Path(item.data(Qt.ItemDataRole.UserRole + 1))

        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#1e1e1e;color:#ccc;border:1px solid #3a3a3a;"
            "border-radius:4px;padding:4px 0;}"
            "QMenu::item{padding:5px 16px;}"
            "QMenu::item:selected{background:#2a2a2a;}"
        )
        act_open   = menu.addAction("Abrir")
        act_dup    = menu.addAction("Duplicar pasta")
        menu.addSeparator()
        act_del    = menu.addAction("Excluir pasta inteira")

        action = menu.exec(self._list.viewport().mapToGlobal(pos))
        if action == act_open:
            self.project_open.emit(file_path)
        elif action == act_dup:
            new_dir = proj_dir.parent / (proj_dir.name + "_copia")
            shutil.copytree(proj_dir, new_dir, dirs_exist_ok=True)
            self.refresh()
        elif action == act_del:
            if proj_dir.exists():
                shutil.rmtree(proj_dir)
                self.refresh()
