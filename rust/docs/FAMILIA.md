# Alpha IDE na família de apps de engenharia

A Alpha IDE agora segue o mesmo jeito do PneumaCAD e do EletroSim: tem um formato de
arquivo próprio, uma tela de carregamento, uma galeria de projetos na entrada, um
instalador só para o usuário e atualização pelo GitHub Releases.

## O formato .alf

Cada projeto é um arquivo só, `NomeDoProjeto.alf`, que por dentro é um .zip (como o .docx).
Dentro dele ficam o código (.c, .py, .ino), o `projeto.json` (placa, linguagem, arquivo
principal) e a pasta `build/`, onde vão os .hex e .bin gerados, incluindo o .bin do Cardputer.
Dois cliques abrem o projeto na Alpha IDE, que desempacota numa pasta de trabalho
(`%LOCALAPPDATA%\AlphaIDE\abertos`) e grava tudo de volta no .alf a cada mudança. Se a IDE
fechar sem gravar, o que faltou volta ao .alf na próxima vez que o projeto abrir.
A placa pode ser `auto`: o projeto usa a placa que estiver conectada. Projetos antigos (pasta
`Nome.alf/`, ou pasta com um arquivo .alf ao lado do código) viram arquivo .alf na primeira vez
que abrem; a pasta antiga fica guardada em `.alpha-antigos/`, ao lado.

O ícone do .alf é `assets/alf-chip.ico`: a folha com o A e um microcontrolador pequeno à direita
(escolhido em 31/12/2026). O .exe guarda esse ícone como recurso 2, que o Explorador usa nas pastas de
trabalho, e o instalador associa ele aos arquivos .alf.

## Onde a aparência muda em relação à versão em Python

O layout do editor, dos menus, das abas de baixo e da barra de status continua igual ao
PyQt6. Muda só isto:

1. **Tela de carregamento** (640x360): código C sendo digitado à esquerda, logo e passos
   à direita. Clique ou Esc pula.
2. **Galeria "Seus projetos"** no lugar da tela de boas-vindas e do Sketchbook lateral.
   Cartões com prévia do código, placa e data. Ctrl+B abre e fecha.
3. **Logo A pequeno** antes do menu Arquivo e no ícone da janela e do .exe.
4. **Aba Cardputer** só aparece quando o projeto é para o Cardputer ou quando um ESP32
   com USB nativo (Cardputer) está conectado. O Bluetooth saiu.
5. **Faixa de atualização** acima da barra de status quando há versão nova.

## Atualização automática

`src/core/update.rs` procura o último release no GitHub, baixa
`AlphaIDE-setup-x64.exe`, confere o SHA-256 quando o release traz um, e roda o instalador
com `/S /RELAUNCH`. Fica desligado até a constante `REPO` receber o nome do repositório.
Só funciona na cópia instalada (com `Desinstalar.exe` ao lado do programa).

## Proposta do pacote

Hoje cada app repete as mesmas peças. A proposta, sem mexer nos outros repositórios por
enquanto:

1. **Crate base compartilhado** (`[NOME DO PACOTE]-base`): tela de carregamento, galeria,
   logs, atualização pelo GitHub e cores da família. A pasta `src/familia/` daqui já está
   separada para virar esse crate.
2. **Instalador único opcional**: um setup que oferece Alpha IDE, PneumaCAD e EletroSim
   como componentes, cada um ainda com seu próprio instalador e atualização.
3. **Formatos irmãos**: `.alf` (Alpha IDE) ao lado dos formatos do PneumaCAD e do
   EletroSim, todos JSON com `formato`, `versao` e `criado_em`.

O nome do pacote fica para você decidir.
