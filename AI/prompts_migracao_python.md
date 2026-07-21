# Guia de Migração: Web para Python Nativo (PyQt6)

Este documento contém prompts e estratégias para converter a IDE baseada em HTML em uma aplicação desktop Python de alta performance.

## Estratégia de Tecnologia
- **Linguagem:** Python 3.10+
- **GUI:** PyQt6 (ou PySide6) - Proporciona o melhor controle sobre a interface e suporte a estilos similares ao CSS (QSS).
- **Hardware:** `wiringOP` (via subprocess ou wrapper C).
- **Editor:** `QPlainTextEdit` com um `QSyntaxHighlighter` customizado.

---

## Prompts para IA (Sugeridos para execução em etapas)

### Passo 1: Estrutura Principal e Layout
> "Crie a estrutura base de uma aplicação desktop em Python usando PyQt6 que replique o layout da IDE Wolf Pi 0. A interface deve conter: 1. Uma barra de menus superior. 2. Uma barra de ferramentas com ícones (use QToolBar). 3. Uma área central dividida por um QSplitter horizontal, com uma Sidebar à esquerda (QListWidget para arquivos e uma área para visualização de GPIO) e um QTabWidget para o editor de código. 4. Um painel inferior (QTabWidget) para o Terminal. Aplique um tema escuro usando QSS que imite as cores: fundo #1a1a1a, acentos #e8720c."

### Passo 2: Editor de Código com Syntax Highlighting
> "Implemente uma classe `CodeEditor` herdando de `QPlainTextEdit` em PyQt6. Adicione suporte a numeração de linhas na lateral esquerda. Crie uma classe `PythonHighlighter` (ou C) que herde de `QSyntaxHighlighter` para aplicar cores específicas para palavras-chave (laranja #c586c0), strings (#ce9178), comentários (#6a9955) e números (#b5cea8), baseando-se no estilo do VS Code."

### Passo 3: Gerenciamento de Arquivos e Abas
> "Adicione lógica para que, ao clicar em um arquivo na Sidebar (QListWidget), ele seja aberto em uma nova aba no QTabWidget central. Se o arquivo já estiver aberto, mude para a aba correspondente. Implemente funções para 'Salvar' (escrever o conteúdo no disco) e 'Salvar Tudo'."

### Passo 4: Integração com Hardware (GPIO)
> "Crie um widget customizado para a Sidebar que mostre uma lista de pinos GPIO. Cada item deve ter um círculo colorido indicando o estado. Implemente uma função em Python que use `subprocess.run` para executar o comando `gpio readall` da biblioteca wiringOP e atualize os estados dos círculos na interface periodicamente usando um QTimer."

### Passo 5: Terminal de Compilação Real
> "Implemente a funcionalidade do botão 'Executar'. Quando clicado, ele deve salvar o arquivo atual e disparar um processo em background (usando QProcess) para executar `gcc {arquivo} -o app -lwiringPi`. Capture a saída (stdout/stderr) em tempo real e exiba no widget de Terminal da aplicação."
