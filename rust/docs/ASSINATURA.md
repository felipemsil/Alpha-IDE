# Assinatura do instalador (Windows)

Sem assinatura digital, o Windows mostra "Editor desconhecido" e o SmartScreen avisa antes de
instalar. O caminho gratuito para um projeto de código aberto é a **SignPath Foundation**
(<https://signpath.org>): ela emite o certificado no nome dela e a SignPath assina cada versão.

## O que já está pronto no repositório

A publicação automática (`.github/workflows/publicar-versao.yml`) já tem os passos de
assinatura. Eles só rodam quando a variável `SIGNPATH_ORGANIZATION_ID` existe no repositório;
até lá, as versões saem sem assinatura, como hoje.

Com a SignPath ligada, cada versão nova faz:

1. monta o `AlphaIDE-setup-x64.exe`, como hoje;
2. manda o instalador para a SignPath e espera até 1 hora pela aprovação manual da versão;
3. troca o instalador pelo assinado e publica nos Releases.

Só o instalador é assinado: é ele que vem da internet e passa pelo SmartScreen. O instalador já
tem nome do produto ("Alpha IDE"), versão e desinstalador, que a SignPath exige.

## O que fica com o dono do projeto

1. **Escolher uma licença de código aberto aprovada pela OSI** e pôr o arquivo `LICENSE` no
   repositório. A SignPath Foundation só aceita projetos com licença assim, e hoje o
   repositório não tem nenhuma. (O EletroSim usa a MIT.)
2. **Ligar a verificação em duas etapas** no GitHub (e depois na SignPath), para todos que
   mexem no projeto.
3. **Publicar a política de assinatura** no README e na página de versões. Modelo:

   > Política de assinatura de código: a assinatura gratuita é fornecida por
   > [SignPath.io](https://about.signpath.io), com certificado da
   > [SignPath Foundation](https://signpath.org).
   > Autores e revisores: [membros do repositório](https://github.com/felipemsil/Alpha-IDE/graphs/contributors).
   > Aprovador das versões: Felipe Messerschmidt.
   > Privacidade: a Alpha IDE só se conecta ao GitHub para procurar e baixar atualizações; o
   > assistente de IA roda no próprio computador (Ollama). Nenhum dado do usuário é enviado.
   > (Confira este texto antes de publicar.)

4. **Pedir a entrada na SignPath Foundation** pelo formulário em <https://signpath.org>,
   aceitando os termos dela. Ela confere se o projeto cumpre as regras; para programas (não
   bibliotecas) ela também pede uma reputação que dê para conferir, então pode recusar um
   projeto muito novo.
5. **Depois de aceito, configurar na SignPath:** ligar o sistema de build confiável
   "GitHub.com", instalar o app da SignPath no repositório Alpha-IDE, e criar o projeto, a
   política de assinatura (`release-signing`) e a configuração de artefato para um `.exe`.
6. **Gravar no GitHub** (Settings → Secrets and variables → Actions):
   - variáveis: `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`,
     `SIGNPATH_SIGNING_POLICY_SLUG`, `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG`;
   - segredo: `SIGNPATH_API_TOKEN` (token de um usuário com permissão de enviar pedidos).
7. **A cada versão**, aprovar o pedido de assinatura na SignPath em até 1 hora.

## Custo

A SignPath Foundation é gratuita para projetos aceitos. A alternativa paga mais conhecida é o
Artifact Signing (antigo Trusted Signing) da Microsoft, cobrado por mês; ele também pede
verificação de identidade, e não confirmamos o preço nem se aceita pessoa física no Brasil.
