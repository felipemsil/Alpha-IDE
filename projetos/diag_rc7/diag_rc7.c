/*
 * Projeto: diag_rc7
 * Placa: Alphalink — PIC18F4550 (bootloader mikroElektronika HID), CPU supostamente a 8 MHz
 *
 * Responde duas perguntas quando o PIC recebe bytes errados da ESP32-C3:
 *
 * 1) O PIC enxerga os 3,3 V do TX da ESP como nível alto?
 *    Com a ESP ligada e parada, o TX dela fica em 3,3 V. O RC7 é Schmitt trigger
 *    (alto garantido só a partir de 4,0 V). O OLED mostra:
 *      "RC7 parado  N% alto"  -> ~100% = nível OK ; ~0% = 3,3 V não é lido (precisa de conversor)
 *      "RC7 boot    N bordas" -> transições no RC7 enquanto a ESP imprime o log de boot
 *
 * 2) O clock é mesmo 8 MHz?
 *    O LED em RA4 fica 1 s aceso / 1 s apagado se a CPU estiver a 8 MHz.
 *    Se piscar ~6 vezes por segundo, a CPU está a 48 MHz (todos os bauds e tempos ficam errados).
 *
 * EN da ESP pelo RD0 em push-pull (o divisor 10k/20k da placa entrega 3,3 V).
 */

#include <xc.h>
#include <string.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL

static void num(unsigned long v, char *buf) {
    char tmp[11];
    unsigned char i = 0, j = 0;
    do { tmp[i++] = (char)('0' + (v % 10)); v /= 10; } while (v);
    while (i) buf[j++] = tmp[--i];
    buf[j] = '\0';
}

static void mostrar(unsigned char pagina, const char *nome, const char *valor) {
    OLED_LimparPagina(pagina);
    OLED_Texto(pagina, 0, nome);
    OLED_Texto(pagina, (unsigned char)(OLED_LARGURA - OLED_LarguraTexto(valor)), valor);
}

void main(void) {
    unsigned int i, altos = 0, bordas = 0;
    unsigned char v, ant;
    char buf[16];

    OLED_Iniciar();
    ADCON1 = 0x0F;
    TRISAbits.TRISA4 = 0;
    OLED_TextoCentro(0, "Diag RC7 / clock");

    RCSTAbits.SPEN = 0;              /* UART desligada: RC7 lido como pino */
    TRISCbits.TRISC6 = 1;
    TRISCbits.TRISC7 = 1;

    /* ESP ligada e parada há 1,5 s: TX em repouso (3,3 V) */
    LATDbits.LATD0 = 1;
    TRISDbits.TRISD0 = 0;
    __delay_ms(1500);
    for (i = 0; i < 20000U; i++) if (PORTCbits.RC7) altos++;
    num((unsigned long)altos * 100UL / 20000UL, buf);
    strcat(buf, "% alto");
    mostrar(2, "RC7 parado", buf);

    /* Reset da ESP e transições no RC7 durante o log de boot */
    LATDbits.LATD0 = 0;
    __delay_ms(100);
    LATDbits.LATD0 = 1;
    ant = PORTCbits.RC7;
    for (i = 0; i < 60000U; i++) {
        v = PORTCbits.RC7;
        if (v != ant && bordas < 65535U) { bordas++; ant = v; }
    }
    num(bordas, buf);
    strcat(buf, " bordas");
    mostrar(3, "RC7 boot", buf);

    OLED_Texto(5, 0, "LED 1s aceso/1s apag.");
    OLED_Texto(6, 0, "= 8 MHz. Mais rapido");
    OLED_Texto(7, 0, "= clock errado");

    while (1) {
        CLRWDT();
        LATAbits.LATA4 = !LATAbits.LATA4;
        __delay_ms(1000);
    }
}
