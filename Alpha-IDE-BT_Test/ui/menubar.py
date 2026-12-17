"""
ui/menubar.py — Barra de menu superior preta.
Usa QMenuBar nativo estilizado para se parecer com o HTML.
"""

from PyQt6.QtWidgets import QMenuBar, QMenu
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtCore import pyqtSignal, Qt

from core.theme import BG_WINDOWBAR, BORDER, TEXT_DIM, ACCENT


MENUBAR_QSS = f"""
QMenuBar {{
    background: {BG_WINDOWBAR};
    color: #bbbbbb;
    border-bottom: 1px solid {BORDER};
    font-size: 12px;
    spacing: 0;
    padding: 0;
}}
QMenuBar::item {{
    padding: 6px 11px;
    background: transparent;
}}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background: #232323;
    color: #ffffff;
}}
QMenu {{
    background: #1e1e1e;
    border: 1px solid #3a3a3a;
    border-radius: 4px;
    padding: 4px 0;
    font-size: 12px;
    color: #cccccc;
}}
QMenu::item {{
    padding: 5px 36px 5px 16px;
}}
QMenu::item:selected {{
    background: #2a2a2a;
    color: #ffffff;
}}
QMenu::separator {{
    height: 1px;
    background: #2a2a2a;
    margin: 3px 0;
}}
QMenu::item:disabled {{
    color: #555555;
}}
"""


def build_menubar(parent) -> QMenuBar:
    """Constrói e retorna o QMenuBar estilizado."""
    mb = QMenuBar(parent)
    mb.setStyleSheet(MENUBAR_QSS)
    mb.setFixedHeight(30)

    # ── Arquivo ───────────────────────────────────────────────────────────────
    m_file = mb.addMenu("Arquivo")
    a_new_project = m_file.addAction("Novo Projeto...")
    a_new_project.setShortcut(QKeySequence("Ctrl+N"))
    m_file.addSeparator()
    a_new   = m_file.addAction("Novo arquivo no projeto...")
    a_open  = m_file.addAction("Abrir arquivo...")
    a_open.setShortcut(QKeySequence("Ctrl+O"))
    m_file.addSeparator()
    a_save  = m_file.addAction("Salvar")
    a_save.setShortcut(QKeySequence("Ctrl+S"))
    a_save_all = m_file.addAction("Salvar tudo")
    a_save_all.setShortcut(QKeySequence("Ctrl+Shift+S"))
    m_file.addSeparator()
    a_close = m_file.addAction("Fechar aba")
    a_close.setShortcut(QKeySequence("Ctrl+W"))

    # ── Editar ────────────────────────────────────────────────────────────────
    m_edit = mb.addMenu("Editar")
    a_undo = m_edit.addAction("Desfazer")
    a_undo.setShortcut(QKeySequence("Ctrl+Z"))
    a_redo = m_edit.addAction("Refazer")
    a_redo.setShortcut(QKeySequence("Ctrl+Y"))
    m_edit.addSeparator()
    a_sel_all = m_edit.addAction("Selecionar tudo")
    a_sel_all.setShortcut(QKeySequence("Ctrl+A"))
    a_find = m_edit.addAction("Localizar")
    a_find.setShortcut(QKeySequence("Ctrl+F"))

    # ── Debug / Script ────────────────────────────────────────────────────────
    m_gpio = mb.addMenu("Debug")
    a_run_script  = m_gpio.addAction("Executar script")
    a_run_script.setShortcut(QKeySequence("Ctrl+E"))
    a_stop_script = m_gpio.addAction("Parar execução")
    m_gpio.addSeparator()
    # Templates
    m_tmpl = m_gpio.addMenu("Templates")
    m_esp32 = m_tmpl.addMenu("⚡ ESP32")
    a_tmpl_esp32_blink  = m_esp32.addAction("Blink LED (C/ESP-IDF)")
    a_tmpl_esp32_gpio   = m_esp32.addAction("GPIO: botão + LED (C/ESP-IDF)")
    a_tmpl_esp32_py     = m_esp32.addAction("Blink MicroPython")
    a_tmpl_esp32_wifi   = m_esp32.addAction("WiFi scan (MicroPython)")
    m_r4 = m_tmpl.addMenu("🔵 Arduino R4 WiFi")
    a_tmpl_r4_blink     = m_r4.addAction("Blink LED")
    a_tmpl_r4_matrix    = m_r4.addAction("Matriz LED 12×8")
    a_tmpl_r4_wifi      = m_r4.addAction("Conectar WiFi")
    a_tmpl_r4_rtc       = m_r4.addAction("RTC — Relógio")
    a_tmpl_r4_dac       = m_r4.addAction("DAC — Onda senoidal")
    m_pic = m_tmpl.addMenu("🔴 PIC18F4550")
    a_tmpl_pic_blink    = m_pic.addAction("Blink LED (XC8)")
    a_tmpl_pic_gpio     = m_pic.addAction("Botão + LED (XC8)")
    a_tmpl_pic_usb      = m_pic.addAction("USB CDC — Serial virtual")
    a_tmpl_pic_isr      = m_pic.addAction("Interrupções remapeadas")
    m_gpio.addSeparator()
    a_debug        = m_gpio.addAction("Depurar (pdb)...")
    a_debug.setShortcut(QKeySequence("F6"))
    m_gpio.addSeparator()
    a_install_blk  = m_gpio.addAction("Instalar black + pyflakes (pip)")
    m_gpio.addSeparator()
    a_pic_upload_hex  = m_gpio.addAction("Upload .hex → PIC18F4550...")
    a_pic_upload_hex.setShortcut(QKeySequence("Ctrl+U"))
    a_pic_hid_reboot  = m_gpio.addAction("Reiniciar PIC (sem gravar)")
    a_pic_check_tools = m_gpio.addAction("Verificar ferramentas PIC18 (XC8/pk2cmd)")
    m_gpio.addSeparator()
    a_fpga_flash = m_gpio.addAction("Tang Nano 9K: gravar na flash (fica após desligar)")
    a_fpga_flash.setCheckable(True)

    # ── Ferramentas ───────────────────────────────────────────────────────────
    m_tools = mb.addMenu("Ferramentas")
    a_fmt   = m_tools.addAction("Autoformatação")
    a_fmt.setShortcut(QKeySequence("Ctrl+T"))
    m_tools.addSeparator()
    a_lib_mgr = m_tools.addAction("Gerenciador de Bibliotecas...")
    m_add_lib = m_tools.addMenu("Adicionar biblioteca")
    a_lib_mgr.setShortcut(QKeySequence("Ctrl+Shift+I"))
    a_board_mgr = m_tools.addAction("Gerenciador de Placas...")
    a_board_mgr.setShortcut(QKeySequence("Ctrl+Shift+B"))
    a_serial = m_tools.addAction("Monitor serial")
    a_serial.setShortcut(QKeySequence("Ctrl+Shift+M"))
    a_plotter = m_tools.addAction("Plotter serial")
    m_tools.addSeparator()
    a_ai_chat = m_tools.addAction("Assistente local (Qwen)")
    a_ai_chat.setShortcut(QKeySequence("Ctrl+Alt+A"))

    m_git = mb.addMenu("Git")
    a_git = m_git.addAction("Controle de versões…")
    a_git.setShortcut(QKeySequence("Ctrl+Alt+G"))

    # ── Ajuda ─────────────────────────────────────────────────────────────────
    m_help = mb.addMenu("Ajuda")
    m_help.addAction("Sobre")

    # Referências às actions para conectar em main_window
    mb._menus = {"add_lib": m_add_lib}
    mb._actions = {
        "new_project":  a_new_project,
        "new":          a_new,
        "open":         a_open,
        "save":         a_save,
        "save_all":     a_save_all,
        "close":        a_close,
        "undo":         a_undo,
        "redo":         a_redo,
        "sel_all":      a_sel_all,
        "find":         a_find,
        "serial":       a_serial,
        "format":       a_fmt,
        "lib_manager":  a_lib_mgr,
        "board_manager": a_board_mgr,
        "plotter":      a_plotter,
        "ai_chat":      a_ai_chat,
        "git_versions": a_git,
        "run_script":   a_run_script,
        "stop_script":  a_stop_script,
        "debug":        a_debug,
        "install_blk":  a_install_blk,
        "tmpl_esp32_blink":  a_tmpl_esp32_blink,
        "tmpl_esp32_gpio":   a_tmpl_esp32_gpio,
        "tmpl_esp32_py":     a_tmpl_esp32_py,
        "tmpl_esp32_wifi":   a_tmpl_esp32_wifi,
        "tmpl_r4_blink":     a_tmpl_r4_blink,
        "tmpl_r4_matrix":    a_tmpl_r4_matrix,
        "tmpl_r4_wifi":      a_tmpl_r4_wifi,
        "tmpl_r4_rtc":       a_tmpl_r4_rtc,
        "tmpl_r4_dac":       a_tmpl_r4_dac,
        "tmpl_pic_blink":    a_tmpl_pic_blink,
        "tmpl_pic_gpio":     a_tmpl_pic_gpio,
        "tmpl_pic_usb":      a_tmpl_pic_usb,
        "tmpl_pic_isr":      a_tmpl_pic_isr,
        "pic_upload_hex":    a_pic_upload_hex,
        "pic_hid_reboot":    a_pic_hid_reboot,
        "pic_check_tools":   a_pic_check_tools,
        "fpga_flash":        a_fpga_flash,
    }
    return mb
