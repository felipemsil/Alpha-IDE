"""
ui/settings_dialog.py — Diálogo de configurações com 4 abas.
Lê e escreve em QSettings("OrangePiGPIO", "IDE").
"""

import subprocess
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QSpinBox, QComboBox, QCheckBox,
    QPushButton, QTabWidget, QGroupBox, QFileDialog
)
from PyQt6.QtCore import Qt, QSettings


class SettingsDialog(QDialog):
    """
    Diálogo de configurações com 4 abas: Conexão SSH, Serial, Editor, Projeto.
    Visual: dark, fundo #1e1e1e, aba ativa com borda laranja.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações — Orange Pi 4 Pro IDE")
        self.setFixedSize(520, 400)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.WindowCloseButtonHint
        )
        self.setStyleSheet("""
            QDialog   { background: #1e1e1e; color: #ccc; }
            QLabel    { font-size: 12px; color: #aaa; }
            QLineEdit, QSpinBox, QComboBox {
                background: #111; color: #ddd; border: 1px solid #444;
                border-radius: 4px; padding: 4px 8px; font-size: 12px;
            }
            QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
                border-color: #e8720c;
            }
            QGroupBox {
                color: #888; font-size: 11px; border: 1px solid #2a2a2a;
                border-radius: 4px; margin-top: 8px; padding-top: 8px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 8px; }
        """)
        self._s = QSettings("OrangePiGPIO", "IDE")
        self._build_ui()
        self._load()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabeçalho
        head = QWidget()
        head.setFixedHeight(40)
        head.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(16, 0, 16, 0)
        title = QLabel("Configurações")
        title.setStyleSheet("color:#ddd; font-size:14px;")
        hl.addWidget(title)
        root.addWidget(head)

        # QTabWidget customizado
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet("""
            QTabWidget::pane  { border: none; background: #1e1e1e; }
            QTabBar::tab {
                background: #141414; color: #666; padding: 8px 18px;
                border-top: 2px solid transparent; font-size: 12px;
            }
            QTabBar::tab:selected {
                color: #ddd; border-top: 2px solid #e8720c; background: #1e1e1e;
            }
            QTabBar::tab:hover { color: #aaa; }
        """)
        self._tabs.addTab(self._tab_connection(), "Conexão SSH")
        self._tabs.addTab(self._tab_serial(),     "Serial")
        self._tabs.addTab(self._tab_editor(),     "Editor")
        self._tabs.addTab(self._tab_project(),    "Projeto")
        root.addWidget(self._tabs, 1)

        # Rodapé
        foot = QWidget()
        foot.setFixedHeight(48)
        foot.setStyleSheet("background:#111; border-top:1px solid #2a2a2a;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(16, 8, 16, 8)
        fl.setSpacing(8)
        fl.addStretch(1)

        btn_cancel = QPushButton("Cancelar")
        btn_cancel.setStyleSheet(
            "QPushButton{background:#2a2a2a;color:#888;border:none;"
            "border-radius:4px;padding:4px 14px;}"
            "QPushButton:hover{background:#333;color:#ccc;}"
        )
        btn_cancel.clicked.connect(self.reject)

        btn_apply = QPushButton("Aplicar")
        btn_apply.setStyleSheet(
            "QPushButton{background:#1a3a1a;color:#6dba6d;"
            "border:none;border-radius:4px;padding:4px 14px;}"
            "QPushButton:hover{background:#1e4a1e;}"
        )
        btn_apply.clicked.connect(self._save)

        btn_ok = QPushButton("OK")
        btn_ok.setStyleSheet(
            "QPushButton{background:#4f1616;color:#ffccc0;"
            "border:none;border-radius:4px;padding:4px 14px;}"
            "QPushButton:hover{background:#6a1e1e;}"
        )
        btn_ok.clicked.connect(self._ok)

        fl.addWidget(btn_cancel)
        fl.addWidget(btn_apply)
        fl.addWidget(btn_ok)
        root.addWidget(foot)

    # ── Aba Conexão SSH ───────────────────────────────────────────────────────
    def _tab_connection(self) -> QWidget:
        outer = QWidget()
        root = QVBoxLayout(outer)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        form_w = QWidget()
        lay = QFormLayout(form_w)
        lay.setContentsMargins(16, 16, 16, 8)
        lay.setSpacing(12)
        lay.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self._ssh_host = QLineEdit()
        self._ssh_host.setPlaceholderText("192.168.1.42")
        self._ssh_user = QLineEdit()
        self._ssh_user.setPlaceholderText("orangepi")
        self._ssh_port = QSpinBox()
        self._ssh_port.setRange(1, 65535)
        self._ssh_port.setValue(22)
        self._ssh_dir = QLineEdit()
        self._ssh_dir.setPlaceholderText("/home/orangepi/")

        btn_test = QPushButton("Testar conexão SSH")
        btn_test.setStyleSheet(
            "QPushButton{background:#1a2a3a;color:#5aaaee;"
            "border:1px solid #2a4a6a;border-radius:4px;"
            "padding:4px 12px;font-size:11px;}"
            "QPushButton:hover{background:#1e3a4a;}"
        )
        btn_test.clicked.connect(self._test_ssh)

        self._ssh_test_result = QLabel("")
        self._ssh_test_result.setStyleSheet("font-size:11px;")

        lay.addRow("Host:",        self._ssh_host)
        lay.addRow("Usuário:",     self._ssh_user)
        lay.addRow("Porta:",       self._ssh_port)
        lay.addRow("Dir. remoto:", self._ssh_dir)
        lay.addRow("",             btn_test)
        lay.addRow("",             self._ssh_test_result)

        grp = QGroupBox("Dica")
        grp_lay = QVBoxLayout(grp)
        tip = QLabel(
            "Configure a autenticação por chave SSH:\n"
            "  ssh-keygen -t ed25519\n"
            "  ssh-copy-id orangepi@<host>"
        )
        tip.setStyleSheet("color:#555; font-size:10px; font-family: monospace;")
        grp_lay.addWidget(tip)

        root.addWidget(form_w)
        root.addWidget(grp)
        root.addStretch(1)
        return outer

    # ── Aba Serial ────────────────────────────────────────────────────────────
    def _tab_serial(self) -> QWidget:
        w = QWidget()
        lay = QFormLayout(w)
        lay.setContentsMargins(16, 16, 16, 8)
        lay.setSpacing(12)
        lay.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self._ser_port = QLineEdit()
        self._ser_port.setPlaceholderText("/dev/ttyUSB0")

        self._ser_baud = QComboBox()
        self._ser_baud.addItems(
            ["9600", "19200", "38400", "57600", "115200", "230400", "460800"]
        )

        self._ser_nl = QComboBox()
        self._ser_nl.addItems(
            ["\\n (LF)", "\\r\\n (CRLF)", "\\r (CR)", "Nenhum"]
        )

        self._ser_echo = QCheckBox("Exibir dados enviados no monitor")
        self._ser_echo.setStyleSheet("color:#aaa;")

        self._ser_hex = QCheckBox("Modo hexadecimal (exibir bytes em hex)")
        self._ser_hex.setStyleSheet("color:#aaa;")

        lay.addRow("Porta:",      self._ser_port)
        lay.addRow("Baud rate:",  self._ser_baud)
        lay.addRow("Nova linha:", self._ser_nl)
        lay.addRow("",            self._ser_echo)
        lay.addRow("",            self._ser_hex)
        return w

    # ── Aba Editor ────────────────────────────────────────────────────────────
    def _tab_editor(self) -> QWidget:
        w = QWidget()
        lay = QFormLayout(w)
        lay.setContentsMargins(16, 16, 16, 8)
        lay.setSpacing(12)
        lay.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self._ed_fontsize = QSpinBox()
        self._ed_fontsize.setRange(8, 24)
        self._ed_fontsize.setValue(12)

        self._ed_tabsize = QSpinBox()
        self._ed_tabsize.setRange(2, 8)
        self._ed_tabsize.setValue(4)

        self._ed_autosave = QSpinBox()
        self._ed_autosave.setRange(1, 60)
        self._ed_autosave.setValue(10)
        self._ed_autosave.setSuffix(" min")

        self._ed_autowrap = QCheckBox("Quebra de linha automática")
        self._ed_autowrap.setStyleSheet("color:#aaa;")

        self._ed_linenum = QCheckBox("Mostrar números de linha")
        self._ed_linenum.setChecked(True)
        self._ed_linenum.setStyleSheet("color:#aaa;")

        self._ed_autopair = QCheckBox("Auto-fechamento de pares ( [ { \" '")
        self._ed_autopair.setChecked(True)
        self._ed_autopair.setStyleSheet("color:#aaa;")

        lay.addRow("Tamanho da fonte:", self._ed_fontsize)
        lay.addRow("Tamanho do Tab:",   self._ed_tabsize)
        lay.addRow("Autosave a cada:",  self._ed_autosave)
        lay.addRow("",                  self._ed_autowrap)
        lay.addRow("",                  self._ed_linenum)
        lay.addRow("",                  self._ed_autopair)
        return w

    # ── Aba Projeto ───────────────────────────────────────────────────────────
    def _tab_project(self) -> QWidget:
        w = QWidget()
        lay = QFormLayout(w)
        lay.setContentsMargins(16, 16, 16, 8)
        lay.setSpacing(12)
        lay.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self._proj_dir = QLineEdit()

        btn_browse = QPushButton("...")
        btn_browse.setFixedWidth(32)
        btn_browse.setStyleSheet(
            "QPushButton{background:#2a2a2a;color:#aaa;border:none;"
            "border-radius:3px;padding:2px 4px;}"
            "QPushButton:hover{background:#333;color:#fff;}"
        )
        btn_browse.clicked.connect(self._browse_project_dir)

        dir_row = QWidget()
        dir_lay = QHBoxLayout(dir_row)
        dir_lay.setContentsMargins(0, 0, 0, 0)
        dir_lay.setSpacing(4)
        dir_lay.addWidget(self._proj_dir)
        dir_lay.addWidget(btn_browse)

        self._proj_venv = QLineEdit()
        self._proj_venv.setPlaceholderText("(opcional) caminho do venv")

        self._proj_sudo = QCheckBox("Usar sudo ao executar scripts")
        self._proj_sudo.setChecked(True)
        self._proj_sudo.setStyleSheet("color:#aaa;")

        lay.addRow("Diretório do projeto:", dir_row)
        lay.addRow("Virtualenv:",           self._proj_venv)
        lay.addRow("",                      self._proj_sudo)
        return w

    # ── Carregar / Salvar ─────────────────────────────────────────────────────
    def _load(self):
        s = self._s
        self._ssh_host.setText(s.value("ssh/host", "192.168.1.42"))
        self._ssh_user.setText(s.value("ssh/user", "orangepi"))
        self._ssh_port.setValue(int(s.value("ssh/port", 22)))
        self._ssh_dir.setText(s.value("ssh/remote_dir", "/home/orangepi/"))

        self._ser_port.setText(s.value("serial/port", "/dev/ttyUSB0"))
        baud_idx = self._ser_baud.findText(str(s.value("serial/baud", 115200)))
        if baud_idx >= 0:
            self._ser_baud.setCurrentIndex(baud_idx)

        self._ed_fontsize.setValue(int(s.value("editor/font_size", 12)))
        self._ed_tabsize.setValue(int(s.value("editor/tab_size", 4)))
        self._ed_autosave.setValue(int(s.value("editor/autosave_min", 10)))

        self._proj_dir.setText(
            s.value("project_dir", str(Path.home() / "orangepi_gpio_project"))
        )
        sudo_val = s.value("project/use_sudo", True)
        self._proj_sudo.setChecked(
            sudo_val if isinstance(sudo_val, bool) else sudo_val == "true"
        )

    def _save(self):
        s = self._s
        s.setValue("ssh/host",       self._ssh_host.text().strip())
        s.setValue("ssh/user",       self._ssh_user.text().strip())
        s.setValue("ssh/port",       self._ssh_port.value())
        s.setValue("ssh/remote_dir", self._ssh_dir.text().strip())

        s.setValue("serial/port", self._ser_port.text().strip())
        s.setValue("serial/baud", int(self._ser_baud.currentText()))

        s.setValue("editor/font_size",    self._ed_fontsize.value())
        s.setValue("editor/tab_size",     self._ed_tabsize.value())
        s.setValue("editor/autosave_min", self._ed_autosave.value())

        s.setValue("project_dir",      self._proj_dir.text().strip())
        s.setValue("project/use_sudo", self._proj_sudo.isChecked())

    def _ok(self):
        self._save()
        self.accept()

    # ── Ações ─────────────────────────────────────────────────────────────────
    def _browse_project_dir(self):
        path = QFileDialog.getExistingDirectory(
            self, "Selecionar diretório do projeto"
        )
        if path:
            self._proj_dir.setText(path)

    def _test_ssh(self):
        host = self._ssh_host.text().strip()
        user = self._ssh_user.text().strip()
        port = self._ssh_port.value()
        if not host or not user:
            self._ssh_test_result.setText("⚠ Preencha host e usuário")
            self._ssh_test_result.setStyleSheet("color:#e8720c; font-size:11px;")
            return
        self._ssh_test_result.setText("Testando...")
        self._ssh_test_result.setStyleSheet("color:#aaa; font-size:11px;")
        try:
            r = subprocess.run(
                [
                    "ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes",
                    "-p", str(port), f"{user}@{host}", "echo ok"
                ],
                capture_output=True, text=True, timeout=8,
            )
            if r.returncode == 0:
                self._ssh_test_result.setText("✓ Conexão bem-sucedida")
                self._ssh_test_result.setStyleSheet("color:#6dba6d; font-size:11px;")
            else:
                self._ssh_test_result.setText(f"✗ {r.stderr.strip()[:80]}")
                self._ssh_test_result.setStyleSheet("color:#f44; font-size:11px;")
        except Exception as e:
            self._ssh_test_result.setText(f"✗ {str(e)[:80]}")
            self._ssh_test_result.setStyleSheet("color:#f44; font-size:11px;")
