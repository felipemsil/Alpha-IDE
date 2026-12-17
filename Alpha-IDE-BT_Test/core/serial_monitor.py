"""
core/serial_monitor.py — Thread de leitura de porta serial via pyserial.
Emite sinais para o widget da UI sem bloquear o event loop.
"""
from PyQt6.QtCore import QThread, pyqtSignal


class SerialReaderThread(QThread):
    data_received  = pyqtSignal(str)    # linha recebida da placa
    error_occurred = pyqtSignal(str)    # erro de abertura ou leitura
    connected_ok   = pyqtSignal(str, int)  # (porta, baud) ao conectar com sucesso

    def __init__(self, port: str, baud: int, parent=None):
        super().__init__(parent)
        self._port    = port
        self._baud    = baud
        self._running = False
        self._ser     = None

    # ── Loop de leitura (roda no worker thread) ───────────────────────────────

    def run(self):
        try:
            import serial
        except ImportError:
            self.error_occurred.emit(
                "pyserial não instalado. Execute: pip install pyserial"
            )
            return

        try:
            # timeout=0.2: readline() retorna b"" após 200ms sem dados,
            # permitindo verificar _running regularmente.
            self._ser = serial.Serial(self._port, self._baud, timeout=0.2)
        except Exception as exc:
            self.error_occurred.emit(f"Não foi possível abrir {self._port}: {exc}")
            return

        self.connected_ok.emit(self._port, self._baud)
        self._running = True

        while self._running:
            try:
                raw = self._ser.readline()
                if raw:
                    text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if text:
                        self.data_received.emit(text)
            except Exception as exc:
                if self._running:
                    self.error_occurred.emit(f"Erro de leitura: {exc}")
                break

        try:
            self._ser.close()
        except Exception:
            pass
        self._ser = None
        self._running = False

    # ── API pública (chamada do thread principal) ─────────────────────────────

    def stop_reading(self):
        """Para a leitura e fecha a porta. Seguro chamar do thread principal."""
        self._running = False
        if self._ser:
            try:
                self._ser.close()   # força readline() a lançar exceção → thread sai
            except Exception:
                pass

    def send_bytes(self, data: bytes):
        """Envia bytes para a porta serial."""
        if self._ser and self._ser.is_open:
            try:
                self._ser.write(data)
            except Exception as exc:
                self.error_occurred.emit(f"Erro ao enviar: {exc}")
