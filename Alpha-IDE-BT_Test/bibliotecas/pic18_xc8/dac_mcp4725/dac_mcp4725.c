/*
 * dac_mcp4725.c — DAC MCP4725 (12 bits, I2C) para PIC18F4550 (XC8)
 * Veja a documentação da API em dac_mcp4725.h.
 */

#include <xc.h>
#include "dac_mcp4725.h"

#undef  _XTAL_FREQ
#define _XTAL_FREQ DAC_FOSC

#define I2C_TIMEOUT 30000U

static unsigned char dac_endereco = 0;
static unsigned int  dac_valor = 0;

/* ══ I2C mestre (MSSP) em RB0 = SDA / RB1 = SCL ════════════════════════════ */

/* Se o PIC resetou no meio de uma transmissão, um escravo pode estar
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
    /* MSSP já ligado como I2C mestre (ex.: pelo OLED_Iniciar): não mexe,
       para não mudar a velocidade nem interromper o outro dispositivo. */
    if ((SSPCON1 & 0x2F) == 0x28) return;

    /* RB0 (AN12) e RB1 (AN10) precisam ser digitais: PCFG >= 0x05 */
    if ((ADCON1 & 0x0F) < 0x05) {
        ADCON1 = (unsigned char)((ADCON1 & 0xF0) | 0x05);
    }
    i2c_recuperar_barramento();
    TRISBbits.TRISB0 = 1;
    TRISBbits.TRISB1 = 1;
    SSPADD  = (unsigned char)(DAC_FOSC / (4UL * DAC_I2C_HZ) - 1UL);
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

/* Lê um byte; ack = 1 pede mais bytes, ack = 0 (NACK) encerra a leitura */
static unsigned char i2c_ler(unsigned char ack) {
    unsigned int t = I2C_TIMEOUT;
    unsigned char dado;
    i2c_ocioso();
    SSPCON2bits.RCEN = 1;
    while (SSPCON2bits.RCEN && --t);
    dado = SSPBUF;
    SSPCON2bits.ACKDT = ack ? 0 : 1;
    SSPCON2bits.ACKEN = 1;
    t = I2C_TIMEOUT;
    while (SSPCON2bits.ACKEN && --t);
    return dado;
}

/* ══ Inicialização ═════════════════════════════════════════════════════════ */

/* O bootloader HID salta para o programa SEM reset de hardware: USB e
   interrupções podem continuar ligados. Sem rotina de interrupção no
   programa, uma interrupção cai em flash vazia e trava o PIC. */
static void preparar_pic(void) {
    INTCON  = 0x00;
    INTCON3 = 0x00;
    PIE1    = 0x00;
    PIE2    = 0x00;
    UIE     = 0x00;
    UCON    = 0x00;
    CMCON   = 0x07;
}

unsigned char DAC_Responde(unsigned char endereco) {
    unsigned char ack;
    i2c_start();
    ack = i2c_escrever((unsigned char)(endereco << 1));
    i2c_stop();
    return ack;
}

unsigned char DAC_Iniciar(void) {
    unsigned char e;
#if DAC_PREPARAR_PIC
    preparar_pic();
#endif
    i2c_iniciar();
    __delay_ms(10);                         /* MCP4725 sai do power-on reset */
    dac_endereco = 0;
    if (DAC_Responde(DAC_ENDERECO)) {
        dac_endereco = DAC_ENDERECO;
        return 1;
    }
    for (e = 0x60; e <= 0x67; e++) {
        if (e != DAC_ENDERECO && DAC_Responde(e)) {
            dac_endereco = e;
            return 1;
        }
    }
    return 0;
}

unsigned char DAC_Conectado(void) {
    return dac_endereco ? DAC_Responde(dac_endereco) : 0;
}

unsigned char DAC_Endereco(void)                   { return dac_endereco; }
void DAC_UsarEndereco(unsigned char endereco)      { dac_endereco = endereco; }

/* ══ Saída ═════════════════════════════════════════════════════════════════ */

/* Comando rápido (2 bytes): 0 0 PD1 PD0 D11 D10 D9 D8 | D7..D0 */
static unsigned char escrever_rapido(unsigned int valor, unsigned char modo) {
    unsigned char ok;
    if (!dac_endereco) return 0;
    i2c_start();
    ok = i2c_escrever((unsigned char)(dac_endereco << 1));
    if (ok) ok = i2c_escrever((unsigned char)(((modo & 0x03) << 4) | ((valor >> 8) & 0x0F)));
    if (ok) ok = i2c_escrever((unsigned char)(valor & 0xFF));
    i2c_stop();
    return ok;
}

unsigned char DAC_Escrever(unsigned int valor) {
    if (valor > DAC_MAXIMO) valor = DAC_MAXIMO;
    dac_valor = valor;
    return escrever_rapido(valor, 0);
}

unsigned int DAC_MilivoltsParaValor(unsigned int mv) {
    unsigned long v;
    if (mv >= DAC_VREF_MV) return DAC_MAXIMO;
    v = ((unsigned long)mv * 4096UL + DAC_VREF_MV / 2U) / DAC_VREF_MV;
    return v > DAC_MAXIMO ? DAC_MAXIMO : (unsigned int)v;
}

unsigned int DAC_ValorParaMilivolts(unsigned int valor) {
    if (valor > DAC_MAXIMO) valor = DAC_MAXIMO;
    return (unsigned int)(((unsigned long)valor * DAC_VREF_MV + 2048UL) / 4096UL);
}

unsigned char DAC_EscreverMilivolts(unsigned int mv) {
    return DAC_Escrever(DAC_MilivoltsParaValor(mv));
}

unsigned char DAC_EscreverPorcentagem(unsigned char pct) {
    if (pct >= 100) return DAC_Escrever(DAC_MAXIMO);
    return DAC_Escrever((unsigned int)(((unsigned long)pct * 4095UL + 50UL) / 100UL));
}

unsigned int DAC_Valor(void) { return dac_valor; }

unsigned char DAC_Desligar(unsigned char modo) {
    if (modo < DAC_PD_1K || modo > DAC_PD_500K) modo = DAC_PD_500K;
    return escrever_rapido(dac_valor, modo);
}

unsigned char DAC_Ligar(void) {
    return escrever_rapido(dac_valor, 0);
}

/* ══ Leitura e EEPROM ══════════════════════════════════════════════════════ */

/* Resposta de 5 bytes:
     0: RDY POR x x x PD1 PD0 x
     1: D11..D4 (registrador)       2: D3..D0 0 0 0 0
     3: x PD1 PD0 x D11..D8 (EEPROM) 4: D7..D0 (EEPROM) */
unsigned char DAC_Ler(DAC_Estado *estado) {
    unsigned char b[5], i;
    if (!dac_endereco) return 0;
    i2c_start();
    if (!i2c_escrever((unsigned char)((dac_endereco << 1) | 0x01))) {
        i2c_stop();
        return 0;
    }
    for (i = 0; i < 5; i++) b[i] = i2c_ler((unsigned char)(i < 4));
    i2c_stop();
    estado->pronto           = (unsigned char)((b[0] >> 7) & 0x01);
    estado->por              = (unsigned char)((b[0] >> 6) & 0x01);
    estado->desligado        = (unsigned char)((b[0] >> 1) & 0x03);
    estado->valor            = (unsigned int)(((unsigned int)b[1] << 4) | (b[2] >> 4));
    estado->desligado_eeprom = (unsigned char)((b[3] >> 5) & 0x03);
    estado->valor_eeprom     = (unsigned int)((((unsigned int)b[3] & 0x0F) << 8) | b[4]);
    return 1;
}

/* Comando 011 = registrador + EEPROM: 0 1 1 x x PD1 PD0 x | D11..D4 | D3..D0 0000 */
unsigned char DAC_SalvarEEPROM(unsigned int valor) {
    unsigned char ok, espera;
    DAC_Estado e;
    if (!dac_endereco) return 0;
    if (valor > DAC_MAXIMO) valor = DAC_MAXIMO;
    dac_valor = valor;
    i2c_start();
    ok = i2c_escrever((unsigned char)(dac_endereco << 1));
    if (ok) ok = i2c_escrever(0x60);
    if (ok) ok = i2c_escrever((unsigned char)(valor >> 4));
    if (ok) ok = i2c_escrever((unsigned char)((valor & 0x0F) << 4));
    i2c_stop();
    if (!ok) return 0;
    for (espera = 0; espera < 12; espera++) {   /* gravação leva ~25 ms (máx. 50) */
        __delay_ms(5);
        if (DAC_Ler(&e) && e.pronto) return 1;
    }
    return 0;
}

/* ══ Formas de onda ════════════════════════════════════════════════════════ */

static const unsigned int SENO[64] = {
    2048, 2248, 2447, 2642, 2831, 3013, 3185, 3346,
    3495, 3630, 3750, 3853, 3939, 4007, 4056, 4085,
    4095, 4085, 4056, 4007, 3939, 3853, 3750, 3630,
    3495, 3346, 3185, 3013, 2831, 2642, 2447, 2248,
    2048, 1847, 1648, 1453, 1264, 1082,  910,  749,
     600,  465,  345,  242,  156,   88,   39,   10,
       0,   10,   39,   88,  156,  242,  345,  465,
     600,  749,  910, 1082, 1264, 1453, 1648, 1847,
};

unsigned int DAC_Seno(unsigned char angulo) {
    /* 64 pontos + interpolação linear entre eles (4 passos) */
    unsigned char i = (unsigned char)(angulo >> 2);
    unsigned char f = (unsigned char)(angulo & 0x03);
    int a = (int)SENO[i];
    int b = (int)SENO[(unsigned char)((i + 1) & 0x3F)];
    return (unsigned int)(a + ((b - a) * (int)f) / 4);
}

unsigned int DAC_Triangulo(unsigned char angulo) {
    unsigned int v;
    if (angulo < 128) v = (unsigned int)angulo * 32U;          /* 0 .. 4064 */
    else              v = (unsigned int)(255 - angulo) * 32U;  /* 4064 .. 0 */
    return v > DAC_MAXIMO ? DAC_MAXIMO : v;
}

unsigned char DAC_Rampa(unsigned int de, unsigned int ate,
                        unsigned int passos, unsigned int atraso_ms) {
    unsigned int p, ms;
    long v, delta;
    if (passos == 0) passos = 1;
    delta = (long)ate - (long)de;
    for (p = 0; p <= passos; p++) {
        v = (long)de + (delta * (long)p) / (long)passos;
        if (!DAC_Escrever((unsigned int)v)) return 0;
        for (ms = 0; ms < atraso_ms; ms++) __delay_ms(1);
    }
    return 1;
}
