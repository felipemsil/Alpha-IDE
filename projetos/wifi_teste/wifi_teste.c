/*
 * Projeto: wifi_teste
 * Placa: Alphalink — PIC18F4550 (bootloader mikroElektronika HID)
 *
 * Manda a ESP32-C3 (firmware AT) criar a rede Wi-Fi aberta "teste".
 * O PIC ainda não consegue ler a ESP com confiança (RC7 recebe 3,3 V e o clock
 * real não foi confirmado), então os comandos vão SEM esperar resposta, em vários
 * divisores de baud: cobre 115200/57600/38400/9600 com a CPU a 8 MHz e a 48 MHz.
 * Quem confirma o resultado é o Wi-Fi do PC (a rede "teste" aparece).
 *
 * OLED: mostra o divisor sendo enviado; "Pronto" no fim.
 * LED RA4: aceso enquanto envia; pisca devagar depois.
 * EN da ESP pelo RD0 em push-pull (o divisor 10k/20k da placa entrega 3,3 V).
 */

#include <xc.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL

/* SPBRGH:SPBRG com BRG16=1, BRGH=1: baud = FOSC / (4 × (n + 1)) */
static const unsigned int divisores[] = {
    16,    /* 115200 a 8 MHz  */
    103,   /* 115200 a 48 MHz */
    34,    /* 57600 a 8 MHz   */
    207,   /* 9600 a 8 MHz e 57600 a 48 MHz */
    51,    /* 38400 a 8 MHz   */
    1249,  /* 9600 a 48 MHz   */
    311,   /* 38400 a 48 MHz  */
};
static const char *nomes[] = {
    "115200 @8MHz", "115200 @48MHz", "57600 @8MHz", "9600/57600",
    "38400 @8MHz", "9600 @48MHz", "38400 @48MHz",
};

static void uart(unsigned int n) {
    RCSTAbits.SPEN = 0;
    TRISCbits.TRISC6 = 0;
    TRISCbits.TRISC7 = 1;
    BAUDCONbits.BRG16 = 1;
    SPBRGH = (unsigned char)(n >> 8);
    SPBRG  = (unsigned char)(n & 0xFF);
    TXSTAbits.SYNC = 0;
    TXSTAbits.BRGH = 1;
    TXSTAbits.TXEN = 1;
    RCSTAbits.SPEN = 1;
}

static void enviar(const char *s) {
    while (*s) {
        while (!TXSTAbits.TRMT) { }
        TXREG = (unsigned char)*s++;
    }
    while (!TXSTAbits.TRMT) { }
}

static void esperar_ms(unsigned int ms) {
    while (ms--) {
        CLRWDT();
        __delay_ms(1);
    }
}

void main(void) {
    unsigned char i;

    OLED_Iniciar();
    ADCON1 = 0x0F;
    TRISAbits.TRISA4 = 0;
    LATAbits.LATA4 = 1;
    OLED_TextoCentro(0, "Wi-Fi: teste");

    /* Reinicia a ESP e espera o boot (folga para o caso de a CPU estar mais rápida) */
    LATDbits.LATD0 = 0;
    TRISDbits.TRISD0 = 0;
    esperar_ms(200);
    LATDbits.LATD0 = 1;
    OLED_TextoCentro(2, "Ligando a ESP...");
    esperar_ms(6000);

    for (i = 0; i < sizeof(divisores) / sizeof(divisores[0]); i++) {
        OLED_LimparPagina(2);
        OLED_TextoCentro(2, nomes[i]);
        uart(divisores[i]);
        enviar("\r\nAT\r\n");                              /* descarta lixo parcial */
        esperar_ms(500);
        enviar("AT+CWMODE=2\r\n");                         /* modo ponto de acesso */
        esperar_ms(1500);
        enviar("AT+CWSAP=\"teste\",\"\",1,0\r\n");         /* rede aberta, canal 1 */
        esperar_ms(4000);
    }

    OLED_LimparPagina(2);
    OLED_TextoCentro(2, "Pronto");
    OLED_TextoCentro(4, "Procure a rede teste");
    while (1) {
        LATAbits.LATA4 = !LATAbits.LATA4;
        esperar_ms(1000);
    }
}
