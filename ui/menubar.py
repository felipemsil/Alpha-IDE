"""
ui/menubar.py — Barra de menu superior customizada (topbar #111).
Usa QMenuBar nativo estilizado para se parecer com o HTML.
"""

from PyQt6.QtWidgets import QMenuBar, QMenu
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtCore import pyqtSignal, Qt

from core.theme import BG_TOPBAR, BORDER, TEXT_DIM, ACCENT


MENUBAR_QSS = f"""
QMenuBar {{
    background: {BG_TOPBAR};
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
    a_new   = m_file.addAction("Novo arquivo...")
    a_new.setShortcut(QKeySequence("Ctrl+N"))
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

    # ── GPIO ──────────────────────────────────────────────────────────────────
    m_gpio = mb.addMenu("GPIO")
    a_run_script  = m_gpio.addAction("Executar script (sudo)")
    a_run_script.setShortcut(QKeySequence("Ctrl+E"))
    a_stop_script = m_gpio.addAction("Parar execução")
    m_gpio.addSeparator()
    # Templates
    m_tmpl = m_gpio.addMenu("Templates")
    a_tmpl_blink   = m_tmpl.addAction("Blink LED")
    a_tmpl_multi   = m_tmpl.addAction("Multi LED (sequência)")
    a_tmpl_button  = m_tmpl.addAction("Botão + LED")
    a_tmpl_pwm     = m_tmpl.addAction("PWM — Fade LED")
    a_tmpl_read    = m_tmpl.addAction("Ler todos os pinos")
    a_tmpl_event   = m_tmpl.addAction("Detecção de evento")
    m_tmpl.addSeparator()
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
    a_gpio_map     = m_gpio.addAction("Mapa de pinos")
    a_check_env    = m_gpio.addAction("Verificar ambiente GPIO")
    a_debug        = m_gpio.addAction("Depurar (pdb)...")
    a_debug.setShortcut(QKeySequence("F6"))
    m_gpio.addSeparator()
    a_install_opi  = m_gpio.addAction("Instalar OPi.GPIO (pip)")
    a_install_smb  = m_gpio.addAction("Instalar smbus2 (pip)")
    a_install_spi  = m_gpio.addAction("Instalar spidev (pip)")
    a_install_blk  = m_gpio.addAction("Instalar black + pyflakes (pip)")
    m_gpio.addSeparator()
    a_readall      = m_gpio.addAction("gpio readall (local)")
    m_gpio.addSeparator()
    a_pic_upload_hex  = m_gpio.addAction("Upload .hex → PIC18F4550...")
    a_pic_upload_hex.setShortcut(QKeySequence("Ctrl+U"))
    a_pic_check_tools = m_gpio.addAction("Verificar ferramentas PIC18 (XC8/pk2cmd)")

    # ── Ferramentas ───────────────────────────────────────────────────────────
    m_tools = mb.addMenu("Ferramentas")
    a_fmt   = m_tools.addAction("Autoformatação")
    a_fmt.setShortcut(QKeySequence("Ctrl+T"))
    m_tools.addSeparator()
    a_lib_mgr = m_tools.addAction("Gerenciador de Bibliotecas...")
    a_lib_mgr.setShortcut(QKeySequence("Ctrl+Shift+I"))
    a_board_mgr = m_tools.addAction("Gerenciador de Placas...")
    a_board_mgr.setShortcut(QKeySequence("Ctrl+Shift+B"))
    a_serial = m_tools.addAction("Monitor serial")
    a_serial.setShortcut(QKeySequence("Ctrl+Shift+M"))
    a_plotter = m_tools.addAction("Plotter serial")

    # ── Ajuda ─────────────────────────────────────────────────────────────────
    m_help = mb.addMenu("Ajuda")
    m_help.addAction("Sobre")
    m_help.addAction("Documentação OPi.GPIO")

    # Referências às actions para conectar em main_window
    mb._actions = {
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
        "run_script":   a_run_script,
        "stop_script":  a_stop_script,
        "check_env":    a_check_env,
        "debug":        a_debug,
        "gpio_map":     a_gpio_map,
        "install_opi":  a_install_opi,
        "install_smb":  a_install_smb,
        "install_spi":  a_install_spi,
        "install_blk":  a_install_blk,
        "gpio_readall": a_readall,
        "tmpl_blink":        a_tmpl_blink,
        "tmpl_multi":        a_tmpl_multi,
        "tmpl_button":       a_tmpl_button,
        "tmpl_pwm":          a_tmpl_pwm,
        "tmpl_read":         a_tmpl_read,
        "tmpl_event":        a_tmpl_event,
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
        "pic_check_tools":   a_pic_check_tools,
    }
    return mb
