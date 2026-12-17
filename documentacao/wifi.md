# Biblioteca `wifi` — Wi-Fi pela ESP32-C3 no PIC18F4550

Camada simples sobre a [`esp_at`](esp_at.md): criar uma rede, conectar numa rede e ler o IP.
A ESP precisa estar com o **firmware AT da Espressif**. Ligação, níveis de tensão e EN: veja
[esp_at.md](esp_at.md).

Arquivos: `bibliotecas/pic18_xc8/wifi/` (`wifi.h`, `wifi.c`, `biblioteca.json`)
Projeto de exemplo: `projetos/exemplo_wifi/`

## Como usar na Alpha IDE

1. Barra inferior: **PIC18F4550 · C**.
2. **Ferramentas → Adicionar biblioteca → wifi**. No Ctrl+R a IDE compila `wifi.c` e `esp_at.c` junto.

```c
#include <xc.h>
#include "wifi.h"

void main(void) {
    if (WIFI_Iniciar()) {
        WIFI_CriarRede("teste", "");                 // rede aberta chamada "teste"
    }
    while (1) {
    }
}
```

## Funções

Todas, menos `WIFI_Iniciar` e `WIFI_IP`, retornam `ESP_OK`, `ESP_ERRO` ou `ESP_TIMEOUT`.

| Função | O que faz |
|---|---|
| `unsigned char WIFI_Iniciar(void)` | Reinicia a ESP pelo RD0, acha o baud e desliga o eco. Retorna `1` se a ESP respondeu. Chame antes das outras. |
| `WIFI_CriarRede(nome, senha)` | Põe a ESP como ponto de acesso. `senha` `""` = rede aberta; com senha usa WPA2 e precisa ter **8 a 64 caracteres** (senão a ESP responde `ESP_ERRO`). Canal 1. |
| `WIFI_Conectar(rede, senha)` | Conecta numa rede existente (modo estação). Espera até 20 s. |
| `WIFI_Desconectar()` | Sai da rede em que está conectado. |
| `unsigned char WIFI_IP(destino, tamanho)` | Copia o IP para `destino` (ex.: `"192.168.4.1"` como ponto de acesso). Retorna `1` se a ESP tem IP. |

Exemplos:

```c
WIFI_CriarRede("Alphalink", "senha1234");           // rede com senha (WPA2)

if (WIFI_Conectar("MinhaCasa", "minhasenha") == ESP_OK) {
    char ip[20];
    if (WIFI_IP(ip, sizeof(ip))) OLED_Texto(4, 0, ip);
}
```

Nomes e senhas podem ter `"`, `,` e `\`: a biblioteca escapa como o firmware AT exige.

## Observações

- O firmware AT **grava a configuração na flash da ESP**: a rede criada volta sozinha quando a ESP reinicia.
- Bloqueante: o programa espera a resposta de cada comando. Usa o Timer0 (pela `esp_at`).
- Depende de o PIC **ler** a ESP. Na Alphalink isso ainda precisa ser confirmado: o TX da ESP chega
  com 3,3 V no RC7, e o PIC só garante nível alto a partir de 4,0 V (veja [esp_at.md](esp_at.md), seção 2).
  Se `WIFI_Iniciar` retornar `0`, esse é o primeiro ponto a verificar.
