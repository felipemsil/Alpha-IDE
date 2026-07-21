"""
core/gpio_reader.py — Leitura de pinos GPIO via `gpio readall` (wiringOP).

Fluxo:
  read_gpio_states()
    └─ subprocess.run(["gpio", "readall"])
         └─ _parse_readall(stdout)  →  dict[phys_pin → PinState]

Tratamento de erros: lança GpioReadError se o binário não existir,
exceder o timeout ou retornar código de saída != 0.
O chamador (GpioPinMonitor) captura e exibe a mensagem na status bar.
"""

import subprocess
from dataclasses import dataclass, field


# ── Modelo ─────────────────────────────────────────────────────────────────────
@dataclass
class PinState:
    physical: int
    name:     str = ""
    mode:     str = "OFF"   # OUT | IN | ALT0..5 | PWM | OFF
    value:    int = -1      # 0 | 1 | -1 (desconhecido/sem sinal)


class GpioReadError(Exception):
    """Falha ao executar ou analisar `gpio readall`."""


# ── Pinos monitorados ──────────────────────────────────────────────────────────
# Chave = pino físico (header P1 de 40 pinos), valor = nome de exibição.
_TRACKED: dict[int, str] = {
    # Saídas digitais
    7:  "DO_0",
    11: "DO_1",
    12: "DO_2",
    13: "DO_3",
    15: "DO_4",
    # Entradas digitais
    16: "DI_0",
    18: "DI_1",
    22: "DI_2",
    29: "DI_3",
    31: "DI_4",
    # Protocolo I2C
    3:  "I2C-SDA",
    5:  "I2C-SCL",
    # UART
    8:  "UART-TX",
    10: "UART-RX",
}


# ── API pública ────────────────────────────────────────────────────────────────
def read_gpio_states() -> dict[int, PinState]:
    """
    Executa `gpio readall` e retorna os estados dos pinos rastreados.

    Lança GpioReadError em caso de falha.
    """
    try:
        result = subprocess.run(
            ["gpio", "readall"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except FileNotFoundError:
        raise GpioReadError("gpio não encontrado — wiringOP instalado?")
    except subprocess.TimeoutExpired:
        raise GpioReadError("gpio readall: timeout (>5s)")

    if result.returncode != 0:
        msg = (result.stderr or result.stdout).strip()
        raise GpioReadError(msg or "gpio readall falhou")

    return _parse_readall(result.stdout)


# ── Parser ─────────────────────────────────────────────────────────────────────
def _parse_readall(text: str) -> dict[int, PinState]:
    """
    Analisa a saída de `gpio readall` (wiringOP).

    Cada linha de dados tem o formato (dividido por `|`):
      idx: 0        1     2     3       4      5     6      7   8       9     10     11      12    13     14
           [prefix] [BCM] [wPi] [Name]  [Mode] [Val] [Phys] [||][Phys] [Val] [Mode] [Name]  [wPi] [BCM]  [suffix]

    Exemplo:
      |  21 |   0 |  SDA.0 | ALT1 | 1 |  3 ||  4 |   |      | 5v |     |     |

    Linhas de separador (+---+) e cabeçalho (| BCM |) são ignoradas
    porque `parts[6].strip()` não é um número inteiro.
    """
    states: dict[int, PinState] = {}

    for line in text.splitlines():
        parts = line.split("|")
        # Linha de dados tem pelo menos 14 campos após o split por |
        if len(parts) < 14:
            continue

        # Testa lado esquerdo (índices 6=Phys, 4=Mode, 5=Val)
        # e lado direito (índices 8=Phys, 10=Mode, 9=Val)
        for phys_s, mode_s, val_s in (
            (parts[6],  parts[4],  parts[5]),   # lado esquerdo
            (parts[8],  parts[10], parts[9]),   # lado direito
        ):
            phys_s = phys_s.strip()
            if not phys_s.isdigit():
                continue
            phys = int(phys_s)
            if phys not in _TRACKED:
                continue

            mode  = mode_s.strip().upper() or "OFF"
            vs    = val_s.strip()
            value = int(vs) if vs.isdigit() else -1

            states[phys] = PinState(
                physical=phys,
                name=_TRACKED[phys],
                mode=mode,
                value=value,
            )

    return states
