//! Templates de código (mesmos de core/gpio_env.py da versão Python).

pub struct Template {
    pub key: &'static str,
    pub label: &'static str,
    pub file: &'static str,
    pub code: &'static str,
}

pub const TEMPLATES: &[Template] = &[
    Template { key: "esp32_blink", label: "ESP32 — Blink LED (C/ESP-IDF)", file: "esp32_blink.c", code: r######"/*
 * ESP32 — Blink LED
 * GPIO2 = LED embutido na maioria dos DevKits
 *
 * Compilar com ESP-IDF:
 *   idf.py build
 *   idf.py -p COM3 flash monitor
 *
 * Ou com Arduino IDE (selecionar "ESP32 Dev Module")
 */

#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_log.h"

#define LED_PIN     GPIO_NUM_2
#define DELAY_MS    500
static const char *TAG = "blink";

void app_main(void) {
    gpio_reset_pin(LED_PIN);
    gpio_set_direction(LED_PIN, GPIO_MODE_OUTPUT);

    ESP_LOGI(TAG, "Blink iniciado — LED no GPIO%d", LED_PIN);

    while (1) {
        gpio_set_level(LED_PIN, 1);
        ESP_LOGI(TAG, "LED ON");
        vTaskDelay(pdMS_TO_TICKS(DELAY_MS));

        gpio_set_level(LED_PIN, 0);
        ESP_LOGI(TAG, "LED OFF");
        vTaskDelay(pdMS_TO_TICKS(DELAY_MS));
    }
}
"###### },
    Template { key: "esp32_gpio_read", label: "ESP32 — Leitura GPIO + botão (C/ESP-IDF)", file: "esp32_gpio_read.c", code: r######"/*
 * ESP32 — GPIO: botão + LED
 * LED  = GPIO2  (saída)
 * BTN  = GPIO0  (entrada, pull-up interno — boot button)
 *
 * Compilar: idf.py build && idf.py flash monitor
 */

#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_log.h"

#define LED_PIN  GPIO_NUM_2
#define BTN_PIN  GPIO_NUM_0   /* Boot button (active LOW) */
static const char *TAG = "gpio";

void app_main(void) {
    /* LED — saída */
    gpio_reset_pin(LED_PIN);
    gpio_set_direction(LED_PIN, GPIO_MODE_OUTPUT);

    /* Botão — entrada com pull-up */
    gpio_reset_pin(BTN_PIN);
    gpio_set_direction(BTN_PIN, GPIO_MODE_INPUT);
    gpio_set_pull_mode(BTN_PIN, GPIO_PULLUP_ONLY);

    ESP_LOGI(TAG, "GPIO pronto — segure o botão BOOT para acender o LED");

    while (1) {
        int btn = gpio_get_level(BTN_PIN);
        gpio_set_level(LED_PIN, !btn);   /* active-low */
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
"###### },
    Template { key: "esp32_micropython", label: "ESP32 — Blink MicroPython", file: "esp32_blink.py", code: r######"# ESP32 — Blink LED com MicroPython
# GPIO2 = LED embutido na maioria dos DevKits
#
# Flash MicroPython:
#   pip install esptool
#   esptool.py --chip esp32 --port COM3 erase_flash
#   esptool.py --chip esp32 --port COM3 write_flash -z 0x1000 esp32.bin
#
# Upload este arquivo:
#   pip install mpremote
#   mpremote connect COM3 cp esp32_blink.py :main.py

from machine import Pin
from time import sleep

LED = Pin(2, Pin.OUT)

print("ESP32 Blink — Ctrl+C para parar")

try:
    while True:
        LED.on()
        sleep(0.5)
        LED.off()
        sleep(0.5)
except KeyboardInterrupt:
    LED.off()
    print("Bye.")
"###### },
    Template { key: "esp32_wifi", label: "ESP32 — WiFi scan (MicroPython)", file: "esp32_wifi_scan.py", code: r######"# ESP32 — Scan WiFi com MicroPython
import network
from time import sleep

wlan = network.WLAN(network.STA_IF)
wlan.active(True)

print("Escaneando redes WiFi...")
redes = wlan.scan()

print(f"\n{'SSID':<30} {'Canal':>5} {'RSSI':>6} {'Seguranca':>10}")
print("-" * 56)

SECURITY = {0: "Aberta", 1: "WEP", 2: "WPA-PSK", 3: "WPA2-PSK", 4: "WPA/WPA2"}

for ssid, bssid, channel, rssi, authmode, hidden in redes:
    nome = ssid.decode("utf-8", errors="replace") or "<oculta>"
    seg  = SECURITY.get(authmode, f"modo {authmode}")
    print(f"{nome:<30} {channel:>5} {rssi:>6} dBm  {seg:>10}")

print(f"\n{len(redes)} rede(s) encontrada(s)")
wlan.active(False)
"###### },
    Template { key: "r4_blink", label: "R4 WiFi — Blink LED", file: "r4_blink.ino", code: r######"/*
 * Arduino UNO R4 WiFi — Blink LED
 * LED_BUILTIN = pino 13 (RA4M1)
 *
 * Compilar e enviar:
 *   arduino-cli compile --fqbn arduino:renesas_uno:unor4wifi r4_blink/
 *   arduino-cli upload  --fqbn arduino:renesas_uno:unor4wifi --port COM3 r4_blink/
 *
 * Ou use o botão Upload da IDE (Ctrl+U)
 */

void setup() {
    pinMode(LED_BUILTIN, OUTPUT);
    Serial.begin(9600);
    Serial.println("Arduino UNO R4 WiFi - Blink iniciado");
}

void loop() {
    digitalWrite(LED_BUILTIN, HIGH);
    Serial.println("LED ON");
    delay(500);

    digitalWrite(LED_BUILTIN, LOW);
    Serial.println("LED OFF");
    delay(500);
}
"###### },
    Template { key: "r4_led_matrix", label: "R4 WiFi — Matriz LED 12×8", file: "r4_led_matrix.ino", code: r######"/*
 * Arduino UNO R4 WiFi — Matriz LED 12x8
 * Biblioteca: Arduino_LED_Matrix (ja incluida no core renesas_uno)
 *
 * Dependencias:
 *   arduino-cli core install arduino:renesas_uno
 *   arduino-cli lib install "ArduinoGraphics"
 *   arduino-cli lib install "Arduino_LED_Matrix"
 */

#include "Arduino_LED_Matrix.h"

ArduinoLEDMatrix matrix;

// Frame: sorriso 12x8 (1=ligado, 0=apagado)
const uint8_t smile[][12] = {
    { 0,0,0,0,0,0,0,0,0,0,0,0 },
    { 0,0,1,0,0,0,0,0,1,0,0,0 },
    { 0,0,1,0,0,0,0,0,1,0,0,0 },
    { 0,0,0,0,0,0,0,0,0,0,0,0 },
    { 0,1,0,0,0,0,0,0,0,1,0,0 },
    { 0,0,1,0,0,0,0,0,1,0,0,0 },
    { 0,0,0,1,1,1,1,1,0,0,0,0 },
    { 0,0,0,0,0,0,0,0,0,0,0,0 },
};

void setup() {
    matrix.begin();
    Serial.begin(9600);
    Serial.println("Matriz LED iniciada");
}

void loop() {
    // Exibe sorriso
    matrix.renderBitmap(smile, 8, 12);
    delay(1000);

    // Limpa
    matrix.clear();
    delay(500);

    // Conta de 0 a 9 no display
    for (int i = 0; i <= 9; i++) {
        matrix.clear();
        // Usa ArduinoGraphics para texto
        matrix.beginDraw();
        matrix.stroke(0xFFFFFFFF);
        matrix.textFont(Font_4x6);
        matrix.beginText(1, 1, 0xFFFFFF);
        matrix.print(i);
        matrix.endText();
        matrix.endDraw();
        delay(400);
    }
}
"###### },
    Template { key: "r4_wifi_connect", label: "R4 WiFi — Conectar WiFi", file: "r4_wifi_connect.ino", code: r######"/*
 * Arduino UNO R4 WiFi — Conexao WiFi
 * Biblioteca: WiFiS3 (ja incluida no core renesas_uno)
 *
 * Dependencias:
 *   arduino-cli core install arduino:renesas_uno
 *   (WiFiS3 ja vem incluida — sem necessidade de instalacao extra)
 */

#include <WiFiS3.h>

// === CONFIGURAR AQUI ===
const char* SSID     = "SUA_REDE_WIFI";
const char* PASSWORD = "SUA_SENHA";
// =======================

void setup() {
    Serial.begin(9600);
    while (!Serial);   // aguarda monitor serial abrir

    Serial.print("Conectando a: ");
    Serial.println(SSID);

    // Tenta conectar
    WiFi.begin(SSID, PASSWORD);
    int tentativas = 0;

    while (WiFi.status() != WL_CONNECTED && tentativas < 20) {
        delay(500);
        Serial.print(".");
        tentativas++;
    }

    if (WiFi.status() == WL_CONNECTED) {
        Serial.println("
Conectado!");
        Serial.print("IP: ");
        Serial.println(WiFi.localIP());
        Serial.print("RSSI: ");
        Serial.print(WiFi.RSSI());
        Serial.println(" dBm");
    } else {
        Serial.println("
Falha na conexao. Verifique SSID e senha.");
    }
}

void loop() {
    // Nada aqui — conexao feita no setup
}
"###### },
    Template { key: "r4_rtc", label: "R4 WiFi — RTC (Relogio em tempo real)", file: "r4_rtc.ino", code: r######"/*
 * Arduino UNO R4 WiFi — RTC embutido (RA4M1)
 * Biblioteca: RTC (incluida no core renesas_uno)
 *
 * Dependencias:
 *   arduino-cli core install arduino:renesas_uno
 *   arduino-cli lib install "RTC"
 */

#include "RTC.h"

void setup() {
    Serial.begin(9600);
    while (!Serial);

    RTC.begin();

    // Define hora inicial (ajuste conforme necessario)
    RTCTime startTime(
        27,               // dia
        Month::MAY,       // mes
        2025,             // ano
        12, 0, 0,         // hora, minuto, segundo
        DayOfWeek::TUESDAY,
        SaveLight::SAVING_TIME_INACTIVE
    );

    RTC.setTime(startTime);
    Serial.println("RTC configurado!");
}

void loop() {
    RTCTime currentTime;
    RTC.getTime(currentTime);

    Serial.print("Data/Hora: ");
    Serial.print(currentTime.getDayOfMonth());
    Serial.print("/");
    Serial.print(Month2int(currentTime.getMonth()));
    Serial.print("/");
    Serial.print(currentTime.getYear());
    Serial.print("  ");
    Serial.print(currentTime.getHour());
    Serial.print(":");
    Serial.print(currentTime.getMinutes());
    Serial.print(":");
    Serial.println(currentTime.getSeconds());

    delay(1000);
}
"###### },
    Template { key: "r4_dac", label: "R4 WiFi — DAC (senoide analogica)", file: "r4_dac.ino", code: r######"/*
 * Arduino UNO R4 WiFi — DAC 12-bit
 * Saida analogica no pino A0 (DAC0)
 * Frequencia da senoide: ~100 Hz (100 samples a 10kHz)
 *
 * Nota: apenas o RA4M1 tem DAC — use o pino A0
 */

#include <math.h>

#define DAC_PIN  A0
#define SAMPLES  100
#define DAC_MAX  4095   // 12-bit DAC (0-4095)

float wave[SAMPLES];

void setup() {
    Serial.begin(9600);
    analogWriteResolution(12);   // habilita DAC 12-bit no R4

    // Pre-calcula senoide
    for (int i = 0; i < SAMPLES; i++) {
        wave[i] = (sin(2.0 * PI * i / SAMPLES) + 1.0) / 2.0 * DAC_MAX;
    }

    Serial.println("DAC 12-bit ativo — onda senoidal em A0");
    Serial.println("Meça com osciloscópio ou multimetro AC");
}

void loop() {
    for (int i = 0; i < SAMPLES; i++) {
        analogWrite(DAC_PIN, (int)wave[i]);
        delayMicroseconds(100);   // 100us = 10kHz -> senoide ~100Hz
    }
}
"###### },
    Template { key: "pic18_blink", label: "PIC18F4550 — Blink LED RD0 (USB-uC)", file: "pic18_blink.c", code: r######"/*
 * PIC18F4550 — Blink LED em RD0
 * Compilador: XC8 2.x  |  IDE: MPLAB X 6.x
 * Bootloader: USB-uC (github.com/johnnydrazzi/USB-uC)
 * Cristal da placa: 8 MHz
 *
 * NAO incluir #pragma config — os config bits ja foram gravados
 * pelo bootloader USB-uC via ICSP (ver bootloader_pic/NOTAS_USB_UC.md, secao 4).
 *
 * Configurar no MPLAB X:
 *   1. Adicionar app.lkr: Project Properties -> XC8 Linker -> Linker script
 *   2. Nao incluir #pragma config no código (bootloader já os gravou via ICSP)
 *
 * Gravar: Ctrl+R (compilar) -> Ctrl+E (copiar .hex para drive PIC18F4550 ou PICX5550)
 */

#include <xc.h>

#define _XTAL_FREQ 8000000UL   /* cristal real da placa: 8 MHz */

#define LED LATDbits.LATD0

void main(void) {
    TRISDbits.TRISD0 = 0;   /* RD0 como saida */
    LED = 0;

    while (1) {
        LED = ~LED;
        __delay_ms(500);
    }
}
"###### },
    Template { key: "pic18_gpio", label: "PIC18F4550 — GPIO: botão + LED (XC8)", file: "pic18_gpio.c", code: r######"/*
 * PIC18F4550 — Botao + LED
 * LED    = RD0 (saida)
 * Botao  = RD1 (entrada, pull-up externo 10kOhm para VCC — active LOW)
 * Bootloader: USB-uC (nao incluir #pragma config — ja gravados via ICSP)
 *
 * Configurar no MPLAB X:
 *   Project Properties -> XC8 Linker -> Linker script: app.lkr
 *   Nao incluir #pragma config no código (bootloader já os gravou via ICSP)
 */

#include <xc.h>

#define _XTAL_FREQ 8000000UL   /* cristal real da placa: 8 MHz */

#define LED_TRIS    TRISDbits.TRISD0
#define LED_LAT     LATDbits.LATD0
#define BTN_TRIS    TRISDbits.TRISD1
#define BTN_PORT    PORTDbits.RD1

void main(void) {
    LED_TRIS = 0;
    BTN_TRIS = 1;
    LED_LAT  = 0;

    while (1) {
        /* Botao active-LOW: pressionar = RD1 vai para 0 */
        LED_LAT = (BTN_PORT == 0) ? 1 : 0;
        __delay_ms(10);    /* debounce simples */
    }
}
"###### },
    Template { key: "pic18_usb_cdc", label: "PIC18F4550 — USB CDC (comunicação serial)", file: "pic18_usb_cdc.c", code: r######"/*
 * PIC18F4550 — USB CDC (porta COM virtual)
 * Envia "Hello" pelo USB a cada 1 segundo e ecoa dados recebidos.
 *
 * Requer: Microchip USB Framework (MLA) ou LUFA adaptado.
 * Para uso com o bootloader: iniciar em 0x2000 (linker script app.lkr).
 *
 * NOTA: Este é um template de referência.
 * Configure o USB Framework conforme a documentação Microchip AN1358.
 */

#pragma config FOSC  = HSPLL_HS
#pragma config PLLDIV = 5
#pragma config CPUDIV = OSC1_PLL2
#pragma config WDT   = OFF
#pragma config MCLRE = ON
#pragma config LVP   = OFF
#pragma config PBADEN = OFF
#pragma config VREGEN = ON   // Regulador USB interno habilitado

#include <xc.h>
#include "usb.h"         // Microchip USB Framework
#include "usb_function_cdc.h"

#define _XTAL_FREQ  48000000UL

char usb_rx_buf[64];
char usb_tx_buf[64];

void main(void) {
    // Inicializa USB
    USBDeviceInit();
    USBDeviceAttach();

    uint16_t counter = 0;

    while (1) {
        // Processa eventos USB
        USBDeviceTasks();

        if (USBGetDeviceState() < CONFIGURED_STATE)
            continue;

        // Envia mensagem a cada ~1000ms
        if (counter++ >= 10000) {
            counter = 0;
            sprintf(usb_tx_buf, "PIC18F4550 vivo! Tick=%lu\r\n",
                    (unsigned long)TMR0);
            if (CDCIsTxReady()) {
                putUSBUSART(usb_tx_buf, strlen(usb_tx_buf));
            }
        }

        // Echo: reenvia o que recebeu
        uint8_t len = getsUSBUSART(usb_rx_buf, sizeof(usb_rx_buf));
        if (len > 0 && CDCIsTxReady()) {
            putUSBUSART(usb_rx_buf, len);
        }

        CDCTxService();
        __delay_us(100);
    }
}
"###### },
    Template { key: "pic18_interrupts", label: "PIC18F4550 — Interrupções remapeadas (app com bootloader)", file: "pic18_interrupts.c", code: r######"/*
 * PIC18F4550 — Interrupções remapeadas para uso com bootloader USB CDC
 *
 * O bootloader ocupa 0x0000–0x1FFF.
 * A aplicação começa em 0x2000.
 * Os vetores de ISR da aplicação ficam em 0x2008 (alta) e 0x2018 (baixa).
 *
 * Linker script necessário (app.lkr):
 *   CODEPAGE NAME=vectors  START=0x2000 END=0x2007 PROTECTED
 *   CODEPAGE NAME=appcode  START=0x2008 END=0x7FFF
 *   SECTION  NAME=.reset   ROM=vectors
 *   SECTION  NAME=.code    ROM=appcode
 *
 * ATENÇÃO: NÃO inclua #pragma config neste arquivo
 * (já foram gravados pelo bootloader via ICSP).
 */

#include <xc.h>

#define _XTAL_FREQ  48000000UL

// ── ISR de alta prioridade (localizada em 0x2008 pelo linker) ─────────────
void __interrupt(high_priority) high_isr(void) {
    // Exemplo: interrupção do Timer1
    if (PIR1bits.TMR1IF) {
        PIR1bits.TMR1IF = 0;
        // seu código aqui
    }
}

// ── ISR de baixa prioridade (localizada em 0x2018 pelo linker) ────────────
void __interrupt(low_priority) low_isr(void) {
    // Exemplo: interrupção de mudança de estado (PORTB)
    if (INTCONbits.RBIF) {
        INTCONbits.RBIF = 0;
        // seu código aqui
    }
}

// ── Configuração do Timer1 ────────────────────────────────────────────────
static void timer1_init(void) {
    T1CON = 0x31;        // prescaler 1:8, clock interno Fosc/4
    TMR1H = 0xEC;
    TMR1L = 0x78;        // overflow a cada ~100ms com 48 MHz
    PIE1bits.TMR1IE = 1; // habilita interrupção do Timer1
    IPR1bits.TMR1IP = 1; // alta prioridade
}

void main(void) {
    RCONbits.IPEN = 1;   // Habilita prioridade de interrupções

    // LED
    TRISBbits.TRISB0 = 0;
    LATBbits.LATB0   = 0;

    timer1_init();

    INTCONbits.GIEH = 1; // Habilita interrupções globais alta prioridade
    INTCONbits.GIEL = 1; // Habilita interrupções globais baixa prioridade

    while (1) {
        // Loop principal — lógica não crítica aqui
        __delay_ms(1000);
        LATBbits.LATB0 ^= 1; // Toggle LED a cada 1s (além do Timer)
    }
}
"###### },
];

pub fn get(key: &str) -> Option<&'static Template> {
    TEMPLATES.iter().find(|t| t.key == key)
}
