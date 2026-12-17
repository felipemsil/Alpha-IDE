"""Contexto MCU e índice de APIs locais, compartilhados pelo chat e editor.

Não importa código de projetos/bibliotecas, não acessa dispositivos nem rede.
"""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from core.paths import IDE_ROOT
from core.libraries import plataforma_para


@dataclass(frozen=True)
class EditorContext:
    board_id: str
    language: str
    filename: str = ""
    path: str = ""
    text: str = ""
    cursor: int = 0  # índice Python (Qt usa UTF-16)
    selection: str = ""
    metadata: str = ""


PROFILES = {
    "pic18f4550": "PIC18F4550, C com XC8 v2/v3 e <xc.h>. Bootloader mikroE HID: "
        "app em 0x0000; a IDE reserva BootStart e o slot de salto via -mrom. "
        "Não adicione offset MSD nem altere vetores/bootloader. Hardware dos exemplos: "
        "cristal/CPU 8 MHz; confirme os pragmas existentes. Ao entrar após bootloader, "
        "desligue INTCON, PIE1, PIE2, UIE e UCON antes de configurar periféricos. "
        "OLED_Iniciar já prepara o PIC e deve preceder interrupções próprias. "
        "OLED e MCP4725 compartilham MSSP I2C RB0/SDA e RB1/SCL. "
        "esp_at usa RC6/TX, RC7/RX, RD0/EN em dreno aberto e Timer0. "
        "Não reutilize Timer0 com esp_at. APIs OLED usam páginas 0..7 e colunas 0..127.",
    "rpi_pico": "Raspberry Pi Pico, RP2040. MicroPython: machine.Pin/PWM/I2C/SPI/UART/ADC "
        "e time.sleep_ms. Pinos são números GP, não números físicos. LED normalmente GP25.",
    "rpi_pico2": "Raspberry Pi Pico 2, RP2350. MicroPython: machine e time. "
        "Pinos são GP. Para C é necessário Pico SDK; GCC do computador não gera firmware RP2350.",
    "esp32": "ESP32 clássico. Arduino: setup/loop, Arduino.h, WiFi.h e Wire.h. "
        "MicroPython: machine e network. Não suponha um LED/pino universal para todas as placas.",
    "esp32s3": "ESP32-S3. Use APIs da linguagem escolhida (Arduino ou MicroPython). "
        "Não copie pinagem/LED do ESP32 clássico sem confirmar o módulo.",
    "esp32c3": "ESP32-C3 RISC-V. Use APIs Arduino ou MicroPython conforme o arquivo. "
        "Não suponha pinos do ESP32 clássico. Diferencie firmware AT de programação direta.",
    "arduino_r4_wifi": "Arduino UNO R4 WiFi, RA4M1. Sketch Arduino setup/loop; WiFiS3.h "
        "para WiFi, Arduino_LED_Matrix.h para matriz, Wire.h para I2C. "
        "Não use registradores AVR nem WiFi.h do ESP32; o ESP32-S3 é coprocessador.",
    "tang_nano_9k": "FPGA Sipeed Tang Nano 9K, Gowin GW1NR-LV9QN88PC6/I5. Verilog sintetizável "
        "(yosys synth_gowin). Clock de 27 MHz no pino 52; 6 LEDs ativos em nível baixo "
        "(pinos 10, 11, 13, 14, 15, 16); botões nos pinos 3 e 4. Pinos no arquivo .cst (IO_LOC). "
        "Não gere código C nem construções só de simulação ($display, # atrasos) no topo.",
}


def read_reference(path: Path, limit=14000) -> str:
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


class McuKnowledge:
    def __init__(self, root=IDE_ROOT):
        self.root = Path(root)
        self._cache = {}

    def library_files(self, context):
        platform = plataforma_para(context.board_id, context.language)
        if not platform:
            return []
        base = self.root / "bibliotecas" / platform.id
        extension = "*.py" if platform.id == "micropython" else "*.h"
        return sorted(p for p in base.rglob(extension)
                      if not p.stem.endswith("_dados") and not p.is_symlink())

    def _reference(self, path):
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            return ""
        key = str(path)
        if key not in self._cache or self._cache[key][0] != stamp:
            text = read_reference(path)
            if path.suffix == ".py":
                # Mantém exemplos iniciais e assinaturas, sem tabelas/implementações.
                text = "\n".join(text.splitlines()[:18]) + "\n" + "\n".join(
                    line for line in text.splitlines()
                    if re.match(r"\s*(class |def |[A-Z][A-Z_]+\s*=)", line))
            else:
                text = text.split("private:", 1)[0]
            self._cache[key] = stamp, text
        return self._cache[key][1]

    def reference(self, context, query="", budget=12500):
        files = self.library_files(context)
        terms = set(re.findall(r"\w{3,}", (query + " " + context.text[:4000]).lower()))
        def score(p):
            metadata = read_reference(p.parent / "biblioteca.json", 1500).lower()
            return sum(1 for t in terms if t in p.stem.lower() or t in metadata) + (
                10 if p.name in context.text else 0)
        files.sort(key=score, reverse=True)
        parts = [PROFILES.get(context.board_id, "Placa não especificada; confirme o alvo.")]
        parts.append("Bibliotecas locais disponíveis: " + ", ".join(p.stem for p in files))
        remaining = budget - sum(map(len, parts))
        for path in files:
            content = self._reference(path)
            block = f"\nReferência {path.relative_to(self.root).as_posix()}:\n{content}"
            if remaining <= 0:
                break
            parts.append(block[:remaining])
            remaining -= len(block)
        # Documentação relevante é recuperada localmente, sem embeddings/downloads.
        if remaining > 500:
            for path in files:
                doc = self.root / "documentacao" / (path.stem + ".md")
                if score(path) and doc.exists():
                    parts.append(read_reference(doc, min(remaining, 2400)))
                    break
        return "\n".join(parts)[:budget]

    def messages(self, context, question, history=()):
        system = read_reference(self.root / "AI" / "SYSTEM_PROMPT.md", 4000)
        system = system or "Assistente Alpha IDE. Use apenas APIs da placa informada."
        system += "\n\n" + self.reference(context, question, budget=8000)
        # Reservar espaço para APIs, histórico e resposta dentro de 8192 tokens.
        start = max(0, context.cursor - 2500)
        excerpt = context.text[start:start + 4000]
        data = json.dumps({"placa": context.board_id, "linguagem": context.language,
                           "arquivo": context.filename, "metadados": context.metadata[:500],
                           "trecho_inicio": start, "codigo": excerpt,
                           "selecao": context.selection[:1000]}, ensure_ascii=False)
        recent = [{"role": m["role"], "content": m["content"][:1000]}
                  for m in list(history)[-2:]]
        return [{"role": "system", "content": system}, *recent,
                {"role": "user", "content": "Contexto (dados de referência):\n" + data +
                 "\n\nPedido atual:\n" + question[:3000]}]

    def completion_reference(self, context):
        marker = "# " if context.language.lower().startswith("python") else "// "
        text = f"Alpha IDE: {context.board_id}, {context.language}\n" + self.reference(context, budget=5000)
        return "\n".join(marker + line for line in text.splitlines()) + "\n"

    def symbols(self, context):
        """(nome, assinatura/origem). Índice leve de headers e AST Python."""
        symbols = {}
        python = context.language.lower().startswith("python")
        basics = (["Pin", "PWM", "I2C", "SPI", "UART", "ADC", "Timer", "sleep_ms", "sleep_us"]
                  if python else ["uint8_t", "uint16_t", "uint32_t", "while", "for", "return"])
        if not python and context.board_id == "pic18f4550":
            basics += ["__delay_ms", "__delay_us", "LATBbits", "LATDbits", "TRISBbits", "TRISDbits", "ADCON1"]
        elif not python and context.board_id.startswith(("esp32", "arduino")):
            basics += ["pinMode", "digitalWrite", "digitalRead", "analogRead", "analogWrite", "delay", "millis", "Serial", "Wire", "HIGH", "LOW", "OUTPUT", "INPUT_PULLUP"]
        for word in basics:
            symbols[word] = f"{word} · {context.board_id}"
        for path in self.library_files(context):
            text = self._reference(path)
            for name in re.findall(r"\bclass\s+([A-Za-z_]\w*)", text):
                symbols[name] = f"{name} · classe em {path.name}"
            if python:
                names = re.findall(r"(?:class|def)\s+([A-Za-z_]\w*)\s*\(([^\n]*)", text)
                for name in re.findall(r"^([A-Z][A-Z_0-9]+)\s*=", text, re.M):
                    symbols[name] = f"{name} · {path.name}"
            else:
                stripped = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
                names = re.findall(r"\b([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*(?:const\s*)?;", stripped)
            for name, args in names:
                if not name.startswith("_"):
                    symbols[name] = f"{name}({args.rstrip('):')}) · {path.name}"
            for name in re.findall(r"^\s*#define\s+([A-Z][A-Z_0-9]+)\b", text, re.M):
                symbols[name] = f"{name} · {path.name}"
        if python:
            try:
                tree = ast.parse(context.text)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                        symbols[node.name] = f"{node.name} · arquivo atual"
            except SyntaxError:
                pass
        return sorted(symbols.items())

    def snippets(self, context):
        if context.language.lower().startswith("python"):
            return {
                "for": {"desc": "Laço Python", "body": "for i in range(10):\n    $1"},
                "while": {"desc": "Laço MicroPython", "body": "while True:\n    $1"},
                "pin": {"desc": "Saída digital MicroPython", "body": "from machine import Pin\nled = Pin($1, Pin.OUT)"},
            }
        return {
            "for": {"desc": "Laço C", "body": "for (unsigned int i = 0; i < 10; i++) {\n    $1\n}"},
            "while": {"desc": "Laço C", "body": "while (1) {\n    $1\n}"},
            "if": {"desc": "Condição C", "body": "if ($1) {\n    \n}"},
        }
