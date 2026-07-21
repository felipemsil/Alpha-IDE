"""
ui/session_panel.py — Painel de histórico de execuções.
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QListWidget, QListWidgetItem,
)
from PyQt6.QtGui import QColor
from PyQt6.QtCore import Qt, pyqtSignal


class SessionPanel(QWidget):
    """Exibe o histórico de execuções — data, arquivo, modo, duração, código de saída."""

    open_file = pyqtSignal(str)   # reabre o arquivo no editor

    def __init__(self, history, parent=None):
        super().__init__(parent)
        self._history = history
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra de controle
        ctrl = QWidget()
        ctrl.setFixedHeight(28)
        ctrl.setStyleSheet("background:#111; border-bottom:1px solid #222;")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(8, 3, 8, 3)
        cl.setSpacing(8)

        lbl = QLabel("Histórico de execuções")
        lbl.setStyleSheet("color:#888; font-size:11px;")

        btn_refresh = QPushButton("↻")
        btn_refresh.setFixedWidth(22)
        btn_refresh.setToolTip("Atualizar")
        btn_refresh.setStyleSheet(
            "QPushButton{background:#222;border:1px solid #333;"
            "color:#aaa;border-radius:3px;font-size:12px;}"
            "QPushButton:hover{background:#333;}"
        )
        btn_refresh.clicked.connect(self.refresh)

        btn_clear = QPushButton("Limpar")
        btn_clear.setFixedWidth(50)
        btn_clear.setStyleSheet(
            "QPushButton{background:#2a1a1a;color:#a06060;"
            "border:none;border-radius:3px;font-size:10px;}"
            "QPushButton:hover{background:#3a1a1a;}"
        )
        btn_clear.clicked.connect(self._clear)

        cl.addWidget(lbl)
        cl.addStretch(1)
        cl.addWidget(btn_refresh)
        cl.addWidget(btn_clear)
        root.addWidget(ctrl)

        # Lista de entradas
        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget {
                background: #1a1a1a;
                border: none;
                color: #aaa;
                font-size: 11px;
                font-family: monospace;
            }
            QListWidget::item {
                border-bottom: 1px solid #1e1e1e;
                padding: 4px 8px;
            }
            QListWidget::item:selected {
                background: #264f78;
                color: #fff;
            }
            QListWidget::item:hover {
                background: #1e1e1e;
            }
        """)
        self._list.itemDoubleClicked.connect(self._on_item_double)
        root.addWidget(self._list, 1)

        self.refresh()

    def refresh(self):
        self._list.clear()
        for entry in self._history.entries:
            ok   = entry.return_code == 0
            sym  = "✓" if ok else "✗"
            color = "#6dba6d" if ok else "#f44444"
            mode_badge = (
                f"[{entry.mode}] {entry.host}" if entry.host else f"[{entry.mode}]"
            )
            text = (
                f"{sym}  {entry.timestamp}  ·  {entry.filename}  "
                f"·  {entry.duration_s:.1f}s  ·  {mode_badge}"
            )
            item = QListWidgetItem(text)
            item.setForeground(QColor(color))
            item.setToolTip(entry.preview or "sem output")
            item.setData(Qt.ItemDataRole.UserRole, entry.filename)
            self._list.addItem(item)

        if not self._history.entries:
            empty = QListWidgetItem("Nenhuma execução registrada ainda.")
            empty.setForeground(QColor("#444"))
            self._list.addItem(empty)

    def _on_item_double(self, item: QListWidgetItem):
        fname = item.data(Qt.ItemDataRole.UserRole)
        if fname:
            self.open_file.emit(fname)

    def _clear(self):
        self._history.clear()
        self.refresh()
