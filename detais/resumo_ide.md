# Resumo do Projeto: Hiper IDE (Versão Desktop)

A **Hiper IDE** evoluiu de um protótipo web para uma aplicação desktop nativa robusta escrita em **Python 3** utilizando o framework **PyQt6**. Ela é otimizada para a **Orange Pi 4 Pro** e seu ecossistema de hardware.

## Funcionalidades Principais:
1.  **Editor de Código Nativo:** Editor multi-abas com realce de sintaxe para Python e C, utilizando componentes nativos do PyQt para melhor performance.
2.  **Monitor de GPIO Integrado:** Localizado na sidebar, permite visualizar o estado dos pinos da Orange Pi em tempo real, utilizando a biblioteca `OrangePi.GPIO`.
3.  **Interface Gráfica de Alta Definição:** Ícones SVG customizados e tema escuro consistente (Orange/Dark), garantindo clareza visual em qualquer resolução.
4.  **Terminal e Saída Serial:** Painel inferior expansível que oferece acesso ao terminal do sistema e monitoramento de logs de compilação/execução.
5.  **Gerenciamento de Scripts:** Sistema de arquivos integrado para organizar scripts de automação e robótica no diretório `programas/`.
6.  **Arquitetura Modular:** Código organizado em `core/` (lógica e recursos) e `ui/` (componentes de interface), facilitando a expansão de funcionalidades.

## Evolução Tecnológica:
-   **Anterior (Protótipo):** HTML5, CSS3, JavaScript.
-   **Atual (Produção):** Python 3.x, PyQt6, OrangePi.GPIO, WiringOP.
-   **Layout:** QSS (Qt Style Sheets) para manter a fidelidade visual ao design original web.
