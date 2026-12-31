# Alpha IDE em Rust

Reconstrução da Alpha IDE (PyQt6) em Rust, com interface em **egui/eframe**.
O resultado é um único executável nativo (`alpha-ide.exe`), que abre em
menos de um segundo e não precisa de Python para a interface.

A versão PyQt6 antiga fica guardada no branch `python-legado`. Esta pasta usa
as `bibliotecas/` da raiz do repositório.

## Como compilar

```
cd rust
cargo build --release
```

O executável fica em `rust/target/release/alpha-ide(.exe)`. Ele procura as
pastas `bibliotecas/` e `projetos/` subindo a partir de onde está; para
apontar outra pasta, defina `ALPHA_IDE_ROOT`.

Gerar o `.exe` do Windows a partir do Linux:

```
rustup target add x86_64-pc-windows-gnu
cargo build --release --target x86_64-pc-windows-gnu
```

Testes do núcleo (parser de HEX, plano de gravação do PIC, editor, realce):

```
cargo test --lib
```

## O que já funciona

- Editor com abas, números de linha, realce de Python, C/Arduino e Verilog,
  indentação automática, pares automáticos, Ctrl+D, Ctrl+/, Tab/Shift+Tab,
  snippets (Tab) e completar (Ctrl+Espaço), localizar/substituir, ir para linha.
- Projetos: assistente de novo projeto (alphaide.json, modelos por placa),
  árvore do projeto, recentes, reabre os arquivos da última sessão.
- **PIC18F4550**: compilação com XC8 (mesmas flags da versão Python,
  BootStart lido do bootloader), gravação pelo bootloader HID mikroE
  (INFO → BOOT → SYNC, mesma validação do .hex antes de apagar qualquer
  coisa, sessão segurada, REBOOT) e cópia para o drive MSD.
- **Pico / Pico 2**: MicroPython com `mpremote` (verificar e executar).
- **ESP32 / S3 / C3 e UNO R4 WiFi**: `arduino-cli compile` e `upload`.
- **Tang Nano 9K**: yosys + nextpnr-himbaechel + gowin_pack + openFPGALoader.
- Detecção automática de placas (USB VID:PID, bootloader HID, drive MSD).
- Monitor serial, plotter serial, terminal com saída colorida, aba de erros
  com clique para ir à linha.
- Bibliotecas (XC8 locais, arduino-cli, mpremote mip), formatador,
  verificação das ferramentas instaladas, git somente leitura.
- Assistente de IA local via Ollama.

## Interface (mesmo layout do PneumaCAD)

- **Barra de cima** (no lugar da barra de título do Windows, como no PneumaCAD): logo e
  "Alpha IDE" abrem o menu (com Início, Arquivo, Editar, Debug, Ferramentas, Git); uma aba para
  cada projeto aberto, como num navegador (na aba aberta, o clique abre o menu do projeto);
  caixa de comando no meio (Ctrl+L: comando, nome de projeto ou número de linha);
  desfazer/refazer, ajuda e minimizar/maximizar/fechar. Arrastar a barra move a janela, dois
  cliques maximizam e as bordas redimensionam.
- **Faixa de ferramentas** com todos os grupos abertos lado a lado (Código, Placa, Depurar e Ferramentas, com o nome embaixo),
  com Exemplos e Bibliotecas à direita.
- **Barra de baixo**: placa (clique troca), conexão/porta, mensagens, local do
  projeto (clique abre a pasta), IA ao digitar, linguagem e Ln/Col.
- No Início não aparecem a faixa, a barra de baixo nem o painel do terminal.

## Abas de baixo

- **Shell**: Python interativo do computador (Enter executa, ↑↓ histórico, Ctrl+L limpa).
- **Debugger**: pdb no arquivo .py aberto. F6 inicia/para, F10 próximo, F11 entra,
  Shift+F11 sai, F5 continua; a linha atual fica marcada no editor e as variáveis aparecem ao lado.
- **DISPOSITIVO**: arquivos da placa MicroPython (enviar, baixar, apagar, criar pasta).
  Só aparece com placa MicroPython.
- **IA ao digitar**: sugestão em cinza enquanto digita (Tab aceita, Esc descarta,
  Ctrl+Shift+Espaço pede na hora). Usa o Ollama local; se ele não responder, a IDE
  avisa na barra de baixo e espera um minuto antes de tentar de novo.
- **Gerenciador de Placas** (Ctrl+Shift+B) e **Bibliotecas** para PIC18, Arduino/ESP32
  (arduino-cli) e MicroPython, inclusive instalar de um .zip ou de uma pasta.

## O que ainda falta

- Atualização automática: falta definir o repositório de onde baixar as versões.

## Aba Cardputer (USB-C)

A aba do M5Stack Cardputer ADV só aparece quando o Cardputer está ligado no USB-C (USB nativo da Espressif,
VID 303A) ou quando o projeto aberto é de placa **M5Stack Cardputer**. Aí `Ferramentas › Cardputer (USB-C)` ou
**Ctrl+Shift+K** abre a aba.
A gravação usa o [espflash](https://github.com/esp-rs/espflash) como biblioteca, sem programa externo:

- **Porta**: o USB nativo do ESP32-S3 (VID 303A) aparece primeiro.
- **Gravar no Cardputer**: um `.bin` completo (bootloader + partições, ex. `*.merged.bin`) vai para o endereço 0x0;
  um `.bin` só de app vai para o espaço de app do Alpha Launcher (0x190000) e aparece na aba Apps do launcher.
  O arquivo é conferido antes (cabeçalho ESP32, chip ESP32-S3, tamanho) e verificado depois de gravar.
- **Compilar e gravar o launcher**: compila `firmware/cardputer/AlphaLauncher` com o arduino-cli
  (`esp32:esp32:m5stack_cardputer:FlashSize=8M`) e grava o resultado.
- **Instalar dependências**: núcleo ESP32 e biblioteca M5Cardputer pelo arduino-cli.
- **Voltar ao launcher**: apaga só o otadata, o app continua gravado.

Se o Cardputer não entrar em modo de gravação, segure **G0** ao ligar.

## Logs e erros

Tudo o que a IDE faz vai para um arquivo de log por dia, em `%APPDATA%\AlphaIDE\logs`
(no Linux, `~/.config/AlphaIDE/logs`):

- `alpha-ide-AAAA-MM-DD.log`: log do dia; passando de 5 MB vira `.1.log`. Ficam os 14 mais recentes.
- `falha-AAAAMMDD-HHMMSS.txt`: se a IDE quebrar, o erro, a pilha e as últimas linhas do log.
  Na próxima abertura a IDE avisa e oferece **Copiar relatório**.
- `relatorio-AAAAMMDD-HHMMSS.txt`: gerado pelo botão **Gerar relatório** (aba Log ou menu Ferramentas);
  leva sistema, placa, portas e o log recente, sem chaves nem senhas, e já vai para a área de transferência.

Na tela: erros aparecem como aviso no canto inferior direito (com **Ver log**), e a aba **Log** mostra
tudo com filtro por nível e por texto, **Abrir pasta dos logs** e **Copiar o que está visível**.
Para reportar um problema, anexe o relatório (ou cole o texto copiado) na conversa.

## Janela

A IDE abre maximizada (ocupa a tela, com a barra de título). **F11** (ou `Exibir › Tela cheia`)
alterna a tela cheia sem bordas; ao sair dela, a janela volta maximizada.
