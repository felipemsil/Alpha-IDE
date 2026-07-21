# Tarefa 7 — Criar `_open_file_by_path()` e Conectar Erros Clicáveis

## Contexto
`TerminalOutput` já emite `error_line_clicked = pyqtSignal(str, int)` e a lógica de
detecção de clique já existe, mas `main_window.py` não conecta esse sinal, e o
método necessário para abrir um arquivo por caminho absoluto (`_open_file_by_path`)
não existe — hoje só existe `_open_file(name)`, que recebe apenas o nome, não o
caminho completo.

## Arquivos envolvidos
- `main_window.py`

## Passos
1. Implementar `_open_file_by_path(self, path: str)` em `main_window.py`,
   reaproveitando ao máximo a lógica já usada por `_open_file(name)` (leitura do
   arquivo, criação/ativação de aba, registro em `FileEntry`, etc.), mas recebendo
   o caminho absoluto diretamente em vez de resolver a partir de um nome.
2. Conectar o sinal de clique em erro:
   ```python
   self._bottom._errors.error_line_clicked.connect(
       lambda fname, line: (self._open_file_by_path(fname), self._editor.go_to_line(line))
   )
   ```
3. Se a Tarefa 6 (Sketchbook) já tiver sido feita e deixado um TODO, voltar lá e
   substituir pela chamada real a `_open_file_by_path`.

## Critério de aceite
- Rodar um script com erro de sintaxe Python (ou erro C via gcc) e ver o erro na aba Erros.
- Clicar no erro abre o arquivo correto (se não estiver já aberto) e posiciona o cursor na linha certa.
- Sketchbook (se a Tarefa 6 já estiver feita) também passa a abrir arquivos corretamente via este método.

## Não fazer
- Não duplicar toda a lógica de `_open_file` — extrair/reaproveitar o que for comum entre os dois métodos, evitando código repetido.
