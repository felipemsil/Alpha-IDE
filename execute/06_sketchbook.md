# Tarefa 6 — Integrar o Sketchbook à Sidebar

## Contexto
`ui/sketchbook_panel.py` implementa `SketchbookPanel` (lista `.py`/`.c` em
`~/programas`, com filtro em tempo real e menu de contexto Abrir/Duplicar/Excluir),
mas não está conectado à sidebar nem ao `main_window.py`.

## Arquivos envolvidos
- `ui/sidebar.py`
- `main_window.py`

## Passos
1. Decidir a forma de exposição na sidebar. Recomendado: um botão/toggle na sidebar
   que alterna entre a visão atual ("Recentes") e a visão "Sketchbook" — sem remover
   a seção "Recentes" já existente.
2. Em `ui/sidebar.py`, adicionar o `SketchbookPanel` como uma view alternável (ex:
   `QStackedWidget` com duas páginas: Recentes e Sketchbook), reaproveitando o
   layout já existente.
3. Em `main_window.py`, conectar o sinal `project_open` do `SketchbookPanel` à
   abertura de arquivo já existente:
   ```python
   self._sidebar._sketchbook.project_open.connect(self._open_file_by_path)
   ```
   > Nota: `_open_file_by_path()` ainda não existe — será criado na Tarefa 7.
   > Se esta tarefa (6) for executada antes da 7, deixe essa conexão comentada
   > com um `# TODO: conectar após Tarefa 7 (_open_file_by_path)` e implemente-a
   > de fato quando a Tarefa 7 estiver pronta.

## Critério de aceite
- É possível alternar entre "Recentes" e "Sketchbook" na sidebar.
- O Sketchbook lista corretamente os arquivos `.py`/`.c` de `~/programas`.
- Filtro em tempo real funciona.
- Menu de contexto (Abrir, Duplicar, Excluir) funciona.
- Duplo clique em um item do Sketchbook abre o arquivo no editor (mesmo que via TODO temporário, se a Tarefa 7 ainda não tiver sido feita).

## Não fazer
- Não remover a seção "Recentes" existente.
- Não alterar a lógica de listagem/filtro dentro de `SketchbookPanel`.
