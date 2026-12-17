"""
ui/gpio_monitor_panel.py — Monitor GPIO ao vivo com sparklines e controle IN/OUT.
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QComboBox,
)
from PyQt6.QtGui import QPainter, QColor, QPen
from PyQt6.QtCore import Qt, QTimer, QPointF, pyqtSignal


PINOS_MONITORAVEIS = [
    (7,  "PA6",  "in"),
    (8,  "PA13", "in"),
    (11, "PB3",  "in"),
    (12, "PD14", "in"),
    (13, "PB4",  "in"),
    (15, "PB5",  "in"),
    (16, "PC4",  "in"),
    (18, "PC7",  "in"),
    (19, "PC0",  "in"),
    (21, "PC1",  "in"),
    (22, "PA1",  "in"),
    (24, "PC3",  "in"),
    (26, "PA10", "in"),
    (29, "PA7",  "in"),
    (31, "PA8",  "in"),
]


class SparklineWidget(QWidget):
    """Mini gráfico de histórico binário (0/1) — última ~20 leituras."""

    def __init__(self, data: list, parent=None):
        super().__init__(parent)
        self._data = data
        self.setFixedSize(60, 18)

    def paintEvent(self, _):
        if not self._data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        step = w / max(len(self._data), 1)
        p.setPen(QPen(QColor("#e8720c"), 1.2))
        points = [
            QPointF(i * step, 2.0 if v else float(h - 3))
            for i, v in enumerate(self._data)
        ]
        for i in range(len(points) - 1):
            p.drawLine(points[i], points[i + 1])
        p.end()


class PinMonitorRow(QWidget):
    toggle_mode = pyqtSignal(int, str)   # (pino_físico, "in"|"out")
    set_output  = pyqtSignal(int, int)   # (pino_físico, 0|1)

    def __init__(self, physical: int, name: str, mode: str = "in", parent=None):
        super().__init__(parent)
        self.physical = physical
        self.name     = name
        self._mode    = mode
        self._value   = 0
        self._history: list[int] = []
        self.setFixedHeight(26)
        self._build()

    def _build(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 2, 8, 2)
        lay.setSpacing(8)

        lbl_num = QLabel(f"p{self.physical:02d}")
        lbl_num.setFixedWidth(30)
        lbl_num.setStyleSheet("color:#555; font-size:10px; font-family:monospace;")

        self._lbl_name = QLabel(self.name)
        self._lbl_name.setFixedWidth(44)
        self._lbl_name.setStyleSheet("color:#aaa; font-size:11px; font-family:monospace;")

        self._btn_mode = QPushButton(self._mode.upper())
        self._btn_mode.setFixedWidth(38)
        self._btn_mode.setFixedHeight(18)
        self._btn_mode.setCheckable(True)
        self._btn_mode.setChecked(self._mode == "out")
        self._btn_mode.clicked.connect(self._on_mode_toggle)
        self._refresh_mode_style()

        self._led = QLabel("●")
        self._led.setFixedWidth(18)
        self._refresh_led()

        self._lbl_val = QLabel("LOW")
        self._lbl_val.setFixedWidth(34)
        self._lbl_val.setStyleSheet("color:#555; font-size:10px; font-family:monospace;")

        self._btn_high = QPushButton("H")
        self._btn_high.setFixedSize(20, 18)
        self._btn_high.setToolTip("Definir HIGH")
        self._btn_high.setVisible(self._mode == "out")
        self._btn_high.clicked.connect(lambda: self.set_output.emit(self.physical, 1))
        self._btn_high.setStyleSheet(
            "QPushButton{background:#1a3a1a;color:#6dba6d;border:none;"
            "border-radius:2px;font-size:10px;}"
            "QPushButton:hover{background:#1e4a1e;}"
        )

        self._btn_low = QPushButton("L")
        self._btn_low.setFixedSize(20, 18)
        self._btn_low.setToolTip("Definir LOW")
        self._btn_low.setVisible(self._mode == "out")
        self._btn_low.clicked.connect(lambda: self.set_output.emit(self.physical, 0))
        self._btn_low.setStyleSheet(
            "QPushButton{background:#3a1a1a;color:#e87060;border:none;"
            "border-radius:2px;font-size:10px;}"
            "QPushButton:hover{background:#4a1e1e;}"
        )

        self._sparkline = SparklineWidget(self._history)

        lay.addWidget(lbl_num)
        lay.addWidget(self._lbl_name)
        lay.addWidget(self._btn_mode)
        lay.addWidget(self._led)
        lay.addWidget(self._lbl_val)
        lay.addWidget(self._btn_high)
        lay.addWidget(self._btn_low)
        lay.addWidget(self._sparkline)
        lay.addStretch(1)

    def update_value(self, value: int):
        self._value = value
        self._history.append(value)
        if len(self._history) > 20:
            self._history.pop(0)
        self._refresh_led()
        self._lbl_val.setText("HIGH" if value else "LOW")
        color = "#6dba6d" if value else "#555"
        self._lbl_val.setStyleSheet(f"color:{color}; font-size:10px; font-family:monospace;")
        self._sparkline.update()

    def _refresh_led(self):
        color = "#6dba6d" if self._value else "#333"
        self._led.setStyleSheet(f"color:{color}; font-size:14px;")

    def _refresh_mode_style(self):
        is_out = self._mode == "out"
        bg    = "#2a1a1a" if is_out else "#1a2a3a"
        color = "#e87060" if is_out else "#5aaaee"
        self._btn_mode.setStyleSheet(
            f"QPushButton{{background:{bg};color:{color};"
            "border:none;border-radius:3px;font-size:9px;font-weight:bold;}}"
        )

    def _on_mode_toggle(self, checked: bool):
        self._mode = "out" if checked else "in"
        self._btn_mode.setText(self._mode.upper())
        self._btn_high.setVisible(self._mode == "out")
        self._btn_low.setVisible(self._mode == "out")
        self._refresh_mode_style()
        self.toggle_mode.emit(self.physical, self._mode)


class GpioMonitorPanel(QWidget):
    """Painel de monitoramento GPIO ao vivo com polling configurável."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: dict[int, PinMonitorRow] = {}
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._polling = False
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra de controle
        ctrl = QWidget()
        ctrl.setFixedHeight(30)
        ctrl.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(8, 3, 8, 3)
        cl.setSpacing(8)

        self._btn_poll = QPushButton("▶ Iniciar monitoramento")
        self._btn_poll.setStyleSheet(
            "QPushButton{background:#1a2a1a;color:#6dba6d;"
            "border:1px solid #2a4a2a;border-radius:3px;"
            "font-size:11px;padding:2px 8px;}"
            "QPushButton:hover{background:#1e3a1e;}"
        )
        self._btn_poll.clicked.connect(self._toggle_poll)

        self._interval_combo = QComboBox()
        self._interval_combo.addItems(["100 ms", "250 ms", "500 ms", "1000 ms"])
        self._interval_combo.setCurrentIndex(0)
        self._interval_combo.setFixedWidth(80)
        self._interval_combo.setStyleSheet(
            "QComboBox{background:#1e1e1e;color:#aaa;border:1px solid #333;"
            "border-radius:3px;font-size:10px;padding:1px 4px;}"
        )
        self._interval_combo.currentIndexChanged.connect(self._update_interval)

        lbl_int = QLabel("Intervalo:")
        lbl_int.setStyleSheet("color:#666; font-size:10px;")
        cl.addWidget(self._btn_poll)
        cl.addWidget(lbl_int)
        cl.addWidget(self._interval_combo)
        cl.addStretch(1)

        # Cabeçalho da grade
        hdr = QWidget()
        hdr.setFixedHeight(20)
        hdr.setStyleSheet("background:#141414; border-bottom:1px solid #222;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(8, 0, 8, 0)
        hl.setSpacing(8)
        for txt, w in [("Pino", 30), ("Nome", 44), ("Modo", 38),
                       ("", 18), ("Val.", 34), ("", 48), ("Hist.", 60)]:
            lbl = QLabel(txt)
            lbl.setFixedWidth(w)
            lbl.setStyleSheet("color:#444; font-size:9px;")
            hl.addWidget(lbl)
        hl.addStretch(1)

        # Scroll com linhas
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(
            "QScrollArea{border:none;background:#1a1a1a;}"
            "QScrollBar:vertical{background:#1a1a1a;width:6px;}"
            "QScrollBar::handle:vertical{background:#333;border-radius:3px;}"
        )
        container = QWidget()
        container.setStyleSheet("background:#1a1a1a;")
        rows_lay = QVBoxLayout(container)
        rows_lay.setContentsMargins(0, 2, 0, 2)
        rows_lay.setSpacing(1)

        for physical, name, mode in PINOS_MONITORAVEIS:
            row = PinMonitorRow(physical, name, mode)
            self._rows[physical] = row
            rows_lay.addWidget(row)
        rows_lay.addStretch(1)
        scroll.setWidget(container)

        note = QLabel(
            "⚠ Leitura real requer execução na Orange Pi. "
            "No modo remoto os valores são simulados."
        )
        note.setStyleSheet("color:#444; font-size:9px; padding:3px 8px;")
        note.setWordWrap(True)

        root.addWidget(ctrl)
        root.addWidget(hdr)
        root.addWidget(scroll, 1)
        root.addWidget(note)

    def _toggle_poll(self):
        if self._polling:
            self._timer.stop()
            self._polling = False
            self._btn_poll.setText("▶ Iniciar monitoramento")
        else:
            self._update_interval()
            self._timer.start()
            self._polling = True
            self._btn_poll.setText("■ Parar monitoramento")

    def _update_interval(self):
        intervals = [100, 250, 500, 1000]
        self._timer.setInterval(intervals[self._interval_combo.currentIndex()])

    def _poll(self):
        try:
            import OPi.GPIO as GPIO
            for physical, row in self._rows.items():
                row.update_value(GPIO.input(physical))
        except Exception:
            import random
            for row in self._rows.values():
                if random.random() < 0.05:
                    row.update_value(random.randint(0, 1))
