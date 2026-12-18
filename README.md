# Alpha IDE

IDE para programar microcontroladores: ESP32, Raspberry Pi Pico, Arduino, PIC18 e o
M5Stack Cardputer. Escrita em Rust (egui), num único executável para Windows.

- `rust/`: o programa, o instalador (`rust/installer/`) e a proposta da família de apps
  (`rust/docs/FAMILIA.md`).
- `bibliotecas/`: bibliotecas de exemplo para PIC18 (XC8), Arduino e MicroPython.
- `firmware/cardputer/`: o Alpha Launcher para o Cardputer.

Projetos usam o formato `.alf`. Veja `rust/README.md` para compilar.

A versão antiga em Python (PyQt6) está no branch `python-legado`.
