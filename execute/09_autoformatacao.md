# Tarefa 9 — Conectar a Autoformatação (Ctrl+T)

## Contexto
`core/formatter.py` já implementa a autoformatação via `black`, mas `mb["format"]`
não tem handler definido em `main_window.py`.

## Arquivos envolvidos
- `main_window.py`

## Passos
1. Importar o formatter:
   ```python
   from core.formatter import format_code  # ajustar nome real da função exportada
   ```
2. Adicionar o método:
   ```python
   def _cmd_format(self):
       if self._editor.current_language() != "python":
           self._bottom.log("Autoformatação disponível apenas para Python.", "muted")
           return
       code = self._editor.toPlainText()
       try:
           formatted = format_code(code)
           self._editor.setPlainText(formatted)
           self._bottom.log("Código formatado com sucesso.", "ok")
       except Exception as e:
           self._bottom.log(f"Erro ao formatar: {e}", "error")
   ```
   Ajustar nomes reais de métodos/funções conforme o que já existe no projeto.
3. Em `_connect_signals()`, conectar:
   ```python
   self._menubar._actions["format"].triggered.connect(self._cmd_format)
   ```
4. Confirmar atalho Ctrl+T mapeado para essa action no `menubar.py`.

## Critério de aceite
- Ctrl+T em um arquivo Python reformata o código usando `black`, preservando o conteúdo (só formatação muda).
- Em arquivo C (ou linguagem não suportada), a ação avisa que não é suportada, sem travar.
- Erros de formatação (ex: código com erro de sintaxe) aparecem no terminal sem quebrar a IDE.

## Não fazer
- Não tentar estender a autoformatação para C nesta tarefa.
- Não alterar a lógica interna de `core/formatter.py`.
