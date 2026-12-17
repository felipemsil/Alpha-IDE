# Validação do Hex — Tarefa 67 (Parte A)

**Data:** 2026-08-28  
**Arquivo analisado:** `projetos/main_pic18f4550/main_pic18f4550.hex`  
**Script:** `analyze_hex.py` (parsing manual de Intel HEX, sem dependências externas)

> **Nota:** O arquivo `blink_rd4.hex` referenciado na Tarefa 64 não foi encontrado no repositório.
> O hex presente (`main_pic18f4550.hex`) é o projeto ESP32+OLED+DAC gerado pela IDE — foi usado
> como alvo da análise por ser o único `.hex` disponível.
> **Quando o blink RD4 for (re)compilado, rodar `python analyze_hex.py <caminho/blink_rd4.hex>`.**

---

## Convenção de endereços

| Convenção | Bootloader (limite) | Limite físico flash |
|-----------|--------------------|--------------------|
| **Byte** (Intel HEX) | `0x0000 – 0x3FFF` | `0x0000 – 0xFFFF` |
| **Word** (MPLAB IPE) | `0x0000 – 0x1FFF` | `0x0000 – 0x7FFF` |

O MPLAB IPE exibe word addresses. O Intel HEX usa byte addresses (word × 2).  
O `--CODEOFFSET=0x2000` do XC8 é em **word address** → código da aplicação começa no **byte 0x4000**.

---

## Resultado da análise

### Menor endereço de dados

| Byte address | Word address | Situação |
|---|---|---|
| `0x0000` | `0x0000` | **REPROVADO — dentro da região do bootloader** |

### Maior endereço de dados (flash de programa)

| Byte address | Word address | Situação |
|---|---|---|
| `0x7FFF` | `0x3FFF` | OK — abaixo do limite físico `0x7FFF` (word) |

### Config bits

| Endereço absoluto | Descrição |
|---|---|
| `0x00300000 – 0x0030000D` | Registros de configuração PIC18 — normal para XC8 |

---

## Detalhamento do problema

O hex contém **uma única entrada na região do bootloader**:

```
byte 0x0000–0x0003  |  word 0x0000–0x0001  [BOOTLOADER REGION]
```

Esses 4 bytes codificam a instrução:

```
GOTO  <endereço dentro da aplicação>   ; vetor de reset / trampoline do XC8
```

O XC8 gera esse `GOTO` no vetor de reset físico (`0x0000`) mesmo com `--CODEOFFSET=0x2000`.
O **código real da aplicação** começa em byte `0x6C94` (word `0x364A`) e vai até `0x7FFF` (word `0x3FFF`),
bem dentro dos limites esperados.

### Por que isso é um problema com o bootloader USB-uC

Quando o hex é enviado via **drive USB** do bootloader, o bootloader recebe o arquivo inteiro.
Se ele escrever esse `GOTO 0x0000` na flash, sobrescreve o próprio vetor de reset do bootloader,
impedindo o boot na próxima ligação (o µC pula para o meio da aplicação ao invés do bootloader).

---

## Impacto no teste da Parte B (ICSP restrito a `0x2000–0x7FFF`)

**Ao restringir o MPLAB IPE para gravar apenas `0x2000–0x7FFF` (word addresses = `0x4000–0xFFFF` byte):**

- O registro problemático em `0x0000–0x0003` é **automaticamente ignorado** — fica fora do range.
- Só o bloco `0x6C94–0x7FFF` é gravado (inteiramente dentro da região da aplicação).
- O bootloader em `0x0000–0x3FFF` (byte) permanece **intacto**.

Ou seja: para o teste da Parte B (ICSP direto), o hex atual é seguro — desde que o range esteja correto.

---

## Correção recomendada para uso via bootloader USB-uC

Para que o hex possa ser enviado via USB drive sem risco de corromper o bootloader, remover o
registro em `0x0000`. Opções:

### Opção A — Linker script (preferida)
No `app.lkr` ou nas opções extras do XC8, restringir o range de ROM da aplicação:

```
--ROM=0x4000-0xFFFF
```

Isso impede o XC8 de colocar qualquer dado abaixo do byte `0x4000` (word `0x2000`).

### Opção B — Pós-processamento do hex
Filtrar o hex gerado com um script Python para remover qualquer registro tipo `00`
com endereço byte abaixo de `0x4000`:

```python
for line in hex_lines:
    addr = int(line[3:7], 16)
    rec_type = int(line[7:9], 16)
    upper_byte = ...  # rastrear registro 04
    if rec_type == 0x00 and (upper << 16 | addr) < 0x4000:
        continue  # remove registro do bootloader
    output.append(line)
```

### Opção C — USB-uC com filtragem nativa
Alguns firmwares USB-uC ignoram automaticamente bytes abaixo do `CODE_OFFSET`.
Verificar a versão do bootloader instalado (Tarefa 66) para confirmar se isso está habilitado.

---

## Parte B — Instruções para teste via ICSP

> **Execução manual — o usuário realiza com o PICkit conectado via ICSP.**

### Passo 1 — Configurar o MPLAB IPE

1. Conectar o PICkit ao conector ICSP da placa (não desconectar o bootloader).
2. Abrir o MPLAB IPE, selecionar dispositivo `PIC18F4550`, selecionar programador PICkit.
3. Em **Source**, abrir o arquivo hex (`main_pic18f4550.hex` ou `blink_rd4.hex`).
4. Na aba **Settings → Advanced Mode → Memories**:
   - **Desmarcar** EEPROM e ID Memory.
   - Em **Program Memory Range**, mudar de `0-7FFF` para **`2000-7FFF`** (word addresses).
   - Não é necessário marcar "Preserve Program Memory" — o range já protege o bootloader.
5. Clicar em **Program**.

O IPE gravará **somente** bytes `0x4000–0xFFFF`, deixando o bootloader (`0x0000–0x3FFF`) intacto.

### Passo 2 — Testar

1. Desconectar o PICkit.
2. Conectar o USB normalmente (**sem** segurar botão de bootloader).
3. Observar o LED em RD4.

### Passo 3 — Interpretar

| Resultado | Diagnóstico |
|---|---|
| **LED pisca** | Hex, offset, Fosc e fiação estão corretos. Problema é **100% no bootloader USB-uC** (lógica de escrita via drive e/ou jump para aplicação). Focar na Tarefa 66. |
| **LED não pisca** | Problema não é o bootloader. Investigar: LED realmente em RD4? Resistor e polaridade corretos? `_XTAL_FREQ` confirmado? Compilar `blink_rd4.c` isoladamente (sem o projeto ESP32+OLED). |

---

## Critério de aceite desta tarefa

- [x] Script `analyze_hex.py` escrito e executado com sucesso
- [x] Menor endereço identificado: byte `0x0000` (word `0x0000`) — **REPROVADO** (bootloader region)
- [x] Maior endereço identificado: byte `0x7FFF` (word `0x3FFF`) — **APROVADO** (dentro do limite)
- [x] Causa documentada: XC8 gera GOTO no vetor de reset físico mesmo com `--CODEOFFSET=0x2000`
- [x] Correção recomendada: adicionar `--ROM=0x4000-0xFFFF` nas opções do linker
- [x] Confirmado que teste ICSP com range `0x2000–0x7FFF` é seguro mesmo com o hex atual
- [ ] **Pendente:** resultado físico do teste ICSP (executado pelo usuário)
