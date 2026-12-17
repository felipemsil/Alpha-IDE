/*
 * Projeto: oled_pic
 * Placa: PIC18F4550 (bootloader mikroElektronika HID)
 * NAO incluir #pragma config. NAO usar app.lkr/CODEOFFSET.
 *
 * Teste de BAIXO CONSUMO: limpa toda a RAM e escreve so o texto,
 * com contraste baixo. Poucos pixels acesos = pouca corrente.
 * Se o barulho sumir aqui e a tela ficar estavel -> problema era
 * alimentacao sob carga (tela branca), nao a tela em si.
 */
 
#include <xc.h>
#define _XTAL_FREQ 8000000UL
 
void I2C_Init(void) {
    TRISC |= (1 << 3) | (1 << 4);
    SSPSTAT = 0x80;
    SSPCON1 = 0b00101000;
    SSPADD  = 119;
}
void I2C_WaitIdle(void) { while ((SSPCON2 & 0x1F) || (SSPSTATbits.R_nW)); }
void I2C_Start(void)   { I2C_WaitIdle(); SSPCON2bits.SEN = 1; while (SSPCON2bits.SEN); }
void I2C_Stop(void)    { I2C_WaitIdle(); SSPCON2bits.PEN = 1; while (SSPCON2bits.PEN); }
void I2C_Write(unsigned char d) { I2C_WaitIdle(); SSPBUF = d; while (SSPSTATbits.BF); I2C_WaitIdle(); }
 
#define OLED_ADDR 0x3C
void OLED_Cmd(unsigned char c)  { I2C_Start(); I2C_Write(OLED_ADDR<<1); I2C_Write(0x00); I2C_Write(c); I2C_Stop(); }
void OLED_Data(unsigned char d) { I2C_Start(); I2C_Write(OLED_ADDR<<1); I2C_Write(0x40); I2C_Write(d); I2C_Stop(); }
 
void OLED_Init(void) {
    __delay_ms(300);
    OLED_Cmd(0xAE);
    OLED_Cmd(0xD5); OLED_Cmd(0x80);
    OLED_Cmd(0xA8); OLED_Cmd(0x3F);
    OLED_Cmd(0xD3); OLED_Cmd(0x00);
    OLED_Cmd(0x40);
    OLED_Cmd(0xAD); OLED_Cmd(0x8B);
    OLED_Cmd(0xA1);
    OLED_Cmd(0xC8);
    OLED_Cmd(0xDA); OLED_Cmd(0x12);
    OLED_Cmd(0x81); OLED_Cmd(0x20);   // contraste BAIXO
    OLED_Cmd(0xD9); OLED_Cmd(0x22);   // pre-charge padrao (menos agressivo)
    OLED_Cmd(0xDB); OLED_Cmd(0x35);   // VCOM padrao do SH1106
    OLED_Cmd(0xA4);
    OLED_Cmd(0xA6);
    OLED_Cmd(0xAF);
    __delay_ms(100);
}
 
void OLED_FillAll(unsigned char v) {
    unsigned char p, c;
    for (p = 0; p < 8; p++) {
        OLED_Cmd(0xB0 + p); OLED_Cmd(0x00); OLED_Cmd(0x10);
        for (c = 0; c < 132; c++) OLED_Data(v);
    }
}
 
void OLED_SetCursor(unsigned char page, unsigned char col) {
    col += 2;
    OLED_Cmd(0xB0 + page);
    OLED_Cmd(0x00 + (col & 0x0F));
    OLED_Cmd(0x10 + ((col >> 4) & 0x0F));
}
 
unsigned char fonteChars[] = " AFCILNOPU";
unsigned char fonteBits[10][5] = {
    {0x00,0x00,0x00,0x00,0x00},{0x7E,0x11,0x11,0x11,0x7E},{0x7F,0x09,0x09,0x01,0x01},
    {0x3E,0x41,0x41,0x41,0x22},{0x00,0x41,0x7F,0x41,0x00},{0x7F,0x40,0x40,0x40,0x40},
    {0x7F,0x02,0x04,0x08,0x7F},{0x3E,0x41,0x41,0x41,0x3E},{0x7F,0x09,0x09,0x09,0x06},
    {0x3F,0x40,0x40,0x40,0x3F},
};
void OLED_PrintString(unsigned char page, unsigned char col, const char *t) {
    unsigned char i, j, idx;
    OLED_SetCursor(page, col);
    while (*t) {
        idx = 0;
        for (j = 0; j < 10; j++) if (fonteChars[j] == *t) { idx = j; break; }
        for (i = 0; i < 5; i++) OLED_Data(fonteBits[idx][i]);
        OLED_Data(0x00);
        t++;
    }
}
 
void main(void) {
    I2C_Init();
    __delay_ms(200);
    OLED_Init();
    OLED_FillAll(0x00);                       // limpa tudo, sem lixo
    OLED_PrintString(3, 10, "PIC FUNCIONAL"); // so o texto
    while (1);
}