# Tarefa 5 — Integrar o Debugger (pdb) ao Painel Inferior e ao Editor

## Contexto
`ui/debugger_panel.py` implementa `DebuggerPanel` (roda `python -m pdb script.py`
em subprocesso, com botões Iniciar/Próximo/Entrar/Sair/Continuar/Parar, árvore de
variáveis locais, stack trace e campo de avaliação de expressão). Ele existe mas
não está adicionado ao `BottomPanel` nem conectado ao editor.

Este é o item de **risco médio** da lista — envolve conectar sinal do painel ao
editor, então teste com calma antes de seguir para a próxima tarefa.

## Arquivos envolvidos
- `ui/bottom_panel.py`
- `main_window.py`
- `ui/editor.py` (já possui `highlight_current_debug_line()`, conforme documentado — não precisa criar, só conectar)

## Passos
1. No `BottomPanel.__init__()`, instanciar e adicionar `DebuggerPanel` como nova aba
   (mesmo padrão de `_add_panel_tab` usado nas outras abas):
   ```python
   from ui.debugger_panel import DebuggerPanel

   self._debugger = DebuggerPanel()
   self._add_panel_tab("Debugger", self._debugger)
   ```
2. Em `main_window.py`, adicionar um comando para iniciar o debugger no arquivo
   ativo, por exemplo `_cmd_debug()`:
   ```python
   def _cmd_debug(self):
       current_path = self._editor.current_file_path()  # usar o getter real existente no projeto
       self._bottom._debugger.start(current_path)  # usar o método real de start já existente em DebuggerPanel
       self._bottom.show_tab("Debugger")
   ```
   Ajuste os nomes de métodos ao que realmente existe no código — não invente API nova no `DebuggerPanel`, apenas descubra e use a que já existe.
3. Conectar o sinal de linha atual do debugger ao editor:
   ```python
   self._bottom._debugger.step_reached.connect(
       self._editor.highlight_current_debug_line
   )
   ```
4. Adicionar/confirmar um atalho ou item de menu para `_cmd_debug()` (ex: F5 ou menu Executar → Debugar).

## Critério de aceite
- Nova aba "Debugger" aparece no painel inferior.
- Ao iniciar o debug em um script Python simples, a linha atual é destacada no editor conforme o usuário avança (Próximo/Entrar/Sair).
- Variáveis locais aparecem na árvore do painel.
- Parar o debugger encerra o subprocesso sem travar a IDE.

## Não fazer
- Não tentar fazer o debugger funcionar com scripts que dependem de GPIO real (Orange Pi) — teste apenas com scripts Python puros.
- Não alterar a lógica interna de `DebuggerPanel`, apenas conectar o que já existe.
