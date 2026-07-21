# CLAUDE.md — Orange Pi / GPIO IDE  
### Funcionalidades inspiradas no Thonny + Arduino IDE

> **Para o Claude Code.** Leia inteiro antes de qualquer alteração.
> Verifique sintaxe com `python -m ast ui/*.py core/*.py` após cada prompt.

---

## Estado atual — o que já funciona

- Arquivo `sem_titulo.py` criado ao iniciar (como Thonny/Arduino IDE)
- Sessão restaurada ao reabrir (último arquivo salvo em `QSettings`)
- Editor Python nativo: indent, autopair, highlight `OPi.GPIO`
- Verificar Ctrl+R: `py_compile` | Executar Ctrl+E: `sudo python3`
- Detecção automática de placas USB (VID:PID) via `BoardDetector`
- Seletor de placa e linguagem na statusbar
- Monitor serial com `pyserial`
- Painel inferior redimensionável por arraste
- Botão "PowerShell / bash" na sidebar abre terminal externo

---

## Regras absolutas

1. `QMessageBox(self)` + `WindowModal` — nunca estático
2. `blockSignals(True/False)` em `remove_tab()` — não remover
3. Sem `bold=True` em tokens do highlighter
4. Extensão padrão: `.py`
5. `hide()` antes de `deleteLater()` — evita janelas órfãs no Windows
6. Nunca `setParent(None)` — usar `removeWidget()` + `deleteLater()`
7. Threads → widgets via `pyqtSignal` — nunca direto

---

## Referência rápida

```python
# Logar no terminal
self._bottom.log("msg", "ok"|"err"|"info"|"muted"|"prompt"|"warn")
self._bottom.log_error("msg")       # → aba Erros
self._bottom._switch(0|1|2)         # Terminal|Erros|Serial

# Placa atual
board = self._statusbar.current_board
# board["id"] | board["label"] | board["lang"] | board["gpio_map"]

# Diretório do projeto
self._project_dir   # Path

# QSettings
self._settings.value("chave", default)
self._settings.setValue("chave", valor)
```

---

## PROMPT 1 — Shell Python interativo (REPL) ← Thonny

**Inspiração:** Thonny — Shell integrado com `>>>` que executa código linha a linha.
**Arquivos:** `ui/repl_panel.py` (criar), `ui/bottom_panel.py`, `ui/main_window.py`

```
Crie ui/repl_panel.py com um Shell Python interativo (REPL) embutido no painel inferior.

=== ui/repl_panel.py (criar do zero) ===

class ReplPanel(QWidget):
    """
    Shell Python interativo — como o Thonny Shell.
    Usa QProcess para rodar python3 -i (modo interativo) em background.
    Captura stdout/stderr e exibe no painel.
    Campo de input com histórico (setas ↑↓).
    Suporta:
      - Execução de expressões: 1 + 1 → 2
      - Import de módulos: import OPi.GPIO as GPIO
      - Multiline com ... (detecta bloco aberto)
      - Ctrl+C → interrompe
      - Ctrl+L → limpa tela
    Visual idêntico ao terminal já existente mas com prompt >>> e ...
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

        # Saída (QTextEdit somente leitura com estilo terminal)
        self._output = QTextEdit()
        self._output.setReadOnly(True)
        self._output.setStyleSheet(
            f"QTextEdit {{ background: {BG_BOTTOM}; color: {TERM_MUTED};"
            f" border: none; padding: 6px 12px; font-family: {FONT_MONO};"
            f" font-size: 11px; }}"
        )
        self._output.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        root.addWidget(self._output, 1)

        # Linha de input
        input_bar = QWidget()
        input_bar.setFixedHeight(28)
        input_bar.setStyleSheet(
            f"background: #0a0a0a; border-top: 1px solid #1e1e1e;"
        )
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
        self._input.installEventFilter(self)   # para capturar ↑↓

        il.addWidget(self._prompt_lbl)
        il.addWidget(self._input)
        root.addWidget(input_bar)

    def _start_python(self):
        """Inicia python3 -i (modo interativo) como QProcess."""
        import sys as _sys
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.readyRead.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.start(_sys.executable, ["-i", "-u"])
        self._write_output("Python Shell — digite código Python abaixo\n", TERM_MUTED)
        self._write_output("Ctrl+C interrompe  |  Ctrl+L limpa\n", TERM_MUTED)

    def _send_input(self):
        text = self._input.text()
        self._input.clear()
        if not text.strip() and not self._multiline_buffer:
            return

        # Histórico
        if text and (not self._history or self._history[0] != text):
            self._history.insert(0, text)
            if len(self._history) > 100:
                self._history.pop()
        self._hist_idx = 0

        # Exibe no output
        prompt = "..." if self._multiline_buffer else ">>>"
        self._write_output(f"{prompt} {text}\n", ACCENT)

        # Detecta bloco multiline (linha que termina em :)
        stripped = text.rstrip()
        if stripped.endswith(":") or self._multiline_buffer:
            self._multiline_buffer.append(text)
            if stripped == "" and self._multiline_buffer:
                # Linha vazia fecha bloco
                full = "\n".join(self._multiline_buffer) + "\n\n"
                self._multiline_buffer.clear()
                self._prompt_lbl.setText(">>>")
                self._send_to_proc(full)
            else:
                self._prompt_lbl.setText("...")
        else:
            self._send_to_proc(text + "\n")

    def _send_to_proc(self, text: str):
        if self._proc and self._proc.state() == QProcess.ProcessState.Running:
            self._proc.write(text.encode("utf-8"))

    def _on_output(self):
        data = self._proc.readAll().data().decode("utf-8", errors="replace")
        # Filtra prompts >>> e ... gerados pelo python -i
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
        """Captura ↑↓ para navegar no histórico."""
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
                self._send_to_proc("\x03")   # Ctrl+C → SIGINT
                return True
            if key == Qt.Key.Key_L and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self._output.clear()
                return True
        return super().eventFilter(obj, event)

    def run_code(self, code: str):
        """Executa código enviado pelo editor (Ctrl+E no REPL)."""
        self._write_output(f"# {code[:60]}...\n" if len(code) > 60 else f"# {code}\n", TERM_MUTED)
        self._send_to_proc(code + "\n")

    def restart(self):
        if self._proc:
            self._proc.kill()
        self._multiline_buffer.clear()
        self._prompt_lbl.setText(">>>")

=== ui/bottom_panel.py ===
- Importar ReplPanel: from ui.repl_panel import ReplPanel
- Adicionar aba "Shell" (índice 3):
    self._repl = ReplPanel(self)
    self._panels.append(self._repl)
    btn = self._make_ptab("Shell", active=False)
    btn.clicked.connect(lambda: self._switch(3))
    self._tabs[3] = btn
    tab_lay.addWidget(btn)
  Inserir self._repl no layout e setVisible(False) inicial

- Adicionar método público:
    def open_repl(self):
        self._switch(3)
        return self._repl

=== ui/main_window.py ===
- Adicionar atalho Ctrl+Shift+R → abre aba Shell e foca input
- Adicionar item menu Ferramentas: "Python Shell (REPL)  Ctrl+Shift+R"
- Opcionalmente: Ctrl+Enter no editor → envia seleção para o REPL
```

---

## PROMPT 2 — Painel de Variáveis ← Thonny

**Inspiração:** Thonny — "Variables" pane mostra variáveis locais/globais durante execução.
**Arquivos:** `ui/variables_panel.py` (criar), `ui/main_window.py`

```
Crie ui/variables_panel.py com painel de variáveis ao vivo.

=== ui/variables_panel.py (criar do zero) ===

class VariablesPanel(QWidget):
    """
    Exibe variáveis do escopo global/local do script em execução.
    Atualiza após cada execução completa via análise do output do pdb/exec.
    Visual: tabela de 3 colunas (Nome | Tipo | Valor), dark, monospace.
    Inspirado no painel de Variables do Thonny.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._vars: dict[str, tuple[str, str]] = {}   # nome → (tipo, valor)
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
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

        # Tabela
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

        # Nota inferior
        self._note = QLabel("Execute um script para ver variáveis")
        self._note.setStyleSheet("color: #333; font-size: 10px; padding: 4px 10px;")
        root.addWidget(self._note)

    refresh_requested = pyqtSignal()

    def update_vars(self, namespace: dict):
        """
        Recebe dicionário de variáveis e atualiza a tabela.
        Filtra: módulos, funções dunder, callables sem interesse.
        """
        SKIP_TYPES  = {"module", "builtin_function_or_method", "type"}
        SKIP_NAMES  = {"__builtins__", "__doc__", "__file__",
                       "__loader__", "__name__", "__package__", "__spec__"}
        self._table.clear()
        shown = 0

        for name, value in sorted(namespace.items()):
            if name in SKIP_NAMES or name.startswith("__"):
                continue
            type_name = type(value).__name__
            if type_name in SKIP_TYPES:
                continue

            # Formata valor legível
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

            # Colorir por tipo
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

=== ui/main_window.py ===

- Importar: from ui.variables_panel import VariablesPanel

- No _build_ui, criar painel como dock lateral direito OU aba no bottom_panel.
  Recomendação: aba no bottom_panel (mais simples, sem alterar layout):
    self._vars_panel = VariablesPanel()
    self._bottom.add_extra_tab("Variáveis", self._vars_panel)

- Adicionar método _cmd_capture_vars():
    def _cmd_capture_vars(self):
        """Executa o script e captura o namespace global resultante."""
        if not self._active or not self._active.endswith(".py"):
            return
        self._flush_editor_to_file(self._active)
        self._save_to_disk(self._active)
        src = self._project_dir / self._active

        # Executa em subprocesso e serializa namespace com json
        import subprocess, sys, json, tempfile
        wrapper = (
            f"import json, sys\n"
            f"exec(open(r'{src}').read())\n"
            f"ns = {{k: repr(v) for k, v in locals().items() if not k.startswith('__')}}\n"
            f"print('__VARS__' + json.dumps(ns))\n"
        )
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py',
                                          delete=False, encoding='utf-8') as f:
            f.write(wrapper)
            tmp = f.name

        result = subprocess.run([sys.executable, tmp],
                                capture_output=True, text=True, timeout=10)
        Path(tmp).unlink(missing_ok=True)

        for line in result.stdout.splitlines():
            if line.startswith("__VARS__"):
                try:
                    data = json.loads(line[8:])
                    # Converte repr strings de volta para display
                    self._vars_panel.update_vars(
                        {k: v for k, v in data.items()}
                    )
                    self._bottom.open_extra("Variáveis")
                except Exception:
                    pass
                break

- Conectar VariablesPanel.refresh_requested → _cmd_capture_vars
- Após execução completa (_on_runner_finished), chamar _cmd_capture_vars automaticamente
```

---

## PROMPT 3 — Inspetor de Objetos ← Thonny

**Inspiração:** Thonny — "Object Inspector" mostra atributos, métodos e docstring do objeto selecionado.
**Arquivos:** `ui/object_inspector.py` (criar), `ui/editor.py`, `ui/main_window.py`

```
Crie ui/object_inspector.py — painel que inspeciona objetos Python em tempo real.

=== ui/object_inspector.py (criar do zero) ===

class ObjectInspector(QWidget):
    """
    Inspeciona qualquer objeto Python digitado no campo de busca.
    Mostra: tipo, repr, docstring, atributos públicos e métodos.
    Ativa automaticamente quando o cursor do editor passa sobre um identificador.
    Inspirado no Object Inspector do Thonny.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_obj_name = ""
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Campo de busca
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
        self._search.setPlaceholderText("GPIO, Pin, list, ... qualquer objeto Python")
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

        # Abas: Resumo | Atributos | Métodos | Docs
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet("""
            QTabWidget::pane { border: none; background: #131313; }
            QTabBar::tab { background:#0e0e0e; color:#555; padding:4px 12px;
                           border-top:2px solid transparent; font-size:11px; }
            QTabBar::tab:selected { color:#ddd; border-top:2px solid #e8720c;
                                    background:#131313; }
        """)

        # Aba Resumo
        self._summary = QTextEdit()
        self._summary.setReadOnly(True)
        self._summary.setStyleSheet(
            "QTextEdit{background:#131313;color:#aaa;border:none;"
            "padding:8px;font-family:monospace;font-size:11px;}"
        )
        self._tabs.addTab(self._summary, "Resumo")

        # Aba Atributos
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

        # Aba Métodos
        self._method_list = QListWidget()
        self._method_list.setStyleSheet("""
            QListWidget { background:#131313; border:none; color:#dcdcaa;
                          font-size:11px; font-family:monospace; }
            QListWidget::item { padding:3px 8px; border-bottom:1px solid #1a1a1a; }
            QListWidget::item:selected { background:#264f78; color:#fff; }
        """)
        self._tabs.addTab(self._method_list, "Métodos")

        # Aba Docs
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

        # Executa em subprocesso para inspecionar o objeto
        import subprocess, sys, json
        code = f"""
import json, inspect, sys
try:
    obj = eval("{name}")
    result = {{
        "type": type(obj).__name__,
        "module": getattr(type(obj), "__module__", ""),
        "repr": repr(obj)[:200],
        "doc": (inspect.getdoc(obj) or "")[:500],
        "attrs": [],
        "methods": [],
    }}
    for attr in sorted(dir(obj)):
        if attr.startswith("__") and attr.endswith("__"):
            continue
        try:
            val = getattr(obj, attr)
            if callable(val):
                sig = ""
                try: sig = str(inspect.signature(val))
                except: pass
                result["methods"].append(attr + sig)
            else:
                result["attrs"].append([attr, type(val).__name__, repr(val)[:60]])
        except Exception:
            pass
    print(json.dumps(result))
except Exception as e:
    print(json.dumps({{"error": str(e)}}))
"""
        try:
            r = subprocess.run([sys.executable, "-c", code],
                               capture_output=True, text=True, timeout=5)
            data = json.loads(r.stdout.strip())
        except Exception as e:
            self._summary.setPlainText(f"Erro: {e}")
            return

        if "error" in data:
            self._summary.setPlainText(f"Erro ao inspecionar '{name}':\n{data['error']}")
            return

        # Resumo
        summary = (
            f"Nome:    {name}\n"
            f"Tipo:    {data['type']}\n"
            f"Módulo:  {data['module']}\n"
            f"repr:    {data['repr']}\n"
        )
        self._summary.setPlainText(summary)

        # Atributos
        self._attr_table.clear()
        for name_, type_, val_ in data["attrs"]:
            item = QTreeWidgetItem([name_, type_, val_])
            item.setForeground(2, QColor("#ce9178"))
            self._attr_table.addTopLevelItem(item)

        # Métodos
        self._method_list.clear()
        for m in data["methods"]:
            self._method_list.addItem(m)

        # Docs
        self._docs.setPlainText(data["doc"] or "(sem documentação)")

    def inspect_word(self, word: str):
        """Chamado pelo editor ao passar cursor sobre identificador."""
        if word and word != self._current_obj_name:
            self._search.setText(word)
            self._inspect()

=== ui/main_window.py ===
- Importar ObjectInspector
- Adicionar como aba extra no bottom_panel:
    self._obj_inspector = ObjectInspector()
    self._bottom.add_extra_tab("Inspetor", self._obj_inspector)
- No editor, conectar hover sobre palavra → obj_inspector.inspect_word(word)
  (usar QToolTip com delay ou mouseReleaseEvent + re.match de identificador)
- Atalho Ctrl+I → focar ObjectInspector e inspecionar palavra sob cursor
```

---

## PROMPT 4 — Highlight de variáveis (Thonny-style)

**Inspiração:** Thonny — ao clicar em uma variável, destaca todas as ocorrências no arquivo.
**Arquivo:** `ui/editor.py`

```
Em ui/editor.py, na classe CodeEditor:

1. No método mousePressEvent (ou _on_cursor_moved):
   Ao clicar numa palavra, extrair o identificador sob o cursor
   e chamar highlight_all_occurrences(word) para marcá-las.

2. highlight_all_occurrences(word: str) já existe (implementado antes).
   Garantir que usa fundo #264f78 (azul de seleção) para as ocorrências
   e #1a3a5a (mais escuro) para a instância atual.

3. Adicionar método word_under_cursor() -> str:
   cur = self.textCursor()
   cur.select(QTextCursor.SelectionType.WordUnderCursor)
   word = cur.selectedText().strip()
   return word if word.isidentifier() else ""

4. Conectar no _on_cursor_moved():
   word = self.word_under_cursor()
   if word and len(word) > 1:
       count = self.highlight_occurrences(word)
       self.cursorPositionChanged_signal.emit(
           self.textCursor().blockNumber() + 1,
           self.textCursor().columnNumber() + 1,
       )

5. Ao mover cursor para palavra diferente, limpa highlights antigos:
   self.setExtraSelections([linha_atual])   # mantém só highlight de linha
```

---

## PROMPT 5 — Navegador de arquivos da placa (MicroPython) ← Thonny

**Inspiração:** Thonny — "Files" pane mostra arquivos locais E arquivos na placa MicroPython.
**Arquivos:** `ui/file_browser.py` (criar), `ui/main_window.py`

```
Crie ui/file_browser.py com navegador de arquivos local + remoto (placa).

=== ui/file_browser.py (criar do zero) ===

class FileBrowser(QWidget):
    """
    Navegador de arquivos em duas seções (como Thonny):
    - ESTE COMPUTADOR: ~/programas/ (local)
    - DISPOSITIVO:     arquivos na placa MicroPython via mpremote

    Ações: duplo-clique abre localmente, menu contexto tem Upload/Download.
    """

    file_open     = pyqtSignal(str)   # abre arquivo local
    file_upload   = pyqtSignal(str)   # envia arquivo para placa
    file_download = pyqtSignal(str)   # baixa arquivo da placa

    def __init__(self, project_dir: Path, port_fn=None, parent=None):
        """
        project_dir: Path local
        port_fn: callable que retorna a porta serial atual (str)
        """
        super().__init__(parent)
        self._project_dir = project_dir
        self._get_port    = port_fn or (lambda: "")
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # === SEÇÃO LOCAL ===
        local_hdr = self._make_header("📁 Este Computador")
        root.addWidget(local_hdr)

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

        # === SEÇÃO REMOTA ===
        remote_hdr = self._make_header("🔌 Dispositivo (MicroPython)")
        root.addWidget(remote_hdr)

        # Barra de controle remoto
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
            icon_map = {".py":"🐍 ", ".c":"⚙ ", ".h":"📎 ",
                        ".json":"📋 ", ".md":"📄 ", ".txt":"📄 ", ".ino":"🔵 "}
            entries = sorted(self._project_dir.iterdir(),
                             key=lambda p: (p.is_dir(), p.name.lower()))
            for p in entries:
                if p.name.startswith("."): continue
                icon = "📁 " if p.is_dir() else icon_map.get(p.suffix.lower(), "📄 ")
                item = QTreeWidgetItem([f"{icon}{p.name}"])
                item.setData(0, Qt.ItemDataRole.UserRole, str(p))
                color = "#e8720c" if p.suffix == ".py" else (
                        "#9cdcfe" if p.suffix in (".h",) else "#aaa")
                item.setForeground(0, QColor(color))
                self._local_tree.addTopLevelItem(item)
        except Exception:
            pass

    def refresh_remote(self):
        """Lista arquivos da placa via mpremote ls."""
        port = self._get_port()
        if not port:
            self._status_lbl.setText("Sem porta serial")
            return
        import subprocess, sys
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
                if not line or line.startswith("ls"): continue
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
        if not item: return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        menu = self._dark_menu()
        act_open   = menu.addAction("Abrir")
        act_upload = menu.addAction("Enviar para placa →")
        menu.addSeparator()
        act_del    = menu.addAction("Excluir")
        action = menu.exec(self._local_tree.viewport().mapToGlobal(pos))
        if action == act_open and Path(path).is_file():
            self.file_open.emit(path)
        elif action == act_upload:
            self.file_upload.emit(path)
        elif action == act_del:
            if Path(path).exists(): Path(path).unlink()
            self.refresh_local()

    def _remote_context(self, pos):
        item = self._remote_tree.itemAt(pos)
        if not item: return
        remote_name = item.data(0, Qt.ItemDataRole.UserRole)
        menu = self._dark_menu()
        act_dl = menu.addAction("← Baixar para computador")
        act_del = menu.addAction("Excluir da placa")
        action = menu.exec(self._remote_tree.viewport().mapToGlobal(pos))
        if action == act_dl:
            self.file_download.emit(remote_name)
        elif action == act_del:
            port = self._get_port()
            if port:
                import subprocess
                subprocess.run(
                    ["mpremote", f"connect={port}", "rm", f":{remote_name}"],
                    timeout=5, capture_output=True
                )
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

=== ui/main_window.py ===
- Importar FileBrowser
- Criar self._file_browser e conectar sinais:
    self._file_browser = FileBrowser(
        self._project_dir,
        port_fn=lambda: self._settings.value("serial/port", ""),
    )
    self._file_browser.file_open.connect(self._open_file_by_path)
    self._file_browser.file_upload.connect(self._cmd_upload_path)
    self._file_browser.file_download.connect(self._cmd_download_from_board)

- Colocar como QDockWidget lateral (direita) OU como segunda aba da sidebar.
  Opção mais simples: adicionar ao splitter como terceiro painel (oculto por padrão).
- Atalho: Ctrl+Shift+B → toggle visibilidade do FileBrowser
```

---

## PROMPT 6 — Erros com destaque de linha ← Thonny

**Inspiração:** Thonny — ao ocorrer erro, destaca a linha exata no editor com fundo vermelho.
**Arquivo:** `ui/editor.py`, `ui/main_window.py`

```
Em ui/editor.py, adicionar método highlight_error_line(line: int):

    def highlight_error_line(self, line: int):
        """Destaca linha de erro em vermelho escuro (como Thonny)."""
        block = self.document().findBlockByLineNumber(line - 1)
        if not block.isValid():
            return
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor("#3a0000"))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        cur = QTextCursor(block)
        cur.clearSelection()
        sel.cursor = cur
        # Merge com highlights de busca existentes
        existing = [s for s in self.extraSelections()
                    if s.format.background().color() != QColor("#3a0000")]
        self.setExtraSelections(existing + [sel])
        # Rola para a linha
        self.setTextCursor(cur)
        self.centerCursor()

Em ui/main_window.py:

- Em _verify_python(), após logar erros, parsear o número de linha:
    import re
    for line in error_output.splitlines():
        m = re.search(r'line (\d+)', line)
        if m:
            self._editor.highlight_error_line(int(m.group(1)))
            break

- Em _on_runner_finished(rc), se rc != 0:
    (o ScriptRunner já emite os erros via on_output — parsear ali)

- Limpar highlight de erro ao verificar novamente (Ctrl+R):
    self._editor.setExtraSelections([])   # limpa antes de nova verificação
```

---

## PROMPT 7 — Execução passo a passo ← Thonny Debugger

**Inspiração:** Thonny — debugger educacional que executa uma linha por vez, destacando-a.
**Arquivos:** `ui/step_debugger.py` (criar), `ui/editor.py`, `ui/main_window.py`

```
Crie ui/step_debugger.py com execução passo a passo via settrace.

=== ui/step_debugger.py ===

class StepDebugger(QWidget):
    """
    Debugger de linha em linha (como Thonny).
    Usa sys.settrace via subprocesso com comunicação por JSON em stdin/stdout.
    
    Protocolo:
      IDE → subprocesso: {"cmd": "step"|"continue"|"stop"}
      subprocesso → IDE: {"line": N, "locals": {...}, "file": "..."}
    
    A cada "step", o editor destaca a linha atual em azul.
    O painel de variáveis é atualizado com os locais da linha.
    """

    line_reached   = pyqtSignal(int)          # linha atual
    vars_updated   = pyqtSignal(dict)         # namespace local
    debug_finished = pyqtSignal(int)          # return code

    BTN_STYLE = (
        "QPushButton{background:#1e1e1e;border:1px solid #333;color:#888;"
        "border-radius:3px;padding:3px 10px;font-size:11px;}"
        "QPushButton:hover{background:#252525;color:#fff;}"
        "QPushButton:disabled{color:#333;}"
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
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra de controle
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

        self._btn_start.clicked.connect(self.start_debug)
        self._btn_step.clicked.connect(lambda: self._send_cmd("step"))
        self._btn_step_in.clicked.connect(lambda: self._send_cmd("step_in"))
        self._btn_continue.clicked.connect(lambda: self._send_cmd("continue"))
        self._btn_stop.clicked.connect(self.stop_debug)

        self._set_buttons_enabled(False)
        root.addWidget(ctrl)

        # Output do debugger
        self._output = QTextEdit()
        self._output.setReadOnly(True)
        self._output.setStyleSheet(
            f"QTextEdit{{background:#0e0e0e;color:#888;border:none;"
            f"padding:6px 12px;font-family:monospace;font-size:11px;}}"
        )
        root.addWidget(self._output, 1)

    def start_debug(self, script_path: str | None = None):
        if not script_path:
            return
        self.stop_debug()

        # Script wrapper que usa bdb/settrace para comunicação por JSON
        wrapper_code = f'''
import sys, json, bdb, traceback

class StepTracer(bdb.Bdb):
    def user_line(self, frame):
        info = {{
            "line": frame.f_lineno,
            "file": frame.f_code.co_filename,
            "locals": {{k: repr(v)[:60] for k, v in frame.f_locals.items()
                       if not k.startswith("__")}}
        }}
        print("__STEP__" + json.dumps(info), flush=True)
        cmd = sys.stdin.readline().strip()
        if cmd == "stop":
            self.set_quit()
        elif cmd == "continue":
            self.set_continue()
        # "step" = próxima linha automaticamente (default do Bdb)

tracer = StepTracer()
try:
    tracer.run(open({repr(script_path)}).read(), {{"__file__": {repr(script_path)}}})
except bdb.BdbQuit:
    pass
except Exception:
    traceback.print_exc()
print("__DONE__0", flush=True)
'''
        import sys as _sys
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.readyReadStandardOutput.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.start(_sys.executable, ["-c", wrapper_code])
        self._running = True
        self._set_buttons_enabled(True)
        self._btn_start.setEnabled(False)
        self._log("Debugger iniciado — clique '→ Próximo' para avançar")

    def _on_output(self):
        import json
        data = self._proc.readAll().data().decode("utf-8", errors="replace")
        for line in data.splitlines():
            if line.startswith("__STEP__"):
                try:
                    info = json.loads(line[8:])
                    self._line_lbl.setText(f"Linha {info['line']}")
                    self.line_reached.emit(info["line"])
                    self.vars_updated.emit(info["locals"])
                    self._log(f"→ Linha {info['line']}", "#5aaaee")
                except Exception:
                    pass
            elif line.startswith("__DONE__"):
                pass
            elif line:
                self._log(line, "#e87060")

    def _on_finished(self, code):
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
        if self._proc:
            self._send_cmd("stop")
            self._proc.kill()
            self._proc = None
        self._running = False
        self._set_buttons_enabled(False)
        self._btn_start.setEnabled(True)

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

=== ui/editor.py — adicionar método ===

    def highlight_debug_line(self, line: int, color: str = "#1a2a4a"):
        """Destaca linha atual do debugger em azul escuro."""
        block = self.document().findBlockByLineNumber(line - 1)
        if not block.isValid():
            return
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(color))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        cur = QTextCursor(block)
        cur.clearSelection()
        sel.cursor = cur
        self.setExtraSelections([sel])
        self.setTextCursor(cur)
        self.centerCursor()

    def clear_debug_highlight(self):
        self.setExtraSelections([])

=== ui/main_window.py ===
- Importar StepDebugger
- Adicionar como aba no bottom_panel: "Depurador"
- Conectar:
    debugger.line_reached.connect(self._editor.highlight_debug_line)
    debugger.vars_updated → self._vars_panel.update_vars (se P2 implementado)
    debugger.debug_finished.connect(self._editor.clear_debug_highlight)
- _cmd_debug() chama debugger.start_debug(str(self._project_dir / self._active))
- Atalho: F5 inicia debug | F10 próximo passo
```

---

## Verificação após cada prompt

```bash
python -m ast ui/repl_panel.py ui/variables_panel.py \
             ui/object_inspector.py ui/file_browser.py \
             ui/step_debugger.py ui/editor.py ui/main_window.py
python main.py
```
