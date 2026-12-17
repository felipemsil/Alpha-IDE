# NOTAS_XC8_FLAGS.md — Flags validadas para xc8-cc v2+/v3+

> Gerado pela Tarefa 78 — Wolf Pi 0 IDE  
> Compilador testado: **xc8-cc v3.00** (`C:\Program Files\Microchip\xc8\v3.00\bin\xc8-cc.exe`)

---

## Flags usadas pelo pipeline da IDE (todas validadas)

### `-mcpu=<device>`
- **O que faz**: Seleciona o MCU alvo (ex: `18F4550`).
- **Referência**: `xc8-cc --help` → `-mcpu / Select device`
- **Exemplo**: `-mcpu=18F4550`
- **Status**: ✓ Válida em v2+/v3+

---

### `-mcodeoffset=<valor>`
- **O que faz**: Desloca os vetores de reset e interrupção para o endereço especificado.
  Usado para o bootloader USB-uC (MSD), que ocupa o início da flash (0x0000–0x1FFF word).
  Com `-mcodeoffset=0x2000`, a aplicação começa em word 0x2000 = byte 0x4000.
- **Referência**: `xc8-cc --help` → `-mcodeoffset / Specify the offset applied to reset and interrupt vectors`
- **Exemplo**: `-mcodeoffset=0x2000`
- **Quando usar**: Apenas quando o drive do bootloader USB-uC (MSD) está detectado (`_pic_boot_drive != ""`).
- **Status**: ✓ Válida em v2+/v3+

---

### `-mrom=default,-62c0-7fff`
- **O que faz**: Exclui o intervalo `0x62C0–0x7FFF` (byte addresses) do mapa de ROM
  disponível para o linker. O `default` mantém o mapa completo do chip; o prefixo `-`
  (sinal de menos) antes do range **exclui** aquele intervalo.
  Usado para o bootloader mikroElektronika HID, cujo corpo começa em byte `0x62FC`
  (word `0x317E`), alinhado ao bloco de erase (64 bytes) → `0x62C0`.
- **Referência**: `xc8-cc --help` → `-mrom / Adjust program memory ranges`
- **Exemplo**: `-mrom=default,-62c0-7fff`
- **Atenção ao formato**: endereços são hex **sem** prefixo `0x` (ex: `62c0`, não `0x62C0`).
- **Quando usar**: Todos os casos exceto USB-uC MSD — inclusive quando nenhum dispositivo
  está conectado (compilação offline), porque o usuário tipicamente compila antes de conectar.
- **BOOTSTART confirmado**: analisado de `USB HID Bootloader_8Mhz.hex` via `analyze_hex.py`
  em 2026-09-02 (Tarefa 79). Valor anterior `7800` era suposição não confirmada.
- **Status**: ✓ Válida em v2+/v3+

---

## Flags legadas (NÃO usar no xc8-cc v2+/v3+)

### `--ROM=<range>` (XC8 v1.xx)
- **Problema**: Gera `warning: (2044) unrecognized option "--ROM=..."` no xc8-cc v2+/v3+.
  Em testes com v3.00, o compilador ainda aplica a restrição apesar do warning — mas
  é sintaxe depreciada e não confiável.
- **Substituto**: `-mrom=default,-<start>-<end>` (v2+/v3+)
- **Status**: ✗ Legada — não usar

### `--CODEOFFSET=<valor>` (XC8 v1.xx)
- **Problema**: Não reconhecida pelo xc8-cc v2+/v3+, gera (2044).
- **Substituto**: `-mcodeoffset=<valor>` (v2+/v3+)
- **Status**: ✗ Legada — não usar

### `--lkr=<arquivo>` / `<arquivo>.lkr` como input
- **Problema**: XC8 v3.00 gera erro (2044) para `--lkr=` e erro (894) se o `.lkr`
  for passado como arquivo de entrada. Formato de linker script legado do MPLINK/XC8 v1.
- **Alternativa**: usar flags de linha de comando (`-mcodeoffset`, `-mrom`, `-mreserve`).
- **Status**: ✗ Legada — não usar (descoberto na Tarefa 71)

### `--mode=free` (XC8 v1.xx)
- **Problema**: Não reconhecida pelo xc8-cc v2+/v3+.
- **Status**: ✗ Legada — não usar

### `--no-config-bits` (XC8 v1.xx)
- **Problema**: Não reconhecida pelo xc8-cc v2+/v3+.
- **Alternativa**: Omitir `#pragma config` no código fonte se necessário.
- **Status**: ✗ Legada — não usar

### `BOOTPR` (símbolo de linker v1.xx)
- **Problema**: Símbolo para linker MPLINK/XC8 v1; não existe no xc8-cc v2+/v3+.
- **Status**: ✗ Legada — não usar

---

## Outras flags úteis disponíveis (não usadas atualmente, referência futura)

| Flag | O que faz |
|------|-----------|
| `-mreserve=rom@0x7800:0x7FFF` | Alternativa a `-mrom` para reservar intervalo |
| `-mdownload-hex` | Adapta o HEX para compatibilidade com bootloaders (função exata depende da versão) |
| `-Os` | Otimiza para tamanho (reduz programa quando há problema de espaço) |
| `-msummary=+mem` | Exibe sumário de memória detalhado |
| `--fill=0xFF` | Preenche memória não usada com 0xFF |

---

## Evidência de funcionamento

```
$ xc8-cc -mcpu=18F4550 -mrom=default,-7800-7fff main_pic18f4550.c -o main_pic18f4550_new.hex

18F4550 Memory Summary:
    Program space        used  1370h (  4976) of  8000h bytes   ( 15.2%)
    Data space           used   20Eh (   526) of   800h bytes   ( 25.7%)
    Configuration bits   used     7h (     7) of     7h words   (100.0%)
    EEPROM space         used     0h (     0) of   100h bytes   (  0.0%)
    ID Location space    used     0h (     0) of     8h bytes   (  0.0%)

Exit: 0   (sem warning 2044)
```

```
$ python analyze_hex.py main_pic18f4550_new.hex

  Menor endereco  : 0x00000000  (word: 0x0000)
  Maior endereco  : 0x000077FF  (word: 0x3BFF)   ← < 0x7800 ✓

  [OK] mikroE HID: nenhum dado em 0x7800-0x7FFF (area do bootloader)

Resultado mikroe HID : OK (mikroe)
```

---

## Passo 5 — Teste no hardware (pendente — requer ação manual)

O hex `main_pic18f4550_new.hex` (endereço máximo `0x77FF`) está pronto para gravação.

**Procedimento:**
1. Conectar o PIC18F4550 em modo bootloader HID (segurar botão de boot ao conectar USB).
2. Abrir o `mikroBootloader.exe`.
3. Selecionar `main_pic18f4550_new.hex` (ou o hex gerado pelo Ctrl+R na IDE).
4. Clicar em **Start**.
5. Confirmar: o aviso `"HEX file contains code over device bootloader area"` **não** aparece.
6. Reportar resultado do teste `0xA5` no OLED (tela inteira acesa ou não).
