"""
core/board_detector.py — Detecção automática de placas via USB (VID:PID).

Usa pyserial para listar portas seriais e identifica placas conhecidas
pelo par VID:PID. Roda polling em QTimer sem bloquear a UI.

Uso:
    detector = BoardDetector()
    detector.board_connected.connect(lambda b, p: print(b["label"], p))
    detector.board_disconnected.connect(lambda b: print("removido", b["label"]))
    detector.start()   # inicia polling a cada 2s
    detector.stop()    # para

Adicionar nova placa: inserir entrada em VID_PID_MAP.
"""

from PyQt6.QtCore import QObject, QTimer, pyqtSignal


# ── Mapa VID:PID → informação da placa ───────────────────────────────────────
# Formato da chave: "VVVV:PPPP" em maiúsculas (4 hex cada)
VID_PID_MAP: dict[str, dict] = {
    # Raspberry Pi Pico (RP2040) — MicroPython CDC
    "2E8A:0005": {
        "id":       "rpi_pico",
        "label":    "Raspberry Pi Pico",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "Python",
        "gpio_map": False,
        "firmware": "MicroPython",
    },
    # Raspberry Pi Pico — SDK C/C++ CDC
    "2E8A:000A": {
        "id":       "rpi_pico",
        "label":    "Raspberry Pi Pico",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Pico SDK",
    },
    # Raspberry Pi Pico — modo BOOTSEL (aparece como drive USB, não serial)
    "2E8A:0003": {
        "id":       "rpi_pico",
        "label":    "Raspberry Pi Pico (BOOTSEL)",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "Python",
        "gpio_map": False,
        "firmware": "BOOTSEL",
    },
    # Raspberry Pi Pico 2 (RP2350) — MicroPython
    "2E8A:000F": {
        "id":       "rpi_pico2",
        "label":    "Raspberry Pi Pico 2",
        "chip":     "RP2350",
        "icon":     "🫐",
        "lang":     "Python",
        "gpio_map": False,
        "firmware": "MicroPython",
    },
    # ── ESP32 — Espressif (VID oficial: 303A) ────────────────────────────────
    # ESP32-S3 / C3 / C6 / H2 — USB-JTAG/Serial embutido (mais comum em DevKits modernos)
    "303A:1001": {
        "id":       "esp32s3",
        "label":    "ESP32 (USB-JTAG)",
        "chip":     "ESP32-S3/C3/C6",
        "icon":     "⚡",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "ESP-IDF / MicroPython",
    },
    # ESP32-S2 — modo USB-OTG nativo
    "303A:0002": {
        "id":       "esp32s3",
        "label":    "ESP32-S2",
        "chip":     "Xtensa LX7",
        "icon":     "⚡",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "ESP-IDF / MicroPython",
    },
    # ESP32 clássico + ESP32-S2/S3 com adaptador CH340 externo
    # (compartilhado com Orange Pi — diferenciado pela descrição)
    # 1A86:7523 já mapeado como Orange Pi; ESP32 com CH340 cai aqui
    # ESP32 com CP2102 (adaptador USB-Serial Silicon Labs)
    "10C4:EA60": {
        "id":       "esp32",
        "label":    "ESP32 (CP2102)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "ESP-IDF / Arduino",
    },
    # ESP32 com CP2104
    "10C4:EA63": {
        "id":       "esp32",
        "label":    "ESP32 (CP2104)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "ESP-IDF / Arduino",
    },
    # ESP32 com FTDI FT232
    "0403:6001": {
        "id":       "esp32",
        "label":    "ESP32 (FTDI)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "ESP-IDF / Arduino",
    },
    # Raspberry Pi Pico W — MicroPython
    "2E8A:0005": {
        "id":       "rpi_pico_w",
        "label":    "Raspberry Pi Pico W",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "Python",
        "gpio_map": False,
        "firmware": "MicroPython",
    },
    # Orange Pi — aparece como CH340/CP210x quando conectado via USB-serial
    # VID:PID varia conforme o adaptador; os mais comuns:
    "1A86:7523": {
        "id":       "orangepi4pro",
        "label":    "Orange Pi (CH340)",
        "chip":     "RK3399",
        "icon":     "🟠",
        "lang":     "Python",
        "gpio_map": True,
        "firmware": "Linux",
    },
    "10C4:EA60": {
        "id":       "orangepi4pro",
        "label":    "Orange Pi (CP2102)",
        "chip":     "RK3399",
        "icon":     "🟠",
        "lang":     "Python",
        "gpio_map": True,
        "firmware": "Linux",
    },
    # Arduino Uno (para referência futura)
    "2341:0043": {
        "id":       "arduino_uno",
        "label":    "Arduino Uno",
        "chip":     "ATmega328P",
        "icon":     "🔵",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Arduino",
    },
    # ── Arduino UNO R4 WiFi ───────────────────────────────────────────────────
    # Modo normal (sketch em execução) — USB-CDC via ESP32-S3
    "2341:1002": {
        "id":       "arduino_r4_wifi",
        "label":    "Arduino UNO R4 WiFi",
        "chip":     "RA4M1 + ESP32-S3",
        "icon":     "🔵",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Arduino (renesas_uno)",
    },
    # Modo bootloader (1200-bps touch reset ativa este PID temporariamente)
    "2341:0069": {
        "id":       "arduino_r4_wifi",
        "label":    "Arduino UNO R4 WiFi (Bootloader)",
        "chip":     "RA4M1",
        "icon":     "🔵",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Bootloader",
    },
    # ── PIC18F4550 — Microchip USB CDC Bootloader ─────────────────────────────
    # VID 04D8 = Microchip Technology
    # PID 000A = CDC Demo / Bootloader (valor mais comum; ajustar se o seu for diferente)
    "04D8:000A": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (Bootloader USB)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Bootloader USB CDC",
    },
    # Microchip CDC genérico (AN1310 / outros bootloaders HID)
    "04D8:003F": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (HID Bootloader)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Bootloader HID AN1310",
    },
    # Microchip PICDEM FS USB / PIC18F4550 modo aplicação
    "04D8:0000": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (Aplicação)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "gpio_map": False,
        "firmware": "Aplicação rodando",
    },
}


def _scan_ports() -> dict[str, dict]:
    """
    Escaneia portas seriais USB e retorna dict:
      { "COM3": {"board": {...}, "port": "COM3"}, ... }
    Apenas portas que correspondem a VID_PID_MAP são incluídas.
    Retorna {} se pyserial não estiver instalado.
    """
    try:
        import serial.tools.list_ports
    except ImportError:
        return {}

    found = {}
    for port in serial.tools.list_ports.comports():
        if port.vid is None or port.pid is None:
            continue
        key = f"{port.vid:04X}:{port.pid:04X}"
        if key in VID_PID_MAP:
            found[port.device] = {
                "board": VID_PID_MAP[key].copy(),
                "port":  port.device,
                "desc":  port.description or "",
            }
    return found


class BoardDetector(QObject):
    """
    Detecta conexão/desconexão de placas via USB.

    Sinais:
        board_connected(board_info, port)   — nova placa detectada
        board_disconnected(board_info)      — placa removida
        scan_done(connected_boards)         — resultado de cada scan
        pyserial_missing()                  — pyserial não instalado
    """

    board_connected    = pyqtSignal(dict, str)   # (board_dict, porta)
    board_disconnected = pyqtSignal(dict)         # (board_dict)
    scan_done          = pyqtSignal(dict)         # {porta: {...}}
    pyserial_missing   = pyqtSignal()

    POLL_INTERVAL_MS = 2000   # verifica a cada 2 segundos

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer   = QTimer(self)
        self._timer.setInterval(self.POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._current: dict[str, dict] = {}   # portas atualmente conhecidas
        self._has_pyserial: bool | None = None

    # ── API pública ───────────────────────────────────────────────────────────

    def start(self):
        """Inicia polling. Faz um scan imediato antes do primeiro intervalo."""
        self._poll()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def scan_now(self) -> dict:
        """Scan síncrono — retorna o resultado imediatamente."""
        return _scan_ports()

    @property
    def connected_boards(self) -> dict:
        return dict(self._current)

    # ── Polling interno ───────────────────────────────────────────────────────

    def _poll(self):
        try:
            import serial.tools.list_ports  # noqa — só para testar disponibilidade
            self._has_pyserial = True
        except ImportError:
            if self._has_pyserial is not False:
                self._has_pyserial = False
                self.pyserial_missing.emit()
            return

        found = _scan_ports()

        # Detecta novas conexões
        for port, info in found.items():
            if port not in self._current:
                self._current[port] = info
                self.board_connected.emit(info["board"], port)

        # Detecta desconexões
        removed = [p for p in self._current if p not in found]
        for port in removed:
            info = self._current.pop(port)
            self.board_disconnected.emit(info["board"])

        self.scan_done.emit(dict(self._current))
