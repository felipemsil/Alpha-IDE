/*
 * Projeto: teste_esp_at
 * Placa: PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Teste de comunicação básica PIC ↔ ESP32-C3 (firmware AT de fábrica).
 * O resultado de cada etapa aparece no OLED; o LED em RD4 resume:
 *   pisca devagar (1 Hz) -> comunicação OK
 *   pisca rápido  (5 Hz) -> falhou (a última linha do OLED diz por quê)
 *
 * Ligação:
 *   PIC RC6/TX (pino 25) → RX da ESP (AT UART: GPIO6 no ESP32-C3)
 *   PIC RC7/RX (pino 26) ← TX da ESP (AT UART: GPIO7 no ESP32-C3)
 *   PIC RD0    (pino 19) → EN da ESP (usado como dreno aberto)
 *   OLED: SDA = RB0 (pino 33), SCL = RB1 (pino 34)
 *
 * ⚠ Níveis 5 V (PIC) × 3,3 V (ESP): veja documentacao/esp_at.md antes de gravar.
 *
 * Tela:
 *   0  título
 *   1  Reset (RD0) → ready / boot UART0 / N bytes / sem resposta
 *   2  Baud       → baud que respondeu
 *   3  AT         → OK / ERRO / sem resposta
 *   4  ATE0       → desliga o eco
 *   5  AT+GMR     → versão do firmware
 *   6  versão ou dica do problema
 *   7  resultado + RX total + erros de UART; depois, teste contínuo
 *      "AT ok/total" a cada ~3 s (ex.: "AT 3/3 RX:245 E:0")
 */

#include <xc.h>
#include <string.h>
#include "oled_sh1106.h"
#include "esp_at.h"

#define _XTAL_FREQ 8000000UL

#define LED_LAT   LATDbits.LATD4
#define LED_TRIS  TRISDbits.TRISD4

/* Número → texto decimal (sem sinal) */
static void num_texto(unsigned long v, char *buf) {
    char tmp[11];
    unsigned char i = 0, j = 0;
    do {
        tmp[i++] = (char)('0' + (v % 10));
        v /= 10;
    } while (v);
    while (i) buf[j++] = tmp[--i];
    buf[j] = '\0';
}

/* "nome ........ status" numa página */
static void mostrar(unsigned char pagina, const char *nome, const char *status) {
    OLED_LimparPagina(pagina);
    OLED_Texto(pagina, 0, nome);
    OLED_Texto(pagina, (unsigned char)(OLED_LARGURA - OLED_LarguraTexto(status)), status);
}

static const char *status_cmd(unsigned char r) {
    if (r == ESP_OK) return "OK";
    if (r == ESP_ERRO) return "ERRO";
    return "sem resposta";
}

static void linha_rx(const char *prefixo) {
    char a[11], b[4], texto[40];     /* até 34 caracteres; o OLED corta em 21 */
    num_texto(ESP_TotalRecebido(), a);
    num_texto(ESP_ErrosUART(), b);
    strcpy(texto, prefixo);
    strcat(texto, "RX:");
    strcat(texto, a);
    strcat(texto, " E:");
    strcat(texto, b);
    OLED_LimparPagina(7);
    OLED_Texto(7, 0, texto);
}

void main(void) {
    unsigned char display_ok, ok = 0, r, ready, boot_uart0;
    unsigned int bytes_boot;
    unsigned long baud;
    unsigned int pings = 0, pings_ok = 0;
    char buf[22], versao[22];

    display_ok = OLED_Iniciar();
    ADCON1   = 0x0F;
    LED_TRIS = 0;
    LED_LAT  = 1;

    if (display_ok) OLED_TextoCentro(0, "ESP32-C3  AT");

    /* 1) Reset pela RD0 e espera "ready" */
    ESP_Iniciar(ESP_BAUD_PADRAO);
    ESP_Ligar();
    ready = ESP_Resetar(3000);
    bytes_boot = ESP_BytesResposta();
    boot_uart0 = (unsigned char)(strstr(ESP_Resposta(), "ESP-ROM") != 0);
    if (ready) {
        strcpy(buf, "ready");
    } else if (boot_uart0) {
        strcpy(buf, "boot UART0");
    } else if (bytes_boot) {
        num_texto(bytes_boot, buf);
        strcat(buf, " bytes");
    } else {
        strcpy(buf, "sem resposta");
    }
    if (display_ok) mostrar(1, "Reset", buf);

    /* 2) Baud: tenta 115200, 9600, 57600, 38400 */
    baud = ESP_DetectarBaud();
    if (baud) {
        num_texto(baud, buf);
    } else {
        strcpy(buf, "---");
    }
    if (display_ok) mostrar(2, "Baud", buf);

    if (baud) {
        /* 3) AT */
        r = ESP_Comando("AT", 1000);
        if (display_ok) mostrar(3, "AT", status_cmd(r));

        /* 4) ATE0 — desliga o eco */
        r = ESP_Comando("ATE0", 1000);
        if (display_ok) mostrar(4, "ATE0", status_cmd(r));

        /* 5) AT+GMR — versão */
        r = ESP_Comando("AT+GMR", 2000);
        if (display_ok) mostrar(5, "AT+GMR", status_cmd(r));
        ok = (unsigned char)(r == ESP_OK);

        versao[0] = '\0';
        if (!ESP_Linha("AT version:", versao, sizeof(versao))) {
            ESP_Linha("", versao, sizeof(versao));
        }
        if (display_ok) {
            OLED_LimparPagina(6);
            OLED_Texto(6, 0, versao[0] ? versao : "(sem versao)");
        }
    } else if (display_ok) {
        mostrar(3, "AT", "sem resposta");
        OLED_LimparPagina(6);
        if (ESP_TotalRecebido() == 0) {
            OLED_Texto(6, 0, "RX=0: fio/nivel RC7");
        } else if (boot_uart0) {
            OLED_Texto(6, 0, "UART0? AT=GPIO6/7");
        } else {
            OLED_Texto(6, 0, "Bytes sem OK: baud?");
        }
    }

    if (display_ok) linha_rx(ok ? "OK " : "FALHOU ");

    /* Teste contínuo: "AT" a cada ~3 s */
    while (1) {
        unsigned char i;
        for (i = 0; i < 3; i++) {
            unsigned char k;
            for (k = 0; k < (ok ? 2 : 10); k++) {
                CLRWDT();
                LED_LAT = !LED_LAT;
                if (ok) __delay_ms(500);
                else    __delay_ms(100);
            }
        }
        if (baud) {
            pings++;
            if (ESP_Comando("AT", 1000) == ESP_OK) pings_ok++;
            if (display_ok) {
                char a[6], b[6];
                num_texto(pings_ok, a);
                num_texto(pings, b);
                strcpy(buf, "AT ");
                strcat(buf, a);
                strcat(buf, "/");
                strcat(buf, b);
                strcat(buf, " ");
                linha_rx(buf);               /* ex.: "AT 3/3 RX:245 E:0" */
            }
        }
    }
}
