"""
ui/new_project_dialog.py — Diálogo de configuração de novo projeto.
"""

from pathlib import Path
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QComboBox, QWidget,
    QButtonGroup, QRadioButton, QFrame,
)
from PyQt6.QtCore import Qt
from core.theme import ACCENT, TEXT_MAIN, FONT_MONO
from ui.statusbar import BOARDS, BOARD_BY_ID

BOARD_LANGS: dict[str, list[str]] = {
    "orangepi4pro":    ["Python"],
    "rpi_pico":        ["Python", "C"],
    "rpi_pico2":       ["Python", "C"],
    "esp32":           ["C"],
    "esp32s3":         ["C"],
    "esp32c3":         ["C"],
    "arduino_r4_wifi": ["C"],
    "pic18f4550":      ["C"],
}

LANG_EXT = {"Python": ".py", "C": ".c"}

BOARD_DESC: dict[str, str] = {
    "orangepi4pro":    "SBC Linux — programacao GPIO em Python com OPi.GPIO",
    "rpi_pico":        "MCU RP2040 — MicroPython ou C (Pico SDK)",
    "rpi_pico2":       "MCU RP2350 — MicroPython ou C (Pico SDK)",
    "esp32":           "MCU Xtensa LX6 — C com ESP-IDF ou Arduino Framework",
    "esp32s3":         "MCU Xtensa LX7 — C com ESP-IDF, USB-JTAG nativo",
    "esp32c3":         "MCU RISC-V — C com ESP-IDF, USB-JTAG nativo",
    "arduino_r4_wifi": "MCU Renesas RA4M1 + ESP32-S3 — C com arduino-cli",
    "pic18f4550":      "MCU PIC18 — C com XC8 (Microchip) ou mikroC PRO",
}


class NewProjectDialog(QDialog):
    def __init__(self, parent=None, default_board_id: str = "esp32"):
        super().__init__(parent)
        self.setWindowTitle("Novo Projeto — Alpha IDE")
        self.setFixedWidth(520)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint
        )
        self.setStyleSheet(f"""
            QDialog   {{ background: #1a1a1a; color: {TEXT_MAIN}; }}
            QLabel    {{ font-size: 12px; color: #ccc; }}
            QComboBox {{
                background: #111; color: #ddd; border: 1px solid #3a3a3a;
                border-radius: 4px; padding: 4px 8px; font-size: 12px;
            }}
            QComboBox::drop-down {{ border: none; }}
            QComboBox:focus {{ border-color: {ACCENT}; }}
            QLineEdit {{
                background: #111; color: #ddd; border: 1px solid #3a3a3a;
                border-radius: 4px; padding: 5px 10px; font-size: 13px;
                font-family: {FONT_MONO};
            }}
            QLineEdit:focus {{ border-color: {ACCENT}; }}
            QRadioButton {{ color: #bbb; font-size: 12px; spacing: 8px; }}
            QRadioButton::indicator {{
                width: 16px; height: 16px;
                border: 2px solid #3a3a3a; border-radius: 8px;
                background: #111;
            }}
            QRadioButton::indicator:checked {{
                background: {ACCENT}; border-color: {ACCENT};
            }}
            QRadioButton:disabled {{ color: #444; }}
        """)
        self._board_id = default_board_id
        self._language = ""
        self._filename = ""
        self._build_ui()
        self._on_board_changed(0)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Cabecalho
        header = QWidget()
        header.setStyleSheet("background: #111; border-bottom: 1px solid #2a2a2a;")
        header.setFixedHeight(56)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(24, 0, 24, 0)
        icon_lbl = QLabel("⚙")
        icon_lbl.setStyleSheet("font-size: 24px;")
        icon_lbl.setFixedWidth(36)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        t1 = QLabel("Novo Projeto")
        t1.setStyleSheet("font-size: 15px; color: #fff; font-weight: bold;")
        t2 = QLabel("Configure o MCU e a linguagem antes de comecar")
        t2.setStyleSheet("font-size: 11px; color: #555;")
        title_col.addWidget(t1)
        title_col.addWidget(t2)
        hl.addWidget(icon_lbl)
        hl.addLayout(title_col)
        root.addWidget(header)

        # Corpo
        body = QWidget()
        body.setStyleSheet("background: #1a1a1a;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(24, 20, 24, 16)
        bl.setSpacing(18)

        # MCU
        bl.addWidget(self._section_label("1. Selecione o MCU / Placa alvo"))
        self._board_combo = QComboBox()
        for b in BOARDS:
            self._board_combo.addItem(
                f"{b['icon']}  {b['label']}  ·  {b['chip']}",
                userData=b["id"],
            )
        idx = next((i for i, b in enumerate(BOARDS)
                    if b["id"] == self._board_id), 0)
        self._board_combo.setCurrentIndex(idx)
        self._board_combo.currentIndexChanged.connect(self._on_board_changed)
        bl.addWidget(self._board_combo)

        self._board_desc = QLabel()
        self._board_desc.setStyleSheet("color: #555; font-size: 11px; padding: 0 2px;")
        self._board_desc.setWordWrap(True)
        bl.addWidget(self._board_desc)
        bl.addWidget(self._separator())

        # Linguagem
        bl.addWidget(self._section_label("2. Linguagem de programacao"))
        lang_row = QHBoxLayout()
        lang_row.setSpacing(20)
        self._lang_group = QButtonGroup(self)
        self._radio_python = QRadioButton("🐍  Python")
        self._radio_c      = QRadioButton("⚙   C")
        self._lang_group.addButton(self._radio_python, 0)
        self._lang_group.addButton(self._radio_c,      1)
        self._radio_python.toggled.connect(self._on_lang_changed)
        lang_row.addWidget(self._radio_python)
        lang_row.addWidget(self._radio_c)
        lang_row.addStretch(1)
        bl.addLayout(lang_row)

        self._lang_warning = QLabel()
        self._lang_warning.setStyleSheet(
            f"color: {ACCENT}; font-size: 10px; padding: 0 2px;")
        self._lang_warning.setWordWrap(True)
        self._lang_warning.hide()
        bl.addWidget(self._lang_warning)
        bl.addWidget(self._separator())

        # Nome do arquivo
        bl.addWidget(self._section_label("3. Nome do arquivo inicial"))
        self._filename_input = QLineEdit()
        self._filename_input.setPlaceholderText("ex: projeto.py ou blink.c")
        self._filename_input.textChanged.connect(self._on_filename_changed)
        bl.addWidget(self._filename_input)

        self._filename_hint = QLabel()
        self._filename_hint.setStyleSheet(
            "color: #555; font-size: 10px; padding: 0 2px;")
        bl.addWidget(self._filename_hint)
        root.addWidget(body)

        # Rodape
        foot = QWidget()
        foot.setFixedHeight(52)
        foot.setStyleSheet("background: #111; border-top: 1px solid #2a2a2a;")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(24, 8, 24, 8)
        fl.setSpacing(10)
        fl.addStretch(1)

        btn_cancel = QPushButton("Cancelar")
        btn_cancel.setFixedHeight(32)
        btn_cancel.setStyleSheet(
            "QPushButton{background:#2a2a2a;border:none;color:#888;"
            "border-radius:4px;padding:0 16px;font-size:12px;}"
            "QPushButton:hover{background:#333;color:#ccc;}")
        btn_cancel.clicked.connect(self.reject)

        self._btn_ok = QPushButton("Criar Projeto")
        self._btn_ok.setFixedHeight(32)
        self._btn_ok.setDefault(True)
        self._btn_ok.setStyleSheet(
            f"QPushButton{{background:{ACCENT};border:none;color:#fff;"
            f"border-radius:4px;padding:0 20px;font-size:12px;font-weight:bold;}}"
            f"QPushButton:hover{{background:#8a1a1a;}}"
            f"QPushButton:disabled{{background:#333;color:#555;}}")
        self._btn_ok.clicked.connect(self._accept)

        fl.addWidget(btn_cancel)
        fl.addWidget(self._btn_ok)
        root.addWidget(foot)

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color:#888;font-size:11px;letter-spacing:0.04em;")
        return lbl

    def _separator(self) -> QFrame:
        f = QFrame()
        f.setFrameShape(QFrame.Shape.HLine)
        f.setStyleSheet("color:#2a2a2a;")
        f.setFixedHeight(1)
        return f

    def _on_board_changed(self, idx: int):
        board_id = self._board_combo.currentData()
        self._board_id = board_id
        board  = BOARD_BY_ID.get(board_id, BOARDS[0])
        langs  = BOARD_LANGS.get(board_id, ["Python", "C"])
        forced = len(langs) == 1

        self._board_desc.setText(BOARD_DESC.get(board_id, ""))

        py_ok = "Python" in langs
        c_ok  = "C"      in langs
        self._radio_python.setEnabled(py_ok)
        self._radio_c.setEnabled(c_ok)

        default_lang = board.get("lang", langs[0])
        if default_lang == "Python" and py_ok:
            self._radio_python.setChecked(True)
        elif default_lang == "C" and c_ok:
            self._radio_c.setChecked(True)
        elif py_ok:
            self._radio_python.setChecked(True)
        else:
            self._radio_c.setChecked(True)

        if forced:
            reasons = {
                "esp32":           "ESP32 usa C com ESP-IDF.",
                "esp32s3":         "ESP32-S3 usa C com ESP-IDF.",
                "esp32c3":         "ESP32-C3 usa C com ESP-IDF.",
                "arduino_r4_wifi": "Arduino R4 WiFi usa C com arduino-cli.",
                "pic18f4550":      "PIC18F4550 usa C com XC8 ou mikroC PRO.",
                "orangepi4pro":    "Orange Pi 4 Pro usa Python com OPi.GPIO.",
            }
            self._lang_warning.setText(
                f"⚠ {reasons.get(board_id, f'Esta placa so suporta {langs[0]}.')}")
            self._lang_warning.show()
        else:
            self._lang_warning.hide()

        self._update_filename()

    def _on_lang_changed(self):
        self._update_filename()

    def _on_filename_changed(self, text: str):
        self._validate()

    def _current_lang(self) -> str:
        return "Python" if self._radio_python.isChecked() else "C"

    def _update_filename(self):
        lang = self._current_lang()
        ext  = LANG_EXT[lang]
        suggestions = {
            "orangepi4pro":    "blink_gpio",
            "rpi_pico":        "main",
            "rpi_pico2":       "main",
            "esp32":           "app_main",
            "esp32s3":         "app_main",
            "esp32c3":         "app_main",
            "arduino_r4_wifi": "sketch",
            "pic18f4550":      "main",
        }
        base = suggestions.get(self._board_id, "sem_titulo")
        current = self._filename_input.text().strip()

        # Se o campo tem conteúdo mas com extensão errada para a linguagem
        # selecionada, troca a extensão mantendo o stem do nome
        if current and "." in current and not current.lower().endswith(ext):
            stem = Path(current).stem
            self._filename_input.setText(f"{stem}{ext}")
            self._filename_input.selectAll()
        elif not current:
            self._filename_input.setText(f"{base}{ext}")
            self._filename_input.selectAll()

        from core.paths import projects_root
        ext_label = ".py (Python)" if ext == ".py" else ".c (C)"
        self._filename_hint.setText(
            f"Extensao: {ext_label}  ·  Salvo em: projetos/<nome>/")
        self._validate()

    def _validate(self):
        name = self._filename_input.text().strip()
        ok = bool(name) and not any(c in name for c in r'\/:*?"<>|')
        self._btn_ok.setEnabled(ok)

    def _accept(self):
        lang = self._current_lang()
        name = self._filename_input.text().strip()
        ext  = LANG_EXT[lang]
        # Garante sempre a extensão correta para a linguagem escolhida
        if "." in name:
            name = Path(name).stem + ext
        else:
            name = name + ext
        self._language = lang
        self._filename = name
        self.accept()

    @property
    def board_id(self) -> str:
        return self._board_id

    @property
    def language(self) -> str:
        return self._language

    @property
    def filename(self) -> str:
        return self._filename
