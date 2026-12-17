# Projeto: main
# Linguagem: Python
# Placa: Raspberry Pi Pico
# Gerado por Alpha IDE

# -*- coding: utf-8 -*-
# main -- Raspberry Pi Pico (MicroPython)

from machine import Pin
from time import sleep_ms

led = Pin(25, Pin.OUT)

while True:
    led.on()
    sleep_ms(1)
    led.off()
    sleep_ms(1)
