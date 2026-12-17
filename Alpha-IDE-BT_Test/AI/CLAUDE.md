# CLAUDE.md — Orange Pi 4 Pro GPIO IDE

> Contexto para o **Claude Code**. Leia antes de qualquer alteração.
> Use este arquivo para tarefas **pesadas**: refatoração de arquitetura, novos módulos completos,
> correções complexas com múltiplos arquivos, sistema de monitor serial, SSH, mapa GPIO interativo.

---

## Visão geral do projeto

IDE desktop em **Python 3.11+ / PyQt6** para desenvolvimento GPIO na **Orange Pi 4 Pro (SoC RK3399)**.
Linguagem alvo dos scripts do usuário: **Python** com `OrangePi.GPIO` ou `wiringpi`.
Paleta visual: laranja `#e8720c` / vermelho escuro `#4f1616` / fundo `#1a1a1a`.

A IDE **não abre arquivos automaticamente** — começa vazia, usuário usa Ctrl+N ou Ctrl+O.
Arquivos do usuário salvos em `~/orangepi_gpio_project/`. Extensão padrão: `.py`.

---

## Estrutura de arquivos

```
orangepi_ide/
├── main.py                 # QApplication + MainWindow
├── requirements.txt        # PyQt6>=6.5.0
├── CLAUDE.md               # Este arquivo (Claude Code)
├── GEMINI.md               # Prompt para Gemini CLI (tarefas simples)
│
├── core/
│   ├── theme.py            # Cores, QSS global — ACCENT=#e8720c, ACCENT_DIM=#4f1616
│   ├── files.py            # FileEntry, PythonHighlighter tokens, default_files()
│   └── icons.py            # 8 ícones SVG via QSvgRenderer (60px/3×DPI — sem pixels)
│
└── ui/
    ├── main_window.py      # Orquestra estado, atalhos, autosave, recentes, verify
    ├── menubar.py          # QMenuBar dark (Arquivo/Editar/GPIO/Ferramentas/Ajuda)
    ├── toolbar.py          # ToolbarButton com QIcon customizado
    ├── sidebar.py          # "Recentes" (QSettings) + pinos GPIO com dots
    ├── tabbar.py           # Abas com borda laranja na ativa, botão ✕ corrigido
    ├── editor.py           # CodeEditor + LineNumberArea + PythonHighlighter + CHighlighter
    ├── bottom_panel.py     # Terminal / Erros / Saída Serial (TerminalOutput)
    └── statusbar.py        # Barra #3a0f0f (placa, conexão, save, cursor)
```

---

## Regras de linguagem

**A linguagem principal é Python.** Toda criação de arquivo deve usar `.py` por padrão.
Suporte a `.c`/`.h` existe mas é secundário. O highlighter padrão é `PythonHighlighter`.

```python
# main_window.py — _lang_for()
def _lang_for(self, name: str) -> str:
    if name.endswith(".py"):   return "python"   # padrão
    if name.endswith((".c", ".h", ".cpp")): return "c"
    return "none"
```

Stub padrão ao criar novo arquivo `.py`:
```python
# nome.py — Orange Pi 4 Pro
import OrangePi.GPIO as GPIO
import time

GPIO.setmode(GPIO.BOARD)
GPIO.setwarnings(False)
```

---

## Bibliotecas GPIO para Python (Orange Pi 4 Pro)

| Biblioteca       | Instalação                         | Sintaxe            | Recomendação          |
|------------------|------------------------------------|--------------------|-----------------------|
| `OrangePi.GPIO`  | `pip install OrangePi.GPIO`        | Idêntica a RPi.GPIO| **Principal — usar**  |
| `wiringpi`       | build de WiringPi-Python-OP        | wiringpi.* calls   | Alternativa           |
| `OPi.GPIO`       | `pip install OPi.GPIO`             | Idêntica a RPi.GPIO| Drop-in alternativo   |

Exemplo de blink Python com `OrangePi.GPIO`:
```python
import OrangePi.GPIO as GPIO
import time

LED_PIN = 7   # pino físico

GPIO.setmode(GPIO.BOARD)
GPIO.setup(LED_PIN, GPIO.OUT)

try:
    while True:
        GPIO.output(LED_PIN, GPIO.HIGH)
        time.sleep(0.5)
        GPIO.output(LED_PIN, GPIO.LOW)
        time.sleep(0.5)
finally:
    GPIO.cleanup()
```

---

## Sistema de ícones (core/icons.py)

Todos os ícones usam **SVG puro via `QSvgRenderer`** — vetorial, sem pixels:

```python
RENDER_SIZE = 60    # físico (px)
LOGIC_SIZE  = 20    # lógico (px)
RATIO       = 3     # devicePixelRatio
```

Para adicionar um ícone:
```python
def icon_meu_icone() -> QIcon:
    return _svg_icon(
        _bg_rect()   # fundo padrão (opcional)
        + '<polyline points="..." fill="none" stroke="#6dba6d" stroke-width="1.5" '
        + 'stroke-linecap="round" stroke-linejoin="round"/>'
    )
```

Constantes de cor disponíveis: `_BG`, `_BORDER`, `_GREEN`, `_ORANGE`, `_BLUE`, `_TEXT`, `_DIM`.

Ícones existentes: `icon_new_file`, `icon_open_file`, `icon_save`, `icon_verify`,
`icon_upload`, `icon_gpio_map`, `icon_terminal`, `icon_settings`.

---

## Sistema de recentes (sidebar)

- `_recents: list[str]` — caminhos absolutos, persistido em `QSettings("OrangePiGPIO","IDE")`
- `_push_recent(path)` — adiciona/reordena, máx 10, chama `_update_recents_sidebar()`
- Sidebar mostra apenas arquivos que estão em `_files` E existem em `_recents`
- Sidebar **não** lista todos os arquivos do projeto — apenas os abertos recentemente

---

## Sistema de salvamento

| Ação              | Implementação                                          |
|-------------------|--------------------------------------------------------|
| Ctrl+S            | `_flush_editor_to_file()` + `Path.write_text()`        |
| Ctrl+Shift+S      | itera `_files`, flush + write para cada um             |
| Autosave (10 min) | `QTimer` → `_save_all_to_disk()`                       |
| Criar `.py`       | escreve stub imediatamente em `~/orangepi_gpio_project/` |
| Fechar janela     | detecta modificados → `QMessageBox(WindowModal)`       |

---

## Verificação / compilação (_cmd_verify)

```
arquivo .py → python3 -m py_compile <arquivo>   (verificação de sintaxe)
arquivo .c  → gcc <arquivo> -o gpio_app -lwiringPi -lpthread -Wall
```

Resultado vai para `TerminalOutput` via `self._bottom.log(msg, level)`.
Erros também chamam `self._bottom.log_error(msg)` → abre aba "Erros".

---

## Correções críticas já aplicadas (não reverter)

1. **`tab_closed` duplo** — `blockSignals(True/False)` em `remove_tab()` impede re-emissão
2. **Janelas extras no Windows** — `QMessageBox(self)` com `WindowModal`, nunca `QMessageBox.question()`
3. **Clique no ✕ dispara tab** — `mousePressEvent` verifica `self._close.geometry().contains(e.pos())`
4. **Negrito nos tokens GPIO** — removido `bold=True` de `gpio_fmt` em `_build_rules()`
5. **IDE começa vazia** — `_load_project_or_defaults()` não abre arquivos, só define `_active = ""`

---

## Convenções de código

- `_cmd_*` → responde a ações do usuário (toolbar, menu, shortcut)
- `_do_*` → operações internas (autosave, compilação)
- `@pyqtSlot()` → obrigatório em todos os slots conectados a sinais PyQt
- `QMessageBox(self)` + `WindowModal` → nunca usar métodos estáticos de QMessageBox
- Não usar `bold=True` em nenhum token do highlighter
- Extensão padrão de arquivos novos: `.py`
- Sidebar: apenas recentes, nunca lista fixa do projeto

---

## Mapa GPIO Orange Pi 4 Pro (RK3399) — BOARD mode

| Físico | Nome   | Função típica |
|--------|--------|---------------|
| 3      | PA11   | SDA I2C       |
| 5      | PA12   | SCL I2C       |
| 7      | PA6    | GPIO IN/OUT   |
| 8      | PA13   | UART TX       |
| 11     | PB3    | GPIO IN/OUT   |
| 13     | PB4    | GPIO IN/OUT   |
| 19     | PC0    | SPI MOSI      |
| 21     | PC1    | SPI MISO      |
| 23     | PC2    | SPI CLK       |

---

## Próximas funcionalidades planejadas

- [ ] **Monitor serial** — `pyserial` + thread leitora → `log_serial()` no painel Serial
- [ ] **Upload SSH** — `paramiko` + `scp`, host/user/port em `QSettings`
- [ ] **Mapa GPIO interativo** — janela com pinout visual 40-pin da Orange Pi 4 Pro
- [ ] **Autoformatação Python** — `black` via subprocess
- [ ] **Busca/substituição** — Ctrl+F abre QDialog no editor
- [ ] **Configurações** — diálogo: SSH host, baud serial, diretório do projeto, tema
- [ ] **Execução remota** — SSH exec do script .py direto na placa

---

## Como rodar

```bash
cd orangepi_ide
pip install PyQt6
python main.py
```
