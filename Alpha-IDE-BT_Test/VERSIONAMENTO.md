# Versionamento da Alpha IDE

O repositório local já existe em `.git/`. Seu histórico anterior foi preservado.
Não há um remoto configurado: as versões estão neste computador.

Na IDE, **Git → Controle de versões** (**Ctrl+Alt+G**) mostra:

- **Alterações:** branch atual e arquivos novos, modificados ou excluídos.
- **Histórico:** os últimos 40 commits, com autor, data e identificador.
- **Diferenças:** mudanças de arquivos rastreados em relação ao último commit,
  incluindo alterações já adicionadas ao índice. Arquivos novos aparecem na
  primeira aba e só entram no diff depois de adicionados ao Git.

O botão **Outra pasta** permite consultar o repositório de um projeto de firmware.
A consulta lê o conteúdo salvo em disco e não faz commits nem altera arquivos.
Use **Salvar tudo** na IDE e **Atualizar** na janela Git para refletir as edições.

Para criar uma versão, no terminal da raiz da IDE:

```powershell
git status --short
git diff
git add -p
# Para arquivos novos, adicione explicitamente os caminhos que deseja incluir:
# git add caminho/do/arquivo.py
git diff --cached
git commit -m "Descreva a versão registrada"
git log --oneline -10
```

As alterações atuais ainda precisam ser selecionadas e registradas em commits.
O `.gitignore` exclui caches, logs, builds e arquivos gerados pelo XC8 em
`projetos/`. Código fonte e metadados continuam disponíveis para versionamento;
os HEX originais de bootloader fora dessa pasta não são ignorados.
