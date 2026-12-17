/*
 * oled_sh1106.c — Biblioteca OLED I2C para PIC18F4550 (XC8)
 * Veja a documentação da API em oled_sh1106.h.
 */

#include <xc.h>
#include "oled_sh1106.h"
#include "oled_sh1106_dados.h"

#undef  _XTAL_FREQ
#define _XTAL_FREQ OLED_FOSC

#define I2C_TIMEOUT 30000U

/* ══ I2C mestre (MSSP) em RB0 = SDA / RB1 = SCL ════════════════════════════ */

/* Se o PIC resetou no meio de uma transmissão, o display pode estar
   segurando SDA: até 9 pulsos de clock e um STOP o liberam. */
static void i2c_recuperar_barramento(void) {
    unsigned char i;
    SSPCON1 = 0x00;                         /* MSSP desligado: pinos como I/O */
    LATBbits.LATB0 = 0;
    LATBbits.LATB1 = 0;
    TRISBbits.TRISB0 = 1;                   /* SDA solto (pull-up) */
    TRISBbits.TRISB1 = 1;                   /* SCL solto */
    __delay_us(50);
    for (i = 0; i < 9 && !PORTBbits.RB0; i++) {
        TRISBbits.TRISB1 = 0; __delay_us(50);
        TRISBbits.TRISB1 = 1; __delay_us(50);
    }
    TRISBbits.TRISB1 = 0; __delay_us(50);   /* condição de STOP */
    TRISBbits.TRISB0 = 0; __delay_us(50);
    TRISBbits.TRISB1 = 1; __delay_us(50);
    TRISBbits.TRISB0 = 1; __delay_us(50);
}

static void i2c_iniciar(void) {
    /* RB0 (AN12) e RB1 (AN10) precisam ser digitais: PCFG >= 0x05.
       Mantém AN0..AN9 como estavam configurados. */
    if ((ADCON1 & 0x0F) < 0x05) {
        ADCON1 = (unsigned char)((ADCON1 & 0xF0) | 0x05);
    }
    i2c_recuperar_barramento();
    TRISBbits.TRISB0 = 1;
    TRISBbits.TRISB1 = 1;
    SSPADD  = (unsigned char)(OLED_FOSC / (4UL * OLED_I2C_HZ) - 1UL);
    SSPSTAT = 0x80;                         /* slew rate desligado */
    SSPCON2 = 0x00;
    PIR2bits.BCLIF = 0;
    SSPCON1 = 0b00101000;                   /* I2C mestre + liga o MSSP */
}

static unsigned char i2c_ocioso(void) {
    unsigned int t = I2C_TIMEOUT;
    while ((SSPCON2 & 0x1F) || SSPSTATbits.R_nW) {
        if (--t == 0) return 0;
    }
    return 1;
}

static void i2c_start(void) {
    unsigned int t = I2C_TIMEOUT;
    PIR2bits.BCLIF = 0;
    i2c_ocioso();
    SSPCON2bits.SEN = 1;
    while (SSPCON2bits.SEN && --t);
}

static void i2c_stop(void) {
    unsigned int t = I2C_TIMEOUT;
    i2c_ocioso();
    SSPCON2bits.PEN = 1;
    while (SSPCON2bits.PEN && --t);
}

static unsigned char i2c_escrever(unsigned char dado) {
    unsigned int t = I2C_TIMEOUT;
    if (!i2c_ocioso()) return 0;
    SSPBUF = dado;
    while (SSPSTATbits.BF && --t);
    if (!i2c_ocioso()) return 0;
    return (unsigned char)(SSPCON2bits.ACKSTAT == 0);
}

/* ══ Comandos do display ═══════════════════════════════════════════════════ */

static void oled_cmd(unsigned char c) {
    i2c_start();
    i2c_escrever((unsigned char)(OLED_ENDERECO << 1));
    i2c_escrever(0x00);                     /* próximo byte = comando */
    i2c_escrever(c);
    i2c_stop();
}

static void oled_cmd2(unsigned char c, unsigned char v) {
    oled_cmd(c);
    oled_cmd(v);
}

static void oled_dados_inicio(void) {       /* termine com i2c_stop() */
    i2c_start();
    i2c_escrever((unsigned char)(OLED_ENDERECO << 1));
    i2c_escrever(0x40);                     /* bytes seguintes = pixels */
}

static void oled_cursor(unsigned char pagina, unsigned char coluna) {
    coluna = (unsigned char)(coluna + OLED_COL_OFFSET);
    oled_cmd((unsigned char)(0xB0 | (pagina & 0x07)));
    oled_cmd((unsigned char)(0x00 | (coluna & 0x0F)));
    oled_cmd((unsigned char)(0x10 | ((coluna >> 4) & 0x0F)));
}

unsigned char OLED_Conectado(void) {
    unsigned char ack;
    i2c_start();
    ack = i2c_escrever((unsigned char)(OLED_ENDERECO << 1));
    i2c_stop();
    return ack;
}

/* O bootloader HID salta para o programa SEM reset de hardware: USB e
   interrupções podem continuar ligados. Sem rotina de interrupção no
   programa, uma interrupção cai em flash vazia e trava o PIC. */
static void preparar_pic(void) {
    INTCON  = 0x00;                         /* GIE/PEIE desligados */
    INTCON3 = 0x00;
    PIE1    = 0x00;
    PIE2    = 0x00;
    UIE     = 0x00;                         /* interrupções USB */
    UCON    = 0x00;                         /* módulo USB desligado */
    CMCON   = 0x07;                         /* comparadores desligados */
}

unsigned char OLED_Iniciar(void) {
#if OLED_PREPARAR_PIC
    preparar_pic();
#endif
    __delay_ms(300);                        /* display estabilizar após ligar */
    i2c_iniciar();
    if (!OLED_Conectado()) {
        __delay_ms(200);
        if (!OLED_Conectado()) return 0;
    }
    oled_cmd(0xAE);                         /* desligado durante a configuração */
    oled_cmd2(0xD5, 0x80);                  /* oscilador */
    oled_cmd2(0xA8, 0x3F);                  /* 64 linhas */
    oled_cmd2(0xD3, 0x00);                  /* offset vertical */
    oled_cmd(0x40);                         /* linha inicial 0 */
#if OLED_SSD1306
    oled_cmd2(0x8D, 0x14);                  /* charge pump (SSD1306) */
    oled_cmd2(0x20, 0x02);                  /* modo página */
#else
    oled_cmd2(0xAD, 0x8B);                  /* DC-DC (SH1106) */
#endif
    oled_cmd(0xA1);                         /* espelha colunas */
    oled_cmd(0xC8);                         /* espelha linhas */
    oled_cmd2(0xDA, 0x12);                  /* pinos COM */
    oled_cmd2(0x81, 0x80);                  /* contraste médio */
    oled_cmd2(0xD9, 0x22);                  /* pre-charge */
    oled_cmd2(0xDB, 0x35);                  /* VCOM */
    oled_cmd(0xA4);                         /* mostra a RAM */
    oled_cmd(0xA6);                         /* normal */
    OLED_Limpar();                          /* limpa com a tela apagada */
    OLED_Ligar();
    return 1;
}

void OLED_Ligar(void) {
    oled_cmd(0xAF);
    __delay_ms(100);                        /* DC-DC estabilizar */
}

void OLED_Desligar(void)                 { oled_cmd(0xAE); }
void OLED_Contraste(unsigned char nivel)  { oled_cmd2(0x81, nivel); }
void OLED_Inverter(unsigned char inverter){ oled_cmd(inverter ? 0xA7 : 0xA6); }

/* ══ Limpeza ═══════════════════════════════════════════════════════════════ */

void OLED_LimparArea(unsigned char pagina, unsigned char coluna,
                     unsigned char largura, unsigned char paginas) {
    unsigned char p, x;
    for (p = 0; p < paginas && (pagina + p) < OLED_PAGINAS; p++) {
        oled_cursor((unsigned char)(pagina + p), coluna);
        oled_dados_inicio();
        for (x = 0; x < largura; x++) i2c_escrever(0x00);
        i2c_stop();
    }
}

void OLED_LimparPagina(unsigned char pagina) {
    /* SH1106 tem 132 colunas internas: limpa todas a partir da coluna 0 real */
    unsigned char x;
    oled_cmd((unsigned char)(0xB0 | (pagina & 0x07)));
    oled_cmd(0x00);
    oled_cmd(0x10);
    oled_dados_inicio();
    for (x = 0; x < OLED_LARGURA + 2 * OLED_COL_OFFSET; x++) i2c_escrever(0x00);
    i2c_stop();
}

void OLED_Limpar(void) {
    unsigned char p;
    for (p = 0; p < OLED_PAGINAS; p++) OLED_LimparPagina(p);
}

/* ══ Fonte ═════════════════════════════════════════════════════════════════ */

/* Índice do glifo do caractere em `t` (ASCII ou UTF-8 de 2 bytes).
   Em *bytes, quantos bytes o caractere ocupa. Desconhecido vira '?'. */
static unsigned char glifo(const char *t, unsigned char *bytes) {
    unsigned char c = (unsigned char)t[0];
    unsigned char c2;
    unsigned char k;

    *bytes = 1;
    if (c >= 0x20 && c <= 0x7E) {
        return (unsigned char)(c - OLED_FONTE_PRIMEIRO);
    }
    c2 = (unsigned char)t[1];
    if ((c == 0xC2 || c == 0xC3) && c2 >= 0x80 && c2 <= 0xBF) {
        *bytes = 2;
        for (k = 0; k < OLED_UTF8_TOTAL; k++) {
            if (OLED_UTF8[k][0] == c && OLED_UTF8[k][1] == c2) {
                return OLED_UTF8[k][2];
            }
        }
    } else if (c >= 0xC0) {
        /* Outra sequência UTF-8: pula os bytes de continuação */
        while ((unsigned char)t[*bytes] >= 0x80 && (unsigned char)t[*bytes] <= 0xBF) {
            (*bytes)++;
        }
    }
    return (unsigned char)('?' - OLED_FONTE_PRIMEIRO);
}

static unsigned char conta_caracteres(const char *texto) {
    unsigned char n = 0, bytes;
    while (*texto) {
        glifo(texto, &bytes);
        texto += bytes;
        n++;
    }
    return n;
}

unsigned char OLED_LarguraTexto(const char *texto) {
    return (unsigned char)(conta_caracteres(texto) * 6);
}

unsigned char OLED_LarguraTextoGrande(const char *texto) {
    return (unsigned char)(conta_caracteres(texto) * 12);
}

/* ══ Texto normal ══════════════════════════════════════════════════════════ */

void OLED_Texto(unsigned char pagina, unsigned char coluna, const char *texto) {
    unsigned char g, i, bytes;
    unsigned int x = coluna;

    if (pagina >= OLED_PAGINAS) return;
    oled_cursor(pagina, coluna);
    oled_dados_inicio();
    while (*texto && x + 6 <= OLED_LARGURA) {
        g = glifo(texto, &bytes);
        texto += bytes;
        for (i = 0; i < 5; i++) i2c_escrever(OLED_FONTE[g][i]);
        i2c_escrever(0x00);                 /* espaço entre letras */
        x += 6;
    }
    i2c_stop();
}

void OLED_TextoCentro(unsigned char pagina, const char *texto) {
    unsigned char w = OLED_LarguraTexto(texto);
    OLED_Texto(pagina, (unsigned char)(w < OLED_LARGURA ? (OLED_LARGURA - w) / 2 : 0), texto);
}

void OLED_Numero(unsigned char pagina, unsigned char coluna, long valor) {
    char buf[12];
    unsigned char i = sizeof(buf) - 1;
    unsigned long v;
    unsigned char negativo = (unsigned char)(valor < 0);

    buf[i] = '\0';
    v = negativo ? (unsigned long)(-valor) : (unsigned long)valor;
    do {
        buf[--i] = (char)('0' + (v % 10));
        v /= 10;
    } while (v && i > 1);
    if (negativo) buf[--i] = '-';
    OLED_Texto(pagina, coluna, &buf[i]);
}

/* ══ Texto grande (cada pixel vira 2x2) ═══════════════════════════════════ */

/* Duplica os 8 bits verticalmente em 16 e devolve a metade de cima (0)
   ou de baixo (1). */
static unsigned char escala2(unsigned char b, unsigned char metade) {
    unsigned int r = 0;
    unsigned char bit;
    for (bit = 0; bit < 8; bit++) {
        if (b & (1U << bit)) r |= (unsigned int)(3U << (bit * 2));
    }
    return metade ? (unsigned char)(r >> 8) : (unsigned char)(r & 0xFF);
}

void OLED_TextoGrande(unsigned char pagina, unsigned char coluna, const char *texto) {
    const char *t;
    unsigned char metade, g, i, v, bytes;
    unsigned int x;

    if (pagina + 1 >= OLED_PAGINAS) return;
    for (metade = 0; metade < 2; metade++) {
        t = texto;
        x = coluna;
        oled_cursor((unsigned char)(pagina + metade), coluna);
        oled_dados_inicio();
        while (*t && x + 12 <= OLED_LARGURA) {
            g = glifo(t, &bytes);
            t += bytes;
            for (i = 0; i < 5; i++) {
                v = escala2(OLED_FONTE[g][i], metade);
                i2c_escrever(v);
                i2c_escrever(v);
            }
            i2c_escrever(0x00);
            i2c_escrever(0x00);
            x += 12;
        }
        i2c_stop();
    }
}

void OLED_TextoGrandeCentro(unsigned char pagina, const char *texto) {
    unsigned char w = OLED_LarguraTextoGrande(texto);
    OLED_TextoGrande(pagina, (unsigned char)(w < OLED_LARGURA ? (OLED_LARGURA - w) / 2 : 0), texto);
}

/* ══ Ícones e desenho ══════════════════════════════════════════════════════ */

void OLED_Bitmap(unsigned char pagina, unsigned char coluna,
                 unsigned char largura, unsigned char paginas,
                 const unsigned char *bmp) {
    unsigned char p, x;
    unsigned int base;
    for (p = 0; p < paginas && (pagina + p) < OLED_PAGINAS; p++) {
        base = (unsigned int)p * largura;
        oled_cursor((unsigned char)(pagina + p), coluna);
        oled_dados_inicio();
        for (x = 0; x < largura && (unsigned int)coluna + x < OLED_LARGURA; x++) {
            i2c_escrever(bmp[base + x]);
        }
        i2c_stop();
    }
}

unsigned char OLED_IconeLargura(unsigned char icone) {
    return icone == LOBO_P ? OLED_ICONE_LOBO_P_LARG : OLED_ICONE_LOBO_LARG;
}

unsigned char OLED_IconePaginas(unsigned char icone) {
    return icone == LOBO_P ? OLED_ICONE_LOBO_P_PAGINAS : OLED_ICONE_LOBO_PAGINAS;
}

void OLED_Icone(unsigned char pagina, unsigned char coluna, unsigned char icone) {
    if (icone == LOBO_P) {
        OLED_Bitmap(pagina, coluna, OLED_ICONE_LOBO_P_LARG,
                    OLED_ICONE_LOBO_P_PAGINAS, OLED_ICONE_LOBO_P_BMP);
    } else {
        OLED_Bitmap(pagina, coluna, OLED_ICONE_LOBO_LARG,
                    OLED_ICONE_LOBO_PAGINAS, OLED_ICONE_LOBO_BMP);
    }
}

void OLED_LinhaH(unsigned char pagina, unsigned char coluna,
                 unsigned char largura, unsigned char linha) {
    unsigned char x;
    unsigned char v = (unsigned char)(1U << (linha & 0x07));
    if (pagina >= OLED_PAGINAS) return;
    oled_cursor(pagina, coluna);
    oled_dados_inicio();
    for (x = 0; x < largura && (unsigned int)coluna + x < OLED_LARGURA; x++) {
        i2c_escrever(v);
    }
    i2c_stop();
}
