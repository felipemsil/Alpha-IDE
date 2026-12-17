/*
 * Projeto: oled_lobo
 * Placa: PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Mostra o ícone LOBO no OLED usando a biblioteca oled_sh1106
 * (bibliotecas/pic18 — a Alpha IDE compila junto automaticamente).
 *
 * Tela 1 (4 s): lobo 48x48 + "LOBO" grande + "Wolf Pi 0"
 * Tela 2 (4 s): alfabeto maiúsculo/minúsculo, números e acentos
 *
 * Ligação: SDA = RB0 (pino 33), SCL = RB1 (pino 34)
 * LED de diagnóstico em RD4: pisca devagar = display OK,
 * pisca rápido = display não respondeu.
 *
 * NAO incluir #pragma config — os config bits vêm do bootloader.
 */

#include <xc.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL

#define LED_LAT   LATDbits.LATD4
#define LED_TRIS  TRISDbits.TRISD4

/* O bootloader salta para o programa sem reset de hardware:
   desliga USB e interrupções que ele possa ter deixado ligados. */
static void Placa_Iniciar(void) {
    INTCON  = 0x00;
    INTCON3 = 0x00;
    PIE1    = 0x00;
    PIE2    = 0x00;
    UIE     = 0x00;
    UCON    = 0x00;
    ADCON1  = 0x0F;                 /* todos os pinos digitais */
    CMCON   = 0x07;                 /* comparadores desligados */
    LED_TRIS = 0;
    LED_LAT  = 1;
}

static void Tela_Lobo(void) {
    /* Sem framebuffer: cada desenho substitui a área (páginas x colunas)
       onde é escrito — não sobreponha itens. */
    OLED_Limpar();
    OLED_Icone(1, 4, LOBO);                 /* páginas 1..6, colunas 4..51 */
    OLED_TextoGrande(1, 60, "LOBO");        /* páginas 1..2, colunas 60..107 */
    OLED_LinhaH(3, 60, 60, 1);              /* sublinhado na página 3 */
    OLED_Texto(4, 60, "Wolf Pi 0");         /* página 4 */
    OLED_Icone(5, 100, LOBO_P);             /* lobinho: páginas 5..7, colunas 100..123 */
}

static void Tela_Fonte(void) {
    OLED_Limpar();
    OLED_TextoCentro(0, "ABCDEFGHIJKLM");
    OLED_TextoCentro(1, "NOPQRSTUVWXYZ");
    OLED_TextoCentro(2, "abcdefghijklm");
    OLED_TextoCentro(3, "nopqrstuvwxyz");
    OLED_TextoCentro(4, "0123456789 !?.,:;");
    OLED_TextoCentro(5, "ação é você ôô");
    OLED_Texto(7, 0, "Temp:");
    OLED_Numero(7, 36, 25);
    OLED_Texto(7, 48, "°C");
}

static void Espera_Piscando(unsigned char display_ok, unsigned char segundos) {
    unsigned int passos = (unsigned int)segundos * (display_ok ? 2 : 10);
    while (passos--) {
        CLRWDT();
        LED_LAT = !LED_LAT;
        if (display_ok) __delay_ms(500);
        else            __delay_ms(100);
    }
}

void main(void) {
    unsigned char display_ok;

    Placa_Iniciar();
    display_ok = OLED_Iniciar();

    while (1) {
        if (display_ok) Tela_Lobo();
        Espera_Piscando(display_ok, 4);
        if (display_ok) Tela_Fonte();
        Espera_Piscando(display_ok, 4);
    }
}
