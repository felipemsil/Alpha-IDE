// OledLobo.cpp — veja OledLobo.h
#include "OledLobo.h"
#include "OledLobo_dados.h"

#define LARGURA  128
#define PAGINAS  8

OledLobo::OledLobo(uint8_t endereco, bool sh1106, TwoWire &wire)
  : _wire(wire), _endereco(endereco), _sh1106(sh1106) {}

// ── I2C ─────────────────────────────────────────────────────────────────────
void OledLobo::cmd(uint8_t c) {
  _wire.beginTransmission(_endereco);
  _wire.write((uint8_t)0x00);                  // próximo byte = comando
  _wire.write(c);
  _wire.endTransmission();
}

// Dados em blocos de 16 bytes: cabe no buffer I2C de qualquer placa
void OledLobo::dadosFlush() {
  if (!_n) return;
  _wire.beginTransmission(_endereco);
  _wire.write((uint8_t)0x40);                  // bytes seguintes = pixels
  _wire.write(_buf, _n);
  _wire.endTransmission();
  _n = 0;
}

void OledLobo::dadosByte(uint8_t b) {
  _buf[_n++] = b;
  if (_n == sizeof(_buf)) dadosFlush();
}

void OledLobo::dados(const uint8_t *buf, uint8_t n) {
  for (uint8_t i = 0; i < n; i++) dadosByte(buf[i]);
  dadosFlush();
}

void OledLobo::cursor(uint8_t pagina, uint8_t coluna) {
  uint8_t col = coluna + (_sh1106 ? 2 : 0);
  cmd(0xB0 | (pagina & 0x07));
  cmd(0x00 | (col & 0x0F));
  cmd(0x10 | ((col >> 4) & 0x0F));
}

bool OledLobo::conectado() {
  _wire.beginTransmission(_endereco);
  return _wire.endTransmission() == 0;
}

bool OledLobo::iniciar() {
  delay(100);
  if (!conectado()) {
    delay(200);
    if (!conectado()) return false;
  }
  cmd(0xAE);
  cmd(0xD5); cmd(0x80);
  cmd(0xA8); cmd(0x3F);
  cmd(0xD3); cmd(0x00);
  cmd(0x40);
  if (_sh1106) { cmd(0xAD); cmd(0x8B); }            // DC-DC (SH1106)
  else         { cmd(0x8D); cmd(0x14); cmd(0x20); cmd(0x02); }  // charge pump + modo página
  cmd(0xA1);
  cmd(0xC8);
  cmd(0xDA); cmd(0x12);
  cmd(0x81); cmd(0x80);
  cmd(0xD9); cmd(0x22);
  cmd(0xDB); cmd(0x35);
  cmd(0xA4);
  cmd(0xA6);
  limpar();
  ligar();
  return true;
}

void OledLobo::ligar()                   { cmd(0xAF); delay(100); }
void OledLobo::desligar()                { cmd(0xAE); }
void OledLobo::contraste(uint8_t nivel)  { cmd(0x81); cmd(nivel); }
void OledLobo::inverter(bool inv)        { cmd(inv ? 0xA7 : 0xA6); }

// ── Limpeza ─────────────────────────────────────────────────────────────────
void OledLobo::limparPagina(uint8_t pagina) {
  cmd(0xB0 | (pagina & 0x07));
  cmd(0x00);
  cmd(0x10);
  uint8_t total = LARGURA + (_sh1106 ? 4 : 0);
  for (uint8_t x = 0; x < total; x++) dadosByte(0x00);
  dadosFlush();
}

void OledLobo::limpar() {
  for (uint8_t p = 0; p < PAGINAS; p++) limparPagina(p);
}

void OledLobo::limparArea(uint8_t pagina, uint8_t coluna, uint8_t largura, uint8_t paginas) {
  for (uint8_t p = 0; p < paginas && pagina + p < PAGINAS; p++) {
    cursor(pagina + p, coluna);
    for (uint8_t x = 0; x < largura && coluna + x < LARGURA; x++) dadosByte(0x00);
    dadosFlush();
  }
}

// ── Fonte ───────────────────────────────────────────────────────────────────
uint8_t OledLobo::proximoGlifo(const uint8_t **pp) {
  const uint8_t *t = *pp;
  uint8_t c = t[0];
  if (c >= 0x20 && c <= 0x7E) { *pp = t + 1; return c - 0x20; }
  if ((c == 0xC2 || c == 0xC3) && t[1] >= 0x80 && t[1] <= 0xBF) {
    *pp = t + 2;
    for (uint8_t k = 0; k < OLEDLOBO_UTF8_TOTAL; k++) {
      if (pgm_read_byte(&OLEDLOBO_UTF8[k][0]) == c && pgm_read_byte(&OLEDLOBO_UTF8[k][1]) == t[1]) {
        return pgm_read_byte(&OLEDLOBO_UTF8[k][2]);
      }
    }
    return '?' - 0x20;
  }
  if (c >= 0xC0) {                               // outra sequência UTF-8: pula
    t++;
    while (*t >= 0x80 && *t <= 0xBF) t++;
    *pp = t;
  } else {
    *pp = t + 1;
  }
  return '?' - 0x20;
}

uint8_t OledLobo::contaCaracteres(const char *texto) {
  const uint8_t *t = (const uint8_t *)texto;
  uint8_t n = 0;
  while (*t) { proximoGlifo(&t); n++; }
  return n;
}

uint8_t OledLobo::larguraTexto(const char *texto)       { return contaCaracteres(texto) * 6; }
uint8_t OledLobo::larguraTextoGrande(const char *texto) { return contaCaracteres(texto) * 12; }

void OledLobo::texto(uint8_t pagina, uint8_t coluna, const char *texto) {
  if (pagina >= PAGINAS) return;
  const uint8_t *t = (const uint8_t *)texto;
  uint16_t x = coluna;
  cursor(pagina, coluna);
  while (*t && x + 6 <= LARGURA) {
    uint8_t g = proximoGlifo(&t);
    for (uint8_t i = 0; i < 5; i++) dadosByte(pgm_read_byte(&OLEDLOBO_FONTE[g][i]));
    dadosByte(0x00);
    x += 6;
  }
  dadosFlush();
}

void OledLobo::textoCentro(uint8_t pagina, const char *t) {
  uint8_t w = larguraTexto(t);
  texto(pagina, w < LARGURA ? (LARGURA - w) / 2 : 0, t);
}

void OledLobo::numero(uint8_t pagina, uint8_t coluna, long valor) {
  char buf[12];
  ltoa(valor, buf, 10);
  texto(pagina, coluna, buf);
}

static uint8_t escala2(uint8_t b, uint8_t metade) {
  uint16_t r = 0;
  for (uint8_t bit = 0; bit < 8; bit++) {
    if (b & (1U << bit)) r |= (uint16_t)(3U << (bit * 2));
  }
  return metade ? (uint8_t)(r >> 8) : (uint8_t)(r & 0xFF);
}

void OledLobo::textoGrande(uint8_t pagina, uint8_t coluna, const char *texto) {
  if (pagina + 1 >= PAGINAS) return;
  for (uint8_t metade = 0; metade < 2; metade++) {
    const uint8_t *t = (const uint8_t *)texto;
    uint16_t x = coluna;
    cursor(pagina + metade, coluna);
    while (*t && x + 12 <= LARGURA) {
      uint8_t g = proximoGlifo(&t);
      for (uint8_t i = 0; i < 5; i++) {
        uint8_t v = escala2(pgm_read_byte(&OLEDLOBO_FONTE[g][i]), metade);
        dadosByte(v);
        dadosByte(v);
      }
      dadosByte(0x00);
      dadosByte(0x00);
      x += 12;
    }
    dadosFlush();
  }
}

void OledLobo::textoGrandeCentro(uint8_t pagina, const char *t) {
  uint8_t w = larguraTextoGrande(t);
  textoGrande(pagina, w < LARGURA ? (LARGURA - w) / 2 : 0, t);
}

// ── Ícones e desenho ────────────────────────────────────────────────────────
void OledLobo::bitmap(uint8_t pagina, uint8_t coluna, uint8_t largura, uint8_t paginas,
                      const uint8_t *bmp, bool progmem) {
  for (uint8_t p = 0; p < paginas && pagina + p < PAGINAS; p++) {
    cursor(pagina + p, coluna);
    for (uint8_t x = 0; x < largura && coluna + x < LARGURA; x++) {
      uint16_t i = (uint16_t)p * largura + x;
      dadosByte(progmem ? pgm_read_byte(&bmp[i]) : bmp[i]);
    }
    dadosFlush();
  }
}

void OledLobo::icone(uint8_t pagina, uint8_t coluna, uint8_t icone) {
  if (icone == LOBO_P) {
    bitmap(pagina, coluna, OLEDLOBO_ICONE_LOBO_P_LARG, OLEDLOBO_ICONE_LOBO_P_PAGINAS,
           OLEDLOBO_ICONE_LOBO_P, true);
  } else {
    bitmap(pagina, coluna, OLEDLOBO_ICONE_LOBO_LARG, OLEDLOBO_ICONE_LOBO_PAGINAS,
           OLEDLOBO_ICONE_LOBO, true);
  }
}

void OledLobo::linhaH(uint8_t pagina, uint8_t coluna, uint8_t largura, uint8_t linha) {
  if (pagina >= PAGINAS) return;
  cursor(pagina, coluna);
  for (uint8_t x = 0; x < largura && coluna + x < LARGURA; x++) dadosByte(1U << (linha & 7));
  dadosFlush();
}
