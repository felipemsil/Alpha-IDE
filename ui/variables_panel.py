"""
ui/variables_panel.py — Painel de variáveis do escopo global.
Inspirado no Thonny Variables pane.
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem
)
from PyQt6.QtGui import QColor
from PyQt6.QtCore import pyqtSignal


class VariablesPanel(QWidget):
    """
    Exibe variáveis do escopo global/local do script em execução.
    Atualiza após cada execução via _cmd_capture_vars do main_window.
    """

    refresh_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        hdr = QWidget()
        hdr.setFixedHeight(26)
        hdr.setStyleSheet("background: #111; border-bottom: 1px solid #2a2a2a;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(8, 0, 8, 0)
        hl.setSpacing(6)

        lbl = QLabel("Variáveis")
        lbl.setStyleSheet("color: #888; font-size: 11px; letter-spacing: 0.05em;")

        btn_clear = QPushButton("↺ Limpar")
        btn_clear.setFixedHeight(18)
        btn_clear.setStyleSheet(
            "QPushButton{background:transparent;border:none;color:#555;font-size:10px;}"
            "QPushButton:hover{color:#aaa;}"
        )
        btn_clear.clicked.connect(self.clear_vars)

        btn_refresh = QPushButton("↻")
        btn_refresh.setFixedSize(20, 18)
        btn_refresh.setToolTip("Executar script e capturar variáveis")
        btn_refresh.setStyleSheet(
            "QPushButton{background:#1e1e1e;border:1px solid #333;color:#666;border-radius:3px;}"
            "QPushButton:hover{color:#aaa;background:#252525;}"
        )
        btn_refresh.clicked.connect(self.refresh_requested)

        hl.addWidget(lbl)
        hl.addStretch(1)
        hl.addWidget(btn_clear)
        hl.addWidget(btn_refresh)
        root.addWidget(hdr)

        self._table = QTreeWidget()
        self._table.setHeaderLabels(["Nome", "Tipo", "Valor"])
        self._table.setColumnWidth(0, 90)
        self._table.setColumnWidth(1, 70)
        self._table.setStyleSheet("""
            QTreeWidget {
                background: #131313; border: none; color: #aaa;
                font-size: 11px; font-family: 'Cascadia Code','Consolas',monospace;
            }
            QTreeWidget::item { padding: 2px 4px; border-bottom: 1px solid #1a1a1a; }
            QTreeWidget::item:selected { background: #264f78; color: #fff; }
            QTreeWidget::item:hover { background: #1e1e1e; }
            QHeaderView::section {
                background: #0e0e0e; color: #555; border: none;
                padding: 3px 6px; font-size: 10px;
                border-right: 1px solid #1e1e1e;
            }
        """)
        self._table.header().setStretchLastSection(True)
        root.addWidget(self._table, 1)

        self._note = QLabel("Execute um script para ver variáveis")
        self._note.setStyleSheet("color: #333; font-size: 10px; padding: 4px 10px;")
        root.addWidget(self._note)

    def update_vars(self, namespace: dict):
        """Recebe dicionário de variáveis e atualiza a tabela."""
        SKIP_NAMES = {
            "__builtins__", "__doc__", "__file__",
            "__loader__", "__name__", "__package__", "__spec__"
        }
        self._table.clear()
        shown = 0

        for name, value in sorted(namespace.items()):
            if name in SKIP_NAMES or name.startswith("__"):
                continue

            if isinstance(value, str):
                type_name = "str"
                val_str = value if len(value) <= 80 else value[:77] + "..."
            else:
                type_name = type(value).__name__
                try:
                    if isinstance(value, (list, tuple)):
                        val_str = f"[{len(value)} items]" if len(str(value)) > 40 else str(value)
                    elif isinstance(value, dict):
                        val_str = f"{{{len(value)} keys}}" if len(str(value)) > 40 else str(value)
                    else:
                        val_str = str(value)
                    if len(val_str) > 80:
                        val_str = val_str[:77] + "..."
                except Exception:
                    val_str = "<erro ao repr>"

            item = QTreeWidgetItem([name, type_name, val_str])

            colors = {
                "int": "#b5cea8", "float": "#b5cea8", "complex": "#b5cea8",
                "str": "#ce9178", "bool": "#569cd6",
                "list": "#9cdcfe", "tuple": "#9cdcfe", "dict": "#9cdcfe",
                "NoneType": "#555",
            }
            color = colors.get(type_name, "#dcdcaa")
            item.setForeground(2, QColor(color))
            item.setForeground(1, QColor("#555"))
            self._table.addTopLevelItem(item)
            shown += 1

        self._note.setText(f"{shown} variável(is) no escopo global")
        self._note.setStyleSheet("color: #444; font-size: 10px; padding: 4px 10px;")

    def clear_vars(self):
        self._table.clear()
        self._note.setText("Variáveis limpas")
        self._note.setStyleSheet("color: #333; font-size: 10px; padding: 4px 10px;")
