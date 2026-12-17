"""
core/theme.py — Cores e estilos globais da IDE.
Espelha exatamente as CSS vars do HTML original.
"""

# ── Paleta ────────────────────────────────────────────────────────────────────
ACCENT        = "#6B1414"
ACCENT_DIM    = "#4f1616"
BG_APP        = "#1a1a1a"
BG_TOPBAR     = "#111111"
BG_WINDOWBAR  = "#000000"
BG_TOOLBAR    = "#181818"
BG_SIDEBAR    = "#161616"
BG_SIDEBAR_HDR= "#131313"
BG_EDITOR     = "#1e1e1e"
BG_TABBAR     = "#141414"
BG_BOTTOM     = "#0e0e0e"
BG_STATUSBAR  = "#000000"
BG_MODAL      = "#1e1e1e"

BORDER        = "#2a2a2a"
BORDER_LIGHT  = "#333333"
BORDER_MID    = "#222222"

TEXT_MAIN     = "#cccccc"
TEXT_DIM      = "#888888"
TEXT_MUTED    = "#555555"
TEXT_STATUS   = "#ffffff"
TEXT_WHITE    = "#dddddd"

# Syntax
SYN_KW        = "#c586c0"
SYN_FN        = "#dcdcaa"
SYN_STR       = "#ce9178"
SYN_NUM       = "#b5cea8"
SYN_CMT       = "#6a9955"
SYN_TYPE      = "#4ec9b0"
SYN_GPIO      = "#6B1414"
SYN_INC       = "#9cdcfe"

# Terminal
TERM_OK       = "#6dba6d"
TERM_ERR      = "#ff4444"
TERM_INFO     = "#5aaaee"
TERM_MUTED    = "#444444"
TERM_PROMPT   = "#6B1414"
TERM_WARN     = "#7a2020"

# GPIO dots
GPIO_OUT      = "#6B1414"
GPIO_IN       = "#378add"
GPIO_OFF      = "#333333"

# Fontes
FONT_MONO     = "SF Mono, Cascadia Code, Fira Code, Consolas, Menlo, Courier New, monospace"
FONT_SANS     = "system-ui, Segoe UI, Helvetica Neue, Arial, sans-serif"


def apply_native_titlebar(hwnd: int):
    """Aplica preto ao título nativo; Windows antigos mantêm o modo escuro."""
    import ctypes
    from ctypes import wintypes

    try:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        set_attribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD]
        set_attribute.restype = ctypes.c_long
        # DWMWA_USE_IMMERSIVE_DARK_MODE, CAPTION_COLOR e TEXT_COLOR.
        for attribute, value in ((20, 1), (35, 0x000000), (36, 0xDDDDDD)):
            color = wintypes.DWORD(value)
            set_attribute(hwnd, attribute, ctypes.byref(color), ctypes.sizeof(color))
    except (AttributeError, OSError):
        pass  # A decoração padrão continua disponível sem DWM.


def apply_taskbar_icon(hwnd: int, ico: str):
    """
    Ícone grande da janela no tamanho exato da barra de tarefas (24 px × escala).
    O Qt entrega o de SM_CXICON (40 px a 125%) e a barra o reduz para 30 px,
    o que borra; já em 30 px ela o desenha 1:1. Devolve os HICON (devem viver
    enquanto a janela existir) ou None.
    """
    import ctypes
    from ctypes import wintypes

    try:
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.LoadImageW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.UINT,
                                      ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SendMessageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                        ctypes.c_void_p]
        dpi = user32.GetDpiForWindow(hwnd) or 96
        sides = (round(24 * dpi / 96), user32.GetSystemMetricsForDpi(49, dpi))  # barra, SM_CXSMICON
        big, small = (user32.LoadImageW(None, ico, 1, n, n, 0x10) for n in sides)  # LR_LOADFROMFILE
        if not (big and small):
            return None
        user32.SendMessageW(hwnd, 0x80, 1, big)    # WM_SETICON, ICON_BIG
        user32.SendMessageW(hwnd, 0x80, 0, small)  # WM_SETICON, ICON_SMALL
        return big, small
    except (AttributeError, OSError):
        return None

# ── QSS Global ────────────────────────────────────────────────────────────────
GLOBAL_QSS = f"""
QMainWindow, QWidget {{
    background: {BG_APP};
    color: {TEXT_MAIN};
}}
QScrollBar:vertical {{
    background: {BG_APP};
    width: 8px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: #333;
    border-radius: 4px;
    min-height: 20px;
}}
QScrollBar::handle:vertical:hover {{
    background: #444;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: {BG_APP};
    height: 8px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background: #333;
    border-radius: 4px;
    min-width: 20px;
}}
QScrollBar::handle:horizontal:hover {{
    background: #444;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QToolTip {{
    background: #252525;
    color: {TEXT_MAIN};
    border: 1px solid #3a3a3a;
    padding: 3px 6px;
    font-size: 11px;
}}
QMessageBox {{
    background: {BG_MODAL};
    color: {TEXT_MAIN};
}}
QInputDialog {{
    background: {BG_MODAL};
    color: {TEXT_MAIN};
}}
QLineEdit {{
    background: #111;
    color: {TEXT_WHITE};
    border: 1px solid #444;
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 12px;
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus {{
    border-color: {ACCENT};
}}
QPushButton {{
    background: transparent;
    color: {TEXT_DIM};
    border: 1px solid #3a3a3a;
    border-radius: 4px;
    padding: 4px 12px;
    font-size: 12px;
}}
QPushButton:hover {{
    background: #2a2a2a;
    color: #fff;
}}
"""
