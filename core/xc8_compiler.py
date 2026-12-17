"""
core/xc8_compiler.py — Compilação em QThread separada.

CompilerThread é genérico (XC8, gcc, arduino-cli, py_compile) — nenhum
compilador roda na thread da UI. Xc8CompilerThread mantém a API original.
"""
import subprocess
import sys

from PyQt6.QtCore import QThread, pyqtSignal


class CompilerThread(QThread):
    """
    Executa um comando de compilação em thread separada para não bloquear a UI.

    Sinais:
        log_line(str, str)         — (mensagem, level) para o terminal
        error_line(str)            — linhas de erro para aba Erros (log_error_parsed)
        finished_compile(int, str) — (returncode, output_path_str)
    """

    log_line         = pyqtSignal(str, str)
    error_line       = pyqtSignal(str)
    finished_compile = pyqtSignal(int, str)

    def __init__(self, cmd: list, cwd: str | None, output_path: str = "",
                 tool: str = "Compilador", timeout: int = 120, parent=None,
                 hide_line=None):
        super().__init__(parent)
        # hide_line(linha) -> True para omitir avisos irrelevantes do log
        self._hide_line = hide_line
        self._cmd         = cmd
        self._cwd         = cwd
        self._output_path = output_path
        self._tool        = tool
        self._timeout     = timeout

    def run(self):
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            result = subprocess.run(
                self._cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout,
                cwd=self._cwd,
                creationflags=flags,
            )
            stdout = self._filter((result.stdout or "").strip())
            stderr = self._filter((result.stderr or "").strip())
            if result.returncode == 0:
                for line in stdout.splitlines():
                    if line.strip():
                        self.log_line.emit(line, "muted")
                # Warnings chegam em stderr mesmo com sucesso
                for line in stderr.splitlines():
                    if line.strip():
                        self.log_line.emit(line, "warn")
            else:
                # Alguns compiladores (XC8, arduino-cli) escrevem erros em stdout
                output = "\n".join(s for s in (stderr, stdout) if s)
                if not output:
                    self.log_line.emit(
                        f"{self._tool} falhou (código {result.returncode}).", "err"
                    )
                for line in output.splitlines():
                    if line.strip():
                        self.log_line.emit(line, "err")
                        self.error_line.emit(line)
            self.finished_compile.emit(result.returncode, self._output_path)
        except subprocess.TimeoutExpired:
            self.log_line.emit(
                f"Timeout de compilação {self._tool} (>{self._timeout}s).", "err"
            )
            self.finished_compile.emit(-1, "")
        except FileNotFoundError:
            self.log_line.emit(
                f"{self._tool} não pôde ser executado: {self._cmd[0]}", "err"
            )
            self.finished_compile.emit(-1, "")
        except Exception as exc:
            self.log_line.emit(f"Erro na compilação: {exc}", "err")
            self.finished_compile.emit(-1, "")

    def _filter(self, text: str) -> str:
        if not self._hide_line:
            return text
        return "\n".join(l for l in text.splitlines() if not self._hide_line(l))


class Xc8CompilerThread(CompilerThread):
    """Compilação XC8 — mantém a assinatura original (cmd, cwd, hex_path)."""

    def __init__(self, cmd: list, cwd: str, hex_path: str, parent=None):
        super().__init__(cmd, cwd, hex_path, tool="XC8", timeout=120, parent=parent)
