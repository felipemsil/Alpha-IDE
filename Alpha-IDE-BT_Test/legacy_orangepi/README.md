# Código Orange Pi (pausado)

Este código foi movido para fora do build Windows atual em 2026-08-18.
Não é importado por nenhum módulo ativo da IDE nesta versão.

## Conteúdo

| Arquivo | Origem | Descrição |
|---|---|---|
| `gpio_map_window.py` | `ui/gpio_map_window.py` | Diagrama visual de pinos GPIO do Orange Pi 4 Pro |
| `gpio_monitor_panel.py` | `ui/gpio_monitor_panel.py` | Monitor em tempo real de pinos via OPi.GPIO |
| `gpio_reader.py` | `core/gpio_reader.py` | Leitura de pinos via `gpio readall` (wiringOP) |
| `opi_env.py` | `core/gpio_env.py` (parte) | Templates OPi.GPIO + função check_dependencies() |

## Para reativar

1. Mover os arquivos de volta para `core/` e `ui/`
2. Em `core/gpio_env.py`, mesclar o conteúdo de `opi_env.py` de volta ao TEMPLATES dict
3. Restaurar as referências removidas em `ui/main_window.py` e `ui/menubar.py`
   (ver histórico do git, tag `pre-remocao-orange-pi`)
4. Restaurar a entrada `orangepi4pro` em `ui/statusbar.py` BOARDS
5. Restaurar a entrada Orange Pi em `ui/board_manager.py` PLATFORMS
6. Reconectar os itens de menu/toolbar correspondentes
