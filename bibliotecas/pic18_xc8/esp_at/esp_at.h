/*
 * esp_at.h — Comandos AT para ESP (ESP32-C3, ESP32, ESP8266) no PIC18F4550 (XC8)
 *
 * Ligação (EUSART do PIC):
 *     PIC RC6/TX (pino 25) → RX da ESP
 *     PIC RC7/RX (pino 26) ← TX da ESP
 *     PIC RD0      (pino 19) → EN (CHIP_EN) da ESP — liga/reseta a ESP
 *     GND comum
 *
 *   ⚠ NÍVEIS: o PIC18F4550 trabalha em 5 V e a ESP em 3,3 V.
 *     - PIC TX → ESP RX: precisa de divisor (ex.: 1 kΩ em série + 2 kΩ para GND)
 *       ou conversor de nível. 5 V direto pode danificar a ESP.
 *     - ESP TX → PIC RX: o RC7 é Schmitt trigger (alto ≥ 4,0 V com 5 V):
 *       3,3 V pode não ser lido. Use conversor de nível (ex.: BSS138).
 *     - RD0 → EN: a biblioteca usa RD0 como DRENO ABERTO (nunca põe 5 V no EN):
 *       para ligar ela solta o pino e o pull-up da ESP leva o EN a 3,3 V;
 *       para resetar ela puxa para 0 V. O EN precisa de pull-up (as placas
 *       ESP32-C3 SuperMini/DevKit já têm; o módulo sozinho não).
 *     Veja documentacao/esp_at.md.
 *
 * Uso:
 *     #include "esp_at.h"
 *
 *     ESP_Iniciar(115200);
 *     ESP_Resetar(3000);                          // pulso em RD0 e espera "ready"
 *     if (ESP_Comando("AT", 1000) == ESP_OK) { ... }
 *
 * Usa o Timer0 para medir timeouts (não use o Timer0 no seu programa).
 * Não usa interrupções.
 */
#ifndef ESP_AT_H
#define ESP_AT_H

/* ── Configuração ──────────────────────────────────────────────────────── */
#define ESP_FOSC          8000000UL  /* clock da CPU (Hz) */
#define ESP_BAUD_PADRAO   115200UL   /* padrão do firmware AT da Espressif */
#define ESP_RESPOSTA_TAM  160        /* bytes guardados da última resposta */

/* Pino ligado ao EN (CHIP_EN) da ESP */
#define ESP_EN_USAR          1                     /* 0 se o EN não estiver ligado ao PIC */
#define ESP_EN_LAT           LATDbits.LATD0
#define ESP_EN_TRIS          TRISDbits.TRISD0
#define ESP_EN_DRENO_ABERTO  0       /* 0: força nível alto — Alphalink: o divisor 10k/20k do RD0
                                           leva os 5 V a 3,3 V e, com o pino solto, puxa o EN
                                           para 0 V (ESP presa em reset).
                                        1: solta o pino para ligar — só para EN ligado direto
                                           numa ESP com pull-up próprio (ex.: SuperMini) */

/* ── Resultados de ESP_Comando ─────────────────────────────────────────── */
#define ESP_OK       0               /* resposta terminou em "OK" */
#define ESP_ERRO     1               /* resposta terminou em "ERROR" ou "FAIL" */
#define ESP_TIMEOUT  2               /* não chegou OK/ERROR a tempo */

/* ── UART ──────────────────────────────────────────────────────────────── */
/* Configura a EUSART (RC6/RC7) no baud pedido. Não zera os contadores de
   diagnóstico (ESP_TotalRecebido/ESP_ErrosUART) — use ESP_ZerarContadores. */
void ESP_Iniciar(unsigned long baud);
/* Baud configurado de fato (pode diferir um pouco do pedido — veja a doc). */
unsigned long ESP_BaudReal(void);

void ESP_EnviarByte(unsigned char b);
void ESP_Enviar(const char *texto);

/* Lê e descarta tudo o que chegar durante `ms` milissegundos
   (ex.: mensagens de boot da ESP). Retorna quantos bytes chegaram. */
unsigned int ESP_Descartar(unsigned int ms);

/* ── Controle da ESP pelo EN (RD0) ─────────────────────────────────────── */
void ESP_Ligar(void);                    /* EN em nível alto (ESP rodando) */
void ESP_Desligar(void);                 /* EN em 0 V (ESP parada, consumo mínimo) */
/* Pulso de 100 ms em 0 V no EN, liga de novo e espera até `espera_ms` pela
   linha "ready" do firmware AT. Retorna 1 se "ready" chegou.
   O que chegou no boot fica em ESP_Resposta() / ESP_BytesResposta(). */
unsigned char ESP_Resetar(unsigned int espera_ms);

/* ── Comandos AT ───────────────────────────────────────────────────────── */
/* Envia `cmd` + "\r\n" e espera uma linha "OK", "ERROR" ou "FAIL".
   A resposta completa (sem '\r') fica em ESP_Resposta(). */
unsigned char ESP_Comando(const char *cmd, unsigned int timeout_ms);

const char *ESP_Resposta(void);          /* texto da última resposta */
unsigned int ESP_BytesResposta(void);    /* bytes recebidos no último comando */

/* Procura na última resposta uma linha que começa com `prefixo` e copia o
   restante dela (sem o prefixo) para `destino`. Retorna 1 se achou. */
unsigned char ESP_Linha(const char *prefixo, char *destino, unsigned char tamanho);

/* Tenta "AT" em 115200, 9600, 57600 e 38400. Deixa a UART no baud que
   respondeu e o retorna; 0 se nenhum respondeu (UART volta a 115200). */
unsigned long ESP_DetectarBaud(void);

/* ── Diagnóstico ───────────────────────────────────────────────────────── */
unsigned long ESP_TotalRecebido(void);   /* bytes recebidos desde ESP_Iniciar */
unsigned char ESP_ErrosUART(void);       /* erros de framing/overrun (satura em 255) */
void ESP_ZerarContadores(void);

#endif
