# Plano Mestre — Wolf Pi 0 GPIO IDE (Foco Windows)

## Regra geral (vale para TODAS as tarefas desta pasta)
- Escopo: **somente lado Windows** da IDE.
- **NÃO** modifique, remova ou tente "consertar" nada relacionado a Orange Pi / MCU físico:
  - `core/gpio_env.py` → classe `ScriptRunner`
  - `core/gpio_reader.py`
  - `ui/gpio_map_window.py`
  - `ui/gpio_monitor_panel.py`
  - qualquer template com `import OPi.GPIO as GPIO`
  - `_cmd_upload()` (SSH para Orange Pi) — pode continuar como stub
- Se durante uma tarefa você notar que precisaria mexer em algum desses arquivos, **pare e reporte** em vez de alterar.
- Projeto em: `C:\Users\Felipe Messerschmidt\Projetos atuais\Wolf pi 0\Softwares\Ide\`
- Não há Git iniciado ainda. Antes de começar as tarefas, rode `git init` e faça um commit inicial do estado atual, para que cada tarefa possa virar um commit separado e reversível.
- Depois de cada tarefa concluída, rode a IDE (`python main.py`) e confirme visualmente que nada quebrou antes de seguir para a próxima.
- Ao final de cada tarefa, atualize o `statusatual.md` com o que foi feito.

## Ordem recomendada das tarefas

| # | Arquivo | Tarefa | Risco |
|---|---------|--------|-------|
| 1 | `01_git_init.md` | Iniciar Git e primeiro commit | Nenhum |
| 2 | `02_board_manager.md` | Conectar Board Manager ao menu | Baixo |
| 3 | `03_library_manager.md` | Conectar Library Manager ao menu | Baixo |
| 4 | `04_serial_plotter.md` | Instanciar Serial Plotter no painel inferior | Baixo |
| 5 | `05_debugger.md` | Integrar Debugger ao painel inferior + editor | Médio |
| 6 | `06_sketchbook.md` | Integrar Sketchbook à sidebar | Baixo |
| 7 | `07_erros_clicaveis.md` | Criar `_open_file_by_path()` e conectar erros clicáveis | Baixo |
| 8 | `08_busca_ctrl_f.md` | Conectar barra de busca (Ctrl+F) | Baixo |
| 9 | `09_autoformatacao.md` | Conectar autoformatação (Ctrl+T) | Baixo |
| 10 | `10_settings_dialog.md` | Conectar Settings Dialog | Baixo |

Siga essa ordem. Cada arquivo é independente e pode ser executado em uma sessão separada do agente, mas depende do estado deixado pela tarefa anterior (por isso a ordem importa).

## Critério de "pronto" do bloco todo
Ao final das 10 tarefas, a IDE deve permitir, sem erros:
1. Abrir Board Manager e Library Manager pelo menu.
2. Ver a aba Plotter no painel inferior.
3. Iniciar o Debugger e ver a linha destacada no editor.
4. Ver o Sketchbook na sidebar e abrir um arquivo por ele.
5. Clicar em um erro no terminal e ir direto à linha no editor.
6. Usar Ctrl+F para buscar/substituir no editor.
7. Usar Ctrl+T para formatar o arquivo Python atual.
8. Abrir as Configurações pelo botão da toolbar.

Nenhuma dessas mudanças deve alterar comportamento relacionado a Orange Pi.
