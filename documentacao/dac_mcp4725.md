# Biblioteca `dac_mcp4725` — DAC de 12 bits no PIC18F4550

Biblioteca da Alpha IDE para o **MCP4725** (Microchip), um DAC de 12 bits (0..4095) controlado
por I2C. Gera tensão analógica de 0 V até a alimentação do chip. Divide o barramento I2C com o
OLED (`oled_sh1106`).

Arquivos: `bibliotecas/pic18_xc8/dac_mcp4725/` (`dac_mcp4725.h`, `dac_mcp4725.c`, `biblioteca.json`)
Projeto de exemplo: `projetos/teste_dac/`

---

## Sumário

1. [Ligação](#1-ligação)
2. [Como usar na Alpha IDE](#2-como-usar-na-alpha-ide)
3. [Configuração (`#define`)](#3-configuração-define)
4. [Tensão de saída](#4-tensão-de-saída)
5. [Referência das funções](#5-referência-das-funções)
6. [Projeto `teste_dac`](#6-projeto-teste_dac)
7. [Problemas comuns](#7-problemas-comuns)
8. [Limitações](#8-limitações)

---

## 1. Ligação

| PIC18F4550 | Pino | MCP4725 (módulo) | Observação |
|---|---|---|---|
| RB0 / SDA | 33 | SDA | mesmo fio do OLED |
| RB1 / SCL | 34 | SCL | mesmo fio do OLED |
| 5 V | — | VCC | a saída vai de 0 a VCC |
| GND | 12/31 | GND | |
| — | — | OUT (VOUT) | saída analógica: meça aqui |
| — | — | A0 | GND → endereço **0x60**; VCC → **0x61** |

- Os módulos já têm resistores de pull-up no SDA/SCL. Com OLED e DAC no mesmo barramento há dois
  pares de pull-ups em paralelo; isso funciona.
- Endereços: MCP4725**A0** = 0x60/0x61, **A1** = 0x62/0x63, **A2** = 0x64/0x65. `DAC_Iniciar`
  procura de 0x60 a 0x67 sozinho.
- A saída fornece/absorve poucos mA (~25 mA em curto). Para cargas, use um buffer (amp-op).

---

## 2. Como usar na Alpha IDE

```c
#include <xc.h>
#include "oled_sh1106.h"     /* opcional */
#include "dac_mcp4725.h"

void main(void) {
    OLED_Iniciar();                    /* se usar o OLED, inicie antes */
    if (DAC_Iniciar()) {
        DAC_EscreverMilivolts(1800);   /* 1,8 V em VOUT */
    }
    while (1) { }
}
```

Basta o `#include`: o **Ctrl+R** encontra e compila `dac_mcp4725.c` junto. Para inserir o
include pelo menu: **Ferramentas → Adicionar biblioteca → dac_mcp4725** (com PIC18F4550
selecionado na barra inferior).

**Ordem de inicialização:** o primeiro a iniciar (`OLED_Iniciar` ou `DAC_Iniciar`) configura o
I2C. `DAC_Iniciar` vê que o MSSP já está ligado e **não** o reconfigura.

---

## 3. Configuração (`#define`)

Em `dac_mcp4725.h`:

| Define | Padrão | Significado |
|---|---|---|
| `DAC_FOSC` | `8000000UL` | clock da CPU, em Hz (sua placa: 8 MHz) |
| `DAC_I2C_HZ` | `100000UL` | velocidade do I2C, se o DAC for o primeiro a ligar o MSSP |
| `DAC_ENDERECO` | `0x60` | endereço testado primeiro |
| `DAC_VREF_MV` | `5000U` | tensão que alimenta o MCP4725, em mV (use `3300U` se for 3,3 V) |
| `DAC_PREPARAR_PIC` | `1` | desliga USB/interrupções deixados pelo bootloader HID |
| `DAC_MAXIMO` | `4095U` | valor máximo (12 bits) — não altere |

> Meça o VCC do módulo com o multímetro e coloque o valor real em `DAC_VREF_MV` (ex.: `4960U`):
> as conversões em milivolts ficam mais precisas.

---

## 4. Tensão de saída

O MCP4725 usa a **própria alimentação** como referência:

```
VOUT = VCC × valor / 4096
```

| valor | VOUT (VCC = 5,000 V) | VOUT (VCC = 3,300 V) |
|---|---|---|
| 0 | 0,000 V | 0,000 V |
| 1 | 1,22 mV (1 LSB) | 0,81 mV |
| 1024 | 1,250 V | 0,825 V |
| 2048 | 2,500 V | 1,650 V |
| 3071 | 3,749 V | 2,474 V |
| 4095 | 4,999 V | 3,299 V |

Se o VCC variar (USB costuma dar entre 4,75 e 5,25 V), a saída varia na mesma proporção.

---

## 5. Referência das funções

Todas as funções que falam com o chip retornam **1 = sucesso (ACK)** e **0 = falhou**.

### Inicialização

#### `unsigned char DAC_Iniciar(void)`
Prepara o PIC (se `DAC_PREPARAR_PIC`), configura o I2C se ainda não estiver configurado, espera
10 ms e procura o DAC: primeiro em `DAC_ENDERECO`, depois de 0x60 a 0x67.
Retorna 1 se encontrou. Chame **antes** de ligar interrupções próprias.

```c
if (!DAC_Iniciar()) {
    OLED_Texto(7, 0, "DAC nao encontrado");
}
```

#### `unsigned char DAC_Conectado(void)`
Testa se o DAC ainda responde no endereço em uso.

#### `unsigned char DAC_Endereco(void)`
Endereço de 7 bits em uso (ex.: `0x60`), ou 0 se nenhum DAC foi encontrado.

#### `void DAC_UsarEndereco(unsigned char endereco)`
Troca o endereço usado pelas próximas chamadas — para controlar **dois DACs**:

```c
DAC_UsarEndereco(0x60); DAC_EscreverMilivolts(1000);   /* DAC 1 */
DAC_UsarEndereco(0x61); DAC_EscreverMilivolts(4000);   /* DAC 2 */
```
(`DAC_Valor()` guarda apenas o último valor escrito, de qualquer DAC.)

#### `unsigned char DAC_Responde(unsigned char endereco)`
Retorna 1 se **qualquer** chip I2C responde nesse endereço. Útil para varrer o barramento:

```c
unsigned char e;
for (e = 0x08; e <= 0x77; e++)
    if (DAC_Responde(e)) { /* achou alguém em e */ }
```

### Saída

#### `unsigned char DAC_Escrever(unsigned int valor)`
Escreve o valor bruto 0..4095 (acima disso vira 4095). Usa o comando rápido de 2 bytes — a
forma mais veloz. Liga a saída se estava desligada.

#### `unsigned char DAC_EscreverMilivolts(unsigned int mv)`
Converte milivolts para valor (com `DAC_VREF_MV`) e escreve. `mv >= DAC_VREF_MV` → 4095.

```c
DAC_EscreverMilivolts(3300);   /* 3,3 V → valor 2703 com VCC de 5 V */
```

#### `unsigned char DAC_EscreverPorcentagem(unsigned char pct)`
0..100 % da escala (0 → 0, 50 → 2048, 100 → 4095).

#### `unsigned int DAC_Valor(void)`
Último valor passado a `DAC_Escrever`/`Milivolts`/`Porcentagem`/`SalvarEEPROM`.

#### `unsigned int DAC_MilivoltsParaValor(unsigned int mv)` / `unsigned int DAC_ValorParaMilivolts(unsigned int valor)`
Só fazem a conta (não falam com o chip). Arredondam para o mais próximo.

```c
OLED_Numero(4, 0, DAC_ValorParaMilivolts(DAC_Valor()));   /* mostra os mV atuais */
```

#### `unsigned char DAC_Desligar(unsigned char modo)`
Desliga a saída (o chip passa a consumir ~60 nA) e liga VOUT ao GND por um resistor interno:

| `modo` | VOUT |
|---|---|
| `DAC_PD_1K` | 1 kΩ para GND |
| `DAC_PD_100K` | 100 kΩ para GND |
| `DAC_PD_500K` | 500 kΩ para GND (valor inválido também cai aqui) |

O valor do registrador é mantido.

#### `unsigned char DAC_Ligar(void)`
Religa a saída com `DAC_Valor()`.

### EEPROM interna

O MCP4725 tem uma EEPROM que guarda **o valor e o modo carregados quando ele é energizado**.

#### `unsigned char DAC_SalvarEEPROM(unsigned int valor)`
Escreve o valor na saída **e** na EEPROM (saída ligada) e espera a gravação terminar
(normalmente 25 ms, máximo 50 ms; a função desiste após ~60 ms e retorna 0).

> A EEPROM aguenta cerca de **1 milhão de gravações**. Nunca chame dentro de um loop:
> leia antes com `DAC_Ler` e grave só se for diferente, como o `teste_dac` faz.

```c
DAC_Estado e;
if (DAC_Ler(&e) && e.valor_eeprom != 0) DAC_SalvarEEPROM(0);   /* começa em 0 V */
```

### Leitura

#### `unsigned char DAC_Ler(DAC_Estado *estado)`
Lê os 5 bytes de estado do chip:

| Campo | Conteúdo |
|---|---|
| `valor` | registrador atual (0..4095) — deve ser igual a `DAC_Valor()` |
| `desligado` | 0 = saída ligada; 1..3 = `DAC_PD_1K`/`100K`/`500K` |
| `valor_eeprom` | valor que será carregado ao energizar |
| `desligado_eeprom` | modo que será carregado ao energizar |
| `pronto` | 1 = EEPROM livre; 0 = gravando |
| `por` | 1 = alimentação ok (power-on reset concluído) |

```c
DAC_Estado e;
if (DAC_Ler(&e) && e.valor == DAC_Valor()) { /* o chip recebeu o valor */ }
```

### Formas de onda

#### `unsigned int DAC_Seno(unsigned char angulo)`
`angulo` 0..255 representa 0..360°. Retorna 0..4095 (centro 2048), a partir de uma tabela de
64 pontos com interpolação.

#### `unsigned int DAC_Triangulo(unsigned char angulo)`
Sobe de 0 a ~4064 em `angulo` 0..127 e desce em 128..255.

```c
unsigned char a = 0;
while (1) {
    DAC_Escrever(DAC_Seno(a));
    a += 4;                 /* 64 amostras por ciclo; a += 8 → 32 amostras, dobro da frequência */
}
```

A frequência depende da velocidade do I2C: cada escrita leva ~0,3–0,5 ms a 100 kHz, então um
seno de 64 pontos fica na casa de **dezenas de Hz** (o `teste_dac` mede e mostra na tela).
Para uma frequência exata, escreva as amostras a partir de uma interrupção de timer.

#### `unsigned char DAC_Rampa(unsigned int de, unsigned int ate, unsigned int passos, unsigned int atraso_ms)`
Vai de `de` até `ate` (sobe ou desce) em `passos` degraus, esperando `atraso_ms` em cada um.
Bloqueia até terminar. Retorna 0 se alguma escrita falhar.

```c
DAC_Rampa(0, 4095, 100, 20);    /* 0 → 5 V em ~2 s */
DAC_Rampa(4095, 0, 10, 500);    /* 5 V → 0 em 10 degraus de 0,5 s */
```

---

## 6. Projeto `teste_dac`

Abra `projetos/teste_dac/teste_dac.c`, **Ctrl+R** (compilar) e **Ctrl+E** (gravar).

Tela:

```
0  DAC MCP4725
1  Endereco            0x60
2  Niveis           3/5 50%      ← etapa
3  Valor               2048
4  Tensao           2,500 V      ← calculada com DAC_VREF_MV
5  [██████████████          ]    ← barra 0..100 %
6  Lido             2048 OK      ← lido de volta do chip
7  Meca VOUT c/ multim.          ← dica
```

Sequência (repete sem parar; o LED em RD4 pisca durante o teste):

| Etapa | Duração | O que medir |
|---|---|---|
| EEPROM (só no início) | 1,5 s | grava 0 na EEPROM, **se** ainda não estiver 0 |
| Níveis 0/25/50/75/100 % | 2 s cada | multímetro em VOUT: 0 / 1,25 / 2,5 / 3,75 / 5 V |
| Rampa | ~3 s | tensão subindo em 33 degraus |
| Seno (64 pontos) | 5 s | osciloscópio; ao final a linha 6 mostra a frequência |
| Triângulo (32 pontos) | 5 s | osciloscópio |
| Desligado 500k | 2 s | VOUT ≈ 0 V; linha 6 mostra `2048 PD` |

| Linha 6 | Significado |
|---|---|
| `Lido 2048 OK` | o chip tem o valor escrito |
| `Lido ... DIF` | chegou valor diferente — ruído no I2C |
| `Lido ERRO I2C` | o DAC não respondeu à leitura |
| `Lido 2048 PD` | saída desligada (etapa "Desligado") |

**Sem DAC:** a tela mostra `DAC nao encontrado` e a lista de endereços que respondem no I2C,
e tenta de novo a cada 2 s. Com só o OLED ligado, aparece apenas `0x3C`. Se o DAC for
desconectado durante o teste, aparece `DAC sem resposta` e o programa volta a procurar.

Validação: o programa foi executado no PC contra um OLED e um MCP4725 simulados. Foram testados
DAC presente, ausente, no endereço 0x61, EEPROM já em 0 e DAC removido e reconectado. Também
compila no XC8 v3.00 pela IDE (~10,5 KB de flash).

---

## 7. Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `DAC nao encontrado`, lista só `0x3C` | DAC sem alimentação ou SDA/SCL trocados/soltos | conferir VCC/GND do módulo e os fios RB0→SDA, RB1→SCL |
| lista vazia (`nenhum`) e OLED apagado | barramento travado ou sem pull-ups | desligar a placa; conferir pull-ups de 4,7 kΩ |
| tensão medida ~5 % diferente da tela | VCC do módulo ≠ 5,000 V | medir VCC e ajustar `DAC_VREF_MV` |
| VOUT cai ao ligar uma carga | saída do DAC sem força | buffer com amp-op (seguidor de tensão) |
| ao energizar, VOUT começa num valor estranho | EEPROM de fábrica | rode o `teste_dac` uma vez (grava 0) ou use `DAC_SalvarEEPROM` |
| seno lento / "degraus" visíveis | limite do I2C a 100 kHz | menos pontos (`a += 8`) ou `OLED_I2C_HZ`/`DAC_I2C_HZ` em 400000UL |

---

## 8. Limitações

- A saída não passa de VCC do módulo (5 V) e depende da estabilidade dessa alimentação.
- As funções são bloqueantes; `DAC_Rampa` e `DAC_SalvarEEPROM` usam `__delay_ms`.
- Chamar funções do DAC ou do OLED **de dentro de interrupções e do programa principal ao mesmo
  tempo** corrompe o barramento I2C — use um só contexto.
- O modo "General Call" (reset/wake-up por endereço 0x00) não é usado.
