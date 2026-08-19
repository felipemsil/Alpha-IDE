# Tarefa 17 — Remover/Isolar a Parte Orange Pi da Build Windows Atual

## Objetivo
A versão que está sendo produzida agora é focada 100% em Windows. A parte
Orange Pi (MCU físico específico) deve deixar de fazer parte dessa build — mas
sem perder o código, para permitir reintegração futura quando essa frente for
retomada.

## Antes de começar
Fazer um commit garantindo que o estado atual (com Orange Pi ainda presente)
está salvo:
```bash
git add -A
git commit -m "chore: checkpoint antes de isolar codigo Orange Pi"
git tag pre-remocao-orange-pi
```

## Passo 1 — Mapear tudo que é Orange-Pi-específico
Arquivos já identificados como Orange-Pi-específicos (confirmar se a lista está completa,
buscando por `OPi.GPIO`, `orange`, `opi` no projeto inteiro):
- `core/gpio_env.py` → classe `ScriptRunner`
- `core/gpio_reader.py`
- `ui/gpio_map_window.py`
- `ui/gpio_monitor_panel.py`
- Templates que fazem `import OPi.GPIO as GPIO`
- `_cmd_upload()` (SSH para Orange Pi) em `main_window.py`
- Qualquer entrada de menu/toolbar que abra os itens acima
- Qualquer opção de placa "Orange Pi" dentro do Board Manager (`ui/board_manager.py` → `PLATFORMS`)

## Passo 2 — Mover para uma pasta isolada (não apagar)
Criar uma pasta na raiz do projeto, fora do caminho normal de import:
```
legacy_orangepi/
```
Mover para lá:
- `core/gpio_env.py` (ou só a classe `ScriptRunner`, se o arquivo tiver outras
  coisas usadas pela versão Windows — nesse caso, separar em dois arquivos)
- `core/gpio_reader.py`
- `ui/gpio_map_window.py`
- `ui/gpio_monitor_panel.py`
- Templates específicos de Orange Pi (mover a subpasta de templates correspondente, se existir separada)

Adicionar um `legacy_orangepi/README.md` explicando:
```markdown
# Código Orange Pi (pausado)

Este código foi movido para fora do build Windows atual em [DATA].
Não é importado por nenhum módulo ativo da IDE nesta versão.
Para reativar: mover os arquivos de volta para core/ e ui/, restaurar as
referências removidas em main_window.py e ui/menubar.py (ver histórico do git,
tag `pre-remocao-orange-pi`), e reconectar os itens de menu/toolbar correspondentes.
```

## Passo 3 — Remover as referências ativas
Em `main_window.py`, `ui/menubar.py`, `ui/toolbar.py` (ou onde existirem):
- Remover (não só comentar) imports dos módulos movidos.
- Remover métodos que dependiam exclusivamente deles (ex: `_cmd_upload()` se for
  100% Orange-Pi-específico; se tiver lógica genérica reaproveitável para outras
  placas via serial, avaliar se vale manter uma versão simplificada — se tiver
  dúvida, **não decidir sozinho: deixar comentado com TODO e reportar** em vez
  de apagar lógica que pode ser útil para outras placas).
- Remover itens de menu/toolbar que abriam esses recursos.
- Em `ui/board_manager.py`, remover a entrada Orange Pi de `PLATFORMS` (ou
  marcar como `enabled=False` se o dialog já suportar esse conceito — senão, remover).

## Passo 4 — Confirmar que a IDE roda sem a pasta `legacy_orangepi/`
Teste real: renomear temporariamente `legacy_orangepi/` para `legacy_orangepi_TESTE/`
e rodar `python main.py`. A IDE deve abrir normalmente, sem `ImportError` nem
`ModuleNotFoundError`. Depois, renomear de volta.

## Critério de aceite
- Nenhum import ativo (`core/*.py`, `ui/*.py` usados pela build atual) referencia
  `OPi.GPIO` ou os módulos movidos.
- A IDE roda normalmente com a pasta `legacy_orangepi/` temporariamente ausente.
- Nenhum menu, botão ou wizard oferece mais "Orange Pi" como opção.
- O código antigo continua existindo em `legacy_orangepi/`, versionado no git,
  recuperável a qualquer momento.

## Não fazer
- Não deletar permanentemente nenhum arquivo — sempre mover, nunca `rm` sem mover antes.
- Não remover o histórico do git.
- Se algo estiver ambíguo (compartilhado entre Windows e Orange Pi), **parar e
  reportar** em vez de decidir sozinho.
