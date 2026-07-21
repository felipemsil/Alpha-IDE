# Tarefa 3 — Conectar Library Manager ao Menu

## Contexto
`ui/library_manager.py` já implementa `LibraryManagerDialog`, funcional (17
bibliotecas curadas, busca, instalar/desinstalar via pip). O problema é que em
`ui/menubar.py` a action "Gerenciar Bibliotecas..." foi adicionada diretamente ao
menu sem entrar no dicionário `mb._actions`, então não há como conectá-la em
`main_window.py`.

## Arquivos envolvidos
- `ui/menubar.py`
- `main_window.py`

## Passos
1. Em `ui/menubar.py`, garantir que a action "Gerenciar Bibliotecas..." seja
   registrada em `mb._actions["lib_manager"]` (mesmo padrão usado pelas outras
   actions do menu).
2. Em `main_window.py`, importar:
   ```python
   from ui.library_manager import LibraryManagerDialog
   ```
3. Adicionar o método:
   ```python
   def _cmd_library_manager(self):
       dlg = LibraryManagerDialog(self)
       dlg.exec()
   ```
4. Em `_connect_signals()`, conectar:
   ```python
   self._menubar._actions["lib_manager"].triggered.connect(self._cmd_library_manager)
   ```

## Critério de aceite
- Menu Ferramentas → "Gerenciar Bibliotecas..." abre o `LibraryManagerDialog`.
- A busca e a instalação/desinstalação de uma biblioteca de teste funcionam.
- O item de menu não está mais confundido com o Board Manager (cada um abre seu próprio diálogo).

## Não fazer
- Não alterar a lista de bibliotecas curadas.
- Não remover a distinção entre Board Manager (Tarefa 2) e Library Manager (esta tarefa) — são diálogos diferentes.
