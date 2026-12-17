# oled_lobo.py — OLED I2C 128x64 (SH1106 / SSD1306) para MicroPython (Pico, ESP32)
# Versão MicroPython da biblioteca oled_sh1106 do PIC: mesma fonte, mesmo ícone LOBO.
#
#   from machine import I2C, Pin
#   from oled_lobo import OledLobo, LOBO
#
#   i2c = I2C(0, sda=Pin(0), scl=Pin(1), freq=400000)   # Pico: GP0/GP1
#   oled = OledLobo(i2c)
#   if oled.iniciar():
#       oled.icone(1, 0, LOBO)
#       oled.texto_grande(2, 56, "LOBO")
#       oled.texto(6, 56, "Olá! 25°C")
#
# Coordenadas: 8 PÁGINAS (linhas de 8 px, 0..7) x 128 COLUNAS.
# Sem framebuffer: cada desenho substitui a área onde é escrito.

from oled_lobo_dados import FONTE, FONTE_ASCII, UTF8, ICONE_LOBO, ICONE_LOBO_P

LOBO = 0
LOBO_P = 1

_LARGURA = 128
_PAGINAS = 8
_ICONES = (ICONE_LOBO, ICONE_LOBO_P)


class OledLobo:
    def __init__(self, i2c, endereco=0x3C, sh1106=True):
        self._i2c = i2c
        self._end = endereco
        self._sh1106 = sh1106
        self._col_offset = 2 if sh1106 else 0

    # ── I2C ────────────────────────────────────────────────────────────────
    def _cmd(self, *cmds):
        for c in cmds:
            self._i2c.writeto(self._end, bytes((0x00, c)))

    def _dados(self, buf):
        # blocos de 32 bytes: cabe em qualquer driver I2C
        for i in range(0, len(buf), 32):
            self._i2c.writeto(self._end, b"\x40" + bytes(buf[i:i + 32]))

    def _cursor(self, pagina, coluna):
        col = coluna + self._col_offset
        self._cmd(0xB0 | (pagina & 7), col & 0x0F, 0x10 | ((col >> 4) & 0x0F))

    def conectado(self):
        try:
            return self._end in self._i2c.scan()
        except OSError:
            return False

    def iniciar(self):
        if not self.conectado():
            return False
        self._cmd(0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40)
        if self._sh1106:
            self._cmd(0xAD, 0x8B)                 # DC-DC (SH1106)
        else:
            self._cmd(0x8D, 0x14, 0x20, 0x02)     # charge pump + modo página
        self._cmd(0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x80, 0xD9, 0x22, 0xDB, 0x35, 0xA4, 0xA6)
        self.limpar()
        self.ligar()
        return True

    def ligar(self):
        self._cmd(0xAF)

    def desligar(self):
        self._cmd(0xAE)

    def contraste(self, nivel):
        self._cmd(0x81, nivel & 0xFF)

    def inverter(self, inverter):
        self._cmd(0xA7 if inverter else 0xA6)

    # ── Limpeza ────────────────────────────────────────────────────────────
    def limpar_pagina(self, pagina):
        self._cmd(0xB0 | (pagina & 7), 0x00, 0x10)
        self._dados(bytes(_LARGURA + 2 * self._col_offset))

    def limpar(self):
        for p in range(_PAGINAS):
            self.limpar_pagina(p)

    def limpar_area(self, pagina, coluna, largura, paginas):
        largura = min(largura, _LARGURA - coluna)
        for p in range(pagina, min(pagina + paginas, _PAGINAS)):
            self._cursor(p, coluna)
            self._dados(bytes(largura))

    # ── Texto ──────────────────────────────────────────────────────────────
    @staticmethod
    def _glifos(texto):
        """Índices dos glifos; aceita str (UTF-8) ou bytes. Desconhecido = '?'."""
        if isinstance(texto, str):
            texto = texto.encode("utf-8")
        interrog = ord("?") - 0x20
        out = []
        i, n = 0, len(texto)
        while i < n:
            c = texto[i]
            if 0x20 <= c <= 0x7E:
                out.append(c - 0x20)
                i += 1
            elif c in (0xC2, 0xC3) and i + 1 < n:
                out.append(UTF8.get((c, texto[i + 1]), interrog))
                i += 2
            elif c >= 0xC0:
                i += 1
                while i < n and 0x80 <= texto[i] <= 0xBF:
                    i += 1
                out.append(interrog)
            else:
                out.append(interrog)
                i += 1
        return out

    def largura_texto(self, texto):
        return len(self._glifos(texto)) * 6

    def largura_texto_grande(self, texto):
        return len(self._glifos(texto)) * 12

    def texto(self, pagina, coluna, texto):
        if pagina >= _PAGINAS:
            return
        buf = bytearray()
        for g in self._glifos(texto)[:(_LARGURA - coluna) // 6]:
            buf += FONTE[g * 5:g * 5 + 5]
            buf.append(0)
        self._cursor(pagina, coluna)
        self._dados(buf)

    def texto_centro(self, pagina, texto):
        w = self.largura_texto(texto)
        self.texto(pagina, (_LARGURA - w) // 2 if w < _LARGURA else 0, texto)

    def numero(self, pagina, coluna, valor):
        self.texto(pagina, coluna, str(int(valor)))

    @staticmethod
    def _escala2(b):
        r = 0
        for bit in range(8):
            if b & (1 << bit):
                r |= 3 << (bit * 2)
        return r & 0xFF, r >> 8

    def texto_grande(self, pagina, coluna, texto):
        if pagina + 1 >= _PAGINAS:
            return
        cima, baixo = bytearray(), bytearray()
        for g in self._glifos(texto)[:(_LARGURA - coluna) // 12]:
            for b in FONTE[g * 5:g * 5 + 5]:
                metade_cima, metade_baixo = self._escala2(b)
                cima += bytes((metade_cima, metade_cima))
                baixo += bytes((metade_baixo, metade_baixo))
            cima += b"\x00\x00"
            baixo += b"\x00\x00"
        self._cursor(pagina, coluna)
        self._dados(cima)
        self._cursor(pagina + 1, coluna)
        self._dados(baixo)

    def texto_grande_centro(self, pagina, texto):
        w = self.largura_texto_grande(texto)
        self.texto_grande(pagina, (_LARGURA - w) // 2 if w < _LARGURA else 0, texto)

    # ── Ícones e desenho ───────────────────────────────────────────────────
    def bitmap(self, pagina, coluna, largura, paginas, bmp):
        vis = min(largura, _LARGURA - coluna)
        for p in range(paginas):
            if pagina + p >= _PAGINAS:
                break
            self._cursor(pagina + p, coluna)
            self._dados(bmp[p * largura:p * largura + vis])

    def icone(self, pagina, coluna, icone):
        largura, paginas, bmp = _ICONES[icone]
        self.bitmap(pagina, coluna, largura, paginas, bmp)

    def linha_h(self, pagina, coluna, largura, linha):
        if pagina >= _PAGINAS:
            return
        self._cursor(pagina, coluna)
        self._dados(bytes([1 << (linha & 7)]) * min(largura, _LARGURA - coluna))
