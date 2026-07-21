# CONTEXTO_PROJETO.md
> Gerado em: 2026-07-21 | Foco: parte Windows da IDE (Orange Pi / MCU fora de escopo por ora)

---

## 1. Visão Geral do Projeto

### Propósito
**Wolf Pi 0 GPIO IDE** é uma IDE desktop Python/PyQt6 inspirada no **Arduino IDE 2.x**, desenvolvida para facilitar a programação de GPIO e microcontroladores. Ela roda no Windows (e também no Linux/macOS) e permite ao usuário escrever, verificar, debugar e enviar código para diferentes placas de hardware sem precisar de múltiplos ambientes separados.

**Para quem:** Desenvolvedores e entusiastas de hardware embarcado que usam Windows como máquina de desenvolvimento mas programam placas como Orange Pi, Raspberry Pi Pico, ESP32, Arduino e PIC18.

**Por quê:** Substituir o workflow de abrir um editor de texto + terminal + ferramentas dispersas por uma única interface integrada, com syntax highlight, autocomplete, debugger, plotter serial e gerenciamento de bibliotecas, tudo no mesmo lugar.

### Nome oficial
**Wolf Pi 0 GPIO IDE** (também referenciado como "Orange Pi 4 Pro — GPIO IDE" nos cabeçalhos internos)

### Documentação existente no projeto
- `CLAUDE.md` — instruções para o agente de IA (regras, estrutura, prompts de implementação)
- `statusatual.md` — status atual completo gerado automaticamente (cobrindo tudo implementado até hoje)
- `AI/CLAUDE.md` — cópia/variante das instruções
- `AI/prompts_migracao_python.md` — prompts de migração Python
- `AI/ia_geracao_codigo.md` — prompts de geração de código
- `detais/README.md` — README descritivo do projeto
- `detais/resumo_ide.md` — resumo da IDE
- `detais/optimize.md` — notas de otimização
- `detais/context.md` — contexto adicional
- `detais/PIN_MAP.md` — mapa de pinos GPIO da Orange Pi
- `detais/IDE pre beta.html` — protótipo visual HTML

---

## 2. Estrutura de Pastas e Arquivos

### Árvore completa
```
C:\Users\Felipe Messerschmidt\Projetos atuais\Wolf pi 0\Softwares\Ide\
│
├── main.py                          ← WINDOWS: ponto de entrada
├── requirements.txt                 ← WINDOWS: dependências pip
├── CLAUDE.md                        ← WINDOWS: instruções do agente
├── statusatual.md                   ← WINDOWS: status atual (gerado)
├── CONTEXTO_PROJETO.md              ← este arquivo
├── NEW_PROJECT_DIALOG.md            ← documentação do dialog de novo projeto
│
├── core/                            ← LÓGICA CENTRAL
│   ├── theme.py                     ← WINDOWS: paleta de cores, QSS global
│   ├── files.py                     ← WINDOWS: FileEntry, tokenização
│   ├── icons.py                     ← WINDOWS: ícones SVG via QSvgRenderer
│   ├── snippets.py                  ← WINDOWS: snippets Tab + GPIO_COMPLETIONS
│   ├── formatter.py                 ← WINDOWS: autoformatação via black
│   ├── session.py                   ← WINDOWS: persistência de sessão
│   ├── gpio_env.py                  ← MISTO: TEMPLATES{} (Windows) + ScriptRunner (Orange Pi)
│   ├── board_detector.py            ← WINDOWS: detecção USB VID:PID (pyserial)
│   ├── uploader.py                  ← MISTO: factory + uploaders por placa
│   │                                   (MpremoteUploader, ArduinoCliUploader → Windows)
│   │                                   (ScriptRunner Orange Pi → Orange Pi)
│   ├── pic_uploader.py              ← WINDOWS/MCU: upload PIC18F4550 via bootloader USB CDC
│   └── gpio_reader.py               ← ORANGE PI: leitura de estado GPIO físico
│
├── ui/                              ← INTERFACE GRÁFICA (toda Windows)
│   ├── main_window.py               ← MainWindow — orquestra tudo
│   ├── menubar.py                   ← QMenuBar dark
│   ├── toolbar.py                   ← ToolbarButton SVG
│   ├── sidebar.py                   ← Recentes + botão Terminal externo
│   ├── tabbar.py                    ← Abas com borda laranja
│   ├── editor.py                    ← CodeEditor + PythonHighlighter + CHighlighter
│   ├── bottom_panel.py              ← Terminal / Erros / Serial / Shell REPL
│   ├── statusbar.py                 ← Placa + Linguagem + Cursor
│   ├── new_project_dialog.py        ← Diálogo de criação de projeto
│   ├── settings_dialog.py           ← Configurações (porta serial, diretório)
│   ├── find_bar.py                  ← Barra busca/substituição Ctrl+F
│   ├── board_manager.py             ← Gerenciador de placas/ferramentas (Dialog)
│   ├── library_manager.py           ← Gerenciador de bibliotecas pip (Dialog)
│   ├── serial_plotter.py            ← Plotter serial em tempo real (QPainter)
│   ├── debugger_panel.py            ← Painel pdb debugger
│   ├── sketchbook_panel.py          ← Painel de projetos (lista ~/programas)
│   ├── autocomplete.py              ← CompletionPopup com API docs
│   ├── repl_panel.py                ← Shell Python interativo (Thonny-style)
│   ├── gpio_map_window.py           ← Mapa visual de pinos GPIO (Orange Pi)
│   ├── gpio_monitor_panel.py        ← Monitor GPIO em tempo real (Orange Pi)
│   ├── session_panel.py             ← Painel de sessões
│   ├── variables_panel.py           ← Painel de variáveis
│   ├── object_inspector.py          ← Inspetor de objetos
│   ├── file_browser.py              ← Navegador de arquivos
│   └── step_debugger.py             ← Debugger passo-a-passo
│
├── atualizacoes/                    ← pasta de atualizações/patches
│   ├── CLAUDE.md
│   └── .claude/settings.local.json
│
├── AI/                              ← documentos de IA / prompts
│   ├── CLAUDE.md
│   ├── prompts_migracao_python.md
│   └── ia_geracao_codigo.md
│
└── detais/                          ← documentação descritiva
    ├── README.md
    ├── resumo_ide.md
    ├── optimize.md
    ├── context.md
    ├── PIN_MAP.md
    └── IDE pre beta.html
```

### O que é "lado Windows" vs "lado Orange Pi"

| Parte | Pertence ao... |
|-------|---------------|
| Toda a pasta `ui/` | Windows (interface gráfica) |
| `core/theme.py` | Windows |
| `core/files.py` | Windows |
| `core/icons.py` | Windows |
| `core/snippets.py` | Windows |
| `core/formatter.py` | Windows |
| `core/session.py` | Windows |
| `core/board_detector.py` | Windows (detecção USB) |
| `core/uploader.py` | Windows (upload para MCUs externos via USB) |
| `core/pic_uploader.py` | Windows (upload PIC via USB CDC) |
| `core/gpio_env.py` → `TEMPLATES{}` | Windows (templates de código são texto) |
| `core/gpio_env.py` → `ScriptRunner` | **Orange Pi** (executa script com `sudo python3` na placa) |
| `core/gpio_reader.py` | **Orange Pi** (lê GPIO físico) |
| `ui/gpio_map_window.py` | **Orange Pi** (mapa visual de pinos — só útil na placa) |
| `ui/gpio_monitor_panel.py` | **Orange Pi** (monitoramento GPIO em tempo real) |

---

## 3. O Que Já Funciona Hoje (Lado Windows)

### 3.1 Funcionalidades implementadas e funcionando

#### Editor de Código
- Editor `QPlainTextEdit` com fonte monoespaçada (SF Mono / Cascadia Code / Consolas)
- **Syntax highlight Python:** keywords, builtins, GPIO constants/methods, strings (incluindo triple-quoted), comentários, números, decorators — via `PythonHighlighter`
- **Syntax highlight C:** keywords, tipos, GPIO words, strings, comentários de linha e bloco — via `CHighlighter`
- **Números de linha** com painel lateral (área clicável para breakpoints)
- **Teclas inteligentes:**
  - `Tab`: indent 4 espaços OU expande snippet (se palavra reconhecida)
  - `Shift+Tab`: dedent (remove até 4 espaços)
  - `Enter`: smart indent — mantém nível atual, adiciona nível após `:`
  - `Ctrl+D`: duplica linha atual
  - `()`, `[]`, `{}`, `"`, `'`: auto-par (insere fechamento + posiciona cursor dentro)
  - Backspace: apaga par vazio automaticamente
  - Tecla de fechamento: pula sobre o fechador se já existir
- **Busca e substituição:** `find()`, `replace_current()`, `replace_all()` + highlight amarelo das ocorrências
- **Highlight de identificadores** (Thonny-style): todas as ocorrências da palavra sob o cursor ficam com fundo azul #264f78
- **Highlight de erro:** linha com erro em vermelho #3a0000
- **Breakpoints visuais:** clique na área de números → toggle breakpoint (● vermelho)
- **Linha de debug:** fundo amarelo #3a3000 na linha atual do debugger/pdb
- **Autocomplete:**
  - Após `.` → popup com métodos do módulo (`GPIO.`, `machine.`, `time.`, `os.`)
  - Após 3+ chars → popup com snippets + palavras do documento (máx 12 itens)
  - Tooltip com docstring da função ao navegar no popup
  - Enter/Tab confirma, Esc fecha
- **Ir para linha:** `go_to_line(n)` com centralização
- **Lint highlight:** `highlight_lint_issues(issues)` com fundo vermelho/amarelo por severidade
- **`go_to_line(n)`**: navega para linha N e centraliza

#### Abas e Arquivos
- Múltiplos arquivos abertos em abas (estilo VS Code)
- Aba ativa com borda laranja inferior
- Indicador de modificação não salva (● no título da aba)
- Fechar aba com confirmação se modificado
- Renomear arquivo via sidebar (rename em disco + dicionário interno)
- Criar novo arquivo (modal customizado com nome)
- Abrir arquivo via QFileDialog
- Salvar (Ctrl+S) e Salvar tudo (Ctrl+Shift+S)
- **Autosave:** a cada 10 minutos, com badge regressivo na toolbar
- Persistência da sessão: restaura último arquivo aberto ao iniciar
- Persistência de MCU + linguagem por arquivo (via MD5 hash do caminho em QSettings)

#### Diálogo de Novo Projeto
- `NewProjectDialog`: seleção de MCU/placa (8 opções), linguagem (Python/C com restrições por placa), nome do arquivo
- Sugestão automática de nome baseada na placa
- Validação de caracteres inválidos no nome
- Stub de código pré-preenchido conforme placa + linguagem

#### Verificação / Compilação
- **Python:** `python -m py_compile arquivo.py` — resultado no terminal
- **C:** `gcc arquivo.c -o gpio_app -lwiringPi -lpthread -Wall` — resultado no terminal
- Erros exibidos na aba Erros com links clicáveis (filename:linha → vai ao editor)

#### Terminal / Painel Inferior
- Terminal colorizado (verde, vermelho, azul, cinza, laranja, vermelho escuro)
- Aba Erros com parser de erros Python/GCC/pyflakes — links clicáveis para navegar ao erro
- Aba Saída Serial
- Shell Python interativo (REPL) estilo Thonny:
  - Roda `python -i -u -q` em background via `QProcess`
  - Histórico de comandos (setas ↑↓, até 100 entradas)
  - Suporte a blocos multiline (detecta `:` no final)
  - Ctrl+C interrompe, Ctrl+L limpa
  - Auto-reinicia ao terminar
- Painel redimensionável via drag (handle pontilhado no topo)

#### Board Manager (Diálogo — implementado, parcialmente conectado)
- `BoardManagerDialog`: 640×480px, dark, modal
- 7 plataformas: OPi.GPIO, MicroPython (mpremote+esptool), ESP32 tools, ESP-IDF, Arduino CLI, black, pyflakes
- Verificação de instalação em background (shutil.which + pip show)
- Instalação/desinstalação via QThread com output linha a linha
- Plataformas sem pip: mostra instruções manuais

#### Library Manager (Diálogo — implementado, parcialmente conectado)
- `LibraryManagerDialog`: 700×500px, dark, modal
- 17 bibliotecas curadas para GPIO/IoT (OPi.GPIO, smbus2, mpremote, paho-mqtt, etc.)
- Busca em tempo real por nome, descrição e tags
- Instalar/Desinstalar via pip em QThread
- Exibe versão instalada

#### Serial Plotter (Widget — implementado, parcialmente conectado)
- `SerialPlotter`: renderização via QPainter puro (sem matplotlib)
- Suporta: `valor`, `v1,v2`, `nome:valor`, `n1:v1,n2:v2`
- Janela deslizante de 200 pontos, 8 cores de séries
- Grid com 6 linhas, valores no eixo Y, legenda no topo

#### Debugger pdb (Painel — implementado, parcialmente conectado)
- `DebuggerPanel`: inicia `python -m pdb script.py` em subprocesso
- Botões: ▶ Iniciar, → Próximo (n), ↓ Entrar (s), ↑ Sair (r), ⏩ Continuar (c), ■ Parar (q)
- QTreeWidget de variáveis locais via `p locals()`
- QListWidget de stack trace
- Campo para avaliar expressão arbitrária
- Integrado ao editor: highlight da linha atual em amarelo/azul

#### Sketchbook (Painel — implementado, parcialmente conectado)
- `SketchbookPanel`: lista todos os `.py` e `.c` em `~/programas`
- Filtro em tempo real, máx 50 arquivos, ordenados por mtime
- Menu de contexto: Abrir, Duplicar, Excluir

#### Detecção Automática de Placas USB
- Polling a cada 2 segundos via pyserial
- Mapa VID:PID com 15+ entradas (Pico, ESP32, Arduino R4, PIC18, Orange Pi adaptadores)
- Ao conectar: atualiza statusbar, linguagem e habilita/desabilita mapa GPIO
- Ao desconectar: atualiza status

#### Upload para MCUs via USB (lado Windows)
- **Raspberry Pi Pico / Pico 2:** `mpremote connect=PORT cp script.py :main.py`
- **ESP32/ESP32-S3/ESP32-C3:** `arduino-cli compile --fqbn ... && arduino-cli upload --fqbn ... --port ...`
- **Arduino UNO R4 WiFi:** `arduino-cli compile/upload --fqbn arduino:renesas_uno:unor4wifi`
- **PIC18F4550:** parse Intel HEX + envio binário via pyserial (bootloader USB CDC, protocolo Microchip)
  - Auto-detecta porta pelo VID 04D8
  - Barra de progresso em tempo real
  - CLI standalone: `python core/pic_uploader.py firmware.hex --port COM7`

#### Templates de Código
- 19 templates no menu GPIO → Templates:
  - Orange Pi: Blink LED, Multi LED, Botão+LED, PWM Fade, Ler todos os pinos, Detecção de evento
  - ESP32: Blink C/ESP-IDF, GPIO botão+LED C, Blink MicroPython, WiFi scan MicroPython
  - Arduino R4 WiFi: Blink, Matriz LED 12×8, Conectar WiFi, RTC Relógio, DAC Onda senoidal
  - PIC18F4550: Blink XC8, Botão+LED XC8, USB CDC Serial virtual, Interrupções remapeadas

#### Sidebar
- Seção "Recentes": apenas arquivos abertos recentemente (não lista completa do projeto)
- Botão "PowerShell" / "bash" que abre o terminal do sistema na pasta do projeto

#### Statusbar
- Seletor de placa clicável (menu com 8 placas)
- Seletor de linguagem clicável (Python/C)
- Indicador Conectado/Desconectado
- Indicador de salvamento com timestamp
- Posição do cursor (Ln X, Col Y)

#### Instalação de Pacotes Pip (pelo menu)
- Menu GPIO → Instalar OPi.GPIO / smbus2 / spidev / black+pyflakes
- Resultado no terminal da IDE

### 3.2 Linguagens, Frameworks e Bibliotecas (Windows)

| Item | Versão | Uso |
|------|--------|-----|
| Python | 3.10+ | Linguagem principal da IDE |
| PyQt6 | ≥ 6.5.0 | Framework de UI |
| pyserial | ≥ 3.5 | Detecção USB + comunicação serial + PIC upload |
| black | ≥ 23.0 | Autoformatação de código Python |
| pyflakes | ≥ 3.0 | Linting estático |
| mpremote | ≥ 0.7.0 | Upload para Pico/ESP32 MicroPython |
| esptool | ≥ 4.7.0 | Flash ESP32 |
| arduino-cli | (binário externo) | Compilar/upload Arduino/ESP32 |
| MPLAB X + XC8 | (instalação Microchip) | Compilar código PIC18 |

### 3.3 Como executar no Windows

```bash
# Instalar dependências
pip install PyQt6>=6.5.0 pyserial>=3.5 black>=23.0 pyflakes>=3.0 mpremote>=0.7.0 esptool>=4.7.0

# Executar
python main.py
```

O diretório de trabalho padrão dos projetos é `%USERPROFILE%\programas` (ex: `C:\Users\Felipe\programas`), criado automaticamente se não existir.

**Não há .bat, não há serviço, não há instalador.** É executado diretamente via `python main.py`.

---

## 4. Comunicação com o Orange Pi (pausada)

### Como funciona hoje
A comunicação com a Orange Pi é feita de **duas formas, ambas marcadas como Orange Pi e fora do escopo Windows atual:**

#### 4.1 Execução direta local (ScriptRunner)
O `ScriptRunner` em `core/gpio_env.py` executa o script Python ativo com `sudo python3 script.py` em subprocesso com captura de stdout/stderr em tempo real. Isso só funciona se a IDE estiver rodando **na própria Orange Pi** (o que não é o caso no desenvolvimento Windows).

No Windows, ao clicar em "Executar" (Ctrl+E), o script é executado com `python script.py` normalmente — sem sudo, sem GPIO real. O script pode ser testado logicamente, mas qualquer chamada `GPIO.setup()` falhará com ImportError (OPi.GPIO não existe no Windows).

#### 4.2 Upload SSH (stub — não implementado)
O método `_cmd_upload()` em `main_window.py` atualmente é um stub que apenas loga:
```python
def _cmd_upload(self):
    self._bottom.log("Enviando para Orange Pi 4 Pro via SSH...", "info")
    self._bottom.log("(Configure SSH em Configurações para upload real)", "muted")
```
Não há implementação real de SSH/SCP.

### O que ignorar (Orange Pi)
- `core/gpio_env.py` → classe `ScriptRunner` (executa com sudo na Orange Pi)
- `core/gpio_reader.py` (lê GPIO físico)
- `ui/gpio_map_window.py` (mapa de pinos — só útil com GPIO real)
- `ui/gpio_monitor_panel.py` (monitor GPIO em tempo real)
- Qualquer template que use `import OPi.GPIO as GPIO` (não instala no Windows por padrão)

### O que manter como stub
- O método `_cmd_upload()` pode continuar como stub de SSH
- Os templates Orange Pi continuam como exemplos de código (são apenas texto)
- O botão do mapa GPIO pode ser mantido desabilitado para placas não-Orange Pi (já funciona assim)

### Reativar depois
Quando a integração Orange Pi for retomada, o passo será implementar `_cmd_upload()` com SSH/SCP real, e `ScriptRunner` funcionará ao rodar a IDE diretamente na placa.

---

## 5. Configurações e Segredos

### Arquivos de configuração
- **QSettings** (registro do Windows / arquivo INI automático): persiste as seguintes chaves:
  - `project_dir` — caminho do diretório de projetos (padrão: `~/programas`)
  - `serial/port` — porta COM para upload (ex: `COM3`)
  - `recents` — JSON com lista de até 10 caminhos de arquivos recentes
  - `session/last_file` — último arquivo aberto
  - `last_board_id` — último MCU selecionado
  - `files/<md5>/board_id` — MCU associado a cada arquivo (por hash MD5 do caminho)
  - `files/<md5>/language` — linguagem associada a cada arquivo
  - Organização: `QSettings("OrangePiGPIO", "IDE")` → Windows: `HKCU\Software\OrangePiGPIO\IDE`

- **`.claude/settings.local.json`** — configurações do Claude Code (não são da aplicação)
- **`atualizacoes/.claude/settings.local.json`** — idem

### Não há:
- Arquivo `.env`
- Credenciais ou tokens de API
- Chaves de acesso a serviços de terceiros
- Configurações de banco de dados

A única "credencial" potencial seria a configuração de SSH para Orange Pi, mas **não está implementada**.

---

## 6. Estado Atual / Pendências Conhecidas

### O que está funcionando de forma estável
- Abrir/salvar/fechar arquivos com múltiplas abas
- Syntax highlight Python e C
- Editor com todas as teclas inteligentes (Tab, Enter, pares, etc.)
- Números de linha com breakpoints visuais
- Terminal colorizado no painel inferior
- Shell Python interativo (REPL)
- Diálogo de novo projeto com seleção de placa/linguagem
- Detecção USB automática de placas (se pyserial instalado)
- Templates de código para todas as placas
- Upload PIC18F4550 via USB CDC (se placa conectada)
- Upload Pico/ESP32 via mpremote/arduino-cli (se ferramentas instaladas)
- Autosave a cada 10 minutos
- Persistência de sessão (último arquivo aberto, MCU e linguagem por arquivo)
- Autocomplete de módulos GPIO após `.` e word completions após 3+ chars
- Verificação de sintaxe Python (py_compile) e C (gcc)

### O que está implementado mas NÃO conectado (pendências críticas)

#### 1. Board Manager não está no menu
O `BoardManagerDialog` existe em `ui/board_manager.py` e funciona, mas em `ui/menubar.py` a action "Gerenciar Bibliotecas..." está adicionada ao menu Ferramentas porém **sem conexão** em `main_window.py`. Não existe `_cmd_board_manager()` em `main_window.py`.

**O que falta:** em `main_window.py`, adicionar:
```python
from ui.board_manager import BoardManagerDialog

def _cmd_board_manager(self):
    dlg = BoardManagerDialog(self)
    dlg.board_installed.connect(lambda bid: self._bottom.log(f"Plataforma instalada: {bid}", "ok"))
    dlg.exec()
```
E em `_connect_signals()` conectar a action do menu.

#### 2. Library Manager não está conectado
`LibraryManagerDialog` existe e funciona. Em `menubar.py`, "Gerenciar Bibliotecas..." foi adicionado diretamente ao menu **sem** ser adicionado ao dict `mb._actions`, portanto **sem** como conectar em `main_window.py`.

**O que falta:** em `menubar.py`, adicionar `a_lib_mgr` ao `mb._actions["lib_manager"]`, e em `main_window.py`:
```python
def _cmd_library_manager(self):
    dlg = LibraryManagerDialog(self)
    dlg.exec()
```

#### 3. Serial Plotter não é instanciado no BottomPanel
O widget `SerialPlotter` existe mas **não é instanciado nem adicionado** como aba no `BottomPanel.__init__`. O `log_serial()` já tenta usar o plotter se existir:
```python
def log_serial(self, message: str):
    self._serial.log(message, "info")
    plotter_idx = self._extra_tab_names.get("Plotter")
    if plotter_idx is not None:   # ← plotter nunca é adicionado!
        ...
```

**O que falta:** em `BottomPanel.__init__()`, após a aba Shell:
```python
from ui.serial_plotter import SerialPlotter
self._plotter = SerialPlotter()
self._add_panel_tab("Plotter", self._plotter)
```

#### 4. Debugger não está integrado na MainWindow
`DebuggerPanel` existe mas **não está adicionado** ao BottomPanel nem conectado ao editor.

**O que falta:**
- Em `BottomPanel.__init__()`: instanciar e adicionar como aba
- Em `main_window.py`: adicionar `_cmd_debug()` e conectar `step_reached` ao `highlight_current_debug_line()` do editor

#### 5. Sketchbook não está integrado
`SketchbookPanel` existe mas **não está conectado** à sidebar nem ao `main_window.py`.

**O que falta:** adicionar como painel alternativo na sidebar ou como nova aba, conectar `project_open` ao `_open_file_by_path()`.

#### 6. Erros clicáveis não estão conectados à navegação do editor
`TerminalOutput` tem `error_line_clicked = pyqtSignal(str, int)` e a lógica de clicar existe, mas em `main_window.py` **não há** a conexão:
```python
self._bottom._errors.error_line_clicked.connect(
    lambda fname, line: (self._open_file_by_path(fname), self._editor.go_to_line(line))
)
```
Além disso, `_open_file_by_path()` **não existe** em `main_window.py` — só existe `_open_file(name)` que recebe apenas o nome do arquivo, não o caminho absoluto.

#### 7. Barra de busca (Ctrl+F) não está conectada
`ui/find_bar.py` existe mas em `_connect_signals()` de `main_window.py` a action `mb["find"]` não tem handler definido.

#### 8. Autoformatação (Ctrl+T) não está conectada
`core/formatter.py` existe mas `mb["format"]` não tem handler em `main_window.py`.

#### 9. Settings Dialog não está conectado
`ui/settings_dialog.py` existe mas o botão de configurações na toolbar conecta apenas a um log:
```python
tb.settings.connect(lambda: self._bottom.log("Configurações — em implementação.", "info"))
```

### Bugs conhecidos / limitações

1. **Upload Orange Pi** — `_cmd_upload()` é stub vazio (loga mensagem, não faz upload)
2. **`_open_file_by_path()`** — método não existe em `main_window.py` (precisaria ser criado para integrar erros clicáveis e sketchbook)
3. **Board Manager vs Library Manager no menu** — "Gerenciar Bibliotecas..." está no menu Ferramentas mas aponta para o lugar errado (deveria ser Library Manager; Board Manager não aparece no menu)
4. **gpio readall** — funciona apenas se a IDE estiver rodando na Orange Pi real (no Windows, o comando `gpio` não existe)
5. **Execução com sudo** — `ScriptRunner` usa `sudo python3` que não funciona no Windows; na prática, no Windows o script é executado sem sudo via `python`
6. **Verificação C** — usa `gcc -lwiringPi` que só existe no Linux com WiringPi instalado; no Windows sempre falhará a menos que MinGW esteja instalado (e sem -lwiringPi)

---

## 7. Histórico Recente Relevante

### O que foi feito nas últimas sessões

Com base nos arquivos existentes, a sequência de desenvolvimento seguiu os 8 prompts do `CLAUDE.md`:

1. **Base da IDE** — estrutura principal: main_window, editor, bottom_panel, statusbar, sidebar, tabbar, toolbar, menubar
2. **Board Manager** (`PROMPT 1`) — implementado em `ui/board_manager.py`
3. **Library Manager** (`PROMPT 2`) — implementado em `ui/library_manager.py`
4. **Serial Plotter** (`PROMPT 3`) — implementado em `ui/serial_plotter.py`
5. **Upload real** (`PROMPT 4`) — implementado em `core/uploader.py`
6. **Debugger pdb** (`PROMPT 5`) — implementado em `ui/debugger_panel.py`
7. **Sketchbook** (`PROMPT 6`) — implementado em `ui/sketchbook_panel.py`
8. **Autocomplete** (`PROMPT 7`) — implementado em `ui/autocomplete.py`
9. **PIC18F4550** — adicionado suporte completo: templates, upload via bootloader USB CDC, verificação de ferramentas, detecção USB
10. **Arduino UNO R4 WiFi** — adicionado suporte com templates e upload via arduino-cli
11. **Diálogo de Novo Projeto** — `NewProjectDialog` com seleção de placa/linguagem
12. **Shell REPL** — `ReplPanel` (Thonny-style) adicionado como aba Shell no BottomPanel
13. **Detecção automática de placas USB** — `BoardDetector` com mapa VID:PID expandido
14. **`statusatual.md`** — gerado nesta sessão como documento de contexto para IA

### Próximos passos planejados (definidos no CLAUDE.md)
- **PROMPT 8** — Compilação incremental + erros clicáveis (parcialmente implementado, falta conexão)
- Integrar os 5 widgets "orphans" (Board Manager, Library Manager, Plotter, Debugger, Sketchbook) na MainWindow
- Implementar `_open_file_by_path()` em main_window
- Conectar a barra de busca (Ctrl+F) ao `find_bar.py`
- Conectar autoformatação (Ctrl+T) ao `formatter.py`
- Conectar Settings Dialog ao botão de configurações
- Upload Orange Pi via SSH (stub → real)
- Monitor serial interativo com envio de dados

---

## 8. Ambiente de Desenvolvimento

### Sistema Operacional
- **Windows 11 Home** — Build 10.0.26200

### Editor/IDE utilizado para desenvolver a IDE
- **Claude Code** (CLI da Anthropic) rodando no terminal do Windows
- Possivelmente VS Code como editor auxiliar (não confirmado nos arquivos)

### Versionamento
- **Não há repositório Git inicializado** no diretório do projeto
  - `git status` retorna: "not a git repository"
  - Não há `.git/`, não há `.gitignore`
  - Não há repositório remoto configurado
- O versionamento está sendo feito **manualmente** (pastas, backups)
- Para iniciar o versionamento: `git init` no diretório raiz do projeto

### Diretório raiz do projeto
```
C:\Users\Felipe Messerschmidt\Projetos atuais\Wolf pi 0\Softwares\Ide\
```

### Python no sistema
- Claude Code está usando Python disponível no PATH do Windows
- Versão exata não confirmada nos arquivos, mas o código usa sintaxe 3.10+ (`match/case` não usado, mas `X | Y` em type hints sim — ex: `dict | None`)

---

## Resumo Executivo para o Próximo Agente

**O projeto é uma IDE PyQt6 funcional e com boa base de código.** O lado Windows está em estado avançado — editor, abas, terminal, REPL, upload para MCUs via USB, autocomplete, debugger e gerenciadores de bibliotecas estão implementados.

**O principal trabalho pendente no lado Windows é conectar os widgets já implementados à janela principal.** Cinco painéis/diálogos existem como arquivos Python mas não estão integrados ao `MainWindow`:

| Widget | Arquivo | Pendência |
|--------|---------|-----------|
| Board Manager | `ui/board_manager.py` | Adicionar `_cmd_board_manager()` + conectar menu |
| Library Manager | `ui/library_manager.py` | Adicionar `_cmd_library_manager()` + corrigir menubar |
| Serial Plotter | `ui/serial_plotter.py` | Instanciar no `BottomPanel.__init__()` |
| Debugger | `ui/debugger_panel.py` | Adicionar aba no BottomPanel + conectar editor |
| Sketchbook | `ui/sketchbook_panel.py` | Integrar na sidebar + conectar `project_open` |
| Erros clicáveis | já em `bottom_panel.py` | Criar `_open_file_by_path()` + conectar sinal |
| Busca (Ctrl+F) | `ui/find_bar.py` | Conectar action no `_connect_signals()` |
| Autoformatação | `core/formatter.py` | Conectar Ctrl+T no `_connect_signals()` |
| Settings Dialog | `ui/settings_dialog.py` | Conectar botão da toolbar |

**Nada da Orange Pi precisa ser tocado no lado Windows** — os stubs existentes (ScriptRunner com sudo, upload SSH vazio) podem ficar como estão até que a integração seja retomada.
