"""
core/xc8_sources.py — Descobre os .c que precisam compilar junto com o arquivo ativo.

Regra (igual às bibliotecas do Arduino): para cada `#include "nome.h"`
encontrado na pasta do fonte ou nas pastas de biblioteca, se existir
`nome.c` ao lado do .h, ele entra na compilação — e seus próprios
#include são seguidos também.
"""
from __future__ import annotations

import re
from pathlib import Path

_INCLUDE_RE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*"([^"]+)"', re.M)


def pic18_library_dirs() -> list[Path]:
    """Pastas das bibliotecas PIC18 instaladas (passadas ao XC8 com -I)."""
    from core.libraries import BackendXc8
    return BackendXc8().pastas_include()


def collect_sources(src: Path, include_dirs: list[Path]) -> list[Path]:
    """Retorna [src, bibliotecas .c necessárias...] sem duplicatas."""
    src = Path(src)
    sources = [src]
    seen_files = {src.resolve()}
    queue = [src]
    while queue:
        current = queue.pop(0)
        try:
            text = current.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for name in _INCLUDE_RE.findall(text):
            header = None
            for base in [current.parent, *include_dirs]:
                cand = base / name
                if cand.is_file():
                    header = cand
                    break
            if header is None:
                continue
            key = header.resolve()
            if key not in seen_files:
                seen_files.add(key)
                queue.append(header)
            impl = header.with_suffix(".c")
            if impl.is_file() and impl.resolve() not in seen_files:
                seen_files.add(impl.resolve())
                sources.append(impl)
                queue.append(impl)
    return sources
