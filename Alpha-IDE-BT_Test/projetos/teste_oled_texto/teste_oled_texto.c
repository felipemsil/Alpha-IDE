/*
 * Projeto: teste_oled_texto
 * Linguagem: C (XC8)
 * Placa: PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Mostra o ícone LOBO no OLED usando a biblioteca oled_sh1106
 * (Ferramentas → Adicionar biblioteca). Todo o driver de I2C e do display
 * está na biblioteca — não copie funções I2C_... / OLED_... para cá.
 *
 * Display: OLED 1.3" SH1106, I2C 0x3C
 *   SDA = RB0 (pino 33)    SCL = RB1 (pino 34)
 *
 * LED de diagnóstico em RD4:
 *   pisca devagar (1 Hz) -> display respondeu
 *   pisca rápido (5 Hz)  -> display NÃO respondeu (fiação/alimentação/endereço)
 *
 * NAO incluir #pragma config — os config bits vêm do bootloader.
 */

#include <xc.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL

#define LED_LAT   LATDbits.LATD4
#define LED_TRIS  TRISDbits.TRISD4

void main(void) {
    unsigned char display_ok;

    /* OLED_Iniciar já desliga USB/interrupções do bootloader, espera o
       display estabilizar, configura o I2C e limpa a tela. */
    display_ok = OLED_Iniciar();

    ADCON1   = 0x0F;                 /* demais pinos digitais */
    LED_TRIS = 0;
    LED_LAT  = 1;

    if (display_ok) {
        /* Sem framebuffer: cada item substitui a área (páginas x colunas)
           onde é desenhado — não sobreponha. Tela: 8 páginas x 128 colunas. */
        OLED_Icone(1, 4, LOBO);             /* lobo 48x48: páginas 1..6, colunas 4..51 */
        OLED_TextoGrande(1, 60, "LOBO");    /* páginas 1..2, colunas 60..107 */
        OLED_LinhaH(3, 60, 60, 1);          /* sublinhado na página 3 */
        OLED_Texto(4, 60, "Wolf Pi 0");     /* página 4 */
        OLED_Icone(5, 100, LOBO_P);         /* lobo 24x24: páginas 5..7, colunas 100..123 */
    }

    while (1) {
        CLRWDT();
        LED_LAT = !LED_LAT;
        if (display_ok) __delay_ms(500);
        else            __delay_ms(100);
    }
}
