"""
ui/gpio_map_window.py — Mapa GPIO interativo da Orange Pi 4 Pro (40 pinos).
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel,
    QScrollArea, QToolTip,
)
from PyQt6.QtGui import QPainter, QColor, QFont, QFontMetrics
from PyQt6.QtCore import Qt, QPoint, QRect

from core.theme import TEXT_MAIN


# (pino_físico, nome, função)
PINOUT = [
    ((1,  "3.3V",  "PWR3V3"), (2,  "5V",   "PWR5V")),
    ((3,  "PA11",  "I2C"),    (4,  "5V",   "PWR5V")),
    ((5,  "PA12",  "I2C"),    (6,  "GND",  "GND")),
    ((7,  "PA6",   "GPIO"),   (8,  "PA13", "UART")),
    ((9,  "GND",   "GND"),    (10, "PA14", "UART")),
    ((11, "PB3",   "GPIO"),   (12, "PD14", "GPIO")),
    ((13, "PB4",   "GPIO"),   (14, "GND",  "GND")),
    ((15, "PB5",   "GPIO"),   (16, "PC4",  "GPIO")),
    ((17, "3.3V",  "PWR3V3"), (18, "PC7",  "GPIO")),
    ((19, "PC0",   "SPI"),    (20, "GND",  "GND")),
    ((21, "PC1",   "SPI"),    (22, "RTS",  "UART")),
    ((23, "PC2",   "SPI"),    (24, "PC3",  "SPI")),
    ((25, "GND",   "GND"),    (26, "PA10", "GPIO")),
    ((27, "PA0",   "I2C"),    (28, "PA1",  "I2C")),
    ((29, "PA7",   "GPIO"),   (30, "GND",  "GND")),
    ((31, "PA8",   "GPIO"),   (32, "PC4",  "PWM")),
    ((33, "PA9",   "PWM"),    (34, "GND",  "GND")),
    ((35, "PD14",  "GPIO"),   (36, "PC4",  "GPIO")),
    ((37, "PA20",  "GPIO"),   (38, "PD13", "GPIO")),
    ((39, "GND",   "GND"),    (40, "PD12", "GPIO")),
]

FUNC_COLORS = {
    "GPIO":   "#e8720c",
    "I2C":    "#5aaaee",
    "SPI":    "#9cdcfe",
    "UART":   "#c586c0",
    "PWM":    "#6dba6d",
    "GND":    "#555555",
    "PWR3V3": "#ce9178",
    "PWR5V":  "#ff6666",
}

FUNC_LABELS = {
    "GPIO":   "GPIO",
    "I2C":    "I2C",
    "SPI":    "SPI",
    "UART":   "UART",
    "PWM":    "PWM",
    "GND":    "GND",
    "PWR3V3": "3.3V",
    "PWR5V":  "5V",
}


class PinoutWidget(QWidget):
    """Desenha o header 40-pin em 2 colunas × 20 linhas."""

    _ROW_H  = 28
    _COL_W  = 185
    _DOT_R  = 6
    _PAD_X  = 12
    _PAD_Y  = 10
    _GAP    = 22   # espaço central entre as colunas

    def __init__(self, parent=None):
        super().__init__(parent)
        w = self._PAD_X * 2 + self._COL_W * 2 + self._GAP
        h = self._PAD_Y * 2 + len(PINOUT) * self._ROW_H
        self.setFixedSize(w, h)
        self._hover_row = -1
        self.setMouseTracking(True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#1a1a1a"))

        font = QFont()
        font.setFamily("Consolas")
        font.setPointSize(9)
        p.setFont(font)
        fm = QFontMetrics(font)
        asc = fm.ascent()

        mid_x = self._PAD_X + self._COL_W + self._GAP // 2

        for row_idx, (left, right) in enumerate(PINOUT):
            cy = self._PAD_Y + row_idx * self._ROW_H + self._ROW_H // 2

            if row_idx == self._hover_row:
                p.fillRect(0, cy - self._ROW_H // 2, self.width(), self._ROW_H,
                           QColor("#222222"))

            lnum, lname, lfunc = left
            rnum, rname, rfunc = right

            lcol = QColor(FUNC_COLORS.get(lfunc, "#888888"))
            rcol = QColor(FUNC_COLORS.get(rfunc, "#888888"))

            # ── Esquerda ──────────────────────────────────────────────────
            ldot_x = self._PAD_X + self._COL_W - self._DOT_R - 2
            p.setBrush(lcol)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPoint(ldot_x, cy), self._DOT_R, self._DOT_R)

            p.setPen(QColor("#cccccc"))
            nw = fm.horizontalAdvance(lname)
            p.drawText(ldot_x - 6 - nw, cy + asc // 2, lname)

            p.setPen(QColor("#555555"))
            p.drawText(
                QRect(self._PAD_X, cy - 10, self._COL_W - self._DOT_R * 2 - 20, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                str(lnum),
            )

            # ── Direita ───────────────────────────────────────────────────
            rdot_x = self._PAD_X + self._COL_W + self._GAP + self._DOT_R + 2
            p.setBrush(rcol)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPoint(rdot_x, cy), self._DOT_R, self._DOT_R)

            p.setPen(QColor("#cccccc"))
            p.drawText(rdot_x + self._DOT_R + 6, cy + asc // 2, rname)

            right_num_x = rdot_x + self._DOT_R + 6 + fm.horizontalAdvance(rname) + 10
            p.setPen(QColor("#555555"))
            p.drawText(
                QRect(right_num_x, cy - 10, self.width() - right_num_x - self._PAD_X, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                str(rnum),
            )

            # Linha central separadora
            p.setPen(QColor("#2a2a2a"))
            p.drawLine(mid_x, cy - self._ROW_H // 2, mid_x, cy + self._ROW_H // 2)

        p.end()

    def mouseMoveEvent(self, event):
        row = (event.pos().y() - self._PAD_Y) // self._ROW_H
        new_row = row if 0 <= row < len(PINOUT) else -1
        if new_row != self._hover_row:
            self._hover_row = new_row
            self.update()

    def mousePressEvent(self, event):
        row = (event.pos().y() - self._PAD_Y) // self._ROW_H
        if not (0 <= row < len(PINOUT)):
            return
        mid_x = self._PAD_X + self._COL_W + self._GAP // 2
        pin_data = PINOUT[row][0] if event.pos().x() < mid_x else PINOUT[row][1]
        pnum, pname, pfunc = pin_data
        func_label = FUNC_LABELS.get(pfunc, pfunc)
        QToolTip.showText(
            event.globalPosition().toPoint(),
            f"Pino {pnum}: {pname} — {func_label}",
            self,
        )


class GpioMapWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mapa GPIO — Orange Pi 4 Pro")
        self.setFixedSize(480, 640)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setStyleSheet(f"QDialog {{ background: #1a1a1a; color: {TEXT_MAIN}; }}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        title = QLabel("Orange Pi 4 Pro — Header 40-pin (BOARD mode)")
        title.setStyleSheet(
            "color: #e8720c; font-size: 12px; padding: 10px 14px 8px;"
            " border-bottom: 1px solid #2a2a2a; background: #111;"
        )
        layout.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea { border: none; background: #1a1a1a; }"
            "QScrollBar:vertical { background: #1a1a1a; width: 8px; }"
            "QScrollBar::handle:vertical { background: #333; border-radius: 4px; }"
        )
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._pinout = PinoutWidget()
        scroll.setWidget(self._pinout)
        layout.addWidget(scroll, 1)

        legend = QWidget()
        legend.setFixedHeight(32)
        legend.setStyleSheet("background: #111; border-top: 1px solid #2a2a2a;")
        leg_lay = QHBoxLayout(legend)
        leg_lay.setContentsMargins(10, 0, 10, 0)
        leg_lay.setSpacing(8)
        for func, color in FUNC_COLORS.items():
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {color}; font-size: 12px;")
            lbl = QLabel(FUNC_LABELS[func])
            lbl.setStyleSheet("color: #666; font-size: 10px;")
            leg_lay.addWidget(dot)
            leg_lay.addWidget(lbl)
        leg_lay.addStretch(1)
        layout.addWidget(legend)
