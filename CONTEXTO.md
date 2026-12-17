# CONTEXTO.md — Alpha IDE
> Gerado em 12/12/2026; biblioteca `wifi` e diagnósticos da ESP acrescentados em 17/12/2026. Comece por aqui; leia só o que mudou depois desta data (`git log`, `git status`, datas dos arquivos).

## O que é
IDE desktop em **Python 3.10+ / PyQt6**, inspirada no Arduino IDE 2.x, para programar microcontroladores a partir do Windows. Nomes antigos: "Wolf Pi 0 GPIO IDE", "Hiper IDE", "Orange Pi GPIO IDE". Hoje o nome usado no código é **Alpha IDE** (`main.py`).

Placas atuais (ver `statusatual.md` §3): **PIC18F4550** (C/XC8 v3, upload por bootloader HID mikroElektronika), **Raspberry Pi Pico / Pico 2** (MicroPython, mpremote), **ESP32 / S3 / C3** (C/Arduino via arduino-cli, ou MicroPython), **Arduino UNO R4 WiFi** (arduino-cli). A **Orange Pi 4 Pro saiu da IDE principal**: o código dela está isolado em `legacy_orangepi/` e `core/opi_archive/`.

## Mapa das pastas
- `main.py` — ponto de entrada; instala um `sys.excepthook` que grava exceções em `alpha_ide_errors.log` e mostra no Terminal sem derrubar a IDE.
- `core/` — lógica sem interface (na maior parte):
  - `paths.py` — `IDE_ROOT`, `projects_root()` (= `<ide>/projetos/`), `icon_path()`. Fonte única de caminhos.
  - `theme.py`, `icons.py`, `files.py`, `snippets.py`, `formatter.py` (black), `session.py`, `project_header.py`.
  - `gpio_env.py` — `TEMPLATES{}` e `ScriptRunner`.
  - `board_detector.py` — polling USB VID:PID (pyserial), `PicHidDetector`, `PicMsdDetector`, `PicHidActiveScanner`.
  - `uploader.py` — `get_uploader` e uploaders (mpremote, arduino-cli…).
  - `xc8_compiler.py` — `CompilerThread` genérica (XC8, gcc, arduino-cli, py_compile) fora da thread da UI; `Xc8CompilerThread`.
  - `xc8_sources.py`, `tools_paths.py` (caminho do xc8-cc etc.), `tool_installer.py` (`ToolInstallWorker`).
  - `mikroe_hid_uploader.py`, `mikroe_hid_session.py`, `pic18_hid_flash.py`, `mikroe_uhb/` (protocolo HID mikroE vendorizado, MIT, via `hidapi`), `pic_uploader.py` (USB CDC, legado).
  - `serial_monitor.py` — monitor serial assíncrono.
  - `libraries.py` — bibliotecas por plataforma: `pic18_xc8` (pastas em `bibliotecas/pic18_xc8/`), `arduino` (arduino-cli), `micropython` (`/lib` da placa via mpremote). Sem Qt; `plataforma_para(board_id, linguagem)`.
  - `ai_context.py` (`McuKnowledge`, `EditorContext`) e `ai_service.py` (`OllamaClient`, QtNetwork, NDJSON) — assistente local.
- `ui/` — interface. `main_window.py` (~116 KB) orquestra tudo; comandos `_cmd_*` (novo/abrir/salvar, `_cmd_verify`, `_cmd_run_script`, `_cmd_pic_hid_upload`, `_cmd_upload`, `_cmd_board_manager`, `_cmd_library_manager`, `_cmd_format`, `_cmd_debug`, `_cmd_settings`, `_cmd_git_versions`…). Demais: `editor.py` (CodeEditor + highlighters + sugestão de IA em cinza), `autocomplete.py`, `bottom_panel.py` (Terminal/Erros/Serial/Shell/Plotter), `statusbar.py`, `sidebar.py`, `tabbar.py`, `toolbar.py`, `menubar.py`, `welcome_screen.py`, `new_project_wizard.py` (3 páginas), `new_project_dialog.py` (legado), `board_manager.py`, `library_manager.py`, `serial_plotter.py`, `serial_monitor_widget.py`, `debugger_panel.py`, `step_debugger.py`, `sketchbook_panel.py`, `device_file_manager.py` (arquivos no MicroPython), `repl_panel.py`, `git_dialog.py` (somente leitura: status/log/diff), `ai_panel.py`, `ai_controller.py`, `settings_dialog.py`, `find_bar.py` etc.
- `bibliotecas/` — bibliotecas do usuário: `arduino/OledLobo`, `micropython/oled_lobo`, `pic18_xc8/{oled_sh1106, esp_at, dac_mcp4725, wifi}`. Documentação delas em `documentacao/` (`wifi.md` desde 15/12/2026).
- `projetos/<nome>/` — projetos do usuário: `<nome>.c|.py|.ino`, `<nome>.hex`, `alphaide.json` (fonte de verdade da placa: `{"nome","linguagem","placa","bootloader"}`) e `build/` (intermediários XC8, ignorados no git).
- `templates/app_mikrobootloader.lkr`, `USB HID BootLoader/` (exe e manual do mikroBootloader), `assets/` (ícone), `analyze_hex.py` (confere HEX contra os limites do bootloader).
- Documentos: `statusatual.md` (status mais completo, 02/09/2026, tarefas 1–87), `NOTAS_MIKROE_HID.md`, `NOTAS_XC8_FLAGS.md`, `VALIDACAO_HEX_BLINK_RD4.md`, `OTIMIZACOES.md`, `VERSIONAMENTO.md`, `AI/README.md` (assistente atual). **Desatualizados**: `README.md` (fala de Orange Pi/“Hiper IDE”), `CONTEXTO_PROJETO.md` (21/07; as pendências de widgets desconectados já foram resolvidas), `AI/CLAUDE.md`, `detais/`, `atualizacoes/CLAUDE.md`. O `CLAUDE.md` da raiz guarda os prompts de implementação originais.

## Como rodar e testar
- Dependências (`requirements.txt`): PyQt6>=6.5, pyserial>=3.5, hidapi>=0.14, black, pyflakes, mpremote, esptool.
- Rodar: `python main.py` (ou `start.bat`; `iniciar.vbs` / `registrar_executar.vbs` para iniciar sem console).
- Testes (offscreen, sem hardware nem Ollama real): `python -B -m unittest discover -s tests -v`. `tests/test_ai.py` (contexto MCU, editor, controller, transporte Ollama com servidor fake, integração da MainWindow) e `tests/test_versions.py` (GitDialog em repositórios temporários). Na raiz há ainda `test_headless.py` e `test_pic_detect.py`.
- Ferramentas externas: XC8 v3.00 (`C:\Program Files\Microchip\xc8\v3.00\bin\xc8-cc.exe`), arduino-cli, MPLAB X IPE (gravar o bootloader por ICSP), Ollama com `qwen2.5-coder:7b` em `http://127.0.0.1:11434`.

## Pipeline PIC18F4550
- Compilar (Ctrl+R): `xc8-cc -mcpu=18F4550 -mrom=default,-<BOOTSTART>-7fff`; BOOTSTART lido do dispositivo via HID, fallback **0x62C0**. Com drive USB-uC MSD: `-mcodeoffset=0x2000`.
- Enviar (Ctrl+E): `MikroeHidUploaderThread` — HID VID 0x1234 / PID 0x0001, lê BootInfo, recusa HEX que passe de BootStart, `BOOT→SYNC→HEX→fix_bootloader→transfer→REBOOT`.

## Assistente de IA (local)
Painel à direita (Ctrl+Alt+A), chat por `/api/chat`, sugestão inline por `/api/generate` com FIM do Qwen (`raw=true`) após 1,4 s; Tab aceita, Esc descarta, Alt+\ pede manual; Ctrl+Espaço lista APIs das bibliotecas da placa. Preferência em `QSettings` `ai/inline_enabled`. Contexto montado com `AI/SYSTEM_PROMPT.md`, perfis de MCU e headers de `bibliotecas/`. Trocar arquivo/placa/linguagem zera a conversa. Nada é executado automaticamente.

## Regras e convenções
1. `QMessageBox(self)` + `WindowModal`; nunca métodos estáticos.
2. `blockSignals(True/False)` em volta de `tabbar.remove_tab()`.
3. Sem `bold=True` nos tokens do highlighter.
4. Threads falam com a UI só por `pyqtSignal`; compilação/pip/upload em QThread.
5. `hide()` antes de `deleteLater()`; `removeWidget()` + `deleteLater()`, nunca `setParent(None)`.
6. Upload HID só com `hidapi`, nunca Zadig/WinUSB (quebra o `mikroBootloader.exe`).
7. Caminhos sempre por `core/paths.py` (`projects_root()`), nunca `~/programas` fixo.
8. Log: `self._bottom.log(msg, "ok|prompt|info|muted|err|warn")`, `log_error`, `log_serial` (alimenta também o Plotter).
9. Subprocessos no Windows com `CREATE_NO_WINDOW`. Código e mensagens em português.
10. Persistência em `QSettings` (projeto, porta serial, recentes, última placa, placa/linguagem por arquivo via MD5 do caminho).

## Estado do git
Último commit: `56ab39d` (18/08/2026). **Muito trabalho sem commit**: quase todo `core/` e `ui/` modificado e vários módulos novos não rastreados (IA, bibliotecas, HID mikroE, paths, git_dialog, tests, bibliotecas/, projetos/, legacy_orangepi/). Não há remoto. Commits ficam com o usuário/aplicativo.

## Pendências conhecidas
- Teste de ponta a ponta no hardware (compilar e gravar via Ctrl+E) ainda pendente segundo `statusatual.md`.
- BOOTSTART: sem o PIC conectado antes de compilar, usa o fallback 0x62C0 (`OTIMIZACOES.md` §1 propõe guardar em `QSettings`).
- Migração de settings antigos (`~/programas`) para `projects_root()` não é automática.
- `_cmd_upload` para Orange Pi via SSH nunca foi implementado (Orange Pi está no legado).
- `OTIMIZACOES.md`: o item 2 (XC8 em QThread) já foi feito em `core/xc8_compiler.py`; os demais (limite de linhas no terminal, cache de regras do highlighter etc.) não foram conferidos.
- `README.md` e `CONTEXTO_PROJETO.md` precisam ser atualizados para a Alpha IDE atual.
- ESP32-C3 (firmware AT) ainda não respondeu ao PIC. Biblioteca `wifi` (15/12, sobre a `esp_at`: `WIFI_Iniciar`, `WIFI_CriarRede`, `WIFI_Conectar`, `WIFI_Desconectar`, `WIFI_IP`) só compilada; exemplo em `projetos/exemplo_wifi/`. Projetos de diagnóstico de 15/12: `diag_rc7` (o RC7 lê os 3,3 V da ESP? o clock é mesmo 8 MHz?), `esp_boot_log` (mostra no OLED o log de boot da ESP), `wifi_teste` (manda criar a rede "teste" sem ler resposta, em vários bauds; o PC confirma). Resultados no hardware não registrados. Esses projetos usam o LED em **RA4**.
