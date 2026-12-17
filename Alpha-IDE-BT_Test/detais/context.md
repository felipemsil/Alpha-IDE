# Hiper IDE — Orange Pi 4 Pro

Este projeto consiste no desenvolvimento de uma IDE de programação nativa para a **Orange Pi 4 Pro**. Originalmente concebido como um protótipo web, o projeto foi migrado para uma aplicação desktop robusta utilizando **Python** e **PyQt6**.

O objetivo principal é permitir o desenvolvimento de software (C e Python) e o controle de hardware (GPIO) diretamente na placa, facilitando a prototipagem de automação, robótica e IA.

---

## 🛠️ Especificações do Hardware (Orange Pi 4 Pro)

A Orange Pi 4 Pro é baseada no SoC **Rockchip RK3399** (ou Allwinner A733 dependendo da revisão/modelo específico visado), oferecendo alto desempenho para desenvolvimento local.

- **CPU:** Octa-core (Cortex-A76/A72 + Cortex-A55)
- **GPU:** Mali-T860 MP4 / Imagination BXM-4-64
- **NPU:** 3 TOPS (IA) - disponível em algumas variantes.
- **RAM:** 4GB/8GB/16GB LPDDR4/5
- **IO:** Barramento GPIO de 40 pinos (Compatível com padrão Raspberry Pi).

---

## 💻 Arquitetura do Software (Versão Python/PyQt6)

A IDE foi reconstruída com uma arquitetura modular para facilitar a manutenção e expansão.

### Estrutura de Diretórios Atualizada
- `main.py`: Ponto de entrada da aplicação.
- `AI/`: Diretório contendo diretrizes de desenvolvimento para IAs (CLAUDE.md, GEMINI.md).
- `core/`: Núcleo da aplicação.
    - `theme.py`: Definições de cores (estilo Dark/Orange), fontes e QSS global.
    - `files.py`: Gerenciamento de arquivos e metadados.
    - `icons.py`: Ícones customizados desenhados programaticamente via `QSvgRenderer`.
- `ui/`: Componentes da interface gráfica.
    - `main_window.py`: Orquestração principal e gerenciamento de estado.
    - `editor.py`: Editor de código com suporte a realce de sintaxe (Highlighters).
    - `sidebar.py`: Barra lateral com lista de arquivos recentes e monitor de GPIO.
    - `toolbar.py`: Barra de ferramentas com ações principais (Novo, Salvar, Compilar, etc.).
    - `tabbar.py`: Sistema de abas para múltiplos arquivos.
    - `bottom_panel.py`: Terminal integrado, logs de erro e saída serial.
    - `statusbar.py`: Informações de cursor, linguagem e status de conexão.
    - `menubar.py`: Menus clássicos de aplicação.
- `detais/`: Documentação, mapas de pinos e histórico do projeto.
- `programas/`: Scripts e projetos Python/C do usuário.

---

## 🚀 Funcionalidades Atuais

1.  **Editor Multi-abas:** Suporte para edição simultânea de múltiplos arquivos.
2.  **Realce de Sintaxe:** Implementado para linguagens **C** e **Python**.
3.  **Compilação Integrada:**
    - **C:** Utiliza `gcc` com suporte à biblioteca `wiringOP`.
    - **Python:** Verificação de sintaxe via `py_compile`.
4.  **Sistema de Arquivos:** Gerenciamento de arquivos no diretório `~/orangepi_gpio_project/` com autosave configurável (padrão 10 min).
5.  **Monitor de GPIO (Visual):** Visualização dos pinos na sidebar com indicação de estado (IN/OUT/OFF).
6.  **Terminal de Logs:** Feedback em tempo real sobre compilação e comandos do sistema.
7.  **Ícones Customizados:** Interface visual polida com ícones desenhados via código para garantir nitidez.

---

## 🔌 Controle de IOs e Pinagem

O projeto utiliza a biblioteca **wiringOP** para interação com o hardware.

### Mapa de Pinos Principal (GPIO 40-pin)
| Pino Físico | Nome IDE | Função Sugerida |
| :---: | :--- | :--- |
| **7** | DO_0 | Saída Digital (PWM) |
| **11** | DO_1 | Saída Digital |
| **16** | DI_0 | Entrada Digital |
| **3, 5** | I2C | SDA / SCL |
| **8, 10** | UART | TX / RX |

---

## 🗺️ Roadmap de Desenvolvimento

- [ ] **Monitor Serial Real:** Integração com `pyserial` para depuração de hardware via terminal.
- [ ] **Upload via SSH:** Automação do envio de binários para outras placas via `paramiko`.
- [ ] **Mapa GPIO Interativo:** Janela dedicada com representação visual completa do header de 40 pinos.
- [ ] **Configurações Persistentes:** Interface para configurar host SSH, baud rate e temas.
- [ ] **Auto-formatação de Código:** Integração com `clang-format` (C) e `black` (Python).
