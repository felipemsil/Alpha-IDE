# Otimizações Sugeridas - IDE Wolf Pi 0

Este documento lista melhorias técnicas identificadas para aumentar a performance, estabilidade e usabilidade da IDE.

---

## 1. Execução de Compilação em Segundo Plano (Non-blocking UI)

### Problema a ser melhorado
Atualmente, ao clicar em "Verificar" (Compilar), a interface da IDE trava completamente até que o comando `gcc` ou `python3 -m py_compile` termine. Se a compilação demorar ou houver um erro de rede/disco, o usuário não consegue interagir com o editor.

### Explicação do problema
A função `subprocess.run` em `ui/main_window.py` é executada na Thread Principal (Main Thread) do Qt. Como o Qt processa eventos de interface (cliques, desenho, digitação) nesta mesma thread, qualquer operação bloqueante interrompe a fluidez da aplicação.

### Prompt para realizar essa edição
> "Refatore os métodos `_verify_c` e `_verify_python` em `ui/main_window.py` para utilizar `QThread` ou `QProcess`. O objetivo é que a compilação ocorra em background, permitindo que o usuário continue editando enquanto o terminal exibe o progresso. Certifique-se de desabilitar o botão de verificar apenas enquanto o processo estiver rodando e reativá-lo ao final usando sinais."

---

## 2. Otimização do Realce de Sintaxe (Regex Compilation)

### Problema a ser melhorado
O realce de sintaxe em `ui/editor.py` recria as regras de expressões regulares toda vez que o documento é alterado ou um novo highlighter é instanciado.

### Explicação do problema
No `CHighlighter` e `PythonHighlighter`, a lista `RULES` é montada dentro do `__init__` ou `_build_rules`. Em documentos grandes, o custo de re-processar essas regexes pode causar pequenos atrasos (lags) durante a digitação rápida.

### Prompt para realizar essa edição
> "Em `ui/editor.py`, mova as definições de regras de realce (Regex patterns e QTextCharFormat) para variáveis de classe ou um cache global estático em `CHighlighter` e `PythonHighlighter`. Compile as regexes usando `re.compile()` fora do loop de inicialização para que sejam reutilizadas em todas as instâncias do editor, melhorando a performance de digitação."

---

## 3. Gerenciamento Eficiente da Sidebar (Widget Recycling)

### Problema a ser melhorado
O método `set_files` em `ui/sidebar.py` destrói todos os widgets da lista de recentes e os reconstrói do zero toda vez que um arquivo é aberto ou focado.

### Explicação do problema
A destruição e recriação constante de widgets (`FileItem`) é custosa para o gerenciador de memória do Qt. Se o usuário alterna rapidamente entre arquivos, isso pode causar cintilação (flicker) na sidebar e consumo desnecessário de CPU.

### Prompt para realizar essa edição
> "Otimize o método `set_files` em `ui/sidebar.py` para implementar um sistema de atualização parcial. Em vez de limpar tudo com `item.setParent(None)`, o código deve comparar a lista atual de arquivos com a nova, apenas adicionando, removendo ou atualizando o estado 'active' dos widgets necessários. Isso evitará cintilação na barra lateral ao trocar de abas."

---

## 4. Implementação de Buffer para Logs do Terminal

### Problema a ser melhorado
Cada chamada ao método `log` em `ui/bottom_panel.py` move o cursor para o final e insere texto imediatamente, o que pode ser ineficiente durante saídas de compilação muito volumosas.

### Explicação do problema
Atualizações frequentes no `QTextEdit` disparam eventos de re-renderização pesados. Se um comando gerar centenas de linhas de erro rapidamente, a IDE pode ficar lenta tentando desenhar cada linha individualmente.

### Prompt para realizar essa edição
> "Melhore o sistema de log em `ui/bottom_panel.py` adicionando um pequeno delay (batching) ou limitando o número de linhas mantidas no terminal (ex: máximo 1000 linhas). Se muitas mensagens chegarem em milissegundos, agrupe-as antes de inserir no `QTextEdit` para reduzir o overhead de renderização da interface."
