"""Wrapper hidapi genérico (Windows/macOS/FreeBSD)."""
import time

RETRY_INTERVAL = 0.2

# Tempo máximo esperando uma resposta do bootloader. Sem isso, h.read()
# bloqueia para sempre se o firmware ignorar um comando (thread travada).
READ_TIMEOUT_MS = 5000


class HidApiWrapper:
    def __init__(self, h, read_timeout_ms: int = READ_TIMEOUT_MS):
        self.h = h
        self.read_timeout_ms = read_timeout_ms

    def write(self, buff):
        self.h.write(bytearray(buff))

    def read(self, max_length):
        data = self.h.read(max_length, self.read_timeout_ms)
        if not data:
            raise IOError(
                f'bootloader não respondeu em {self.read_timeout_ms / 1000:.0f}s'
            )
        return bytes(bytearray(data))


def open_dev(vendor, product, timeout_s=10.0):
    """Abre o dispositivo HID com VID/PID especificados.
    Aguarda até timeout_s segundos; lança IOError se não encontrar.
    """
    import hid
    h = hid.device()
    deadline = time.monotonic() + timeout_s if timeout_s is not None else None
    while True:
        try:
            h.open(vendor, product)
            break
        except (IOError, OSError):
            pass
        if deadline is not None and time.monotonic() > deadline:
            raise IOError(
                f'Dispositivo HID {vendor:04X}:{product:04X} não encontrado '
                f'após {timeout_s:.0f}s'
            )
        time.sleep(RETRY_INTERVAL)
    h.set_nonblocking(False)
    return HidApiWrapper(h)
