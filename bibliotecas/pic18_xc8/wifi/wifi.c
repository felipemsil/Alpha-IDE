/*
 * wifi.c — Wi-Fi pela ESP32-C3 (firmware AT). Veja wifi.h.
 */
#include <xc.h>
#include <string.h>
#include "wifi.h"

static char cmd[96];

/* Acrescenta `s` entre aspas, escapando " , \ como o firmware AT exige.
   Corta o texto se não couber (o comando sai sem o fim e a ESP responde ERROR). */
static void aspas(const char *s) {
    unsigned char n = (unsigned char)strlen(cmd);
    cmd[n++] = '"';
    while (*s && n < sizeof(cmd) - 10) {      /* sobra para \x, aspas, ",1,3" e o \0 */
        if (*s == '"' || *s == ',' || *s == '\\') cmd[n++] = '\\';
        cmd[n++] = *s++;
    }
    cmd[n++] = '"';
    cmd[n] = '\0';
}

unsigned char WIFI_Iniciar(void) {
    ESP_Iniciar(ESP_BAUD_PADRAO);
    ESP_Resetar(3000);
    if (!ESP_DetectarBaud()) return 0;
    ESP_Comando("ATE0", 1000);
    return 1;
}

unsigned char WIFI_CriarRede(const char *nome, const char *senha) {
    unsigned char r = ESP_Comando("AT+CWMODE=2", 2000);
    if (r != ESP_OK) return r;
    strcpy(cmd, "AT+CWSAP=");
    aspas(nome);
    strcat(cmd, ",");
    aspas(senha);
    strcat(cmd, senha[0] ? ",1,3" : ",1,0");   /* canal 1; 3 = WPA2, 0 = aberta */
    return ESP_Comando(cmd, 5000);
}

unsigned char WIFI_Conectar(const char *rede, const char *senha) {
    unsigned char r = ESP_Comando("AT+CWMODE=1", 2000);
    if (r != ESP_OK) return r;
    strcpy(cmd, "AT+CWJAP=");
    aspas(rede);
    strcat(cmd, ",");
    aspas(senha);
    return ESP_Comando(cmd, 20000);
}

unsigned char WIFI_Desconectar(void) {
    return ESP_Comando("AT+CWQAP", 2000);
}

unsigned char WIFI_IP(char *destino, unsigned char tamanho) {
    char *aspa;
    if (ESP_Comando("AT+CIFSR", 2000) != ESP_OK) return 0;
    if (!ESP_Linha("+CIFSR:STAIP,\"", destino, tamanho) &&
        !ESP_Linha("+CIFSR:APIP,\"", destino, tamanho)) return 0;
    aspa = strchr(destino, '"');
    if (aspa) *aspa = '\0';
    return (unsigned char)(destino[0] != '\0' && strcmp(destino, "0.0.0.0") != 0);
}
