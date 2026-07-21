"""
core/formatter.py — Autoformatação com black e análise estática com pyflakes.
Ambos chamados via subprocess — sem importação direta (evita conflitos de versão).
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
    try:
        result = subprocess.run(
            [sys.executable, "-m", "black", "--quiet", "--line-length", "88", "-"],
            input=source,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return result.stdout, None
        return source, result.stderr.strip()
    except FileNotFoundError:
        return source, "black não instalado. Execute: pip install black"
    except subprocess.TimeoutExpired:
        return source, "Timeout na formatação (>10s)"


def lint_with_pyflakes(source: str, filename: str = "<stdin>") -> list[dict]:
    """
    Analisa com pyflakes via arquivo temporário.
    Retorna lista de: {"line": int, "col": int, "msg": str, "severity": "warn"|"err"}
    """
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as f:
            f.write(source)
            tmp = f.name

        result = subprocess.run(
            [sys.executable, "-m", "pyflakes", tmp],
            capture_output=True, text=True, timeout=10,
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

    except FileNotFoundError:
        return [{"line": 0, "col": 0,
                 "msg": "pyflakes não instalado. pip install pyflakes",
                 "severity": "warn"}]
    except subprocess.TimeoutExpired:
        return [{"line": 0, "col": 0, "msg": "Timeout no linting", "severity": "warn"}]


def check_black_available() -> bool:
    try:
        subprocess.run(
            [sys.executable, "-m", "black", "--version"],
            capture_output=True, timeout=3,
        )
        return True
    except Exception:
        return False


def check_pyflakes_available() -> bool:
    try:
        subprocess.run(
            [sys.executable, "-m", "pyflakes", "--version"],
            capture_output=True, timeout=3,
        )
        return True
    except Exception:
        return False
