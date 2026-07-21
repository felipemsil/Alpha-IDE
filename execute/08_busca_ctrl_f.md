# Tarefa 8 — Conectar a Barra de Busca (Ctrl+F)

## Contexto
`ui/find_bar.py` já existe e implementa a UI de busca/substituição. O editor já
possui os métodos `find()`, `replace_current()` e `replace_all()` com highlight
amarelo das ocorrências. Falta apenas conectar a action `mb["find"]` (ou
equivalente) em `_connect_signals()` de `main_window.py`.

## Arquivos envolvidos
- `main_window.py`

## Passos
1. Confirmar como o `FindBar` é (ou deveria ser) exibido — provavelmente como uma
   barra sobreposta na parte superior do editor, ativada por Ctrl+F.
2. Instanciar o `FindBar` (se ainda não estiver instanciado em algum lugar) e
   conectar seus sinais aos métodos já existentes no editor: `find()`,
   `replace_current()`, `replace_all()`.
3. Em `_connect_signals()`, conectar a action de menu/atalho de busca:
   ```python
   self._menubar._actions["find"].triggered.connect(self._toggle_find_bar)
   ```
   Implementar `_toggle_find_bar()` para mostrar/esconder o `FindBar` e focar o campo de busca.
4. Garantir que `Esc` feche a barra de busca e devolva o foco ao editor.

## Critério de aceite
- Ctrl+F abre a barra de busca sobre o editor.
- Digitar um termo destaca as ocorrências em amarelo.
- Botões/atalhos de "próximo"/"anterior" (se existirem no `find_bar.py`) navegam entre ocorrências.
- Substituir atual e Substituir tudo funcionam.
- Esc fecha a barra.

## Não fazer
- Não recriar a lógica de busca — ela já existe no editor (`find`, `replace_current`, `replace_all`); esta tarefa é só de conexão de UI.
