/*
 * Projeto: wifi_matriz_r4
 * Linguagem: Arduino (.ino)
 * Placa: Arduino UNO R4 WiFi
 * Gerado por Alpha IDE
 *
 * Cria uma rede WiFi (modo Access Point) chamada "lilisélinda"
 * e desenha um coração na matriz de LED 12x8 embutida na placa.
 */

#include "WiFiS3.h"
#include "Arduino_LED_Matrix.h"

// --- Configuração da rede WiFi ---
char ssid[] = "lilisélinda";
char pass[] = "12345678";     // WPA2 exige 8+ caracteres. Deixe "" para rede aberta.

ArduinoLEDMatrix matrix;
int status = WL_IDLE_STATUS;

void setup() {
  Serial.begin(9600);
  matrix.begin();

  // Verifica se o módulo WiFi está presente
  if (WiFi.status() == WL_NO_MODULE) {
    Serial.println("Módulo WiFi não encontrado!");
    while (true);
  }

  Serial.print("Criando rede WiFi: ");
  Serial.println(ssid);

  // Cria a rede (Access Point)
  status = WiFi.beginAP(ssid, pass);

  if (status != WL_AP_LISTENING) {
    Serial.println("Falha ao criar a rede WiFi.");
    while (true);
  }

  delay(1000); // aguarda a rede estabilizar

  Serial.println("Rede WiFi criada com sucesso!");
  Serial.print("SSID: ");
  Serial.println(ssid);
  Serial.print("IP do Access Point: ");
  Serial.println(WiFi.localIP());

  // Desenha o coração assim que a rede sobe
  matrix.loadFrame(LEDMATRIX_HEART_BIG);
}

void loop() {
  // Pisca o coração devagar, só pra confirmar que a placa
  // continua rodando (rede + matriz ao mesmo tempo).
  matrix.loadFrame(LEDMATRIX_HEART_BIG);
  delay(800);
  matrix.clear();
  delay(200);

  // Reporta quantos dispositivos estão conectados na rede a cada ciclo
  Serial.print("Status WiFi: ");
  Serial.println(WiFi.status());
}
