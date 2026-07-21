"""
Orange Pi 4 Pro — GPIO IDE
Ponto de entrada da aplicação.

Instalação:
    pip install PyQt6

Execução:
    python main.py
"""

import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont
from ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Orange Pi 4 Pro — GPIO IDE")
    app.setOrganizationName("OrangePi GPIO IDE")

    # Fonte padrão do sistema
    font = QFont()
    font.setPointSize(10)
    app.setFont(font)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
