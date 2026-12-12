# Protocolo BLE — Alpha IDE → Cardputer ADV

> Versão 1. O lado da IDE está em `core/ble_transfer.py` e a aba **Bluetooth**, em `ui/bluetooth_panel.py`.
> Este documento é a especificação que o **launcher** do Cardputer precisa seguir. O `FakeCardputer`
> de `tests/test_bluetooth.py` é uma implementação de referência em Python.

O Cardputer ADV (M5Stack StampS3A, ESP32-S3, 8 MB de flash) só tem **Bluetooth Low Energy**.
A IDE manda um `.bin` já compilado para ele e o launcher **salva no cartão SD** ou **instala
na partição OTA e reinicia**.

## Serviço GATT

| Item | UUID | Propriedades |
|------|------|--------------|
| Serviço | `5a1f0001-8b3e-4c2d-9f61-a1fa1de0b1e0` | — |
| Controle | `5a1f0002-8b3e-4c2d-9f61-a1fa1de0b1e0` | Write (com resposta) + Notify |
| Dados | `5a1f0003-8b3e-4c2d-9f61-a1fa1de0b1e0` | Write Without Response |

- **Anúncio:** nome `Cardputer-Alpha` e o UUID do serviço, no anúncio ou na resposta ao scan.
  Com isso, a IDE mostra o aparelho com ★ e no topo da lista.
- **MTU:** peça 247 ou mais. A IDE usa pacotes de `min(chunk_max, MTU − 7)` bytes de carga.

## Mensagens no Controle (texto UTF-8, uma por escrita/notificação)

| IDE escreve | Launcher notifica | Quando |
|-------------|-------------------|--------|
| `HELLO 1` | `OK HELLO <proto> <chunk_max> [texto livre]` | logo após conectar. Ex.: `OK HELLO 1 240 AlphaLauncher 0.1` |
| `START <modo> <tamanho> <crc32> <nome>` | `OK START` ou `ERR <motivo>` | início do envio |
| `SYNC` | `ACK <bytes_recebidos>` | a IDE esperou o ACK e não veio |
| `END` | `OK END` ou `ERR <motivo>` | todos os bytes confirmados |
| `ABORT` | `OK ABORT` | cancelamento ou erro; descarte o que recebeu |
| — | `INFO <texto>` | a qualquer momento; aparece no log da aba |
| — | `PROG <texto>` | opcional, durante a gravação depois do END |

- `<modo>`: `sd` (grava em `/alpha/<nome>` no cartão) ou `ota` (instala e reinicia).
- `<tamanho>`: em bytes, em decimal. `<crc32>`: 8 dígitos hexadecimais em minúsculas, CRC-32 IEEE
  (o mesmo do `zlib`). Para conferir a implementação, use o vetor de teste
  `crc32("123456789") = cbf43926`.
- `<nome>`: só `A-Z a-z 0-9 . _ -`, termina em `.bin`, até 64 caracteres. A IDE já trata o nome assim.
- Qualquer `ERR ...` encerra a operação na IDE, e o texto aparece para o usuário. Escreva-o em português.
  Sugestões: `ERR SD ausente`, `ERR sem espaço`, `ERR CRC`, `ERR modo`.

## Dados

Cada escrita na característica Dados traz `offset` (uint32 little-endian, 4 bytes), seguido da carga.

Regras do launcher:
1. Guarde `recebido` (começa em 0 no START).
2. Se `offset == recebido`, aceite a carga e some o tamanho dela. **Se não, ignore o pacote em silêncio**:
   ele chegou fora de ordem ou repetido.
3. Notifique `ACK <recebido>` sempre que `recebido` for múltiplo de **4096** (a janela) ou igual a `tamanho`.

A IDE manda uma janela de 4096 bytes e espera o ACK. Se ele não chega em 10 s, ela manda `SYNC` e
reenvia a partir do número que o launcher devolver (até 5 vezes seguidas). A janela de 4 KB é um setor
de flash: o launcher pode gravar no SD ou na OTA a cada ACK, sem guardar o arquivo inteiro na RAM.

## Fim

No `END`, o launcher confere o tamanho e o CRC-32 de tudo o que recebeu:
- `sd`: fecha o arquivo e responde `OK END`.
- `ota`: finaliza a partição (por exemplo, `esp_ota_end` + `esp_ota_set_boot_partition`), responde
  `OK END` e **só depois** reinicia.

A IDE espera o `OK END` por até 120 s.

### Imagem completa × aplicativo
A IDE identifica o tipo de `.bin`:
- **aplicativo:** começa com o cabeçalho de app do ESP32 (`0xE9`); pode ir direto para a OTA.
- **completa** (“merged”, bootloader + partições + app, como as do M5Burner): tem a tabela de
  partições (`AA 50`) em `0x8000`. Em `ota`, o launcher precisa ler essa tabela e gravar só a
  partição do app (normalmente `factory`/`ota_0`, em `0x10000`). Em `sd`, ela é salva como está.

A IDE recusa, antes de enviar: arquivo vazio, maior que 8 MB, sem `0xE9` no início, ou compilado para
outro chip (o campo `chip_id` do cabeçalho, no offset 12, precisa ser 9 = ESP32-S3).

## Exemplo de sessão
```text
IDE → HELLO 1                      ← OK HELLO 1 240 AlphaLauncher 0.1
IDE → START sd 10000 1a2b3c4d jogo.bin  ← OK START
IDE ⇒ [0][240 B] [240][240 B] … até 4096    ← ACK 4096
IDE ⇒ … até 8192                  ← ACK 8192
IDE ⇒ … até 10000                 ← ACK 10000
IDE → END                          ← INFO conferindo CRC  ← OK END
```
