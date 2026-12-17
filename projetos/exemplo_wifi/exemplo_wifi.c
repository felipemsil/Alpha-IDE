/*
 * Projeto: exemplo_wifi
 * Placa: Alphalink — PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Exemplo da biblioteca wifi: cria a rede aberta "teste" e mostra o IP no OLED.
 * LED em RA4: pisca devagar = rede criada; rápido = falhou.
 */

#include <xc.h>
#include "oled_sh1106.h"
#include "wifi.h"

#define _XTAL_FREQ 8000000UL

void main(void) {
    unsigned char ok = 0;
    char ip[20];

    OLED_Iniciar();
    ADCON1 = 0x0F;
    TRISAbits.TRISA4 = 0;
    OLED_TextoCentro(0, "Exemplo Wi-Fi");

    if (!WIFI_Iniciar()) {
        OLED_TextoCentro(3, "ESP sem resposta");
    } else if (WIFI_CriarRede("teste", "") != ESP_OK) {
        OLED_TextoCentro(3, "Erro ao criar rede");
    } else {
        ok = 1;
        OLED_TextoCentro(3, "Rede: teste");
        if (WIFI_IP(ip, sizeof(ip))) OLED_TextoCentro(5, ip);
    }

    while (1) {
        CLRWDT();
        LATAbits.LATA4 = !LATAbits.LATA4;
        if (ok) __delay_ms(500);
        else    __delay_ms(100);
    }
}
