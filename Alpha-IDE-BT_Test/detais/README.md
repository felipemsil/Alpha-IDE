# Orange Pi 4 Pro — GPIO IDE (Wolf Pi 0)

Interface gráfica desktop em PyQt6 para desenvolvimento e controle de GPIO na Orange Pi 4 Pro.

## Estrutura do Projeto

```
Ide/
├── main.py               # Ponto de entrada da aplicação
├── AI/                   # Contexto e prompts para IA (CLAUDE.md, GEMINI.md)
├── core/                 # Lógica central e recursos
│   ├── files.py          # Gerenciamento de arquivos e realce de sintaxe
│   ├── icons.py          # Ícones SVG desenhados programaticamente
│   ├── theme.py          # Paleta de cores e estilos (QSS)
│   └── __init__.py
├── ui/                   # Componentes da interface de usuário (PyQt6)
│   ├── bottom_panel.py   # Terminal, logs de erro e saída serial
│   ├── editor.py         # Editor de código com suporte a Python/C
│   ├── main_window.py    # Janela principal e orquestração
│   ├── menubar.py        # Menus de topo
│   ├── sidebar.py        # Arquivos recentes e monitor de GPIO
│   ├── statusbar.py      # Barra de status (cursor, linguagem)
│   ├── tabbar.py         # Sistema de abas para múltiplos arquivos
│   ├── toolbar.py        # Barra de ferramentas lateral/superior
│   └── __init__.py
├── detais/               # Documentação e especificações (esta pasta)
├── programas/            # Scripts e exemplos criados pelo usuário
└── assets/               # Recursos estáticos (se aplicável)
```

## Instalação

```bash
pip install PyQt6
```

## Execução

```bash
python main.py
```

## Próximas Etapas

- Integração real com `pyserial` para monitoramento.
- Implementação de SSH para upload direto na placa.
- Mapa GPIO interativo completo.
- Suporte a mais bibliotecas de hardware (OrangePi.GPIO).
