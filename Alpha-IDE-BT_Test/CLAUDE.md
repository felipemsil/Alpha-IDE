# CLAUDE.md — Orange Pi / ESP32 / Pico GPIO IDE

> **Para o Claude Code.**
> IDE desktop Python/PyQt6 inspirada no **Arduino IDE 2.x**.
> Cada prompt abaixo é autossuficiente. Leia as regras antes de qualquer alteração.

---

## Estrutura atual do projeto

```
orangepi_ide/
├── main.py
├── requirements.txt
├── core/
│   ├── theme.py          # cores — ACCENT=#e8720c BG_APP=#1a1a1a
│   ├── files.py          # FileEntry, tokens Python/C, default_files()
│   ├── icons.py          # ícones SVG QSvgRenderer 60px/3×DPI
│   ├── gpio_env.py       # TEMPLATES{} — Orange Pi + ESP32 + Pico
│   ├── board_detector.py # detecção USB VID:PID automática
│   └── snippets.py       # SNIPPETS{} expansíveis via Tab
└── ui/
    ├── main_window.py    # MainWindow — orquestra tudo
    ├── menubar.py        # QMenuBar dark
    ├── toolbar.py        # ToolbarButton SVG
    ├── sidebar.py        # Recentes + pinos GPIO
    ├── tabbar.py         # Abas com borda laranja
    ├── editor.py         # CodeEditor + PythonHighlighter + CHighlighter
    ├── bottom_panel.py   # Terminal / Erros / Serial / GPIO Monitor
    ├── statusbar.py      # Placa + Linguagem + Cursor
    └── board_detector.py # (usa core/board_detector.py)
```

---

## Placas suportadas

| Placa | ID | Linguagem padrão | GPIO Map |
|-------|-----|-----------------|---------|
| Orange Pi 4 Pro | `orangepi4pro` | Python | ✅ |
| Raspberry Pi Pico | `rpi_pico` | Python | ❌ |
| Raspberry Pi Pico 2 | `rpi_pico2` | Python | ❌ |
| ESP32 | `esp32` | C | ❌ |
| ESP32-S3 | `esp32s3` | C | ❌ |
| ESP32-C3 | `esp32c3` | C | ❌ |

---

## Regras absolutas

1. `QMessageBox(self)` + `WindowModal` — nunca métodos estáticos
2. `blockSignals(True/False)` ao redor de `tabbar.remove_tab()`
3. Sem `bold=True` em tokens do highlighter
4. Extensão padrão: `.py`; para ESP32 com linguagem C: `.c`
5. Sidebar: apenas recentes, nunca lista completa
6. Sinais de threads chegam via `pyqtSignal` — nunca chamar widgets de threads
7. `hide()` antes de `deleteLater()` — evita janelas órfãs no Windows
8. Nunca usar `setParent(None)` — usar `removeWidget()` + `deleteLater()`

---

## Referência técnica

### Logar no terminal
```python
self._bottom.log("msg", "ok")      # verde
self._bottom.log("$ cmd", "prompt")# laranja
self._bottom.log("msg", "info")    # azul
self._bottom.log("msg", "muted")   # cinza
self._bottom.log("msg", "err")     # vermelho
self._bottom.log("msg", "warn")    # vermelho escuro
self._bottom.log_error("msg")      # aba Erros
```

### Placa atual
```python
board = self._statusbar.current_board
# board["id"], board["label"], board["lang"], board["gpio_map"]
```

### Adicionar ícone SVG
```python
def icon_nome() -> QIcon:
    return _svg_icon(_bg_rect() + '<polyline points="..." stroke="#6dba6d" .../>')
```

---

## PROMPT 1 — Board Manager (Gerenciador de Placas)

**Inspiração:** Arduino IDE → sidebar "Boards Manager" — instala/remove suporte a novas placas.
**Arquivos:** `ui/board_manager.py` (criar), `ui/main_window.py`, `ui/menubar.py`

```
Crie ui/board_manager.py com um QDialog de gerenciamento de placas.

Requisitos:

=== ui/board_manager.py ===

class BoardManagerDialog(QDialog):
    """
    Gerenciador de pacotes de placa.
    Lista plataformas instaladas e permite instalar novas via arduino-cli ou pip.
    Visual: dark, modal, 640×480px.
    """

    # Plataformas conhecidas com comandos de instalação
    PLATFORMS = [
        {
            "name":    "Orange Pi (OPi.GPIO)",
            "id":      "orangepi",
            "desc":    "Suporte GPIO para Orange Pi 4 Pro via OPi.GPIO",
            "install": ["pip", "install", "OPi.GPIO"],
            "check":   "OPi.GPIO",
            "icon":    "🟠",
        },
        {
            "name":    "Raspberry Pi Pico (MicroPython)",
            "id":      "rpi_pico_mp",
            "desc":    "MicroPython para Pico — instala mpremote + esptool",
            "install": ["pip", "install", "mpremote", "esptool"],
            "check":   "mpremote",
            "icon":    "🫐",
        },
        {
            "name":    "ESP32 (esptool + mpremote)",
            "id":      "esp32_tools",
            "desc":    "Ferramentas de flash para ESP32 com MicroPython",
            "install": ["pip", "install", "esptool", "mpremote"],
            "check":   "esptool",
            "icon":    "⚡",
        },
        {
            "name":    "ESP-IDF (ESP32 C/C++)",
            "id":      "esp_idf",
            "desc":    "Framework oficial Espressif — instalação via script",
            "install": None,   # requer instalação manual, mostra instruções
            "check":   "idf.py",
            "icon":    "⚡",
        },
        {
            "name":    "Arduino CLI",
            "id":      "arduino_cli",
            "desc":    "CLI oficial Arduino — compila e faz upload de sketches",
            "install": None,   # mostra link de download
            "check":   "arduino-cli",
            "icon":    "🔵",
        },
        {
            "name":    "black (formatador Python)",
            "id":      "black",
            "desc":    "Autoformatação de código Python",
            "install": ["pip", "install", "black"],
            "check":   "black",
            "icon":    "🐍",
        },
        {
            "name":    "pyflakes (linter Python)",
            "id":      "pyflakes",
            "desc":    "Análise estática de código Python",
            "install": ["pip", "install", "pyflakes"],
            "check":   "pyflakes",
            "icon":    "🐍",
        },
    ]

    board_installed = pyqtSignal(str)   # emite id da plataforma instalada

Layout:
    - Cabeçalho: título "Gerenciador de Placas e Ferramentas" + campo de busca
    - Lista de plataformas: QListWidget estilizado dark
      Cada item mostra: ícone | nome | status (✓ Instalado / – Não instalado) | botão
      Botão: "Instalar" ou "Verificar" (se install=None)
    - Painel lateral: descrição da plataforma selecionada + log de instalação
    - Rodapé: botão Fechar

Ao clicar "Instalar":
    - Executa o comando pip em QThread separada
    - Exibe output linha a linha no log interno do dialog
    - Ao finalizar: atualiza status do item
    - Emite board_installed(id)

Ao clicar "Verificar" (plataformas sem pip):
    - Tenta shutil.which("idf.py") ou "arduino-cli"
    - Se encontrado: mostra "✓ Encontrado em: <caminho>"
    - Se não: mostra instruções de instalação manual em QLabel linkado

Verificação inicial (ao abrir o dialog):
    - Para cada plataforma, verifica em background se está instalada
    - Usa shutil.which() para executáveis ou subprocess para módulos pip

=== ui/main_window.py ===
- Importar BoardManagerDialog
- Adicionar _cmd_board_manager():
    def _cmd_board_manager(self):
        dlg = BoardManagerDialog(self)
        dlg.board_installed.connect(
            lambda bid: self._bottom.log(f"Plataforma instalada: {bid}", "ok")
        )
        dlg.exec()
- Conectar em menu Ferramentas

=== ui/menubar.py ===
- Adicionar em m_tools:
    a_board_mgr = m_tools.addAction("Gerenciador de Placas...")
    a_board_mgr.setShortcut(QKeySequence("Ctrl+Shift+B"))
- Adicionar em _actions: "board_manager": a_board_mgr
```

---

## PROMPT 2 — Library Manager (Gerenciador de Bibliotecas)

**Inspiração:** Arduino IDE → sidebar "Library Manager" — instala bibliotecas de terceiros.
**Arquivos:** `ui/library_manager.py` (criar), `ui/main_window.py`, `ui/menubar.py`

```
Crie ui/library_manager.py com QDialog de gerenciamento de bibliotecas Python/C.

=== ui/library_manager.py ===

class LibraryManagerDialog(QDialog):
    """
    Gerenciador de bibliotecas para as placas suportadas.
    Permite buscar e instalar pacotes pip relevantes para GPIO/IoT.
    Visual: dark, 700×500px, não-bloqueante (WindowModal).
    """

    # Catálogo curado de bibliotecas relevantes
    CATALOG = [
        # Orange Pi / GPIO
        {"name":"OPi.GPIO",      "desc":"GPIO para Orange Pi (drop-in RPi.GPIO)", "tags":["gpio","orangepi"]},
        {"name":"OrangePi.GPIO", "desc":"GPIO alternativo para Orange Pi",          "tags":["gpio","orangepi"]},
        {"name":"smbus2",        "desc":"Comunicação I2C via smbus",                "tags":["i2c","sensor"]},
        {"name":"spidev",        "desc":"Comunicação SPI nativa Linux",             "tags":["spi"]},
        {"name":"pyserial",      "desc":"Comunicação serial USB/UART",              "tags":["serial","uart"]},
        # MicroPython / Pico / ESP32
        {"name":"mpremote",      "desc":"Upload e REPL para MicroPython via USB",  "tags":["pico","esp32","micropython"]},
        {"name":"esptool",       "desc":"Flash de firmware para ESP32/ESP8266",    "tags":["esp32","flash"]},
        {"name":"rshell",        "desc":"Shell remoto para MicroPython",            "tags":["pico","esp32","micropython"]},
        # Sensores
        {"name":"adafruit-blinka","desc":"Compatibilidade CircuitPython no Linux", "tags":["sensor","i2c"]},
        {"name":"RPi.GPIO",      "desc":"GPIO Raspberry Pi (referência)",           "tags":["gpio"]},
        {"name":"paho-mqtt",     "desc":"Cliente MQTT para IoT",                   "tags":["iot","mqtt","wifi"]},
        {"name":"flask",         "desc":"Servidor web leve para API GPIO",         "tags":["web","api"]},
        {"name":"requests",      "desc":"HTTP para ESP32/Pico com MicroPython",    "tags":["http","wifi"]},
        # Ferramentas dev
        {"name":"black",         "desc":"Formatação automática Python",             "tags":["dev","tools"]},
        {"name":"pyflakes",      "desc":"Linting estático Python",                 "tags":["dev","tools"]},
        {"name":"luma.oled",     "desc":"Driver display OLED SSD1306 via I2C",    "tags":["display","i2c"]},
        {"name":"Pillow",        "desc":"Processamento de imagem",                  "tags":["image","display"]},
    ]

Layout (2 colunas):
    Coluna esquerda (300px):
        - Campo de busca (filtra em tempo real por nome, desc e tags)
        - QListWidget com itens: nome em branco + desc em cinza + tags em laranja
        - Ao selecionar: atualiza coluna direita

    Coluna direita (expandível):
        - Nome grande + versão instalada (se houver)
        - Descrição completa
        - Tags como badges coloridos
        - Botão "Instalar" (verde) ou "Atualizar" ou "Desinstalar"
        - Log de instalação (QTextEdit somente leitura)

Ao clicar "Instalar":
    - subprocess.Popen(["pip", "install", nome], stdout/stderr PIPE)
    - Lê output em QThread, exibe linha a linha no log
    - Ao terminar com sucesso: troca botão para "Desinstalar"

Verificação de instalado:
    - subprocess.run([sys.executable, "-m", "pip", "show", nome])
    - returncode == 0 → instalado, extrai "Version:" do stdout

=== ui/main_window.py ===
- Importar e adicionar _cmd_library_manager():
    def _cmd_library_manager(self):
        dlg = LibraryManagerDialog(self)
        dlg.exec()
- Conectar em menu Ferramentas

=== ui/menubar.py ===
- Adicionar em m_tools:
    a_lib_mgr = m_tools.addAction("Gerenciador de Bibliotecas...")
    a_lib_mgr.setShortcut(QKeySequence("Ctrl+Shift+I"))
- Adicionar em _actions: "lib_manager": a_lib_mgr
```

---

## PROMPT 3 — Serial Plotter (gráfico em tempo real)

**Inspiração:** Arduino IDE → Serial Plotter — exibe dados seriais em gráfico de linha.
**Arquivos:** `ui/serial_plotter.py` (criar), `ui/bottom_panel.py`, `ui/main_window.py`

```
Crie ui/serial_plotter.py com gráfico de linha em tempo real dos dados seriais.

=== ui/serial_plotter.py ===

class SerialPlotter(QWidget):
    """
    Plotter de dados seriais em tempo real.
    Lê linhas do serial no formato:
        "valor"           → uma série
        "v1,v2,v3"        → múltiplas séries
        "nome:valor"      → série com nome
        "n1:v1,n2:v2"     → múltiplas séries com nome
    Exibe até MAX_POINTS pontos por série (janela deslizante).
    Usa QPainter — sem dependências externas (sem matplotlib).
    """

    MAX_POINTS  = 200
    COLORS      = ["#e8720c", "#5aaaee", "#6dba6d", "#c586c0",
                   "#dcdcaa", "#4ec9b0", "#ce9178", "#ff6666"]
    GRID_COLOR  = "#2a2a2a"
    BG_COLOR    = "#111111"
    AXIS_COLOR  = "#444444"
    TEXT_COLOR  = "#888888"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._series: dict[str, list[float]] = {}   # nome → lista de valores
        self._paused = False
        self.setMinimumHeight(200)
        self.setStyleSheet(f"background: {self.BG_COLOR};")

    def add_data_line(self, line: str):
        """Parseia uma linha do serial e adiciona às séries."""
        if self._paused:
            return
        line = line.strip()
        if not line:
            return
        try:
            # Tenta parsear pares "nome:valor,nome:valor"
            parts = line.split(",")
            values = {}
            for part in parts:
                if ":" in part:
                    k, v = part.split(":", 1)
                    values[k.strip()] = float(v.strip())
                else:
                    values[f"ch{len(values)+1}"] = float(part.strip())
            for name, val in values.items():
                if name not in self._series:
                    self._series[name] = []
                self._series[name].append(val)
                if len(self._series[name]) > self.MAX_POINTS:
                    self._series[name].pop(0)
            self.update()
        except ValueError:
            pass   # linha não numérica — ignora

    def clear(self):
        self._series.clear()
        self.update()

    def paintEvent(self, event):
        if not self._series:
            p = QPainter(self)
            p.setPen(QColor(self.TEXT_COLOR))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Aguardando dados seriais...\nFormato: valor  ou  v1,v2  ou  nome:valor")
            p.end()
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        pad = 45  # margem para eixos

        # Fundo
        p.fillRect(self.rect(), QColor(self.BG_COLOR))

        # Calcula min/max global
        all_vals = [v for series in self._series.values() for v in series]
        if not all_vals:
            p.end(); return
        vmin, vmax = min(all_vals), max(all_vals)
        if vmax == vmin:
            vmax = vmin + 1

        # Grid horizontal (5 linhas)
        p.setPen(QPen(QColor(self.GRID_COLOR), 1, Qt.PenStyle.DashLine))
        for i in range(6):
            y = pad + (h - 2*pad) * i / 5
            p.drawLine(pad, int(y), w - pad, int(y))
            val = vmax - (vmax - vmin) * i / 5
            p.setPen(QColor(self.TEXT_COLOR))
            p.setFont(QFont("monospace", 8))
            p.drawText(0, int(y) - 8, pad - 4, 16,
                       Qt.AlignmentFlag.AlignRight, f"{val:.1f}")
            p.setPen(QPen(QColor(self.GRID_COLOR), 1, Qt.PenStyle.DashLine))

        # Eixos
        p.setPen(QPen(QColor(self.AXIS_COLOR), 1))
        p.drawLine(pad, pad, pad, h - pad)
        p.drawLine(pad, h - pad, w - pad, h - pad)

        # Séries
        def to_px(idx, val, total):
            x = pad + (w - 2*pad) * idx / max(total - 1, 1)
            y = h - pad - (h - 2*pad) * (val - vmin) / (vmax - vmin)
            return int(x), int(y)

        for si, (name, data) in enumerate(self._series.items()):
            color = QColor(self.COLORS[si % len(self.COLORS)])
            pen = QPen(color, 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            for i in range(len(data) - 1):
                x1, y1 = to_px(i, data[i], len(data))
                x2, y2 = to_px(i+1, data[i+1], len(data))
                p.drawLine(x1, y1, x2, y2)

            # Legenda
            legend_x = pad + 8 + si * 80
            p.fillRect(legend_x, 6, 10, 10, color)
            p.setPen(QColor(self.TEXT_COLOR))
            p.setFont(QFont("monospace", 9))
            last = data[-1] if data else 0
            p.drawText(legend_x + 14, 6, 70, 14,
                       Qt.AlignmentFlag.AlignVCenter,
                       f"{name}: {last:.2f}")
        p.end()

=== ui/bottom_panel.py ===
- Adicionar 5ª aba "Plotter":
    from ui.serial_plotter import SerialPlotter
    self._plotter = SerialPlotter()
    # Adicionar como nova aba via add_tab("Plotter", self._plotter)

- Conectar: quando SerialReaderThread emite data_received,
  também chamar self._plotter.add_data_line(line)

- Adicionar método: def open_plotter(self): self._switch(índice_do_plotter)

=== ui/main_window.py ===
- Conectar botão "Plotter serial" do menu → self._bottom.open_plotter()
```

---

## PROMPT 4 — Upload real via arduino-cli / esptool / mpremote

**Inspiração:** Arduino IDE → botão Upload — compila e envia para a placa.
**Arquivos:** `core/uploader.py` (criar), `ui/main_window.py`

```
Crie core/uploader.py com classes de upload para cada tipo de placa.

=== core/uploader.py ===

"""
Upload de scripts/firmware para placas suportadas.
Cada Uploader segue o mesmo contrato de callbacks do ScriptRunner:
    on_output(line, level)
    on_finish(return_code)
"""

import sys
import subprocess
import threading
from pathlib import Path
from typing import Callable


class _BaseUploader:
    def __init__(self,
                 script_path: Path,
                 port: str,
                 on_output: Callable[[str, str], None],
                 on_finish: Callable[[int], None]):
        self._path      = script_path
        self._port      = port
        self._on_output = on_output
        self._on_finish = on_finish

    def _run_cmd(self, cmd: list, timeout: int = 120):
        """Executa comando e captura output linha a linha."""
        self._on_output(f"$ {' '.join(cmd)}", "prompt")
        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1,
                creationflags=(subprocess.CREATE_NO_WINDOW
                               if sys.platform == "win32" else 0)
            )
            for line in iter(proc.stdout.readline, ""):
                self._on_output(line.rstrip(), "muted")
            proc.stdout.close()
            rc = proc.wait(timeout=timeout)
            self._on_finish(rc)
        except FileNotFoundError as e:
            self._on_output(f"Ferramenta não encontrada: {e}", "err")
            self._on_finish(-1)
        except Exception as e:
            self._on_output(str(e), "err")
            self._on_finish(-1)

    def upload(self):
        raise NotImplementedError


class MpremoteUploader(_BaseUploader):
    """
    Upload de .py para Pico/ESP32 com MicroPython via mpremote.
    Copia o arquivo como main.py na placa e reinicia.
    """
    def upload(self):
        def _run():
            port_arg = f"connect={self._port}" if self._port else "auto"
            # Copia como main.py
            self._run_cmd([
                "mpremote", port_arg,
                "cp", str(self._path), ":main.py",
            ])
        threading.Thread(target=_run, daemon=True).start()


class EsptoolFlasher(_BaseUploader):
    """
    Flash de firmware .bin para ESP32 via esptool.
    Usado para instalar/atualizar MicroPython.
    """
    def __init__(self, firmware_path: Path, port: str,
                 chip: str = "esp32", **kwargs):
        super().__init__(firmware_path, port, **kwargs)
        self._chip = chip

    def upload(self):
        def _run():
            self._on_output("Apagando flash...", "info")
            self._run_cmd([
                "esptool.py", "--chip", self._chip,
                "--port", self._port, "erase_flash"
            ])
        threading.Thread(target=_run, daemon=True).start()


class ArduinoCliUploader(_BaseUploader):
    """
    Compila e faz upload usando arduino-cli.
    Requer arduino-cli instalado e plataforma configurada.
    """
    def __init__(self, script_path: Path, port: str,
                 fqbn: str, **kwargs):
        super().__init__(script_path, port, **kwargs)
        self._fqbn = fqbn

    FQBN_MAP = {
        "esp32":       "esp32:esp32:esp32",
        "esp32s3":     "esp32:esp32:esp32s3",
        "esp32c3":     "esp32:esp32:esp32c3",
        "rpi_pico":    "rp2040:rp2040:rpipico",
        "arduino_uno": "arduino:avr:uno",
    }

    def upload(self):
        def _run():
            sketch_dir = self._path.parent
            # Compila
            self._on_output(f"Compilando {self._path.name}...", "info")
            rc_compile = subprocess.run([
                "arduino-cli", "compile",
                "--fqbn", self._fqbn,
                str(sketch_dir)
            ], capture_output=True, text=True)
            if rc_compile.returncode != 0:
                for line in rc_compile.stderr.splitlines():
                    self._on_output(line, "err")
                self._on_finish(rc_compile.returncode)
                return
            self._on_output("Compilação OK — enviando...", "ok")
            # Upload
            self._run_cmd([
                "arduino-cli", "upload",
                "--fqbn", self._fqbn,
                "--port", self._port,
                str(sketch_dir)
            ])
        threading.Thread(target=_run, daemon=True).start()


def get_uploader(board_id: str, script_path: Path, port: str,
                 on_output, on_finish) -> _BaseUploader | None:
    """
    Factory: retorna o uploader correto para a placa.
    """
    if board_id in ("rpi_pico", "rpi_pico2"):
        return MpremoteUploader(script_path, port, on_output, on_finish)
    if board_id in ("esp32", "esp32s3", "esp32c3"):
        fqbn = ArduinoCliUploader.FQBN_MAP.get(board_id, "esp32:esp32:esp32")
        return ArduinoCliUploader(script_path, port, fqbn, on_output, on_finish)
    # Orange Pi — sem upload dedicado (executa via SSH ou local)
    return None

=== ui/main_window.py ===

- Importar: from core.uploader import get_uploader

- Substituir _cmd_upload() por versão real:

    @pyqtSlot()
    def _cmd_upload(self):
        if not self._active:
            return
        self._flush_editor_to_file(self._active)
        self._save_to_disk(self._active)

        board = self._statusbar.current_board
        port  = self._settings.value("serial/port", "")

        if not port:
            self._bottom.log(
                "Porta serial não configurada. Abra Configurações (Ctrl+,).", "warn"
            )
            return

        uploader = get_uploader(
            board["id"],
            self._project_dir / self._active,
            port,
            on_output=lambda l, lv: self._bridge.output_ready.emit(l, lv),
            on_finish=lambda rc:    self._bridge.finished.emit(rc),
        )
        if uploader is None:
            self._bottom.log(
                f"Upload não implementado para {board['label']}. "
                "Use SSH ou execute localmente.", "warn"
            )
            return

        self._toolbar.set_verify_busy(True)
        self._bottom.log(
            f"Enviando {self._active} → {board['label']} em {port}...", "info"
        )
        uploader.upload()
```

---

## PROMPT 5 — Debugger simples (breakpoint + inspecionar variáveis)

**Inspiração:** Arduino IDE 2 → Debugger com J-Link / Atmel-ICE.
**Adaptação:** breakpoints visuais no editor + execução passo-a-passo via `pdb` (Python).
**Arquivos:** `ui/debugger_panel.py` (criar), `ui/editor.py`, `ui/main_window.py`

```
Implemente um debugger básico para scripts Python usando pdb em subprocesso.

=== ui/debugger_panel.py ===

class DebuggerPanel(QWidget):
    """
    Painel de depuração com:
    - Botões: Iniciar, Pausar, Continuar, Próximo, Entrar, Sair, Parar
    - Lista de variáveis locais (QTreeWidget: nome | tipo | valor)
    - Stack trace (QListWidget)
    - Campo de expressão (avaliar expressão arbitrária via pdb)
    Comunicação com pdb via stdin/stdout do subprocesso.
    """

    step_reached = pyqtSignal(int)   # número da linha atual

    # Comandos pdb
    CMD_CONTINUE = "c\n"
    CMD_NEXT     = "n\n"
    CMD_STEP     = "s\n"
    CMD_RETURN   = "r\n"
    CMD_QUIT     = "q\n"
    CMD_LOCALS   = "p locals()\n"
    CMD_WHERE    = "w\n"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc   = None
        self._thread = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra de botões
        btn_bar = QWidget()
        btn_bar.setFixedHeight(32)
        btn_bar.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        bl = QHBoxLayout(btn_bar)
        bl.setContentsMargins(6, 4, 6, 4)
        bl.setSpacing(4)

        icons_labels = [
            ("▶", "Iniciar",  self.start_debug),
            ("⏸", "Pausar",   lambda: self._send(self.CMD_NEXT)),
            ("→", "Próximo",  lambda: self._send(self.CMD_NEXT)),
            ("↓", "Entrar",   lambda: self._send(self.CMD_STEP)),
            ("↑", "Sair",     lambda: self._send(self.CMD_RETURN)),
            ("■", "Parar",    self.stop_debug),
        ]
        self._btns = {}
        for icon, tip, slot in icons_labels:
            btn = QPushButton(icon)
            btn.setFixedSize(26, 24)
            btn.setToolTip(tip)
            btn.setStyleSheet("QPushButton{background:#222;border:none;color:#aaa;border-radius:3px;font-size:12px;} QPushButton:hover{background:#333;color:#fff;}")
            btn.clicked.connect(slot)
            bl.addWidget(btn)
            self._btns[tip] = btn
        bl.addStretch(1)

        # Expressão
        self._expr = QLineEdit()
        self._expr.setPlaceholderText("Avaliar expressão...")
        self._expr.setFixedWidth(180)
        self._expr.setStyleSheet("background:#1e1e1e;color:#ddd;border:1px solid #333;border-radius:3px;padding:2px 6px;font-size:11px;")
        self._expr.returnPressed.connect(self._eval_expr)
        bl.addWidget(self._expr)
        root.addWidget(btn_bar)

        # Splitter: variáveis | stack
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("QSplitter::handle{background:#1a1a1a;width:1px;}")

        # Variáveis locais
        self._vars = QTreeWidget()
        self._vars.setHeaderLabels(["Variável", "Tipo", "Valor"])
        self._vars.setColumnWidth(0, 100)
        self._vars.setColumnWidth(1, 60)
        self._vars.setStyleSheet("QTreeWidget{background:#1a1a1a;border:none;color:#aaa;font-size:11px;font-family:monospace;} QTreeWidget::item:selected{background:#264f78;}")
        self._vars.header().setStyleSheet("QHeaderView::section{background:#141414;color:#666;border:none;padding:3px 6px;font-size:10px;}")

        # Stack trace
        self._stack = QListWidget()
        self._stack.setStyleSheet("QListWidget{background:#1a1a1a;border:none;color:#888;font-size:10px;font-family:monospace;} QListWidget::item:selected{background:#264f78;}")

        splitter.addWidget(self._vars)
        splitter.addWidget(self._stack)
        splitter.setSizes([280, 200])
        root.addWidget(splitter, 1)

    def start_debug(self, script_path: str):
        """Inicia pdb em subprocesso."""
        self.stop_debug()
        cmd = [sys.executable, "-m", "pdb", script_path]
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
            creationflags=(subprocess.CREATE_NO_WINDOW
                           if sys.platform == "win32" else 0)
        )
        self._thread = threading.Thread(target=self._read_output, daemon=True)
        self._thread.start()

    def _read_output(self):
        """Lê output do pdb e extrai número da linha atual."""
        import re
        line_re = re.compile(r"->.*\n|> .*\((\d+)\)")
        for line in iter(self._proc.stdout.readline, ""):
            m = line_re.search(line)
            if m and m.group(1):
                self.step_reached.emit(int(m.group(1)))

    def _send(self, cmd: str):
        if self._proc and self._proc.poll() is None:
            self._proc.stdin.write(cmd)
            self._proc.stdin.flush()

    def _eval_expr(self):
        expr = self._expr.text().strip()
        if expr:
            self._send(f"p {expr}\n")

    def stop_debug(self):
        if self._proc and self._proc.poll() is None:
            self._send(self.CMD_QUIT)
            self._proc = None

=== ui/editor.py ===
Adicionar suporte a breakpoints visuais:

    def set_breakpoint(self, line: int):
        """Marca uma linha com breakpoint (clique na área de número)."""
        # Usar ExtraSelection com fundo vermelho escuro na linha
        ...

    def highlight_current_debug_line(self, line: int):
        """Destaca a linha atual do debugger em amarelo."""
        ...

    # No line_number_area_paint_event: desenhar ● vermelho nas linhas com breakpoint

=== ui/main_window.py ===
- Importar DebuggerPanel
- Adicionar como nova aba no bottom_panel
- Adicionar _cmd_debug():
    def _cmd_debug(self):
        if self._active and self._active.endswith(".py"):
            self._flush_editor_to_file(self._active)
            self._save_to_disk(self._active)
            src = str(self._project_dir / self._active)
            self._bottom._debug_panel.start_debug(src)
            self._bottom._switch(índice_do_debug)
- Conectar step_reached ao highlight do editor
- Atalho: F6 ou Ctrl+Shift+D
```

---

## PROMPT 6 — Sketchbook (painel de projetos recentes)

**Inspiração:** Arduino IDE 2 → sidebar "Sketchbook" — lista de projetos salvos localmente.
**Arquivos:** `ui/sketchbook_panel.py` (criar), `ui/main_window.py`

```
Crie ui/sketchbook_panel.py como painel lateral de projetos.

=== ui/sketchbook_panel.py ===

class SketchbookPanel(QWidget):
    """
    Lista todos os projetos em ~/programas (ou diretório configurado).
    Permite abrir, renomear, duplicar e excluir projetos.
    Exibe: nome do projeto | data de modificação | ícone da placa (se detectável)
    """

    project_open = pyqtSignal(str)   # caminho absoluto do arquivo principal

    def __init__(self, project_dir: Path, parent=None):
        super().__init__(parent)
        self._project_dir = project_dir
        self._build()
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        hdr = QWidget()
        hdr.setFixedHeight(28)
        hdr.setStyleSheet("background:#131313; border-bottom:1px solid #222;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(8, 0, 8, 0)
        lbl = QLabel("SKETCHBOOK")
        lbl.setStyleSheet("color:#555; font-size:10px; letter-spacing:0.07em;")
        btn_ref = QPushButton("↻")
        btn_ref.setFixedSize(20, 20)
        btn_ref.setStyleSheet("QPushButton{background:#222;border:none;color:#555;border-radius:3px;} QPushButton:hover{color:#aaa;}")
        btn_ref.clicked.connect(self.refresh)
        btn_new = QPushButton("+")
        btn_new.setFixedSize(20, 20)
        btn_new.setStyleSheet("QPushButton{background:#1a3a1a;border:none;color:#6dba6d;border-radius:3px;} QPushButton:hover{background:#1e4a1e;}")
        hl.addWidget(lbl)
        hl.addStretch(1)
        hl.addWidget(btn_ref)
        hl.addWidget(btn_new)
        root.addWidget(hdr)

        # Busca
        self._search = QLineEdit()
        self._search.setPlaceholderText("Filtrar projetos...")
        self._search.setStyleSheet("background:#0e0e0e;color:#aaa;border:none;border-bottom:1px solid #2a2a2a;padding:4px 10px;font-size:11px;")
        self._search.setFixedHeight(28)
        self._search.textChanged.connect(self._filter)
        root.addWidget(self._search)

        # Lista de projetos
        self._list = QListWidget()
        self._list.setStyleSheet(
            "QListWidget{background:#161616;border:none;color:#aaa;}"
            "QListWidget::item{padding:6px 10px;border-bottom:1px solid #1a1a1a;}"
            "QListWidget::item:selected{background:#264f78;color:#fff;}"
            "QListWidget::item:hover{background:#1e1e1e;}"
        )
        self._list.itemDoubleClicked.connect(self._on_open)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._context_menu)
        root.addWidget(self._list, 1)

    def refresh(self):
        """Escaneia ~/programas e lista todos os arquivos .py e .c encontrados."""
        self._list.clear()
        try:
            files = sorted(
                list(self._project_dir.rglob("*.py")) +
                list(self._project_dir.rglob("*.c")),
                key=lambda f: f.stat().st_mtime,
                reverse=True
            )
        except Exception:
            return

        board_icons = {".py": "🐍", ".c": "⚙"}
        for f in files[:50]:   # máx 50 itens
            rel = f.relative_to(self._project_dir)
            icon = board_icons.get(f.suffix, "📄")
            from datetime import datetime
            mtime = datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m %H:%M")
            item = QListWidgetItem(f"{icon} {rel}  ·  {mtime}")
            item.setData(Qt.ItemDataRole.UserRole, str(f))
            item.setForeground(QColor("#e8720c" if f.suffix == ".py" else "#9cdcfe"))
            self._list.addItem(item)

    def _filter(self, text: str):
        for i in range(self._list.count()):
            item = self._list.item(i)
            item.setHidden(text.lower() not in item.text().lower())

    def _on_open(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.project_open.emit(path)

    def _context_menu(self, pos):
        item = self._list.itemAt(pos)
        if not item: return
        path = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#1e1e1e;color:#ccc;border:1px solid #3a3a3a;border-radius:4px;padding:4px 0;}"
            "QMenu::item{padding:5px 16px;} QMenu::item:selected{background:#2a2a2a;}"
        )
        act_open = menu.addAction("Abrir")
        act_dup  = menu.addAction("Duplicar")
        menu.addSeparator()
        act_del  = menu.addAction("Excluir")
        action = menu.exec(self._list.viewport().mapToGlobal(pos))
        if action == act_open:
            self.project_open.emit(path)
        elif action == act_dup:
            p = Path(path)
            new_name = p.stem + "_copia" + p.suffix
            import shutil
            shutil.copy(p, p.parent / new_name)
            self.refresh()
        elif action == act_del:
            if Path(path).exists():
                Path(path).unlink()
                self.refresh()

=== ui/main_window.py ===
- Importar SketchbookPanel
- Adicionar como modo alternativo na sidebar (toggle via botão ou atalho)
- project_open → self._open_file_by_path(path)
```

---

## PROMPT 7 — Autocompletar inteligente (IntelliSense básico)

**Inspiração:** Arduino IDE 2 → Autocomplete via Language Server Protocol.
**Adaptação:** autocomplete local sem LSP, usando AST + dicionário de APIs.
**Arquivos:** `ui/autocomplete.py` (já existe parcialmente), `ui/editor.py`

```
Melhore o sistema de autocomplete em ui/autocomplete.py e ui/editor.py.

Implementar:

1. Autocompletar após "." em qualquer objeto:
   - Após "GPIO." → mostrar métodos de OPi.GPIO
   - Após "machine." → mostrar módulos MicroPython
   - Após "time." → mostrar sleep, time, monotonic, etc.
   - Após "os." → mostrar listdir, getcwd, path, etc.

2. Autocompletar após início de palavra (3+ chars):
   - Busca em SNIPPETS + GPIO_COMPLETIONS + palavras do documento atual
   - Máximo 12 itens no popup

3. Documentação inline (tooltip ao passar na função):
   API_DOCS = {
       "GPIO.setup":            "GPIO.setup(pin, direction, pull_up_down=PUD_OFF)\nConfigura um pino GPIO.",
       "GPIO.output":           "GPIO.output(pin, value)\nDefine nível lógico do pino.",
       "GPIO.input":            "GPIO.input(pin) -> int\nLê o nível lógico do pino.",
       "GPIO.cleanup":          "GPIO.cleanup()\nLibera todos os pinos configurados.",
       "machine.Pin":           "machine.Pin(id, mode, pull)\nControla pino GPIO no MicroPython.",
       "machine.PWM":           "machine.PWM(pin, freq, duty)\nPWM por software no MicroPython.",
       "machine.I2C":           "machine.I2C(id, scl, sda, freq)\nBarramento I2C no MicroPython.",
       "machine.SPI":           "machine.SPI(id, baudrate, ...)\nBarramento SPI no MicroPython.",
       "machine.UART":          "machine.UART(id, baudrate)\nComunicação serial UART.",
   }

4. Snippets de tab stop reais ($1, $2):
   Ao expandir snippet, posicionar cursor no $1 e Tab vai para $2.
   Implementar via QTextCursor com múltiplas posições rastreadas.

Popup visual:
   - Máximo 200px de altura, 280px de largura
   - Ícone por tipo: ⚡ gpio, 🐍 python, ✂ snippet, 📦 module
   - Navegar com ↑↓, confirmar com Enter ou Tab, fechar com Esc
   - Mostrar docstring ao lado direito do popup (tooltip persistente)
```

---

## PROMPT 8 — Compilação incremental + cache de erros

**Inspiração:** Arduino IDE → painel de erros com linha clicável que vai ao código.
**Arquivos:** `ui/bottom_panel.py`, `ui/editor.py`, `ui/main_window.py`

```
Melhore o painel de Erros para ser clicável e interativo.

=== ui/bottom_panel.py ===

Na classe TerminalOutput (painel Erros), adicionar:

    error_line_clicked = pyqtSignal(str, int)   # (filename, line_number)

    def log_error(self, message: str):
        """
        Parseia erros no formato padrão Python/GCC e cria itens clicáveis.

        Formatos reconhecidos:
          Python:  File "arquivo.py", line 42, in func
          GCC:     arquivo.c:42:10: error: mensagem
          pyflakes: arquivo.py:42: undefined name 'x'
        """
        import re

        # Python traceback
        py_re = re.compile(r'File "([^"]+)", line (\d+)')
        # GCC/Clang
        gcc_re = re.compile(r'([^:]+\.(?:c|h|cpp)):(\d+):\d+:')
        # pyflakes
        pf_re = re.compile(r'([^:]+\.py):(\d+):')

        for pattern in [py_re, gcc_re, pf_re]:
            m = pattern.search(message)
            if m:
                filename = m.group(1)
                line_num = int(m.group(2))
                # Cria item clicável (QListWidgetItem com link)
                item = QListWidgetItem(f"  ↳ {Path(filename).name}:{line_num}")
                item.setForeground(QColor("#5aaaee"))
                item.setData(Qt.ItemDataRole.UserRole, (filename, line_num))
                item.setToolTip(f"Clique para ir à linha {line_num}")
                self.addItem(item)
                break

        # Log normal da mensagem
        super_item = QListWidgetItem(message)
        super_item.setForeground(QColor("#f44"))
        self.addItem(super_item)

    # Ao clicar num item com data → emit error_line_clicked

=== ui/editor.py ===
Adicionar método go_to_line(n: int):
    """Vai para linha n e centraliza na tela."""
    block = self.document().findBlockByLineNumber(n - 1)
    if block.isValid():
        cur = QTextCursor(block)
        cur.movePosition(QTextCursor.MoveOperation.EndOfLine)
        self.setTextCursor(cur)
        self.centerCursor()

=== ui/main_window.py ===
    # Em _connect_signals, conectar:
    self._bottom._errors.error_line_clicked.connect(
        lambda fname, line: (
            self._open_file_by_path(fname),
            self._editor.go_to_line(line)
        )
    )
```

---

## Verificação após cada prompt

```bash
python -m ast ui/<arquivo>.py core/<arquivo>.py
python main.py
```

## Dependências adicionais necessárias

```
mpremote>=0.7.0      # upload Pico/ESP32 MicroPython
esptool>=4.7.0       # flash ESP32
arduino-cli          # compile/upload Arduino (instalação separada)
```

Adicionar em `requirements.txt` conforme os prompts forem implementados.
