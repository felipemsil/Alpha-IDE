# Implementação de IA para Geração de Código — Wolf Pi 0

> Proposta histórica. A integração atual usa Ollama local, Qwen 2.5 Coder,
> chat lateral e autocomplete. Consulte [README.md](README.md).

Este documento descreve as estratégias e o método de implementação para integrar funcionalidades de IA Generativa (LLMs) diretamente na IDE para auxiliar na criação de scripts Python e código C para a Orange Pi 4 Pro.

---

## 🤖 Objetivos da Integração
- **Geração Automática de Scripts:** Criar scripts GPIO completos a partir de descrições em linguagem natural.
- **Explicação de Código:** Analisar trechos selecionados para explicar o funcionamento técnico.
- **Correção de Erros (Fixer):** Sugerir correções automáticas para erros de compilação ou sintaxe capturados no terminal.
- **Conversão de Protótipo:** Converter lógica de protótipos web (JS) para Python/PyQt6 ou C/WiringOP.

---

## 🛠️ Método de Implementação Técnica

### 1. Provedores Sugeridos
Para manter a IDE leve e rápida, recomenda-se o uso de APIs externas:
- **OpenAI API (GPT-4o/mini):** Melhor custo-benefício para lógica de código.
- **Anthropic API (Claude 3.5 Sonnet):** Excelente para refatoração e arquitetura.
- **Google Gemini API:** Integração nativa e eficiente com o ecossistema atual.

### 2. Estrutura do Prompt de Sistema (System Prompt)
Para que a IA gere código compatível com o hardware, o prompt deve incluir o contexto:
```python
SYSTEM_PROMPT = """
Você é um especialista em Orange Pi 4 Pro e bibliotecas de hardware (OrangePi.GPIO, WiringOP).
Sua tarefa é gerar scripts funcionais para a IDE Wolf Pi 0.
Regras:
1. Use sempre 'import OrangePi.GPIO as GPIO' para scripts Python.
2. Siga o mapeamento físico da placa (Board Mode).
3. Prefira código limpo, comentado e com tratamento de exceções.
4. O estilo de codificação deve ser moderno e eficiente.
"""
```

### 3. Workflow na Interface (UI)
- **Atalho:** `Ctrl + K` abre uma pequena barra flutuante (Prompt Bar).
- **Entrada:** O usuário digita "Crie um script que pisca um LED no pino 7 quando um botão no pino 16 for pressionado".
- **Saída:** O código é gerado e inserido na aba ativa do editor ou em uma nova aba.

---

## 📋 Exemplo de Prompt para Geração de Código

### Caso: Controle de Atuador via Entrada Digital
**Entrada do Usuário:** "Faz um código em python pra ligar um relé no pino 11 se o sensor no pino 16 detectar movimento."

**Prompt Enviado para a API:**
```text
[CONTEXTO: Orange Pi 4 Pro, IDE Wolf Pi 0]
[REQUISITO: Python, OrangePi.GPIO]
[PEDIDO: Rele no pino 11, Sensor no pino 16]
[OBJETIVO: Se sensor == HIGH, rele == HIGH]
Gere o código completo.
```

---

## 🚀 Próximos Passos para o Desenvolvedor
1. Criar um módulo `core/ai_service.py` para lidar com requisições HTTP às APIs.
2. Implementar uma `Dialog` customizada em `ui/main_window.py` para capturar a intenção do usuário.
3. Adicionar uma aba "IA Assistente" no `bottom_panel.py` para exibir explicações e sugestões de correção.

---
*Nota: Este método visa transformar a Wolf Pi 0 em uma IDE inteligente, reduzindo a barreira de entrada para novos programadores de hardware.*
