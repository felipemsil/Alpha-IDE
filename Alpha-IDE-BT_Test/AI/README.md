# Assistente local da Alpha IDE

A IDE usa o modelo **qwen2.5-coder:7b** já instalado no Ollama, no endereço
`http://127.0.0.1:11434`. Não há dependência Python adicional, chave de API ou
download automático de modelo. Abra o Ollama antes de usar a IA.

## Como usar

- Botão de balão com código na toolbar, ou **Ctrl+Alt+A**: abre/fecha o chat à direita.
- **Enter** envia; **Shift+Enter** cria uma linha. **Parar** cancela a requisição.
- Selecione código no editor antes de perguntar para incluí-lo no contexto.
- Cada resposta completa com blocos de código permite escolher um bloco,
  copiar ou **inserir no cursor**. Inserção não substitui a seleção nem salva;
  **Ctrl+Z** desfaz. Se arquivo/placa mudou, volte ao contexto original ou copie.
- **Ctrl+Espaço**: lista APIs das bibliotecas da placa, palavras locais e snippets.
  A lista também aparece ao digitar duas letras. Setas navegam; Tab/Enter aceita.
- **Sugestões de IA ao digitar**: após 1,4 s sem digitar, solicita uma continuação
  quando o cursor está no fim da linha e a lista de APIs está fechada.
  Texto cinza mostra uma prévia; **Tab** insere o trecho inteiro e **Esc** descarta.
  **Alt+\\** solicita uma sugestão manual, mesmo com o modo automático desligado.
- A preferência de sugestões automáticas é salva em `QSettings`, chave
  `ai/inline_enabled`. Chat tem prioridade e pausa as sugestões automáticas.

A primeira resposta pode demorar enquanto o modelo carrega. A lista de APIs é
imediata e funciona sem Ollama. As sugestões de IA dependem da velocidade do
computador; não são uma implementação completa do IntelliSense/LSP do VS Code.

## Como o modelo conhece os MCUs

Esta implementação fornece **contexto local a cada pedido**, sem alterar os
pesos do Qwen ou alegar um fine-tuning. Isso permite acompanhar bibliotecas
modificadas sem retreinar nem criar outro modelo.

1. `SYSTEM_PROMPT.md` define as orientações do assistente.
2. `core/ai_context.py` contém perfis PIC18F4550, Pico/Pico 2, ESP32/S3/C3 e UNO R4 WiFi.
3. Headers C/C++ e assinaturas Python são lidos em `bibliotecas/<plataforma>/`.
   A seleção considera placa, linguagem, includes e termos do pedido.
4. Trechos da documentação local relevante entram quando há espaço.
5. Arquivo ativo (incluindo mudanças não salvas), seleção e metadados do projeto
   acompanham o pedido. O tamanho é limitado para caber no contexto do modelo;
   projetos grandes não são enviados integralmente.

PIC: XC8, proteção do bootloader e APIs OLED/ESP AT/MCP4725. Arduino: APIs
Arduino e OledLobo; UNO R4 usa WiFiS3. MicroPython: machine/time e oled_lobo.
A placa alvo segue a resolução usada pela IDE na compilação. Verifique a placa
antes de gerar código. Trocar arquivo/placa/linguagem inicia uma conversa nova
no próximo envio; sugestões pendentes são invalidadas imediatamente ao editar.

Bibliotecas locais novas são indexadas ao trocar o contexto ou clicar em ↻.
Bibliotecas externas instaladas somente no Arduino CLI ou no dispositivo não
são enumeradas pela IA. Para elas, forneça as assinaturas relevantes no pedido.

## Implementação e verificação

- `core/ai_service.py`: QtNetwork assíncrono, NDJSON, timeout, cancelamento.
- `ui/ai_panel.py`: chat, prévia dos blocos e ações explícitas.
- `ui/ai_controller.py`: contexto, histórico em memória e descarte de respostas antigas.
- `ui/editor.py` e `ui/autocomplete.py`: lista de APIs e sugestões em cinza.

O chat usa `/api/chat`. Autocomplete usa `/api/generate` com o formato FIM do
Qwen (`fim_prefix`, `fim_suffix`, `fim_middle`) e `raw=true`, inclusive no fim do
arquivo. Referências: [API chat](https://docs.ollama.com/api/chat) e
[API generate](https://docs.ollama.com/api/generate).

As requisições vão somente ao Ollama local. O histórico fica em memória e é
descartado ao fechar a IDE. Código retornado é texto: não executa comandos,
instala ferramentas, compila nem grava placas automaticamente.

Testes isolados, sem modelo, instalações ou hardware:

```powershell
python -B -m unittest discover -s tests -v
```

Os outros arquivos desta pasta registram propostas históricas da IDE antiga;
este README descreve a integração atual.
