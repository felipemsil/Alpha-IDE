"""
legacy_orangepi/opi_env.py — Templates OPi.GPIO e verificação de dependências.
Movido de core/gpio_env.py em 2026-08-18. Não é importado pela IDE ativa.

Para reintegrar: ver legacy_orangepi/README.md.
"""

import subprocess
import sys

# ── Templates OPi.GPIO ────────────────────────────────────────────────────────

OPI_TEMPLATES: dict[str, dict] = {

    "blink_led": {
        "label": "Blink LED",
        "desc":  "Pisca um LED no pino BCM 8 (físico 24)",
        "file":  "blink_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Blink LED — Orange Pi 4 Pro
# Pino: BCM 8 → físico 24

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8   # BCM 8 (físico 24)

GPIO.setup(LED_PIN, GPIO.OUT)

try:
    print("Blink iniciado — Ctrl+C para parar")
    while True:
        GPIO.output(LED_PIN, 1)
        sleep(0.5)
        GPIO.output(LED_PIN, 0)
        sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(LED_PIN, 0)
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "multi_led": {
        "label": "Multi LED (sequência)",
        "desc":  "Acende LEDs em sequência nos pinos BCM 8, 7, 1",
        "file":  "multi_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Multi LED — Orange Pi 4 Pro
# BCM 8 → físico 24 | BCM 7 → físico 26 | BCM 1 → físico 28

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

PINS = [8, 7, 1]

for pin in PINS:
    GPIO.setup(pin, GPIO.OUT)

try:
    print("Sequência de LEDs — Ctrl+C para parar")
    while True:
        for pin in PINS:
            GPIO.output(pin, 1)
            sleep(0.1)
            GPIO.output(pin, 0)
            sleep(0.1)
        sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    for pin in PINS:
        GPIO.output(pin, 0)
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "button_led": {
        "label": "Botão + LED",
        "desc":  "LED acende enquanto botão estiver pressionado",
        "file":  "button_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Botão + LED — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8    # BCM 8 (físico 24)
BTN_PIN = 25   # BCM 25 (físico 22)

GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.setup(BTN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)

try:
    print("Segure o botão para acender o LED — Ctrl+C para parar")
    while True:
        if GPIO.input(BTN_PIN) == GPIO.LOW:
            GPIO.output(LED_PIN, 1)
        else:
            GPIO.output(LED_PIN, 0)
        sleep(0.01)
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(LED_PIN, 0)
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "pwm_fade": {
        "label": "PWM — Fade LED",
        "desc":  "Fade in/out num LED usando PWM por software",
        "file":  "pwm_fade.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# PWM Fade — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8   # BCM 8 (físico 24)
FREQ    = 100  # Hz

GPIO.setup(LED_PIN, GPIO.OUT)
pwm = GPIO.PWM(LED_PIN, FREQ)
pwm.start(0)

try:
    print("PWM Fade — Ctrl+C para parar")
    while True:
        for duty in range(0, 101, 2):
            pwm.ChangeDutyCycle(duty)
            sleep(0.02)
        for duty in range(100, -1, -2):
            pwm.ChangeDutyCycle(duty)
            sleep(0.02)
except KeyboardInterrupt:
    pass
finally:
    pwm.stop()
    GPIO.cleanup()
    print("Bye.")
''',
    },

    "gpio_read_all": {
        "label": "Ler todos os pinos",
        "desc":  "Lê e imprime o estado de todos os pinos configuráveis",
        "file":  "read_all.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Leitura de pinos — Orange Pi 4 Pro

import OPi.GPIO as GPIO

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

# Pinos BCM disponíveis na Orange Pi 4 Pro (ajuste conforme seu hardware)
PINS = [1, 4, 7, 8, 11, 14, 17, 18, 22, 23, 24, 25]

for pin in PINS:
    GPIO.setup(pin, GPIO.IN)

print(f"{'BCM':>4} | {'Estado':>6}")
print("-" * 14)
for pin in PINS:
    state = GPIO.input(pin)
    label = "HIGH" if state else "LOW "
    print(f"{pin:>4} | {label}")

GPIO.cleanup()
''',
    },

    "event_detect": {
        "label": "Detecção de evento (interrupção)",
        "desc":  "Detecta borda de subida num pino via callback",
        "file":  "event_detect.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Detecção de evento — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

BTN_PIN = 25   # BCM 25 (físico 22)

GPIO.setup(BTN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)


def on_press(channel):
    print(f"Evento detectado no pino BCM {channel}!")


GPIO.add_event_detect(BTN_PIN, GPIO.FALLING,
                      callback=on_press, bouncetime=200)

try:
    print("Aguardando eventos — Ctrl+C para parar")
    while True:
        sleep(0.1)
except KeyboardInterrupt:
    pass
finally:
    GPIO.cleanup()
    print("Bye.")
''',
    },
}


# ── Verificação de dependências OPi ──────────────────────────────────────────

def check_dependencies() -> dict:
    """
    Verifica o ambiente Python/GPIO disponível para Orange Pi.
    Usa sys.executable para garantir o Python correto em qualquer OS/venv.
    """
    result = {
        "python3": True,
        "python3_version": sys.version.split()[0],
        "opi_gpio": False,
        "orangepi_gpio": False,
        "wiringpi": False,
        "preferred_lib": None,
        "install_cmd": "",
    }

    for lib, key in [
        ("OPi.GPIO",      "opi_gpio"),
        ("OrangePi.GPIO", "orangepi_gpio"),
        ("wiringpi",      "wiringpi"),
    ]:
        try:
            r = subprocess.run(
                [sys.executable, "-c", f"import {lib}"],
                capture_output=True, text=True, timeout=5
            )
            result[key] = (r.returncode == 0)
        except Exception:
            pass

    if result["opi_gpio"]:
        result["preferred_lib"] = "OPi.GPIO"
    elif result["orangepi_gpio"]:
        result["preferred_lib"] = "OrangePi.GPIO"
    elif result["wiringpi"]:
        result["preferred_lib"] = "wiringpi"
    else:
        result["install_cmd"] = "pip install OPi.GPIO"

    return result
