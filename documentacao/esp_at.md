# Biblioteca `esp_at` — ESP32-C3 (firmware AT) no PIC18F4550

Biblioteca da Alpha IDE para o PIC18F4550 conversar com uma ESP (ESP32-C3, ESP32 ou ESP8266)
que roda o **firmware AT da Espressif**, pela EUSART do PIC. Controla também o pino **EN** da
ESP (reset/liga/desliga) pelo **RD0**.

Arquivos: `bibliotecas/pic18_xc8/esp_at/` (`esp_at.h`, `esp_at.c`, `biblioteca.json`)
Projeto de teste: `projetos/teste_esp_at/`

---

## Sumário

1. [Ligação](#1-ligação)
2. [⚠ Níveis de tensão 5 V × 3,3 V](#2--níveis-de-tensão-5-v--33-v)
3. [Firmware AT e pinos da ESP32-C3](#3-firmware-at-e-pinos-da-esp32-c3)
4. [Como usar na Alpha IDE](#4-como-usar-na-alpha-ide)
5. [Configuração (`#define`)](#5-configuração-define)
6. [Referência das funções](#6-referência-das-funções)
7. [Baud rate com cristal de 8 MHz](#7-baud-rate-com-cristal-de-8-mhz)
8. [Projeto `teste_esp_at` — teste de comunicação básica](#8-projeto-teste_esp_at--teste-de-comunicação-básica)
9. [Problemas comuns](#9-problemas-comuns)
10. [Limitações](#10-limitações)

---

## 1. Ligação

| PIC18F4550 | Pino | ESP32-C3 (firmware AT) | Observação |
|---|---|---|---|
| RC6 / TX | 25 | RX da UART AT (GPIO6) | **precisa baixar de 5 V para 3,3 V** — seção 2 |
| RC7 / RX | 26 | TX da UART AT (GPIO7) | 3,3 V pode não ser lido pelo PIC — seção 2 |
| RD0 | 19 | EN (CHIP_EN) | a biblioteca usa como **dreno aberto** — seção 2 |
| GND | 12/31 | GND | **obrigatório** (referência comum) |

O OLED continua em RB0/RB1 (veja [oled_sh1106.md](oled_sh1106.md)); os dois funcionam juntos.

---

## 2. ⚠ Níveis de tensão 5 V × 3,3 V

O PIC18F4550 (versão "F") funciona com **4,2 a 5,5 V**; com USB, está em **5 V**. A ESP32-C3
funciona em **3,3 V** e **seus pinos não toleram 5 V**.

### PIC TX (RC6) → ESP RX — reduzir para 3,3 V

A UART fica em **nível alto o tempo todo** quando está parada: sem proteção, a ESP recebe 5 V
continuamente no RX. Use um **divisor resistivo**:

```
PIC RC6 ──[ 1 kΩ ]──┬── ESP RX (GPIO6)
                    │
                  [ 2 kΩ ]
                    │
                   GND          5 V × 2k / (1k + 2k) = 3,33 V
```

(ou 10 kΩ + 20 kΩ; ou um conversor de nível bidirecional com BSS138)

### ESP TX → PIC RX (RC7) — pode não ser lido

O RC7 tem entrada **Schmitt trigger**: com o PIC em 5 V, nível alto garantido só a partir de
**0,8 × 5 V = 4,0 V**. Os 3,3 V da ESP ficam abaixo disso — pode funcionar numa placa e falhar
em outra, ou gerar erros de framing.

Solução confiável: **conversor de nível** (módulo BSS138 de 2 ou 4 canais, ou um buffer
74HCT125 alimentado em 5 V, que aceita 3,3 V como nível alto).

O teste da seção 8 mostra esse problema: `RX=0` (nada lido) ou erros de UART (`E:` > 0).

### RD0 → EN — já tratado pela biblioteca

Na **Alphalink**, o RD0 chega ao EN por um divisor (10 kΩ em série, 20 kΩ para o GND):

- **ligar:** RD0 vai a **5 V** e o divisor entrega **3,3 V** no EN;
- **resetar/desligar:** RD0 vai a **0 V**.

Com o RD0 solto, o resistor de 20 kΩ puxaria o EN para 0 V e a ESP ficaria em reset para sempre.
Por isso o padrão é `ESP_EN_DRENO_ABERTO 0`. Se o EN estiver ligado **direto**, sem divisor, use
`ESP_EN_DRENO_ABERTO 1`: a biblioteca solta o pino e o pull-up da ESP leva o EN a 3,3 V
(assim ela nunca põe 5 V no EN).

Placas ESP32-C3 SuperMini / DevKit já têm resistor de pull-up e capacitor no EN. Se for o módulo
ESP32-C3-MINI-1 sozinho, coloque **10 kΩ do EN para 3,3 V** e **1 µF do EN para GND**.

---

## 3. Firmware AT e pinos da ESP32-C3

- No firmware AT oficial da Espressif para ESP32-C3, os comandos AT usam a **UART1**:
  **TX = GPIO7** e **RX = GPIO6**, a **115200 baud**.
- A **UART0** (GPIO20 RX / GPIO21 TX — em muitas placas marcada como "RX/TX") só mostra o
  **log de boot** (`ESP-ROM:esp32c3-...`). Se o PIC estiver ligado nela, chega texto no boot,
  mas `AT` não responde. O teste identifica esse caso (`boot UART0`).
- Ao ligar/resetar, o firmware AT envia **`ready`** na UART de comandos.
- **Placas genéricas (ex.: ESP32-C3 SuperMini) normalmente saem de fábrica sem o firmware AT.**
  Se nenhum teste responde, confirme que a ESP foi gravada com o firmware AT (arquivo
  `factory_*.bin` da Espressif, gravado com esptool).

---

## 4. Como usar na Alpha IDE

1. Barra inferior: **PIC18F4550 · C**.
2. **Ferramentas → Adicionar biblioteca → esp_at**. A IDE insere `#include "esp_at.h"` e, no
   Ctrl+R, compila `esp_at.c` junto.

Programa mínimo:

```c
#include <xc.h>
#include "esp_at.h"

void main(void) {
    ESP_Iniciar(115200);
    ESP_Resetar(3000);                       // reinicia pela RD0 e espera "ready"

    if (ESP_Comando("AT", 1000) == ESP_OK) {
        LATDbits.LATD4 = 1;                  // ESP respondeu
    }
    TRISDbits.TRISD4 = 0;
    while (1) {
    }
}
```

Com o OLED:

```c
#include <xc.h>
#include "oled_sh1106.h"
#include "esp_at.h"

void main(void) {
    OLED_Iniciar();                          // primeiro: prepara o PIC e o display
    ESP_Iniciar(115200);
    ESP_Resetar(3000);
    if (ESP_Comando("AT", 1000) == ESP_OK) OLED_TextoCentro(3, "ESP OK");
    else                                   OLED_TextoCentro(3, "ESP sem resposta");
    while (1) {
    }
}
```

---

## 5. Configuração (`#define`)

No topo de `esp_at.h`:

| Define | Padrão | Significado |
|---|---|---|
| `ESP_FOSC` | `8000000UL` | Clock da CPU (Hz). Usado no baud e nos timeouts. |
| `ESP_BAUD_PADRAO` | `115200UL` | Baud usado quando a detecção falha. |
| `ESP_RESPOSTA_TAM` | `160` | Bytes guardados da última resposta (RAM). O excedente é descartado, mas `OK`/`ERROR` continuam sendo reconhecidos. |
| `ESP_EN_USAR` | `1` | `0` se o EN da ESP não estiver ligado ao PIC (as funções de EN não fazem nada). |
| `ESP_EN_LAT` / `ESP_EN_TRIS` | `LATDbits.LATD0` / `TRISDbits.TRISD0` | Pino ligado ao EN. |
| `ESP_EN_DRENO_ABERTO` | `0` | `0`: força nível alto — **padrão da Alphalink**, onde o divisor 10 kΩ/20 kΩ do RD0 baixa os 5 V para 3,3 V e, com o pino solto, puxaria o EN para 0 V (ESP presa em reset, `RX:0`). `1`: solta o pino para ligar — só com o EN ligado direto numa ESP com pull-up próprio, sem divisor. |

---

## 6. Referência das funções

Constantes de resultado: `ESP_OK` (0), `ESP_ERRO` (1), `ESP_TIMEOUT` (2).

### 6.1 UART

#### `void ESP_Iniciar(unsigned long baud)`

Configura a EUSART em RC6/RC7: 8 bits, sem paridade, 1 stop, gerador de baud de 16 bits
(`BRG16 = 1`, `BRGH = 1`) com o divisor arredondado para o mais próximo. Pode ser chamada de
novo para trocar o baud. Descarta a última resposta, mas **não zera os contadores** de
diagnóstico.

```c
ESP_Iniciar(115200);
```

#### `unsigned long ESP_BaudReal(void)`

O baud que o PIC gera de fato (seção 7). Ex.: pedindo 115200 com 8 MHz → **117647**.

#### `void ESP_EnviarByte(unsigned char b)` / `void ESP_Enviar(const char *texto)`

Envia bytes/texto sem acrescentar `\r\n`. **Enquanto espera o transmissor, continua lendo a
recepção** — com o eco da ESP ligado, os bytes voltam durante o envio e a FIFO de 2 bytes do
PIC estouraria.

```c
ESP_Enviar("AT+CIPSEND=5\r\n");
ESP_Enviar("teste");
```

#### `unsigned int ESP_Descartar(unsigned int ms)`

Lê e joga fora tudo o que chegar durante `ms` milissegundos. **Retorna** quantos bytes
chegaram. Útil depois de trocar o baud ou para ignorar mensagens assíncronas.

### 6.2 Controle pelo EN (RD0)

#### `void ESP_Ligar(void)`

EN em nível alto (com `ESP_EN_DRENO_ABERTO`: RD0 como entrada). A ESP roda.
Após reset do PIC o RD0 já é entrada, então a ESP liga sozinha — chame para garantir.

#### `void ESP_Desligar(void)`

EN em 0 V: a ESP fica parada (consumo mínimo).

#### `unsigned char ESP_Resetar(unsigned int espera_ms)`

1. Descarta o que estiver pendente.
2. EN em 0 V por **100 ms**.
3. Liga de novo e espera até `espera_ms` pela linha **`ready`**.

**Retorna:** `1` se `ready` chegou; `0` se não. O que chegou durante o boot fica em
`ESP_Resposta()` e `ESP_BytesResposta()` — o teste usa isso para detectar `ESP-ROM` (fios na
UART0) ou lixo (baud/nível).

A ESP32-C3 leva cerca de 0,3–1 s para enviar `ready`; use `espera_ms` ≥ 2000.

### 6.3 Comandos AT

#### `unsigned char ESP_Comando(const char *cmd, unsigned int timeout_ms)`

1. Descarta sobras de respostas anteriores.
2. Envia `cmd` + `\r\n`.
3. Lê até receber uma linha exatamente igual a **`OK`**, **`ERROR`** ou **`FAIL`**, ou até
   passar `timeout_ms`.

**Retorna:** `ESP_OK`, `ESP_ERRO` ou `ESP_TIMEOUT`. A resposta completa (sem `\r`) fica em
`ESP_Resposta()`.

Timeouts sugeridos:

| Comando | Timeout |
|---|---|
| `AT`, `ATE0`, `AT+GMR`, `AT+CWMODE=1` | 1000–2000 ms |
| `AT+CWJAP="rede","senha"` (conectar ao WiFi) | 15000–20000 ms |
| `AT+CIPSTART=...` (abrir conexão TCP) | 5000–10000 ms |

```c
if (ESP_Comando("ATE0", 1000) != ESP_OK) {
    // ESP não aceitou desligar o eco
}
```

> Bloqueante: o programa fica parado dentro da função até o fim ou o timeout.

#### `const char *ESP_Resposta(void)`

Texto da última resposta (ou do boot, após `ESP_Resetar`), com `\n` entre as linhas. Guarda até
`ESP_RESPOSTA_TAM − 1` bytes.

Exemplo — resposta de `AT+GMR`:

```
AT version:3.2.0.0(s-ec2dec2 - ESP32C3 - Apr 29 2024 03:49:32)
SDK version:v5.0.4-dirty
compile time(5d23ee32):Apr 29 2024 11:20:20
Bin version:3.2.0(MINI-1)

OK
```

#### `unsigned int ESP_BytesResposta(void)`

Bytes recebidos no último comando (ou no boot), incluindo `\r`.

#### `unsigned char ESP_Linha(const char *prefixo, char *destino, unsigned char tamanho)`

Procura na última resposta uma linha que **começa** com `prefixo` e copia **o restante** da linha
para `destino` (até `tamanho − 1` caracteres + `\0`). **Retorna** `1` se achou.
Com `prefixo = ""` copia a primeira linha.

```c
char versao[22];
ESP_Comando("AT+GMR", 2000);
if (ESP_Linha("AT version:", versao, sizeof(versao))) {
    OLED_Texto(6, 0, versao);        // "3.2.0.0(s-ec2dec2 - E"
}

char ip[20];
ESP_Comando("AT+CIFSR", 2000);       // +CIFSR:STAIP,"192.168.0.15"
ESP_Linha("+CIFSR:STAIP,", ip, sizeof(ip));
```

#### `unsigned long ESP_DetectarBaud(void)`

Tenta `AT` (2 vezes, 500 ms cada) em **115200, 9600, 57600 e 38400**. Deixa a UART no baud que
respondeu e o **retorna**; se nenhum responder, volta para `ESP_BAUD_PADRAO` e retorna `0`.
Leva até ~4,2 s quando nada responde.

### 6.4 Diagnóstico

#### `unsigned long ESP_TotalRecebido(void)`

Bytes recebidos desde o início (ou desde `ESP_ZerarContadores`). `0` depois de vários comandos
= nada chega ao RC7 (fio, nível de tensão ou ESP sem firmware AT na UART ligada).

#### `unsigned char ESP_ErrosUART(void)`

Erros de **framing** (byte com stop bit errado — baud diferente ou nível de tensão ruim) e
**overrun** (bytes perdidos). Satura em 255.

#### `void ESP_ZerarContadores(void)`

Zera `ESP_TotalRecebido` e `ESP_ErrosUART`.

---

## 7. Baud rate com cristal de 8 MHz

`baud real = 8 000 000 / (4 × (n + 1))`, com `n` arredondado:

| Pedido | `n` (SPBRGH:SPBRG) | Real | Erro |
|---|---|---|---|
| 115200 | 16 | 117647 | +2,1 % |
| 57600 | 34 | 57143 | −0,8 % |
| 38400 | 51 | 38462 | +0,2 % |
| 9600 | 207 | 9615 | +0,2 % |

Até ~3 % costuma funcionar. Os **+2,1 % em 115200** são o ponto mais sensível: se aparecerem
erros de framing só em 115200, configure a ESP para 57600 ou 38400 (`AT+UART_DEF=38400,8,1,0,0`)
e use esse baud no PIC.

---

## 8. Projeto `teste_esp_at` — teste de comunicação básica

Abra `projetos/teste_esp_at/teste_esp_at.c`, **Ctrl+R**, **Ctrl+E**, resete o PIC.
Usa as bibliotecas `oled_sh1106` e `esp_at`.

### O que ele faz

| Linha do OLED | Etapa |
|---|---|
| 0 | `ESP32-C3 AT` |
| 1 | **Reset** pela RD0 e espera `ready` (3 s) |
| 2 | **Baud** — `ESP_DetectarBaud()` |
| 3 | **AT** |
| 4 | **ATE0** — desliga o eco |
| 5 | **AT+GMR** — versão do firmware |
| 6 | versão do firmware, ou a **dica do problema** |
| 7 | `OK`/`FALHOU` + bytes recebidos + erros; depois, teste contínuo `AT ok/total` a cada ~3 s |

LED em RD4: **1 Hz** = comunicação OK; **5 Hz** = falhou.

### Resultado esperado (tudo certo)

```
ESP32-C3  AT
Reset          ready
Baud          115200
AT                OK
ATE0              OK
AT+GMR            OK
3.2.0.0(s-ec2dec2 - E
AT 6/6 RX:243 E:0
```

### Como ler os resultados

| Linha 1 (Reset) | Linha 6 | Significado | O que fazer |
|---|---|---|---|
| `ready` | versão | Tudo certo | — |
| `sem resposta` | versão | EN não ligado ao RD0 (ou sem pull-up), mas a UART funciona | Verifique RD0 → EN; pode definir `ESP_EN_USAR 0` |
| `sem resposta` | `RX=0: fio/nivel RC7` | Nada chega ao PIC | TX da ESP → RC7? GND comum? Conversor de nível no RC7 (seção 2)? ESP tem firmware AT? |
| `boot UART0` | `UART0? AT=GPIO6/7` | PIC ligado na UART0 da ESP (só log de boot) | Mude para GPIO7 (TX) / GPIO6 (RX) |
| `N bytes` | `Bytes sem OK: baud?` | Chegam bytes, mas corrompidos (`E:` alto) | Nível de tensão no RC7 ou baud: veja seções 2 e 7 |
| `N bytes` | versão, com `Baud 9600` (ou outro) | ESP configurada em outro baud; `ready` chegou corrompido em 115200 | Normal — o teste achou o baud certo |

Linha 7 no teste contínuo: `AT 5/6` → uma resposta falhou; `E:` subindo → ruído/nível.

### Como foi validado

Antes de ir para a placa, o programa foi compilado no PC com um `xc.h` falso e executado contra
uma **ESP32-C3 simulada** (tempo, baud, FIFO de 2 bytes do PIC, eco, EN, boot). Cenários
verificados: tudo certo, firmware em 9600, ESP muda, fios na UART0, bytes corrompidos e EN
desligado — cada um mostra a tela e a dica da tabela acima. Também compila pela IDE (Ctrl+R)
e o `.hex` passa na verificação de gravação. **Ainda precisa ser confirmado no hardware.**

---

## 9. Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| Sempre `ESP_TIMEOUT`, `ESP_TotalRecebido() == 0` | TX da ESP não chega / 3,3 V não lido / ESP sem firmware AT / fios trocados | Seções 2 e 3 |
| Chega texto só no boot (`ESP-ROM...`) | PIC na UART0 | Use GPIO6/GPIO7 |
| `ESP_ErrosUART()` subindo | Baud com erro alto ou nível de tensão | Tente 38400 (seção 7) e conversor de nível |
| `ESP_Resetar` retorna 0, mas `AT` funciona | EN sem ligação/pull-up | Verifique RD0 → EN e o pull-up |
| ESP reinicia sozinha | Alimentação 3,3 V fraca (picos de ~350 mA no WiFi) | Regulador ≥ 500 mA + capacitor 100–470 µF perto da ESP |
| PIC travou dentro de `ESP_Comando` | Não trava: aguarda `timeout_ms`. Timeouts longos parecem travamento | Reduza o timeout |
| Outro código usando Timer0 parou | A biblioteca reconfigura o Timer0 | Use Timer1/Timer3 no seu programa |

---

## 10. Limitações

- **Bloqueante e sem interrupções:** a recepção só acontece dentro das funções da biblioteca.
  Mensagens que a ESP envia sozinha (ex.: `+IPD`, `WIFI DISCONNECT`) entre um comando e outro
  podem ser perdidas se chegarem mais de 2 bytes — a FIFO do PIC tem 2 bytes.
- **Usa o Timer0.**
- Reconhece o fim da resposta só por linhas `OK`, `ERROR` ou `FAIL`. Comandos que respondem
  com `>` (ex.: `AT+CIPSEND`) precisam de `ESP_Enviar` + `ESP_Descartar`/leitura própria.
- Guarda no máximo `ESP_RESPOSTA_TAM − 1` bytes da resposta.
