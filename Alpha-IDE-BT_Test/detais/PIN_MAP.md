# Mapa de Pinos IO - Hiper IDE

Este documento define a configuração padrão de pinos para a Hiper IDE na Orange Pi 4 Pro, categorizando-os entre Entradas, Saídas e Protocolos de Comunicação.

## 🟢 Saídas Digitais (Digital Outputs)
Pinos sugeridos para controle de atuadores, LEDs e relés.

| Pino Físico | Nome na IDE | Descrição |
| :---: | :--- | :--- |
| **7**  | DO_0 (PWM) | Saída Digital 0 (Suporta PWM) |
| **11** | DO_1       | Saída Digital 1 |
| **12** | DO_2 (PWM) | Saída Digital 2 (Suporta PWM) |
| **13** | DO_3       | Saída Digital 3 |
| **15** | DO_4       | Saída Digital 4 |

## 🔵 Entradas Digitais (Digital Inputs)
Pinos sugeridos para leitura de sensores, botões e chaves.

| Pino Físico | Nome na IDE | Descrição |
| :---: | :--- | :--- |
| **16** | DI_0 | Entrada Digital 0 |
| **18** | DI_1 | Entrada Digital 1 |
| **22** | DI_2 | Entrada Digital 2 |
| **29** | DI_3 | Entrada Digital 3 |
| **31** | DI_4 | Entrada Digital 4 |

## 🟡 Comunicação e Protocolos
Pinos reservados para barramentos de dados.

| Protocolo | Pinos (Físicos) | Descrição |
| :--- | :---: | :--- |
| **I2C 0** | 3 (SDA), 5 (SCL) | Barramento principal para sensores I2C |
| **UART 0** | 8 (TX), 10 (RX) | Comunicação Serial / Debug |
| **SPI 0** | 19 (MOSI), 21 (MISO), 23 (SCLK), 24 (CE0) | Barramento SPI de alta velocidade |

## 🔴 Alimentação e Terra
| Pino Físico | Função |
| :---: | :--- |
| **1, 17** | 3.3V DC Power |
| **2, 4**  | 5V DC Power |
| **6, 9, 14, 20, 25, 30, 34, 39** | Ground (GND) |

---

### Exemplo de Uso (Pseudocódigo WolfPiLib)
```cpp
#include "WolfPiLib.h"

void setup() {
    pinMode(DO_0, OUTPUT); // Pino 7
    pinMode(DI_0, INPUT);  // Pino 16
}

void loop() {
    if (digitalRead(DI_0) == HIGH) {
        digitalWrite(DO_0, HIGH);
    } else {
        digitalWrite(DO_0, LOW);
    }
}
```
