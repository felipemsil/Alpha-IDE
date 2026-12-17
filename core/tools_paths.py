"""
core/tools_paths.py — Caminhos fixos das ferramentas pip da IDE.

A IDE mantém uma venv própria em:
  Windows : %LOCALAPPDATA%\\AlphaIDE\\tools_venv\\
  Linux   : ~/.local/share/AlphaIDE/tools_venv/

mpremote, esptool, black e pyflakes são SEMPRE instalados e executados
a partir dessa venv — caminho 100% determinístico, sem depender de onde
o pip do sistema ou sys.executable decidiram colocar os pacotes.
"""

import os
import sys
from pathlib import Path


def _venv_root() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    else:
        base = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
    return Path(base) / "AlphaIDE" / "tools_venv"


def _scripts(root: Path) -> Path:
    return root / ("Scripts" if sys.platform == "win32" else "bin")


def _exe(name: str) -> str:
    return name + (".exe" if sys.platform == "win32" else "")


TOOLS_VENV: Path = _venv_root()
_BIN: Path = _scripts(TOOLS_VENV)

VENV_PIP:    Path = _BIN / _exe("pip")
VENV_PYTHON: Path = _BIN / _exe("python")

MPREMOTE: Path = _BIN / _exe("mpremote")
ESPTOOL:  Path = _BIN / _exe("esptool")
BLACK:    Path = _BIN / _exe("black")
PYFLAKES: Path = _BIN / _exe("pyflakes")


def tool_path(name: str) -> Path:
    """Caminho fixo de qualquer ferramenta pip na venv da IDE."""
    return _BIN / _exe(name)


def ensure_venv() -> bool:
    """
    Garante que a venv de ferramentas existe e tem pip.
    Cria se necessário — seguro chamar várias vezes (fast-path se já existe).
    Retorna True se a venv está pronta para uso.
    """
    if TOOLS_VENV.exists() and VENV_PIP.exists():
        return True
    try:
        import venv as _venv
        TOOLS_VENV.parent.mkdir(parents=True, exist_ok=True)
        _venv.create(str(TOOLS_VENV), with_pip=True)
        return VENV_PIP.exists()
    except Exception:
        return False
