// OledLobo.h — OLED I2C 128x64 (SH1106 / SSD1306) para ESP32 e Arduino UNO R4
// Versão Arduino da biblioteca oled_sh1106 do PIC: mesma fonte, mesmo ícone LOBO.
//
//   #include <Wire.h>
//   #include <OledLobo.h>
//   OledLobo oled;
//
//   void setup() {
//     Wire.begin();                         // ESP32: Wire.begin(SDA, SCL)
//     if (oled.iniciar()) {
//       oled.icone(1, 0, LOBO);
//       oled.textoGrande(2, 56, "LOBO");
//       oled.texto(6, 56, "Olá! 25°C");
//     }
//   }
//
// Coordenadas: 8 PÁGINAS (linhas de 8 px, 0..7) x 128 COLUNAS.
// Texto normal: 6 colunas por caractere. Texto grande: 12 colunas, 2 páginas.
// Sem framebuffer: cada desenho substitui a área onde é escrito.
#pragma once

#include <Arduino.h>
#include <Wire.h>

#define LOBO    0   // lobo 48x48 (6 páginas)
#define LOBO_P  1   // lobo 24x24 (3 páginas)

class OledLobo {
public:
  // sh1106 = true para o display 1.3"; false para SSD1306 0.96"
  explicit OledLobo(uint8_t endereco = 0x3C, bool sh1106 = true, TwoWire &wire = Wire);

  bool iniciar();                     // true se o display respondeu
  bool conectado();

  void ligar();
  void desligar();
  void contraste(uint8_t nivel);
  void inverter(bool inverter);

  void limpar();
  void limparPagina(uint8_t pagina);
  void limparArea(uint8_t pagina, uint8_t coluna, uint8_t largura, uint8_t paginas);

  void texto(uint8_t pagina, uint8_t coluna, const char *texto);
  void textoCentro(uint8_t pagina, const char *texto);
  void numero(uint8_t pagina, uint8_t coluna, long valor);
  void textoGrande(uint8_t pagina, uint8_t coluna, const char *texto);
  void textoGrandeCentro(uint8_t pagina, const char *texto);
  uint8_t larguraTexto(const char *texto);
  uint8_t larguraTextoGrande(const char *texto);

  void icone(uint8_t pagina, uint8_t coluna, uint8_t icone);
  void bitmap(uint8_t pagina, uint8_t coluna, uint8_t largura, uint8_t paginas,
              const uint8_t *bmp, bool progmem = false);
  void linhaH(uint8_t pagina, uint8_t coluna, uint8_t largura, uint8_t linha);

private:
  void cmd(uint8_t c);
  void cursor(uint8_t pagina, uint8_t coluna);
  void dados(const uint8_t *buf, uint8_t n);
  void dadosFlush();
  void dadosByte(uint8_t b);
  uint8_t proximoGlifo(const uint8_t **p);
  uint8_t contaCaracteres(const char *texto);

  TwoWire &_wire;
  uint8_t _endereco;
  bool    _sh1106;
  uint8_t _buf[16];
  uint8_t _n = 0;
};
