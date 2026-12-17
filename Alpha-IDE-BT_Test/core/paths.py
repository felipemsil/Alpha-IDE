"""
core/paths.py — Caminhos canônicos da IDE.

Fonte única de verdade para onde ficam os projetos e outros
diretórios da IDE. Importar daqui; nunca hardcodar ~/programas
ou outros caminhos fora deste módulo.
"""

import os
import sys
from pathlib import Path

# Raiz da IDE (pasta onde main.py está)
IDE_ROOT = Path(__file__).parent.parent


def app_dir() -> str:
    """Retorna o diretório raiz da IDE — funciona no fonte e no PyInstaller."""
    return str(getattr(sys, "_MEIPASS", IDE_ROOT))


def icon_path() -> str:
    """Retorna o caminho absoluto para assets/icone.ico."""
    return os.path.join(app_dir(), "assets", "icone.ico")


def projects_root() -> Path:
    """Retorna <ide>/projetos/, criando a pasta se necessário."""
    p = IDE_ROOT / "projetos"
    p.mkdir(parents=True, exist_ok=True)
    return p
