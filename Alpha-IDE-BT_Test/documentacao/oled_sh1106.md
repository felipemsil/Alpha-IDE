# Biblioteca `oled_sh1106` — OLED I2C para PIC18F4550

Biblioteca da Alpha IDE para o display OLED 128×64 (SH1106 de 1.3" ou SSD1306 de 0.96")
no PIC18F4550 com XC8. Tem fonte completa (maiúsculas, minúsculas, números, pontuação e
acentos), texto grande e o ícone **LOBO**.

Arquivos: `bibliotecas/pic18_xc8/oled_sh1106/`

| Arquivo | Conteúdo |
|---|---|
| `oled_sh1106.h` | Configuração e declaração de todas as funções |
| `oled_sh1106.c` | Driver I2C (MSSP) e desenho |
| `oled_sh1106_dados.h/.c` | Fonte 5×7 e bitmaps dos ícones (gerados — não edite à mão) |
| `biblioteca.json` | Nome, versão e linha de `#include` usada pela IDE |

---

## Sumário

1. [Ligação](#1-ligação)
2. [Como usar na Alpha IDE](#2-como-usar-na-alpha-ide)
3. [Coordenadas da tela](#3-coordenadas-da-tela)
4. [Regra mais importante: sem framebuffer](#4-regra-mais-importante-sem-framebuffer)
5. [Configuração (`#define`)](#5-configuração-define)
6. [Referência das funções](#6-referência-das-funções)
   - [Inicialização e controle](#61-inicialização-e-controle)
   - [Limpeza](#62-limpeza)
   - [Texto normal](#63-texto-normal)
   - [Texto grande](#64-texto-grande)
   - [Ícones e desenho](#65-ícones-e-desenho)
7. [Caracteres suportados](#7-caracteres-suportados)
8. [Criando um bitmap próprio](#8-criando-um-bitmap-próprio)
9. [Exemplos completos](#9-exemplos-completos)
10. [Problemas comuns](#10-problemas-comuns)
11. [Mesma API no Arduino e no MicroPython](#11-mesma-api-no-arduino-e-no-micropython)

---

## 1. Ligação

No PIC18F4550 o I2C por hardware (módulo MSSP) **só existe em RB0 e RB1**.

| Display | PIC18F4550 |
|---|---|
| SDA | **RB0** — pino 33 |
| SCL | **RB1** — pino 34 |
| VCC | 3.3 V ou 5 V |
| GND | GND |

> ⚠ Não use RC3/RC4. **RC3 não existe** no PIC18F4550 (o pino 18 é o VUSB) e **RC4 é o D−
> do USB** (pino 23). Comentários antigos de alguns projetos estavam errados.

Os módulos OLED comuns já têm resistores de pull-up (4,7 kΩ) em SDA/SCL.

---

## 2. Como usar na Alpha IDE

1. Selecione **PIC18F4550 · C** na barra inferior.
2. **Ferramentas → Adicionar biblioteca → oled_sh1106** (ou o botão *Adicionar ao código* no
   Gerenciador de Bibliotecas). A IDE insere:
   ```c
   #include "oled_sh1106.h"
   ```
3. **Chame as funções.** O `#include` sozinho não faz nada — é preciso chamar
   `OLED_Iniciar()` e as funções de desenho. Não mantenha no mesmo arquivo um driver
   próprio (`I2C_Init`, `OLED_Init`...): use só as funções da biblioteca.
4. **Ctrl+R** compila. A IDE encontra `oled_sh1106.c` e `oled_sh1106_dados.c` sozinha e os
   compila junto (o log mostra `Bibliotecas: oled_sh1106.c, oled_sh1106_dados.c`).
5. **Ctrl+E** grava; resete o PIC.

Programa mínimo:

```c
#include <xc.h>
#include "oled_sh1106.h"

void main(void) {
    if (OLED_Iniciar()) {
        OLED_TextoCentro(3, "Olá, PIC!");
    }
    while (1) {
    }
}
```

> Salve o arquivo em **UTF-8** (padrão da IDE) para os acentos funcionarem.

---

## 3. Coordenadas da tela

A tela tem **128 colunas × 64 linhas de pixels**, mas a biblioteca trabalha em
**páginas**: cada página é uma faixa de 8 pixels de altura.

```
            coluna 0                                    coluna 127
            │                                                 │
 página 0 → ┌─────────────────────────────────────────────────┐  pixels   0..7
 página 1 → │                                                 │  pixels   8..15
 página 2 → │                                                 │  pixels  16..23
 página 3 → │                                                 │  pixels  24..31
 página 4 → │                                                 │  pixels  32..39
 página 5 → │                                                 │  pixels  40..47
 página 6 → │                                                 │  pixels  48..55
 página 7 → └─────────────────────────────────────────────────┘  pixels  56..63
```

| Elemento | Altura | Largura |
|---|---|---|
| Caractere normal | 1 página | 6 colunas (5 da letra + 1 de espaço) → **21 caracteres por linha** |
| Caractere grande | 2 páginas | 12 colunas → **10 caracteres por linha** |
| `LOBO` | 6 páginas | 48 colunas |
| `LOBO_P` | 3 páginas | 24 colunas |

Para calcular onde algo termina: `coluna_final = coluna + largura − 1`.
Exemplo: `"Wolf Pi 0"` (9 caracteres) na coluna 60 vai até a coluna 60 + 54 − 1 = 113.

---

## 4. Regra mais importante: sem framebuffer

O PIC18F4550 tem só 2 KB de RAM, então a biblioteca **não guarda a tela na memória**:
cada função escreve direto no display.

Consequência: **cada desenho substitui a área inteira que ocupa** (todas as colunas nas
páginas usadas), inclusive os pixels "apagados" do caractere. Não dá para sobrepor dois
itens — o último apaga o anterior naquela área.

```c
OLED_Icone(0, 104, LOBO_P);         // lobo pequeno: páginas 0..2, colunas 104..127
OLED_TextoGrande(2, 60, "LOBO");    // páginas 2..3, colunas 60..107
// ✗ a página 2, colunas 104..107, era do lobo e foi sobrescrita pelo último "O"
```

Planeje o layout para que os itens não dividam página + coluna. O exemplo da seção 9
mostra um layout que funciona.

---

## 5. Configuração (`#define`)

No topo de `oled_sh1106.h`. Depois de alterar, recompile (Ctrl+R).

| Define | Padrão | Significado |
|---|---|---|
| `OLED_FOSC` | `8000000UL` | Clock da CPU em Hz. Usado nos atrasos e no cálculo da velocidade do I2C. **Precisa ser o clock real** (8 MHz na sua placa). |
| `OLED_I2C_HZ` | `100000UL` | Velocidade do I2C. `SSPADD = OLED_FOSC / (4 × OLED_I2C_HZ) − 1` → 19 com 8 MHz/100 kHz. |
| `OLED_ENDERECO` | `0x3C` | Endereço I2C de 7 bits. Alguns módulos usam `0x3D`. |
| `OLED_COL_OFFSET` | `2` | O SH1106 tem 132 colunas internas e mostra as 128 do meio. Use `0` para SSD1306. |
| `OLED_SSD1306` | `0` | `1` para display SSD1306 (0.96"): troca o comando de alimentação interna. |
| `OLED_PREPARAR_PIC` | `1` | `OLED_Iniciar()` desliga USB e interrupções deixados ligados pelo bootloader. Veja a seção 6.1. |

Constantes somente leitura: `OLED_LARGURA` (128), `OLED_PAGINAS` (8), `LOBO` (0), `LOBO_P` (1).

**Para SSD1306 (0.96"):** `OLED_COL_OFFSET 0` e `OLED_SSD1306 1`.

---

## 6. Referência das funções

Todos os parâmetros são `unsigned char` (0..255) salvo indicação. Parâmetros fora da tela são
tratados sem travar: a função recorta ou não desenha.

### 6.1 Inicialização e controle

#### `unsigned char OLED_Iniciar(void)`

Prepara tudo e deixa a tela limpa e ligada. **Chame uma vez, no começo do `main`.**

Passo a passo:

1. **Prepara o PIC** (se `OLED_PREPARAR_PIC` = 1): zera `INTCON`, `INTCON3`, `PIE1`, `PIE2`,
   `UIE`, `UCON` e desliga os comparadores (`CMCON = 0x07`).
   *Por quê:* o bootloader HID salta para o seu programa **sem reset de hardware**, deixando
   USB e interrupções ligados. Sem rotina de interrupção no programa, uma interrupção
   travaria o PIC.
2. Espera **300 ms** (o display estabiliza depois de ligado).
3. Configura o I2C: deixa RB0/RB1 digitais (`ADCON1` com PCFG ≥ 5 — AN0..AN9 continuam como
   estavam), libera o barramento caso o display tenha ficado preso no meio de um byte
   (até 9 pulsos de clock + STOP), e liga o MSSP a 100 kHz.
4. Testa se o display responde no endereço. Se não, espera mais 200 ms e tenta de novo.
5. Com a tela **apagada**, envia a configuração (a mesma sequência testada no `teste_oled.c`),
   limpa a memória do display e só então liga a tela — nunca aparece lixo.

**Retorna:** `1` se o display respondeu; `0` se não (nada mais é enviado).

```c
unsigned char ok = OLED_Iniciar();
if (!ok) {
    // display não respondeu: verifique fiação, alimentação e OLED_ENDERECO
}
```

> ⚠ **Interrupções próprias:** configure-as **depois** de `OLED_Iniciar()`, porque ele zera
> `INTCON`/`PIE1`/`PIE2`. Ou defina `OLED_PREPARAR_PIC 0` e faça a limpeza você mesmo.
>
> Se o seu programa precisa de `ADCON1 = 0x0F` (todos os pinos digitais), faça isso depois
> de `OLED_Iniciar()` — não atrapalha o I2C.

---

#### `unsigned char OLED_Conectado(void)`

Envia só o endereço do display e verifica a resposta (ACK). Não altera nada na tela.

**Retorna:** `1` se respondeu, `0` se não. Útil para detectar display desconectado em tempo
de execução.

```c
if (!OLED_Conectado()) {
    LATDbits.LATD4 = 1;   // acende um LED de erro
}
```

---

#### `void OLED_Ligar(void)` / `void OLED_Desligar(void)`

- `OLED_Desligar()` apaga o painel (consumo mínimo). **O conteúdo é mantido** na memória do
  display.
- `OLED_Ligar()` acende de novo, mostrando o que já estava desenhado. Espera 100 ms para a
  alimentação interna estabilizar.

Truque para montar uma tela sem o usuário ver o desenho acontecendo:

```c
OLED_Desligar();
OLED_Limpar();
OLED_Icone(1, 4, LOBO);
OLED_TextoGrande(1, 60, "LOBO");
OLED_Ligar();              // aparece tudo de uma vez
```

---

#### `void OLED_Contraste(unsigned char nivel)`

Brilho de `0` (mínimo) a `255` (máximo). O padrão após `OLED_Iniciar()` é `128` (0x80).
Brilho menor = menos corrente e menos desgaste do OLED.

```c
OLED_Contraste(30);    // noturno
OLED_Contraste(255);   // máximo
```

---

#### `void OLED_Inverter(unsigned char inverter)`

`1` = cores invertidas (fundo aceso, desenho apagado); `0` = normal. Afeta a tela inteira e
é instantâneo (não redesenha nada). Bom para alertas piscantes:

```c
OLED_Inverter(1); __delay_ms(200);
OLED_Inverter(0);
```

---

### 6.2 Limpeza

#### `void OLED_Limpar(void)`

Apaga a tela inteira (as 8 páginas). É a operação mais demorada da biblioteca (escreve
todos os 132 bytes de cada página), então evite chamá-la em loops rápidos — prefira limpar
só a área que mudou.

#### `void OLED_LimparPagina(unsigned char pagina)`

Apaga uma página inteira (`0..7`). Útil antes de reescrever uma linha de texto de tamanho
variável.

```c
OLED_LimparPagina(6);
OLED_Texto(6, 0, "Novo status");
```

#### `void OLED_LimparArea(unsigned char pagina, unsigned char coluna, unsigned char largura, unsigned char paginas)`

Apaga um retângulo: começa em `pagina`/`coluna`, com `largura` colunas e `paginas` de altura.
O que passar da borda direita ou inferior é ignorado.

```c
// apaga só o número na linha 7, colunas 36..59
OLED_LimparArea(7, 36, 24, 1);
```

---

### 6.3 Texto normal

Fonte 5×7: cada caractere ocupa 5 colunas + 1 de espaço e **1 página**.

#### `void OLED_Texto(unsigned char pagina, unsigned char coluna, const char *texto)`

Escreve `texto` a partir de `pagina`/`coluna`.

- Caracteres que não caberiam inteiros antes da coluna 127 **não são desenhados** (o texto é
  cortado, não quebra linha).
- `pagina` ≥ 8: não desenha nada.
- Caractere desconhecido aparece como `?`.
- Aceita texto de uma variável (RAM) ou literal.

```c
OLED_Texto(0, 0, "Temperatura:");
OLED_Texto(2, 12, "ação é 25°C");
```

> Como não há framebuffer, o texto novo **só apaga as colunas que ocupa**. Se escrever
> `"10"` onde antes havia `"100"`, o último `0` antigo continua lá — limpe a área antes
> (`OLED_LimparArea` ou `OLED_LimparPagina`), ou complete com espaços: `"10 "`.

#### `void OLED_TextoCentro(unsigned char pagina, const char *texto)`

Igual a `OLED_Texto`, com a coluna calculada para centralizar: `(128 − largura) / 2`. Se o
texto não couber, começa na coluna 0 e é cortado.

```c
OLED_TextoCentro(3, "PIC FUNCIONAL");
```

#### `void OLED_Numero(unsigned char pagina, unsigned char coluna, long valor)`

Escreve um número inteiro com sinal (−2147483648 .. 2147483647) em decimal, sem zeros à
esquerda.

```c
int leitura = 512;
OLED_Texto(7, 0, "ADC:");
OLED_LimparArea(7, 30, 30, 1);      // apaga o valor anterior
OLED_Numero(7, 30, leitura);
```

Para casas decimais, divida em parte inteira e fracionária:

```c
int t10 = 253;                       // 25,3 °C multiplicado por 10
OLED_Numero(4, 0, t10 / 10);         // "25"
OLED_Texto(4, 12, ",");
OLED_Numero(4, 18, t10 % 10);        // "3"
OLED_Texto(4, 24, "°C");
```

#### `unsigned char OLED_LarguraTexto(const char *texto)`

Quantas colunas o texto ocupará em tamanho normal (`caracteres × 6`). Acentos UTF-8 contam
como 1 caractere. Use para alinhar à direita:

```c
const char *s = "v1.0";
OLED_Texto(0, 128 - OLED_LarguraTexto(s), s);
```

---

### 6.4 Texto grande

Mesma fonte ampliada 2× (cada pixel vira 2×2): 10 colunas + 2 de espaço por caractere e
**2 páginas** (`pagina` e `pagina + 1`).

#### `void OLED_TextoGrande(unsigned char pagina, unsigned char coluna, const char *texto)`

- Ocupa as páginas `pagina` e `pagina + 1` → `pagina` pode ir de 0 a 6. Com `pagina` = 7 não
  desenha.
- Corta caracteres que não caibam inteiros (10 por linha a partir da coluna 0).

```c
OLED_TextoGrande(1, 60, "LOBO");
```

#### `void OLED_TextoGrandeCentro(unsigned char pagina, const char *texto)`

Centraliza horizontalmente: `(128 − largura) / 2`.

```c
OLED_TextoGrandeCentro(2, "25°C");
```

#### `unsigned char OLED_LarguraTextoGrande(const char *texto)`

Colunas ocupadas em tamanho grande (`caracteres × 12`).

---

### 6.5 Ícones e desenho

#### `void OLED_Icone(unsigned char pagina, unsigned char coluna, unsigned char icone)`

Desenha um ícone da biblioteca com o canto superior esquerdo em `pagina`/`coluna`.

| Ícone | Tamanho | Páginas | Colunas | `pagina` máx. para caber inteiro |
|---|---|---|---|---|
| `LOBO` | 48×48 | 6 | 48 | 2 |
| `LOBO_P` | 24×24 | 3 | 24 | 5 |

O que passar da borda é recortado. Qualquer valor diferente de `LOBO_P` desenha `LOBO`.

```c
OLED_Icone(1, 40, LOBO);      // lobo grande centralizado: (128 − 48) / 2 = 40
OLED_Icone(5, 100, LOBO_P);   // lobo pequeno no canto inferior direito
```

#### `unsigned char OLED_IconeLargura(unsigned char icone)` / `unsigned char OLED_IconePaginas(unsigned char icone)`

Largura (colunas) e altura (páginas) do ícone. Úteis para centralizar sem números mágicos:

```c
unsigned char col = (OLED_LARGURA - OLED_IconeLargura(LOBO)) / 2;
OLED_Icone(1, col, LOBO);
OLED_LimparArea(1, col, OLED_IconeLargura(LOBO), OLED_IconePaginas(LOBO));  // apaga o ícone
```

#### `void OLED_Bitmap(unsigned char pagina, unsigned char coluna, unsigned char largura, unsigned char paginas, const unsigned char *bmp)`

Desenha um bitmap seu. Formato em [seção 8](#8-criando-um-bitmap-próprio).

- `largura`: colunas (1..128).
- `paginas`: altura em páginas (a altura em pixels é sempre múltiplo de 8).
- `bmp`: vetor com `largura × paginas` bytes, **página por página** (primeiro todas as colunas
  da página de cima, depois a próxima...).

#### `void OLED_LinhaH(unsigned char pagina, unsigned char coluna, unsigned char largura, unsigned char linha)`

Linha horizontal de 1 pixel de espessura.

- `linha` (0..7): qual das 8 linhas de pixel dentro da página (0 = topo da página).
- Como a biblioteca escreve a coluna inteira da página, **o restante daquela página nas
  colunas usadas fica apagado**. Coloque a linha numa página sem texto.

```c
OLED_LinhaH(3, 0, 128, 4);    // separador no meio da página 3, largura total
```

---

## 7. Caracteres suportados

| Grupo | Caracteres |
|---|---|
| Letras | `A`–`Z`, `a`–`z` |
| Números | `0`–`9` |
| Pontuação e símbolos | `espaço ! " # $ % & ' ( ) * + , - . / : ; < = > ? @ [ \ ] ^ _ `` ` `` { \| } ~` |
| Acentos (UTF-8) | `á à â ã é ê í ó ô õ ú ç Ç` |
| Outros (UTF-8) | `°` (grau) |
| Maiúsculas acentuadas | `À Á Â Ã É Ê Í Ó Ô Õ Ú` → saem **sem acento** (não há altura para o acento em 7 pixels) |
| Qualquer outro | aparece como `?` |

O acento é lido do texto em UTF-8: é assim que a IDE salva os arquivos, então basta digitar
`"ação"` normalmente.

---

## 8. Criando um bitmap próprio

Cada byte do bitmap é **uma coluna de 8 pixels** de uma página. O **bit 0 é o pixel de cima**
e o bit 7 o de baixo.

Exemplo: coração 8×8 (1 página):

```
linha 0   . # # . . # # .
linha 1   # # # # # # # #
linha 2   # # # # # # # #
linha 3   # # # # # # # #
linha 4   . # # # # # # .
linha 5   . . # # # # . .
linha 6   . . . # # . . .
linha 7   . . . . . . . .
          ↑ coluna 0      ↑ coluna 7
```

Coluna 0 tem pixels nas linhas 1, 2 e 3 → bits 1+2+3 → `0b00001110` = `0x0E`.
Fazendo o mesmo para as 8 colunas:

```c
const unsigned char CORACAO[8] = {
    0x0E, 0x1F, 0x3F, 0x7E, 0x7E, 0x3F, 0x1F, 0x0E
};

OLED_Bitmap(0, 60, 8, 1, CORACAO);
```

Bitmaps com mais de uma página: coloque primeiro as colunas da página de cima, depois as da
seguinte. Um desenho 16×16 tem `16 × 2 = 32` bytes: os 16 primeiros são a metade de cima.

> Use `const` para o bitmap ficar na flash (não gasta RAM).

---

## 9. Exemplos completos

### Tela do lobo (projeto `teste_oled_texto`)

```c
#include <xc.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL

void main(void) {
    unsigned char display_ok = OLED_Iniciar();

    ADCON1 = 0x0F;
    TRISDbits.TRISD4 = 0;

    if (display_ok) {
        OLED_Icone(1, 4, LOBO);             // páginas 1..6, colunas 4..51
        OLED_TextoGrande(1, 60, "LOBO");    // páginas 1..2, colunas 60..107
        OLED_LinhaH(3, 60, 60, 1);          // página 3
        OLED_Texto(4, 60, "Wolf Pi 0");     // página 4
        OLED_Icone(5, 100, LOBO_P);         // páginas 5..7, colunas 100..123
    }

    while (1) {
        CLRWDT();
        LATDbits.LATD4 = !LATDbits.LATD4;   // LED: 1 Hz = display ok, 5 Hz = sem display
        if (display_ok) __delay_ms(500);
        else            __delay_ms(100);
    }
}
```

### Contador atualizando só o que muda

```c
#include <xc.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL

void main(void) {
    long contador = 0;

    if (!OLED_Iniciar()) {
        while (1) { }
    }
    OLED_TextoCentro(0, "Contador");
    OLED_LinhaH(1, 0, 128, 3);

    while (1) {
        CLRWDT();
        OLED_LimparPagina(3);                   // apaga só a linha do número
        OLED_Numero(3, 50, contador);
        contador++;
        __delay_ms(1000);
    }
}
```

### Tela de status com alerta

```c
OLED_Limpar();
OLED_Icone(0, 0, LOBO_P);
OLED_TextoGrande(0, 30, "ALERTA");
OLED_Texto(4, 0, "Temperatura alta");
OLED_Texto(5, 0, "Limite: 80°C");
for (i = 0; i < 6; i++) {           // pisca a tela 3 vezes
    OLED_Inverter(i % 2 == 0);
    __delay_ms(250);
}
OLED_Inverter(0);
```

---

## 10. Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| `OLED_Iniciar()` retorna 0 | Display não responde | SDA em **RB0**, SCL em **RB1**, GND comum, alimentação. Teste `OLED_ENDERECO 0x3D`. |
| Tela preta, retornou 1 | Nada foi desenhado depois de iniciar, ou contraste 0 | Chame funções de desenho; `OLED_Contraste(128)`. |
| Imagem deslocada 2 colunas / lixo na borda | Display é SSD1306 com config de SH1106 | `OLED_COL_OFFSET 0` e `OLED_SSD1306 1`. |
| Letras faltando / `?` | Caractere fora da tabela (seção 7) | Use só os caracteres suportados. |
| Sobras de texto antigo | Texto novo menor que o anterior | `OLED_LimparArea`/`OLED_LimparPagina` antes de escrever. |
| Parte de um item sumiu | Dois itens na mesma página e coluna | Reorganize o layout (seção 4). |
| PIC trava depois de ligar interrupções | Interrupções configuradas antes de `OLED_Iniciar()` | Configure-as depois, ou `OLED_PREPARAR_PIC 0`. |
| Tudo muito lento | `OLED_FOSC` diferente do clock real | Ajuste para o clock real da placa. |
| `#include` adicionado e nada mudou | Programa não chama a biblioteca / tem driver próprio | Remova o driver antigo e use `OLED_Iniciar()` + funções da biblioteca. |
| Erro "undeclared identifier OLED_..." | Placa na barra inferior não é PIC18F4550, ou biblioteca removida | Selecione PIC18F4550 · C; verifique em Ferramentas → Gerenciador de Bibliotecas. |

---

## 11. Mesma API no Arduino e no MicroPython

A mesma biblioteca existe para as outras plataformas da IDE, com a mesma fonte e o mesmo lobo.

| PIC (XC8) `oled_sh1106.h` | Arduino (ESP32 / UNO R4) `OledLobo.h` | MicroPython (Pico / ESP32) `oled_lobo.py` |
|---|---|---|
| `OLED_Iniciar()` | `oled.iniciar()` | `oled.iniciar()` |
| `OLED_Conectado()` | `oled.conectado()` | `oled.conectado()` |
| `OLED_Ligar()` / `OLED_Desligar()` | `oled.ligar()` / `oled.desligar()` | `oled.ligar()` / `oled.desligar()` |
| `OLED_Contraste(n)` | `oled.contraste(n)` | `oled.contraste(n)` |
| `OLED_Inverter(x)` | `oled.inverter(x)` | `oled.inverter(x)` |
| `OLED_Limpar()` | `oled.limpar()` | `oled.limpar()` |
| `OLED_LimparPagina(p)` | `oled.limparPagina(p)` | `oled.limpar_pagina(p)` |
| `OLED_LimparArea(p, c, l, n)` | `oled.limparArea(p, c, l, n)` | `oled.limpar_area(p, c, l, n)` |
| `OLED_Texto(p, c, s)` | `oled.texto(p, c, s)` | `oled.texto(p, c, s)` |
| `OLED_TextoCentro(p, s)` | `oled.textoCentro(p, s)` | `oled.texto_centro(p, s)` |
| `OLED_Numero(p, c, v)` | `oled.numero(p, c, v)` | `oled.numero(p, c, v)` |
| `OLED_TextoGrande(p, c, s)` | `oled.textoGrande(p, c, s)` | `oled.texto_grande(p, c, s)` |
| `OLED_TextoGrandeCentro(p, s)` | `oled.textoGrandeCentro(p, s)` | `oled.texto_grande_centro(p, s)` |
| `OLED_LarguraTexto(s)` | `oled.larguraTexto(s)` | `oled.largura_texto(s)` |
| `OLED_Icone(p, c, LOBO)` | `oled.icone(p, c, LOBO)` | `oled.icone(p, c, LOBO)` |
| `OLED_Bitmap(p, c, l, n, bmp)` | `oled.bitmap(p, c, l, n, bmp)` | `oled.bitmap(p, c, l, n, bmp)` |
| `OLED_LinhaH(p, c, l, linha)` | `oled.linhaH(p, c, l, linha)` | `oled.linha_h(p, c, l, linha)` |

Diferenças:

- **Arduino:** chame `Wire.begin()` (ESP32 com outros pinos: `Wire.begin(SDA, SCL)`) antes de
  `oled.iniciar()`. Construtor: `OledLobo oled(0x3C, true)` — `false` para SSD1306.
- **MicroPython:** `OledLobo(i2c, endereco=0x3C, sh1106=True)`, com
  `i2c = machine.I2C(0, sda=Pin(0), scl=Pin(1))` (ajuste os pinos da sua placa).
- Nenhuma das duas precisa de `OLED_PREPARAR_PIC`/`OLED_FOSC` (são coisas do PIC).
