# Tarefa 1 — Iniciar Git

## Objetivo
Ter versionamento antes de começar a alterar código, para que cada tarefa seguinte
possa ser um commit separado e reversível.

## Passos
1. Abrir terminal em `C:\Users\Felipe Messerschmidt\Projetos atuais\Wolf pi 0\Softwares\Ide\`
2. Rodar `git init`
3. Criar um `.gitignore` básico para projeto Python/PyQt, incluindo pelo menos:
   ```
   __pycache__/
   *.pyc
   .venv/
   venv/
   *.spec
   build/
   dist/
   .claude/settings.local.json
   ```
4. Rodar `git add -A`
5. Rodar `git commit -m "chore: estado inicial do projeto antes da integracao dos widgets Windows"`

## Critério de aceite
- `git log` mostra 1 commit.
- `git status` mostra working tree limpo.

## Não fazer
- Não criar repositório remoto.
- Não excluir nenhum arquivo existente, mesmo os relacionados a Orange Pi — apenas versionar tudo como está.
