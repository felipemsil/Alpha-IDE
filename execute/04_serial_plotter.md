# Tarefa 4 — Instanciar o Serial Plotter no Painel Inferior

## Contexto
`ui/serial_plotter.py` implementa `SerialPlotter` (renderização via QPainter puro),
mas nunca é instanciado nem adicionado como aba no `BottomPanel`. O método
`log_serial()` já tenta usar o plotter se ele existir:

```python
def log_serial(self, message: str):
    self._serial.log(message, "info")
    plotter_idx = self._extra_tab_names.get("Plotter")
    if plotter_idx is not None:   # nunca é adicionado!
        ...
```

## Arquivos envolvidos
- `ui/bottom_panel.py`

## Passos
1. No `BottomPanel.__init__()`, após a criação da aba Shell, adicionar:
   ```python
   from ui.serial_plotter import SerialPlotter

   self._plotter = SerialPlotter()
   self._add_panel_tab("Plotter", self._plotter)
   ```
   (usar o mesmo mecanismo `_add_panel_tab` / `_extra_tab_names` já usado pelas outras abas)
2. Confirmar que `log_serial()` consegue localizar `plotter_idx` corretamente após essa mudança e realmente envia os dados recebidos para o `SerialPlotter`.
3. Testar manualmente enviando ao terminal serial simulado valores nos formatos:
   `valor`, `v1,v2`, `nome:valor`, `n1:v1,n2:v2` — todos devem plotar corretamente.

## Critério de aceite
- A aba "Plotter" aparece no painel inferior, ao lado de Terminal/Erros/Serial/Shell.
- Dados recebidos via `log_serial()` aparecem graficamente no plotter em tempo real.

## Não fazer
- Não alterar a lógica de parsing dentro de `SerialPlotter` — apenas conectar/instanciar.
- Não conectar isso a nenhuma fonte de dados real de Orange Pi/GPIO físico — o teste deve ser feito com dados simulados/mock no painel de Serial.
