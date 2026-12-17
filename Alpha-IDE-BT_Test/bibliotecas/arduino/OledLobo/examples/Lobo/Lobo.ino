// Lobo.ino — mostra o ícone LOBO e a fonte no OLED I2C (SH1106 1.3")
#include <Wire.h>
#include <OledLobo.h>

OledLobo oled;          // endereço 0x3C, SH1106. SSD1306: OledLobo oled(0x3C, false);

void setup() {
  Serial.begin(115200);
  Wire.begin();         // ESP32 com outros pinos: Wire.begin(SDA, SCL);
  if (!oled.iniciar()) {
    Serial.println("Display nao respondeu no endereco 0x3C");
  }
}

void loop() {
  oled.limpar();
  oled.icone(1, 4, LOBO);
  oled.textoGrande(1, 60, "LOBO");
  oled.linhaH(3, 60, 60, 1);
  oled.texto(4, 60, "Wolf Pi 0");
  oled.icone(5, 100, LOBO_P);
  delay(4000);

  oled.limpar();
  oled.textoCentro(0, "ABCDEFGHIJKLM");
  oled.textoCentro(1, "NOPQRSTUVWXYZ");
  oled.textoCentro(2, "abcdefghijklm");
  oled.textoCentro(3, "nopqrstuvwxyz");
  oled.textoCentro(4, "0123456789 !?.,:;");
  oled.textoCentro(5, "ação é você ôô");
  oled.texto(7, 0, "Temp:");
  oled.numero(7, 36, 25);
  oled.texto(7, 48, "°C");
  delay(4000);
}
