"""
ui/serial_monitor_widget.py — Widget de monitor serial com toolbar e área de log.
Substitui o TerminalOutput passivo na aba "Saída Serial" do BottomPanel.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QLineEdit, QComboBox,
)
from PyQt6.QtCore import Qt, QSettings, pyqtSlot, pyqtSignal

from core.theme import ACCENT, BG_TOPBAR, TEXT_MUTED
from ui.bottom_panel import TerminalOutput


class SerialMonitorWidget(QWidget):
    """
    Monitor serial interativo.
    - Toolbar: campo de porta, seletor de baud rate, botão Conectar/Desconectar, Limpar.
    - Área de exibição: TerminalOutput colorizado.
    - Barra de envio: campo de texto + botão Enviar.

    Fluxo manual (sem auto-connect): o usuário preenche a porta (ou ela é preenchida
    automaticamente via set_port() quando a placa é detectada), escolhe o baud rate
    e clica em "Conectar". Isso evita conflito de porta logo após um upload.
    """

    line_received = pyqtSignal(str)   # cada linha recebida (alimenta o Plotter)

    BAUDS = ["300", "1200", "2400", "4800", "9600",
             "19200", "38400", "57600", "115200", "230400"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread   = None
        self._settings = QSettings("OrangePiGPIO", "IDE")
        self._build()

    # ── Construção da UI ──────────────────────────────────────────────────────

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._output = TerminalOutput()
        self._output.log(
            "Monitor serial — configure a porta e clique 'Conectar'.", "muted"
        )
        root.addWidget(self._build_toolbar())
        root.addWidget(self._output, 1)
        root.addWidget(self._build_send_bar())

        # Carrega configurações salvas
        self._port_edit.setText(self._settings.value("serial/port", ""))
        saved_baud = str(self._settings.value("serial/baud", 9600))
        idx = self._baud_combo.findText(saved_baud)
        if idx >= 0:
            self._baud_combo.setCurrentIndex(idx)

    def _build_toolbar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(30)
        bar.setStyleSheet(
            f"background: {BG_TOPBAR}; border-bottom: 1px solid #1e1e1e;"
        )
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(6)

        lbl_port = QLabel("Porta:")
        lbl_port.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")

        self._port_edit = QLineEdit()
        self._port_edit.setFixedWidth(110)
        self._port_edit.setPlaceholderText("COM3 / /dev/ttyUSB0")
        self._port_edit.setStyleSheet(
            "background:#111; color:#ddd; border:1px solid #333;"
            "border-radius:3px; padding:2px 6px; font-size:11px;"
        )

        lbl_baud = QLabel("Baud:")
        lbl_baud.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")

        self._baud_combo = QComboBox()
        self._baud_combo.addItems(self.BAUDS)
        self._baud_combo.setCurrentText("9600")
        self._baud_combo.setFixedWidth(80)
        self._baud_combo.setStyleSheet(
            "QComboBox{background:#111;color:#ddd;border:1px solid #333;"
            "border-radius:3px;padding:2px 4px;font-size:11px;}"
            "QComboBox::drop-down{border:none;}"
            "QComboBox QAbstractItemView{background:#1e1e1e;color:#ddd;}"
        )

        self._btn_connect = QPushButton("● Conectar")
        self._btn_connect.setCheckable(True)
        self._btn_connect.setFixedHeight(22)
        self._btn_connect.setStyleSheet(
            "QPushButton{background:#1a3a1a;color:#6dba6d;border:none;"
            "border-radius:3px;padding:0 10px;font-size:11px;}"
            "QPushButton:hover{background:#1e4a1e;}"
            "QPushButton:checked{background:#3a1a1a;color:#e07070;}"
            "QPushButton:checked:hover{background:#4a1e1e;}"
        )
        self._btn_connect.clicked.connect(self._toggle_connect)

        btn_clear = QPushButton("Limpar")
        btn_clear.setFixedHeight(22)
        btn_clear.setStyleSheet(
            "QPushButton{background:#222;color:#888;border:none;"
            "border-radius:3px;padding:0 8px;font-size:11px;}"
            "QPushButton:hover{background:#333;color:#bbb;}"
        )
        btn_clear.clicked.connect(self._output.clear)

        lay.addWidget(lbl_port)
        lay.addWidget(self._port_edit)
        lay.addWidget(lbl_baud)
        lay.addWidget(self._baud_combo)
        lay.addWidget(self._btn_connect)
        lay.addWidget(btn_clear)
        lay.addStretch(1)
        return bar

    def _build_send_bar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(30)
        bar.setStyleSheet(
            f"background: {BG_TOPBAR}; border-top: 1px solid #1e1e1e;"
        )
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(6)

        self._send_edit = QLineEdit()
        self._send_edit.setPlaceholderText("Enviar mensagem para a placa...")
        self._send_edit.setStyleSheet(
            "background:#111; color:#ddd; border:1px solid #333;"
            "border-radius:3px; padding:2px 6px; font-size:11px;"
        )
        self._send_edit.returnPressed.connect(self._send_data)

        btn_send = QPushButton("Enviar")
        btn_send.setFixedWidth(60)
        btn_send.setFixedHeight(22)
        btn_send.setStyleSheet(
            "QPushButton{background:#1a2a3a;color:#5aaaee;border:none;"
            "border-radius:3px;padding:0 8px;font-size:11px;}"
            "QPushButton:hover{background:#1e3a4a;}"
        )
        btn_send.clicked.connect(self._send_data)

        lay.addWidget(self._send_edit)
        lay.addWidget(btn_send)
        return bar

    # ── API pública ───────────────────────────────────────────────────────────

    def set_port(self, port: str, baud: int = None):
        """
        Atualiza o campo de porta quando uma placa é detectada automaticamente.
        Não inicia a leitura — usuário deve clicar em Conectar.
        """
        if port:
            self._port_edit.setText(port)
        if baud is not None:
            idx = self._baud_combo.findText(str(baud))
            if idx >= 0:
                self._baud_combo.setCurrentIndex(idx)

    def stop_monitor(self):
        """Para a leitura serial (ex: quando a placa é desconectada)."""
        if self._is_connected():
            self._stop_reading()
            self._btn_connect.setChecked(False)
            self._update_btn_label()

    def connected_port(self) -> str:
        """Porta atualmente aberta, ou '' se desconectado."""
        return self._thread._port if self._is_connected() else ""

    def append_line(self, line: str):
        """Exibe uma linha de dados seriais (chamado por log_serial no BottomPanel)."""
        self._output.log(line, "info")

    # ── Controle de conexão ───────────────────────────────────────────────────

    def _is_connected(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def _toggle_connect(self, checked: bool):
        if checked:
            self._start_reading()
        else:
            self._stop_reading()
        self._update_btn_label()

    def _update_btn_label(self):
        if self._btn_connect.isChecked():
            self._btn_connect.setText("■ Desconectar")
        else:
            self._btn_connect.setText("● Conectar")

    def _start_reading(self):
        from core.serial_monitor import SerialReaderThread

        port = self._port_edit.text().strip()
        baud = int(self._baud_combo.currentText())

        if not port:
            self._output.log(
                "Porta não configurada. Insira a porta (ex: COM3 ou /dev/ttyUSB0).",
                "warn",
            )
            self._btn_connect.setChecked(False)
            return

        if self._thread and self._thread.isRunning():
            self._thread.stop_reading()
            self._thread.wait(1000)

        self._thread = SerialReaderThread(port, baud, self)
        self._thread.data_received.connect(self._on_data)
        self._thread.error_occurred.connect(self._on_error)
        self._thread.connected_ok.connect(self._on_connected)
        self._thread.finished.connect(self._on_thread_finished)
        self._thread.start()

        self._output.log(f"Conectando a {port} @ {baud} bps...", "muted")

        # Persiste a configuração para uso futuro
        self._settings.setValue("serial/port", port)
        self._settings.setValue("serial/baud", baud)

    def _stop_reading(self):
        if self._thread and self._thread.isRunning():
            self._thread.stop_reading()
            self._thread.wait(2000)
        self._output.log("Desconectado.", "muted")

    # ── Slots ─────────────────────────────────────────────────────────────────

    @pyqtSlot(str)
    def _on_data(self, line: str):
        self._output.log(line, "info")
        self.line_received.emit(line)

    @pyqtSlot(str)
    def _on_error(self, msg: str):
        self._output.log(msg, "err")
        self._btn_connect.setChecked(False)
        self._update_btn_label()

    @pyqtSlot(str, int)
    def _on_connected(self, port: str, baud: int):
        self._output.log(f"✓ Conectado: {port} @ {baud} bps", "ok")
        self._btn_connect.setChecked(True)
        self._update_btn_label()

    @pyqtSlot()
    def _on_thread_finished(self):
        self._btn_connect.setChecked(False)
        self._update_btn_label()

    def _send_data(self):
        text = self._send_edit.text()
        if not text or not self._is_connected():
            return
        self._thread.send_bytes((text + "\n").encode("utf-8", errors="replace"))
        self._output.log(f"> {text}", "prompt")
        self._send_edit.clear()
