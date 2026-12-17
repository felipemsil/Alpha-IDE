"""
ui/serial_plotter.py — Gráfico de linha em tempo real dos dados seriais.
"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QFont
from PyQt6.QtCore import Qt


class SerialPlotter(QWidget):
    """
    Plotter de dados seriais em tempo real usando QPainter.
    Formatos suportados:
        "valor"           → uma série
        "v1,v2,v3"        → múltiplas séries
        "nome:valor"      → série com nome
        "n1:v1,n2:v2"     → múltiplas séries com nome
    """

    MAX_POINTS = 200
    COLORS     = ["#6B1414", "#5aaaee", "#6dba6d", "#c586c0",
                  "#dcdcaa", "#4ec9b0", "#ce9178", "#ff6666"]
    GRID_COLOR = "#2a2a2a"
    BG_COLOR   = "#111111"
    AXIS_COLOR = "#444444"
    TEXT_COLOR = "#888888"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._series: dict[str, list[float]] = {}
        self._paused = False
        self.setMinimumHeight(200)
        self.setStyleSheet(f"background: {self.BG_COLOR};")

    def add_data_line(self, line: str):
        if self._paused:
            return
        line = line.strip()
        if not line:
            return
        try:
            parts = line.split(",")
            values: dict[str, float] = {}
            for part in parts:
                if ":" in part:
                    k, v = part.split(":", 1)
                    values[k.strip()] = float(v.strip())
                else:
                    values[f"ch{len(values) + 1}"] = float(part.strip())
            for name, val in values.items():
                if name not in self._series:
                    self._series[name] = []
                self._series[name].append(val)
                if len(self._series[name]) > self.MAX_POINTS:
                    self._series[name].pop(0)
            self.update()
        except ValueError:
            pass

    def clear(self):
        self._series.clear()
        self.update()

    def set_paused(self, paused: bool):
        self._paused = paused

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(self.BG_COLOR))

        if not self._series:
            p.setPen(QColor(self.TEXT_COLOR))
            p.setFont(QFont("monospace", 10))
            p.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter,
                "Aguardando dados seriais...\nFormato: valor  ou  v1,v2  ou  nome:valor"
            )
            p.end()
            return

        w, h = self.width(), self.height()
        pad = 48

        all_vals = [v for series in self._series.values() for v in series]
        if not all_vals:
            p.end()
            return
        vmin, vmax = min(all_vals), max(all_vals)
        if vmax == vmin:
            vmax = vmin + 1

        # Grid horizontal
        p.setFont(QFont("monospace", 8))
        for i in range(6):
            y = pad + (h - 2 * pad) * i / 5
            p.setPen(QPen(QColor(self.GRID_COLOR), 1, Qt.PenStyle.DashLine))
            p.drawLine(pad, int(y), w - pad, int(y))
            val = vmax - (vmax - vmin) * i / 5
            p.setPen(QColor(self.TEXT_COLOR))
            p.drawText(0, int(y) - 8, pad - 4, 16,
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{val:.1f}")

        # Eixos
        p.setPen(QPen(QColor(self.AXIS_COLOR), 1))
        p.drawLine(pad, pad, pad, h - pad)
        p.drawLine(pad, h - pad, w - pad, h - pad)

        # Séries
        def to_px(idx: int, val: float, total: int):
            x = pad + (w - 2 * pad) * idx / max(total - 1, 1)
            y = h - pad - (h - 2 * pad) * (val - vmin) / (vmax - vmin)
            return int(x), int(y)

        for si, (name, data) in enumerate(self._series.items()):
            color = QColor(self.COLORS[si % len(self.COLORS)])
            pen = QPen(color, 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            for i in range(len(data) - 1):
                x1, y1 = to_px(i, data[i], len(data))
                x2, y2 = to_px(i + 1, data[i + 1], len(data))
                p.drawLine(x1, y1, x2, y2)

            # Legenda
            legend_x = pad + 8 + si * 90
            p.fillRect(legend_x, 6, 10, 10, color)
            p.setPen(QColor(self.TEXT_COLOR))
            p.setFont(QFont("monospace", 9))
            last = data[-1] if data else 0
            p.drawText(legend_x + 14, 4, 80, 14,
                       Qt.AlignmentFlag.AlignVCenter,
                       f"{name}: {last:.2f}")

        p.end()
