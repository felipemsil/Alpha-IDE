# Plano Mestre — Fase 2 (Fluxo de Projeto + Multi-linguagem + Remoção Orange Pi)

## Contexto
A Fase 1 (tarefas 01–11, pasta `tarefas_windows`) já está concluída: widgets
desconectados foram integrados. Esta Fase 2 muda o comportamento central da IDE:
como ela inicia, como projetos são criados/abertos, e formaliza a remoção da
parte Orange Pi da versão Windows atual.

## Regra geral (continua valendo)
- Escopo: **somente lado Windows**, versão atualmente em produção.
- A partir de agora, a regra sobre Orange Pi muda de "não tocar" para
  **"remover/desativar ativamente da build Windows"** — ver Tarefa 17.
  Isso não significa apagar o código para sempre: mover para um local separado,
  fora do caminho de import padrão, preservando para reintegração futura.
- Continue commitando por tarefa (`git commit` ao final de cada arquivo `.md`
  executado), para poder reverter qualquer uma isoladamente.
- Rode a IDE (`python main.py`) após cada tarefa antes de seguir para a próxima.

## Ordem das tarefas

| # | Arquivo | Tarefa |
|---|---------|--------|
| 13 | `13_tela_inicial.md` | Substituir arquivo em branco automático por tela inicial (Novo Projeto / Abrir Projeto) |
| 14 | `14_wizard_novo_projeto.md` | Wizard: escolher linguagem → escolher placa (ou auto-detectar) → nome/local do projeto |
| 15 | `15_cabecalho_projeto.md` | Gerar comentário de cabeçalho (placa/linguagem/projeto) em todo novo projeto |
| 16 | `16_formatos_arquivo.md` | Suporte a abrir projetos existentes `.py`, `.c`, `.ino`, `.hex` |
| 17 | `17_remover_orange_pi.md` | Remover/isolar a parte Orange Pi da build Windows atual |

Siga essa ordem. As tarefas 13→16 formam o fluxo principal; a 17 é uma limpeza
que pode ser feita por último com segurança, já que nada nas tarefas anteriores
deve depender de código Orange Pi.

## Critério de "pronto" da Fase 2
1. Abrir a IDE não cria mais nenhuma aba/arquivo em branco automaticamente.
2. A tela inicial oferece claramente "Novo Projeto" e "Abrir Projeto".
3. "Novo Projeto" pergunta linguagem (Python/C/Arduino) e depois placa (lista real
   ou "Auto-detectar"), cria o arquivo certo (.py/.c/.ino) com o cabeçalho de
   comentário correto, e abre no editor.
4. "Abrir Projeto" tem filtro incluindo `.py`, `.c`, `.ino`, `.hex`.
5. Abrir um `.hex` funciona em modo leitura (não tenta tratar como texto editável de código).
6. Nenhum menu, template, import ou botão da build Windows depende mais de
   `OPi.GPIO`, `gpio_map_window.py`, `gpio_reader.py` ou do `ScriptRunner`
   Orange Pi — a IDE roda 100% sem esses arquivos presentes.
