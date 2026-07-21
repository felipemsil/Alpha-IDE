# Status Atual — Wolf Pi 0 GPIO IDE
> Gerado em: 2026-07-21 | Para agentes de IA continuarem o desenvolvimento

---

## 1. Visão Geral do Projeto

IDE desktop Python/PyQt6 inspirada no **Arduino IDE 2.x**, voltada para programação de GPIO em:
- **Orange Pi 4 Pro** (SBC Linux, linguagem Python, OPi.GPIO)
- **Raspberry Pi Pico / Pico 2** (MicroPython)
- **ESP32 / ESP32-S3 / ESP32-C3** (C via ESP-IDF ou MicroPython)
- **Arduino UNO R4 WiFi** (C via arduino-cli)
- **PIC18F4550** (C via XC8/mikroC PRO + bootloader USB CDC)

**Ponto de entrada:** `main.py` → instancia `QApplication` → `MainWindow`

**Paleta de cores:**
- `ACCENT = #e8720c` (laranja)
- `BG_APP = #1a1a1a`
- `BG_EDITOR = #1e1e1e`
- `BG_BOTTOM = #0d0d0d`

---

## 2. Estrutura de Arquivos (atualizada)

```
orangepi_ide/
├── main.py                    ← ponto de entrada
├── requirements.txt           ← PyQt6, pyserial, black, pyflakes, mpremote, esptool
├── CLAUDE.md                  ← instruções para o agente
├── statusatual.md             ← este arquivo
│
├── core/
│   ├── theme.py               ← paleta de cores e QSS global
│   ├── files.py               ← FileEntry, tokens Python/C, default_files()
│   ├── icons.py               ← ícones SVG QSvgRenderer 60px/3×DPI
│   ├── gpio_env.py            ← TEMPLATES{}, ScriptRunner, check_dependencies()
│   ├── board_detector.py      ← detecção USB VID:PID automática (QTimer polling 2s)
│   ├── snippets.py            ← SNIPPETS{} e GPIO_COMPLETIONS
│   ├── uploader.py            ← factory get_uploader() + uploaders por placa
│   ├── pic_uploader.py        ← PicUploader: parse Intel HEX + upload USB CDC
│   ├── formatter.py           ← autoformatação com black
│   ├── session.py             ← persistência de sessão
│   └── gpio_reader.py         ← leitura de estado GPIO
│
└── ui/
    ├── main_window.py         ← MainWindow — orquestra tudo
    ├── menubar.py             ← QMenuBar dark
    ├── toolbar.py             ← ToolbarButton SVG
    ├── sidebar.py             ← Recentes + botão Terminal externo
    ├── tabbar.py              ← Abas com borda laranja
    ├── editor.py              ← CodeEditor + PythonHighlighter + CHighlighter
    ├── bottom_panel.py        ← Terminal / Erros / Saída Serial / Shell + extras
    ├── statusbar.py           ← Placa + Linguagem + Cursor
    ├── new_project_dialog.py  ← Diálogo de criação de projeto
    ├── settings_dialog.py     ← Configurações (porta serial, diretório)
    ├── find_bar.py            ← Barra de busca Ctrl+F
    ├── board_manager.py       ← Gerenciador de placas/ferramentas (PROMPT 1)
    ├── library_manager.py     ← Gerenciador de bibliotecas pip (PROMPT 2)
    ├── serial_plotter.py      ← Plotter serial em tempo real (PROMPT 3)
    ├── debugger_panel.py      ← Painel pdb debugger (PROMPT 5)
    ├── sketchbook_panel.py    ← Painel de projetos (PROMPT 6)
    ├── autocomplete.py        ← CompletionPopup com API docs (PROMPT 7)
    ├── repl_panel.py          ← Shell Python interativo (Thonny-style)
    ├── gpio_map_window.py     ← Mapa visual de pinos GPIO
    ├── gpio_monitor_panel.py  ← Monitor de estado GPIO em tempo real
    ├── session_panel.py       ← Painel de sessões
    ├── variables_panel.py     ← Painel de variáveis
    ├── object_inspector.py    ← Inspetor de objetos
    ├── file_browser.py        ← Navegador de arquivos
    └── step_debugger.py       ← Debugger passo-a-passo
```

---

## 3. Placas Suportadas (completo)

| ID | Label | Chip | Linguagem | GPIO Map | Upload |
|----|-------|------|-----------|----------|--------|
| `orangepi4pro` | Orange Pi 4 Pro | RK3399 | Python | ✅ | SSH/local (Ctrl+E) |
| `rpi_pico` | Raspberry Pi Pico | RP2040 | Python | ❌ | mpremote |
| `rpi_pico2` | Raspberry Pi Pico 2 | RP2350 | Python | ❌ | mpremote |
| `esp32` | ESP32 | Xtensa LX6 | C | ❌ | arduino-cli |
| `esp32s3` | ESP32-S3 | Xtensa LX7 | C | ❌ | arduino-cli |
| `esp32c3` | ESP32-C3 | RISC-V | C | ❌ | arduino-cli |
| `arduino_r4_wifi` | Arduino UNO R4 WiFi | RA4M1+ESP32-S3 | C | ❌ | arduino-cli |
| `pic18f4550` | PIC18F4550 | PIC18F | C | ❌ | PicUploader (USB CDC) |

---

## 4. O Que Já Foi Implementado

### 4.1 Núcleo (`core/`)

#### `core/gpio_env.py` — Ambiente GPIO
- `TEMPLATES{}` com 15+ templates prontos:
  - Orange Pi: `blink_led`, `multi_led`, `button_led`, `pwm_fade`, `gpio_read_all`, `event_detect`
  - ESP32: `esp32_blink` (C/ESP-IDF), `esp32_gpio_read`, `esp32_micropython`, `esp32_wifi`
  - Arduino R4: `r4_blink`, `r4_led_matrix`, `r4_wifi_connect`, `r4_rtc`, `r4_dac`
  - PIC18: `pic18_blink`, `pic18_gpio`, `pic18_usb_cdc`, `pic18_interrupts`
- `ScriptRunner`: executa scripts Python em subprocesso com stdout capturado em tempo real via thread daemon
- `check_dependencies()`: verifica python3, OPi.GPIO, OrangePi.GPIO
- `new_file_stub()`: gera stub de arquivo Python

#### `core/board_detector.py` — Detecção USB
- Polling QTimer a cada 2 segundos via `serial.tools.list_ports`
- Mapa VID:PID com 15+ entradas cobrindo Pico, ESP32, Arduino R4 WiFi, PIC18F4550, Orange Pi (CH340/CP2102/FTDI)
- Sinais: `board_connected(dict, port)`, `board_disconnected(dict)`, `scan_done(dict)`, `pyserial_missing()`

#### `core/uploader.py` — Factory de upload
- `_BaseUploader`: contrato `upload()` + `_run_cmd()` com captura de saída linha a linha
- `MpremoteUploader`: `.py → :main.py` via `mpremote connect=PORT cp ...`
- `EsptoolFlasher`: apaga flash ESP32 via `esptool.py erase_flash`
- `ArduinoCliUploader`: compila e faz upload via `arduino-cli compile/upload --fqbn`
  - FQBN_MAP para esp32/esp32s3/esp32c3/rpi_pico/arduino_r4_wifi
- `PicHexUploader`: delega para `PicUploader` se `.hex`, orienta usuário se `.c`
- `get_uploader(board_id, path, port, on_output, on_finish)`: factory pública

#### `core/pic_uploader.py` — Upload PIC18F4550
- `find_bootloader_port()`: busca porta COM pelo VID 04D8
- `parse_hex(path, app_start=0x2000)`: parse completo Intel HEX com checksum, endereçamento estendido, filtragem da região do bootloader
- `PicUploader.upload()`: thread daemon — abre serial 115200, envia blocos (addr 4B + len 1B + data), aguarda ACK `"OK\r\n"`, envia `BOOT\r\n`, exibe barra de progresso
- CLI standalone: `python core/pic_uploader.py firmware.hex --port COM7`

#### `core/formatter.py`
- Autoformatação com `black` via subprocess

#### `core/session.py`
- Persistência de estado da sessão

#### `core/snippets.py`
- `SNIPPETS{}`: snippets expansíveis via Tab (for, while, def, class, GPIO setup, etc.)
- `GPIO_COMPLETIONS`: lista de completions para autocomplete

### 4.2 Interface (`ui/`)

#### `ui/main_window.py` — Janela Principal
- `MainWindow(QMainWindow)` — orquestra todos os widgets
- **Estado:** `_files: dict[str, FileEntry]`, `_open_tabs: list[str]`, `_active: str`
- **Diretório de projeto:** `~/programas` (configurável via QSettings)
- **Recentes:** lista de até 10 caminhos (json em QSettings)
- **Autosave:** QTimer a cada 10 min com badge na toolbar
- **`_build_ui()`:** monta menubar → toolbar → splitter(sidebar+editor) → bottom_panel → statusbar
- **`_connect_signals()`:** conecta toolbar, menubar, tabbar, sidebar, editor, statusbar, detector
- **`_RunnerBridge`:** QObject com `output_ready(str, str)` e `finished(int)` para passar saída de threads para o main thread
- **`NewFileDialog`:** modal customizado para criar novo arquivo
- **Comandos:**
  - `_cmd_new_file()`: dialog → cria FileEntry → salva em disco
  - `_cmd_open_file()`: QFileDialog → carrega conteúdo → abre aba
  - `_cmd_save()` / `_cmd_save_all()`: flush editor → disco
  - `_cmd_close_tab_named(name)`: `blockSignals(True/False)` ao redor de `remove_tab()`
  - `_cmd_rename_file(name)`: QInputDialog → renomeia dict + disco
  - `_cmd_verify()`: py_compile (Python) ou gcc -lwiringPi (C)
  - `_cmd_run_script()`: ScriptRunner com sudo
  - `_cmd_open_template(key)`: abre template do TEMPLATES{}
  - `_cmd_pic_upload_hex()`: seleciona .hex → get_uploader("pic18f4550")
  - `_cmd_pic_check_tools()`: verifica xc8-cc, pk2cmd, pk3cmd, ipecmd, pyserial
- **`_show_new_project_dialog()`:** exibe `NewProjectDialog` ao iniciar sem arquivo salvo
- **`_restore_last_file(path)`:** restaura MCU e linguagem associados ao arquivo (via QSettings hash MD5)
- **`closeEvent()`:** salva sessão, pergunta sobre arquivos modificados

#### `ui/editor.py` — Editor de Código
- `CodeEditor(QPlainTextEdit)` com:
  - **Fontes:** SF Mono → Cascadia Code → Fira Code → Consolas → etc.
  - **Highlight:** `PythonHighlighter` (keywords, builtins, GPIO, strings tri-quoted) e `CHighlighter` (C/Arduino)
  - **LineNumberArea:** números de linha com breakpoints (●) e debug line (fundo amarelo)
  - **Teclas inteligentes:**
    - Tab: indent / expand snippet
    - Shift+Tab: dedent
    - Enter: smart indent (mantém indentação + extra após `:`)
    - Ctrl+D: duplicar linha
    - `()[]{}'"`: auto-pair e skip-closer
    - Backspace: apaga par se cursor estiver entre par vazio
  - **Breakpoints:** `toggle_breakpoint(line)`, `set_breakpoint(line)`, `clear_breakpoints()` — armazenados em `set[int]`
  - **Debug highlight:** `highlight_current_debug_line(line)` — fundo amarelo escuro #3a3000
  - **Goto:** `go_to_line(n)` — navega e centraliza
  - **Busca:** `find()`, `replace_current()`, `replace_all()`, `highlight_occurrences()`
  - **Lint highlight:** `highlight_lint_issues(issues)` — fundo vermelho/amarelo por severity
  - **Identifier highlight:** `highlight_all_occurrences(word)` — fundo azul #264f78 (Thonny-style)
  - **Error highlight:** `highlight_error_line(line)` — fundo vermelho #3a0000
  - **Step debugger highlight:** `highlight_debug_line(line)` — fundo azul escuro #1a2a4a
  - **Autocomplete:** ao digitar `.` → `_maybe_show_completions()` (prefixo de módulo); ao digitar 3+ chars → `_maybe_show_word_completions()`
  - **Snippets:** `_try_expand_snippet()` com suporte a tab stops `$1`, `$2`

#### `ui/bottom_panel.py` — Painel Inferior
- `BottomPanel(QWidget)` com altura inicial 200px, redimensionável via `_ResizeHandle` (drag)
- **Abas fixas (índices 0–2):**
  - 0: Terminal (`TerminalOutput`)
  - 1: Erros (`TerminalOutput` com `log_error_parsed()`)
  - 2: Saída Serial (`TerminalOutput`)
- **Abas dinâmicas via `_add_panel_tab(label, widget)`:**
  - Shell (índice 3): `ReplPanel` (sempre presente)
  - Plotter (se adicionado): `SerialPlotter`
- **`TerminalOutput`:**
  - `log(message, level)`: colorizado por nível (ok=verde, err=vermelho, info=azul, muted=cinza, prompt=laranja, warn=vermelho escuro)
  - `log_error_parsed(message)`: parseia erros Python/GCC/pyflakes e insere link clicável `err:filename:line`
  - `mousePressEvent`: emite `error_line_clicked(filename, lineno)` ao clicar em links de erro
- **`log_serial(message)`:** loga no terminal serial E chama `add_data_line()` no Plotter se existir
- **`open_repl()`**: abre aba Shell e retorna ReplPanel

#### `ui/statusbar.py` — Barra de Status
- `StatusBar(QWidget)` com altura 22px
- `_BoardButton`: clicável, exibe menu com todas as placas, emite `board_changed(dict)`
- `_LangButton`: alterna Python/C, emite `language_changed(str)`
- `BOARDS`: lista de 8 placas com id, label, chip, icon, lang, gpio_map
- `BOARD_BY_ID`: dict para acesso rápido por id
- `set_connection(bool)`: muda cor do label "Conectado/Desconectado"

#### `ui/menubar.py` — Menu
- **Arquivo:** Novo (Ctrl+N), Abrir (Ctrl+O), Salvar (Ctrl+S), Salvar tudo (Ctrl+Shift+S), Fechar aba (Ctrl+W)
- **Editar:** Desfazer (Ctrl+Z), Refazer (Ctrl+Y), Selecionar tudo (Ctrl+A), Localizar (Ctrl+F)
- **GPIO:** Executar (Ctrl+E), Parar, Templates (Orange Pi + ESP32 + Arduino R4 + PIC18), Mapa de pinos, Verificar ambiente, Instalar libs pip, gpio readall, Upload PIC18 (Ctrl+U), Verificar ferramentas PIC18
- **Ferramentas:** Autoformatação (Ctrl+T), Gerenciar Bibliotecas, Monitor serial (Ctrl+Shift+M), Plotter serial
- **Ajuda:** Sobre, Documentação OPi.GPIO

#### `ui/sidebar.py` — Barra Lateral
- 192px de largura fixa
- Seção "Recentes": lista apenas arquivos abertos recentemente (não lista completa)
- `FileItem`: botões de renomear (✎) e fechar (✕) que aparecem no hover
- Borda laranja no item ativo
- Seção "Terminal": `_TerminalButton` que abre PowerShell/CMD/bash no diretório do projeto

#### `ui/tabbar.py` — Abas
- Abas com borda laranja inferior no ativo
- Botão ✕ em cada aba
- `blockSignals(True/False)` ao redor de `remove_tab()` (regra absoluta)

#### `ui/toolbar.py` — Toolbar
- Botões SVG: Novo, Abrir, Salvar, Verificar (Ctrl+R), Upload (Ctrl+E), Mapa GPIO, Terminal, Configurações
- `set_verify_busy(bool)`: ativa/desativa animação de loading
- `set_autosave_badge(text, saved)`: badge de autosave com contador regressivo
- `set_gpio_map_enabled(bool)`: habilita/desabilita botão do mapa GPIO

#### `ui/new_project_dialog.py` — Diálogo de Novo Projeto
- Seleção de MCU/placa via QComboBox (8 placas)
- Seleção de linguagem via QRadioButton (Python/C) com restrições por placa
- Nome de arquivo com sugestão automática e validação
- `BOARD_LANGS`: dict de linguagens permitidas por placa
- `BOARD_DESC`: descrições curtas de cada placa
- Propriedades: `board_id`, `language`, `filename`

#### `ui/repl_panel.py` — Shell Interativo
- `ReplPanel(QWidget)`: Shell Python via `QProcess` rodando `python -i -u -q`
- Histórico de comandos com setas ↑↓ (até 100 entradas)
- Suporte a blocos multiline (detecta `:` no final)
- Ctrl+C: envia `\x03` para interromper
- Ctrl+L: limpa output
- Auto-reinicia ao terminar
- `run_code(code)`: API para enviar código do editor ao shell

### 4.3 Funcionalidades dos PROMPTS (todas implementadas)

#### PROMPT 1 — Board Manager (`ui/board_manager.py`) ✅
- `BoardManagerDialog(QDialog)`: 640×480px, dark, modal
- 7 plataformas: OPi.GPIO, MicroPython, ESP32 tools, ESP-IDF, Arduino CLI, black, pyflakes
- Verificação de instalação via `shutil.which()` + `pip show`
- Instalação via `_InstallWorker(QObject)` em `QThread` separado
- Output linha a linha no log interno
- Verificação "Verificar" para plataformas sem pip (mostra instruções manuais)
- Sinal `board_installed(str)` emitido ao concluir

#### PROMPT 2 — Library Manager (`ui/library_manager.py`) ✅
- `LibraryManagerDialog(QDialog)`: 700×500px, dark, modal
- Catálogo de 17 bibliotecas relevantes para GPIO/IoT
- Busca em tempo real por nome, descrição e tags
- Painel direito: nome, versão instalada, descrição, tags em laranja, log
- Instalar/Desinstalar via `_PipWorker(QObject)` em `QThread`
- Detecção de versão instalada via `pip show`

#### PROMPT 3 — Serial Plotter (`ui/serial_plotter.py`) ✅
- `SerialPlotter(QWidget)`: renderização via `QPainter` sem dependências externas
- Formatos suportados: `valor`, `v1,v2,v3`, `nome:valor`, `n1:v1,n2:v2`
- `MAX_POINTS = 200` (janela deslizante)
- 8 cores pré-definidas para séries
- Grid horizontal com 6 linhas tracejadas + valores no eixo Y
- Legenda no topo com valor atual de cada série
- `set_paused(bool)`: pausa/retoma sem perder dados
- Integrado no `BottomPanel` via `log_serial()`

#### PROMPT 4 — Upload Real (`core/uploader.py`) ✅
- Ver seção 4.1 acima

#### PROMPT 5 — Debugger (`ui/debugger_panel.py`) ✅
- `DebuggerPanel(QWidget)`: painel com botões de controle pdb
- `_PdbReaderThread(QThread)`: lê stdout do pdb, parseia `> arquivo.py(42)` → emite `step_reached(int)`
- Botões: ▶ Iniciar, → Próximo (n), ↓ Entrar (s), ↑ Sair (r), ⏩ Continuar (c), ■ Parar (q)
- `QTreeWidget` de variáveis (Variável | Tipo | Valor) via `p locals()`
- `QListWidget` de stack trace
- Campo de expressão para avaliar `p expr`
- `start_debug(script_path)`: inicia `python -m pdb script.py` em subprocesso
- `stop_debug()`: envia `q\n` e aguarda 2s, mata se necessário
- Integração no editor: `highlight_current_debug_line(line)` e `highlight_debug_line(line)`

#### PROMPT 6 — Sketchbook (`ui/sketchbook_panel.py`) ✅
- `SketchbookPanel(QWidget)`: painel lateral de projetos
- Escaneia `~/programas` via `rglob("*.py")` + `rglob("*.c")` — até 50 arquivos, ordenados por mtime
- Exibe: ícone (🐍/.py ou ⚙/.c) + caminho relativo + data de modificação
- Busca/filtro em tempo real
- Duplo-clique ou menu de contexto: Abrir, Duplicar, Excluir
- Sinal `project_open(str)` com caminho absoluto
- Botão ↻ para atualizar a lista

#### PROMPT 7 — Autocomplete (`ui/autocomplete.py`) ✅
- `CompletionPopup(QListWidget)`: popup 320px largura, máximo 200px altura
- Tipos de completion: `⚡ gpio`, `🐍 python`, `✂ snippet`, `📦 module`
- `populate_completions(prefix)`: métodos de `GPIO.`, `machine.`, `time.`, `os.`
- `populate_word_completions(prefix, doc_words)`: snippets + palavras do documento (máx 12)
- `API_DOCS{}`: docstrings para 19 funções GPIO/MicroPython
- `MODULE_COMPLETIONS{}`: listas de completions com descrição para 4 prefixos
- Tooltip com docstring ao navegar (via `QToolTip.showText`)
- Enter/Tab confirma, Esc fecha
- Integrado no `CodeEditor`: após `.` → completions de módulo; após 3+ chars → word completions

### 4.4 Outras Funcionalidades

#### Detecção Automática de Placas USB
- Ao conectar placa conhecida: atualiza statusbar, linguagem, habilita/desabilita mapa GPIO, loga no terminal
- Ao desconectar: muda status para "Desconectado"

#### Persistência por Arquivo
- Cada arquivo salvo tem MCU e linguagem associados via MD5 hash do caminho em QSettings
- Ao reabrir a IDE, restaura o arquivo, MCU e linguagem da última sessão

#### Templates por Placa
- 19 templates organizados por placa no menu GPIO → Templates

---

## 5. Regras Críticas de Implementação

1. **QMessageBox:** `QMessageBox(self)` + `WindowModal` — nunca métodos estáticos
2. **TabBar:** `blockSignals(True/False)` ao redor de `tabbar.remove_tab()`
3. **Highlighter:** sem `bold=True` nos tokens (quebra o visual)
4. **Extensão padrão:** `.py`; ESP32 com linguagem C: `.c`
5. **Sidebar:** apenas recentes, nunca lista completa de arquivos
6. **Threads:** sinais chegam via `pyqtSignal` — nunca chamar widgets de threads diretamente
7. **Janelas:** `hide()` antes de `deleteLater()` no Windows
8. **Layouts:** `removeWidget()` + `deleteLater()` — nunca `setParent(None)`
9. **Subprocessos:** usar `CREATE_NO_WINDOW` no Windows para suprimir janelas do cmd

---

## 6. API de Logging (bottom_panel)

```python
self._bottom.log("msg", "ok")       # verde
self._bottom.log("$ cmd", "prompt") # laranja
self._bottom.log("msg", "info")     # azul
self._bottom.log("msg", "muted")    # cinza
self._bottom.log("msg", "err")      # vermelho
self._bottom.log("msg", "warn")     # vermelho escuro
self._bottom.log_error("msg")       # aba Erros (com link clicável)
self._bottom.log_serial("msg")      # aba Serial + Plotter
```

---

## 7. Como Adicionar Nova Aba no BottomPanel

```python
# No bottom_panel.py ou em main_window.py:
from ui.meu_widget import MeuWidget
widget = MeuWidget()
self._bottom.add_extra_tab("Label", widget)   # API pública
# Para abrir programaticamente:
self._bottom.open_extra("Label")
```

---

## 8. Como Adicionar Nova Placa

1. **`ui/statusbar.py`**: adicionar entrada em `BOARDS[]`
2. **`core/board_detector.py`**: adicionar entradas em `VID_PID_MAP{}`
3. **`core/uploader.py`**: adicionar caso em `get_uploader()`
4. **`ui/new_project_dialog.py`**: adicionar em `BOARD_LANGS{}` e `BOARD_DESC{}`
5. **`ui/main_window.py`**: adicionar stub em `_make_stub()` e templates se necessário

---

## 9. Pendências / O Que Não Foi Implementado

### Do CLAUDE.md (prompts planejados mas não conectados na `main_window.py`)
- **Board Manager** (`_cmd_board_manager`): o dialog existe (`board_manager.py`) mas **não está conectado** no menu Ferramentas em `main_window.py` — o menubar tem a action mas sem conexão
- **Library Manager** (`_cmd_library_manager`): idem — action existe no menu mas sem conexão em `main_window.py`
- **Serial Plotter**: o widget existe mas a aba "Plotter" **não é adicionada** automaticamente no `BottomPanel.__init__` — precisa ser instanciada e adicionada
- **Debugger Panel**: o widget existe mas **não está adicionado** como aba no BottomPanel nem conectado ao editor em `main_window.py`
- **Sketchbook Panel**: o widget existe mas **não está integrado** na sidebar nem conectado em `main_window.py`
- **PROMPT 8** (erros clicáveis): `log_error_parsed()` e `error_line_clicked` estão implementados no `TerminalOutput`, mas a conexão `self._bottom._errors.error_line_clicked.connect(...)` **não existe** em `main_window.py`

### Funcionalidades mencionadas mas não verificadas
- `ui/settings_dialog.py`: existe mas integração com main_window não confirmada
- `ui/find_bar.py`: existe mas conexão com `mb["find"]` não confirmada em main_window
- `ui/gpio_map_window.py`: existe mas conexão com botão GPIO map não confirmada
- `ui/gpio_monitor_panel.py`: existe mas integração não confirmada
- `core/formatter.py`: existe mas `mb["format"]` (Ctrl+T) não tem handler em main_window

### Funcionalidades planejadas mas não iniciadas
- Upload real para Orange Pi (SSH)
- Monitor serial interativo com envio de dados
- Configuração de porta serial no settings dialog

---

## 10. Comandos de Verificação

```bash
# Verificar sintaxe de todos os módulos
python -m ast ui/board_manager.py ui/library_manager.py ui/serial_plotter.py
python -m ast ui/debugger_panel.py ui/sketchbook_panel.py ui/autocomplete.py
python -m ast core/uploader.py core/pic_uploader.py
python -m ast ui/main_window.py ui/bottom_panel.py ui/editor.py

# Instalar dependências
pip install PyQt6>=6.5.0 pyserial>=3.5 black>=23.0 pyflakes>=3.0 mpremote>=0.7.0 esptool>=4.7.0

# Executar
python main.py
```

---

## 11. Dependências em `requirements.txt`

```
PyQt6>=6.5.0
pyserial>=3.5
black>=23.0
pyflakes>=3.0
mpremote>=0.7.0
esptool>=4.7.0
```

Dependências externas (instalação manual):
- `arduino-cli` (binário, não pip)
- MPLAB X + XC8 (para PIC18F4550)
- `pk2cmd` ou `pk3cmd` (PICkit)
