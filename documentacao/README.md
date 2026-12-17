# Documentação — Alpha IDE

Referência das bibliotecas incluídas na IDE.

| Documento | Plataforma | Conteúdo |
|---|---|---|
| [oled_sh1106.md](oled_sh1106.md) | PIC18F4550 · C (XC8) | Display OLED I2C 128×64: ligação, coordenadas, todas as funções com exemplos, fonte, ícone LOBO, bitmaps próprios e solução de problemas. Inclui a tabela equivalente para Arduino (`OledLobo`) e MicroPython (`oled_lobo`). |
| [esp_at.md](esp_at.md) | PIC18F4550 · C (XC8) | ESP32-C3 com firmware AT pela UART (RC6/RC7) e EN no RD0: ligação, níveis 5 V × 3,3 V, todas as funções, baud com 8 MHz, projeto `teste_esp_at` e como ler seus resultados. |
| [wifi.md](wifi.md) | PIC18F4550 · C (XC8) | Wi-Fi pela ESP32-C3 (firmware AT), sobre a `esp_at`: criar rede, conectar numa rede e ler o IP, com o projeto `exemplo_wifi`. |
| [dac_mcp4725.md](dac_mcp4725.md) | PIC18F4550 · C (XC8) | DAC MCP4725 de 12 bits no I2C (junto com o OLED): ligação, fórmula da tensão, todas as funções (valor, mV, %, EEPROM, leitura, desligamento, seno/triângulo/rampa), projeto `teste_dac` e solução de problemas. |

## Onde ficam as bibliotecas

```
bibliotecas/
├── pic18_xc8/        PIC18F4550 · C (XC8)      — compiladas junto pelo Ctrl+R
├── arduino/          ESP32 / UNO R4 · Arduino  — instaladas via Gerenciador de Bibliotecas
└── micropython/      Pico / ESP32 · MicroPython — copiadas para /lib da placa
```

Na IDE: **Ferramentas → Gerenciador de Bibliotecas** mostra só as bibliotecas da placa e
linguagem selecionadas na barra inferior; **Ferramentas → Adicionar biblioteca** insere o
`#include`/`import` no arquivo aberto.
