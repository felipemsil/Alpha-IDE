# Pedido de Contexto do Projeto

## Objetivo deste arquivo
Este documento deve ser lido pelo agente de IA que está atualmente com acesso ao
código-fonte, pastas e histórico do projeto. O objetivo é gerar **um único arquivo
`.md` de resposta** contendo tudo o que for necessário para outro assistente (Claude)
continuar o desenvolvimento a partir de agora, focando **somente na parte Windows**,
deixando de lado por enquanto qualquer código, integração ou dependência do **MCU
Orange Pi**.

Por favor, gere um arquivo `.md` de resposta (ex: `CONTEXTO_PROJETO.md`) respondendo,
com o máximo de detalhe possível, aos itens abaixo.

---

## 1. Visão geral do projeto
- Qual é o propósito do projeto como um todo (o que ele faz, para quem, por quê)?
- Existe um nome oficial do projeto?
- Existe alguma documentação, README ou arquivo de arquitetura já existente? Se sim,
  copie o conteúdo relevante aqui.

## 2. Estrutura atual de pastas e arquivos
- Liste a árvore de diretórios do projeto (ex: saída de `tree` ou `ls -R`).
- Indique quais pastas/arquivos pertencem à parte **Windows** e quais pertencem à
  parte **Orange Pi / MCU** (para sabermos o que ignorar por agora).

## 3. O que já funciona hoje (lado Windows)
- Quais funcionalidades já estão implementadas e testadas na parte Windows?
- Quais linguagens, frameworks e bibliotecas são usados nessa parte?
- Como o projeto é executado/iniciado hoje no Windows (comandos, scripts, .bat,
  serviço, etc.)?
- Existem dependências externas (Python, Node, .NET, drivers, serviços de terceiros)?
  Liste versões, se souber.

## 4. Comunicação com o Orange Pi (mesmo que vá ficar pausada)
- Como o Windows se comunica hoje com o Orange Pi / MCU (serial, rede, MQTT, HTTP,
  outro)?
- Isso deve ser completamente removido do escopo atual, ou apenas desativado/
  mantido como stub para reativar depois? (explique como está hoje)

## 5. Configurações e segredos
- Existem arquivos de configuração (.env, config.json, etc.)? Liste as chaves
  (sem expor valores sensíveis reais, apenas os nomes).
- Existem credenciais, tokens ou chaves de API envolvidas na parte Windows?

## 6. Estado atual / pendências conhecidas
- O que está funcionando de forma estável?
- O que está quebrado, incompleto ou é "gambiarra" temporária?
- Existe algum bug conhecido ou limitação importante?

## 7. Histórico recente relevante
- O que foi feito nas últimas sessões de trabalho neste projeto?
- Existe algum plano, TODO list, ou próximos passos já definidos?

## 8. Ambiente de desenvolvimento
- Sistema operacional exato usado no desenvolvimento (versão do Windows).
- Editor/IDE utilizado.
- Como o projeto é versionado (Git? Onde está o repositório?).

---

## Instrução final para o agente que está lendo isso

Depois de responder a todos os itens acima, salve tudo em um único arquivo Markdown
bem organizado (`CONTEXTO_PROJETO.md`) e disponibilize esse arquivo para o usuário
enviar de volta para o assistente Claude. Não é necessário resumir demais — mais
detalhe é melhor que menos, especialmente nas seções 2, 3 e 4.
