# Alpha Launcher (Cardputer ADV)

Launcher próprio para o M5Stack Cardputer ADV, parte da Alpha IDE.

- **Apps:** o app instalado (ponto vermelho), os `.bin` de `/alpha/apps` e os que
  chegaram por Bluetooth em `/alpha/inbox` (ponto verde). Enter instala ou abre.
- **SD:** navega pelo microSD; Enter num `.bin` confere e pergunta antes de instalar.
- **BLE:** liga o Bluetooth com senha de 6 dígitos na tela, recebe o `.bin` em
  `/alpha/inbox`, confere o SHA-256 e pergunta se instala.
- Bateria no canto direito, média a cada 5 s; laranja até 20 %, vermelha piscando até 10 %.

## Como gravar

Pela Alpha IDE em Rust: aba **Cardputer** → *Instalar dependências* (uma vez) →
*Compilar e gravar o launcher*, com o Cardputer no USB-C.

Pela linha de comando:

```
arduino-cli lib install M5Cardputer NimBLE-Arduino
arduino-cli compile -b esp32:esp32:m5stack_cardputer --output-dir build firmware/cardputer/AlphaLauncher
```

A `partitions.csv` desta pasta é usada automaticamente (launcher em `factory`,
app em `ota_0`). Grave o `build/AlphaLauncher.ino.merged.bin` em 0x0.

## Voltar ao launcher

Um app instalado continua subindo depois de desligar. Para voltar ao launcher,
use *Voltar ao launcher* na aba Cardputer da IDE (apaga a `otadata` pelo USB;
o app continua gravado). Se o app não deixar o USB responder, desligue,
segure G0 e ligue para entrar no modo de gravação. O gancho no bootloader
para voltar sozinho é a próxima etapa.

## Protocolo BLE

Serviço `a1fa0001-…`. Controle (escrita): `BEGIN <tamanho> <sha256> <nome.bin>`
ou `CANCEL`. Dados (escrita sem resposta): pedaços de até MTU−3 bytes.
Estado (notificação): `READY`, `ACK <bytes>` a cada 16 KB, `DONE <nome>`, `ERR <motivo>`.
O remetente não manda mais de 16 KB sem receber um `ACK`.

## Log

O launcher escreve cada evento (partida e motivo, microSD, bateria, BLE, conferência e instalação de apps,
erros) na serial USB a 115200 e em `/alpha/logs/launcher.log` no microSD (passando de 256 KB vira
`launcher.old.log`). Na IDE, aba Cardputer → **Ver log do Cardputer** abre o monitor serial nessa porta.
Se o Cardputer reiniciou por erro (panic, watchdog ou queda de tensão), o launcher mostra o motivo na tela ao ligar.
