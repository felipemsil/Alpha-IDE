/*
 * Projeto: teste_oled_texto
 * Linguagem: C
 * Placa: PIC18F4550 (bootloader mikroElektronika HID - "El Profe Zurco")
 *
 * NAO incluir #pragma config — ja gravados pelo bootloader via ICSP.
 * NAO usar app.lkr/CODEOFFSET — bootloader fica no fim da flash; a IDE
 * ja compila com -mrom=default,-<BOOTSTART>-7fff (Tarefas 78/79).
 *
 * Display: OLED 1.3" 128x64, controlador SH1106, I2C addr 0x3C.
 * SDA = RC4, SCL = RC3.
 *
 * ROBUSTEZ DE CLOCK: o bootloader e USB, entao o PLL esta ativo e o Fosc
 * real provavelmente e 48MHz (nao 8MHz). Este codigo assume o PIOR caso
 * (48MHz) para I2C e delays:
 *   - Se Fosc = 48MHz: I2C a 100kHz, delays exatos.
 *   - Se Fosc = 8MHz : I2C a ~17kHz (lento mas funciona), delays 6x mais
 *     longos (inofensivo num teste).
 * Ou seja, funciona nos dois casos. Antes, com SSPADD=19 assumindo 8MHz,
 * se o Fosc fosse 48MHz o I2C rodava a 600kHz — rapido demais pro SH1106,
 * o que explica o "lixo" na tela.
 *
 * SEQUENCIA DO TESTE (num unico upload):
 *   1. Tela inteira acesa por 2s (0xA5)  -> prova que init/I2C funcionam
 *   2. Tela limpa                        -> prova que a escrita na RAM funciona
 *   3. "PIC FUNCIONAL" no meio da tela   -> prova que a fonte/cursor funcionam
 * Se travar na etapa 1 (lixo), o problema e I2C/fiacao/endereco.
 */
 
#include <xc.h>
 
#define _XTAL_FREQ 48000000UL   // pior caso (PLL ativo pelo bootloader USB)
 
// ============================================================
//  I2C (MSSP Master) — sem travar em NACK
// ============================================================
void I2C_Init(void) {
    TRISC |= (1 << 3) | (1 << 4);   // RC3=SCL, RC4=SDA como entrada
    SSPSTAT = 0x80;                 // slew rate off (modo 100kHz)
    SSPCON1 = 0b00101000;           // Master mode, I2C habilitado
    SSPADD  = 119;                  // 100kHz @48MHz  (~17kHz @8MHz: ok)
}
 
void I2C_WaitIdle(void) {
    while ((SSPCON2 & 0x1F) || (SSPSTATbits.R_nW));
}
 
void I2C_Start(void) {
    I2C_WaitIdle();
    SSPCON2bits.SEN = 1;
    while (SSPCON2bits.SEN);
}
 
void I2C_Stop(void) {
    I2C_WaitIdle();
    SSPCON2bits.PEN = 1;
    while (SSPCON2bits.PEN);
}
 
// Retorna 1 se recebeu ACK, 0 se NACK. NAO fica preso esperando ACK
// (antes, um NACK travava o programa dentro do while).
unsigned char I2C_Write(unsigned char dado) {
    I2C_WaitIdle();
    SSPBUF = dado;
    while (SSPSTATbits.BF);
    I2C_WaitIdle();
    return (SSPCON2bits.ACKSTAT == 0);
}
 
// ============================================================
//  OLED SH1106 (0x3C)
// ============================================================
#define OLED_ADDR 0x3C
 
void OLED_Cmd(unsigned char cmd) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x00);   // Co=0, D/C=0 -> comando
    I2C_Write(cmd);
    I2C_Stop();
}
 
void OLED_Data(unsigned char dado) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x40);   // Co=0, D/C=1 -> dado
    I2C_Write(dado);
    I2C_Stop();
}
 
void OLED_Init(void) {
    __delay_ms(300);                 // SH1106 precisa de tempo apos power-on
    OLED_Cmd(0xAE);                  // display off
    OLED_Cmd(0xD5); OLED_Cmd(0x80);  // clock
    OLED_Cmd(0xA8); OLED_Cmd(0x3F);  // multiplex 64
    OLED_Cmd(0xD3); OLED_Cmd(0x00);  // display offset
    OLED_Cmd(0x40);                  // start line 0
    OLED_Cmd(0xAD); OLED_Cmd(0x8B);  // SH1106: DC-DC ON (nao usar 0x8D do SSD1306)
    OLED_Cmd(0xA1);                  // segment remap
    OLED_Cmd(0xC8);                  // COM scan dec
    OLED_Cmd(0xDA); OLED_Cmd(0x12);  // COM pins
    OLED_Cmd(0x81); OLED_Cmd(0xCF);  // contraste
    OLED_Cmd(0xD9); OLED_Cmd(0xF1);  // precharge
    OLED_Cmd(0xDB); OLED_Cmd(0x40);  // VCOM
    OLED_Cmd(0xA4);                  // mostra conteudo da RAM
    OLED_Cmd(0xA6);                  // nao invertido
    OLED_Cmd(0xAF);                  // display on
    __delay_ms(100);
}
 
void OLED_SetCursor(unsigned char page, unsigned char col) {
    col += 2;  // SH1106: 132 colunas internas, 128 visiveis
    OLED_Cmd(0xB0 + page);
    OLED_Cmd(0x00 + (col & 0x0F));
    OLED_Cmd(0x10 + ((col >> 4) & 0x0F));
}
 
void OLED_Clear(void) {
    unsigned char p, c;
    for (p = 0; p < 8; p++) {
        OLED_SetCursor(p, 0);
        for (c = 0; c < 128; c++) OLED_Data(0x00);
    }
}
 
// ============================================================
//  Fonte 5x7 — so os caracteres de "PIC FUNCIONAL"
//  (sem 'const': fica na RAM, ~60 bytes, e nao flutua pro topo da flash)
// ============================================================
unsigned char fonteChars[] = " AFCILNOPU";
unsigned char fonteBits[10][5] = {
    {0x00,0x00,0x00,0x00,0x00}, // espaco
    {0x7E,0x11,0x11,0x11,0x7E}, // A
    {0x7F,0x09,0x09,0x01,0x01}, // F
    {0x3E,0x41,0x41,0x41,0x22}, // C
    {0x00,0x41,0x7F,0x41,0x00}, // I
    {0x7F,0x40,0x40,0x40,0x40}, // L
    {0x7F,0x02,0x04,0x08,0x7F}, // N
    {0x3E,0x41,0x41,0x41,0x3E}, // O
    {0x7F,0x09,0x09,0x09,0x06}, // P
    {0x3F,0x40,0x40,0x40,0x3F}, // U
};
 
void OLED_PrintString(unsigned char page, unsigned char col, const char *texto) {
    unsigned char i, j, idx;
    OLED_SetCursor(page, col);
    while (*texto) {
        idx = 0;
        for (j = 0; j < 10; j++) {
            if (fonteChars[j] == *texto) { idx = j; break; }
        }
        for (i = 0; i < 5; i++) OLED_Data(fonteBits[idx][i]);
        OLED_Data(0x00);
        texto++;
    }
}
 
// ============================================================
//  MAIN
// ============================================================
void main(void) {
    I2C_Init();
    __delay_ms(200);
 
    OLED_Init();
 
    // Etapa 1: tela inteira acesa (ignora RAM) por 2s
    OLED_Cmd(0xA5);
    __delay_ms(2000);
    OLED_Cmd(0xA4);
 
    // Etapa 2: limpa
    OLED_Clear();
 
    // Etapa 3: texto
    OLED_PrintString(3, 10, "PIC FUNCIONAL");
 
    while (1);
}
 