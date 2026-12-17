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

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal


# ── IDs HID conhecidos do bootloader mikroElektronika ────────────────────────
# Ordem: mais provável primeiro (medido no hardware real antes do genérico).
# Importado por core/mikroe_hid_uploader.py e usado em PicHidDetector /
# PicHidActiveScanner para detecção sem hardcoding de um único par.
MIKROE_HID_IDS: list[tuple[int, int]] = [
    (0x2DBC, 0x0001),   # "El Profe Zurco" — VID medido no hardware do usuário (T83)
    (0x1234, 0x0001),   # mikroElektronika oficial
    (0x0001, 0x0001),   # BootProg (Tiago Henrique)
]

# Palavras-chave para fallback por string (case-insensitive, em manufacturer/product)
_HID_KEYWORDS: frozenset[str] = frozenset({"mikro", "bootloader", "zurco"})


def _find_mikroe_hid() -> tuple[int, int]:
    """
    Tenta encontrar o bootloader HID pela lista MIKROE_HID_IDS e,
    se falhar, por string em manufacturer/product.
    Retorna (vid, pid) do dispositivo encontrado, ou (0, 0) se não achar.
    Levanta ImportError se hidapi não estiver instalado.
    """
    import hid as _hid
    for vid, pid in MIKROE_HID_IDS:
        if _hid.enumerate(vid, pid):
            return vid, pid
    for dev in _hid.enumerate():
        mfr = (dev.get("manufacturer_string") or "").lower()
        prd = (dev.get("product_string") or "").lower()
        if any(kw in mfr or kw in prd for kw in _HID_KEYWORDS):
            return dev.get("vendor_id", 0), dev.get("product_id", 0)
    return 0, 0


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
        "firmware": "MicroPython",
    },
    # Raspberry Pi Pico — SDK C/C++ CDC
    "2E8A:000A": {
        "id":       "rpi_pico",
        "label":    "Raspberry Pi Pico",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "C",
        "firmware": "Pico SDK",
    },
    # Raspberry Pi Pico — modo BOOTSEL (aparece como drive USB, não serial)
    "2E8A:0003": {
        "id":       "rpi_pico",
        "label":    "Raspberry Pi Pico (BOOTSEL)",
        "chip":     "RP2040",
        "icon":     "🫐",
        "lang":     "Python",
        "firmware": "BOOTSEL",
    },
    # Raspberry Pi Pico 2 (RP2350) — MicroPython
    "2E8A:000F": {
        "id":       "rpi_pico2",
        "label":    "Raspberry Pi Pico 2",
        "chip":     "RP2350",
        "icon":     "🫐",
        "lang":     "Python",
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
        "firmware": "ESP-IDF / MicroPython",
    },
    # ESP32-S2 — modo USB-OTG nativo
    "303A:0002": {
        "id":       "esp32s3",
        "label":    "ESP32-S2",
        "chip":     "Xtensa LX7",
        "icon":     "⚡",
        "lang":     "C",
        "firmware": "ESP-IDF / MicroPython",
    },
    # ESP32 com CP2102 (adaptador USB-Serial Silicon Labs)
    "10C4:EA60": {
        "id":       "esp32",
        "label":    "ESP32 (CP2102)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "firmware": "ESP-IDF / Arduino",
    },
    # ESP32 com CP2104
    "10C4:EA63": {
        "id":       "esp32",
        "label":    "ESP32 (CP2104)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "firmware": "ESP-IDF / Arduino",
    },
    # ESP32 com FTDI FT232
    "0403:6001": {
        "id":       "esp32",
        "label":    "ESP32 (FTDI)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "firmware": "ESP-IDF / Arduino",
    },
    # ESP32 com CH9102F (WCH) — placas ESP32 mais recentes (DevKitC V4/V1)
    "1A86:55D4": {
        "id":       "esp32",
        "label":    "ESP32 (CH9102F)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "firmware": "ESP-IDF / Arduino",
    },
    # ESP32 com CH340 (WCH) — NodeMCU-32S e devkits genéricos
    # Ambíguo com Arduino Nano clones, mas tratado como ESP32 por padrão.
    "1A86:7523": {
        "id":       "esp32",
        "label":    "ESP32 (CH340)",
        "chip":     "Xtensa LX6",
        "icon":     "⚡",
        "lang":     "C",
        "firmware": "ESP-IDF / Arduino",
    },
    # Arduino Uno (para referência futura)
    "2341:0043": {
        "id":       "arduino_uno",
        "label":    "Arduino Uno",
        "chip":     "ATmega328P",
        "icon":     "🔵",
        "lang":     "C",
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
        "firmware": "Arduino (renesas_uno)",
    },
    # Modo bootloader (1200-bps touch reset ativa este PID temporariamente)
    "2341:0069": {
        "id":       "arduino_r4_wifi",
        "label":    "Arduino UNO R4 WiFi (Bootloader)",
        "chip":     "RA4M1",
        "icon":     "🔵",
        "lang":     "C",
        "firmware": "Bootloader",
    },
    # ── PIC18F4550 — Bootloader USB-uC (johnnydrazzi/USB-uC) ─────────────────
    # VID 04D8 = Microchip Technology  |  PID EB78 = USB-uC (todos os chips)
    # Drive MSD: label "PIC18F4550" (observado) ou "PICX5550" (doc. original)
    # Detectado via PicMsdDetector (não serial)
    "04D8:EB78": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (USB-uC Bootloader)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "firmware": "USB-uC MSD Bootloader",
    },
    # Bootloader HID AN1310 (PID 003F) — bootloader legado anterior
    "04D8:003F": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (HID Bootloader AN1310)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "firmware": "Bootloader HID AN1310",
    },
    # CDC Demo / bootloader CDC genérico Microchip (PID 000A)
    "04D8:000A": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (CDC Bootloader)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "firmware": "Bootloader USB CDC",
    },
    # PICDEM FS USB / aplicação rodando (PID 0000)
    "04D8:0000": {
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (Aplicação)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "firmware": "Aplicação rodando",
    },
    # ── PIC18F4550 — mikroElektronika HID Bootloader ──────────────────────────
    # Estes dispositivos aparecem como USB HID puro — sem porta serial.
    # Detecção via PicHidDetector (hidapi), não via BoardDetector serial.
    # Entradas mantidas aqui como documentação de referência.
    "2DBC:0001": {                          # VID medido no hardware do usuário (T83)
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (mikroBootloader HID — El Profe Zurco)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "firmware": "mikroBootloader HID",
    },
    "1234:0001": {                          # mikroElektronika oficial
        "id":       "pic18f4550",
        "label":    "PIC18F4550 (mikroBootloader HID — oficial)",
        "chip":     "PIC18F4550",
        "icon":     "🔴",
        "lang":     "C",
        "firmware": "mikroBootloader HID",
    },
}


# VID:PID que exigem resolução manual (chip compartilhado entre famílias distintas)
# 1A86:7523 (CH340) foi movido para VID_PID_MAP como ESP32 direto (T25).
# TODO: reavaliar diferenciação CH340 vs Arduino clone se necessário no futuro.
AMBIGUOUS_VID_PID: set[str] = {
    "1A86:7522",  # CH340G — variante; mantido aqui por precaução (sem handler ativo)
}


def _scan_ports() -> tuple[dict[str, dict], dict[str, str]]:
    """
    Escaneia portas seriais USB.
    Retorna:
        known     — { port: {"board": {...}, "port": port, "desc": desc} }
        ambiguous — { port: vid_pid_key } para chips não identificáveis automaticamente
    Retorna ({}, {}) se pyserial não estiver instalado.
    """
    try:
        import serial.tools.list_ports
    except ImportError:
        return {}, {}

    known: dict[str, dict] = {}
    ambiguous: dict[str, str] = {}
    for port in serial.tools.list_ports.comports():
        if port.vid is None or port.pid is None:
            continue
        key = f"{port.vid:04X}:{port.pid:04X}"
        if key in VID_PID_MAP:
            known[port.device] = {
                "board": VID_PID_MAP[key].copy(),
                "port":  port.device,
                "desc":  port.description or "",
            }
        elif key in AMBIGUOUS_VID_PID:
            ambiguous[port.device] = key
    return known, ambiguous


class BoardDetector(QObject):
    """
    Detecta conexão/desconexão de placas via USB.

    Sinais:
        board_connected(board_info, port)     — nova placa identificada
        board_disconnected(board_info)        — placa removida
        scan_done(connected_boards)           — resultado de cada scan
        pyserial_missing()                    — pyserial não instalado
        ambiguous_board_detected(port, key)   — CH340 detectado, aguarda resolução manual
    """

    board_connected          = pyqtSignal(dict, str)   # (board_dict, porta)
    board_disconnected       = pyqtSignal(dict)         # (board_dict)
    scan_done                = pyqtSignal(dict)         # {porta: {...}}
    pyserial_missing         = pyqtSignal()
    ambiguous_board_detected = pyqtSignal(str, str)    # (porta, vid_pid_key)

    POLL_INTERVAL_MS = 2000   # verifica a cada 2 segundos

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer   = QTimer(self)
        self._timer.setInterval(self.POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._current:          dict[str, dict] = {}   # portas identificadas
        self._ambiguous_pending: set[str]        = set()  # CH340s aguardando resolução
        self._has_pyserial: bool | None = None

    # ── API pública ───────────────────────────────────────────────────────────

    def start(self):
        """Inicia polling. Faz um scan imediato antes do primeiro intervalo."""
        self._poll()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def scan_now(self) -> tuple[dict, dict]:
        """Scan síncrono — retorna (known, ambiguous) imediatamente."""
        return _scan_ports()

    def resolve_ambiguous(self, port: str, board: dict):
        """
        Chamado pela UI após o usuário identificar um chip ambíguo (CH340).
        Registra a placa em _current e emite board_connected.
        """
        self._ambiguous_pending.discard(port)
        if port not in self._current:
            info = {"board": board.copy(), "port": port, "desc": "CH340"}
            self._current[port] = info
            self.board_connected.emit(board, port)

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

        found_known, found_ambiguous = _scan_ports()

        # Novas placas identificadas automaticamente
        for port, info in found_known.items():
            if port not in self._current:
                self._current[port] = info
                self.board_connected.emit(info["board"], port)

        # Novos chips ambíguos (não perguntar de novo se já está pendente ou resolvido)
        for port, vid_pid in found_ambiguous.items():
            if port not in self._current and port not in self._ambiguous_pending:
                self._ambiguous_pending.add(port)
                self.ambiguous_board_detected.emit(port, vid_pid)

        # Desconexões: todas as portas não vistas neste scan
        all_found = set(found_known) | set(found_ambiguous)
        for port in list(self._current):
            if port not in all_found:
                info = self._current.pop(port)
                self.board_disconnected.emit(info["board"])

        # Limpeza de pendentes desconectados (sem sinal — nunca foram anunciados)
        for port in list(self._ambiguous_pending):
            if port not in all_found:
                self._ambiguous_pending.discard(port)

        self.scan_done.emit(dict(self._current))


# ── Detector de PIC18F4550 em modo bootloader MSD (USB-uC) ───────────────────

import sys as _sys
import ctypes as _ctypes
import string as _string


class PicMsdDetector(QObject):
    """
    Detecta PIC18F4550 em modo bootloader USB-uC (aparece como pendrive/MSD).

    O bootloader USB-uC (github.com/johnnydrazzi/USB-uC) monta o PIC como drive
    removível com label específico. Faz polling via Windows API a cada 2 s.

    Sinais:
        pic_drive_found(drive_letter)  — ex: "E:"
        pic_drive_lost(drive_letter)

    Labels conhecidos (ajustar conforme firmware compilado — ver Tarefa 27):
        PICBOOT · PIC_BOOT · PIC BOOT · USBUSC · PIC18F4X · USB_MSD
    """

    pic_drive_found = pyqtSignal(str)   # letra do drive (ex: "E:")
    pic_drive_lost  = pyqtSignal(str)

    # Labels do bootloader USB-uC (johnnydrazzi/USB-uC):
    #   "PIC18F4550" — label real observado no hardware do usuario (Tarefa 35)
    #   "PICX5550"   — documentado originalmente; mantido para outras configs
    # Ambos mantidos para cobrir variacoes de firmware sem risco de regressao.
    BOOT_LABELS: frozenset = frozenset({
        "PIC18F4550",                            # label real observado (Tarefa 35)
        "PICX5550",                              # doc. original USB-uC 18F4550
        "PICBOOT", "PIC_BOOT", "PIC BOOT",       # variantes comuns
        "USBUSC", "PIC18F4X", "USB_MSD",         # forks/personalizacoes
    })

    POLL_INTERVAL_MS = 2000

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._detected: dict[str, str] = {}   # drive_letter → volume_label

    def start(self):
        self._poll()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    @property
    def boot_drive(self) -> str:
        """Retorna a letra do drive de boot detectado, ou '' se nenhum."""
        return next(iter(self._detected), "")

    def _poll(self):
        if _sys.platform != "win32":
            return

        kernel32 = _ctypes.windll.kernel32
        drives_mask = kernel32.GetLogicalDrives()
        current: dict[str, str] = {}

        _BOOT_LABELS_UPPER = {lbl.upper() for lbl in self.BOOT_LABELS}

        for i, letter in enumerate(_string.ascii_uppercase):
            if not (drives_mask >> i) & 1:
                continue
            root = f"{letter}:\\"
            dtype = kernel32.GetDriveTypeW(root)
            # DRIVE_REMOVABLE=2 (pendrive típico) ou DRIVE_FIXED=3
            # (USB-uC pode aparecer como qualquer um dependendo da config do Windows)
            if dtype not in (2, 3):
                continue
            label_buf = _ctypes.create_unicode_buffer(256)
            ok = kernel32.GetVolumeInformationW(
                root, label_buf, 256, None, None, None, None, 0
            )
            if not ok:
                continue
            # FAT16 padding: label real é "PICX5550   " — strip() antes de comparar
            label_stripped = label_buf.value.strip()
            if label_stripped.upper() in _BOOT_LABELS_UPPER:
                current[f"{letter}:"] = label_stripped

        for drive, label in current.items():
            if drive not in self._detected:
                self._detected[drive] = label
                self.pic_drive_found.emit(drive)

        for drive in list(self._detected):
            if drive not in current:
                del self._detected[drive]
                self.pic_drive_lost.emit(drive)


# ── Detector de PIC18F4550 em modo bootloader HID mikroElektronika ────────────

class PicHidDetector(QObject):
    """
    Detecta PIC18F4550 com bootloader HID mikroElektronika.

    Testa todos os pares em MIKROE_HID_IDS e, como fallback, enumera todos os
    HID devices procurando por 'mikro', 'bootloader' ou 'zurco' no nome.
    Polling a cada 1 s — janela curta do bootloader exige resposta rápida.

    Sinais:
        pic_hid_found()      — dispositivo HID detectado
        pic_hid_lost()       — dispositivo HID removido
        hid_unavailable(str) — hidapi ausente ou erro (emite uma vez)
    """

    pic_hid_found   = pyqtSignal()
    pic_hid_lost    = pyqtSignal()
    hid_unavailable = pyqtSignal(str)

    POLL_INTERVAL_MS = 500   # janela do bootloader é curta (~5 s)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer         = QTimer(self)
        self._timer.setInterval(self.POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._detected      = False
        self._detected_vid  = 0
        self._detected_pid  = 0
        self._error_emitted = False

    def start(self):
        self._poll()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    @property
    def is_detected(self) -> bool:
        return self._detected

    @property
    def detected_ids(self) -> tuple[int, int]:
        """Retorna (VID, PID) do dispositivo detectado, ou (0, 0) se nenhum."""
        return (self._detected_vid, self._detected_pid)

    def _poll(self):
        try:
            vid, pid = _find_mikroe_hid()
            found = bool(vid)
        except ImportError:
            if not self._error_emitted:
                self._error_emitted = True
                self.hid_unavailable.emit(
                    "hidapi não instalado — execute: pip install hidapi\n"
                    "  Sem isso, o bootloader HID mikroElektronika não será detectado."
                )
            found = False
            vid = pid = 0
        except Exception as exc:
            if not self._error_emitted:
                self._error_emitted = True
                self.hid_unavailable.emit(f"Erro na detecção HID: {exc}")
            found = False
            vid = pid = 0

        if found and not self._detected:
            self._detected     = True
            self._detected_vid = vid
            self._detected_pid = pid
            self._error_emitted = False
            self.pic_hid_found.emit()
        elif not found and self._detected:
            self._detected     = False
            self._detected_vid = 0
            self._detected_pid = 0
            self.pic_hid_lost.emit()


class PicHidActiveScanner(QThread):
    """
    Varredura ativa do bootloader HID mikroElektronika: tenta N vezes com
    intervalo fixo, emitindo progresso a cada tentativa.

    Testa todos os pares em MIKROE_HID_IDS e faz fallback por string.
    Necessário porque o bootloader enumera por janela curta após o reset.

    Sinais:
        progress(int, int)  — (tentativa_atual, total_tentativas)
        found()             — dispositivo detectado
        found_ids(int, int) — VID/PID do dispositivo encontrado
        timed_out()         — esgotou as tentativas sem detectar
    """

    progress  = pyqtSignal(int, int)
    found     = pyqtSignal()
    found_ids = pyqtSignal(int, int)
    timed_out = pyqtSignal()

    def __init__(self, max_attempts: int = 15, interval_ms: int = 500, parent=None):
        super().__init__(parent)
        self._max      = max_attempts
        self._interval = interval_ms

    def run(self):
        try:
            for i in range(1, self._max + 1):
                self.progress.emit(i, self._max)
                vid, pid = _find_mikroe_hid()
                if vid:
                    self.found.emit()
                    self.found_ids.emit(vid, pid)
                    return
                if i < self._max:
                    self.msleep(self._interval)
        except ImportError:
            pass

        self.timed_out.emit()
