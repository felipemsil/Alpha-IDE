"""
core/libraries.py — Bibliotecas por plataforma (MCU + linguagem).

Cada plataforma tem seu próprio catálogo e seu próprio jeito de instalar:

    pic18_xc8    PIC18F4550 · C (XC8)      pastas em bibliotecas/pic18_xc8/<nome>/
    arduino      ESP32 / UNO R4 · Arduino  arduino-cli (Library Manager + pasta do usuário)
    micropython  Pico / ESP32 · MicroPython  arquivos em /lib da placa (mpremote)

Nada aqui usa Qt: as operações demoradas recebem `log(str)` e rodam dentro
de uma thread da interface (ui/library_manager.py).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from core.paths import IDE_ROOT

BIBLIOTECAS_DIR = IDE_ROOT / "bibliotecas"
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


class ErroBiblioteca(Exception):
    """Falha com mensagem pronta para o usuário."""


# ══ Plataformas ════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Plataforma:
    id: str
    mcu: str
    linguagem: str
    arquitetura: str = ""          # arduino: "esp32" | "renesas_uno"

    @property
    def titulo(self) -> str:
        return f"{self.mcu} · {self.linguagem}"


_ESP32 = {"esp32": "ESP32", "esp32s3": "ESP32-S3", "esp32c3": "ESP32-C3"}
_PICO = {"rpi_pico": "Raspberry Pi Pico", "rpi_pico2": "Raspberry Pi Pico 2"}


def plataforma_para(board_id: str, linguagem: str) -> Plataforma | None:
    """Plataforma da placa selecionada na barra inferior (None = sem bibliotecas)."""
    python = (linguagem or "").lower().startswith("python")
    if board_id == "pic18f4550":
        return Plataforma("pic18_xc8", "PIC18F4550", "C (XC8)")
    if board_id in _ESP32:
        if python:
            return Plataforma("micropython", _ESP32[board_id], "MicroPython")
        return Plataforma("arduino", _ESP32[board_id], "Arduino (arduino-cli)", "esp32")
    if board_id == "arduino_r4_wifi":
        return Plataforma("arduino", "Arduino UNO R4 WiFi", "Arduino (arduino-cli)", "renesas_uno")
    if board_id in _PICO and python:
        return Plataforma("micropython", _PICO[board_id], "MicroPython")
    return None


# ══ Modelo de biblioteca ═══════════════════════════════════════════════════

@dataclass
class Biblioteca:
    nome: str
    descricao: str = ""
    autor: str = ""
    tags: list[str] = field(default_factory=list)
    versoes: list[str] = field(default_factory=list)   # disponíveis (mais nova por último)
    instalada: str = ""                                 # versão instalada ("" = não)
    incluir: str = ""                                   # linha para "Adicionar ao código"
    origem: str = ""                                    # "ide" | "manual" | "catalogo"
    removivel: bool = True

    @property
    def versao_recente(self) -> str:
        return self.versoes[-1] if self.versoes else ""


def _executar(cmd: list, log, timeout: int = 600) -> int:
    """Roda um comando mostrando a saída linha a linha."""
    log("$ " + " ".join(f'"{c}"' if " " in str(c) else str(c) for c in cmd))
    try:
        proc = subprocess.Popen(
            [str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW,
        )
    except FileNotFoundError:
        raise ErroBiblioteca(f"Ferramenta não encontrada: {cmd[0]}")
    for linha in iter(proc.stdout.readline, ""):
        if linha.strip():
            log(linha.rstrip())
    proc.stdout.close()
    return proc.wait(timeout=timeout)


def _extrair_zip(zip_path: Path, destino_tmp: Path) -> Path:
    """Extrai o .zip e devolve a pasta raiz da biblioteca dentro dele."""
    try:
        with zipfile.ZipFile(zip_path) as z:
            for membro in z.namelist():
                alvo = (destino_tmp / membro).resolve()
                if not str(alvo).startswith(str(destino_tmp.resolve())):
                    raise ErroBiblioteca("O .zip contém caminhos inválidos.")
            z.extractall(destino_tmp)
    except zipfile.BadZipFile:
        raise ErroBiblioteca(f"{zip_path.name} não é um .zip válido.")
    itens = [p for p in destino_tmp.iterdir() if p.name != "__MACOSX"]
    if len(itens) == 1 and itens[0].is_dir():
        return itens[0]
    return destino_tmp


def _nome_seguro(nome: str) -> str:
    nome = re.sub(r"-(main|master)$", "", nome.strip())
    nome = re.sub(r"[^A-Za-z0-9_.\-]", "_", nome)
    if not nome or nome.startswith("."):
        raise ErroBiblioteca("Nome de biblioteca inválido.")
    return nome


# ══ PIC18 · XC8 — pastas locais ════════════════════════════════════════════

class BackendXc8:
    """Bibliotecas em bibliotecas/pic18_xc8/<nome>/ — o Ctrl+R as encontra sozinho."""

    def __init__(self, raiz: Path | None = None):
        self.raiz = raiz or (BIBLIOTECAS_DIR / "pic18_xc8")

    def _ler(self, pasta: Path) -> Biblioteca:
        meta = {}
        arq = pasta / "biblioteca.json"
        if arq.is_file():
            try:
                meta = json.loads(arq.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
        headers = sorted(p.name for p in pasta.glob("*.h") if not p.stem.endswith("_dados"))
        versao = meta.get("versao") or "sem versão"
        origem = meta.get("origem", "manual")
        return Biblioteca(
            nome=meta.get("nome") or pasta.name,
            descricao=meta.get("descricao", ""),
            autor=meta.get("autor", ""),
            tags=list(meta.get("tags", [])),
            versoes=[versao],
            instalada=versao,
            incluir=meta.get("incluir") or (f'#include "{headers[0]}"' if headers else ""),
            origem=origem,
            removivel=origem != "ide",
        )

    def listar(self, log=print) -> list[Biblioteca]:
        if not self.raiz.is_dir():
            return []
        return [self._ler(p) for p in sorted(self.raiz.iterdir())
                if p.is_dir() and any(p.glob("*.h"))]

    catalogo = listar                  # PIC: tudo que existe já está disponível

    def pastas_include(self) -> list[Path]:
        if not self.raiz.is_dir():
            return []
        return [p for p in sorted(self.raiz.iterdir()) if p.is_dir() and any(p.glob("*.h"))]

    def instalar(self, bib: Biblioteca, versao: str, log=print):
        raise ErroBiblioteca("Bibliotecas do PIC já vêm instaladas na IDE.")

    def instalar_manual(self, origem: Path, log=print) -> str:
        origem = Path(origem)
        with tempfile.TemporaryDirectory() as tmp:
            pasta = _extrair_zip(origem, Path(tmp)) if origem.suffix.lower() == ".zip" else origem
            if not pasta.is_dir():
                raise ErroBiblioteca("Escolha uma pasta ou um arquivo .zip.")
            if not any(pasta.glob("*.h")):
                raise ErroBiblioteca(
                    f"'{pasta.name}' não tem nenhum arquivo .h na raiz — não parece uma biblioteca C."
                )
            nome = _nome_seguro(origem.stem if origem.suffix.lower() == ".zip" and pasta == Path(tmp) else pasta.name)
            destino = self.raiz / nome
            if destino.exists():
                raise ErroBiblioteca(f"Já existe uma biblioteca '{nome}'. Remova-a antes.")
            self.raiz.mkdir(parents=True, exist_ok=True)
            shutil.copytree(pasta, destino)
            meta_arq = destino / "biblioteca.json"
            meta = {}
            if meta_arq.is_file():
                try:
                    meta = json.loads(meta_arq.read_text(encoding="utf-8"))
                except ValueError:
                    meta = {}
            meta.update({"nome": meta.get("nome") or nome, "origem": "manual",
                         "plataforma": "pic18_xc8"})
            meta_arq.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"✓ Biblioteca '{nome}' instalada em {destino}")
        return nome

    def remover(self, bib: Biblioteca, log=print):
        if not bib.removivel:
            raise ErroBiblioteca(f"'{bib.nome}' faz parte da IDE e não pode ser removida.")
        for pasta in self.raiz.iterdir():
            if pasta.is_dir() and self._ler(pasta).nome == bib.nome:
                shutil.rmtree(pasta)
                log(f"✓ '{bib.nome}' removida.")
                return
        raise ErroBiblioteca(f"'{bib.nome}' não encontrada.")


# ══ Arduino (ESP32 / UNO R4) · arduino-cli ═════════════════════════════════

ARDUINO_SUGERIDAS = [
    "U8g2", "Adafruit SSD1306", "Adafruit GFX Library", "ArduinoJson",
    "PubSubClient", "DHT sensor library", "Adafruit NeoPixel",
]


class BackendArduino:
    def __init__(self, arquitetura: str, cli: str | None = None):
        self.arquitetura = arquitetura
        if cli is None:
            from core.uploader import _resolve_arduino_cli
            cli = _resolve_arduino_cli()
        self.cli = cli
        self.ide_raiz = BIBLIOTECAS_DIR / "arduino"

    def _exigir_cli(self):
        if not self.cli:
            raise ErroBiblioteca(
                "arduino-cli não encontrado. Instale em Ferramentas → Gerenciador de Placas."
            )

    def _json(self, *args, timeout=120):
        self._exigir_cli()
        r = subprocess.run([self.cli, *args, "--format", "json"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=_NO_WINDOW)
        if r.returncode != 0:
            raise ErroBiblioteca((r.stderr or r.stdout).strip()[:300] or "arduino-cli falhou")
        return json.loads(r.stdout or "{}")

    def _compativel(self, arquiteturas) -> bool:
        arqs = [a.strip().lower() for a in (arquiteturas or ["*"])]
        return "*" in arqs or self.arquitetura in arqs

    def pasta_usuario(self) -> Path:
        self._exigir_cli()
        r = subprocess.run([self.cli, "config", "get", "directories.user"], capture_output=True,
                           text=True, timeout=30, creationflags=_NO_WINDOW)
        base = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else \
            str(Path.home() / "Documents" / "Arduino")
        return Path(base) / "libraries"

    def _da_ide(self) -> list[tuple[Path, dict]]:
        itens = []
        if self.ide_raiz.is_dir():
            for pasta in sorted(self.ide_raiz.iterdir()):
                props = pasta / "library.properties"
                if props.is_file():
                    meta = {}
                    for linha in props.read_text(encoding="utf-8").splitlines():
                        if "=" in linha:
                            k, v = linha.split("=", 1)
                            meta[k.strip()] = v.strip()
                    itens.append((pasta, meta))
        return itens

    def listar(self, log=print) -> list[Biblioteca]:
        dados = self._json("lib", "list")
        entradas = dados.get("installed_libraries", []) if isinstance(dados, dict) else dados
        ide_nomes = {meta.get("name") for _, meta in self._da_ide()}
        libs = []
        for e in entradas or []:
            lib = e.get("library", e)
            if lib.get("location") not in (None, "user", "LIBRARY_LOCATION_USER"):
                continue
            if not self._compativel(lib.get("architectures")):
                continue
            inc = lib.get("provides_includes") or []
            nome = lib.get("name", "")
            libs.append(Biblioteca(
                nome=nome, descricao=lib.get("sentence", ""), autor=lib.get("author", ""),
                tags=[lib["category"]] if lib.get("category") else [],
                versoes=[lib.get("version", "")], instalada=lib.get("version", "?"),
                incluir=f"#include <{inc[0]}>" if inc else "",
                origem="ide" if nome in ide_nomes else "catalogo",
            ))
        return sorted(libs, key=lambda b: b.nome.lower())

    def buscar(self, termo: str, log=print, exato: bool = False) -> list[Biblioteca]:
        dados = self._json("lib", "search", termo, timeout=180)
        libs = []
        for lib in dados.get("libraries", []) or []:
            nome = lib.get("name", "")
            if exato and nome.lower() != termo.lower():
                continue
            ultima = lib.get("latest") or {}
            if not self._compativel(ultima.get("architectures")):
                continue
            versoes = lib.get("available_versions") or list((lib.get("releases") or {}).keys())
            inc = ultima.get("provides_includes") or []
            libs.append(Biblioteca(
                nome=nome, descricao=ultima.get("sentence", ""), autor=ultima.get("author", ""),
                tags=[ultima["category"]] if ultima.get("category") else [],
                versoes=_ordenar_versoes(versoes), incluir=f"#include <{inc[0]}>" if inc else "",
                origem="catalogo",
            ))
        return libs

    def catalogo(self, log=print) -> list[Biblioteca]:
        """Bibliotecas da IDE + sugeridas (com versões do índice) + instaladas."""
        instaladas = {b.nome: b for b in self.listar(log)}
        libs: list[Biblioteca] = []
        for pasta, meta in self._da_ide():
            if not self._compativel(meta.get("architectures", "*").split(",")):
                continue
            nome = meta.get("name", pasta.name)
            libs.append(Biblioteca(
                nome=nome, descricao=meta.get("sentence", ""), autor=meta.get("author", ""),
                tags=["Alpha IDE", meta.get("category", "")], versoes=[meta.get("version", "")],
                instalada=instaladas.get(nome, Biblioteca(nome)).instalada,
                incluir=f"#include <{meta.get('includes', nome + '.h').split(',')[0]}>",
                origem="ide",
            ))
        for nome in ARDUINO_SUGERIDAS:
            try:
                achadas = self.buscar(nome, log, exato=True)
            except ErroBiblioteca as exc:
                log(f"Busca '{nome}' falhou: {exc}")
                continue
            for b in achadas:
                b.instalada = instaladas.get(b.nome, Biblioteca(b.nome)).instalada
                libs.append(b)
        return libs

    def instalar(self, bib: Biblioteca, versao: str, log=print):
        self._exigir_cli()
        if bib.origem == "ide":
            for pasta, meta in self._da_ide():
                if meta.get("name") == bib.nome:
                    destino = self.pasta_usuario() / pasta.name
                    if destino.exists():
                        shutil.rmtree(destino)
                    shutil.copytree(pasta, destino)
                    log(f"✓ {bib.nome} {meta.get('version', '')} instalada em {destino}")
                    return
        alvo = f"{bib.nome}@{versao}" if versao else bib.nome
        if _executar([self.cli, "lib", "install", alvo], log) != 0:
            raise ErroBiblioteca(f"Falha ao instalar {alvo}.")

    def instalar_manual(self, origem: Path, log=print) -> str:
        origem = Path(origem)
        with tempfile.TemporaryDirectory() as tmp:
            pasta = _extrair_zip(origem, Path(tmp)) if origem.suffix.lower() == ".zip" else origem
            if not pasta.is_dir():
                raise ErroBiblioteca("Escolha uma pasta ou um arquivo .zip.")
            tem_codigo = any(pasta.glob("*.h")) or any((pasta / "src").glob("*.h"))
            if not tem_codigo:
                raise ErroBiblioteca(
                    f"'{pasta.name}' não tem library.properties nem .h — não parece uma biblioteca Arduino."
                )
            nome = _nome_seguro(origem.stem if pasta == Path(tmp) else pasta.name)
            destino = self.pasta_usuario() / nome
            if destino.exists():
                raise ErroBiblioteca(f"Já existe '{nome}' em {destino.parent}. Remova-a antes.")
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(pasta, destino)
        log(f"✓ Biblioteca '{nome}' instalada em {destino}")
        return nome

    def remover(self, bib: Biblioteca, log=print):
        if _executar([self.cli, "lib", "uninstall", bib.nome], log) != 0:
            raise ErroBiblioteca(f"Falha ao remover {bib.nome}.")


def _ordenar_versoes(versoes: list[str]) -> list[str]:
    def chave(v):
        return [int(p) if p.isdigit() else -1 for p in re.split(r"[.\-+]", v)]
    try:
        return sorted(versoes, key=chave)
    except TypeError:
        return list(versoes)


# ══ MicroPython · /lib da placa via mpremote ═══════════════════════════════

MICROPYTHON_LIB = [
    ("umqtt.simple", "Cliente MQTT simples", ["iot", "mqtt"]),
    ("umqtt.robust", "Cliente MQTT com reconexão automática", ["iot", "mqtt"]),
    ("requests", "Cliente HTTP (GET/POST)", ["wifi", "http"]),
    ("aioble", "Bluetooth Low Energy assíncrono (ESP32, Pico W)", ["ble"]),
    ("sdcard", "Cartão SD via SPI", ["armazenamento", "spi"]),
    ("logging", "Log no estilo do Python", ["dev"]),
]

_LISTAR_LIB = (
    "import os\n"
    "def w(p):\n"
    " try:\n"
    "  for e in os.ilistdir(p):\n"
    "   q=p+'/'+e[0]\n"
    "   print('F:'+q) if e[1]!=0x4000 else w(q)\n"
    " except OSError:\n"
    "  pass\n"
    "w('/lib')\n"
)

_REMOVER = (
    "import os\n"
    "def rm(p):\n"
    " try:\n"
    "  if os.stat(p)[0]&0x4000:\n"
    "   for e in os.ilistdir(p): rm(p+'/'+e[0])\n"
    "   os.rmdir(p)\n"
    "  else:\n"
    "   os.remove(p)\n"
    "  print('removido', p)\n"
    " except OSError:\n"
    "  pass\n"
)


class BackendMicroPython:
    def __init__(self, porta: str, mpremote: str | None = None, liberar_porta=None):
        self.porta = porta
        if mpremote is None:
            from core.uploader import _resolve_pip_tool
            mpremote = _resolve_pip_tool("mpremote")
        self.mpremote = mpremote
        self.ide_raiz = BIBLIOTECAS_DIR / "micropython"
        self._liberar_porta = liberar_porta

    def _base(self) -> list:
        if not self.mpremote:
            raise ErroBiblioteca("mpremote não instalado (Ferramentas → Gerenciador de Placas).")
        if not self.porta:
            raise ErroBiblioteca("Conecte a placa: bibliotecas MicroPython ficam dentro dela (/lib).")
        if self._liberar_porta:
            self._liberar_porta(self.porta)
        return [self.mpremote, "connect", self.porta]

    def _arquivos_lib(self, log) -> set[str]:
        cmd = self._base() + ["exec", _LISTAR_LIB]
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60,
                           creationflags=_NO_WINDOW)
        if r.returncode != 0:
            raise ErroBiblioteca(f"Não foi possível ler /lib da placa: {(r.stderr or r.stdout).strip()[:200]}")
        return {l[2:].strip() for l in r.stdout.splitlines() if l.startswith("F:")}

    @staticmethod
    def _modulo_instalado(nome: str, arquivos: set[str]) -> bool:
        base = "/lib/" + nome.replace(".", "/")
        return any(a.startswith(base + "/") or a.rsplit(".", 1)[0] == base for a in arquivos)

    def _da_ide(self) -> list[tuple[Path, dict]]:
        itens = []
        if self.ide_raiz.is_dir():
            for pasta in sorted(self.ide_raiz.iterdir()):
                arq = pasta / "biblioteca.json"
                if arq.is_file():
                    try:
                        itens.append((pasta, json.loads(arq.read_text(encoding="utf-8"))))
                    except ValueError:
                        pass
        return itens

    def catalogo(self, log=print) -> list[Biblioteca]:
        try:
            arquivos = self._arquivos_lib(log)
        except ErroBiblioteca as exc:
            log(str(exc))
            arquivos = None
        libs = []
        for pasta, meta in self._da_ide():
            nome = meta.get("nome", pasta.name)
            libs.append(Biblioteca(
                nome=nome, descricao=meta.get("descricao", ""), autor=meta.get("autor", ""),
                tags=["Alpha IDE", *meta.get("tags", [])], versoes=[meta.get("versao", "")],
                instalada=(meta.get("versao", "?") if arquivos is not None
                           and self._modulo_instalado(nome, arquivos) else ""),
                incluir=meta.get("importar", f"import {nome}"), origem="ide",
            ))
        for nome, desc, tags in MICROPYTHON_LIB:
            libs.append(Biblioteca(
                nome=nome, descricao=desc, autor="micropython-lib", tags=tags,
                versoes=["mais recente"],
                instalada=("instalada" if arquivos is not None
                           and self._modulo_instalado(nome, arquivos) else ""),
                incluir=f"import {nome}", origem="catalogo",
            ))
        return libs

    def listar(self, log=print) -> list[Biblioteca]:
        arquivos = self._arquivos_lib(log)
        conhecidas = [b for b in self.catalogo(log) if b.instalada]
        cobertos = {"/lib/" + b.nome.replace(".", "/") for b in conhecidas}
        extras = set()
        for a in arquivos:
            topo = a.split("/")[2] if a.count("/") >= 2 else ""
            nome = topo.rsplit(".", 1)[0] if "." in topo and a.count("/") == 2 else topo
            if nome and not any(c.startswith("/lib/" + nome) for c in cobertos) \
                    and not nome.endswith("_dados"):
                extras.add(nome)
        for nome in sorted(extras):
            conhecidas.append(Biblioteca(nome=nome, descricao="Instalada manualmente na placa",
                                         versoes=["—"], instalada="—",
                                         incluir=f"import {nome}", origem="manual"))
        return conhecidas

    def instalar(self, bib: Biblioteca, versao: str, log=print):
        base = self._base()
        if bib.origem == "ide":
            for pasta, meta in self._da_ide():
                if meta.get("nome") == bib.nome:
                    arqs = [str(pasta / a) for a in meta.get("arquivos", [])] or \
                        [str(p) for p in pasta.glob("*.py")]
                    cmd = base + ["exec", "import os\ntry: os.mkdir('/lib')\nexcept OSError: pass",
                                  "+", "fs", "cp", *arqs, ":/lib/"]
                    if _executar(cmd, log) != 0:
                        raise ErroBiblioteca(f"Falha ao copiar {bib.nome} para a placa.")
                    return
        if _executar(base + ["mip", "install", bib.nome], log) != 0:
            raise ErroBiblioteca(f"Falha ao instalar {bib.nome} (a placa precisa de acesso ao PC/USB).")

    def instalar_manual(self, origem: Path | list, log=print) -> str:
        base = self._base()
        itens = [Path(p) for p in (origem if isinstance(origem, list) else [origem])]
        if not itens:
            raise ErroBiblioteca("Nenhum arquivo escolhido.")
        for p in itens:
            if not p.exists():
                raise ErroBiblioteca(f"{p} não existe.")
            if p.is_file() and p.suffix.lower() not in (".py", ".mpy"):
                raise ErroBiblioteca(f"{p.name}: use arquivos .py ou .mpy.")
        preparar = ["exec", "import os\ntry: os.mkdir('/lib')\nexcept OSError: pass", "+"]
        arquivos = [str(p) for p in itens if p.is_file()]
        pastas = [str(p) for p in itens if p.is_dir()]
        cmd = base + preparar
        if arquivos:
            cmd += ["fs", "cp", *arquivos, ":/lib/"]
        for i, pasta in enumerate(pastas):
            if arquivos or i:
                cmd += ["+"]
            cmd += ["fs", "cp", "-r", pasta, ":/lib/"]
        if _executar(cmd, log) != 0:
            raise ErroBiblioteca("Falha ao copiar para a placa.")
        nomes = ", ".join(p.stem for p in itens)
        log(f"✓ Copiado para /lib: {nomes}")
        return nomes

    def remover(self, bib: Biblioteca, log=print):
        base = self._base()
        caminho = "/lib/" + bib.nome.replace(".", "/")
        alvos = [caminho, caminho + ".py", caminho + ".mpy"]
        if bib.origem == "ide":
            for pasta, meta in self._da_ide():
                if meta.get("nome") == bib.nome:
                    alvos = ["/lib/" + a for a in meta.get("arquivos", [])] or alvos
        script = _REMOVER + "".join(f"rm({a!r})\n" for a in alvos)
        if _executar(base + ["exec", script], log) != 0:
            raise ErroBiblioteca(f"Falha ao remover {bib.nome}.")


def backend_para(plataforma: Plataforma, porta: str = "", liberar_porta=None):
    if plataforma.id == "pic18_xc8":
        return BackendXc8()
    if plataforma.id == "arduino":
        return BackendArduino(plataforma.arquitetura)
    if plataforma.id == "micropython":
        return BackendMicroPython(porta, liberar_porta=liberar_porta)
    raise ErroBiblioteca(f"Plataforma sem bibliotecas: {plataforma.titulo}")
