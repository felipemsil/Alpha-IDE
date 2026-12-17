"""
core/fpga_gowin.py — FPGA Sipeed Tang Nano 9K (Gowin GW1NR-LV9QN88PC6/I5). Sem Qt.

Síntese com as ferramentas livres do OSS CAD Suite:
    yosys (synth_gowin) → nextpnr-himbaechel → gowin_pack  ⇒  <nome>.fs
Gravação: openFPGALoader -b tangnano9k [-f] <nome>.fs  (SRAM por padrão; -f = flash).
"""
import os
import re
import shutil
from pathlib import Path

BOARD_ID = "tang_nano_9k"
DEVICE   = "GW1NR-LV9QN88PC6/I5"
FAMILY   = "GW1N-9C"
LOADER_BOARD = "tangnano9k"

FERRAMENTAS = ("yosys", "nextpnr-himbaechel", "gowin_pack", "openFPGALoader")

MSG_INSTALAR = (
    "Ferramentas de FPGA ausentes: {faltam}.\n"
    "Instale o OSS CAD Suite (github.com/YosysHQ/oss-cad-suite-build, pacote windows-x64),\n"
    "extraia em C:\\oss-cad-suite e rode C:\\oss-cad-suite\\environment.bat uma vez,\n"
    "ou ponha C:\\oss-cad-suite\\bin no PATH. Depois reabra a IDE."
)


def _pastas_extras() -> list[str]:
    """Lugares comuns do OSS CAD Suite fora do PATH."""
    casa = Path(os.environ.get("USERPROFILE") or Path.home())
    return [str(p / "bin") for p in (Path("C:/oss-cad-suite"), casa / "oss-cad-suite")]


def achar_ferramentas() -> dict[str, str | None]:
    """{nome: caminho ou None}: PATH primeiro, depois as pastas comuns do OSS CAD Suite."""
    extras = os.pathsep.join(_pastas_extras())
    return {n: shutil.which(n) or shutil.which(n, path=extras) for n in FERRAMENTAS}


def faltando(ferramentas: dict) -> list[str]:
    return [n for n in FERRAMENTAS if not ferramentas.get(n)]


def modulo_topo(texto: str) -> str:
    """Nome do primeiro `module` do arquivo (o topo do projeto), ou 'top'."""
    sem_comentarios = re.sub(r"/\*.*?\*/|//[^\n]*", "", texto, flags=re.S)
    m = re.search(r"^\s*module\s+([A-Za-z_]\w*)", sem_comentarios, flags=re.M)
    return m.group(1) if m else "top"


def achar_cst(src: Path) -> Path | None:
    """Restrições de pinos: <nome>.cst ao lado do .v; senão o único .cst da pasta."""
    proprio = src.with_suffix(".cst")
    if proprio.exists():
        return proprio
    outros = sorted(src.parent.glob("*.cst"))
    return outros[0] if len(outros) == 1 else None


def fontes(src: Path) -> list[Path]:
    """Todos os .v/.sv da pasta do projeto (módulos em arquivos separados)."""
    arquivos = sorted(p for p in src.parent.iterdir() if p.suffix.lower() in (".v", ".sv"))
    return arquivos or [src]


def comandos_sintese(src: Path, cst: Path, ferramentas: dict, topo: str) -> list[list[str]]:
    """Os três passos, em ordem. Intermediários em build/, o .fs ao lado do .v."""
    build = src.parent / "build"
    sintese, rotas, fs = build / f"{src.stem}.json", build / f"{src.stem}_pnr.json", src.with_suffix(".fs")
    leitura = "; ".join(f'read_verilog -sv "{p.as_posix()}"' for p in fontes(src))
    return [
        [ferramentas["yosys"], "-q", "-p",
         f'{leitura}; synth_gowin -top {topo} -json "{sintese.as_posix()}"'],
        [ferramentas["nextpnr-himbaechel"], "--json", str(sintese), "--write", str(rotas),
         "--device", DEVICE, "--vopt", f"family={FAMILY}", "--vopt", f"cst={cst}"],
        [ferramentas["gowin_pack"], "-d", FAMILY, "-o", str(fs), str(rotas)],
    ]


def comando_gravar(fs: Path, ferramentas: dict, flash: bool = False) -> list[str]:
    cmd = [ferramentas["openFPGALoader"], "-b", LOADER_BOARD]
    if flash:
        cmd.append("-f")
    return cmd + [str(fs)]


# ── Modelo de projeto ─────────────────────────────────────────────────────────

def modelo_verilog(base: str) -> str:
    return (
        f"// {base} -- Tang Nano 9K (Gowin GW1NR-9)\n"
        "// Clock de 27 MHz. Os 6 LEDs acendem em nível baixo.\n"
        "// O botão do pino 4 reinicia. Ctrl+R sintetiza, Ctrl+E grava.\n\n"
        "module top (\n"
        "    input  wire       clk,     // 27 MHz, pino 52\n"
        "    input  wire       rst_n,   // botão, pino 4 (solto = 1)\n"
        "    output reg  [5:0] led      // pinos 10, 11, 13, 14, 15, 16\n"
        ");\n"
        "    localparam MEIO_SEGUNDO = 24'd13_499_999;\n"
        "    reg [23:0] cont;\n\n"
        "    always @(posedge clk or negedge rst_n) begin\n"
        "        if (!rst_n) begin\n"
        "            cont <= 24'd0;\n"
        "            led  <= 6'b111110;\n"
        "        end else if (cont == MEIO_SEGUNDO) begin\n"
        "            cont <= 24'd0;\n"
        "            led  <= {led[4:0], led[5]};   // gira o LED aceso\n"
        "        end else begin\n"
        "            cont <= cont + 24'd1;\n"
        "        end\n"
        "    end\n"
        "endmodule\n"
    )


_PINOS_LED = (10, 11, 13, 14, 15, 16)

MODELO_CST = (
    "// Tang Nano 9K — pinos do modelo (nomes iguais às portas do módulo topo)\n"
    'IO_LOC "clk" 52;\n'
    'IO_PORT "clk" IO_TYPE=LVCMOS33 PULL_MODE=UP;\n'
    'IO_LOC "rst_n" 4;\n'
    'IO_PORT "rst_n" IO_TYPE=LVCMOS18 PULL_MODE=UP;\n'
    + "".join(
        f'IO_LOC "led[{i}]" {pino};\nIO_PORT "led[{i}]" IO_TYPE=LVCMOS18 PULL_MODE=UP DRIVE=8;\n'
        for i, pino in enumerate(_PINOS_LED)
    )
)
