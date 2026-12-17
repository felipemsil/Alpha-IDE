"""
Alpha IDE — Ponto de entrada da aplicação.

Instalação:
    pip install PyQt6

Execução:
    python main.py
"""

import sys
import traceback
from datetime import datetime

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont, QIcon
from ui.main_window import MainWindow
from core.paths import icon_path, IDE_ROOT


def _install_excepthook(get_window):
    """
    Sem um sys.excepthook próprio, o PyQt6 aborta o processo inteiro em
    qualquer exceção não tratada dentro de um slot — perdendo o trabalho
    não salvo. Aqui a exceção é registrada em alpha_ide_errors.log e
    mostrada no Terminal, e a IDE continua rodando.
    """
    log_path = IDE_ROOT / "alpha_ide_errors.log"

    def _hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        sys.__stderr__.write(text)
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}")
        except OSError:
            pass
        window = get_window()
        if window is not None:
            try:
                window._bottom.log(
                    f"Erro interno: {exc_type.__name__}: {exc} "
                    f"(detalhes em {log_path.name})", "err"
                )
            except Exception:
                pass

    sys.excepthook = _hook


def main():
    # Faz a taskbar do Windows usar nosso ícone em vez do do Python
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AlphaIDE.App")
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("Alpha IDE")
    app.setOrganizationName("Alpha IDE")
    app.setWindowIcon(QIcon(icon_path()))

    # Fonte padrão do sistema
    font = QFont()
    font.setPointSize(10)
    app.setFont(font)

    holder: dict = {}
    _install_excepthook(lambda: holder.get("window"))

    window = MainWindow()
    holder["window"] = window
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
