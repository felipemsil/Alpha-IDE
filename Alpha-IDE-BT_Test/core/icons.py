"""
core/icons.py — Ícones da toolbar via QSvgRenderer.

Usa SVG puro (escalável, sem pixels) renderizado em QPixmap de alta resolução.
Cada ícone é um SVG de 20×20 unidades renderizado em 60×60px físicos
com devicePixelRatio=3 → exibido como 20×20 lógicos, nítido em qualquer DPI.
"""

from PyQt6.QtGui import QIcon, QPixmap, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtCore import Qt, QByteArray, QRectF

RENDER_SIZE = 60    # físico interno (px)
LOGIC_SIZE  = 20    # lógico (px) — o que a toolbar recebe
RATIO       = RENDER_SIZE // LOGIC_SIZE   # 3


def _svg_icon(svg_body: str, viewBox: str = "0 0 20 20") -> QIcon:
    """
    Recebe o corpo SVG (sem a tag raiz), monta o documento completo,
    renderiza em RENDER_SIZE×RENDER_SIZE com devicePixelRatio=RATIO.
    """
    doc = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewBox}">'
        f'{svg_body}'
        f'</svg>'
    ).encode()

    renderer = QSvgRenderer(QByteArray(doc))

    px = QPixmap(RENDER_SIZE, RENDER_SIZE)
    px.setDevicePixelRatio(RATIO)
    px.fill(Qt.GlobalColor.transparent)

    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(p, QRectF(0, 0, LOGIC_SIZE, LOGIC_SIZE))
    p.end()

    return QIcon(px)


# ── Paleta interna ────────────────────────────────────────────────────────────
_BG       = "#2c2c2c"
_BORDER   = "#565656"
_HILIGHT  = "#686868"
_DARK     = "#1a1a1a"
_MID      = "#363636"
_DIM      = "#484848"
_TEXT     = "#c0c0c0"
_GREEN    = "#6dba6d"
_GREEN_D  = "#2a6a2a"
_GREEN_BG = "#1a3a1a"
_ORANGE   = "#6B1414"
_BLUE     = "#5aaaee"


def _bg_rect(rx: float = 2.5) -> str:
    """Rect de fundo padrão para todos os ícones."""
    return (
        f'<rect x="0.5" y="0.5" width="19" height="19" rx="{rx}" ry="{rx}" '
        f'fill="{_BG}" stroke="{_BORDER}" stroke-width="0.6"/>'
        f'<line x1="1.3" y1="1.3" x2="18.7" y2="1.3" '
        f'stroke="{_HILIGHT}" stroke-width="0.45" stroke-linecap="round"/>'
    )


# ── Novo arquivo ──────────────────────────────────────────────────────────────
def icon_new_file() -> QIcon:
    return _svg_icon(
        # Folha de papel
        '<path d="M3 1.2 H12.5 L17.5 6.5 V18.5 Q17.5 19.5 16.5 19.5 H3.5 '
        'Q2.5 19.5 2.5 18.5 V2.2 Q2.5 1.2 3 1.2 Z" '
        f'fill="{_BG}" stroke="{_BORDER}" stroke-width="0.65" stroke-linejoin="round"/>'
        # Dobra canto
        '<path d="M12.5 1.2 L17.5 6.5 H12.5 Z" '
        f'fill="{_DARK}" stroke="{_DIM}" stroke-width="0.55" stroke-linejoin="round"/>'
        # Linhas de texto
        f'<line x1="5" y1="10.5" x2="15" y2="10.5" stroke="{_DIM}" stroke-width="0.8" stroke-linecap="round"/>'
        f'<line x1="5" y1="13" x2="12.5" y2="13" stroke="{_DIM}" stroke-width="0.8" stroke-linecap="round"/>'
        f'<line x1="5" y1="15.5" x2="14" y2="15.5" stroke="{_DIM}" stroke-width="0.8" stroke-linecap="round"/>'
        # Badge + verde
        f'<circle cx="5.5" cy="5.5" r="4" fill="{_GREEN_BG}" stroke="{_GREEN_D}" stroke-width="0.75"/>'
        f'<line x1="5.5" y1="3.1" x2="5.5" y2="7.9" stroke="{_GREEN}" stroke-width="1.3" stroke-linecap="round"/>'
        f'<line x1="3.1" y1="5.5" x2="7.9" y2="5.5" stroke="{_GREEN}" stroke-width="1.3" stroke-linecap="round"/>'
    )


# ── Abrir arquivo ─────────────────────────────────────────────────────────────
def icon_open_file() -> QIcon:
    return _svg_icon(
        # Base da pasta
        f'<rect x="1" y="7.5" width="18" height="11" rx="2" fill="{_BG}" stroke="{_BORDER}" stroke-width="0.65"/>'
        # Aba superior
        f'<path d="M1 8.5 V5.5 Q1 3.5 3 3.5 H8 Q10.5 3.5 11.5 5.5 L12.5 8.5 Z" '
        f'fill="{_MID}" stroke="{_BORDER}" stroke-width="0.6" stroke-linejoin="round"/>'
        # Tampa inclinada
        f'<path d="M1 10 L3.5 4.5 H19.5 L19 18.5 H1 Z" '
        f'fill="#3a3a3a" stroke="{_BORDER}" stroke-width="0.55" stroke-linejoin="round"/>'
        # Highlight topo tampa
        f'<line x1="3.5" y1="5" x2="19.5" y2="5" stroke="{_HILIGHT}" stroke-width="0.45" stroke-linecap="round"/>'
        # Linhas de documentos
        f'<line x1="6" y1="10.5" x2="15.5" y2="10.5" stroke="{_DIM}" stroke-width="0.9" stroke-linecap="round"/>'
        f'<line x1="6" y1="13.5" x2="13.5" y2="13.5" stroke="{_DIM}" stroke-width="0.9" stroke-linecap="round"/>'
    )


# ── Salvar ────────────────────────────────────────────────────────────────────
def icon_save() -> QIcon:
    return _svg_icon(
        _bg_rect()
        # Corpo do disquete (já incluso no bg_rect)
        # Label (área de escrita)
        + f'<rect x="3.5" y="1.6" width="9.5" height="7" rx="1" fill="{_DARK}" stroke="{_DIM}" stroke-width="0.55"/>'
        # Cabeçote
        + f'<rect x="13.5" y="1.6" width="3" height="7" rx="1" fill="{_MID}" stroke="{_DIM}" stroke-width="0.55"/>'
        # Linhas do label
        + f'<line x1="5" y1="4.5" x2="11.5" y2="4.5" stroke="{_DIM}" stroke-width="0.75" stroke-linecap="round"/>'
        + f'<line x1="5" y1="6.5" x2="10" y2="6.5" stroke="{_DIM}" stroke-width="0.75" stroke-linecap="round"/>'
        # Área do disco
        + f'<rect x="3.5" y="11" width="13" height="7.5" rx="1.5" fill="{_DARK}" stroke="{_DIM}" stroke-width="0.55"/>'
        # Disco
        + f'<circle cx="10" cy="14.75" r="2.6" fill="#171717" stroke="{_DIM}" stroke-width="0.65"/>'
        # Hub
        + f'<circle cx="10" cy="14.75" r="0.95" fill="{_MID}"/>'
    )


# ── Verificar ─────────────────────────────────────────────────────────────────
def icon_verify() -> QIcon:
    return _svg_icon(
        _bg_rect()
        + f'<polyline points="4.5,10.5 8.5,14.5 15.5,6" '
        + f'fill="none" stroke="{_GREEN}" stroke-width="1.6" '
        + f'stroke-linecap="round" stroke-linejoin="round"/>'
    )


# ── Upload ────────────────────────────────────────────────────────────────────
def icon_upload() -> QIcon:
    return _svg_icon(
        _bg_rect()
        # Haste
        + f'<line x1="10" y1="5" x2="10" y2="14.5" stroke="{_TEXT}" stroke-width="1.4" stroke-linecap="round"/>'
        # Cabeça da seta
        + f'<polyline points="6.5,9 10,5 13.5,9" fill="none" stroke="{_TEXT}" '
        + f'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
        # Base
        + f'<line x1="6.5" y1="15.5" x2="13.5" y2="15.5" stroke="{_TEXT}" stroke-width="1.4" stroke-linecap="round"/>'
    )


# ── Terminal ──────────────────────────────────────────────────────────────────
def icon_terminal() -> QIcon:
    return _svg_icon(
        _bg_rect()
        # Prompt >
        + f'<polyline points="4,7.5 9,11 4,14.5" fill="none" stroke="{_GREEN}" '
        + f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        # Linha de texto
        + f'<line x1="11" y1="14.5" x2="16.5" y2="14.5" stroke="#a0a0a0" '
        + f'stroke-width="1.1" stroke-linecap="round"/>'
        # Cursor bloco
        + f'<rect x="11" y="12.3" width="1.3" height="2.4" fill="#808080" rx="0.2"/>'
    )


# ── Seletor de placa ─────────────────────────────────────────────────────────
def icon_board_select() -> QIcon:
    return _svg_icon(
        _bg_rect()
        + '<rect x="6" y="5" width="8" height="10" rx="1" fill="#1e1e1e" stroke="#7a7a7a" stroke-width="0.7"/>'
        + '<line x1="6" y1="7.5" x2="3.5" y2="7.5" stroke="#6B1414" stroke-width="1" stroke-linecap="round"/>'
        + '<line x1="6" y1="10"  x2="3.5" y2="10"  stroke="#6B1414" stroke-width="1" stroke-linecap="round"/>'
        + '<line x1="6" y1="12.5" x2="3.5" y2="12.5" stroke="#6B1414" stroke-width="1" stroke-linecap="round"/>'
        + '<line x1="14" y1="7.5" x2="16.5" y2="7.5" stroke="#5aaaee" stroke-width="1" stroke-linecap="round"/>'
        + '<line x1="14" y1="10"  x2="16.5" y2="10"  stroke="#5aaaee" stroke-width="1" stroke-linecap="round"/>'
        + '<line x1="14" y1="12.5" x2="16.5" y2="12.5" stroke="#5aaaee" stroke-width="1" stroke-linecap="round"/>'
        + '<polyline points="7.5,17 10,19.5 12.5,17" fill="none" stroke="#9a9a9a" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>'
    )


# ── Configurações ─────────────────────────────────────────────────────────────
def icon_settings() -> QIcon:
    sliders = [
        ("9.5",  "7.5"),
        ("13.5", "11.5"),
        ("6.5",  "15.5"),
    ]
    body = _bg_rect()
    for cx, cy in sliders:
        body += (
            f'<line x1="2.5" y1="{cy}" x2="17.5" y2="{cy}" '
            f'stroke="{_DIM}" stroke-width="0.9" stroke-linecap="round"/>'
            f'<circle cx="{cx}" cy="{cy}" r="2.3" fill="{_BG}" stroke="#9a9a9a" stroke-width="0.75"/>'
            f'<circle cx="{cx}" cy="{cy}" r="0.7" fill="#aaaaaa"/>'
        )
    return _svg_icon(body)


def icon_ai_chat() -> QIcon:
    """Balão de código, mesma grade, borda e verde dos ícones existentes."""
    return _svg_icon(
        _bg_rect()
        + f'<path d="M4 4.5 H16 V13.5 H10 L6 16.5 V13.5 H4 Z" '
          f'fill="{_DARK}" stroke="{_GREEN}" stroke-width="0.9" stroke-linejoin="round"/>'
        + f'<path d="M8 7 L6 9 L8 11 M12 7 L14 9 L12 11" fill="none" '
          f'stroke="{_TEXT}" stroke-width="1" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def icon_refresh() -> QIcon:
    return _svg_icon(
        '<path d="M15.5 6.5 A6 6 0 1 0 16 12" fill="none" '
        'stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="round"/>'
        '<path d="M15.5 2.8 V7 H11.3" fill="none" stroke="#bbbbbb" '
        'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def icon_add() -> QIcon:
    return _svg_icon(
        '<path d="M10 4 V16 M4 10 H16" fill="none" '
        'stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="square"/>'
    )


def icon_close() -> QIcon:
    return _svg_icon(
        '<path d="M5 5 L15 15 M15 5 L5 15" fill="none" '
        'stroke="#bbbbbb" stroke-width="1.5" stroke-linecap="square"/>'
    )
