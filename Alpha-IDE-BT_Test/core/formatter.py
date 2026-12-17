"""
core/formatter.py — Autoformatação com black e análise estática com pyflakes.
Ambos executados a partir da venv de ferramentas da IDE (core/tools_paths.py).
"""

import subprocess
import sys
import tempfile
from pathlib import Path


def format_with_black(source: str) -> tuple[str, str | None]:
    """
    Formata código Python via stdin → stdout.
    Retorna (código_formatado, erro_ou_None).
    """
    from core.tools_paths import BLACK
    if not BLACK.exists():
        return source, (
            "black não instalado. "
            "Abra Ferramentas → Gerenciador de Placas e instale 'black (formatador Python)'."
        )
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        result = subprocess.run(
            [str(BLACK), "--quiet", "--line-length", "88", "-"],
            input=source, capture_output=True, text=True,
            timeout=10, creationflags=flags,
        )
        if result.returncode == 0:
            return result.stdout, None
        return source, result.stderr.strip()
    except subprocess.TimeoutExpired:
        return source, "Timeout na formatação (>10s)"


def lint_with_pyflakes(source: str, filename: str = "<stdin>") -> list[dict]:
    """
    Analisa com pyflakes via arquivo temporário.
    Retorna lista de: {"line": int, "col": int, "msg": str, "severity": "warn"|"err"}
    """
    from core.tools_paths import PYFLAKES
    if not PYFLAKES.exists():
        return [{"line": 0, "col": 0,
                 "msg": "pyflakes não instalado. Abra Ferramentas → Gerenciador de Placas.",
                 "severity": "warn"}]
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as f:
            f.write(source)
            tmp = f.name

        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        result = subprocess.run(
            [str(PYFLAKES), tmp],
            capture_output=True, text=True, timeout=10, creationflags=flags,
        )
        Path(tmp).unlink(missing_ok=True)

        issues = []
        for line in (result.stdout + result.stderr).splitlines():
            parts = line.split(":")
            if len(parts) >= 3:
                try:
                    ln  = int(parts[1].strip())
                    msg = ":".join(parts[3:]).strip() if len(parts) > 3 else parts[2].strip()
                    sev = "err" if "undefined" in msg.lower() else "warn"
                    issues.append({"line": ln, "col": 0, "msg": msg, "severity": sev})
                except (ValueError, IndexError):
                    pass
        return issues

    except subprocess.TimeoutExpired:
        return [{"line": 0, "col": 0, "msg": "Timeout no linting", "severity": "warn"}]


def check_black_available() -> bool:
    from core.tools_paths import BLACK
    return BLACK.exists()


def check_pyflakes_available() -> bool:
    from core.tools_paths import PYFLAKES
    return PYFLAKES.exists()
