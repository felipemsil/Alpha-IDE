/*
 * oled_sh1106.h — Biblioteca OLED I2C para PIC18F4550 (XC8)
 *
 * Display: OLED 1.3" 128x64 SH1106 (ou 0.96" SSD1306), endereço 0x3C
 * Ligação no PIC18F4550 (I2C por hardware, MSSP):
 *     SDA = RB0 (pino 33)     SCL = RB1 (pino 34)
 *     VCC = 3.3V ou 5V        GND = GND
 *
 * Uso:
 *     #include "oled_sh1106.h"
 *
 *     if (OLED_Iniciar()) {                       // 1 = display respondeu
 *         OLED_Icone(1, 4, LOBO);                 // lobo 48x48
 *         OLED_TextoGrande(1, 60, "LOBO");        // texto 2x
 *         OLED_Texto(4, 60, "Olá! 25°C");         // texto normal
 *     }
 *
 * Documentação completa: documentacao/oled_sh1106.md
 *
 * A Alpha IDE compila esta biblioteca junto automaticamente (Ctrl+R):
 * basta o #include.
 *
 * Coordenadas: a tela tem 8 PÁGINAS (linhas de 8 px, 0..7) e 128 COLUNAS
 * (0..127). Texto normal ocupa 1 página e 6 colunas por caractere
 * (21 caracteres por linha). Texto grande ocupa 2 páginas e 12 colunas.
 *
 * Caracteres: ASCII completo (A-Z, a-z, 0-9, pontuação) e, em UTF-8,
 * á à â ã é ê í ó ô õ ú ç Ç °. Maiúsculas acentuadas saem sem acento.
 */

#ifndef OLED_SH1106_H
#define OLED_SH1106_H

/* ── Configuração ──────────────────────────────────────────────────────── */
#define OLED_FOSC        8000000UL  /* clock da CPU (Hz) — 8 MHz na sua placa */
#define OLED_I2C_HZ      100000UL   /* velocidade do I2C */
#define OLED_ENDERECO    0x3C       /* endereço I2C de 7 bits */
#define OLED_COL_OFFSET  2          /* SH1106 = 2 ; SSD1306 = 0 */
#define OLED_SSD1306     0          /* 1 para display SSD1306 (0.96") */
#define OLED_PREPARAR_PIC 1         /* OLED_Iniciar desliga USB/interrupções deixados
                                       pelo bootloader (chame antes de ligar interrupções) */

#define OLED_LARGURA     128
#define OLED_PAGINAS     8

/* ── Ícones (use em OLED_Icone) ────────────────────────────────────────── */
#define LOBO    0                   /* lobo 48x48 (6 páginas) */
#define LOBO_P  1                   /* lobo 24x24 (3 páginas) */

/* ── Inicialização e controle ──────────────────────────────────────────── */
/* Prepara o PIC (desliga USB e interrupções deixados pelo bootloader),
   espera o display estabilizar, configura o I2C (RB0/RB1), inicializa,
   limpa e liga o display. Chame no começo do main, ANTES de configurar
   interrupções próprias. Retorna 1 se o display respondeu, 0 se não. */
unsigned char OLED_Iniciar(void);
unsigned char OLED_Conectado(void);        /* testa se o display responde */

void OLED_Ligar(void);
void OLED_Desligar(void);                  /* apaga a tela, mantém a RAM */
void OLED_Contraste(unsigned char nivel);  /* 0..255 */
void OLED_Inverter(unsigned char inverter);/* 1 = fundo aceso */

/* ── Limpeza ───────────────────────────────────────────────────────────── */
void OLED_Limpar(void);
void OLED_LimparPagina(unsigned char pagina);
void OLED_LimparArea(unsigned char pagina, unsigned char coluna,
                     unsigned char largura, unsigned char paginas);

/* ── Texto normal (5x7, 1 página) ──────────────────────────────────────── */
void OLED_Texto(unsigned char pagina, unsigned char coluna, const char *texto);
void OLED_TextoCentro(unsigned char pagina, const char *texto);
void OLED_Numero(unsigned char pagina, unsigned char coluna, long valor);

/* ── Texto grande (10x16, 2 páginas: pagina e pagina+1) ───────────────── */
void OLED_TextoGrande(unsigned char pagina, unsigned char coluna, const char *texto);
void OLED_TextoGrandeCentro(unsigned char pagina, const char *texto);

/* Largura em colunas que o texto ocupará */
unsigned char OLED_LarguraTexto(const char *texto);
unsigned char OLED_LarguraTextoGrande(const char *texto);

/* ── Ícones e desenho ──────────────────────────────────────────────────── */
void OLED_Icone(unsigned char pagina, unsigned char coluna, unsigned char icone);
unsigned char OLED_IconeLargura(unsigned char icone);
unsigned char OLED_IconePaginas(unsigned char icone);

/* Bitmap próprio: bytes por página (bit0 = linha de cima), largura x paginas */
void OLED_Bitmap(unsigned char pagina, unsigned char coluna,
                 unsigned char largura, unsigned char paginas,
                 const unsigned char *bmp);

/* Linha horizontal cheia numa página (ex.: separador). linha = 0..7 */
void OLED_LinhaH(unsigned char pagina, unsigned char coluna,
                 unsigned char largura, unsigned char linha);

#endif
