# Otimizações Possíveis — Alpha IDE
> Criado em: 2026-09-02 | Baseado nas Tarefas 1–81

Cada item descreve o problema, o impacto estimado e a mudança mínima necessária.
Prioridade: 🔴 Alta · 🟡 Média · 🟢 Baixa

---

## 🔴 1. BOOTSTART Dinâmico Sem Hardware Conectado

**Problema:** Se o usuário compila (`Ctrl+R`) sem o PIC em modo bootloader, `_pic_hid_bootstart = 0` e o fallback `0x62C0` é usado. Se o bootloader real tiver um BOOTSTART diferente (versão diferente, cristal diferente), o hex pode ultrapassar o limite sem aviso.

**Solução:** Persistir o último BOOTSTART lido em `QSettings` e recarregar na inicialização:

```python
# em _on_hid_boot_start():
self._settings.setValue("pic/hid_bootstart", boot_start)

# em __init__():
saved = int(self._settings.value("pic/hid_bootstart", 0) or 0)
self._pic_hid_bootstart = saved
```

Custo: 3 linhas. Impacto: compilação correta mesmo sem hardware conectado.

---

## 🔴 2. Compilação XC8 Não-Bloqueante (QThread)

**Problema:** `_verify_xc8()` usa `subprocess.run(..., timeout=60)` na thread da UI. Se o XC8 demorar ou travar, a janela congela.

**Solução:** Mover para `QThread` com o mesmo padrão de `MikroeHidUploaderThread`:

```python
class Xc8CompilerThread(QThread):
    log_line   = pyqtSignal(str, str)
    finished_compile = pyqtSignal(int, str)  # (rc, hex_path)

    def run(self):
        result = subprocess.run(self._cmd, ...)
        self.finished_compile.emit(result.returncode, str(self._out_hex))
```

Custo: ~60 linhas. Impacto: UI nunca trava durante compilação.

---

## 🔴 3. Limite de Linhas no Terminal (Log Overflow)

**Problema:** O `TerminalOutput` (`QPlainTextEdit`) acumula todas as linhas sem limite. Sessões longas com saída serial volumosa ou muitas compilações fazem o widget crescer indefinidamente, aumentando uso de memória e desacelerando scroll.

**Solução:**

```python
# em TerminalOutput.log():
MAX_LINES = 2000
doc = self.document()
if doc.blockCount() > MAX_LINES:
    cursor = QTextCursor(doc.begin())
    cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
    cursor.removeSelectedText()
    cursor.deleteChar()   # remove o \n
```

Custo: 5 linhas. Impacto: uso de memória estável em sessões longas.

---

## 🟡 4. Regras de Highlight Compiladas Uma Vez (Cache de Classe)

**Problema:** `PythonHighlighter` e `CHighlighter` em `ui/editor.py` reconstroem as regras (listas de `QRegularExpression` + `QTextCharFormat`) a cada instância. Em projetos com muitas abas, cada aba cria seu próprio highlighter — o custo de compilação de regex se repete.

**Solução:** Usar variáveis de classe para cache:

```python
class PythonHighlighter(QSyntaxHighlighter):
    _RULES: list | None = None  # cache compartilhado entre instâncias

    @classmethod
    def _build_rules(cls):
        if cls._RULES is None:
            cls._RULES = [...]   # compilar QRegularExpression aqui
        return cls._RULES
```

Custo: refatoração de ~30 linhas. Impacto: abertura de múltiplas abas mais rápida.

---

## 🟡 5. Atualização Parcial da Sidebar (Evitar Rebuild Total)

**Problema:** `Sidebar.set_files()` destroi e recria todos os `FileItem` widgets sempre que um arquivo é aberto ou o foco muda. Com 10 abas abertas, isso gera cintilação (flicker) visível e pressão no GC do Qt.

**Solução:** Atualizar apenas o estado `active` dos itens existentes; adicionar/remover só os que mudaram:

```python
def set_files(self, names: list[str], active: str):
    current = {item.filename for item in self._items}
    new_set  = set(names)
    for removed in current - new_set:
        self._remove_item(removed)
    for added in new_set - current:
        self._add_item(added)
    for item in self._items:
        item.set_active(item.filename == active)
```

Custo: ~40 linhas. Impacto: zero flicker ao trocar de aba.

---

## 🟡 6. `alphaide.json` Como Fonte de Placa na Compilação

**Problema:** A placa alvo durante `Ctrl+R` vem de `self._statusbar.current_board`, que depende do que o usuário selecionou na UI. Se o usuário abrir um projeto de PIC mas a statusbar mostrar ESP32 (estado residual), o compilador errado será chamado.

**Solução:** Ao abrir um projeto, ler `alphaide.json` e forçar a placa correspondente:

```python
def _open_project_dir(self, project_dir: Path):
    meta_path = project_dir / "alphaide.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        board_id = meta.get("placa", "")
        if board_id:
            self._statusbar.set_board(board_id)
```

Custo: ~10 linhas. Impacto: compilação sempre usa a placa correta, independente do estado da UI.

---

## 🟡 7. `build/` nos Intermediários do XC8

**Problema:** O XC8 escreve `.p1`, `.o`, `.elf`, `.s`, etc. no mesmo diretório do `.c`. A Tarefa 81 criou o conceito de `build/`, mas a flag `cwd=src.parent` faz o XC8 escrever tudo na raiz do projeto.

**Solução:** Passar flags de saída explícitas para separar intermediários:

```python
build_dir = src.parent / "build"
build_dir.mkdir(exist_ok=True)
cmd = [xc8, f"-mcpu={mcu}", _mrom_flag,
       str(src), "-o", str(out_hex),
       f"--outdir={build_dir}"]
```

Verificar flags disponíveis: `xc8-cc --help | grep outdir`.
Custo: 3 linhas + verificação de flag. Impacto: pasta do projeto limpa após compilação.

---

## 🟡 8. Timeout Configurável no Upload HID

**Problema:** `open_dev(VENDOR_ID, PRODUCT_ID, timeout_s=8.0)` em `core/mikroe_uhb/hid/generic.py` tem timeout fixo de 8 segundos. Em computadores lentos ou com USB Hub, o bootloader pode levar mais tempo para enumerar.

**Solução:** Expor como parâmetro em `MikroeHidUploaderThread`:

```python
class MikroeHidUploaderThread(QThread):
    def __init__(self, hex_path: Path, connect_timeout: float = 10.0, parent=None):
        ...
        self._connect_timeout = connect_timeout
```

E permitir configurar via `settings_dialog.py`. Custo: 5 linhas.

---

## 🟢 9. Validar `alphaide.json` Antes de Sobrescrever

**Problema:** Ao criar um novo projeto com nome igual a um existente, a IDE pergunta antes de sobrescrever — mas só se a pasta não estiver vazia. Se a pasta existe mas está vazia (criação parcial anterior), não pergunta.

**Solução:** Checar existência da pasta independente do conteúdo:

```python
if folder_path.exists():   # não: `and any(folder_path.iterdir())`
    ...perguntar...
```

Custo: 1 caractere removido. Impacto: nunca sobrescreve silenciosamente.

---

## 🟢 10. Remover `PicMikroeHidUploader` Legado de `core/uploader.py`

**Problema:** `PicMikroeHidUploader` (baseado em `threading.Thread`) ainda existe em `core/uploader.py` mas não é mais chamado — foi substituído por `MikroeHidUploaderThread` (QThread) na Tarefa 80. O código morto aumenta o tamanho do módulo e pode confundir.

**Solução:** Remover a classe `PicMikroeHidUploader` de `core/uploader.py`. Antes, confirmar via grep que não há mais nenhuma importação dela.

```bash
grep -r "PicMikroeHidUploader" --include="*.py"
```

Custo: deletar ~115 linhas. Impacto: código mais limpo.

---

## 🟢 11. `SketchbookPanel.set_project_dir()` Chamado Após Mudança de Settings

**Problema:** Se o usuário muda o diretório de projetos em Configurações, o `SketchbookPanel` na sidebar não atualiza — continua mostrando o diretório antigo até reiniciar a IDE.

**Solução:** Em `_cmd_settings()` de `main_window.py`, notificar a sidebar:

```python
self._sidebar._sketchbook.set_project_dir(self._project_dir)
self._sidebar._sketchbook.refresh()
```

Custo: 2 linhas. Impacto: sketchbook sempre sincronizado com as configurações.

---

## Resumo por Esforço

| # | Esforço | Prioridade | O que muda |
|---|---------|------------|------------|
| 1 | 3 linhas | 🔴 | Persiste BOOTSTART entre sessões |
| 9 | 1 mudança | 🟢 | Proteção de sobrescrita mais rigorosa |
| 11 | 2 linhas | 🟢 | Sketchbook sincroniza com settings |
| 3 | 5 linhas | 🔴 | Terminal não vaza memória |
| 8 | 5 linhas | 🟡 | Timeout HID configurável |
| 6 | 10 linhas | 🟡 | alphaide.json define a placa no Ctrl+R |
| 2 | ~60 linhas | 🔴 | Compilação não trava a UI |
| 4 | ~30 linhas | 🟡 | Highlight mais rápido em múltiplas abas |
| 5 | ~40 linhas | 🟡 | Sidebar sem flicker |
| 7 | 3 + teste | 🟡 | Intermediários em build/ |
| 10 | 115 deletar | 🟢 | Remove código morto |
