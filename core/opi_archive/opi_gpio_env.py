"""
core/opi_archive/opi_gpio_env.py — Templates e utilitários específicos da Orange Pi 4 Pro.

Arquivado na Fase 2: não importado pela build Windows principal.
Para reintegrar, mova de volta para core/gpio_env.py.
"""

import subprocess
import sys
from pathlib import Path


# ── Templates GPIO Orange Pi ──────────────────────────────────────────────────

OPI_TEMPLATES = {
    "blink_led": {
        "label": "Blink LED",
        "desc":  "Pisca um LED no pino BCM 8 (físico 24)",
        "file":  "blink_led.py",
        "code": '''\
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Blink LED — Orange Pi 4 Pro

import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS)
GPIO.setmode(GPIO.BCM)

LED_PIN = 8

GPIO.setup(LED_PIN, GPIO.OUT)

try:
    while True:
        GPIO.output(LED_PIN, 1); sleep(0.5)
        GPIO.output(LED_PIN, 0); sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(LED_PIN, 0)
    GPIO.cleanup()
''',
    },
    "multi_led": {
        "label": "Multi LED (sequência)",
        "desc":  "Acende LEDs em sequência nos pinos BCM 8, 7, 1",
        "file":  "multi_led.py",
        "code": '''\
#!/usr/bin/env python
import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS); GPIO.setmode(GPIO.BCM)
PINS = [8, 7, 1]
for p in PINS: GPIO.setup(p, GPIO.OUT)

try:
    while True:
        for p in PINS:
            GPIO.output(p, 1); sleep(0.1)
            GPIO.output(p, 0); sleep(0.1)
except KeyboardInterrupt:
    pass
finally:
    for p in PINS: GPIO.output(p, 0)
    GPIO.cleanup()
''',
    },
    "button_led": {
        "label": "Botão + LED",
        "desc":  "LED acende enquanto botão estiver pressionado",
        "file":  "button_led.py",
        "code": '''\
#!/usr/bin/env python
import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS); GPIO.setmode(GPIO.BCM)
LED_PIN, BTN_PIN = 8, 25
GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.setup(BTN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)

try:
    while True:
        GPIO.output(LED_PIN, GPIO.input(BTN_PIN) == GPIO.LOW)
        sleep(0.01)
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(LED_PIN, 0); GPIO.cleanup()
''',
    },
    "pwm_fade": {
        "label": "PWM — Fade LED",
        "desc":  "Fade in/out num LED usando PWM por software",
        "file":  "pwm_fade.py",
        "code": '''\
#!/usr/bin/env python
import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS); GPIO.setmode(GPIO.BCM)
GPIO.setup(8, GPIO.OUT)
pwm = GPIO.PWM(8, 100); pwm.start(0)

try:
    while True:
        for d in range(0, 101, 2): pwm.ChangeDutyCycle(d); sleep(0.02)
        for d in range(100, -1, -2): pwm.ChangeDutyCycle(d); sleep(0.02)
except KeyboardInterrupt:
    pass
finally:
    pwm.stop(); GPIO.cleanup()
''',
    },
    "gpio_read_all": {
        "label": "Ler todos os pinos",
        "desc":  "Lê e imprime o estado de todos os pinos configuráveis",
        "file":  "read_all.py",
        "code": '''\
#!/usr/bin/env python
import OPi.GPIO as GPIO

GPIO.setboard(GPIO.PCPCPLUS); GPIO.setmode(GPIO.BCM)
PINS = [1, 4, 7, 8, 11, 14, 17, 18, 22, 23, 24, 25]
for p in PINS: GPIO.setup(p, GPIO.IN)

print(f"{'BCM':>4} | {'Estado':>6}"); print("-" * 14)
for p in PINS: print(f"{p:>4} | {'HIGH' if GPIO.input(p) else 'LOW '}")
GPIO.cleanup()
''',
    },
    "event_detect": {
        "label": "Detecção de evento (interrupção)",
        "desc":  "Detecta borda de subida num pino via callback",
        "file":  "event_detect.py",
        "code": '''\
#!/usr/bin/env python
import OPi.GPIO as GPIO
from time import sleep

GPIO.setboard(GPIO.PCPCPLUS); GPIO.setmode(GPIO.BCM)
BTN_PIN = 25
GPIO.setup(BTN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)

def on_press(ch): print(f"Evento no pino BCM {ch}!")

GPIO.add_event_detect(BTN_PIN, GPIO.FALLING, callback=on_press, bouncetime=200)

try:
    while True: sleep(0.1)
except KeyboardInterrupt:
    pass
finally:
    GPIO.cleanup()
''',
    },
}


def new_file_stub(filename: str) -> str:
    """Stub .py com template OPi.GPIO para novo arquivo."""
    name = Path(filename).stem
    return (
        "#!/usr/bin/env python\n"
        "# -*- coding: utf-8 -*-\n"
        f"# {name} — Orange Pi 4 Pro\n\n"
        "import OPi.GPIO as GPIO\n"
        "from time import sleep\n\n"
        "GPIO.setboard(GPIO.PCPCPLUS)\n"
        "GPIO.setmode(GPIO.BCM)\n\n"
        "try:\n"
        "    pass\n"
        "except KeyboardInterrupt:\n"
        "    pass\n"
        "finally:\n"
        "    GPIO.cleanup()\n"
    )


def check_dependencies() -> dict:
    """Verifica OPi.GPIO, smbus2, spidev no ambiente Python."""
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
        ("OPi.GPIO", "opi_gpio"),
        ("OrangePi.GPIO", "orangepi_gpio"),
        ("wiringpi", "wiringpi"),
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
