"""
core/theme.py — Cores e estilos globais da IDE.
Espelha exatamente as CSS vars do HTML original.
"""

# ── Paleta ────────────────────────────────────────────────────────────────────
ACCENT        = "#e8720c"
ACCENT_DIM    = "#4f1616"
BG_APP        = "#1a1a1a"
BG_TOPBAR     = "#111111"
BG_TOOLBAR    = "#181818"
BG_SIDEBAR    = "#161616"
BG_SIDEBAR_HDR= "#131313"
BG_EDITOR     = "#1e1e1e"
BG_TABBAR     = "#141414"
BG_BOTTOM     = "#0e0e0e"
BG_STATUSBAR  = "#8b1a1a"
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
SYN_GPIO      = "#e8720c"
SYN_INC       = "#9cdcfe"

# Terminal
TERM_OK       = "#6dba6d"
TERM_ERR      = "#ff4444"
TERM_INFO     = "#5aaaee"
TERM_MUTED    = "#444444"
TERM_PROMPT   = "#e8720c"
TERM_WARN     = "#7a2020"

# GPIO dots
GPIO_OUT      = "#e8720c"
GPIO_IN       = "#378add"
GPIO_OFF      = "#333333"

# Fontes
FONT_MONO     = "SF Mono, Cascadia Code, Fira Code, Consolas, Menlo, Courier New, monospace"
FONT_SANS     = "system-ui, Segoe UI, Helvetica Neue, Arial, sans-serif"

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
