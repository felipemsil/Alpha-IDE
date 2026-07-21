"""
ui/object_inspector.py — Inspetor de objetos Python em tempo real.
Inspirado no Thonny Object Inspector.
"""

import sys
import json
import subprocess

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTextEdit, QTreeWidget, QTreeWidgetItem, QListWidget, QTabWidget
)
from PyQt6.QtGui import QColor
from PyQt6.QtCore import Qt


class ObjectInspector(QWidget):
    """
    Inspeciona qualquer objeto Python digitado no campo de busca.
    Mostra tipo, repr, docstring, atributos públicos e métodos.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_obj_name = ""
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        search_bar = QWidget()
        search_bar.setFixedHeight(30)
        search_bar.setStyleSheet("background:#111; border-bottom:1px solid #1e1e1e;")
        sl = QHBoxLayout(search_bar)
        sl.setContentsMargins(8, 4, 8, 4)
        sl.setSpacing(6)

        lbl = QLabel("obj:")
        lbl.setStyleSheet("color:#555; font-size:11px; font-family:monospace;")
        lbl.setFixedWidth(24)

        self._search = QLineEdit()
        self._search.setPlaceholderText("list, dict, GPIO, machine.Pin ...")
        self._search.setStyleSheet(
            "background:#1e1e1e; color:#ccc; border:1px solid #333;"
            " border-radius:3px; padding:2px 6px; font-size:11px; font-family:monospace;"
        )
        self._search.returnPressed.connect(self._inspect)

        btn = QPushButton("Inspecionar")
        btn.setStyleSheet(
            "QPushButton{background:#1a2a3a;color:#5aaaee;border:1px solid #2a4a6a;"
            "border-radius:3px;padding:2px 10px;font-size:11px;}"
            "QPushButton:hover{background:#1e3a4a;}"
        )
        btn.clicked.connect(self._inspect)

        sl.addWidget(lbl)
        sl.addWidget(self._search, 1)
        sl.addWidget(btn)
        root.addWidget(search_bar)

        self._tabs = QTabWidget()
        self._tabs.setStyleSheet("""
            QTabWidget::pane { border: none; background: #131313; }
            QTabBar::tab { background:#0e0e0e; color:#555; padding:4px 12px;
                           border-top:2px solid transparent; font-size:11px; }
            QTabBar::tab:selected { color:#ddd; border-top:2px solid #e8720c;
                                    background:#131313; }
        """)

        self._summary = QTextEdit()
        self._summary.setReadOnly(True)
        self._summary.setStyleSheet(
            "QTextEdit{background:#131313;color:#aaa;border:none;"
            "padding:8px;font-family:monospace;font-size:11px;}"
        )
        self._tabs.addTab(self._summary, "Resumo")

        self._attr_table = QTreeWidget()
        self._attr_table.setHeaderLabels(["Atributo", "Tipo", "Valor"])
        self._attr_table.setColumnWidth(0, 120)
        self._attr_table.setColumnWidth(1, 70)
        self._attr_table.setStyleSheet("""
            QTreeWidget { background:#131313; border:none; color:#aaa;
                          font-size:11px; font-family:monospace; }
            QTreeWidget::item { border-bottom:1px solid #1a1a1a; padding:2px 4px; }
            QTreeWidget::item:selected { background:#264f78; }
            QHeaderView::section { background:#0e0e0e; color:#555; border:none;
                                    padding:3px 6px; font-size:10px; }
        """)
        self._tabs.addTab(self._attr_table, "Atributos")

        self._method_list = QListWidget()
        self._method_list.setStyleSheet("""
            QListWidget { background:#131313; border:none; color:#dcdcaa;
                          font-size:11px; font-family:monospace; }
            QListWidget::item { padding:3px 8px; border-bottom:1px solid #1a1a1a; }
            QListWidget::item:selected { background:#264f78; color:#fff; }
        """)
        self._tabs.addTab(self._method_list, "Métodos")

        self._docs = QTextEdit()
        self._docs.setReadOnly(True)
        self._docs.setStyleSheet(
            "QTextEdit{background:#131313;color:#6a9955;border:none;"
            "padding:8px;font-family:monospace;font-size:10px;}"
        )
        self._tabs.addTab(self._docs, "Docs")

        root.addWidget(self._tabs, 1)

    def _inspect(self):
        name = self._search.text().strip()
        if not name:
            return
        self._current_obj_name = name

        safe_name = name.replace("\\", "\\\\").replace('"', '\\"')
        code = (
            'import json, inspect, sys\n'
            'try:\n'
            f'    obj = eval("{safe_name}")\n'
            '    result = {\n'
            '        "type": type(obj).__name__,\n'
            '        "module": getattr(type(obj), "__module__", ""),\n'
            '        "repr": repr(obj)[:200],\n'
            '        "doc": (inspect.getdoc(obj) or "")[:500],\n'
            '        "attrs": [],\n'
            '        "methods": [],\n'
            '    }\n'
            '    for attr in sorted(dir(obj)):\n'
            '        if attr.startswith("__") and attr.endswith("__"):\n'
            '            continue\n'
            '        try:\n'
            '            val = getattr(obj, attr)\n'
            '            if callable(val):\n'
            '                sig = ""\n'
            '                try: sig = str(inspect.signature(val))\n'
            '                except: pass\n'
            '                result["methods"].append(attr + sig)\n'
            '            else:\n'
            '                result["attrs"].append([attr, type(val).__name__, repr(val)[:60]])\n'
            '        except Exception:\n'
            '            pass\n'
            '    print(json.dumps(result))\n'
            'except Exception as e:\n'
            '    print(json.dumps({"error": str(e)}))\n'
        )

        try:
            r = subprocess.run(
                [sys.executable, "-c", code],
                capture_output=True, text=True, timeout=5
            )
            raw = r.stdout.strip()
            if not raw:
                self._summary.setPlainText(f"Sem saída ao inspecionar '{name}'.")
                return
            data = json.loads(raw)
        except json.JSONDecodeError:
            self._summary.setPlainText(f"Erro ao parsear resposta para '{name}'.")
            return
        except Exception as e:
            self._summary.setPlainText(f"Erro: {e}")
            return

        if "error" in data:
            self._summary.setPlainText(
                f"Erro ao inspecionar '{name}':\n{data['error']}"
            )
            return

        summary = (
            f"Nome:    {name}\n"
            f"Tipo:    {data['type']}\n"
            f"Módulo:  {data['module']}\n"
            f"repr:    {data['repr']}\n"
        )
        self._summary.setPlainText(summary)

        self._attr_table.clear()
        for name_, type_, val_ in data.get("attrs", []):
            item = QTreeWidgetItem([name_, type_, val_])
            item.setForeground(2, QColor("#ce9178"))
            self._attr_table.addTopLevelItem(item)

        self._method_list.clear()
        for m in data.get("methods", []):
            self._method_list.addItem(m)

        self._docs.setPlainText(data.get("doc") or "(sem documentação)")

    def inspect_word(self, word: str):
        """Chamado pelo editor ao passar cursor sobre identificador."""
        if word and word != self._current_obj_name:
            self._search.setText(word)
            self._inspect()
