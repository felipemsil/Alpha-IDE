/*
 * Projeto: diag_esp
 * Placa: PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Diagnóstico elétrico da ligação PIC ↔ ESP32-C3 quando o teste_esp_at
 * mostra "sem resposta". Não depende da UART funcionar: lê os pinos direto.
 * Nunca coloca 5 V na ESP (RD0 só vai a 0 V ou fica solto).
 *
 * Tela:
 *   0  título
 *   1  EN solto   → % de leituras em nível alto no RD0 com o pino solto
 *                   (EN com pull-up → alto; EN sem pull-up → baixo)
 *   2  RC7 parado → % em nível alto no RC7 com a UART desligada
 *                   (TX da ESP em repouso fica alto)
 *   3  RC7 boot   → transições no RC7 logo após resetar a ESP pelo RD0
 *   4  RC7 apos AT→ transições no RC7 depois de enviar "AT\r\n"
 *   5  Baud AT    → baud que respondeu "OK" (ou ---)
 *   6  RX         → bytes recebidos pela UART e erros
 *   7  conclusão
 *
 * Ligação esperada: RC6→RX ESP, RC7←TX ESP, RD0→EN, GND comum,
 * OLED em RB0/RB1. LED em RD4: 1 Hz = comunicação OK, 5 Hz = falhou.
 */

#include <xc.h>
#include <string.h>
#include "oled_sh1106.h"
#include "esp_at.h"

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

static void mostrar_pct(unsigned char pagina, const char *nome, unsigned int altos, unsigned int total) {
    char buf[12];
    num((unsigned long)altos * 100UL / total, buf);
    strcat(buf, "% alto");
    mostrar(pagina, nome, buf);
}

static void mostrar_bordas(unsigned char pagina, const char *nome, unsigned int bordas) {
    char buf[14];
    num(bordas, buf);
    strcat(buf, " bordas");
    mostrar(pagina, nome, buf);
}

/* Lê o RC7 `amostras` vezes: quantas em nível alto e quantas transições */
static void amostrar_rc7(unsigned int amostras, unsigned int *altos, unsigned int *bordas) {
    unsigned int i;
    unsigned char v, ant;
    *altos = 0;
    *bordas = 0;
    ant = PORTCbits.RC7;
    for (i = 0; i < amostras; i++) {
        v = PORTCbits.RC7;
        if (v) (*altos)++;
        if (v != ant) {
            if (*bordas < 65535U) (*bordas)++;
            ant = v;
        }
    }
}

void main(void) {
    unsigned char display_ok, ok = 0, i;
    unsigned int en_altos = 0, rc7_altos, lixo, bordas_boot, bordas_at;
    unsigned long baud;
    char buf[40], b2[6];

    display_ok = OLED_Iniciar();
    ADCON1 = 0x0F;
    TRISDbits.TRISD4 = 0;
    LATDbits.LATD4 = 1;
    if (display_ok) OLED_TextoCentro(0, "Diagnostico ESP");

    /* UART desligada: RC6 e RC7 como entradas simples */
    RCSTAbits.SPEN = 0;
    TRISCbits.TRISC6 = 1;
    TRISCbits.TRISC7 = 1;

    /* 1) EN solto: a ESP liga se houver pull-up no EN */
    TRISDbits.TRISD0 = 1;
    __delay_ms(1500);
    for (i = 0; i < 100; i++) {
        if (PORTDbits.RD0) en_altos++;
        __delay_ms(1);
    }
    if (display_ok) mostrar_pct(1, "EN solto", en_altos, 100);

    /* 2) RC7 em repouso (TX da ESP parado = nível alto) */
    amostrar_rc7(20000U, &rc7_altos, &lixo);
    if (display_ok) mostrar_pct(2, "RC7 parado", rc7_altos, 20000U);

    /* 3) Reset pelo RD0 (0 V por 100 ms) e transições no RC7 durante o boot */
    LATDbits.LATD0 = 0;
    TRISDbits.TRISD0 = 0;
    __delay_ms(100);
    TRISDbits.TRISD0 = 1;
    amostrar_rc7(60000U, &lixo, &bordas_boot);
    if (display_ok) mostrar_bordas(3, "RC7 boot", bordas_boot);

    /* 4) Envia "AT\r\n" pela UART e observa o RC7 */
    ESP_Iniciar(115200UL);
    ESP_Descartar(300);
    ESP_Enviar("AT\r\n");
    amostrar_rc7(20000U, &lixo, &bordas_at);
    if (display_ok) mostrar_bordas(4, "RC7 apos AT", bordas_at);

    /* 5) Detecção de baud com a biblioteca */
    ESP_Descartar(300);                     /* resposta do AT acima (não contar como erro) */
    ESP_ZerarContadores();
    baud = ESP_DetectarBaud();
    ok = (unsigned char)(baud != 0);
    if (baud) num(baud, buf); else strcpy(buf, "---");
    if (display_ok) mostrar(5, "Baud AT", buf);

    /* 6) Bytes e erros da UART */
    num(ESP_TotalRecebido(), buf);
    strcat(buf, " E:");
    num(ESP_ErrosUART(), b2);
    strcat(buf, b2);
    if (display_ok) mostrar(6, "RX bytes", buf);

    /* 7) Conclusão */
    if (ok) {
        strcpy(buf, "Comunicacao OK");
    } else if (ESP_TotalRecebido() > 0) {
        strcpy(buf, "Bytes sem OK: baud");
    } else if (bordas_at > 0) {
        strcpy(buf, "Sinal chega, PIC n/le");
    } else if (bordas_boot > 0) {
        strcpy(buf, "So boot: UART0/sem AT");
    } else if (rc7_altos > 18000U) {
        strcpy(buf, "RC7 alto parado: RX?");
    } else if (en_altos < 10) {
        strcpy(buf, "EN e RC7 baixos:medir");
    } else {
        strcpy(buf, "RC7 em 0: fio/nivel");
    }
    if (display_ok) {
        OLED_LimparPagina(7);
        OLED_TextoCentro(7, buf);
    }

    while (1) {
        CLRWDT();
        LATDbits.LATD4 = !LATDbits.LATD4;
        if (ok) __delay_ms(500);
        else    __delay_ms(100);
    }
}
