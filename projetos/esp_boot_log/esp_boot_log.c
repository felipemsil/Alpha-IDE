/*
 * Projeto: esp_boot_log
 * Placa: Alphalink — PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Diagnóstico: reinicia a ESP32-C3 pelo RD0 e mostra no OLED o que ela imprime
 * nos primeiros 2 s, a 115200 baud (o log da ROM do C3 sai nesse baud, na UART0).
 *
 * Linha 0: "RX:<bytes> E:<erros de UART>"
 * Linhas 1-7: o texto recebido, com "|" no lugar das quebras de linha.
 *   "ESP-ROM:esp32c3..."  -> ESP viva e fios OK; o resto diz qual firmware roda
 *   "boot:0x...(DOWNLOAD" -> ESP presa no modo de gravação (GPIO9 em 0)
 *   "invalid header"      -> ESP sem programa gravado
 *   RX:0                  -> nada chega ao RC7 (fio, nível de tensão, ESP sem energia)
 * Repete a cada ~5 s (o LED em RA4 pisca a cada leitura).
 */

#include <xc.h>
#include <string.h>
#include "oled_sh1106.h"
#include "esp_at.h"

#define _XTAL_FREQ 8000000UL
#define COLUNAS 21

static void num_texto(unsigned long v, char *buf) {
    char tmp[11];
    unsigned char i = 0, j = 0;
    do { tmp[i++] = (char)('0' + (v % 10)); v /= 10; } while (v);
    while (i) buf[j++] = tmp[--i];
    buf[j] = '\0';
}

void main(void) {
    char linha[COLUNAS + 1], n[11];
    const char *r;
    unsigned char pagina, col, k;

    OLED_Iniciar();
    ADCON1 = 0x0F;
    TRISAbits.TRISA4 = 0;
    ESP_Iniciar(115200);

    while (1) {
        LATAbits.LATA4 = !LATAbits.LATA4;
        ESP_ZerarContadores();
        ESP_Resetar(2000);
        r = ESP_Resposta();

        OLED_Limpar();
        num_texto(ESP_BytesResposta(), n);
        strcpy(linha, "RX:");
        strcat(linha, n);
        num_texto(ESP_ErrosUART(), n);
        strcat(linha, " E:");
        strcat(linha, n);
        OLED_Texto(0, 0, linha);

        for (pagina = 1; pagina < 8 && *r; pagina++) {
            for (col = 0; col < COLUNAS && *r; r++) {
                char c = *r;
                if (c == '\n') c = '|';
                else if (c < 32 || c > 126) c = '.';
                linha[col++] = c;
            }
            linha[col] = '\0';
            OLED_Texto(pagina, 0, linha);
        }

        for (k = 0; k < 50; k++) {
            CLRWDT();
            __delay_ms(100);
        }
    }
}
