/*
 * Projeto: teste_pic
 * Linguagem: C (XC8)
 * Placa: PIC18F4550 (bootloader mikroElektronika HID)
 *
 * Escreve "TESTE PIC" no meio de um OLED I2C.
 *
 * Display: OLED 1.3" 128x64, controlador SH1106, endereco I2C 0x3C
 *   SDA = RB0 (pino 33)    SCL = RB1 (pino 34)
 *   (no PIC18F4550 o I2C por hardware SO existe em RB0/RB1;
 *    pino 18 e VUSB e pino 23 e o D- do USB — nao ligue o display ali)
 *   VCC = 3.3V ou 5V       GND = GND
 *   (os modulos comuns ja tem pull-up de 4.7k em SDA/SCL)
 *
 * NAO incluir #pragma config — os config bits vem do bootloader.
 * Compilar: Ctrl+R   Gravar: Ctrl+E (PIC conectado no bootloader)
 *
 * Clock: o bootloader USB deixa o PLL ativo (Fosc = 48 MHz). Com
 * _XTAL_FREQ = 48 MHz e SSPADD = 119 o I2C roda a 100 kHz. Se o Fosc
 * real for 8 MHz, o I2C fica em ~17 kHz e os delays 6x mais longos —
 * continua funcionando.
 *
 * Display SSD1306 (0.96")? Troque OLED_COL_OFFSET para 0 e, em
 * OLED_Init, 0xAD,0x8B por 0x8D,0x14 (charge pump do SSD1306).
 */

#include <xc.h>

#define _XTAL_FREQ 48000000UL

// ============================================================
//  I2C mestre (MSSP) — com timeout: display ausente nao trava o PIC
// ============================================================
#define I2C_TIMEOUT 30000U

void I2C_Init(void) {
    TRISBbits.TRISB0 = 1;           // RB0 = SDA
    TRISBbits.TRISB1 = 1;           // RB1 = SCL
    SSPSTAT = 0x80;                 // slew rate desligado (100 kHz)
    SSPCON1 = 0b00101000;           // I2C mestre, MSSP ligado
    SSPADD  = 119;                  // 48 MHz / (4 * 100 kHz) - 1
}

// Retorna 1 quando o barramento fica livre, 0 se estourar o timeout
unsigned char I2C_WaitIdle(void) {
    unsigned int t = I2C_TIMEOUT;
    while ((SSPCON2 & 0x1F) || SSPSTATbits.R_nW) {
        if (--t == 0) return 0;
    }
    return 1;
}

void I2C_Start(void) {
    unsigned int t = I2C_TIMEOUT;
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
#define OLED_COL_OFFSET  2      // SH1106: 132 colunas internas, 128 visiveis

void OLED_Cmd(unsigned char cmd) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x00);            // proximo byte = comando
    I2C_Write(cmd);
    I2C_Stop();
}

// Inicia uma rajada de dados; termine com I2C_Stop()
void OLED_DataBegin(void) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x40);            // bytes seguintes = pixels
}

void OLED_SetCursor(unsigned char page, unsigned char col) {
    col += OLED_COL_OFFSET;
    OLED_Cmd(0xB0 | page);                  // pagina (linha de 8 px)
    OLED_Cmd(0x00 | (col & 0x0F));          // coluna, nibble baixo
    OLED_Cmd(0x10 | ((col >> 4) & 0x0F));   // coluna, nibble alto
}

void OLED_Init(void) {
    __delay_ms(300);                   // display estabilizar apos ligar
    OLED_Cmd(0xAE);                    // display off
    OLED_Cmd(0xD5); OLED_Cmd(0x80);    // oscilador
    OLED_Cmd(0xA8); OLED_Cmd(0x3F);    // 64 linhas
    OLED_Cmd(0xD3); OLED_Cmd(0x00);    // offset vertical
    OLED_Cmd(0x40);                    // linha inicial 0
    OLED_Cmd(0xAD); OLED_Cmd(0x8B);    // DC-DC ligado (SH1106)
    OLED_Cmd(0xA1);                    // espelha colunas
    OLED_Cmd(0xC8);                    // espelha linhas
    OLED_Cmd(0xDA); OLED_Cmd(0x12);    // pinos COM
    OLED_Cmd(0x81); OLED_Cmd(0x80);    // contraste medio
    OLED_Cmd(0xD9); OLED_Cmd(0x22);    // pre-charge
    OLED_Cmd(0xDB); OLED_Cmd(0x35);    // VCOM
    OLED_Cmd(0xA4);                    // mostra a RAM
    OLED_Cmd(0xA6);                    // normal (nao invertido)
    OLED_Cmd(0xAF);                    // display on
    __delay_ms(100);
}

void OLED_Clear(void) {
    unsigned char page, col;
    for (page = 0; page < 8; page++) {
        OLED_Cmd(0xB0 | page);
        OLED_Cmd(0x00);                // coluna 0 interna (limpa as 132)
        OLED_Cmd(0x10);
        OLED_DataBegin();
        for (col = 0; col < 132; col++) I2C_Write(0x00);
        I2C_Stop();
    }
}

// ============================================================
//  Fonte 5x7 — so os caracteres usados. Para outro texto, adicione a
//  letra em fonteChars e os 5 bytes dela em fonteBits (mesma ordem).
//  Cada byte e uma coluna; bit 0 = pixel de cima.
// ============================================================
#define FONTE_QTD 7

unsigned char fonteChars[FONTE_QTD + 1] = " CEIPST";
unsigned char fonteBits[FONTE_QTD][5] = {
    {0x00, 0x00, 0x00, 0x00, 0x00},   // ' '
    {0x3E, 0x41, 0x41, 0x41, 0x22},   // C
    {0x7F, 0x49, 0x49, 0x49, 0x41},   // E
    {0x00, 0x41, 0x7F, 0x41, 0x00},   // I
    {0x7F, 0x09, 0x09, 0x09, 0x06},   // P
    {0x46, 0x49, 0x49, 0x49, 0x31},   // S
    {0x01, 0x01, 0x7F, 0x01, 0x01},   // T
};

void OLED_Print(unsigned char page, unsigned char col, const char *texto) {
    unsigned char i, j, idx;
    OLED_SetCursor(page, col);
    OLED_DataBegin();
    while (*texto) {
        idx = 0;                                  // desconhecido = espaco
        for (j = 0; j < FONTE_QTD; j++) {
            if (fonteChars[j] == *texto) { idx = j; break; }
        }
        for (i = 0; i < 5; i++) I2C_Write(fonteBits[idx][i]);
        I2C_Write(0x00);                          // 1 coluna de espaco
        texto++;
    }
    I2C_Stop();
}

// Coluna para centralizar: cada caractere ocupa 6 px
unsigned char OLED_CenterCol(const char *texto) {
    unsigned char n = 0;
    while (texto[n]) n++;
    return (unsigned char)((128 - n * 6) / 2);
}

// ============================================================
//  MAIN
// ============================================================
void main(void) {
    const char *msg = "TESTE PIC";

    ADCON1 = 0x0F;          // todos os pinos digitais
    I2C_Init();
    __delay_ms(200);

    OLED_Init();
    OLED_Clear();
    OLED_Print(3, OLED_CenterCol(msg), msg);   // pagina 3 = meio da tela

    while (1) {
    }
}
