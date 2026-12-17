"""
core/files.py — Banco de arquivos do projeto e tokens de sintaxe.
"""

from dataclasses import dataclass, field
from typing import List, Union


@dataclass
class Token:
    """Um fragmento de texto com classe de cor."""
    text: str
    cls: str = ""  # "kw" | "fn" | "str" | "num" | "cmt" | "type" | "gpio" | ""


Line = List[Token]


@dataclass
class FileEntry:
    name: str
    modified: bool = False
    lines: List[Line] = field(default_factory=list)

    def plain_text(self) -> str:
        return "\n".join(
            "".join(tok.text for tok in line)
            for line in self.lines
        )

    def set_plain(self, text: str):
        """Carrega texto sem highlighting (arquivos importados).

        Não altera `modified`: quem sabe se o texto difere do disco é o chamador
        (a MainWindow acompanha isso pelo undo stack do editor).
        """
        self.lines = [[Token(l)] for l in text.split("\n")]


def _tok(t: str, cls: str = "") -> Token:
    return Token(t, cls)


def _kw(t):  return _tok(t, "kw")
def _fn(t):  return _tok(t, "fn")
def _str(t): return _tok(t, "str")
def _num(t): return _tok(t, "num")
def _cmt(t): return _tok(t, "cmt")
def _typ(t): return _tok(t, "type")
def _gpio(t):return _tok(t, "gpio")
def _t(t):   return _tok(t)


def _lines(*rows) -> List[Line]:
    """Converte lista de tokens em linhas, usando None como quebra."""
    lines, cur = [], []
    for item in rows:
        if item is None:
            lines.append(cur)
            cur = []
        elif isinstance(item, Token):
            cur.append(item)
        else:
            cur.append(_tok(item))
    if cur:
        lines.append(cur)
    return lines


# ── Conteúdo padrão — main.c ──────────────────────────────────────────────────
def _main_c_lines() -> List[Line]:
    N = None
    return _lines(
        _kw("#include"), _t(" "), _str("<wiringPi.h>"), N,
        _kw("#include"), _t(" "), _str("<stdio.h>"), N,
        _kw("#include"), _t(" "), _str("<stdlib.h>"), N,
        _kw("#include"), _t(" "), _str("<signal.h>"), N,
        _kw("#include"), _t(" "), _str("<unistd.h>"), N,
        N,
        _cmt("/*"), _cmt(" ================================================"), N,
        _cmt(" *  Orange Pi 4 Pro — GPIO Blink + Botão"), N,
        _cmt(" *  wiringOP (RK3399) — pino físico 40-pin"), N,
        _cmt(" *  Compilar: gcc main.c -o gpio_app -lwiringPi -lpthread"), N,
        _cmt(" *  Executar: sudo ./gpio_app"), N,
        _cmt(" * ================================================ */"), N,
        N,
        _cmt("/* Pinos wPi (use gpio readall para conferir) */"), N,
        _kw("#define"), _t(" "), _gpio("LED_PIN"),  _t("    "), _num("0"),
        _t("   "), _cmt("// wPi 0 → físico 3 (PA11) — LED"), N,
        _kw("#define"), _t(" "), _gpio("LED2_PIN"), _t("   "), _num("2"),
        _t("   "), _cmt("// wPi 2 → físico 7 (PA6)  — LED 2"), N,
        _kw("#define"), _t(" "), _gpio("BTN_PIN"),  _t("    "), _num("3"),
        _t("   "), _cmt("// wPi 3 → físico 8 (PA13) — Botão"), N,
        N,
        _kw("volatile"), _t(" "), _typ("int"), _t(" running = "), _num("1"), _t(";"), N,
        N,
        _typ("void"), _t(" "), _fn("handle_signal"), _t("("), _typ("int"), _t(" sig) {"), N,
        _t("    running = "), _num("0"), _t(";"), N,
        _t("}"), N,
        N,
        _typ("int"), _t(" "), _fn("main"), _t("() {"), N,
        _t("    "), _kw("if"), _t(" ("), _fn("wiringPiSetup"),
        _t("() == -"), _num("1"), _t(") {"), N,
        _t("        "), _fn("fprintf"), _t("(stderr, "),
        _str('"Erro: wiringPiSetup falhou\\n"'), _t(");"), N,
        _t("        "), _kw("return"), _t(" "), _num("1"), _t(";"), N,
        _t("    }"), N,
        N,
        _t("    signal(SIGINT, "), _fn("handle_signal"), _t(");"),
        _t("   "), _cmt("// Ctrl+C gracioso"), N,
        N,
        _t("    "), _cmt("/* Configura direção dos pinos */"), N,
        _t("    "), _fn("pinMode"), _t("("), _gpio("LED_PIN"),
        _t(", "), _kw("OUTPUT"), _t(");"), N,
        _t("    "), _fn("pinMode"), _t("("), _gpio("LED2_PIN"),
        _t(", "), _kw("OUTPUT"), _t(");"), N,
        _t("    "), _fn("pinMode"), _t("("), _gpio("BTN_PIN"),
        _t(", "), _kw("INPUT"), _t(");"), N,
        _t("    "), _fn("pullUpDnControl"), _t("("), _gpio("BTN_PIN"),
        _t(", PUD_UP);  "), _cmt("// pull-up interno"), N,
        N,
        _t("    "), _fn("printf"), _t("("),
        _str('"GPIO iniciado — aguardando botão...\\n"'), _t(");"), N,
        N,
        _t("    "), _kw("while"), _t(" (running) {"), N,
        _t("        "), _kw("if"), _t(" ("), _fn("digitalRead"),
        _t("("), _gpio("BTN_PIN"), _t(") == "), _kw("LOW"), _t(") {"), N,
        _t("            "), _cmt("/* Botão pressionado: pisca alternado */"), N,
        _t("            "), _fn("digitalWrite"),
        _t("("), _gpio("LED_PIN"), _t(", "), _kw("HIGH"), _t(");"), N,
        _t("            "), _fn("digitalWrite"),
        _t("("), _gpio("LED2_PIN"), _t(", "), _kw("LOW"), _t(");"), N,
        _t("            "), _fn("delay"), _t("("), _num("200"), _t(");"), N,
        _t("            "), _fn("digitalWrite"),
        _t("("), _gpio("LED_PIN"), _t(", "), _kw("LOW"), _t(");"), N,
        _t("            "), _fn("digitalWrite"),
        _t("("), _gpio("LED2_PIN"), _t(", "), _kw("HIGH"), _t(");"), N,
        _t("            "), _fn("delay"), _t("("), _num("200"), _t(");"), N,
        _t("        } "), _kw("else"), _t(" {"), N,
        _t("            "), _cmt("/* Sem botão: blink lento no LED 1 */"), N,
        _t("            "), _fn("digitalWrite"),
        _t("("), _gpio("LED_PIN"), _t(", "), _kw("HIGH"), _t(");"), N,
        _t("            "), _fn("delay"), _t("("), _num("500"), _t(");"), N,
        _t("            "), _fn("digitalWrite"),
        _t("("), _gpio("LED_PIN"), _t(", "), _kw("LOW"), _t(");"), N,
        _t("            "), _fn("delay"), _t("("), _num("500"), _t(");"), N,
        _t("        }"), N,
        _t("    }"), N,
        N,
        _t("    "), _cmt("/* Cleanup */"), N,
        _t("    "), _fn("digitalWrite"),
        _t("("), _gpio("LED_PIN"), _t(", "), _kw("LOW"), _t(");"), N,
        _t("    "), _fn("digitalWrite"),
        _t("("), _gpio("LED2_PIN"), _t(", "), _kw("LOW"), _t(");"), N,
        _t("    "), _fn("printf"), _t("("),
        _str('"\\nEncerrado. GPIOs liberados.\\n"'), _t(");"), N,
        _t("    "), _kw("return"), _t(" "), _num("0"), _t(";"), N,
        _t("}"),
    )


def _gpio_helper_lines() -> List[Line]:
    N = None
    return _lines(
        _kw("#pragma"), _t(" once"), N,
        _kw("#include"), _t(" "), _str("<wiringPi.h>"), N,
        N,
        _cmt("/* Utilitários GPIO para Orange Pi 4 Pro / RK3399 */"), N,
        N,
        _cmt("/* Retorna 1 se botão pressionado (active-low) */"), N,
        _kw("static"), _t(" "), _kw("inline"), _t(" "), _typ("int"), _t(" "),
        _fn("btn_pressed"), _t("("), _typ("int"), _t(" pin) {"), N,
        _t("    "), _kw("return"), _t(" "), _fn("digitalRead"),
        _t("(pin) == "), _kw("LOW"), _t(";"), N,
        _t("}"), N,
        N,
        _cmt("/* Pisca LED n vezes com intervalo ms */"), N,
        _kw("static"), _t(" "), _kw("inline"), _t(" "), _typ("void"), _t(" "),
        _fn("blink"), _t("("), _typ("int"), _t(" pin, "), _typ("int"),
        _t(" n, "), _typ("int"), _t(" ms) {"), N,
        _t("    "), _kw("for"), _t(" ("), _typ("int"), _t(" i = "),
        _num("0"), _t("; i < n; i++) {"), N,
        _t("        "), _fn("digitalWrite"), _t("(pin, "), _kw("HIGH"), _t(");"), N,
        _t("        "), _fn("delay"), _t("(ms);"), N,
        _t("        "), _fn("digitalWrite"), _t("(pin, "), _kw("LOW"), _t(");"), N,
        _t("        "), _fn("delay"), _t("(ms);"), N,
        _t("    }"), N,
        _t("}"), N,
        N,
        _cmt("/* Mapa físico → wPi para Orange Pi 4 Pro (RK3399) */"), N,
        _cmt("// pino 3  → wPi 0  (PA11)    pino 5  → wPi 1  (PA12)"), N,
        _cmt("// pino 7  → wPi 2  (PA6)     pino 8  → wPi 3  (PA13)"), N,
        _cmt("// pino 11 → wPi 5  (PB3)     pino 13 → wPi 7  (PB4)"), N,
    )


def _makefile_lines() -> List[Line]:
    N = None
    return _lines(
        _cmt("# Makefile — Orange Pi 4 Pro GPIO App"), N,
        _cmt("# Requer wiringOP instalado (export PLATFORM=OrangePi_RK3399)"), N,
        N,
        _gpio("CC"),      _t("      = gcc"), N,
        _gpio("TARGET"),  _t("  = gpio_app"), N,
        _gpio("SRC"),     _t("     = main.c"), N,
        _gpio("CFLAGS"),  _t("  = -Wall -O2"), N,
        _gpio("LDFLAGS"), _t(" = -lwiringPi -lpthread"), N,
        N,
        _fn("all"), _t(": $(TARGET)"), N,
        N,
        _t("$(TARGET): $(SRC)"), N,
        _t("\t$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)"), N,
        N,
        _fn("clean"), _t(":"), N,
        _t("\trm -f $(TARGET)"), N,
        N,
        _fn("run"), _t(": $(TARGET)"), N,
        _t("\tsudo ./$(TARGET)"), N,
    )


# ── Conteúdo padrão — blink.py ───────────────────────────────────────────────
def _blink_py_lines() -> List[Line]:
    N = None
    return _lines(
        _cmt("# blink.py — Orange Pi 4 Pro"), N,
        _cmt("# Pisca um LED no pino físico 7 usando OrangePi.GPIO"), N,
        N,
        _kw("import"), _t(" "), _gpio("OrangePi.GPIO"), _t(" "), _kw("as"), _t(" "), _gpio("GPIO"), N,
        _kw("import"), _t(" "), _gpio("time"), N,
        N,
        _gpio("LED_PIN"), _t(" = "), _num("7"), _t("   "), _cmt("# pino físico 7 (PA6)"), N,
        N,
        _gpio("GPIO"), _t("."), _fn("setmode"), _t("("), _gpio("GPIO"), _t("."), _kw("BOARD"), _t(")"), N,
        _gpio("GPIO"), _t("."), _fn("setwarnings"), _t("("), _kw("False"), _t(")"), N,
        _gpio("GPIO"), _t("."), _fn("setup"), _t("("), _gpio("LED_PIN"), _t(", "), _gpio("GPIO"), _t("."), _kw("OUT"), _t(")"), N,
        N,
        _fn("print"), _t("("), _str('"LED iniciado — Ctrl+C para parar"'), _t(")"), N,
        N,
        _kw("try"), _t(":"), N,
        _t("    "), _kw("while"), _t(" "), _kw("True"), _t(":"), N,
        _t("        "), _gpio("GPIO"), _t("."), _fn("output"), _t("("), _gpio("LED_PIN"), _t(", "), _gpio("GPIO"), _t("."), _kw("HIGH"), _t(")"), N,
        _t("        "), _gpio("time"), _t("."), _fn("sleep"), _t("("), _num("0.5"), _t(")"), N,
        _t("        "), _gpio("GPIO"), _t("."), _fn("output"), _t("("), _gpio("LED_PIN"), _t(", "), _gpio("GPIO"), _t("."), _kw("LOW"), _t(")"), N,
        _t("        "), _gpio("time"), _t("."), _fn("sleep"), _t("("), _num("0.5"), _t(")"), N,
        _kw("except"), _t(" KeyboardInterrupt:"), N,
        _t("    "), _fn("print"), _t("("), _str('"\\nEncerrando..."'), _t(")"), N,
        _kw("finally"), _t(":"), N,
        _t("    "), _gpio("GPIO"), _t("."), _fn("cleanup"), _t("()"), N,
        _t("    "), _fn("print"), _t("("), _str('"GPIOs liberados."'), _t(")"), N,
    )


# ── Conteúdo padrão — gpio_helper.py ─────────────────────────────────────────
def _gpio_helper_py_lines() -> List[Line]:
    N = None
    return _lines(
        _cmt("# gpio_helper.py — Utilitários GPIO para Orange Pi 4 Pro"), N,
        _kw("import"), _t(" "), _gpio("OrangePi.GPIO"), _t(" "), _kw("as"), _t(" "), _gpio("GPIO"), N,
        _kw("import"), _t(" "), _gpio("time"), N,
        N,
        _cmt("# Mapa físico → nome para Orange Pi 4 Pro (RK3399)"), N,
        _cmt("# Pino 3=PA11(SDA)  5=PA12(SCL)  7=PA6  8=PA13(TX)"), N,
        _cmt("# Pino 11=PB3  13=PB4  19=PC0(MOSI)  21=PC1(MISO)  23=PC2(CLK)"), N,
        N,
        _kw("def"), _t(" "), _fn("setup_gpio"), _t("():"), N,
        _t("    "), _cmt('"""Inicializa GPIO no modo BOARD (numeração física)."""'), N,
        _t("    "), _gpio("GPIO"), _t("."), _fn("setmode"), _t("("), _gpio("GPIO"), _t("."), _kw("BOARD"), _t(")"), N,
        _t("    "), _gpio("GPIO"), _t("."), _fn("setwarnings"), _t("("), _kw("False"), _t(")"), N,
        N,
        _kw("def"), _t(" "), _fn("blink"), _t("(pin: "), _typ("int"), _t(", n: "), _typ("int"), _t(" = "), _num("3"), _t(", ms: "), _typ("float"), _t(" = "), _num("0.3"), _t(") -> "), _kw("None"), _t(":"), N,
        _t("    "), _cmt('"""Pisca o pino n vezes com intervalo ms segundos."""'), N,
        _t("    "), _gpio("GPIO"), _t("."), _fn("setup"), _t("(pin, "), _gpio("GPIO"), _t("."), _kw("OUT"), _t(")"), N,
        _t("    "), _kw("for"), _t(" _ "), _kw("in"), _t(" "), _fn("range"), _t("(n):"), N,
        _t("        "), _gpio("GPIO"), _t("."), _fn("output"), _t("(pin, "), _gpio("GPIO"), _t("."), _kw("HIGH"), _t(")"), N,
        _t("        "), _gpio("time"), _t("."), _fn("sleep"), _t("(ms)"), N,
        _t("        "), _gpio("GPIO"), _t("."), _fn("output"), _t("(pin, "), _gpio("GPIO"), _t("."), _kw("LOW"), _t(")"), N,
        _t("        "), _gpio("time"), _t("."), _fn("sleep"), _t("(ms)"), N,
        N,
        _kw("def"), _t(" "), _fn("btn_pressed"), _t("(pin: "), _typ("int"), _t(") -> "), _typ("bool"), _t(":"), N,
        _t("    "), _cmt('"""Retorna True se o botão (active-low) está pressionado."""'), N,
        _t("    "), _gpio("GPIO"), _t("."), _fn("setup"), _t("(pin, "), _gpio("GPIO"), _t("."), _kw("IN"), _t(", pull_up_down="), _gpio("GPIO"), _t("."), _kw("PUD_UP"), _t(")"), N,
        _t("    "), _kw("return"), _t(" "), _gpio("GPIO"), _t("."), _fn("input"), _t("(pin) == "), _gpio("GPIO"), _t("."), _kw("LOW"), N,
    )


# ── Registro de arquivos padrão ───────────────────────────────────────────────
def default_files() -> dict:
    """
    Arquivos padrão criados num projeto novo.
    Linguagem principal: Python com OrangePi.GPIO.
    """
    return {
        "blink.py":       FileEntry("blink.py",       lines=_blink_py_lines()),
        "gpio_helper.py": FileEntry("gpio_helper.py", lines=_gpio_helper_py_lines()),
    }
