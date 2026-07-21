"""
core/snippets.py — Snippets de código e completions para o editor.
"""

# ── Snippets ──────────────────────────────────────────────────────────────────
SNIPPETS = {
    "thread": {
        "desc": "Thread GPIO não-bloqueante",
        "body": "import threading\\ndef gpio_worker():\\n    # código GPIO aqui\\n    $1\\n    GPIO.cleanup()\\nt = threading.Thread(target=gpio_worker, daemon=True)\\nt.start()\\n"
    },
    "deb": {
        "desc": "Debounce de botão por software",
        "body": "from time import time\\n_last_press = 0\\ndef on_button(channel):\\n    global _last_press\\n    now = time()\\n    if now - _last_press > 0.2:  # 200ms debounce\\n        _last_press = now\\n        $1\\n"
    },
    "try": {
        "desc": "try/except/finally GPIO padrão",
        "body": "try:\\n    $1\\nexcept KeyboardInterrupt:\\n    pass\\nexcept Exception as e:\\n    print(f\"Erro: {e}\")\\nfinally:\\n    GPIO.cleanup()\\n    print(\"Bye.\")\\n"
    },
    "tmr": {
        "desc": "Timer periódico com threading",
        "body": "import threading\\ndef task():\\n    $1\\n    threading.Timer($2, task).start()  # repete a cada $2 segundos\\nthreading.Timer($2, task).start()\\n"
    },
    "dac": {
        "desc": "Geração de PWM senoidal (simula DAC)",
        "body": "import math\\nFREQ = $1  # frequência da senoide em Hz\\nSTEPS = 100\\npwm = GPIO.PWM($2, 1000)\\npwm.start(50)\\nfor i in range(STEPS):\\n    duty = 50 + 50 * math.sin(2 * math.pi * i / STEPS)\\n    pwm.ChangeDutyCycle(duty)\\n    sleep(1 / (FREQ * STEPS))\\npwm.stop()\\n"
    },
    "hex": {
        "desc": "Imprimir valor em hex e binário",
        "body": "value = $1\\nprint(f\"Dec: {value:3d} | Hex: 0x{value:02X} | Bin: {value:08b}\")\\n"
    },
    "avg": {
        "desc": "Média de leituras analógicas",
        "body": "import statistics\\nSAMPLES = $1  # número de amostras\\nreadings = [GPIO.input($2) for _ in range(SAMPLES)]\\navg = statistics.mean(readings)\\nprint(f\"Média de {SAMPLES} leituras: {avg:.3f}\")\\n"
    },
    "log": {
        "desc": "Logger com arquivo de saída",
        "body": "import logging\\nlogging.basicConfig(\\n    filename=\"gpio.log\",\\n    level=logging.DEBUG,\\n    format=\"%(asctime)s %(levelname)s %(message)s\",\\n)\\nlogger = logging.getLogger(\"gpio\")\\nlogger.info(\"$1\")\\n"
    }
}

# ── Completions GPIO ──────────────────────────────────────────────────────────
GPIO_COMPLETIONS = [
    ("GPIO.setmode(GPIO.BOARD)",         "Usa numeração física dos pinos"),
    ("GPIO.setmode(GPIO.BCM)",           "Usa numeração BCM do SoC"),
    ("GPIO.setup(pin, GPIO.OUT)",        "Configura pino como saída"),
    ("GPIO.setup(pin, GPIO.IN)",         "Configura pino como entrada"),
    ("GPIO.output(pin, GPIO.HIGH)",      "Nível lógico ALTO (3.3V)"),
    ("GPIO.output(pin, GPIO.LOW)",       "Nível lógico BAIXO (0V)"),
    ("GPIO.input(pin)",                  "Lê valor do pino (0 ou 1)"),
    ("GPIO.cleanup()",                   "Limpa configurações e libera pinos"),
    ("GPIO.setwarnings(False)",          "Desabilita avisos de GPIO"),
    ("GPIO.PWM(pin, freq)",              "Cria objeto PWM"),
    ("GPIO.PCPCPLUS",                    "Board Orange Pi PC+"),
    ("GPIO.ZERO",                        "Board Orange Pi Zero"),
    ("GPIO.FOUR_PRO",                    "Board Orange Pi 4 Pro"),
    ("GPIO.PUD_OFF",                     "Sem pull-up nem pull-down"),
    ("GPIO.RISING",                      "Detecção borda de subida"),
    ("GPIO.FALLING",                     "Detecção borda de descida"),
    ("GPIO.BOTH",                        "Detecção ambas as bordas"),
    ("GPIO.VERSION",                     "Versão da biblioteca OPi.GPIO"),
    ("GPIO.RPI_INFO",                    "Info da placa detectada"),
    ("GPIO.setboard(GPIO.FOUR_PRO)",     "Configurar board Orange Pi 4 Pro"),
    ("GPIO.wait_for_edge(pin, GPIO.RISING, timeout=5000)", "Aguarda borda (timeout 5s)"),
    ("GPIO.add_event_callback(pin, cb)", "Adicionar callback a evento existente"),
    ("GPIO.gpio_function(pin)",          "Retorna função atual do pino"),
    ("GPIO.SERIAL",                      "Constante de função serial"),
    ("GPIO.SPI",                         "Constante de função SPI"),
    ("GPIO.I2C",                         "Constante de função I2C"),
    ("GPIO.HARD_PWM",                    "Constante de função PWM hardware"),
    ("GPIO.UNKNOWN",                     "Constante de função desconhecida"),
    ("GPIO.PWM(pin, freq).ChangeDutyCycle(dc)", "Mudar duty cycle do PWM"),
    ("GPIO.setmode(GPIO.SUNXI)",         "Numeração SunXi (GPIO direto)"),
]
