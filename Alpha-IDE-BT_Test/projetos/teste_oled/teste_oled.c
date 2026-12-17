/*
 * Projeto: teste_oled
 * Linguagem: C (XC8)
 * Placa: PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Escreve "TESTE PIC" no meio de um OLED I2C e pisca um LED de diagnostico.
 *
 * Display: OLED 1.3" 128x64, controlador SH1106, endereco I2C 0x3C
 *   SDA = RB0 (pino 33)    SCL = RB1 (pino 34)
 *   VCC = 3.3V ou 5V       GND = GND
 *   No PIC18F4550 o I2C por hardware SO existe em RB0/RB1.
 *   Pino 18 = VUSB e pino 23 = D- do USB: NAO ligue o display neles.
 *
 * LED de diagnostico (LED_PIN, padrao RD4 — troque se o seu LED estiver
 * em outro pino):
 *   pisca DEVAGAR (1 Hz)   -> programa rodando e display respondeu (ACK)
 *   pisca RAPIDO (5 Hz)    -> programa rodando, mas o display NAO respondeu:
 *                             fiacao SDA/SCL, alimentacao ou endereco 0x3C
 *   nao pisca              -> o programa nao esta rodando (PIC preso no
 *                             bootloader, ou ver o LED/pino)
 *
 * NAO incluir #pragma config — os config bits vem do bootloader.
 * Compilar: Ctrl+R   Gravar: Ctrl+E
 */

#include <xc.h>

#define _XTAL_FREQ 8000000UL            // CPU a 8 MHz

#define LED_LAT   LATDbits.LATD4
#define LED_TRIS  TRISDbits.TRISD4

// ============================================================
//  Estado deixado pelo bootloader
// ============================================================
// O bootloader salta para o programa SEM reset de hardware: USB e
// interrupcoes podem continuar ligados. Este programa nao tem rotina de
// interrupcao — uma interrupcao cairia em flash vazia e travaria o PIC.
void Board_Init(void) {
    INTCON  = 0x00;                     // GIE/PEIE desligados
    INTCON3 = 0x00;
    PIE1    = 0x00;
    PIE2    = 0x00;
    UIE     = 0x00;                     // interrupcoes USB
    UCON    = 0x00;                     // modulo USB desligado
    ADCON1  = 0x0F;                     // todos os pinos digitais (RB0/RB1!)
    CMCON   = 0x07;                     // comparadores desligados
    LED_TRIS = 0;
    LED_LAT  = 0;
}

// ============================================================
//  I2C mestre (MSSP) em RB0 (SDA) / RB1 (SCL) — com timeout
// ============================================================
#define I2C_TIMEOUT 30000U

// Se o PIC resetou no meio de uma transmissao, o display pode estar
// segurando SDA: ate 9 pulsos de clock e uma condicao de STOP o liberam.
void I2C_BusRecover(void) {
    unsigned char i;
    SSPCON1 = 0x00;                     // MSSP desligado: pinos como I/O
    LATBbits.LATB0 = 0;
    LATBbits.LATB1 = 0;
    TRISBbits.TRISB0 = 1;               // SDA solto (pull-up)
    TRISBbits.TRISB1 = 1;               // SCL solto
    __delay_us(50);
    for (i = 0; i < 9 && !PORTBbits.RB0; i++) {
        TRISBbits.TRISB1 = 0; __delay_us(50);   // SCL baixo
        TRISBbits.TRISB1 = 1; __delay_us(50);   // SCL alto
    }
    TRISBbits.TRISB1 = 0; __delay_us(50);       // STOP
    TRISBbits.TRISB0 = 0; __delay_us(50);
    TRISBbits.TRISB1 = 1; __delay_us(50);
    TRISBbits.TRISB0 = 1; __delay_us(50);
}

void I2C_Init(void) {
    I2C_BusRecover();
    TRISBbits.TRISB0 = 1;
    TRISBbits.TRISB1 = 1;
    SSPADD  = 19;                       // 8 MHz / (4 * 100 kHz) - 1 = 19
    SSPSTAT = 0x80;                     // slew rate off (100 kHz)
    SSPCON2 = 0x00;
    PIR2bits.BCLIF = 0;
    SSPCON1 = 0b00101000;               // I2C mestre + liga o MSSP (por ultimo)
}

unsigned char I2C_WaitIdle(void) {
    unsigned int t = I2C_TIMEOUT;
    while ((SSPCON2 & 0x1F) || SSPSTATbits.R_nW) {
        if (--t == 0) return 0;
    }
    return 1;
}

void I2C_Start(void) {
    unsigned int t = I2C_TIMEOUT;
    PIR2bits.BCLIF = 0;
    I2C_WaitIdle();
    SSPCON2bits.SEN = 1;
    while (SSPCON2bits.SEN && --t);
}

void I2C_Stop(void) {
    unsigned int t = I2C_TIMEOUT;
    I2C_WaitIdle();
    SSPCON2bits.PEN = 1;
    while (SSPCON2bits.PEN && --t);
}

// Retorna 1 se o escravo respondeu ACK
unsigned char I2C_Write(unsigned char dado) {
    unsigned int t = I2C_TIMEOUT;
    if (!I2C_WaitIdle()) return 0;
    SSPBUF = dado;
    while (SSPSTATbits.BF && --t);
    if (!I2C_WaitIdle()) return 0;
    return (SSPCON2bits.ACKSTAT == 0);
}

// ============================================================
//  OLED SH1106
// ============================================================
#define OLED_ADDR        0x3C
#define OLED_COL_OFFSET  2              // SH1106: 132 colunas internas, 128 visiveis

// 1 se o display respondeu no endereco 0x3C
unsigned char OLED_Probe(void) {
    unsigned char ack;
    I2C_Start();
    ack = I2C_Write(OLED_ADDR << 1);
    I2C_Stop();
    return ack;
}

void OLED_Cmd(unsigned char cmd) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x00);                    // proximo byte = comando
    I2C_Write(cmd);
    I2C_Stop();
}

void OLED_DataBegin(void) {             // termine com I2C_Stop()
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x40);                    // bytes seguintes = pixels
}

void OLED_SetCursor(unsigned char page, unsigned char col) {
    col += OLED_COL_OFFSET;
    OLED_Cmd(0xB0 | page);
    OLED_Cmd(0x00 | (col & 0x0F));
    OLED_Cmd(0x10 | ((col >> 4) & 0x0F));
}

void OLED_Init(void) {
    OLED_Cmd(0xAE);                     // display OFF (liga so no fim)
    OLED_Cmd(0xD5); OLED_Cmd(0x80);     // oscilador
    OLED_Cmd(0xA8); OLED_Cmd(0x3F);     // 64 linhas
    OLED_Cmd(0xD3); OLED_Cmd(0x00);     // offset vertical
    OLED_Cmd(0x40);                     // linha inicial 0
    OLED_Cmd(0xAD); OLED_Cmd(0x8B);     // DC-DC ligado (SH1106)
    OLED_Cmd(0xA1);                     // espelha colunas
    OLED_Cmd(0xC8);                     // espelha linhas
    OLED_Cmd(0xDA); OLED_Cmd(0x12);     // pinos COM
    OLED_Cmd(0x81); OLED_Cmd(0x80);     // contraste medio
    OLED_Cmd(0xD9); OLED_Cmd(0x22);     // pre-charge
    OLED_Cmd(0xDB); OLED_Cmd(0x35);     // VCOM
    OLED_Cmd(0xA4);                     // mostra a RAM
    OLED_Cmd(0xA6);                     // normal
}

void OLED_On(void) {
    OLED_Cmd(0xAF);
    __delay_ms(100);                    // DC-DC estabilizar
}

void OLED_Clear(void) {
    unsigned char page, col;
    for (page = 0; page < 8; page++) {
        OLED_Cmd(0xB0 | page);
        OLED_Cmd(0x00);                 // coluna 0 interna (limpa as 132)
        OLED_Cmd(0x10);
        OLED_DataBegin();
        for (col = 0; col < 132; col++) I2C_Write(0x00);
        I2C_Stop();
    }
}

// ============================================================
//  Fonte 5x7 — so os caracteres usados. Para outro texto, adicione a
//  letra em fonteChars e os 5 bytes dela em fonteBits (mesma ordem).
// ============================================================
#define FONTE_QTD 7

unsigned char fonteChars[FONTE_QTD + 1] = " CEIPST";
unsigned char fonteBits[FONTE_QTD][5] = {
    {0x00, 0x00, 0x00, 0x00, 0x00},     // ' '
    {0x3E, 0x41, 0x41, 0x41, 0x22},     // C
    {0x7F, 0x49, 0x49, 0x49, 0x41},     // E
    {0x00, 0x41, 0x7F, 0x41, 0x00},     // I
    {0x7F, 0x09, 0x09, 0x09, 0x06},     // P
    {0x46, 0x49, 0x49, 0x49, 0x31},     // S
    {0x01, 0x01, 0x7F, 0x01, 0x01},     // T
};

void OLED_Print(unsigned char page, unsigned char col, const char *texto) {
    unsigned char i, j, idx;
    OLED_SetCursor(page, col);
    OLED_DataBegin();
    while (*texto) {
        idx = 0;                        // caractere desconhecido = espaco
        for (j = 0; j < FONTE_QTD; j++) {
            if (fonteChars[j] == *texto) { idx = j; break; }
        }
        for (i = 0; i < 5; i++) I2C_Write(fonteBits[idx][i]);
        I2C_Write(0x00);                // 1 coluna de espaco
        texto++;
    }
    I2C_Stop();
}

unsigned char OLED_CenterCol(const char *texto) {
    unsigned char n = 0;
    while (texto[n]) n++;
    return (unsigned char)((128 - n * 6) / 2);
}

// ============================================================
//  MAIN
// ============================================================
void main(void) {
    const char *msg = "VAI TOMANDO";
    unsigned char display_ok;

    Board_Init();
    LED_LAT = 1;                        // LED aceso = programa comecou
    __delay_ms(300);                    // display estabilizar apos ligar

    I2C_Init();
    display_ok = OLED_Probe();
    if (display_ok) {
        OLED_Init();
        OLED_Clear();                   // limpa com a tela ainda apagada
        OLED_Print(3, OLED_CenterCol(msg), msg);
        OLED_On();                      // so acende com o texto pronto
    }

    while (1) {
        CLRWDT();                       // caso o watchdog esteja ligado
        LED_LAT = !LED_LAT;
        if (display_ok) __delay_ms(500); // 1 Hz: tudo certo
        else            __delay_ms(100); // 5 Hz: display nao respondeu
    }
}
