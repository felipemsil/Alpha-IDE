# NOTAS_MIKROE_HID.md — PIC18F4550 + mikroElektronika HID Bootloader

> Gerado pela Tarefa 68 — Wolf Pi 0 IDE

---

## 1. O que é o mikroe-uhb

Projeto open-source que reverse-engenheirou o protocolo USB HID do `mikroBootloader.exe`:
- Repositório: https://github.com/thotypous/mikroe-uhb
- Licença: MIT
- Linguagem: Python (2.7 e 3.x)
- Testado especificamente com PIC18F4550

O código foi **vendorizado** para dentro da IDE em `core/mikroe_uhb/` e adaptado para Python 3.

---

## 2. Dependências e instalação

### Dependência Python
```
pip install hidapi>=0.14.0
```

O pacote `hidapi` é o wrapper Python para `libhidapi`. No Windows, ele usa a API HID nativa (não precisa de WinUSB/Zadig).

### Status no projeto
- Adicionado em `requirements.txt`
- `core/mikroe_uhb/` — módulos vendorizados (Python 3)
- `core/mikroe_uhb/hid/generic.py` — wrapper hidapi (Windows/macOS/FreeBSD)

---

## 3. VID/PID do bootloader HID

### Valor medido no hardware do usuário (Tarefa 83 — definitivo)

```
USB\VID_2DBC&PID_0001&REV_0001
USB\VID_2DBC&PID_0001
```

| VID    | PID    | Origem |
|--------|--------|--------|
| `0x2DBC` | `0x0001` | **Medido no hardware real** — bootloader "El Profe Zurco" |
| `0x1234` | `0x0001` | mikroElektronika oficial (fóruns) |
| `0x0001` | `0x0001` | BootProg (Tiago Henrique) |

O VID `0x1234` veio de documentação de fóruns e era incorreto para este hardware específico.
O bootloader "El Profe Zurco" é compatível com o protocolo do `mikroBootloader.exe` v2.8
e com `mikroe-uhb` — a diferença é apenas o VID/PID.

A IDE testa todos os IDs da lista `MIKROE_HID_IDS` em `core/board_detector.py` e também
faz fallback por string (`mikro`, `bootloader`, `zurco`) em qualquer dispositivo HID.

**No Gerenciador de Dispositivos do Windows:** aparece como "HID-compliant device"
com `VID_2DBC&PID_0001` (no hardware deste usuário).

O dispositivo **não** cria porta COM — é HID puro. Por isso um `PicHidDetector` dedicado
foi criado em `core/board_detector.py`.

---

## 4. Firmware do bootloader para PIC18F4550

### Onde encontrar

O arquivo `.hex` do bootloader HID está disponível **dentro da instalação do mikroC PRO for PIC**:

```
C:\Program Files (x86)\Mikroelektronika\mikroC PRO for PIC\
  Defs\
    HID Bootloader\
      pic18f4550_CRYSTAL_8MHz.hex   ← provável nome
```

(O nome exato pode variar por versão do mikroC. Procure na pasta `Defs\` ou `HID Bootloader\`.)

### Versões por frequência de cristal

O bootloader é compilado separadamente para cada frequência:
| Arquivo | Cristal |
|---------|---------|
| `*_4MHz.hex` | 4 MHz |
| `*_8MHz.hex` | **8 MHz ← usar este** |
| `*_20MHz.hex` | 20 MHz |

**A placa do usuário usa 8 MHz.** Use obrigatoriamente a versão 8 MHz.

### Se não tiver o mikroC instalado

Alternativas:
1. Baixar o trial do mikroC PRO for PIC (gratuito para chips ≤2KB) em mikroe.com
2. Após instalar, extrair o `.hex` do bootloader
3. O `blink_rd4.hex` da Tarefa 27 não depende do bootloader — só o bootloader em si precisa ser gravado via ICSP

---

## 5. Endereço de início do bootloader (BootStart)

**Valor confirmado via `analyze_hex.py` no arquivo `USB HID Bootloader_8Mhz.hex` (Tarefa 79):**

```
Menor endereco do corpo do bootloader : byte 0x62FC  (word 0x317E)
Maior endereco do corpo do bootloader : byte 0x7B5B
```

O bootloader também coloca pequenos stubs nos vetores de interrupção (0x0000–0x0019), mas
esses são patchados pelo `mikroe-uhb` ao gravar — não pertencem à área de proteção.

| Parâmetro | Valor |
|-----------|-------|
| **BOOTSTART (byte, corpo)** | **0x62FC** |
| **BOOTSTART alinhado ao bloco de erase (64B)** | **0x62C0** ← usar nas flags |
| Último byte do bootloader | 0x7B5B |
| Último byte seguro da aplicação | **0x62BF** |

**Flag correta no xc8-cc:**
```
-mrom=default,-62c0-7fff
```

Isso exclui 0x62C0–0x7FFF do mapa de ROM. A aplicação fica em 0x0000–0x62BF (~25KB).

> **Nota:** O valor `0x7800` que aparecia neste arquivo (Tarefas 68–78) era uma
> suposição não confirmada. O `BOOTSTART` real foi determinado lendo o hex do
> bootloader em 2026-09-02 (Tarefa 79).

**Diferença crítica em relação ao USB-uC:**
| Bootloader | Offset da aplicação |
|------------|---------------------|
| USB-uC | 0x2000 (bootloader no início) |
| mikroElektronika HID | 0x0000 (aplicação começa no início, bootloader no fim) |

---

## 6. Flags de compilação XC8 v2+ (sem .lkr)

**XC8 v2.0+ (LLVM-based) não aceita arquivos `.lkr`** — esse formato é herança do MPLINK/XC8 v1.x.
O controle de memória é feito por flags de linha de comando:

### mikroElektronika HID (app em 0x0000, limitada a 30KB):
```
xc8-cc -mcpu=18F4550 --ROM=0x0000-0x77FF main.c -o main.hex
```
Sem `-mcodeoffset` — o reset vector fica em 0x0000, que é o padrão.
`--ROM=0x0000-0x77FF` impede código em 0x7800-0x7FFF (área do bootloader).
O mikroe-uhb **patcha o reset vector automaticamente** ao gravar.

### USB-uC MSD (app em 0x2000):
```
xc8-cc -mcpu=18F4550 -mcodeoffset=0x2000 main.c -o main.hex
```
`-mcodeoffset=0x2000` desloca reset e interrupt vectors para 0x2000, deixando os primeiros 8KB para o bootloader USB-uC.

**A IDE aplica esses flags automaticamente** via Ctrl+R:
- Se o **drive USB-uC** estiver conectado: usa `-mcodeoffset=0x2000`
- Em todos os outros casos (HID detectado OU nenhum dispositivo): compila **sem offset**

> **Nota Tarefa 71:** `--lkr=` causa erro (2044) e passar `.lkr` como input causa erro (894)
> em XC8 v3.00. A flag correta é `-mcodeoffset`. Descoberto empiricamente em 2026-08-31.

> **Nota Tarefa 75:** O aviso "HEX file contains code over device bootloader area" no
> `mikroBootloader.exe` era causado pelo uso errado de `-mcodeoffset=0x2000` (USB-uC)
> para um projeto mikroElektronika. O bootloader BootProg/mikroElektronika fica no FIM
> da memória — o código do usuário começa em 0x0000 sem nenhum offset especial.
> Referência: "Este não precisa da instrução org, pois o bootloader é gravado no final
> da memória." (criador do BootProg, fórum MikroElektronika).

---

## 7. Como gravar o bootloader via ICSP (ação manual)

1. Abra o MPLAB X IPE (ou PICkit 2/3 standalone)
2. Conecte o PICkit ao conector ICSP da placa (VPP, VDD, VSS, PGEC, PGED)
3. Selecione o arquivo `.hex` do bootloader HID 8MHz
4. Clique em Program
5. Desconecte o PICkit
6. Conecte o PIC via USB — ele deve aparecer no Gerenciador de Dispositivos como HID

---

## 8. Fluxo de upload via Alpha IDE

1. Compile o projeto: **Ctrl+R**
   - Com bootloader HID detectado: usa `--ROM=0x0000-0x77FF` (limita app a 30KB)
   - Gera `<projeto>.hex` na pasta do projeto
2. Conecte o PIC via USB (com o bootloader HID gravado)
3. A barra de status mostra: **PIC18F4550 (HID detectado)**
4. Clique em **Gravar (Ctrl+E)**
   - A IDE abre o dispositivo HID
   - Lê as informações do bootloader (MCU, BootStart, etc.)
   - Grava o .hex via protocolo USB HID
   - O PIC reinicia e executa a aplicação

---

## 9. Conflito com mikroBootloader.exe (Passo 2 da Tarefa 72)

USB HID **pode ou não** permitir múltiplas conexões simultâneas dependendo do driver/SO:

- **Windows**: o `hidapi` abre o dispositivo em modo não-exclusivo por padrão (usando `HidD_GetPreparsedData`). Na prática, **o `mikroBootloader.exe` e a Alpha IDE conseguem detectar o dispositivo simultaneamente**, mas apenas um deve tentar gravar por vez.
- **Recomendação**: feche o `mikroBootloader.exe` antes de usar Ctrl+E na Alpha IDE para evitar condição de corrida durante a gravação.
- A detecção (polling a cada 2 s via `hid.enumerate`) não interfere com o `mikroBootloader.exe` aberto.

---

## 10. Troubleshooting

| Sintoma | Causa | Solução |
|---------|-------|---------|
| Dispositivo não detectado | Bootloader não gravado | Gravar via ICSP (seção 7) |
| VID/PID errado | Bootloader customizado | Verificar VID/PID no Gerenciador de Dispositivos |
| `hidapi não instalado` | pip ausente | `pip install hidapi` |
| `MCUType não suportado` | Bootloader ARM/PIC32 | Versão errada do bootloader |
| LED não pisca após upload | Offset errado na compilação | Para HID: usar `--ROM=0x0000-0x77FF` (sem `-mcodeoffset`); para USB-uC: usar `-mcodeoffset=0x2000` |
| "code over bootloader area" | Código invade 0x62C0-0x7FFF | O programa excede ~25KB — reduza o código ou remova `const` de arrays grandes |
| Cristal errado | Bootloader 4MHz/20MHz | Usar obrigatoriamente a versão 8MHz |
| Erro ao gravar com IDE aberta | Conflito com mikroBootloader.exe | Fechar o app oficial antes de usar Ctrl+E |

---

## 11. Código USB-uC (Tarefas 27-67) — mantido intacto

O `PicMsdDetector` e `PicMsdUploader` (USB-uC) **não foram removidos**. A IDE usa automaticamente:
- **HID** quando `PicHidDetector` detecta VID=0x1234 (prioridade)
- **MSD** quando `PicMsdDetector` detecta drive com label `PIC18F4550` (legado USB-uC)
- **Nenhum detectado**: exibe mensagem orientando para HID (bootloader padrão atual)

Os dois caminhos coexistem sem conflito de detecção.

---

## 12. Segurança da gravação HID (Tarefa 88 — 2026-09-16)

Correções após um bootloader corrompido na última gravação que "funcionou".

### Causas encontradas no código
| # | Defeito | Efeito |
|---|---------|--------|
| 1 | `_on_hid_upload_progress` chamava `StatusBar.showMessage()`, que não existe (StatusBar é QWidget) | `AttributeError` no 1º sinal de progresso → PyQt6 derruba a IDE **enquanto a thread já apagava a flash**. Com o reset vector apagado e não regravado, o PIC não entra mais no bootloader → só ICSP recupera |
| 2 | Compilação com `-mrom=default,-6300-7fff` (BootStart lido = `0x6300`) | XC8 põe o `goto start` em `0x62FC` = slot de salto; a gravação o sobrescreve → aplicação presa em loop (visto em `testeoled.hex`) |
| 3 | Sessão fazia `SYNC → INFO → BOOT` e lia HID sem timeout | Firmware ignora SYNC antes do BOOT → thread travada para sempre ("não reconhece") |
| 4 | Sessão conectava mesmo com `mikroBootloader.exe` aberto e reconectava logo após o REBOOT | IDE e `mikroBootloader.exe` falando ao mesmo tempo misturam pacotes; programa não rodava após gravar |
| 5 | ERASE com endereço do último bloco e `counter=N` (herdado do mikroe-uhb) | Se o firmware apagar para cima, apaga N-1 blocos do bootloader |

### Fluxo atual (`core/mikroe_hid_session.py` + `core/pic18_hid_flash.py`)
1. PIC enumera em bootloader → IDE conecta sozinha (`INFO → BOOT → SYNC`), **segura** o
   bootloader como o mikroBootloader, troca a placa para PIC18F4550 e mostra "Conectado"
   (detector a cada 500 ms). Não conecta se o `mikroBootloader.exe` estiver aberto.
2. Ctrl+E → **validação completa sem tocar na flash** (`build_plan`): BootStart alinhado;
   `.hex` sem nada em `>= BootStart-4`; `GOTO` em 0x0000 para código existente.
   Reprovado → nada apagado, a sessão continua segurando.
3. `SYNC → ERASE(counter=1)+WRITE` por bloco, bloco 0 primeiro → `REBOOT`
4. Depois de gravar (ou de Ferramentas → Reiniciar PIC) a IDE para de segurar o PIC,
   para o programa rodar nos próximos resets. Ctrl+E religa: a gravação fica
   aguardando e acontece no próximo reset do PIC.
5. O bootloader salta para o programa SEM reset de hardware (USB/interrupções podem
   continuar ligados): o programa deve desligar `INTCON`, `PIE1/2`, `UIE`, `UCON` no início.
6. Não deixa fechar a IDE durante a gravação; ao fechar, libera o PIC (REBOOT).
7. Leitura HID com timeout de 5 s.

Flag de compilação: `-mrom=default,-<(BootStart-4) alinhado a 64>-7fff` → `-62c0-7fff` para BootStart `0x6300`.

### Recuperar um bootloader corrompido
Regravar `USB HID Bootloader_8Mhz.hex` via ICSP (seção 7). Não há como recuperar via USB.
