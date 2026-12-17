"""
ui/main_window.py — Janela principal da IDE.
Orquestra todos os widgets e gerencia o estado da aplicação.
"""

import os
import sys
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QStackedWidget, QInputDialog, QFileDialog, QMessageBox,
    QDialog, QLabel, QLineEdit, QPushButton, QMenu,
    QListWidget, QListWidgetItem
)
from PyQt6.QtCore import Qt, QTimer, QSettings, pyqtSlot, QObject, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut, QAction

from core.theme import (
    BG_APP, BG_EDITOR, GLOBAL_QSS,
    ACCENT, ACCENT_DIM, TEXT_MAIN
)
from core.files import FileEntry, default_files
from core.gpio_env import ScriptRunner, TEMPLATES
from core.board_detector import BoardDetector, PicMsdDetector, PicHidDetector, PicHidActiveScanner
from core.mikroe_hid_session import MikroeHidSession
from core.tool_installer import ToolInstallWorker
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


# ── Diálogo de identificação de placa CH340 ───────────────────────────────────
class _Ch340SelectorDialog(QDialog):
    """
    Pergunta ao usuário qual placa está conectada via chip CH340.
    Mostra nomes pré-definidos (placas do usuário) + nomes salvos anteriormente.
    """

    _PRESETS = [
        {"name": "ESP32 Screen",             "board_id": "esp32"},
        {"name": "ESP32 Generic",            "board_id": "esp32"},
        {"name": "ESP32 UNO",                "board_id": "esp32"},
        {"name": "Arduino (Nano/Uno/clone)", "board_id": "arduino_uno"},
    ]

    def __init__(self, port: str, custom_names: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Identificar placa")
        self.setFixedSize(400, 340)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet(f"""
            QDialog {{ background: #1e1e1e; color: {TEXT_MAIN};
                       border: 1px solid #3a3a3a; border-radius: 8px; }}
            QLabel  {{ font-size: 11px; color: #aaa; background: transparent; }}
            QListWidget {{ background: #141414; border: 1px solid #2a2a2a;
                           color: #ccc; font-size: 12px; border-radius: 4px; }}
            QListWidget::item {{ padding: 7px 10px; border-bottom: 1px solid #1e1e1e; }}
            QListWidget::item:selected {{ background: #264f78; color: #fff; }}
            QLineEdit {{ background: #111; color: #ddd; border: 1px solid #3a3a3a;
                         border-radius: 4px; padding: 5px 8px; font-size: 11px; }}
            QLineEdit:focus {{ border-color: {ACCENT}; }}
            QPushButton {{ background: #2a2a2a; color: #888; border: none;
                           border-radius: 3px; padding: 4px 10px; font-size: 11px; }}
            QPushButton:hover {{ background: #333; color: #ccc; }}
        """)

        self._chosen_name     = ""
        self._chosen_board_id = "esp32"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        head = QWidget()
        head.setFixedHeight(38)
        head.setStyleSheet("background: #1e1e1e; border-bottom: 1px solid #2a2a2a;")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 0, 14, 0)
        title = QLabel(f"⚡ Placa detectada em {port} — Chip CH340")
        title.setStyleSheet(f"color: {ACCENT}; font-size: 12px; background: transparent;")
        hl.addWidget(title)
        root.addWidget(head)

        body = QWidget()
        body.setStyleSheet("background: #1e1e1e;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14, 12, 14, 0)
        bl.setSpacing(8)

        bl.addWidget(QLabel("Qual placa está conectada nesta porta?"))

        self._list = QListWidget()
        preset_names = {p["name"] for p in self._PRESETS}
        all_opts = list(self._PRESETS) + [
            {"name": n, "board_id": "esp32"}
            for n in custom_names if n not in preset_names
        ]
        for opt in all_opts:
            item = QListWidgetItem(opt["name"])
            item.setData(Qt.ItemDataRole.UserRole, opt)
            self._list.addItem(item)
        if self._list.count():
            self._list.setCurrentRow(0)
        self._list.itemDoubleClicked.connect(lambda _: self.accept())
        bl.addWidget(self._list)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self._new_name_edit = QLineEdit()
        self._new_name_edit.setPlaceholderText("+ Adicionar novo nome...")
        add_row.addWidget(self._new_name_edit, 1)
        btn_add = QPushButton("Adicionar")
        btn_add.clicked.connect(self._add_custom)
        add_row.addWidget(btn_add)
        bl.addLayout(add_row)

        root.addWidget(body, 1)

        # Rodapé
        foot = QWidget()
        foot.setFixedHeight(46)
        foot.setStyleSheet("background: #1e1e1e; border-top: 1px solid #2a2a2a;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 14, 8)
        fl.setSpacing(8)
        fl.addStretch(1)
        btn_later = QPushButton("Selecionar depois")
        btn_later.clicked.connect(self.reject)
        btn_ok = QPushButton("Confirmar")
        btn_ok.setStyleSheet(f"""
            QPushButton {{ background: {ACCENT_DIM}; color: #ffccc0;
                border: none; border-radius: 4px; padding: 4px 14px; font-size: 12px; }}
            QPushButton:hover {{ background: #6a1e1e; }}
        """)
        btn_ok.clicked.connect(self.accept)
        fl.addWidget(btn_later)
        fl.addWidget(btn_ok)
        root.addWidget(foot)

    def _add_custom(self):
        name = self._new_name_edit.text().strip()
        if not name:
            return
        for i in range(self._list.count()):
            if self._list.item(i).text() == name:
                self._list.setCurrentRow(i)
                self._new_name_edit.clear()
                return
        item = QListWidgetItem(name)
        item.setData(Qt.ItemDataRole.UserRole, {"name": name, "board_id": "esp32"})
        self._list.addItem(item)
        self._list.setCurrentItem(item)
        self._new_name_edit.clear()

    def accept(self):
        current = self._list.currentItem()
        if current:
            data = current.data(Qt.ItemDataRole.UserRole)
            self._chosen_name     = data["name"]
            self._chosen_board_id = data["board_id"]
        super().accept()

    def chosen_name(self) -> str:
        return self._chosen_name

    def chosen_board_id(self) -> str:
        return self._chosen_board_id


# ── Janela principal ──────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def showEvent(self, event):
        super().showEvent(event)
        from PyQt6.QtGui import QGuiApplication
        if sys.platform == "win32" and QGuiApplication.platformName() == "windows":
            from core.theme import apply_native_titlebar
            apply_native_titlebar(int(self.winId()))
            self._sharp_taskbar_icon()
            if not getattr(self, "_icon_follows_screen", False):
                # Outra escala de tela pede outro tamanho na barra de tarefas.
                self.windowHandle().screenChanged.connect(lambda _screen: self._sharp_taskbar_icon())
                self._icon_follows_screen = True

    def _sharp_taskbar_icon(self):
        from core.paths import icon_path
        from core.theme import apply_taskbar_icon
        icons = apply_taskbar_icon(int(self.winId()), icon_path())
        if icons:
            self._taskbar_icons = icons  # vivos enquanto a janela existir

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Alpha IDE")
        self.resize(1100, 680)
        self.setMinimumSize(800, 560)
        self.setStyleSheet(GLOBAL_QSS)
        from PyQt6.QtGui import QIcon
        from core.paths import icon_path
        self.setWindowIcon(QIcon(icon_path()))

        # Configurações persistentes
        self._settings = QSettings("OrangePiGPIO", "IDE")

        # Estado
        self._files: dict[str, FileEntry] = {}
        self._open_tabs: list[str] = []
        self._active: str = ""
        from core.paths import projects_root
        self._project_dir = Path(
            self._settings.value("project_dir", str(projects_root()))
        )
        self._project_dir.mkdir(parents=True, exist_ok=True)
        # Mapeia filename → Path completo para arquivos abertos de fora do project_dir
        self._file_paths: dict[str, Path] = {}

        # Recentes: lista de caminhos absolutos (máx 10)
        self._recents: list[str] = json.loads(
            self._settings.value("recents", "[]")
        )

        # Runner de scripts GPIO
        self._runner: ScriptRunner | None = None
        self._bridge  = _RunnerBridge()
        self._bridge.output_ready.connect(self._on_runner_output)
        self._bridge.finished.connect(self._on_runner_finished)

        # Detector de placas USB (serial)
        self._detector = BoardDetector(self)
        self._ch340_active_port: str  = ""   # porta COM com placa CH340 identificada
        self._active_board_port: str  = ""   # porta COM da última placa detectada automaticamente

        # Detector de PIC18F4550 em modo bootloader MSD (USB-uC)
        self._pic_detector = PicMsdDetector(self)
        self._pic_boot_drive: str = ""      # letra do drive ex: "E:"

        # Detector de PIC18F4550 em modo bootloader HID mikroElektronika
        self._pic_hid_detector = PicHidDetector(self)
        self._pic_hid_detected: bool = False
        # BOOTSTART lido do dispositivo via protocolo HID (0 = não lido ainda)
        # Alimenta -mrom=default,-<bootstart>-7fff na compilação (Tarefa 80)
        # Persistido em QSettings para compilações offline (Otimização #1)
        saved = int(self._settings.value("pic/hid_bootstart", 0) or 0)
        self._pic_hid_bootstart: int = saved
        # Sessão HID persistente (Tarefa 84) — mantém bootloader segurado
        self._hid_session: MikroeHidSession | None = None
        self._pending_hid_upload: Path | None = None   # upload enfileirado antes da sessão conectar
        # Segura o bootloader ao detectar. Desliga depois de gravar/liberar,
        # para o programa rodar nos próximos resets; o Ctrl+E religa.
        self._hid_auto_hold: bool = True

        # Bibliotecas instaladas por plataforma (menu "Adicionar biblioteca")
        self._libs_cache: dict[str, list] = {}

        # Compilação em andamento (qualquer toolchain) — evita Ctrl+R duplo
        self._compile_thread = None
        self._compile_on_success = None
        # True enquanto o editor carrega um arquivo — ignora modificationChanged
        self._loading_editor = False

        self._build_ui()
        from ui.ai_controller import AiController
        self._ai = AiController(self, self._ai_panel)
        self._connect_signals()
        self._setup_shortcuts()

        # Carrega sessão anterior ou exibe tela inicial
        self._load_project_or_defaults()
        self._refresh_all()

        # Inicia detecção de placas USB (serial), PIC HID mikroElektronika e PIC MSD (USB-uC legado)
        QTimer.singleShot(400, self._detector.start)
        QTimer.singleShot(600, self._pic_detector.start)
        QTimer.singleShot(800, self._pic_hid_detector.start)

        # Verifica e instala ferramentas ausentes em background, sem bloquear UI.
        # Delay de 2 s garante que a janela esteja visível e responsiva primeiro.
        QTimer.singleShot(2000, self._start_background_tool_install)

    # ── Startup: instalação automática de ferramentas ─────────────────────────
    def _start_background_tool_install(self):
        """Instala ferramentas ausentes em background sem travar a UI."""
        self._tool_install_worker = ToolInstallWorker()
        self._tool_install_worker.progress.connect(
            lambda msg: self._bottom.log(msg, "info")
        )
        self._tool_install_worker.tool_done.connect(
            lambda name, ok, detail: self._bottom.log(
                f"{'✓' if ok else '✗'} {name}" + ("" if ok else f": {detail}"),
                "ok" if ok else "warn",
            )
        )
        self._tool_install_worker.all_done.connect(
            lambda: self._bottom.log("Ferramentas verificadas.", "muted")
        )
        self._tool_install_worker.start()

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
        from ui.ai_panel import AiPanel
        self._ai_panel = AiPanel(self)
        splitter.addWidget(self._ai_panel)
        self._ai_panel.hide()
        self._main_splitter = splitter
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([260, 800, 380])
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
        tb.new_file.connect(self._show_new_project_dialog)
        tb.open_file.connect(self._cmd_open_file)
        tb.save_file.connect(self._cmd_save)
        tb.verify.connect(self._cmd_verify)
        tb.upload.connect(self._cmd_run_script)
        tb.terminal.connect(lambda: self._bottom._switch(0))
        tb.settings.connect(self._cmd_settings)
        tb.ai_chat.connect(self._toggle_ai_chat)
        self._ai_panel.close_requested.connect(self._toggle_ai_chat)
        mb["ai_chat"].triggered.connect(self._toggle_ai_chat)
        mb["git_versions"].triggered.connect(self._cmd_git_versions)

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
        mb["pic_hid_reboot"].triggered.connect(self._cmd_pic_hid_reboot)
        mb["pic_check_tools"].triggered.connect(self._cmd_pic_check_tools)
        mb["fpga_flash"].setChecked(self._settings.value("fpga/flash", False, type=bool))
        mb["fpga_flash"].toggled.connect(lambda on: self._settings.setValue("fpga/flash", on))
        mb["find"].triggered.connect(self._toggle_find_bar)
        mb["format"].triggered.connect(self._cmd_format)
        mb["board_manager"].triggered.connect(self._cmd_board_manager)
        mb["lib_manager"].triggered.connect(lambda: self._cmd_library_manager())
        self._menubar._menus["add_lib"].aboutToShow.connect(self._popular_menu_adicionar_biblioteca)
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

        # Editor modificado — modificationChanged segue o undo stack do documento
        # (setPlainText zera; desfazer até o estado salvo também zera)
        self._editor.document().modificationChanged.connect(self._on_editor_changed)

        # Detector de placas USB (serial)
        self._detector.board_connected.connect(self._on_board_usb_connected)
        self._detector.board_disconnected.connect(self._on_board_usb_disconnected)
        self._detector.pyserial_missing.connect(self._on_pyserial_missing)
        # TODO: reavaliar diferenciação CH340 se necessário no futuro
        # self._detector.ambiguous_board_detected.connect(self._on_ch340_detected)
        # self._statusbar.remap_port.connect(self._cmd_remap_ch340_port)

        # Detector de PIC18F4550 modo bootloader MSD (USB-uC)
        self._pic_detector.pic_drive_found.connect(self._on_pic_drive_found)
        self._pic_detector.pic_drive_lost.connect(self._on_pic_drive_lost)

        # Detector de PIC18F4550 modo bootloader HID (mikroElektronika)
        self._pic_hid_detector.pic_hid_found.connect(self._on_pic_hid_found)
        self._pic_hid_detector.pic_hid_lost.connect(self._on_pic_hid_lost)
        self._pic_hid_detector.hid_unavailable.connect(
            lambda msg: self._bottom.log(f"[HID] {msg}", "warn")
        )

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(self._show_new_project_dialog)
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self._cmd_open_file)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self._cmd_save)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self).activated.connect(self._cmd_save_all)
        QShortcut(QKeySequence("Ctrl+W"), self).activated.connect(self._cmd_close_tab)
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(self._cmd_verify)
        QShortcut(QKeySequence("Ctrl+E"), self).activated.connect(self._cmd_run_script)

    # ── Projeto / Recentes ────────────────────────────────────────────────────
    def _load_project_or_defaults(self):
        # Sempre inicia com tela inicial — o usuário escolhe via recentes ou abrindo
        pass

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
            _BOARD_LANGS = {
                "rpi_pico":        ["Python", "C"],
                "rpi_pico2":       ["Python", "C"],
                "esp32":           ["C"],
                "esp32s3":         ["C"],
                "esp32c3":         ["C"],
                "arduino_r4_wifi": ["C"],
                "pic18f4550":      ["C"],
                "tang_nano_9k":    ["Verilog"],
            }

            if saved_board and saved_board in _BID:
                board   = _BID[saved_board]
                allowed = _BOARD_LANGS.get(saved_board, ["Python", "C"])
                lang    = saved_lang if saved_lang in allowed else board.get("lang", allowed[0])
                self._statusbar.set_board(saved_board)
                self._statusbar.set_language(lang)
                self._editor.set_language(self._lang_for(name))
            else:
                self._apply_lang_for_file(name)

        except Exception:
            self._show_new_project_dialog()

    def _show_new_project_dialog(self):
        from ui.new_project_wizard import NewProjectWizard

        # Pré-seleciona placa se já houver uma conectada via USB
        detected_id = ""
        if self._detector.connected_boards:
            detected_id = next(iter(self._detector.connected_boards.values()))["board"]["id"]

        wiz = NewProjectWizard(self, detected_board_id=detected_id)
        if not wiz.exec():
            return   # cancelado — fica na tela inicial

        lang         = wiz.language       # "python" | "c" | "ino"
        raw_board_id = wiz.board_id       # "" = auto-detectar
        name         = wiz.project_name   # ex: "blink_led"
        folder       = wiz.project_folder
        filename     = wiz.filename       # ex: "blink_led.py"

        # Estrutura canônica: <folder>/<name>/<name>.<ext>
        # Para todos os tipos (py, c, ino) — satisfaz regra Arduino e organiza tudo igual.
        from pathlib import Path as _Path
        folder_path = _Path(folder) / name
        if folder_path.exists():
            from PyQt6.QtWidgets import QMessageBox
            box = QMessageBox(self)
            box.setWindowModality(Qt.WindowModality.WindowModal)
            box.setWindowTitle("Projeto já existe")
            box.setText(f"A pasta '{name}' já existe.\nSobrescrever?")
            box.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
            )
            if box.exec() != QMessageBox.StandardButton.Yes:
                return
        folder_path.mkdir(parents=True, exist_ok=True)

        self._project_dir = folder_path
        self._settings.setValue("project_dir", str(folder_path))

        # Resolve board label ANTES do fallback (para o cabeçalho)
        from ui.statusbar import BOARD_BY_ID as _BID
        board_label = _BID[raw_board_id]["label"] if raw_board_id in _BID else None

        # Cabeçalho de comentário conforme Tarefa 15
        from core.project_header import build_project_header
        preamble = build_project_header(lang, board_label, name)

        # Mapeia linguagem do wizard para o formato interno
        lang_display = {"python": "Python", "c": "C", "ino": "C", "verilog": "Verilog"}[lang]

        # Board padrão quando auto-detectar
        board_id = raw_board_id or {
            "python": "rpi_pico", "c": "esp32", "ino": "arduino_r4_wifi",
            "verilog": "tang_nano_9k",
        }[lang]

        # Grava alphaide.json — fonte de verdade da placa alvo do projeto
        import json as _json
        _bootloader = "mikroe_hid" if board_id == "pic18f4550" else ""
        _meta = {
            "nome":       name,
            "linguagem":  lang,
            "placa":      board_id,
            "bootloader": _bootloader,
        }
        (folder_path / "alphaide.json").write_text(
            _json.dumps(_meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        self._settings.setValue("last_board_id", board_id)
        if board_id == "tang_nano_9k":
            from core.fpga_gowin import MODELO_CST
            cst = folder_path / f"{_Path(filename).stem}.cst"
            if not cst.exists():
                cst.write_text(MODELO_CST, encoding="utf-8")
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

        board = _BID.get(board_id, _BID.get("esp32", list(_BID.values())[0]))

        # Guarda pendente para salvar no QSettings quando o arquivo for gravado
        self._pending_file_board = board_id
        self._pending_file_lang  = language

        # Salva em disco antes de abrir (garante que o arquivo existe com conteúdo)
        self._save_to_disk(name)

        # Abre no editor (adiciona aba, carrega conteúdo, atualiza recentes)
        self._open_file(name)

        # Ajusta statusbar e toolbar para a placa/linguagem do projeto
        self._statusbar.set_board(board_id)
        self._statusbar.set_language(language)
        self._editor.set_language(self._lang_for(name))

        self._bottom.log(
            f"Projeto: {name}  |  {board['label']}  |  {language}", "info"
        )
        self._atualizar_aba_dispositivo()

    def _save_file_settings(self, filepath: str, board_id: str, language: str):
        key = self._file_settings_key(filepath)
        self._settings.setValue(f"{key}/board_id", board_id)
        self._settings.setValue(f"{key}/language",  language)

    @staticmethod
    def _file_settings_key(filepath: str) -> str:
        import hashlib
        h = hashlib.md5(filepath.encode()).hexdigest()[:10]
        return f"files/{h}"

    def _saved_project_board_id(self) -> str:
        """board_id salvo no QSettings para o arquivo ativo, ou '' se não houver.
        Persiste independente de qual placa USB estiver conectada agora."""
        if not self._active:
            return ""
        path = self._full_path(self._active)
        key  = self._file_settings_key(str(path))
        return self._settings.value(f"{key}/board_id", "")

    def _get_project_board_id(self) -> str:
        """Placa ALVO do projeto ativo — fonte: QSettings (gravado na criação).
        Nunca usa a placa USB conectada; use _active_board_port para upload."""
        saved = self._saved_project_board_id()
        return saved if saved else self._statusbar.current_board["id"]

    def _make_stub(self, board_id: str, language: str, filename: str) -> str:
        base = Path(filename).stem
        if language == "Verilog":
            from core.fpga_gowin import modelo_verilog
            return modelo_verilog(base)
        if language == "Python":
            stubs = {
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
                    f"/* {base} -- PIC18F4550 (XC8 2.x)\n"
                    " * Bootloader: mikroElektronika HID (VID=0x1234, PID=0x0001)\n"
                    " * Cristal: 8 MHz\n"
                    " *\n"
                    " * NAO incluir #pragma config — os config bits ja foram gravados\n"
                    " * pelo bootloader via ICSP (NOTAS_MIKROE_HID.md).\n"
                    " *\n"
                    " * Compilar: xc8-cc -mcpu=18F4550 main.c -o main.hex\n"
                    " *   (sem -mcodeoffset: bootloader fica no FIM da memoria, 0x7800+)\n"
                    " *   (a IDE compila sem offset automaticamente via Ctrl+R)\n"
                    " *\n"
                    " * Gravar: Ctrl+R (compilar) -> Ctrl+E (gravar .hex via bootloader HID)\n"
                    " */\n\n"
                    "#include <xc.h>\n"
                    "#define _XTAL_FREQ 8000000UL   /* cristal real: 8 MHz */\n\n"
                    "void main(void) {\n"
                    "    TRISDbits.TRISD0 = 0;   /* RD0 como saida (LED) */\n"
                    "    LATDbits.LATD0   = 0;\n\n"
                    "    while (1) {\n"
                    "        /* seu codigo aqui */\n"
                    "    }\n"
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
        elif name.lower().endswith((".v", ".sv")):
            self._editor.set_language("verilog")
            self._statusbar.set_language("Verilog")
        self._atualizar_aba_dispositivo()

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
        entry.modified = True   # ainda não existe em disco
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
        if name.lower().endswith((".v", ".sv")):
            return "verilog"
        return "none"

    def _full_path(self, name: str) -> Path:
        """Caminho absoluto do arquivo: usa path rastreado individualmente ou project_dir."""
        return self._file_paths.get(name, self._project_dir / name)

    @staticmethod
    def _xc8_hex_path(src: Path) -> Path:
        """Caminho absoluto do .hex gerado pelo XC8: sempre ao lado do .c fonte."""
        return src.with_suffix(".hex")

    def _load_editor(self, name: str):
        entry = self._files.get(name)
        if not entry:
            return
        self._editor.blockSignals(True)
        self._loading_editor = True
        try:
            lang = self._lang_for(name)
            self._editor.set_language(lang)
            self._editor.load_lines(entry.lines)
            # setPlainText zera o flag — restaura o estado real da entrada
            self._editor.document().setModified(entry.modified)
        finally:
            self._loading_editor = False
            self._editor.blockSignals(False)
        # Status bar
        display = {"python": "Python", "c": "C", "hex": "HEX", "verilog": "Verilog",
                   "none": "Text"}.get(lang, "Text")
        if "Makefile" in name:
            display = "Makefile"
        self._statusbar.set_language(display)

    def _on_editor_changed(self, modified: bool):
        if self._loading_editor:
            return
        if self._active and self._active in self._files:
            self._files[self._active].modified = modified
            self._tabbar.set_modified(self._active, modified)

    def _on_lang_changed(self, lang_display: str):
        """Troca o highlight do editor quando usuário seleciona linguagem na statusbar."""
        mapping = {"Python": "python", "C": "c", "Verilog": "verilog"}
        lang = mapping.get(lang_display, "none")
        self._editor.set_language(lang)
        self._bottom.log(f"Linguagem: {lang_display}", "muted")
        self._atualizar_aba_dispositivo()

    def _on_board_changed(self, board: dict):
        """Chamado quando o usuário troca a placa manualmente na statusbar."""
        lang = board["lang"]
        mapping = {"Python": "python", "C": "c", "Verilog": "verilog"}
        self._editor.set_language(mapping.get(lang, "python"))
        self._bottom.log(
            f"Placa: {board['label']} ({board['chip']})  |  Linguagem: {lang}", "info"
        )
        self._atualizar_aba_dispositivo()

        # Persiste a escolha manual no QSettings do arquivo ativo
        # para que _get_project_board_id() reflita a nova escolha.
        if self._active:
            path = self._full_path(self._active)
            key  = self._file_settings_key(str(path))
            saved_lang = self._settings.value(f"{key}/language", lang)
            self._save_file_settings(str(path), board["id"], saved_lang)

    @pyqtSlot(dict, str)
    def _on_board_usb_connected(self, board: dict, port: str):
        """Chamado automaticamente quando uma placa conhecida é conectada via USB."""
        firmware = board.get("firmware", "")
        label    = board["label"]
        chip     = board["chip"]
        lang     = board["lang"]

        # Só sobrescreve a placa da statusbar se não há projeto ativo com board diferente.
        # A placa conectada via USB é para UPLOAD — não deve mudar a placa ALVO do projeto.
        saved = self._saved_project_board_id()
        applied = not saved or saved == board["id"]
        if applied:
            self._statusbar.set_board(board["id"])
            self._editor.set_language("python" if lang == "Python" else "c")
            self._statusbar.set_language(lang)
        else:
            # Placa conectada ≠ placa alvo do projeto — avisa mas não altera
            from ui.statusbar import BOARD_BY_ID as _BID
            proj_label = _BID.get(saved, {}).get("label", saved)
            self._bottom.log(
                f"⚠ Placa detectada ({label}) ≠ placa alvo do projeto ({proj_label}).\n"
                "  Compilação (Ctrl+R) usará a placa correta do projeto.\n"
                "  Conecte a placa certa antes de gravar (Ctrl+E).",
                "warn"
            )

        # Atualiza status de conexão
        self._statusbar.set_connection(True)

        # Guarda a porta detectada — usada como prioridade no upload
        self._active_board_port = port

        # Rastreia porta CH340 para permitir reatribuição via botão direito
        if chip == "CH340":
            self._ch340_active_port = port
            self._statusbar.set_remap_port_enabled(True)
        else:
            self._ch340_active_port = ""
            self._statusbar.set_remap_port_enabled(False)

        # Pré-preenche a porta no monitor serial (usuário ainda precisa clicar Conectar)
        saved_baud = int(self._settings.value("serial/baud", 9600))
        self._bottom.set_serial_port(port, saved_baud)

        # Loga no terminal
        self._bottom.log(
            f"🔌 Placa detectada: {label} ({chip})  →  {port}", "ok"
        )
        if firmware:
            self._bottom.log(f"   Firmware: {firmware}", "muted")
        if applied:
            self._bottom.log(
                f"   Linguagem selecionada automaticamente: {lang}", "muted"
            )
        self._bottom.log(
            f"   Monitor serial: abra a aba 'Saída Serial' e clique 'Conectar'",
            "muted",
        )
        self._atualizar_aba_dispositivo()

    @pyqtSlot(dict)
    def _on_board_usb_disconnected(self, board: dict):
        """Chamado quando a placa é desconectada."""
        label = board["label"]
        self._statusbar.set_connection(False)
        self._active_board_port = ""
        self._bottom.stop_serial()
        self._bottom.log(f"🔌 Placa removida: {label}", "warn")
        if board.get("chip") == "CH340":
            self._ch340_active_port = ""
            self._statusbar.set_remap_port_enabled(False)
        self._atualizar_aba_dispositivo()

    # ── Aba Dispositivo (Tasks 54/55) ─────────────────────────────────────────

    _MICROPYTHON_BOARDS = frozenset(
        {"rpi_pico", "rpi_pico2", "esp32", "esp32s3", "esp32c3"}
    )

    def _deve_mostrar_gerenciador_dispositivo(self) -> bool:
        board = self._statusbar.current_board
        board_id = board.get("id", "") if board else ""
        return (
            self._editor.current_language() == "python"
            and board_id in self._MICROPYTHON_BOARDS
        )

    def _atualizar_aba_dispositivo(self):
        visible = self._deve_mostrar_gerenciador_dispositivo()
        self._sidebar.show_device_tab(visible)
        if visible:
            self._sidebar.set_device_port(self._active_board_port)
            self._sidebar.set_device_local_dir(self._project_dir)

    @pyqtSlot()
    def _on_pyserial_missing(self):
        """Chamado uma vez se pyserial não estiver instalado."""
        self._bottom.log(
            "Detecção automática de placas requer pyserial.", "muted"
        )
        self._bottom.log(
            "Execute: pip install pyserial", "muted"
        )

    @pyqtSlot(str)
    def _on_pic_drive_found(self, drive: str):
        """PIC18F4550 em modo bootloader USB-uC detectado como drive MSD."""
        self._pic_boot_drive = drive
        self._statusbar.set_board("pic18f4550")
        self._statusbar.set_language("C")
        self._editor.set_language("c")
        self._statusbar.set_connection(True)
        self._bottom.log(
            f"🔴 Placa detectada: PIC18F4550 (modo bootloader) → {drive}", "ok"
        )
        self._bottom.log(
            "   Ctrl+R para compilar com XC8 · Ctrl+E para gravar via USB-uC",
            "muted"
        )

    @pyqtSlot(str)
    def _on_pic_drive_lost(self, drive: str):
        """Drive MSD do bootloader foi removido."""
        if self._pic_boot_drive == drive:
            self._pic_boot_drive = ""
        self._statusbar.set_connection(False)
        self._bottom.log(f"🔴 PIC18F4550 bootloader removido ({drive})", "warn")

    def _hid_session_active(self) -> bool:
        return bool(self._hid_session and self._hid_session.isRunning())

    @pyqtSlot()
    def _on_pic_hid_found(self):
        """PIC em modo bootloader enumerou — conecta e segura (como o mikroBootloader)."""
        self._pic_hid_detected = True
        self._statusbar.set_board("pic18f4550")
        self._statusbar.set_language("C")
        if self._active and self._lang_for(self._active) == "c":
            self._editor.set_language("c")
        self._atualizar_aba_dispositivo()

        if self._hid_session_active():
            return
        if self._pending_hid_upload is None and not self._hid_auto_hold:
            self._bottom.log(
                "PIC passou pelo bootloader — deixando o programa executar. "
                "Para gravar: Ctrl+E e depois resete o PIC.",
                "muted",
            )
            return
        if self._mikrobootloader_running():
            self._bottom.log(
                "PIC18F4550 em bootloader detectado, mas o mikroBootloader.exe está aberto.\n"
                "  A IDE não vai conectar: dois programas no mesmo bootloader\n"
                "  misturam pacotes e corrompem a flash. Feche-o e resete o PIC.",
                "warn",
            )
            return
        vid, pid = self._pic_hid_detector.detected_ids
        if vid:
            self._create_hid_session(vid, pid)

    @pyqtSlot()
    def _on_pic_hid_lost(self):
        """Bootloader HID saiu do barramento."""
        self._pic_hid_detected = False
        if not self._hid_session_active():
            self._statusbar.set_connection(False)

    def _create_hid_session(self, vid: int, pid: int):
        """Conecta ao bootloader e o mantém segurado."""
        if self._hid_session_active():
            return
        session = MikroeHidSession(vid, pid, parent=self)
        session.connected.connect(self._on_hid_session_connected)
        session.lost.connect(self._on_hid_session_lost)
        session.log_line.connect(self._on_runner_output)
        session.upload_progress.connect(self._on_hid_upload_progress)
        session.upload_finished.connect(self._on_hid_upload_finished)
        session.finished.connect(session.deleteLater)
        self._hid_session = session
        self._bottom.log(
            f"Conectando ao PIC18F4550 (VID=0x{vid:04X}, PID=0x{pid:04X})...", "muted"
        )
        session.start()

    @pyqtSlot(dict)
    def _on_hid_session_connected(self, bootinfo: dict):
        """INFO + BOOT aceitos — bootloader segurado."""
        boot_start = int(bootinfo.get("BootStart", 0))
        if boot_start:
            if self._pic_hid_bootstart and boot_start != self._pic_hid_bootstart:
                self._bottom.log(
                    f"  BootStart mudou: 0x{self._pic_hid_bootstart:04X} → "
                    f"0x{boot_start:04X}. Recompile (Ctrl+R) antes de gravar.",
                    "warn",
                )
            self._pic_hid_bootstart = boot_start
            self._settings.setValue("pic/hid_bootstart", boot_start)
        self._statusbar.set_board("pic18f4550")
        self._statusbar.set_connection(True)
        self._bottom.log(
            f"✓ PIC18F4550 conectado e segurado no bootloader "
            f"(BootStart 0x{boot_start:04X}, EraseBlock {bootinfo.get('EraseBlock', 0)}).\n"
            "  Ctrl+E grava o .hex  ·  Ferramentas → Reiniciar PIC libera para rodar o programa.",
            "ok",
        )
        if self._pending_hid_upload is not None and self._hid_session:
            path = self._pending_hid_upload
            self._pending_hid_upload = None
            self._send_hid_upload(path)

    @pyqtSlot(bool)
    def _on_hid_session_lost(self, rebooted: bool):
        """Sessão terminou (gravou, reiniciou, falhou ou USB removido)."""
        self._hid_session = None
        if rebooted:
            # O programa gravado precisa rodar nos próximos resets
            self._hid_auto_hold = False
        self._statusbar.set_connection(False)
        self._toolbar.set_verify_busy(False)

    def _send_hid_upload(self, hex_path: Path):
        self._toolbar.set_verify_busy(True)
        self._bottom.log(f"Gravando {hex_path.name} → PIC18F4550 (HID)...", "info")
        self._hid_session.request_upload(hex_path)

    # ── CH340 — identificação manual com persistência por porta ──────────────

    @pyqtSlot(str, str)
    def _on_ch340_detected(self, port: str, vid_pid: str):
        """
        Chip ambíguo CH340 detectado. Verifica associação salva ou pede ao usuário.
        Cada porta COM guarda a escolha de forma persistente via QSettings.
        """
        saved_name = self._settings.value(f"ch340_ports/{port}", "")
        if saved_name:
            saved_bid = self._settings.value(
                f"ch340_names/{saved_name}/board_id", "esp32"
            )
            board = self._make_ch340_board(saved_name, saved_bid)
            self._detector.resolve_ambiguous(port, board)
            self._bottom.log(
                f"Placa detectada: {saved_name} (CH340, {port}) — lembrado", "ok"
            )
            return

        custom_names = self._load_ch340_custom_names()
        dlg = _Ch340SelectorDialog(port, custom_names, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            name     = dlg.chosen_name()
            board_id = dlg.chosen_board_id()
            # Persiste nome customizado (se não for preset)
            preset_names = {p["name"] for p in _Ch340SelectorDialog._PRESETS}
            if name not in preset_names:
                self._save_ch340_custom_name(name, board_id)
            # Sempre persiste o board_id do nome (mesmo para presets)
            self._settings.setValue(f"ch340_names/{name}/board_id", board_id)
            # Persiste associação porta ↔ nome
            self._settings.setValue(f"ch340_ports/{port}", name)
            board = self._make_ch340_board(name, board_id)
            self._detector.resolve_ambiguous(port, board)
        else:
            self._bottom.log(
                f"⚠ CH340 em {port}: seleção pendente. "
                "Desconecte e reconecte para selecionar novamente.",
                "warn",
            )

    @pyqtSlot()
    def _cmd_remap_ch340_port(self):
        """Permite ao usuário corrigir a associação porta ↔ placa CH340."""
        port = self._ch340_active_port
        if not port:
            return
        custom_names = self._load_ch340_custom_names()
        dlg = _Ch340SelectorDialog(port, custom_names, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            name     = dlg.chosen_name()
            board_id = dlg.chosen_board_id()
            preset_names = {p["name"] for p in _Ch340SelectorDialog._PRESETS}
            if name not in preset_names:
                self._save_ch340_custom_name(name, board_id)
            self._settings.setValue(f"ch340_names/{name}/board_id", board_id)
            self._settings.setValue(f"ch340_ports/{port}", name)
            board = self._make_ch340_board(name, board_id)
            # Atualiza detecção em memória com o novo board
            self._detector.resolve_ambiguous(port, board)
            self._bottom.log(
                f"Placa reatribuída: {name} (CH340, {port})", "ok"
            )

    def _make_ch340_board(self, name: str, board_id: str) -> dict:
        """Constrói o dict de placa para um chip CH340 com nome customizado."""
        from ui.statusbar import BOARD_BY_ID
        base  = BOARD_BY_ID.get(board_id, BOARD_BY_ID.get("esp32"))
        board = base.copy()
        board["label"]    = name
        board["chip"]     = "CH340"
        board["firmware"] = "CH340"
        return board

    def _load_ch340_custom_names(self) -> list[str]:
        return json.loads(self._settings.value("ch340_custom_names", "[]"))

    def _save_ch340_custom_name(self, name: str, board_id: str):
        names = self._load_ch340_custom_names()
        if name not in names:
            names.append(name)
            self._settings.setValue("ch340_custom_names", json.dumps(names))
        self._settings.setValue(f"ch340_names/{name}/board_id", board_id)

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
            "Todos os suportados (*.py *.c *.h *.ino *.hex *.v *.sv *.cst);;"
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
        self._file_paths[name] = p   # rastreia caminho absoluto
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
        path = self._full_path(name)
        if path.exists():
            self._push_recent(str(path))
        else:
            self._update_recents_sidebar()
        self._show_editor()

    def _flush_editor_to_file(self, name: str):
        """Copia o texto do editor para a entrada — só vale para o arquivo ATIVO.

        O editor exibe apenas o arquivo ativo; copiar seu texto para qualquer
        outra entrada sobrescreveria o conteúdo dela.
        """
        if name != self._active:
            return
        entry = self._files.get(name)
        if entry:
            entry.set_plain(self._editor.toPlainText())

    def _mark_saved(self, name: str):
        entry = self._files.get(name)
        if entry:
            entry.modified = False
        self._tabbar.set_modified(name, False)
        if name == self._active:
            self._editor.document().setModified(False)

    def _save_active(self) -> bool:
        """Grava o arquivo ativo em disco e limpa o indicador de modificação."""
        if not self._active or self._active not in self._files:
            return False
        self._flush_editor_to_file(self._active)
        if not self._save_to_disk(self._active):
            return False
        self._mark_saved(self._active)
        return True

    def _save_modified_files(self) -> list[str]:
        """Grava todos os arquivos com alterações. Retorna os nomes salvos."""
        self._flush_editor_to_file(self._active)
        saved = []
        for name, entry in list(self._files.items()):
            if entry.modified and self._save_to_disk(name):
                self._mark_saved(name)
                saved.append(name)
        return saved

    @pyqtSlot()
    def _cmd_save(self):
        if not self._save_active():
            return
        ts = datetime.now().strftime("%H:%M:%S")
        self._bottom.log(f"[salvo] {self._active} às {ts}", "ok")
        self._statusbar.set_save_status(f"Salvo {ts}")

    @pyqtSlot()
    def _cmd_save_all(self):
        saved = self._save_modified_files()
        pending = [n for n, f in self._files.items() if f.modified]
        if pending:
            self._bottom.log(
                f"Não foi possível salvar: {', '.join(pending)}", "err"
            )
        elif saved:
            self._bottom.log(f"[salvo] {len(saved)} arquivo(s) salvo(s).", "ok")
        else:
            self._bottom.log("Nenhuma alteração para salvar.", "muted")

    def _save_to_disk(self, name: str) -> bool:
        try:
            entry = self._files[name]
            path = self._full_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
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
            return True
        except Exception as e:
            self._bottom.log(f"Erro ao salvar '{name}': {e}", "error")
            return False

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
            # Alterações descartadas: volta ao conteúdo do disco para que um
            # "Salvar tudo" posterior não grave o texto descartado.
            try:
                content = self._full_path(name).read_text(
                    encoding="utf-8", errors="replace"
                )
                self._files[name].set_plain(content)
                self._files[name].modified = False
            except OSError:
                self._files.pop(name, None)
        # Bloqueia sinais do tabbar durante a remoção para evitar
        # re-emissão de tab_closed enquanto o widget está sendo destruído
        self._tabbar.blockSignals(True)
        self._tabbar.remove_tab(name)
        self._tabbar.blockSignals(False)

        # _file_paths é mantido: a sidebar ainda pode reabrir o arquivo
        # e ele precisa continuar apontando para o caminho original.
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
        if name not in self._files:
            return
        new_name, ok = QInputDialog.getText(
            self, "Renomear arquivo", "Novo nome:", text=name
        )
        new_name = new_name.strip()
        if not ok or not new_name or new_name == name:
            return
        if any(c in new_name for c in '\\/:*?"<>|'):
            self._bottom.log(f"Nome inválido: '{new_name}'", "warn")
            return

        old_path = self._full_path(name)
        new_path = old_path.parent / new_name
        if new_name in self._files or new_path.exists():
            self._bottom.log(
                f"Não foi possível renomear: '{new_name}' já existe.", "warn"
            )
            return

        # Renomeia em disco primeiro — só altera o estado se der certo
        if old_path.exists():
            try:
                old_path.rename(new_path)
            except OSError as e:
                self._bottom.log(f"Erro ao renomear '{name}': {e}", "err")
                return
            # Placa/linguagem salvas por caminho acompanham o arquivo
            old_key = self._file_settings_key(str(old_path))
            board_id = self._settings.value(f"{old_key}/board_id", "")
            if board_id:
                self._save_file_settings(
                    str(new_path), board_id,
                    self._settings.value(f"{old_key}/language", ""),
                )
            if str(old_path) in self._recents:
                self._recents.remove(str(old_path))

        self._flush_editor_to_file(name)
        entry = self._files.pop(name)
        entry.name = new_name
        self._files[new_name] = entry
        self._file_paths.pop(name, None)
        self._file_paths[new_name] = new_path
        was_open = name in self._open_tabs
        self._open_tabs = [new_name if t == name else t for t in self._open_tabs]
        if self._active == name:
            self._active = new_name

        self._tabbar.blockSignals(True)
        self._tabbar.remove_tab(name)
        self._tabbar.blockSignals(False)
        if was_open:
            self._tabbar.add_tab(new_name, active=(self._active == new_name))
            self._tabbar.set_modified(new_name, entry.modified)
        if self._active:
            self._tabbar.set_active(self._active)
        if new_path.exists():
            self._push_recent(str(new_path))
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
        if self._compile_thread is not None:
            self._bottom.log("Compilação já em andamento — aguarde terminar.", "muted")
            return
        self._save_active()

        # Cada _verify_* inicia um CompilerThread (via _start_compile) ou
        # retorna cedo com erro; o indicador "ocupado" é controlado lá.
        lang = self._lang_for(self._active)
        if lang == "python":
            self._verify_python()
        elif self._active.endswith(".ino"):
            self._verify_ino()
        elif lang == "c":
            self._verify_c()
        elif lang == "verilog":
            self._verify_fpga()
        else:
            self._bottom.log(
                f"Verificação não disponível para '{self._active}'.", "muted"
            )

    def _start_compile(self, cmd: list, tool: str, cwd: str | None = None,
                       output_path: str = "", timeout: int = 120,
                       on_success=None, hide_line=None):
        """Roda um compilador em CompilerThread — a UI nunca congela."""
        from core.xc8_compiler import CompilerThread
        self._bottom._switch(0)
        self._toolbar.set_verify_busy(True)
        thread = CompilerThread(
            cmd, cwd, output_path, tool=tool, timeout=timeout, parent=self,
            hide_line=hide_line,
        )
        thread.log_line.connect(self._on_runner_output)
        thread.error_line.connect(self._bottom.log_error)
        thread.finished_compile.connect(self._on_compile_finished)
        # deleteLater só após o QThread terminar de fato (não no sinal do run())
        thread.finished.connect(thread.deleteLater)
        self._compile_thread = thread
        self._compile_on_success = on_success
        thread.start()

    @pyqtSlot(int, str)
    def _on_compile_finished(self, rc: int, output_path: str):
        on_success = self._compile_on_success
        self._compile_thread = None
        self._compile_on_success = None
        self._toolbar.set_verify_busy(False)
        if rc == 0:
            if on_success:
                on_success(output_path)
        else:
            self._bottom.log("Compilação falhou — veja a aba Erros.", "err")

    def _verify_c(self):
        import sys as _sys
        src = self._full_path(self._active)
        board_id = self._get_project_board_id()   # placa do projeto, não USB conectada

        if board_id == "pic18f4550":
            self._verify_xc8()
            return

        # Boards que exigem toolchain proprietária — avisa mas tenta gcc mesmo assim
        if board_id in ("esp32", "esp32s3", "esp32c3"):
            self._bottom.log(
                "ESP32: compilação completa requer ESP-IDF (xtensa-esp32-elf-gcc).", "warn"
            )
            self._bottom.log(
                "Tentando verificação de sintaxe com gcc local...", "muted"
            )

        gcc_path = shutil.which("gcc")
        if gcc_path is None:
            self._bottom.log(
                "gcc não encontrado. "
                "Instale MinGW/MSYS2 (Windows) ou build-essential (Linux) "
                "e certifique-se de que o executável está no PATH.",
                "err",
            )
            return

        out = src.parent / (src.stem + (".exe" if _sys.platform == "win32" else ".out"))
        cmd = [gcc_path, str(src), "-o", str(out), "-Wall"]
        self._bottom.log(f"$ gcc {self._active} -o {out.name} -Wall", "info")
        self._start_compile(
            cmd, "gcc", cwd=str(src.parent), timeout=30,
            on_success=lambda _p: self._bottom.log(
                "Compilação concluída sem erros.", "ok"
            ),
        )

    def _verify_xc8(self):
        """Compila o arquivo .c ativo com XC8 para o PIC selecionado."""
        import sys as _sys

        # Deriva o dispositivo alvo do board_id do PROJETO, não da placa USB conectada.
        _bid = self._get_project_board_id().upper()
        mcu = _bid[3:] if _bid.startswith("PIC") else _bid

        xc8 = shutil.which("xc8-cc") or shutil.which("xc8")

        if xc8 is None and _sys.platform == "win32":
            for base in [
                r"C:\Program Files\Microchip\xc8",
                r"C:\Program Files (x86)\Microchip\xc8",
            ]:
                bp = Path(base)
                if bp.exists():
                    for v in sorted(
                        (v for v in bp.iterdir() if v.is_dir()),
                        key=lambda v: v.name, reverse=True,
                    ):
                        cand = v / "bin" / "xc8-cc.exe"
                        if cand.exists():
                            xc8 = str(cand)
                            break
                if xc8:
                    break

        if xc8 is None:
            self._bottom.log(
                "XC8 não encontrado. Instale o MPLAB XC8 Compiler (gratuito):\n"
                "  microchip.com/en-us/tools-resources/develop/mplab-xc-compilers\n"
                r"  Caminho padrão: C:\Program Files\Microchip\xc8\vX.XX\bin\xc8-cc.exe",
                "err"
            )
            self._bottom.log(
                "Ou use Ferramentas → Gerenciador de Placas → XC8 Compiler para verificar.",
                "muted"
            )
            return

        src     = self._full_path(self._active)
        out_hex = self._xc8_hex_path(src)   # .hex ao lado do .c (mesma pasta)

        # XC8 v2+/v3+ (LLVM) — controle de memória via flags, sem .lkr:
        #
        #   USB-uC MSD  → -mcodeoffset=0x2000: bootloader no INÍCIO (0x0000-0x1FFF),
        #     app começa em word 0x2000 = byte 0x4000.
        #   Todos os outros casos (HID detectado OU sem device) → -mrom=default,-BOOTSTART-7fff:
        #     exclui BOOTSTART-0x7FFF do mapa; app usa 0x0000-(BOOTSTART-1).
        #     BOOTSTART preferencial: lido do dispositivo via protocolo HID (Tarefa 80).
        #     Fallback: 0x62C0 (confirmado via analyze_hex em USB HID Bootloader_8Mhz.hex, T79).
        #     NOTA: --ROM= (legada v1.xx) gera warning (2044) no v2+/v3+. Usar -mrom=.
        # Bibliotecas: -I bibliotecas/pic18_xc8/<lib> e os .c dos #include "x.h" usados
        from core.xc8_sources import pic18_library_dirs, collect_sources
        _lib_dirs = pic18_library_dirs()
        _inc_flags = [f"-I{d}" for d in _lib_dirs]
        _sources = collect_sources(src, _lib_dirs)
        if len(_sources) > 1:
            self._bottom.log(
                "  Bibliotecas: " + ", ".join(s.name for s in _sources[1:]), "muted"
            )
        _src_args = [str(s) for s in _sources]

        if self._pic_boot_drive:
            cmd = [xc8, f"-mcpu={mcu}", "-mcodeoffset=0x2000", *_inc_flags, *_src_args, "-o", str(out_hex)]
            offset_info = " -mcodeoffset=0x2000"
        else:
            # A aplicação também não pode usar BootStart-4..BootStart-1: é o slot
            # onde a gravação coloca o salto para a aplicação. Com BootStart=0x6300
            # e -mrom=...,-6300-7fff o XC8 punha o goto de start em 0x62FC e a
            # gravação o sobrescrevia (aplicação presa em loop em 0x62FC).
            from core.pic18_hid_flash import safe_rom_exclusion_start
            _bs = self._pic_hid_bootstart if self._pic_hid_bootstart else 0x6300
            _bs_aligned = safe_rom_exclusion_start(_bs, 64)
            _mrom_flag = f"-mrom=default,-{_bs_aligned:04x}-7fff"
            cmd = [xc8, f"-mcpu={mcu}", _mrom_flag, *_inc_flags, *_src_args, "-o", str(out_hex)]
            offset_info = f" {_mrom_flag}"

        # Comando completo (todos os argumentos, para diagnóstico)
        self._bottom.log(
            f"$ {' '.join(cmd)}",
            "info"
        )

        # Otimização #7: intermediários (.p1, .o, .elf, ...) em build/ separado do fonte
        build_dir = src.parent / "build"
        build_dir.mkdir(exist_ok=True)

        # Otimização #2: compilação não-bloqueante em QThread (UI nunca trava)
        self._start_compile(
            cmd, "XC8", cwd=str(build_dir), output_path=str(out_hex),
            timeout=120, on_success=self._on_xc8_compile_ok,
            # "(520) function never called" das bibliotecas: funções não usadas
            hide_line=lambda l: "(520)" in l and "bibliotecas" in l,
        )

    def _on_xc8_compile_ok(self, hex_path_str: str):
        """Chamado quando o XC8 termina com sucesso."""
        out_hex = Path(hex_path_str)
        self._bottom.log(f"Compilação OK — {out_hex.name} gerado.", "ok")
        self._bottom.log(f"  Hex: {out_hex}", "muted")
        if self._pic_hid_detected:
            self._bottom.log(
                "Bootloader HID detectado. Use Ctrl+E para gravar via HID.", "info"
            )
        elif self._pic_boot_drive:
            self._bottom.log(
                f"Drive bootloader detectado: {self._pic_boot_drive}. "
                "Use Ctrl+E para gravar.", "info"
            )
        else:
            self._bottom.log(
                "Para gravar: conecte o PIC em modo bootloader e use Ctrl+E.", "muted"
            )

    def _fix_ino_sketch_structure(self, src: Path) -> Path | None:
        """
        Garante que src.parent.name == src.stem (exigência do arduino-cli).
        Cria subpasta e move o arquivo se necessário.
        Retorna o novo caminho do .ino, ou None se o usuário cancelou.
        """
        if src.parent.name == src.stem:
            return src   # estrutura já correta

        msg = QMessageBox(self)
        msg.setWindowTitle("Estrutura de sketch incorreta")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText(
            f"O arduino-cli exige que o sketch esteja numa pasta com o mesmo nome do arquivo.\n\n"
            f"Arquivo atual:  {src.name}\n"
            f"Pasta atual:    {src.parent.name}\n\n"
            f"A IDE pode corrigir automaticamente criando:\n"
            f"  {src.parent / src.stem / src.name}\n\n"
            "Deseja corrigir agora?"
        )
        msg.setWindowModality(Qt.WindowModality.WindowModal)
        btn_yes = msg.addButton("Corrigir automaticamente", QMessageBox.ButtonRole.AcceptRole)
        msg.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        msg.exec()
        if msg.clickedButton() is not btn_yes:
            return None

        new_sketch_dir = src.parent / src.stem
        new_sketch_dir.mkdir(parents=True, exist_ok=True)
        new_src = new_sketch_dir / src.name

        self._flush_editor_to_file(self._active)
        entry = self._files.get(self._active)
        content = entry.plain_text() if entry else src.read_text(encoding="utf-8", errors="replace")
        new_src.write_text(content, encoding="utf-8")

        if src.exists() and src.resolve() != new_src.resolve():
            try:
                src.unlink()
            except Exception:
                pass

        self._project_dir = new_sketch_dir
        self._settings.setValue("project_dir", str(new_sketch_dir))
        self._bottom.log(
            f"Estrutura corrigida: {src.parent.name}/{src.stem}/{src.name}", "ok"
        )
        return new_src

    def _verify_ino(self):
        cli_path = shutil.which("arduino-cli")
        if cli_path is None:
            saved = QSettings("WolfPi0IDE", "IDE").value("tools/arduino_cli_path", "")
            if saved and Path(saved).exists():
                cli_path = saved
        if cli_path is None:
            self._bottom.log(
                "Arduino CLI não está instalado. "
                "Abra Ferramentas → Gerenciador de Placas e instale "
                "\"Arduino CLI\" antes de compilar projetos .ino.",
                "err",
            )
            return

        src = self._full_path(self._active)
        src = self._fix_ino_sketch_structure(src)
        if src is None:
            return   # usuário cancelou a correção de estrutura

        board_id = self._get_project_board_id()   # placa do projeto, não USB conectada

        from core.uploader import ArduinoCliUploader
        fqbn = ArduinoCliUploader.FQBN_MAP.get(board_id, "arduino:avr:uno")

        self._bottom.log(
            f"$ arduino-cli compile --fqbn {fqbn} {src.parent.name}", "info"
        )
        self._bottom.log(
            "Compilando... (a primeira compilação de um core pode levar minutos)",
            "muted",
        )
        # Timeout generoso: o primeiro build de ESP32/R4 compila o core inteiro
        self._start_compile(
            [cli_path, "compile", "--fqbn", fqbn, str(src.parent)],
            "arduino-cli", timeout=600,
            on_success=lambda _p: self._bottom.log("Compilação Arduino OK.", "ok"),
        )

    # ── FPGA Tang Nano 9K ─────────────────────────────────────────────────────
    def _ferramentas_fpga(self) -> dict | None:
        from core import fpga_gowin
        ferramentas = fpga_gowin.achar_ferramentas()
        faltam = fpga_gowin.faltando(ferramentas)
        if faltam:
            for linha in fpga_gowin.MSG_INSTALAR.format(faltam=", ".join(faltam)).splitlines():
                self._bottom.log(linha, "err")
            return None
        return ferramentas

    def _verify_fpga(self, depois=None):
        """yosys → nextpnr-himbaechel → gowin_pack, um passo por CompilerThread."""
        from core import fpga_gowin
        ferramentas = self._ferramentas_fpga()
        if ferramentas is None:
            return
        src = self._full_path(self._active)
        cst = fpga_gowin.achar_cst(src)
        if cst is None:
            self._bottom.log(
                f"Falta o arquivo de pinos: crie {src.stem}.cst na pasta do projeto "
                "(IO_LOC \"porta\" pino;).", "err")
            return
        (src.parent / "build").mkdir(exist_ok=True)
        topo = fpga_gowin.modulo_topo(src.read_text(encoding="utf-8", errors="replace"))
        passos = fpga_gowin.comandos_sintese(src, cst, ferramentas, topo)
        nomes = ("yosys", "nextpnr", "gowin_pack")
        fs = src.with_suffix(".fs")

        def rodar(i, _saida=""):
            if i == len(passos):
                self._bottom.log(f"Bitstream pronto: {fs.name}", "ok")
                if depois:
                    depois(fs)
                return
            self._bottom.log(f"$ {nomes[i]}  ({i + 1}/{len(passos)})", "info")
            self._start_compile(passos[i], nomes[i], cwd=str(src.parent), timeout=600,
                                on_success=lambda p, i=i: rodar(i + 1, p),
                                hide_line=lambda l: l.startswith("Info:"))   # nextpnr fala tudo no stderr

        self._bottom.log(f"Sintetizando {src.name} (topo: {topo}) para a {fpga_gowin.DEVICE}...", "info")
        rodar(0)

    def _cmd_fpga_upload(self):
        """Ctrl+E: sintetiza e grava com openFPGALoader (SRAM ou flash, pelo menu Debug)."""
        if self._compile_thread is not None:
            self._bottom.log("Compilação já em andamento — aguarde terminar.", "muted")
            return
        if self._lang_for(self._active) != "verilog":
            self._bottom.log("Abra o arquivo .v do projeto para gravar a Tang Nano 9K.", "warn")
            return
        self._save_active()
        from core import fpga_gowin
        flash = self._settings.value("fpga/flash", False, type=bool)

        def gravar(fs):
            ferramentas = self._ferramentas_fpga()
            if ferramentas is None:
                return
            destino = "flash (permanente)" if flash else "SRAM (some ao desligar)"
            self._bottom.log(f"Gravando {fs.name} na Tang Nano 9K — {destino}...", "info")
            self._start_compile(
                fpga_gowin.comando_gravar(fs, ferramentas, flash), "openFPGALoader",
                cwd=str(fs.parent), timeout=180,
                on_success=lambda _p: self._bottom.log("Tang Nano 9K gravada.", "ok"),
            )

        self._verify_fpga(depois=gravar)

    def _verify_python(self):
        import sys as _sys
        src = self._full_path(self._active)
        py  = _sys.executable
        self._bottom.log(f"$ py_compile {self._active}", "info")
        self._start_compile(
            [py, "-m", "py_compile", str(src)], "py_compile", timeout=15,
            on_success=lambda _p: self._bottom.log("Sintaxe OK — sem erros.", "ok"),
        )

    # ── Execução real do script ───────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_run_script(self):
        """Executa ou faz upload do arquivo ativo conforme linguagem/placa."""
        if not self._active:
            return

        board_id = self._get_project_board_id()   # placa do projeto, não USB conectada

        # PIC18F4550 — Ctrl+E grava via HID (mikroElektronika) ou MSD (USB-uC)
        if board_id == "pic18f4550":
            if self._pic_hid_detected or self._hid_session:
                self._cmd_pic_hid_upload()
            elif self._pic_boot_drive:
                # USB-uC (drive MSD) ainda conectado — usa caminho legado
                self._cmd_pic_msd_upload()
            else:
                # Nenhum bootloader ativo — prepara upload pendente e aguarda
                self._cmd_pic_hid_upload()
            return

        # Tang Nano 9K — sintetiza e grava pelo USB-JTAG da placa (sem porta serial)
        if board_id == "tang_nano_9k" or self._lang_for(self._active) == "verilog":
            self._cmd_fpga_upload()
            return

        lang = self._lang_for(self._active)

        # ── Script Python: executa via ScriptRunner ──────────────────────────
        if lang == "python":
            if self._runner and self._runner.running:
                self._bottom.log("Script já em execução. Parando...", "warn")
                self._runner.stop()
                return

            # Boards MicroPython: rodar na placa via mpremote, não localmente.
            # Pico e Pico 2 são sempre MicroPython; ESP32/S3/C3 também quando
            # o arquivo é .py (em vez de .ino/.c que vai pelo Arduino CLI).
            _MICROPYTHON_BOARDS = {"rpi_pico", "rpi_pico2", "esp32", "esp32s3", "esp32c3"}
            if board_id in _MICROPYTHON_BOARDS:
                self._save_active()
                port = self._active_board_port or self._settings.value("serial/port", "")
                if not port:
                    self._bottom.log(
                        "Porta serial não configurada. Abra Configurações (Ctrl+,).", "warn"
                    )
                    return
                src = self._full_path(self._active)
                self._release_serial_port(port)
                from core.uploader import MpremoteRunner
                runner = MpremoteRunner(
                    src, port,
                    on_output=lambda l, lv: self._bridge.output_ready.emit(l, lv),
                    on_finish=lambda rc:    self._bridge.finished.emit(rc),
                )
                self._bottom.log(
                    f"Executando {self._active} na "
                    f"{self._statusbar.current_board['label']} em {port}...",
                    "info",
                )
                self._bottom._switch(0)
                self._toolbar.set_verify_busy(True)
                runner.upload()
                return

            self._save_active()

            import sys as _sys
            src = self._full_path(self._active)
            use_sudo = self._settings.value("project/use_sudo", True)
            if isinstance(use_sudo, str):
                use_sudo = use_sudo == "true"

            if _sys.platform == "win32":
                self._bottom.log(f'$ python "{self._active}"', "prompt")
            elif use_sudo:
                self._bottom.log(f"$ sudo {_sys.executable} {self._active}", "prompt")
            else:
                self._bottom.log(f"$ {_sys.executable} {self._active}", "prompt")

            self._bottom._switch(0)
            self._runner = ScriptRunner(
                script_path=src,
                on_output=lambda line, lvl: self._bridge.output_ready.emit(line, lvl),
                on_finish=lambda rc:        self._bridge.finished.emit(rc),
                use_sudo=use_sudo,
            )
            self._runner.start()
            self._toolbar.set_verify_busy(True)
            return

        # ── Arduino/MicroPython: upload via uploader correto ─────────────────
        if lang == "c" or self._active.endswith(".ino"):
            self._save_active()

            # Prioridade 1: porta detectada automaticamente agora
            # Prioridade 2 (fallback): porta salva manualmente em Settings
            port = self._active_board_port or self._settings.value("serial/port", "")
            src  = self._full_path(self._active)

            from core.uploader import get_uploader
            uploader = get_uploader(
                board_id, src, port,
                on_output=lambda l, lv: self._bridge.output_ready.emit(l, lv),
                on_finish=lambda rc:    self._bridge.finished.emit(rc),
            )
            if uploader is None:
                self._bottom.log(
                    f"Upload não implementado para {self._statusbar.current_board['label']}. "
                    "Use Gravar/Executar com a placa correta selecionada.",
                    "warn",
                )
                return
            if not port:
                self._bottom.log(
                    "Porta serial não configurada. Abra Configurações (Ctrl+,).", "warn"
                )
                return

            self._release_serial_port(port)
            self._bottom.log(
                f"Enviando {self._active} → {self._statusbar.current_board['label']} em {port}...",
                "info",
            )
            self._bottom._switch(0)
            self._toolbar.set_verify_busy(True)
            uploader.upload()
            return

        self._bottom.log(f"Tipo de arquivo não suportado para execução: {self._active}", "warn")

    @pyqtSlot()
    def _cmd_pic_msd_upload(self):
        """Grava firmware .hex no PIC18F4550 via drive MSD do bootloader USB-uC."""
        if not self._active:
            return

        self._save_active()

        # Determina o .hex: arquivo ativo ou gerado pela última compilação XC8
        if self._active.lower().endswith(".hex"):
            hex_path = self._full_path(self._active)
        else:
            src = self._full_path(self._active)
            hex_path = self._xc8_hex_path(src)   # mesmo cálculo usado em _verify_xc8
            if not hex_path.exists():
                self._bottom.log(
                    f"Arquivo .hex não encontrado ({hex_path.name}).\n"
                    "  Compile primeiro com Ctrl+R para gerar o .hex.\n"
                    "  Ou abra o .hex gerado pelo MPLAB X e use "
                    "Ferramentas → Gravar HEX no PIC18F4550.",
                    "warn"
                )
                return

        drive = self._pic_boot_drive
        if not drive:
            self._bottom.log(
                "Drive USB-uC não detectado.\n"
                "  Certifique-se de que o PIC está com o bootloader USB-uC gravado\n"
                "  e conectado em modo bootloader (botão de boot ao ligar o USB).",
                "warn"
            )
            return

        from core.uploader import PicMsdUploader
        uploader = PicMsdUploader(
            hex_path, drive,
            on_output=lambda l, lv: self._bridge.output_ready.emit(l, lv),
            on_finish=lambda rc: self._bridge.finished.emit(rc),
        )
        self._toolbar.set_verify_busy(True)
        self._bottom.log(
            f"Gravando {hex_path.name} → {drive} (USB-uC bootloader)...", "info"
        )
        self._bottom._switch(0)
        uploader.upload()

    @pyqtSlot()
    def _cmd_pic_hid_upload(self):
        """Grava .hex no PIC18F4550 via bootloader HID mikroElektronika."""
        if not self._active:
            return

        self._save_active()

        if self._active.lower().endswith(".hex"):
            hex_path = self._full_path(self._active)
        else:
            src = self._full_path(self._active)
            hex_path = self._xc8_hex_path(src)
            if not hex_path.exists():
                self._bottom.log(
                    f"Arquivo .hex não encontrado ({hex_path.name}).\n"
                    "  Compile primeiro com Ctrl+R para gerar o .hex.",
                    "warn"
                )
                return

        self._do_pic_hid_upload(hex_path)

    def _start_pic_hid_active_scan(self):
        """Inicia varredura ativa (15 tentativas × 500ms) em background thread."""
        scanner = PicHidActiveScanner(max_attempts=15, interval_ms=500, parent=self)
        scanner.progress.connect(
            lambda i, n: self._bottom.log(
                f"  Aguardando PIC em modo bootloader... ({i}/{n})", "muted"
            )
        )
        scanner.found_ids.connect(
            lambda vid, pid: self._on_pic_hid_scan_found_ids(vid, pid, scanner)
        )
        scanner.timed_out.connect(lambda: self._on_pic_hid_scan_timeout(scanner))
        scanner.start()

    def _on_pic_hid_scan_found_ids(self, vid: int, pid: int, scanner):
        """Scanner ativo encontrou o device — conecta (o upload pendente segue ao conectar)."""
        scanner.deleteLater()
        if self._hid_session_active() or self._pending_hid_upload is None:
            return  # detector passivo adiantou-se
        self._create_hid_session(vid, pid)

    def _on_pic_hid_scan_timeout(self, scanner):
        """Chamado quando o scanner ativo esgota as tentativas sem detectar."""
        scanner.deleteLater()
        if self._pending_hid_upload is None or self._hid_session_active():
            return  # a conexão já aconteceu pelo detector passivo
        self._pending_hid_upload = None
        self._bottom.log(
            "PIC18F4550 não detectado após 7.5s de tentativas.\n"
            "  1. Resete o PIC (ou reconecte o USB) para entrar no bootloader\n"
            "  2. A IDE conecta sozinha e mostra 'Conectado' na barra de status\n"
            "  3. Aperte Ctrl+E\n"
            "  (Se o PIC nunca aparece, o bootloader precisa ser regravado via ICSP)",
            "warn"
        )

    @staticmethod
    def _mikrobootloader_running() -> bool:
        """True se o mikroBootloader.exe está aberto (Windows)."""
        if sys.platform != "win32":
            return False
        try:
            out = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                timeout=5, creationflags=subprocess.CREATE_NO_WINDOW,
            ).stdout.lower()
        except Exception:
            return False
        return "mikrobootloader" in out

    def _do_pic_hid_upload(self, hex_path: Path):
        """Grava pela sessão segurada; sem sessão, aguarda o PIC entrar no bootloader."""
        self._bottom._switch(0)
        self._hid_auto_hold = True
        if self._hid_session_active():
            if self._hid_session.busy:
                self._bottom.log("Já existe uma gravação HID em andamento.", "warn")
            elif not self._hid_session.held:
                self._pending_hid_upload = hex_path   # conectando — segue ao conectar
            else:
                self._send_hid_upload(hex_path)
            return
        if self._pending_hid_upload is not None:
            self._bottom.log("Aguardando o PIC para uma gravação já pedida.", "warn")
            return
        if self._mikrobootloader_running():
            self._bottom.log(
                "mikroBootloader.exe está aberto — feche-o antes de gravar pela IDE.\n"
                "  Dois programas falando com o bootloader ao mesmo tempo misturam\n"
                "  pacotes e gravam dados errados na flash.",
                "err",
            )
            return

        self._pending_hid_upload = hex_path
        vid, pid = self._pic_hid_detector.detected_ids
        if vid:
            self._create_hid_session(vid, pid)
            return
        from core.board_detector import MIKROE_HID_IDS as _HIDS
        _ids_str = ", ".join(f"0x{v:04X}:0x{p:04X}" for v, p in _HIDS)
        self._bottom.log(
            "Aguardando PIC em modo bootloader... (resete o PIC agora)\n"
            f"  IDs testados: {_ids_str}",
            "info",
        )
        self._start_pic_hid_active_scan()

    @pyqtSlot(int, int)
    def _on_hid_upload_progress(self, done: int, total: int):
        # StatusBar é um QWidget próprio (sem showMessage). A chamada antiga a
        # showMessage levantava AttributeError aqui, e o PyQt6 derrubava a IDE
        # no instante em que a gravação começava — com a flash já apagada.
        if total > 0:
            pct = int(done * 100 / total)
            self._statusbar.set_save_status(f"Gravando HID {pct}% ({done}/{total})")

    @pyqtSlot(int)
    def _on_hid_boot_start(self, boot_start: int):
        """Armazena o BOOTSTART lido do dispositivo para uso na próxima compilação."""
        if boot_start > 0:
            self._pic_hid_bootstart = boot_start
            self._settings.setValue("pic/hid_bootstart", boot_start)
            self._bottom.log(
                f"  BOOTSTART real: 0x{boot_start:04X} — será usado na próxima compilação (Ctrl+R).",
                "muted"
            )

    @pyqtSlot(int)
    def _on_hid_upload_finished(self, rc: int):
        self._toolbar.set_verify_busy(False)
        self._statusbar.set_save_status("Gravado" if rc == 0 else "Falha na gravação")
        if rc != 0:
            self._bottom.log("Gravação HID falhou.", "err")

    @pyqtSlot()
    def _cmd_pic_hid_reboot(self):
        """Libera o PIC do bootloader (REBOOT) para executar o programa gravado."""
        if not self._hid_session_active():
            self._bottom.log("PIC18F4550 não está conectado no bootloader.", "muted")
        elif self._hid_session.busy:
            self._bottom.log("Gravação em andamento — o PIC reinicia ao terminar.", "warn")
        else:
            self._hid_session.request_reboot()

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
        self._bottom.log("Upload: use o botão Gravar/Executar (Ctrl+E) para o script ativo.", "muted")

    # ── Utilitários GPIO ──────────────────────────────────────────────────────
    def _run_pip(self, package: str):
        """Instala pacote na venv de ferramentas da IDE."""
        from core.tools_paths import ensure_venv, VENV_PIP
        self._bottom.log(f"$ pip install {package}", "info")
        if not ensure_venv():
            self._bottom.log(
                "Erro: nao foi possivel criar o ambiente de ferramentas da IDE.", "err"
            )
            return
        # pip pode levar minutos — roda em thread para não congelar a janela
        from core.xc8_compiler import CompilerThread
        thread = CompilerThread(
            [str(VENV_PIP), "install"] + package.split(), None,
            output_path=package, tool="pip", timeout=300, parent=self,
        )
        thread.log_line.connect(self._on_runner_output)
        thread.finished_compile.connect(self._on_pip_finished)
        thread.finished.connect(thread.deleteLater)
        thread.start()

    @pyqtSlot(int, str)
    def _on_pip_finished(self, rc: int, package: str):
        if rc == 0:
            self._bottom.log(f"{package} instalado com sucesso.", "ok")
        else:
            self._bottom.log("Instalação via pip falhou.", "err")

    def _release_serial_port(self, port: str):
        """Fecha o monitor serial se ele estiver usando a porta do upload."""
        if port and self._bottom.serial_connected_port() == port:
            self._bottom.stop_serial()
            self._bottom.log(
                f"Monitor serial desconectado para liberar {port} para o upload.",
                "muted",
            )

    # ── PIC18F4550 ────────────────────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_pic_upload_hex(self):
        """Seleciona .hex e grava no PIC18F4550 (HID preferido, MSD USB-uC como fallback)."""
        if self._active and self._active.lower().endswith(".hex"):
            hex_path = self._full_path(self._active)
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

        self._toolbar.set_verify_busy(True)

        if not self._pic_boot_drive:
            # Bootloader HID mikroElektronika (padrão) — conecta ou aguarda reset
            self._toolbar.set_verify_busy(False)  # a sessão seta ao iniciar
            self._do_pic_hid_upload(hex_path)
            return
        elif self._pic_boot_drive:
            # Bootloader USB-uC — drive MSD
            from core.uploader import PicMsdUploader
            uploader = PicMsdUploader(
                hex_path, self._pic_boot_drive,
                on_output=lambda l, lv: self._bridge.output_ready.emit(l, lv),
                on_finish=lambda rc: self._bridge.finished.emit(rc),
            )
            self._bottom.log(
                f"Gravando {hex_path.name} → {self._pic_boot_drive} (USB-uC)...", "info"
            )
        else:
            self._toolbar.set_verify_busy(False)
            self._bottom.log(
                "Nenhum bootloader PIC18F4550 detectado.\n"
                "  Conecte o PIC com o botão de boot pressionado ao ligar o USB.\n"
                "  (Bootloader HID mikroElektronika: VID=0x1234, PID=0x0001)",
                "warn"
            )
            return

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

    # ── Bibliotecas por plataforma ────────────────────────────────────────────
    def _plataforma_atual(self):
        from core.libraries import plataforma_para
        board = self._statusbar.current_board
        return plataforma_para(board.get("id", ""), self._statusbar.current_language)

    @pyqtSlot()
    def _cmd_library_manager(self, aba: int = 0):
        from ui.library_manager import LibraryManagerDialog
        plataforma = self._plataforma_atual()
        porta = self._active_board_port or self._settings.value("serial/port", "")
        dlg = LibraryManagerDialog(
            plataforma, porta=porta, liberar_porta=self._release_serial_port,
            aba_inicial=aba, parent=self,
        )
        dlg.adicionar_ao_codigo.connect(self._inserir_biblioteca)
        dlg.exec()
        if plataforma is not None and dlg._instaladas:
            self._libs_cache[plataforma.id] = list(dlg._instaladas)

    def _bibliotecas_instaladas(self, plataforma) -> list:
        """Instaladas da plataforma. PIC/Arduino leem na hora; MicroPython usa o cache
        (ler a placa é lento e ocupa a porta serial)."""
        from core.libraries import backend_para, ErroBiblioteca
        if plataforma.id in ("pic18_xc8", "arduino"):
            try:
                libs = backend_para(plataforma).listar(lambda _m: None)
                self._libs_cache[plataforma.id] = libs
                return libs
            except (ErroBiblioteca, OSError, ValueError, subprocess.SubprocessError):
                pass
        return self._libs_cache.get(plataforma.id, [])

    def _popular_menu_adicionar_biblioteca(self):
        menu = self._menubar._menus["add_lib"]
        menu.clear()
        plataforma = self._plataforma_atual()
        if plataforma is None:
            menu.addAction("Sem bibliotecas para a placa/linguagem atual").setEnabled(False)
        else:
            menu.addAction(plataforma.titulo).setEnabled(False)
            menu.addSeparator()
            libs = [b for b in self._bibliotecas_instaladas(plataforma) if b.incluir]
            for b in libs:
                versao = f"  ({b.instalada})" if b.instalada not in ("", "—", "instalada") else ""
                acao = menu.addAction(f"{b.nome}{versao}")
                acao.setToolTip(b.incluir)
                acao.triggered.connect(lambda _c=False, linha=b.incluir: self._inserir_biblioteca(linha))
            if not libs:
                texto = ("Abra o Gerenciador com a placa conectada para listar"
                         if plataforma.id == "micropython" else "Nenhuma biblioteca instalada")
                menu.addAction(texto).setEnabled(False)
        menu.addSeparator()
        menu.addAction("Gerenciar bibliotecas...").triggered.connect(
            lambda: self._cmd_library_manager(0))
        menu.addAction("Instalar manualmente (.zip / pasta)...").triggered.connect(
            lambda: self._cmd_library_manager(2))

    @pyqtSlot(str)
    def _inserir_biblioteca(self, linha: str):
        """Adiciona o #include / import no topo do arquivo ativo (com Ctrl+Z)."""
        from PyQt6.QtGui import QTextCursor
        linha = linha.strip()
        if not linha:
            return
        if not self._active or self._editor.isReadOnly():
            self._bottom.log("Abra um arquivo de código para adicionar a biblioteca.", "warn")
            return
        python = linha.startswith(("import ", "from "))
        lang = self._lang_for(self._active)
        if python != (lang == "python"):
            self._bottom.log(
                f"'{linha}' não combina com {self._active} — abra um arquivo "
                f"{'Python' if python else 'C/Arduino'}.", "warn")
            return
        linhas = self._editor.toPlainText().split("\n")
        if any(l.strip() == linha for l in linhas):
            self._bottom.log(f"Já incluída: {linha}", "muted")
            return

        # Depois do último #include/import; sem nenhum, depois do comentário inicial
        prefixos = ("import ", "from ") if python else ("#include",)
        indice = 0
        for i, l in enumerate(linhas):
            if l.strip().startswith(prefixos):
                indice = i + 1
        if indice == 0:
            em_bloco = False
            for i, l in enumerate(linhas):
                t = l.strip()
                if em_bloco:
                    em_bloco = "*/" not in t
                    indice = i + 1
                elif not python and t.startswith("/*"):
                    em_bloco = "*/" not in t[2:]
                    indice = i + 1
                elif not t or t.startswith("#" if python else "//"):
                    indice = i + 1
                else:
                    break
            while indice > 0 and not linhas[indice - 1].strip():
                indice -= 1          # não cola depois das linhas em branco
            texto = ("\n" if indice > 0 else "") + linha + "\n"
        else:
            texto = linha + "\n"

        doc = self._editor.document()
        cur = QTextCursor(doc)
        if indice >= doc.blockCount():
            cur.movePosition(QTextCursor.MoveOperation.End)
            texto = "\n" + texto.rstrip("\n")
        else:
            cur.setPosition(doc.findBlockByNumber(indice).position())
        cur.insertText(texto)
        self._bottom.log(f"Biblioteca adicionada: {linha}", "ok")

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
        elif formatted == code:
            self._bottom.log("Código já está formatado.", "muted")
        else:
            # Substitui via cursor (e não setPlainText) para manter Ctrl+Z
            # e marcar o arquivo como modificado
            from PyQt6.QtGui import QTextCursor
            pos = self._editor.textCursor().position()
            cur = self._editor.textCursor()
            cur.select(QTextCursor.SelectionType.Document)
            cur.insertText(formatted)
            cur.setPosition(min(pos, len(formatted)))
            self._editor.setTextCursor(cur)
            self._bottom.log("Código formatado com sucesso.", "ok")

    # ── Debugger pdb (Tarefa 5) ───────────────────────────────────────────────
    @pyqtSlot()
    def _cmd_debug(self):
        if not self._active or not self._active.endswith(".py"):
            self._bottom.log("Depuração disponível apenas para arquivos .py.", "muted")
            return
        self._save_active()
        src = str(self._full_path(self._active))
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
        self._file_paths[name] = p   # rastreia caminho absoluto (atualiza se reaberto)
        if name not in self._open_tabs:
            self._open_tabs.append(name)
            self._tabbar.add_tab(name)
        self._push_recent(str(p))

        # Otimização #6: lê alphaide.json do projeto para aplicar placa e atualizar project_dir
        _meta_path = p.parent / "alphaide.json"
        if _meta_path.exists():
            try:
                _meta = json.loads(_meta_path.read_text(encoding="utf-8"))
                _board_id = _meta.get("placa", "")
                if _board_id:
                    self._project_dir = p.parent
                    self._statusbar.set_board(_board_id)
            except Exception:
                pass

        self._open_file(name)

    # ── Settings Dialog (Tarefa 10) ───────────────────────────────────────────
    @pyqtSlot()
    def _cmd_settings(self):
        from ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self)
        if dlg.exec():
            self._bottom.log("Configurações atualizadas.", "ok")
            from core.paths import projects_root
            new_dir = self._settings.value(
                "project_dir", str(projects_root())
            )
            self._project_dir = Path(new_dir)
            self._project_dir.mkdir(parents=True, exist_ok=True)
            self._sidebar._sketchbook.set_project_dir(self._project_dir)
            self._sidebar._sketchbook.refresh()

    def _cmd_git_versions(self):
        from core.paths import IDE_ROOT
        from ui.git_dialog import GitDialog
        dialog = GitDialog(IDE_ROOT, self)
        dialog.exec()
        dialog.hide()
        dialog.deleteLater()

    def _toggle_ai_chat(self):
        visible = self._ai_panel.isHidden()
        self._ai_panel.setVisible(visible)
        self._toolbar._btn_ai.setChecked(visible)
        if visible:
            width = self._main_splitter.width()
            sidebar_width = self._sidebar.width()
            self._main_splitter.setSizes([sidebar_width, max(260, width - sidebar_width - 380), 380])
            self._ai.check_connection()
            self._ai_panel._input.setFocus()
        else:
            self._editor.setFocus()

    # ── Fechar janela ─────────────────────────────────────────────────────────
    def closeEvent(self, event):
        # Salva sessão
        if self._active:
            path = self._full_path(self._active)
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

        # Fechar durante ERASE/WRITE deixaria a flash pela metade
        if self._hid_session_active() and self._hid_session.busy:
            msg = QMessageBox(self)
            msg.setWindowTitle("Gravação em andamento")
            msg.setText("O PIC está sendo gravado. Aguarde terminar antes de fechar a IDE.")
            msg.setWindowModality(Qt.WindowModality.WindowModal)
            msg.exec()
            event.ignore()
            return
        # Libera o PIC do bootloader antes de sair
        if self._hid_session_active():
            self._hid_session.request_reboot()
            self._hid_session.wait(3000)

        self._ai.shutdown()
        event.accept()
