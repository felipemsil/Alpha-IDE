# Status Atual — Alpha IDE (Wolf Pi 0)
> Atualizado em: 2026-09-02 | Tarefas 1–81 concluídas

---

## 1. Visão Geral

IDE desktop Python/PyQt6 inspirada no **Arduino IDE 2.x**, voltada para programação de microcontroladores e SBCs. Suporte completo a PIC18F4550 via bootloader HID mikroElektronika, Raspberry Pi Pico/Pico 2, ESP32 e Arduino R4 WiFi.

**Ponto de entrada:** `main.py` → `QApplication` → `MainWindow`

**Paleta de cores:**
- `ACCENT = #e8720c` (laranja)
- `BG_APP = #1a1a1a` / `BG_EDITOR = #1e1e1e` / `BG_BOTTOM = #0d0d0d`

---

## 2. Estrutura de Pastas

```
Alpha IDE/
├── main.py                        ← ponto de entrada
├── requirements.txt
├── analyze_hex.py                 ← analisa Intel HEX vs limites de bootloader
├── NOTAS_MIKROE_HID.md            ← protocolo HID mikroElektronika
├── NOTAS_XC8_FLAGS.md             ← flags XC8 v2+/v3+ validadas
│
├── projetos/                      ← raiz canônica de projetos (Tarefa 81)
│   ├── main_pic18f4550/
│   │   ├── main_pic18f4550.c
│   │   ├── main_pic18f4550.hex
│   │   ├── alphaide.json
│   │   └── build/                 ← intermediários (.o, .p1, .elf, ...)
│   └── teste_oled_texto/
│       ├── teste_oled_texto.c
│       └── alphaide.json
│
├── core/
│   ├── paths.py                   ← projects_root() — fonte única de caminhos
│   ├── theme.py                   ← paleta + QSS global
│   ├── files.py                   ← FileEntry, tokens, default_files()
│   ├── icons.py                   ← ícones SVG QSvgRenderer
│   ├── gpio_env.py                ← TEMPLATES, ScriptRunner
│   ├── board_detector.py          ← VID:PID polling + PicHidDetector + PicMsdDetector
│   ├── snippets.py                ← SNIPPETS + GPIO_COMPLETIONS
│   ├── uploader.py                ← factory get_uploader + todos os uploaders
│   ├── mikroe_hid_uploader.py     ← MikroeHidUploaderThread (QThread, Tarefa 80)
│   ├── pic_uploader.py            ← PicUploader USB CDC (legado)
│   ├── formatter.py               ← autoformatação black
│   ├── session.py                 ← persistência de sessão
│   ├── project_header.py          ← cabeçalho de comentário por linguagem
│   ├── serial_monitor.py          ← monitor serial assíncrono
│   ├── tool_installer.py          ← instalação de ferramentas em background
│   ├── tools_paths.py             ← caminhos de ferramentas (xc8-cc, etc.)
│   └── mikroe_uhb/                ← protocolo HID mikroE (vendorizado, MIT)
│       ├── device.py              ← Command + Device (SYNC/INFO/BOOT/WRITE/ERASE/REBOOT)
│       ├── devkit.py              ← DevKitModel + PIC18DevKit + transfer(on_progress)
│       ├── hexfile.py             ← parser Intel HEX
│       ├── bootinfo.py            ← BootInfo (McuType, BootStart, EraseBlock, ...)
│       └── hid/generic.py         ← HidApiWrapper (hidapi, sem libusb)
│
└── ui/
    ├── main_window.py             ← MainWindow — orquestra tudo
    ├── menubar.py
    ├── toolbar.py
    ├── sidebar.py
    ├── tabbar.py
    ├── editor.py                  ← CodeEditor + highlighters + autocomplete
    ├── bottom_panel.py            ← Terminal/Erros/Serial/Shell/Plotter
    ├── statusbar.py
    ├── welcome_screen.py          ← tela inicial (sem arquivo aberto)
    ├── new_project_wizard.py      ← wizard 3 páginas: linguagem/placa/nome
    ├── new_project_dialog.py      ← dialog legado de novo arquivo
    ├── settings_dialog.py
    ├── find_bar.py
    ├── autocomplete.py            ← CompletionPopup com API docs
    ├── board_manager.py           ← gerenciador de plataformas
    ├── library_manager.py         ← gerenciador de bibliotecas pip
    ├── serial_plotter.py          ← plotter QPainter em tempo real
    ├── serial_monitor_widget.py   ← monitor serial interativo
    ├── debugger_panel.py          ← painel pdb
    ├── step_debugger.py
    ├── sketchbook_panel.py        ← lista projetos por pasta (Tarefa 81)
    ├── device_file_manager.py     ← gerenciador de arquivos MicroPython no device
    ├── object_inspector.py
    ├── file_browser.py
    ├── repl_panel.py              ← shell Python interativo (QProcess)
    ├── session_panel.py
    └── variables_panel.py
```

---

## 3. Placas Suportadas

| ID | Label | Chip | Linguagem | Upload |
|----|-------|------|-----------|--------|
| `pic18f4550` | PIC18F4550 | PIC18F | C (XC8 v3) | HID mikroE (Ctrl+E) / USB-uC MSD (legado) |
| `rpi_pico` | Raspberry Pi Pico | RP2040 | Python | mpremote |
| `rpi_pico2` | Raspberry Pi Pico 2 | RP2350 | Python | mpremote |
| `esp32` | ESP32 (variantes) | Xtensa LX6 | C | arduino-cli |
| `esp32s3` | ESP32-S3/S2 | Xtensa LX7 | C | arduino-cli |
| `esp32c3` | ESP32-C3 | RISC-V | C | arduino-cli |
| `arduino_r4_wifi` | Arduino UNO R4 WiFi | RA4M1 | C | arduino-cli |

> Orange Pi 4 Pro: código isolado em `legacy_orangepi/` — não aparece mais na IDE principal.

---

## 4. Pipeline PIC18F4550 (completo)

### 4.1 Compilação — `Ctrl+R`

Chamado por `_verify_xc8()` em `main_window.py`:

```
xc8-cc -mcpu=18F4550 -mrom=default,-<BOOTSTART_ALINHADO>-7fff <fonte>.c -o <fonte>.hex
```

- **BOOTSTART**: lido do dispositivo via protocolo HID após cada upload (`boot_start_ready` signal). Enquanto não lido, usa fallback `0x62C0` (confirmado em `USB HID Bootloader_8Mhz.hex`).
- **USB-uC MSD** (drive detectado): usa `-mcodeoffset=0x2000` em vez de `-mrom`.
- Saída: `<projeto>/<nome>.hex` — caminho absoluto logado no Terminal.

### 4.2 Upload — `Ctrl+E`

`MikroeHidUploaderThread(QThread)` em `core/mikroe_hid_uploader.py`:

1. Verifica `hidapi` e presença do dispositivo HID (VID=0x1234, PID=0x0001)
2. Conecta via `HidApiWrapper` (driver HID nativo, sem libusb/Zadig)
3. Lê `BootInfo`: MCU, BootStart, EraseBlock, WriteBlock, BootRev
4. Emite `boot_start_ready(int)` → IDE salva e usa na próxima compilação
5. Valida que `max(hex) < BootStart` — recusa com erro antes de gravar
6. Sequência: `BOOT → SYNC → load HEX → fix_bootloader → transfer → REBOOT`
7. Progresso por bloco via `progress(done, total)` signal

### 4.3 Análise de Hex — `analyze_hex.py`

Ferramenta standalone. Verifica:
- Dados em `>= 0x62C0` (BOOTSTART real mikroE)
- Dados em `< 0x4000` (área USB-uC, irrelevante para HID)
- Dados além de `0x7FFF` (acima da flash física)

### 4.4 BOOTSTART Real (confirmado Tarefa 79)

| Parâmetro | Valor |
|-----------|-------|
| Corpo do bootloader começa em | byte `0x62FC` (word `0x317E`) |
| Alinhado ao bloco de erase (64B) | **`0x62C0`** |
| Flag de compilação | `-mrom=default,-62c0-7fff` |
| Limite seguro da aplicação | `0x00000` – `0x62BF` (~25KB) |

---

## 5. Estrutura de Projetos (Tarefa 81)

```
projetos/
    <nome>/
        <nome>.c        ← fonte principal
        <nome>.hex      ← saída da compilação (caminho absoluto logado)
        alphaide.json   ← metadados: nome, linguagem, placa, bootloader
        build/          ← intermediários XC8: .p1, .o, .elf, .map, ...
```

`alphaide.json` é a **fonte de verdade** da placa alvo:
```json
{"nome": "blink_led", "linguagem": "c", "placa": "pic18f4550", "bootloader": "mikroe_hid"}
```

Função `projects_root()` em `core/paths.py` retorna `<ide>/projetos/` — usada em todos os defaults de diretório (wizard, settings, sidebar).

---

## 6. Regras Críticas

1. `QMessageBox(self)` + `WindowModal` — nunca métodos estáticos
2. `blockSignals(True/False)` ao redor de `tabbar.remove_tab()`
3. Sem `bold=True` nos tokens do highlighter
4. Threads de upload/compilação: sinais via `pyqtSignal` — nunca chamar widgets diretamente
5. `hide()` antes de `deleteLater()` — evita janelas órfãs no Windows
6. `removeWidget()` + `deleteLater()` — nunca `setParent(None)`
7. Upload HID: usar só `hidapi` — nunca Zadig/WinUSB (quebra `mikroBootloader.exe`)
8. `projects_root()` como fonte única de caminhos — nunca hardcodar `~/programas`

---

## 7. API de Logging

```python
self._bottom.log("msg", "ok")       # verde
self._bottom.log("$ cmd", "prompt") # laranja
self._bottom.log("msg", "info")     # azul
self._bottom.log("msg", "muted")    # cinza
self._bottom.log("msg", "err")      # vermelho
self._bottom.log("msg", "warn")     # vermelho escuro
self._bottom.log_error("msg")       # aba Erros + link clicável
self._bottom.log_serial("msg")      # aba Serial + Plotter
```

---

## 8. Dependências

### `requirements.txt`
```
PyQt6>=6.5.0
pyserial>=3.5
hidapi>=0.14.0
black>=23.0
pyflakes>=3.0
mpremote>=0.7.0
esptool>=4.7.0
```

### Ferramentas externas (instalação manual)
- **XC8 v3.00** → `C:\Program Files\Microchip\xc8\v3.00\bin\xc8-cc.exe`
- **MPLAB X IPE** → gravação do bootloader via ICSP
- **arduino-cli** → compilação/upload Arduino/ESP32
- **mikroBootloader.exe** → alternativa de upload (coexiste com a IDE via hidapi)

---

## 9. Tarefas Concluídas (resumo das mais recentes)

| Tarefa | O que foi feito |
|--------|-----------------|
| 77 | Flag `-mrom` corrigida; log de comando completo; `else` sem restrição corrigido |
| 78 | `--ROM=` → `-mrom=default,-7800-7fff`; `NOTAS_XC8_FLAGS.md` criado |
| 79 | BOOTSTART real lido de hex do bootloader: `0x62FC` / `0x62C0`; flag atualizada; `const` removido de `fonte[]` |
| 80 | `MikroeHidUploaderThread(QThread)`: upload HID com progresso por bloco, leitura de BootStart, validação de hex |
| 81 | `core/paths.py`; estrutura `projetos/<nome>/alphaide.json/build/`; Sketchbook por pasta; migração de projetos |
| 87 | Correções: "Salvar tudo" sobrescrevia todos os arquivos com o texto da aba ativa; renomear pela sidebar fazia o mesmo; linhas em branco ganhavam `" "` ao salvar; flag "modificado" agora segue o undo stack; fechar aba descartando não grava mais o texto descartado; crash (`lang`) ao conectar placa ≠ projeto; `sys` ausente em `_run_pip`. Melhorias: gcc/arduino-cli/py_compile/pip em `CompilerThread` (UI não trava); Plotter recebe dados do monitor serial; upload fecha o monitor serial da mesma porta; `sys.excepthook` evita que exceções em slots derrubem a IDE (`alpha_ide_errors.log`) |

---

## 10. Pendências Conhecidas

- **`blink_rd4`**: não encontrado em nenhum dos caminhos pesquisados — criar do zero se necessário
- **Teste de ponta a ponta (Tarefa 79-80)**: hardware real pendente (usuário deve compilar `teste_oled_texto.c` com `const` removido e gravar via Ctrl+E)
- **BOOTSTART dinâmico na compilação**: funciona quando o dispositivo é conectado ANTES de compilar — se compilar sem HID, usa fallback `0x62C0`
- **`settings_dialog.py`**: campo de projeto atualizado para `projects_root()`, mas migração de settings antigos (QSettings com `~/programas`) não é feita automaticamente
- **`detais/optimize.md`**: otimizações técnicas identificadas mas não implementadas (ver `OTIMIZACOES.md`)
