# Tarefa 2 — Conectar Board Manager ao Menu

## Contexto
`ui/board_manager.py` já implementa `BoardManagerDialog`, totalmente funcional
(verificação/instalação de plataformas como OPi.GPIO, MicroPython, ESP32 tools,
Arduino CLI, black, pyflakes). Ele só não está acessível pela interface: falta o
método de comando em `main_window.py` e a conexão da action do menu.

## Arquivos envolvidos
- `ui/menubar.py`
- `main_window.py`

## Passos
1. Em `ui/menubar.py`, confirme (ou adicione) uma action clara para "Gerenciador de Placas..."
   dentro do menu Ferramentas, registrada em `mb._actions["board_manager"]`
   (não reaproveitar a action de bibliotecas — são coisas diferentes).
2. Em `main_window.py`, importar:
   ```python
   from ui.board_manager import BoardManagerDialog
   ```
3. Adicionar o método:
   ```python
   def _cmd_board_manager(self):
       dlg = BoardManagerDialog(self)
       dlg.board_installed.connect(
           lambda bid: self._bottom.log(f"Plataforma instalada: {bid}", "ok")
       )
       dlg.exec()
   ```
4. Em `_connect_signals()`, conectar a action do menu ao novo método:
   ```python
   self._menubar._actions["board_manager"].triggered.connect(self._cmd_board_manager)
   ```
   (ajustar nome do dict/atributo conforme o padrão já usado no arquivo para as outras actions)

## Critério de aceite
- Menu Ferramentas mostra "Gerenciador de Placas..." (ou nome equivalente já usado no projeto).
- Clicar nele abre o `BoardManagerDialog` sem erros.
- Instalar/desinstalar uma plataforma de teste gera log na aba Terminal.

## Não fazer
- Não mexer em `core/board_detector.py`.
- Não alterar a lista de plataformas dentro do `BoardManagerDialog`.
