/*
 * wifi.h — Wi-Fi pela ESP32-C3 (firmware AT) no PIC18F4550 (XC8)
 *
 * Camada simples sobre a biblioteca esp_at: criar rede, conectar numa rede e ler o IP.
 * Ligação, níveis de tensão e EN: veja documentacao/esp_at.md.
 *
 * Uso:
 *     #include "wifi.h"
 *
 *     if (WIFI_Iniciar()) {
 *         WIFI_CriarRede("teste", "");              // rede aberta
 *         // ou: WIFI_Conectar("MinhaRede", "senha123");
 *     }
 *
 * Todas as funções (menos WIFI_Iniciar) retornam ESP_OK, ESP_ERRO ou ESP_TIMEOUT.
 * Bloqueantes; usam o Timer0 (pela esp_at).
 */
#ifndef WIFI_H
#define WIFI_H

#include "esp_at.h"

/* Reinicia a ESP, acha o baud e desliga o eco. Retorna 1 se a ESP respondeu. */
unsigned char WIFI_Iniciar(void);

/* Cria uma rede (ponto de acesso). senha "" = rede aberta; com senha: WPA2, 8 a 64 caracteres. */
unsigned char WIFI_CriarRede(const char *nome, const char *senha);

/* Conecta numa rede existente (modo estação). Pode levar até 20 s. */
unsigned char WIFI_Conectar(const char *rede, const char *senha);

/* Sai da rede em que está conectado. */
unsigned char WIFI_Desconectar(void);

/* Copia o IP da ESP para `destino` (ex.: "192.168.4.1"). Retorna 1 se achou. */
unsigned char WIFI_IP(char *destino, unsigned char tamanho);

#endif
