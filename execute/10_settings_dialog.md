# Tarefa 10 — Conectar o Settings Dialog

## Contexto
`ui/settings_dialog.py` já existe (configurações como porta serial e diretório de
projetos), mas o botão de configurações na toolbar conecta apenas a um log:
```python
tb.settings.connect(lambda: self._bottom.log("Configurações — em implementação.", "info"))
```

## Arquivos envolvidos
- `main_window.py`

## Passos
1. Importar:
   ```python
   from ui.settings_dialog import SettingsDialog
   ```
2. Adicionar o método:
   ```python
   def _cmd_settings(self):
       dlg = SettingsDialog(self)
       if dlg.exec():
           self._bottom.log("Configurações atualizadas.", "ok")
           # se necessário, recarregar valores de QSettings usados em runtime
           # (ex: porta serial padrão, diretório de projetos)
   ```
3. Substituir a conexão atual do botão da toolbar:
   ```python
   tb.settings.connect(self._cmd_settings)
   ```
4. Verificar que os campos do diálogo (porta serial `serial/port`, diretório
   `project_dir`, etc.) leem e gravam corretamente via `QSettings("OrangePiGPIO", "IDE")`,
   consistente com o restante do projeto.

## Critério de aceite
- Botão de configurações na toolbar abre o `SettingsDialog`.
- Alterar a porta serial ou o diretório de projetos persiste entre reinícios da IDE (via QSettings).
- Nenhuma outra funcionalidade (detecção de placas, sessão, etc.) quebra após a mudança.

## Não fazer
- Não adicionar campos novos ao `SettingsDialog` nesta tarefa — apenas conectar o que já existe.
- Não alterar a chave de organização/aplicação do QSettings (`"OrangePiGPIO", "IDE"`).
