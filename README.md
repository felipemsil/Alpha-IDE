# 🚀 Hiper IDE — Manual do Usuário

Bem-vindo à **Hiper IDE**, a ferramenta de desenvolvimento nativa para a **Orange Pi 4 Pro**. Este guia fornece uma visão geral das funcionalidades e instruções para tirar o máximo proveito da sua IDE.

---

## 🚀 Início Rápido

A Hiper IDE foi projetada para ser leve e eficiente, permitindo que você programe GPIOs, gerencie arquivos e monitore o hardware em um único lugar.

### Fluxo de Trabalho
1. **Criar/Abrir:** Use a Toolbar ou `Ctrl+N`/`Ctrl+O` para iniciar um script.
2. **Programar:** O editor possui realce de sintaxe para **Python** e **C**.
3. **Validar:** Use o botão **Verificar** (`Ctrl+R`) para checar erros de sintaxe ou compilar código C.
4. **Executar:** O terminal integrado mostra a saída dos seus comandos.

---

## 🎨 Interface da IDE

A interface é dividida em quatro áreas principais:

1. **Barra Lateral (Sidebar):**
   - **Arquivos Recentes:** Acesso rápido aos scripts trabalhados ultimamente.
   - **Monitor de GPIO:** Visualização em tempo real do estado dos pinos (IN/OUT).

2. **Editor de Código:**
   - Suporte a múltiplas abas.
   - Salvamento manual com `Ctrl+S` ou `Ctrl+Shift+S` (todos os arquivos).
   - Indicador de alterações não salvas (ponto na aba).

3. **Painel Inferior (Bottom Panel):**
   - **Terminal:** Saída de comandos e logs do sistema.
   - **Erros:** Lista simplificada de falhas de compilação/sintaxe.
   - **Serial:** Monitor para comunicação com periféricos.

4. **Barra de Status:**
   - Exibe a posição do cursor (Linha/Coluna).
   - Identifica a linguagem ativa e o status de salvamento.

---

## ⌨️ Atalhos de Teclado

| Atalho | Ação |
| :--- | :--- |
| `Ctrl + N` | Novo Arquivo |
| `Ctrl + O` | Abrir Arquivo |
| `Ctrl + S` | Salvar Arquivo Atual |
| `Ctrl + Shift + S` | Salvar Todos os Arquivos |
| `Ctrl + W` | Fechar Aba Atual |
| `Ctrl + R` | Verificar Sintaxe / Compilar |
| `Ctrl + Shift + E` | Executar Remotamente (via SSH) |

---

## 🔌 Programação GPIO

A IDE é otimizada para a biblioteca `OrangePi.GPIO`.

### Exemplo Base (Python)
```python
import OrangePi.GPIO as GPIO
import time

# Usa numeração física dos pinos (BOARD)
GPIO.setmode(GPIO.BOARD)
GPIO.setwarnings(False)

pino = 7 # DO_0
GPIO.setup(pino, GPIO.OUT)

try:
    while True:
        GPIO.output(pino, GPIO.HIGH)
        time.sleep(0.5)
        GPIO.output(pino, GPIO.LOW)
        time.sleep(0.5)
finally:
    GPIO.cleanup()
```

### Mapa de Pinos Recomendado
| Nome IDE | Pino Físico | Função |
| :--- | :---: | :--- |
| **DO_0** | 7 | Saída Digital (PWM) |
| **DO_1** | 11 | Saída Digital |
| **DI_0** | 16 | Entrada Digital |
| **I2C** | 3, 5 | SDA / SCL |

---

## 🛠️ Compilação e Verificação

- **Python:** A IDE executa `python3 -m py_compile` para validar a sintaxe sem rodar o código.
- **C:** A IDE utiliza `gcc` com os flags `-lwiringPi -lpthread` automaticamente. Certifique-se de ter a biblioteca `wiringOP` instalada na placa.

---

## ❓ Ajuda e Suporte

- **Logs:** Se algo não funcionar, verifique as mensagens em vermelho no Painel Inferior.
- **Sugestões:** Utilize o menu `Ajuda` para reportar bugs ou sugerir melhorias.

---
*Hiper IDE — Potencializando sua Orange Pi 4 Pro.*
