# Projeto: testerasp
# Linguagem: Python
# Placa: Raspberry Pi Pico
# Gerado por Alpha IDE

# -*- coding: utf-8 -*-
# testerasp -- Raspberry Pi Pico (MicroPython)

from machine import Pin
from time import sleep

led = Pin(25, Pin.OUT)

while True:
    led.on()
    sleep(0.5)
    led.off()
    sleep(0.5)
