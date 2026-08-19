"""
ui/main_window.py — Janela principal da IDE.
Orquestra todos os widgets e gerencia o estado da aplicação.
"""

import os
import json
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QStackedWidget, QInputDialog, QFileDialog, QMessageBox,
    QDialog, QLabel, QLineEdit, QPushButton, QMenu
)
from PyQt6.QtCore import Qt, QTimer, QSettings, pyqtSlot, QObject, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut, QAction

from core.theme import (
    BG_APP, BG_EDITOR, GLOBAL_QSS,
    ACCENT, ACCENT_DIM, TEXT_MAIN
)
from core.files import FileEntry, default_files
from core.gpio_env import ScriptRunner, TEMPLATES
from core.board_detector import BoardDetector
from ui.menubar    import build_menubar
from ui.toolbar    import Toolbar
from ui.sidebar    import Sidebar
from ui.tabbar     import TabBar
from ui.editor     import CodeEditor
from ui.bottom_panel import BottomPanel
from ui.statusbar  import StatusBar


# ── Bridge para emitir sinais do thread do ScriptRunner → Qt main thread ──────
class _RunnerBridge(QObject):
    output_ready = pyqtSignal(str, str)   # (linha, level)
    finished     = pyqtSignal(int)        # return_code


# ── Modal "Novo arquivo" ──────────────────────────────────────────────────────
class NewFileDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Novo arquivo")
        self.setFixedSize(340, 140)
        # WindowModal + Tool impede que apareça como janela separada na taskbar
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.WindowCloseButtonHint
        )
        self.setStyleSheet(f"""
            QDialog {{ background: #1e1e1e; color: {TEXT_MAIN}; border: 1px solid #3a3a3a; border-radius: 8px; }}
            QLabel  {{ font-size: 11px; color: #888; }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        head = QWidget()
        head.setFixedHeight(36)
        head.setStyleSheet(f"background: #1e1e1e; border-bottom: 1px solid #2a2a2a;")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 0, 14, 0)
        title_lbl = QLabel("Novo arquivo")
        title_lbl.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 13px; background: transparent;")
        hl.addWidget(title_lbl)
        hl.addStretch(1)
        root.addWidget(head)

        # Corpo
        body = QWidget()
        body.setStyleSheet("background: #1e1e1e;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14, 14, 14, 0)
        bl.addWidget(QLabel("Nome do arquivo"))
        self._input = QLineEdit()
        self._input.setPlaceholderText("ex: sensor.py")
        self._input.returnPressed.connect(self.accept)
        bl.addWidget(self._input)
        root.addWidget(body)

        # Rodapé
        foot = QWidget()
        foot.setFixedHeight(46)
        foot.setStyleSheet("background: #1e1e1e; border-top: 1px solid #2a2a2a;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 14, 8)
        fl.setSpacing(8)
        fl.addStretch(1)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Criar")
        btn_ok.setStyleSheet(f"""
            QPushButton {{
                background: {ACCENT_DIM}; color: #ffccc0;
                border: none; border-radius: 4px; padding: 4px 12px; font-size: 12px;
            }}
            QPushButton:hover {{ background: #6a1e1e; }}
        """)
        btn_ok.clicked.connect(self.accept)
        fl.addWidget(btn_cancel)
        fl.addWidget(btn_ok)
        root.addWidget(foot)

    def get_name(self) -> str:
        return self._input.text().strip()


# ── Janela principal ──────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    AUTOSAVE_INTERVAL_MS = 10 * 60 * 1000  # 10 min

    def __init__(self):
        super().__init__()
        self.setWindowTitle("GPIO IDE")
        self.resize(1100, 680)
        self.setMinimumSize(800, 560)
        self.setStyleSheet(GLOBAL_QSS)

        # Configurações persistentes
        self._settings = QSettings("OrangePiGPIO", "IDE")

        # Estado
        self._files: dict[str, FileEntry] = {}
        self._open_tabs: list[str] = []
        self._active: str = ""
        self._project_dir = Path(
            self._settings.value("project_dir",
                                 str(Path.home() / "programas"))
        )
        self._project_dir.mkdir(parents=True, exist_ok=True)

        # Recentes: lista de caminhos absolutos (máx 10)
        self._recents: list[str] = json.loads(
            self._settings.value("recents", "[]")
        )

        # Runner de scripts GPIO
        self._runner: ScriptRunner | None = None
        self._bridge  = _RunnerBridge()
        self._bridge.output_ready.connect(self._on_runner_output)
        self._bridge.finished.connect(self._on_runner_finished)

        # Detector de placas USB
        self._detector = BoardDetector(self)

        self._build_ui()
        self._connect_signals()
        self._setup_shortcuts()
        self._start_autosave()

        # Carrega sessão anterior ou exibe tela inicial
        self._load_project_or_defaults()
        self._refresh_all()

        # Inicia detecção de placas USB
        QTimer.singleShot(400, self._detector.start)

    # ── Construção da UI ──────────────────────────────────────────────────────
    def _build_ui(self):
        # Menu
        self._menubar = build_menubar(self)
        self.setMenuBar(self._menubar)

        # Widget central
        central = QWidget()
        central.setStyleSheet(f"background: {BG_APP};")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Toolbar
        self._toolbar = Toolbar(self)
        root.addWidget(self._toolbar)

        # Área principal: sidebar + editor
        self._sidebar = Sidebar(
            self,
            project_dir_fn=lambda: self._project_dir
        )

        # QStackedWidget: página 0 = tela inicial, página 1 = editor real
        from ui.welcome_screen import WelcomeScreen
        self._editor_stack = QStackedWidget(self)

        self._welcome = WelcomeScreen()
        self._editor_stack.addWidget(self._welcome)

        editor_area = QWidget(self)
        editor_area.setStyleSheet(f"background: {BG_EDITOR};")
        editor_lay = QVBoxLayout(editor_area)
        editor_lay.setContentsMargins(0, 0, 0, 0)
        editor_lay.setSpacing(0)

        self._tabbar = TabBar(self)
        from ui.find_bar import FindBar
        self._find_bar = FindBar(self)
        self._editor = CodeEditor(self)

        # Banner de aviso para arquivos .hex (somente leitura)
        self._hex_banner = QLabel(
            "  ⚠  Arquivo binário compilado (.hex) — somente visualização.  "
            "Edição, formatação e depuração desativadas."
        )
        self._hex_banner.setStyleSheet(
            "QLabel { background: #1a1e1a; color: #6a8a6a;"
            " font-size: 11px; padding: 5px 12px;"
            " border-bottom: 1px solid #2a3a2a; }"
        )
        self._hex_banner.setFixedHeight(28)
        self._hex_banner.hide()

        editor_lay.addWidget(self._tabbar)
        editor_lay.addWidget(self._find_bar)
        editor_lay.addWidget(self._hex_banner)
        editor_lay.addWidget(self._editor)
        self._editor_stack.addWidget(editor_area)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.addWidget(self._sidebar)
        splitter.addWidget(self._editor_stack)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([192, 800])
        splitter.setStyleSheet("QSplitter::handle { background: #222; width: 1px; }")
        root.addWidget(splitter, 1)

        # Painel inferior
        self._bottom = BottomPanel(self)
        root.addWidget(self._bottom)

        # Status bar
        self._statusbar = StatusBar(self)
        root.addWidget(self._statusbar)

    # ── Conexão de sinais ─────────────────────────────────────────────────────
    def _connect_signals(self):
        tb  = self._toolbar
        mb  = self._menubar._actions
        sid = self._sidebar

        # Toolbar
        tb.new_file.connect(self._cmd_new_file)
        tb.open_file.connect(self._cmd_open_file)
        tb.save_file.connect(self._cmd_save)
        tb.verify.connect(self._cmd_verify)
        tb.upload.connect(self._cmd_run_script)
        tb.gpio_map.connect(lambda: self._bottom.log("Abrindo mapa GPIO...", "info"))
        tb.terminal.connect(lambda: self._bottom._switch(0))
        tb.settings.connect(self._cmd_settings)

        # Tela inicial
        self._welcome.new_project.connect(self._show_new_project_dialog)
        self._welcome.open_file.connect(self._cmd_open_file)
        self._welcome.open_recent.connect(self._open_file_by_path)

        # Menu
        mb["new_project"].triggered.connect(self._show_new_project_dialog)
        mb["new"].triggered.connect(self._cmd_new_file)
        mb["open"].triggered.connect(self._cmd_open_file)
        mb["save"].triggered.connect(self._cmd_save)
        mb["save_all"].triggered.connect(self._cmd_save_all)
        mb["close"].triggered.connect(self._cmd_close_tab)
        mb["undo"].triggered.connect(self._editor.undo)
        mb["redo"].triggered.connect(self._editor.redo)
        mb["sel_all"].triggered.connect(self._editor.selectAll)
        mb["run_script"].triggered.connect(self._cmd_run_script)
        mb["stop_script"].triggered.connect(
            lambda: self._runner.stop() if self._runner else None
        )
        mb["install_blk"].triggered.connect(lambda: self._run_pip("black pyflakes"))
        mb["serial"].triggered.connect(lambda: self._bottom._switch(2))
        mb["tmpl_esp32_blink"].triggered.connect(
            lambda: self._cmd_open_template("esp32_blink"))
        mb["tmpl_esp32_gpio"].triggered.connect(
            lambda: self._cmd_open_template("esp32_gpio_read"))
        mb["tmpl_esp32_py"].triggered.connect(
            lambda: self._cmd_open_template("esp32_micropython"))
        mb["tmpl_esp32_wifi"].triggered.connect(
            lambda: self._cmd_open_template("esp32_wifi"))
        mb["tmpl_r4_blink"].triggered.connect(
            lambda: self._cmd_open_template("r4_blink"))
        mb["tmpl_r4_matrix"].triggered.connect(
            lambda: self._cmd_open_template("r4_led_matrix"))
        mb["tmpl_r4_wifi"].triggered.connect(
            lambda: self._cmd_open_template("r4_wifi_connect"))
        mb["tmpl_r4_rtc"].triggered.connect(
            lambda: self._cmd_open_template("r4_rtc"))
        mb["tmpl_r4_dac"].triggered.connect(
            lambda: self._cmd_open_template("r4_dac"))
        mb["tmpl_pic_blink"].triggered.connect(
            lambda: self._cmd_open_template("pic18_blink"))
        mb["tmpl_pic_gpio"].triggered.connect(
            lambda: self._cmd_open_template("pic18_gpio"))
        mb["tmpl_pic_usb"].triggered.connect(
            lambda: self._cmd_open_template("pic18_usb_cdc"))
        mb["tmpl_pic_isr"].triggered.connect(
            lambda: self._cmd_open_template("pic18_interrupts"))
        mb["pic_upload_hex"].triggered.connect(self._cmd_pic_upload_hex)
        mb["pic_check_tools"].triggered.connect(self._cmd_pic_check_tools)
        mb["gpio_map"].triggered.connect(lambda: self._bottom.log("Abrindo mapa GPIO...", "info"))
        mb["find"].triggered.connect(self._toggle_find_bar)
        mb["format"].triggered.connect(self._cmd_format)
        mb["board_manager"].triggered.connect(self._cmd_board_manager)
        mb["lib_manager"].triggered.connect(self._cmd_library_manager)
        mb["debug"].triggered.connect(self._cmd_debug)
        mb["plotter"].triggered.connect(lambda: self._bottom.open_extra("Plotter"))

        # Tabs
        self._tabbar.tab_clicked.connect(self._open_file)
        self._tabbar.tab_closed.connect(self._cmd_close_tab_named)

        # Sidebar
        sid.file_clicked.connect(self._open_file)
        sid.file_rename.connect(self._cmd_rename_file)
        sid.file_close.connect(self._cmd_close_tab_named)

        # FindBar
        self._find_bar.find_next.connect(self._on_find_next)
        self._find_bar.replace_one.connect(self._on_replace_one)
        self._find_bar.replace_all.connect(self._on_replace_all)
        self._find_bar.closed.connect(self._on_find_bar_closed)

        # Erros clicáveis
        self._bottom._errors.error_line_clicked.connect(
            lambda fname, line: (
                self._open_file_by_path(fname),
                self._editor.go_to_line(line),
            )
        )

        # Sketchbook
        self._sidebar._sketchbook.project_open.connect(self._open_file_by_path)

        # Debugger step
        self._bottom._debugger.step_reached.connect(
            self._editor.highlight_current_debug_line
        )

        # Editor cursor
        self._editor.cursorPositionChanged_signal.connect(self._statusbar.set_cursor)
        self._statusbar.language_changed.connect(self._on_lang_changed)
        self._statusbar.board_changed.connect(self._on_board_changed)

        # Editor modificado
        self._editor.document().contentsChanged.connect(self._on_editor_changed)

        # Detector de placas USB
        self._detector.board_connected.connect(self._on_board_usb_connected)
        self._detector.board_disconnected.connect(self._on_board_usb_disconnected)
        self._detector.pyserial_missing.connect(self._on_pyserial_missing)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(self._cmd_new_file)
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self._cmd_open_file)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self._cmd_save)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self).activated.connect(self._cmd_save_all)
        QShortcut(QKeySequence("Ctrl+W"), self).activated.connect(self._cmd_close_tab)
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(self._cmd_verify)
        QShortcut(QKeySequence("Ctrl+E"), self).activated.connect(self._cmd_run_script)

    # ── Autosave ──────────────────────────────────────────────────────────────
    def _start_autosave(self):
        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self._do_autosave)
        self._autosave_timer.start(self.AUTOSAVE_INTERVAL_MS)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.timeout.connect(self._update_autosave_badge)
        self._countdown_timer.start(60_000)
        self._autosave_remaining = self.AUTOSAVE_INTERVAL_MS

    def _update_autosave_badge(self):
        self._autosave_remaining = max(0, self._autosave_remaining - 60_000)
        mins = round(self._autosave_remaining / 60_000)
        if mins > 0:
            self._toolbar.set_autosave_badge(f"próximo autosave: {mins} min")
        else:
            self._toolbar.set_autosave_badge("salvando...", False)

    def _do_autosave(self):
        self._autosave_remaining = self.AUTOSAVE_INTERVAL_MS
        ts = datetime.now().strftime("%H:%M")
        self._save_all_to_disk()
        self._bottom.log(f"[autosave] Salvo automaticamente às {ts}", "warn")
        self._statusbar.set_save_status(f"Salvo {ts}")
        self._toolbar.set_autosave_badge(f"autosalvo às {ts}", saved=True)
        QTimer.singleShot(3000, lambda: self._toolbar.set_autosave_badge("próximo autosave: 10 min"))

    # ── Projeto / Recentes ────────────────────────────────────────────────────
    def _load_project_or_defaults(self):
        last_file = self._settings.value("session/last_file", "")
        last_path = Path(last_file) if last_file else None

        if last_path and last_path.exists():
            self._restore_last_file(last_path)
        # else: tela inicial é exibida pelo _refresh_all

    def _restore_last_file(self, last_path: Path):
        name = last_path.name
        try:
            content = last_path.read_text(encoding="utf-8")
            entry = FileEntry(name)
            entry.set_plain(content)
            self._files[name] = entry
            self._open_tabs.append(name)
            self._push_recent(str(last_path))
            self._active = name

            # Restaura MCU e linguagem salvos para este arquivo
            file_key    = self._file_settings_key(str(last_path))
            saved_board = self._settings.value(f"{file_key}/board_id", "")
            saved_lang  = self._settings.value(f"{file_key}/language",  "")

            from ui.statusbar import BOARD_BY_ID as _BID
            from ui.new_project_dialog import BOARD_LANGS

            if saved_board and saved_board in _BID:
                board   = _BID[saved_board]
                allowed = BOARD_LANGS.get(saved_board, ["Python", "C"])
                lang    = saved_lang if saved_lang in allowed else board.get("lang", allowed[0])
                self._statusbar.set_board(saved_board)
                self._toolbar.set_gpio_map_enabled(board.get("gpio_map", False))
                self._statusbar.set_language(lang)
                self._editor.set_language("python" if lang == "Python" else "c")
            else:
                self._apply_lang_for_file(name)

        except Exception:
            self._show_new_project_dialog()

    def _show_new_project_dialog(self):
        from ui.new_project_wizard import NewProjectWizard

        wiz = NewProjectWizard(self)
        if not wiz.exec():
            return   # cancelado — fica na tela inicial

        lang         = wiz.language       # "python" | "c" | "ino"
        raw_board_id = wiz.board_id       # "" = auto-detectar
        name         = wiz.project_name   # ex: "blink_led"
        folder       = wiz.project_folder
        filename     = wiz.filename       # ex: "blink_led.py"

        # Atualiza pasta de projetos se o usuário escolheu outra
        import pathlib
        folder_path = pathlib.Path(folder)
        folder_path.mkdir(parents=True, exist_ok=True)
        if folder_path != self._project_dir:
            self._project_dir = folder_path
            self._settings.setValue("project_dir", str(folder_path))

        # Resolve board label ANTES do fallback (para o cabeçalho)
        from ui.statusbar import BOARD_BY_ID as _BID
        board_label = _BID[raw_board_id]["label"] if raw_board_id in _BID else None

        # Cabeçalho de comentário conforme Tarefa 15
        from core.project_header import build_project_header
        preamble = build_project_header(lang, board_label, name)

        # Mapeia linguagem do wizard para o formato interno
        lang_display = {"python": "Python", "c": "C", "ino": "C"}[lang]

        # Board padrão quando auto-detectar
        board_id = raw_board_id or {
            "python": "rpi_pico", "c": "esp32", "ino": "arduino_r4_wifi"
        }[lang]

        self._settings.setValue("last_board_id", board_id)
        self._create_project_file(
            filename = filename,
            board_id = board_id,
            language = lang_display,
            preamble = preamble,
        )

    def _create_project_file(self, filename: str, board_id: str, language: str,
                             preamble: str = ""):
        from ui.statusbar import BOARD_BY_ID as _BID

        name    = filename
        counter = 1
        base    = Path(filename).stem
        ext     = Path(filename).suffix or (".py" if language == "Python" else ".c")
        while name in self._files:
            name = f"{base}_{counter}{ext}"
            counter += 1

        stub    = self._make_stub(board_id, language, name)
        content = (preamble + stub) if preamble else stub
        entry   = FileEntry(name)
        entry.set_plain(content)
        self._files[name] = entry
        self._open_tabs.append(name)
        self._active = name

        board = _BID.get(board_id, _BID["orangepi4pro"])
        self._statusbar.set_board(board_id)
        self._toolbar.set_gpio_map_enabled(board.get("gpio_map", False))
        self._statusbar.set_language(language)
        self._editor.set_language("python" if language == "Python" else "c")

        # Guarda pendente para salvar no QSettings quando o arquivo for gravado
        self._pending_file_board = board_id
        self._pending_file_lang  = language

        self._bottom.log(
            f"Projeto: {name}  |  {board['label']}  |  {language}", "info"
        )
        self._show_editor()

    def _save_file_settings(self, filepath: str, board_id: str, language: str):
        key = self._file_settings_key(filepath)
        self._settings.setValue(f"{key}/board_id", board_id)
        self._settings.setValue(f"{key}/language",  language)

    @staticmethod
    def _file_settings_key(filepath: str) -> str:
        import hashlib
        h = hashlib.md5(filepath.encode()).hexdigest()[:10]
        return f"files/{h}"

    def _make_stub(self, board_id: str, language: str, filename: str) -> str:
        base = Path(filename).stem
        if language == "Python":
            stubs = {
                "orangepi4pro": (
                    "#!/usr/bin/env python\n"
                    "# -*- coding: utf-8 -*-\n"
                    f"# {base} -- Orange Pi 4 Pro\n\n"
                    "import OPi.GPIO as GPIO\n"
                    "from time import sleep\n\n"
                    "GPIO.setboard(GPIO.PCPCPLUS)\n"
                    "GPIO.setmode(GPIO.BCM)\n\n"
                    "try:\n"
                    "    pass\n"
                    "except KeyboardInterrupt:\n"
                    "    pass\n"
                    "finally:\n"
                    "    GPIO.cleanup()\n"
                ),
                "rpi_pico": (
                    "# -*- coding: utf-8 -*-\n"
                    f"# {base} -- Raspberry Pi Pico (MicroPython)\n\n"
                    "from machine import Pin\n"
                    "from time import sleep\n\n"
                    "led = Pin(25, Pin.OUT)\n\n"
                    "while True:\n"
                    "    led.on()\n"
                    "    sleep(0.5)\n"
                    "    led.off()\n"
                    "    sleep(0.5)\n"
                ),
                "rpi_pico2": (
                    "# -*- coding: utf-8 -*-\n"
                    f"# {base} -- Raspberry Pi Pico 2 (MicroPython)\n\n"
                    "from machine import Pin\n"
                    "from time import sleep\n\n"
                    "led = Pin(25, Pin.OUT)\n\n"
                    "while True:\n"
                    "    led.toggle()\n"
                    "    sleep(0.5)\n"
                ),
            }
            return stubs.get(board_id, f"#!/usr/bin/env python\n# {base}\n\n")

        else:  # C
            stubs = {
                "esp32": (
                    f"/* {base} -- ESP32 (ESP-IDF) */\n"
                    "#include <stdio.h>\n"
                    "#include \"freertos/FreeRTOS.h\"\n"
                    "#include \"freertos/task.h\"\n"
                    "#include \"driver/gpio.h\"\n"
                    "#include \"esp_log.h\"\n\n"
                    "static const char *TAG = \"app\";\n\n"
                    "void app_main(void) {\n"
                    "    ESP_LOGI(TAG, \"Iniciando...\");\n"
                    "}\n"
                ),
                "esp32s3": (
                    f"/* {base} -- ESP32-S3 (ESP-IDF) */\n"
                    "#include \"freertos/FreeRTOS.h\"\n"
                    "#include \"driver/gpio.h\"\n\n"
                    "void app_main(void) {\n"
                    "}\n"
                ),
                "esp32c3": (
                    f"/* {base} -- ESP32-C3 (ESP-IDF) */\n"
                    "#include \"freertos/FreeRTOS.h\"\n\n"
                    "void app_main(void) {\n"
                    "}\n"
                ),
                "arduino_r4_wifi": (
                    f"/* {base} -- Arduino UNO R4 WiFi */\n\n"
                    "void setup() {\n"
                    "    Serial.begin(9600);\n"
                    "    pinMode(LED_BUILTIN, OUTPUT);\n"
                    "}\n\n"
                    "void loop() {\n"
                    "    digitalWrite(LED_BUILTIN, HIGH); delay(500);\n"
                    "    digitalWrite(LED_BUILTIN, LOW);  delay(500);\n"
                    "}\n"
                ),
                "pic18f4550": (
                    f"/* {base} -- PIC18F4550 (XC8 / mikroC PRO) */\n"
                    "#pragma config FOSC=HSPLL_HS, PLLDIV=5, CPUDIV=OSC1_PLL2\n"
                    "#pragma config WDT=OFF, MCLRE=ON, LVP=OFF\n\n"
                    "#include <xc.h>\n"
                    "#define _XTAL_FREQ 48000000UL\n\n"
                    "void main(void) {\n"
                    "    // seu codigo aqui\n"
                    "}\n"
                ),
            }
            return stubs.get(board_id, f"/* {base} */\nvoid main(void) {{\n}}\n")

    def _apply_lang_for_file(self, name: str):
        if name.endswith(".py"):
            self._editor.set_language("python")
            self._statusbar.set_language("Python")
        elif name.endswith((".c", ".h", ".ino", ".cpp")):
            self._editor.set_language("c")
            self._statusbar.set_language("C")
        elif name.lower().endswith(".hex"):
            self._editor.set_language("hex")
            self._statusbar.set_language("HEX")

    def _show_welcome(self):
        """Exibe a tela inicial (sem projeto aberto)."""
        self._welcome.update_recents(self._recents)
        self._editor_stack.setCurrentIndex(0)

    def _show_editor(self):
        """Exibe a área de edição."""
        self._editor_stack.setCurrentIndex(1)

    def _create_untitled(self, board_id: str = "esp32",
                          language: str = "C"):
        ext  = ".py" if language == "Python" else ".c"
        name = f"sem_titulo{ext}"
        counter = 1
        while name in self._files:
            name = f"sem_titulo_{counter}{ext}"
            counter += 1
        stub  = self._make_stub(board_id, language, name)
        entry = FileEntry(name)
        entry.set_plain(stub)
        self._files[name] = entry
        self._open_tabs.append(name)
        self._active = name

    def _push_recent(self, path: str):
        """Adiciona caminho à lista de recentes (máx 10, sem duplicatas)."""
        if path in self._recents:
            self._recents.remove(path)
        self._recents.insert(0, path)
        self._recents = self._recents[:10]
        self._settings.setValue("recents", json.dumps(self._recents))
        self._update_recents_sidebar()

    def _update_recents_sidebar(self):
        """Atualiza sidebar com apenas os arquivos abertos recentemente."""
        # Filtra recentes que existem no projeto atual
        names_in_project = [
            Path(p).name for p in self._recents
            if Path(p).exists() and Path(p).name in self._files
        ]
        self._sidebar.set_files(names_in_project, self._active)

    # ── Render ────────────────────────────────────────────────────────────────
    def _refresh_all(self):
        self._update_recents_sidebar()
        for name in self._open_tabs:
            if not self._tabbar.has_tab(name):
                self._tabbar.add_tab(name, active=(name == self._active))
        self._tabbar.set_active(self._active)
        if self._active:
            self._load_editor(self._active)
            self._show_editor()
        else:
            self._show_welcome()

    def _lang_for(self, name: str) -> str:
        """Detecta linguagem pelo nome/extensão do arquivo."""
        if name.endswith(".py"):
            return "python"
        if name.endswith((".c", ".h", ".cpp", ".ino")):
            return "c"
        if name.lower().endswith(".hex"):
            return "hex"
        return "none"

    def _load_editor(self, name: str):
        entry = self._files.get(name)
        if not entry:
            return
        self._editor.blockSignals(True)
        lang = self._lang_for(name)
        self._editor.set_language(lang)
        self._editor.load_lines(entry.lines)
        self._editor.blockSignals(False)
        # Status bar
        display = {"python": "Python", "c": "C", "hex": "HEX", "none": "Text"}.get(lang, "Text")
        if "Makefile" in name:
            display = "Makefile"
        self._statusbar.set_language(display)

    def _on_editor_changed(self):
        if self._active and self._active in self._files:
            self._files[self._active].modified = True
            self._tabbar.set_modified(self._active, True)

    def _on_lang_changed(self, lang_display: str):
        """Troca o highlight do editor quando usuário seleciona linguagem na statusbar."""
        mapping = {"Python": "python", "C": "c"}
        lang = mapping.get(lang_display, "none")
        self._editor.set_language(lang)
        self._bottom.log(f"Linguagem: {lang_display}", "muted")

    def _on_board_changed(self, board: dict):
        """Chamado quando o usuário troca a placa manualmente na statusbar."""
        is_orangepi4 = board["id"] == "orangepi4pro"
        self._toolbar.set_gpio_map_enabled(is_orangepi4)
        lang = board["lang"]
        mapping = {"Python": "python", "C": "c"}
        self._editor.set_language(mapping.get(lang, "python"))
        self._bottom.log(
            f"Placa: {board['label']} ({board['chip']})  |  Linguagem: {lang}", "info"
        )
        if not is_orangepi4:
            self._bottom.log("Mapa GPIO desabilitado para esta placa.", "muted")

    @pyqtSlot(dict, str)
    def _on_board_usb_connected(self, board: dict, port: str):
        """Chamado automaticamente quando uma placa conhecida é conectada via USB."""
        firmware = board.get("firmware", "")
        label    = board["label"]
        chip     = board["chip"]

        # Atualiza seletor de placa na statusbar
        self._statusbar.set_board(board["id"])

        # Aplica linguagem e estado do mapa GPIO
        is_orangepi4 = board["id"] == "orangepi4pro"
        self._toolbar.set_gpio_map_enabled(is_orangepi4)
        lang = board["lang"]
        self._editor.set_language("python" if lang == "Python" else "c")
        self._statusbar.set_language(lang)

        # Atualiza status de conexão
        self._statusbar.set_connection(True)

        # Loga no terminal
        self._bottom.log(
            f"🔌 Placa detectada: {label} ({chip})  →  {port}", "ok"
        )
        if firmware:
            self._bottom.log(f"   Firmware: {firmware}", "muted")
        self._bottom.log(
            f"   Linguagem selecionada automaticamente: {lang}", "muted"
        )

    @pyqtSlot(dict)
    def _on_board_usb_disconnected(self, board: dict):
        """Chamado quando a placa é desconectada."""
        label = board["label"]
        self._statusbar.set_connection(False)
        self._bottom.log(f"🔌 Placa removida: {label}", "warn")

    @pyqtSlot()
    def _on_pyserial_missing(self):
        """Chamado uma vez se pyserial não estiver instalado."""
        self._bottom.log(
            "Detecção automática de placas requer pyserial.", "muted"
        )
        self._bottom.log(
            "Execute: pip install pyserial", "muted"
        )

    # ── Comandos de arquivo ───────────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_new_file(self):
        dlg = NewFileDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        name = dlg.get_name()
        if not name:
            return
        if "." not in name:
            name += ".py"
        if name in self._files:
            self._bottom.log(f"Arquivo '{name}' já existe.", "warn")
            return

        # Stub baseado na placa e extensão atuais
        board = self._statusbar.current_board
        if name.endswith(".py"):
            stub = self._make_stub(board["id"], "Python", name)
        elif name.endswith((".c", ".h", ".ino")):
            stub = self._make_stub(board["id"], "C", name)
        else:
            stub = f"# {name}\n"

        entry = FileEntry(name)
        entry.set_plain(stub)
        self._files[name] = entry
        self._open_tabs.append(name)
        self._tabbar.add_tab(name)

        # Salva imediatamente em disco
        path = self._project_dir / name
        path.write_text(stub, encoding="utf-8")
        self._push_recent(str(path))

        self._open_file(name)
        self._bottom.log(f"Arquivo '{name}' criado.", "ok")
        self._show_editor()

    @pyqtSlot()
    def _cmd_open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Abrir arquivo", str(self._project_dir),
            "Todos os suportados (*.py *.c *.h *.ino *.hex);;"
            "Python (*.py);;Código C/Arduino (*.c *.h *.ino);;"
            "Firmware HEX (*.hex);;Todos os arquivos (*.*)"
        )
        if not path:
            return
        p = Path(path)
        name = p.name
        is_hex = p.suffix.lower() == ".hex"
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            self._bottom.log(f"Erro ao abrir '{name}': {e}", "error")
            return
        entry = FileEntry(name)
        entry.set_plain(content)
        self._files[name] = entry
        if name not in self._open_tabs:
            self._open_tabs.append(name)
            self._tabbar.add_tab(name)

        self._push_recent(str(p))
        self._open_file(name)
        size_kb = p.stat().st_size / 1024
        mode = " (somente leitura)" if is_hex else ""
        self._bottom.log(f"Arquivo '{name}' aberto ({size_kb:.1f} KB){mode}.", "ok")

    @pyqtSlot(str)
    def _open_file(self, name: str):
        if name not in self._files:
            return
        # Salva o conteúdo atual antes de trocar
        if self._active and self._active in self._files:
            self._flush_editor_to_file(self._active)
        self._active = name
        if name not in self._open_tabs:
            self._open_tabs.append(name)
            self._tabbar.add_tab(name)
        self._tabbar.set_active(name)
        self._load_editor(name)
        # Modo leitura para arquivos .hex + banner de aviso
        is_hex = name.lower().endswith(".hex")
        self._editor.setReadOnly(is_hex)
        self._hex_banner.setVisible(is_hex)
        if is_hex:
            self._bottom.log(f"'{name}' aberto em modo leitura (HEX binário).", "muted")
        # Atualiza recentes e mostra editor
        path = self._project_dir / name
        if path.exists():
            self._push_recent(str(path))
        else:
            self._update_recents_sidebar()
        self._show_editor()

    def _flush_editor_to_file(self, name: str):
        entry = self._files.get(name)
        if entry:
            entry.set_plain(self._editor.toPlainText())

    @pyqtSlot()
    def _cmd_save(self):
        if not self._active:
            return
        self._flush_editor_to_file(self._active)
        self._files[self._active].modified = False
        self._tabbar.set_modified(self._active, False)
        self._save_to_disk(self._active)
        ts = datetime.now().strftime("%H:%M:%S")
        self._bottom.log(f"[salvo] {self._active} às {ts}", "ok")
        self._statusbar.set_save_status(f"Salvo {ts}")
        self._toolbar.set_autosave_badge(f"salvo às {ts}", saved=True)
        QTimer.singleShot(3000, lambda: self._toolbar.set_autosave_badge("próximo autosave: 10 min"))

    @pyqtSlot()
    def _cmd_save_all(self):
        for name in self._files:
            self._flush_editor_to_file(name)
            self._files[name].modified = False
            self._tabbar.set_modified(name, False)
        self._save_all_to_disk()
        self._bottom.log("[salvo] Todos os arquivos salvos.", "ok")

    def _save_to_disk(self, name: str):
        try:
            entry = self._files[name]
            path = self._project_dir / name
            path.write_text(entry.plain_text(), encoding="utf-8")
            # Persiste MCU + linguagem associados ao arquivo (primeira vez que é salvo)
            if hasattr(self, "_pending_file_board"):
                self._save_file_settings(
                    str(path),
                    self._pending_file_board,
                    self._pending_file_lang,
                )
                del self._pending_file_board
                del self._pending_file_lang
        except Exception as e:
            self._bottom.log(f"Erro ao salvar '{name}': {e}", "error")

    def _save_all_to_disk(self):
        for name in self._files:
            self._save_to_disk(name)

    @pyqtSlot()
    def _cmd_close_tab(self):
        if self._active:
            self._cmd_close_tab_named(self._active)

    @pyqtSlot(str)
    def _cmd_close_tab_named(self, name: str):
        if name in self._files and self._files[name].modified:
            msg = QMessageBox(self)
            msg.setWindowTitle("Fechar aba")
            msg.setText(f"'{name}' tem alterações não salvas. Fechar mesmo assim?")
            msg.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            msg.setDefaultButton(QMessageBox.StandardButton.No)
            msg.setWindowModality(Qt.WindowModality.WindowModal)
            if msg.exec() != QMessageBox.StandardButton.Yes:
                return
        # Bloqueia sinais do tabbar durante a remoção para evitar
        # re-emissão de tab_closed enquanto o widget está sendo destruído
        self._tabbar.blockSignals(True)
        self._tabbar.remove_tab(name)
        self._tabbar.blockSignals(False)

        self._open_tabs = [t for t in self._open_tabs if t != name]

        if self._active == name:
            self._active = self._open_tabs[-1] if self._open_tabs else ""
            if self._active:
                self._load_editor(self._active)
                self._tabbar.set_active(self._active)
                is_hex = self._active.lower().endswith(".hex")
                self._editor.setReadOnly(is_hex)
                self._hex_banner.setVisible(is_hex)
            else:
                self._editor.clear()
                self._editor.setReadOnly(False)
                self._hex_banner.hide()
        self._update_recents_sidebar()
        if not self._open_tabs:
            self._show_welcome()

    @pyqtSlot(str)
    def _cmd_rename_file(self, name: str):
        new_name, ok = QInputDialog.getText(
            self, "Renomear arquivo", "Novo nome:", text=name
        )
        if not ok or not new_name or new_name == name:
            return
        self._flush_editor_to_file(name)
        entry = self._files.pop(name)
        entry.name = new_name
        self._files[new_name] = entry
        self._open_tabs = [new_name if t == name else t for t in self._open_tabs]
        if self._active == name:
            self._active = new_name

        # Renomeia em disco
        old_path = self._project_dir / name
        new_path = self._project_dir / new_name
        if old_path.exists():
            old_path.rename(new_path)
            self._push_recent(str(new_path))

        self._tabbar.remove_tab(name)
        self._tabbar.add_tab(new_name, active=(self._active == new_name))
        self._tabbar.set_active(self._active)
        self._update_recents_sidebar()
        self._bottom.log(f"Renomeado: '{name}' → '{new_name}'", "info")

    # ── Verificação de ambiente (arquivada — ver core/opi_archive/) ───────────
    def _check_gpio_env(self):
        import sys as _sys
        self._bottom.log(f"Python: {_sys.version.split()[0]}", "info")

    # ── Compilação / Verificação ──────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_verify(self):
        if not self._active:
            return
        self._flush_editor_to_file(self._active)
        self._save_to_disk(self._active)
        self._toolbar.set_verify_busy(True)

        lang = self._lang_for(self._active)
        if lang == "python":
            self._verify_python()
        else:
            self._verify_c()

        self._toolbar.set_verify_busy(False)

    def _verify_c(self):
        src = self._project_dir / self._active
        out = self._project_dir / "gpio_app"
        cmd = ["gcc", str(src), "-o", str(out), "-lwiringPi", "-lpthread", "-Wall"]
        self._bottom.log(f"$ gcc {self._active} -o gpio_app -lwiringPi -lpthread", "info")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                self._bottom.log("Compilação concluída sem erros.", "ok")
                self._bottom.log("$ sudo ./gpio_app", "prompt")
            else:
                for line in result.stderr.strip().splitlines():
                    self._bottom.log(line, "err")
                    self._bottom.log_error(line)
        except FileNotFoundError:
            self._bottom.log("gcc não encontrado. Instale build-essential.", "err")
        except subprocess.TimeoutExpired:
            self._bottom.log("Timeout (>30s).", "err")
        except Exception as e:
            self._bottom.log(f"Erro: {e}", "err")

    def _verify_python(self):
        import sys as _sys
        src = self._project_dir / self._active
        py  = _sys.executable
        self._bottom.log(f"$ py_compile {self._active}", "info")
        try:
            result = subprocess.run(
                [py, "-m", "py_compile", str(src)],
                capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                self._bottom.log("Sintaxe OK — sem erros.", "ok")
                if _sys.platform == "win32":
                    self._bottom.log(f'$ python "{self._active}"', "prompt")
                else:
                    self._bottom.log(f"$ sudo python3 {self._active}", "prompt")
            else:
                for line in (result.stderr or result.stdout).strip().splitlines():
                    self._bottom.log(line, "err")
                    self._bottom.log_error(line)
        except FileNotFoundError:
            self._bottom.log("Python nao encontrado.", "err")
        except subprocess.TimeoutExpired:
            self._bottom.log("Timeout (>15s).", "err")
        except Exception as e:
            self._bottom.log(f"Erro: {e}", "err")

    # ── Execução real do script ───────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_run_script(self):
        """Executa o script Python ativo com sudo (necessário para GPIO)."""
        if not self._active:
            return
        if self._runner and self._runner.running:
            self._bottom.log("Script já em execução. Parando...", "warn")
            self._runner.stop()
            return

        self._flush_editor_to_file(self._active)
        self._save_to_disk(self._active)

        src = self._project_dir / self._active
        self._bottom.log(f"$ sudo python3 {self._active}", "prompt")
        self._bottom._switch(0)

        self._runner = ScriptRunner(
            script_path=src,
            on_output=lambda line, lvl: self._bridge.output_ready.emit(line, lvl),
            on_finish=lambda rc:        self._bridge.finished.emit(rc),
            use_sudo=True,
        )
        self._runner.start()
        self._toolbar.set_verify_busy(True)

    @pyqtSlot(str, str)
    def _on_runner_output(self, line: str, level: str):
        self._bottom.log(line, level)

    @pyqtSlot(int)
    def _on_runner_finished(self, rc: int):
        self._toolbar.set_verify_busy(False)
        if rc == 0:
            self._bottom.log(f"Script encerrado normalmente (código {rc}).", "ok")
        elif rc == -1:
            self._bottom.log("Script interrompido.", "warn")
        else:
            self._bottom.log(f"Script encerrado com erro (código {rc}).", "err")
        self._runner = None

    # ── Templates GPIO ────────────────────────────────────────────────────────
    def _cmd_open_template(self, template_key: str):
        """Cria um novo arquivo a partir de um template GPIO."""
        tmpl = TEMPLATES.get(template_key)
        if not tmpl:
            return
        name = tmpl["file"]
        path = self._project_dir / name
        path.write_text(tmpl["code"], encoding="utf-8")

        entry = FileEntry(name)
        entry.set_plain(tmpl["code"])
        self._files[name] = entry
        if name not in self._open_tabs:
            self._open_tabs.append(name)
            self._tabbar.add_tab(name)
        self._push_recent(str(path))
        self._open_file(name)
        self._bottom.log(f"Template '{tmpl['label']}' aberto em {name}", "ok")
        self._show_editor()

    # ── Upload ────────────────────────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_upload(self):
        self._bottom.log("Upload: use o botão de execução (Ctrl+E) para o script ativo.", "muted")
        self._bottom.log("(Para upload remoto via SSH, configure em Configurações)", "muted")

    # ── Utilitários GPIO ──────────────────────────────────────────────────────
    def _run_pip(self, package: str):
        """Instala pacote Python via pip e exibe resultado no terminal."""
        self._bottom.log(f"$ pip install {package}", "info")
        try:
            result = subprocess.run(
                ["pip", "install"] + package.split(),
                capture_output=True, text=True, timeout=120
            )
            if result.returncode == 0:
                self._bottom.log(f"{package} instalado com sucesso.", "ok")
            else:
                msg = result.stderr.strip() or result.stdout.strip()
                self._bottom.log(msg[:300], "err")
        except Exception as e:
            self._bottom.log(f"Erro: {e}", "err")

    def _cmd_gpio_readall(self):
        """Executa gpio readall e exibe resultado no terminal."""
        self._bottom.log("$ gpio readall", "prompt")
        try:
            r = subprocess.run(
                ["gpio", "readall"],
                capture_output=True, text=True, timeout=5
            )
            if r.returncode == 0:
                for line in r.stdout.splitlines():
                    self._bottom.log(line, "muted")
            else:
                self._bottom.log(
                    "gpio readall falhou — comando disponível apenas em SBCs com wiringOP.", "warn"
                )
        except FileNotFoundError:
            self._bottom.log(
                "Comando 'gpio' não encontrado. Disponível apenas em SBCs com wiringOP.", "warn"
            )

    # ── PIC18F4550 ────────────────────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_pic_upload_hex(self):
        """Seleciona .hex compilado e grava no PIC18F4550 via bootloader USB CDC."""
        # Se o arquivo ativo for .hex, usa-o diretamente
        if self._active and self._active.lower().endswith(".hex"):
            hex_path = self._project_dir / self._active
        else:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Selecionar firmware .hex para o PIC18F4550",
                str(self._project_dir),
                "Intel HEX (*.hex);;Todos os arquivos (*)"
            )
            if not path:
                return
            hex_path = Path(path)

        port = self._settings.value("serial/port", "")
        self._bottom.log(f"Gravando {hex_path.name} no PIC18F4550...", "info")
        self._toolbar.set_verify_busy(True)

        from core.uploader import get_uploader
        uploader = get_uploader(
            "pic18f4550",
            hex_path,
            port,
            on_output=lambda l, lv: self._bridge.output_ready.emit(l, lv),
            on_finish=lambda rc:    self._bridge.finished.emit(rc),
        )
        uploader.upload()

    @pyqtSlot()
    def _cmd_pic_check_tools(self):
        """Verifica se XC8, pk2cmd/pk3cmd e pyserial estão disponíveis."""
        import shutil
        self._bottom.log("── Verificando ferramentas PIC18 ──", "info")
        tools = [
            ("xc8-cc",  "Compilador XC8 (Microchip)"),
            ("xc8",     "Compilador XC8 (alias)"),
            ("pk2cmd",  "PICkit 2 Command Line"),
            ("pk3cmd",  "PICkit 3 Command Line"),
            ("ipecmd",  "MPLAB IPE Command Line"),
        ]
        found_any = False
        for cmd, label in tools:
            where = shutil.which(cmd)
            if where:
                self._bottom.log(f"  ✓ {label}: {where}", "ok")
                found_any = True
            else:
                self._bottom.log(f"  ✗ {label}: não encontrado", "muted")
        try:
            import serial
            self._bottom.log(f"  ✓ pyserial {serial.__version__}: OK", "ok")
            from core.pic_uploader import find_bootloader_port
            port = find_bootloader_port()
            if port:
                self._bottom.log(f"  ✓ Bootloader PIC18 detectado em {port}", "ok")
            else:
                self._bottom.log(
                    "  – Bootloader não detectado (conecte o PIC e segure RB0 no reset)",
                    "muted"
                )
        except ImportError:
            self._bottom.log("  ✗ pyserial: não instalado — pip install pyserial", "err")
        if not found_any:
            self._bottom.log(
                "Instale MPLAB X + XC8 em microchip.com/mplab/compilers", "warn"
            )

    # ── Board Manager (Tarefa 2) ──────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_board_manager(self):
        from ui.board_manager import BoardManagerDialog
        dlg = BoardManagerDialog(self)
        dlg.board_installed.connect(
            lambda bid: self._bottom.log(f"Plataforma instalada: {bid}", "ok")
        )
        dlg.exec()

    # ── Library Manager (Tarefa 3) ────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_library_manager(self):
        from ui.library_manager import LibraryManagerDialog
        dlg = LibraryManagerDialog(self)
        dlg.exec()

    # ── Busca Ctrl+F (Tarefa 8) ───────────────────────────────────────────────
    @pyqtSlot()
    def _toggle_find_bar(self):
        if self._find_bar.isVisible():
            self._find_bar.close_bar()
        else:
            self._find_bar.open_bar()

    @pyqtSlot(str, bool)
    def _on_find_next(self, text: str, forward: bool):
        if not text:
            self._editor.highlight_occurrences("")
            self._find_bar.set_match_info("")
            return
        count = self._editor.highlight_occurrences(text)
        self._editor.find(text, forward)
        if count == 0:
            self._find_bar.set_match_info("Não encontrado")
        else:
            self._find_bar.set_match_info(f"{count} ocorrência(s)")

    @pyqtSlot(str, str)
    def _on_replace_one(self, find_text: str, replace_text: str):
        if not find_text:
            return
        replaced = self._editor.replace_current(find_text, replace_text)
        if replaced:
            self._bottom.log(f"Substituído: '{find_text}' → '{replace_text}'", "ok")
        else:
            self._bottom.log("Nenhuma seleção para substituir.", "muted")

    @pyqtSlot(str, str)
    def _on_replace_all(self, find_text: str, replace_text: str):
        if not find_text:
            return
        count = self._editor.replace_all(find_text, replace_text)
        self._bottom.log(f"Substituídas {count} ocorrência(s).", "ok" if count else "muted")

    @pyqtSlot()
    def _on_find_bar_closed(self):
        self._editor.highlight_occurrences("")
        self._editor.setFocus()

    # ── Autoformatação (Tarefa 9) ──────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_format(self):
        if self._editor.current_language() != "python":
            self._bottom.log("Autoformatação disponível apenas para Python.", "muted")
            return
        code = self._editor.toPlainText()
        from core.formatter import format_with_black
        formatted, err = format_with_black(code)
        if err:
            self._bottom.log(f"Erro ao formatar: {err}", "err")
        else:
            self._editor.setPlainText(formatted)
            self._bottom.log("Código formatado com sucesso.", "ok")

    # ── Debugger pdb (Tarefa 5) ───────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_debug(self):
        if not self._active or not self._active.endswith(".py"):
            self._bottom.log("Depuração disponível apenas para arquivos .py.", "muted")
            return
        self._flush_editor_to_file(self._active)
        self._save_to_disk(self._active)
        src = str(self._project_dir / self._active)
        self._bottom._debugger.start_debug(src)
        self._bottom.open_extra("Debugger")

    # ── Erros clicáveis — abrir por caminho absoluto (Tarefa 7) ──────────────
    @pyqtSlot(str)
    def _open_file_by_path(self, path: str):
        p = Path(path)
        if not p.exists():
            self._bottom.log(f"Arquivo não encontrado: {path}", "warn")
            return
        name = p.name
        if name not in self._files:
            try:
                content = p.read_text(encoding="utf-8", errors="replace")
            except Exception as e:
                self._bottom.log(f"Erro ao abrir '{name}': {e}", "err")
                return
            entry = FileEntry(name)
            entry.set_plain(content)
            self._files[name] = entry
        if name not in self._open_tabs:
            self._open_tabs.append(name)
            self._tabbar.add_tab(name)
        self._push_recent(str(p))
        self._open_file(name)

    # ── Settings Dialog (Tarefa 10) ───────────────────────────────────────────
    @pyqtSlot()
    def _cmd_settings(self):
        from ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self)
        if dlg.exec():
            self._bottom.log("Configurações atualizadas.", "ok")
            new_dir = self._settings.value(
                "project_dir", str(Path.home() / "programas")
            )
            self._project_dir = Path(new_dir)
            self._project_dir.mkdir(parents=True, exist_ok=True)

    # ── Fechar janela ─────────────────────────────────────────────────────────
    def closeEvent(self, event):
        # Salva sessão
        if self._active:
            path = self._project_dir / self._active
            if path.exists():
                self._settings.setValue("session/last_file", str(path))

        modified = [n for n, f in self._files.items() if f.modified]
        if modified:
            msg = QMessageBox(self)
            msg.setWindowTitle("Sair")
            msg.setText(f"Há {len(modified)} arquivo(s) com alterações não salvas.")
            msg.setInformativeText("Salvar antes de sair?")
            msg.setStandardButtons(
                QMessageBox.StandardButton.Save |
                QMessageBox.StandardButton.Discard |
                QMessageBox.StandardButton.Cancel
            )
            msg.setDefaultButton(QMessageBox.StandardButton.Save)
            msg.setWindowModality(Qt.WindowModality.WindowModal)
            ans = msg.exec()
            if ans == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if ans == QMessageBox.StandardButton.Save:
                self._cmd_save_all()
        event.accept()
