"""
core/gpio_env.py — Ambiente Python/GPIO para Orange Pi 4 Pro.

Responsabilidades:
  - Verificar dependências (OPi.GPIO, python3)
  - Fornecer templates de código GPIO prontos para uso
  - Executar scripts Python em subprocesso com captura de saída em tempo real
  - Detectar qual biblioteca GPIO está instalada

Biblioteca alvo: OPi.GPIO (import OPi.GPIO as GPIO)
  pip install OPi.GPIO
  Uso: GPIO.setboard(GPIO.PCPCPLUS) + GPIO.setmode(GPIO.BCM)

Alternativa: OrangePi.GPIO
  pip install OrangePi.GPIO
"""

import subprocess
import sys
import shutil
from pathlib import Path
from typing import Callable

# ─────────────────────────────────────────────────────────────────────────────
# Templates de código GPIO
# ─────────────────────────────────────────────────────────────────────────────

TEMPLATES: dict[str, dict] = {

    "blink_led": {
        "label": "Blink LED",
        "desc":  "Pisca um LED no pino BCM 8 (físico 24)",
        "file":  "blink_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Blink LED — Orange Pi 4 Pro
# Pino: BCM 8 → físico 24

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8   # BCM 8 (físico 24)

GPIO.setup(LED_PIN, GPIO.OUT)

try:
    print("Blink iniciado — Ctrl+C para parar")
    while True:
        GPIO.output(LED_PIN, 1)
        sleep(0.5)
        GPIO.output(LED_PIN, 0)
        sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(LED_PIN, 0)
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "multi_led": {
        "label": "Multi LED (sequência)",
        "desc":  "Acende LEDs em sequência nos pinos BCM 8, 7, 1",
        "file":  "multi_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Multi LED — Orange Pi 4 Pro
# BCM 8 → físico 24 | BCM 7 → físico 26 | BCM 1 → físico 28

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

PINS = [8, 7, 1]

for pin in PINS:
    GPIO.setup(pin, GPIO.OUT)

try:
    print("Sequência de LEDs — Ctrl+C para parar")
    while True:
        for pin in PINS:
            GPIO.output(pin, 1)
            sleep(0.1)
            GPIO.output(pin, 0)
            sleep(0.1)
        sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    for pin in PINS:
        GPIO.output(pin, 0)
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "button_led": {
        "label": "Botão + LED",
        "desc":  "LED acende enquanto botão estiver pressionado",
        "file":  "button_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Botão + LED — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8    # BCM 8 (físico 24)
BTN_PIN = 25   # BCM 25 (físico 22)

GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.setup(BTN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)

try:
    print("Segure o botão para acender o LED — Ctrl+C para parar")
    while True:
        if GPIO.input(BTN_PIN) == GPIO.LOW:
            GPIO.output(LED_PIN, 1)
        else:
            GPIO.output(LED_PIN, 0)
        sleep(0.01)
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(LED_PIN, 0)
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "pwm_fade": {
        "label": "PWM — Fade LED",
        "desc":  "Fade in/out num LED usando PWM por software",
        "file":  "pwm_fade.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# PWM Fade — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8   # BCM 8 (físico 24)
FREQ    = 100  # Hz

GPIO.setup(LED_PIN, GPIO.OUT)
pwm = GPIO.PWM(LED_PIN, FREQ)
pwm.start(0)

try:
    print("PWM Fade — Ctrl+C para parar")
    while True:
        for duty in range(0, 101, 2):
            pwm.ChangeDutyCycle(duty)
            sleep(0.02)
        for duty in range(100, -1, -2):
            pwm.ChangeDutyCycle(duty)
            sleep(0.02)
except KeyboardInterrupt:
    pass
finally:
    pwm.stop()
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "gpio_read_all": {
        "label": "Ler todos os pinos",
        "desc":  "Lê e imprime o estado de todos os pinos configuráveis",
        "file":  "read_all.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Leitura de pinos — Orange Pi 4 Pro

import OPi.GPIO as GPIO

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

# Pinos BCM disponíveis na Orange Pi 4 Pro (ajuste conforme seu hardware)
PINS = [1, 4, 7, 8, 11, 14, 17, 18, 22, 23, 24, 25]

for pin in PINS:
    GPIO.setup(pin, GPIO.IN)

print(f"{'BCM':>4} | {'Estado':>6}")
print("-" * 14)
for pin in PINS:
    state = GPIO.input(pin)
    label = "HIGH" if state else "LOW "
    print(f"{pin:>4} | {label}")

GPIO.cleanup()
''',
    },

    "event_detect": {
        "label": "Detecção de evento (interrupção)",
        "desc":  "Detecta borda de subida num pino via callback",
        "file":  "event_detect.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Detecção de evento — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

BTN_PIN = 25   # BCM 25 (físico 22)

GPIO.setup(BTN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)


def on_press(channel):
    print(f"Evento detectado no pino BCM {channel}!")


GPIO.add_event_detect(BTN_PIN, GPIO.FALLING,
                      callback=on_press, bouncetime=200)

try:
    print("Aguardando eventos — Ctrl+C para parar")
    while True:
        sleep(0.1)
except KeyboardInterrupt:
    pass
finally:
    GPIO.cleanup()
    print("Bye.")
''',
    },

    # ── ESP32 — C com ESP-IDF ─────────────────────────────────────────────────
    "esp32_blink": {
        "label": "ESP32 — Blink LED (C/ESP-IDF)",
        "desc":  "Pisca LED no GPIO2 usando ESP-IDF",
        "file":  "esp32_blink.c",
        "code": '''\
/*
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
''',
    },

    "esp32_gpio_read": {
        "label": "ESP32 — Leitura GPIO + botão (C/ESP-IDF)",
        "desc":  "LED acende quando botão é pressionado",
        "file":  "esp32_gpio_read.c",
        "code": '''\
/*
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
''',
    },

    "esp32_micropython": {
        "label": "ESP32 — Blink MicroPython",
        "desc":  "Pisca LED no GPIO2 com MicroPython",
        "file":  "esp32_blink.py",
        "code": '''\
# ESP32 — Blink LED com MicroPython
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
''',
    },

    "esp32_wifi": {
        "label": "ESP32 — WiFi scan (MicroPython)",
        "desc":  "Lista redes WiFi disponíveis",
        "file":  "esp32_wifi_scan.py",
        "code": '''\
# ESP32 — Scan WiFi com MicroPython
import network
from time import sleep

wlan = network.WLAN(network.STA_IF)
wlan.active(True)

print("Escaneando redes WiFi...")
redes = wlan.scan()

print(f"\\n{'SSID':<30} {'Canal':>5} {'RSSI':>6} {'Seguranca':>10}")
print("-" * 56)

SECURITY = {0: "Aberta", 1: "WEP", 2: "WPA-PSK", 3: "WPA2-PSK", 4: "WPA/WPA2"}

for ssid, bssid, channel, rssi, authmode, hidden in redes:
    nome = ssid.decode("utf-8", errors="replace") or "<oculta>"
    seg  = SECURITY.get(authmode, f"modo {authmode}")
    print(f"{nome:<30} {channel:>5} {rssi:>6} dBm  {seg:>10}")

print(f"\\n{len(redes)} rede(s) encontrada(s)")
wlan.active(False)
''',
    },

    # ── Arduino UNO R4 WiFi ───────────────────────────────────────────────────
    "r4_blink": {
        "label": "R4 WiFi — Blink LED",
        "desc":  "Pisca LED embutido (LED_BUILTIN = pino 13)",
        "file":  "r4_blink.ino",
        "code": '''\
/*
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
''',
    },

    "r4_led_matrix": {
        "label": "R4 WiFi — Matriz LED 12×8",
        "desc":  "Exibe animacao na matriz LED 12x8 embutida",
        "file":  "r4_led_matrix.ino",
        "code": '''\
/*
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
''',
    },

    "r4_wifi_connect": {
        "label": "R4 WiFi — Conectar WiFi",
        "desc":  "Conecta a uma rede WiFi e imprime o IP",
        "file":  "r4_wifi_connect.ino",
        "code": '''\
/*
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
        Serial.println("\nConectado!");
        Serial.print("IP: ");
        Serial.println(WiFi.localIP());
        Serial.print("RSSI: ");
        Serial.print(WiFi.RSSI());
        Serial.println(" dBm");
    } else {
        Serial.println("\nFalha na conexao. Verifique SSID e senha.");
    }
}

void loop() {
    // Nada aqui — conexao feita no setup
}
''',
    },

    "r4_rtc": {
        "label": "R4 WiFi — RTC (Relogio em tempo real)",
        "desc":  "Usa o RTC embutido do RA4M1 para manter hora",
        "file":  "r4_rtc.ino",
        "code": '''\
/*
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
''',
    },

    "r4_dac": {
        "label": "R4 WiFi — DAC (senoide analogica)",
        "desc":  "Gera onda senoidal no pino A0 via DAC 12-bit",
        "file":  "r4_dac.ino",
        "code": '''\
/*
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
''',
    },

    # ── PIC18F4550 — C com XC8 / MPLAB X ─────────────────────────────────────
    "pic18_blink": {
        "label": "PIC18F4550 — Blink LED (XC8)",
        "desc":  "Pisca LED no pino RB0 usando XC8/MPLAB X",
        "file":  "pic18_blink.c",
        "code": '''\
/*
 * PIC18F4550 — Blink LED
 * Compilador: XC8 2.x  |  IDE: MPLAB X 6.x
 * Pino: RB0 (pino 33 do DIP40) como saída
 *
 * IMPORTANTE: linker script deve iniciar a app em 0x2000
 * se estiver usando o bootloader USB CDC.
 *
 * Compilar e gravar via bootloader:
 *   1. Compilar no MPLAB X (Build)
 *   2. Na IDE: GPIO → Templates → PIC18F4550 → Upload .hex
 *   Ou via terminal: python core/pic_uploader.py dist/default/production/app.hex
 */

// CONFIG bits — AJUSTE conforme o seu hardware
#pragma config FOSC  = HSPLL_HS    // HS com PLL (para 48 MHz USB)
#pragma config PLLDIV = 5           // 20 MHz / 5 = 4 MHz para PLL
#pragma config CPUDIV = OSC1_PLL2  // 96 MHz PLL / 2 = 48 MHz
#pragma config WDT   = OFF
#pragma config MCLRE = ON
#pragma config LVP   = OFF
#pragma config PBADEN = OFF

#include <xc.h>
#include <stdint.h>

#define _XTAL_FREQ  48000000UL

// LED no pino RB0
#define LED_TRIS    TRISBbits.TRISB0
#define LED_LAT     LATBbits.LATB0

void main(void) {
    // Configurar RB0 como saída
    LED_TRIS = 0;
    LED_LAT  = 0;

    while (1) {
        LED_LAT = 1;
        __delay_ms(500);
        LED_LAT = 0;
        __delay_ms(500);
    }
}
''',
    },

    "pic18_gpio": {
        "label": "PIC18F4550 — GPIO: botão + LED (XC8)",
        "desc":  "LED acende com botão em RB1, pino RB0 como saída",
        "file":  "pic18_gpio.c",
        "code": '''\
/*
 * PIC18F4550 — Botão + LED
 * LED    = RB0 (saída)
 * Botão  = RB1 (entrada, pull-up externo 10kΩ para VCC — active LOW)
 *
 * Compilar com XC8 no MPLAB X.
 * Gravar via bootloader USB CDC com pic_uploader.py
 */

#pragma config FOSC  = HSPLL_HS
#pragma config PLLDIV = 5
#pragma config CPUDIV = OSC1_PLL2
#pragma config WDT   = OFF
#pragma config MCLRE = ON
#pragma config LVP   = OFF
#pragma config PBADEN = OFF

#include <xc.h>

#define _XTAL_FREQ  48000000UL

// Pinos
#define LED_TRIS    TRISBbits.TRISB0
#define LED_LAT     LATBbits.LATB0
#define BTN_TRIS    TRISBbits.TRISB1
#define BTN_PORT    PORTBbits.RB1

void main(void) {
    // RB0 = saída (LED), RB1 = entrada (botão)
    LED_TRIS = 0;
    BTN_TRIS = 1;
    INTCON2bits.RBPU = 0;    // Habilita pull-ups internos do PORTB
    LED_LAT = 0;

    while (1) {
        // Botão active-LOW: pressionar = RB1 vai para 0
        if (BTN_PORT == 0) {
            LED_LAT = 1;   // LED acende
        } else {
            LED_LAT = 0;   // LED apaga
        }
        __delay_ms(10);    // debounce simples
    }
}
''',
    },

    "pic18_usb_cdc": {
        "label": "PIC18F4550 — USB CDC (comunicação serial)",
        "desc":  "Envia e recebe dados via USB CDC (porta COM virtual)",
        "file":  "pic18_usb_cdc.c",
        "code": '''\
/*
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
            sprintf(usb_tx_buf, "PIC18F4550 vivo! Tick=%lu\\r\\n",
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
''',
    },

    "pic18_interrupts": {
        "label": "PIC18F4550 — Interrupções remapeadas (app com bootloader)",
        "desc":  "Template com vetores de ISR em 0x2008/0x2018 para uso com bootloader",
        "file":  "pic18_interrupts.c",
        "code": '''\
/*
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
 * ATENÇÃO: NÃO inclua config bits neste arquivo
 * (já foram gravados pelo bootloader).
 * Use a opção --no-config-bits no XC8.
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
''',
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# Verificação de dependências
# ─────────────────────────────────────────────────────────────────────────────

def check_dependencies() -> dict:
    """
    Verifica o ambiente Python/GPIO disponível.
    Usa sys.executable para garantir o Python correto em qualquer OS/venv.
    """
    result = {
        "python3": True,   # se chegamos aqui, Python está funcionando
        "python3_version": sys.version.split()[0],
        "opi_gpio": False,
        "orangepi_gpio": False,
        "wiringpi": False,
        "preferred_lib": None,
        "install_cmd": "",
    }

    # Checa cada biblioteca via importação com sys.executable
    for lib, key in [
        ("OPi.GPIO",      "opi_gpio"),
        ("OrangePi.GPIO", "orangepi_gpio"),
        ("wiringpi",      "wiringpi"),
    ]:
        try:
            r = subprocess.run(
                [sys.executable, "-c", f"import {lib}"],
                capture_output=True, text=True, timeout=5
            )
            result[key] = (r.returncode == 0)
        except Exception:
            pass

    # Determina lib preferida
    if result["opi_gpio"]:
        result["preferred_lib"] = "OPi.GPIO"
    elif result["orangepi_gpio"]:
        result["preferred_lib"] = "OrangePi.GPIO"
    elif result["wiringpi"]:
        result["preferred_lib"] = "wiringpi"
    else:
        result["install_cmd"] = "pip install OPi.GPIO"

    return result


# ─────────────────────────────────────────────────────────────────────────────
# Executor de scripts Python
# ─────────────────────────────────────────────────────────────────────────────

class ScriptRunner:
    """
    Executa um script Python em subprocesso não-bloqueante.
    - No Windows: não usa sudo (não existe), usa sys.executable
    - No Linux/Mac: usa sudo se use_sudo=True
    """

    def __init__(self,
                 script_path: str | Path,
                 on_output: Callable[[str, str], None],
                 on_finish: Callable[[int], None],
                 use_sudo: bool = True):
        self._path      = Path(script_path)
        self._on_output = on_output
        self._on_finish = on_finish
        # sudo só existe em sistemas Unix
        self._use_sudo  = use_sudo and sys.platform != "win32"
        self._proc: subprocess.Popen | None = None
        self._thread = None

    def start(self):
        import threading

        cmd = []
        if self._use_sudo:
            cmd += ["sudo"]
        # sys.executable garante o Python correto em qualquer OS e venv
        cmd += [sys.executable, str(self._path)]

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                # Sem console extra no Windows
                creationflags=(
                    subprocess.CREATE_NO_WINDOW
                    if sys.platform == "win32" else 0
                ),
            )
        except FileNotFoundError as e:
            self._on_output(f"Erro ao iniciar: {e}", "err")
            self._on_finish(-1)
            return

        def _read_stream(stream, level):
            for line in iter(stream.readline, ""):
                self._on_output(line.rstrip(), level)
            stream.close()

        def _monitor():
            t_out = threading.Thread(
                target=_read_stream, args=(self._proc.stdout, "ok"), daemon=True
            )
            t_err = threading.Thread(
                target=_read_stream, args=(self._proc.stderr, "err"), daemon=True
            )
            t_out.start()
            t_err.start()
            t_out.join()
            t_err.join()
            rc = self._proc.wait()
            self._on_finish(rc)

        self._thread = threading.Thread(target=_monitor, daemon=True)
        self._thread.start()

    def stop(self):
        if self._proc and self._proc.poll() is None:
            try:
                if sys.platform == "win32":
                    self._proc.terminate()
                else:
                    subprocess.run(
                        ["sudo", "kill", str(self._proc.pid)],
                        capture_output=True, timeout=3
                    )
            except Exception:
                self._proc.terminate()
            self._proc = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None


# ─────────────────────────────────────────────────────────────────────────────
# Stub de arquivo novo (.py com OPi.GPIO)
# ─────────────────────────────────────────────────────────────────────────────

def new_file_stub(filename: str) -> str:
    """Retorna o conteúdo padrão para um novo arquivo .py GPIO."""
    name = Path(filename).stem
    return (
        "#!/usr/bin/env python\n"
        "# -*- coding: utf-8 -*-\n"
        f"# {name} — Orange Pi 4 Pro\n"
        "\n"
        "import OPi.GPIO as GPIO\n"
        "from time import sleep\n"
        "\n"
        "GPIO.setboard(GPIO.PCPCPLUS)\n"
        "GPIO.setmode(GPIO.BCM)\n"
        "\n"
        "# Configure seus pinos aqui\n"
        "# GPIO.setup(8, GPIO.OUT)   # LED no pino BCM 8 (fisico 24)\n"
        "\n"
        "try:\n"
        "    pass  # seu codigo aqui\n"
        "except KeyboardInterrupt:\n"
        "    pass\n"
        "finally:\n"
        "    GPIO.cleanup()\n"
    )
