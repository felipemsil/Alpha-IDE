"""
ui/new_project_wizard.py — Wizard de criação de novo projeto (3 páginas).
Linguagem → Placa → Nome / Local
"""

from pathlib import Path

from PyQt6.QtWidgets import (
    QWizard, QWizardPage, QVBoxLayout, QHBoxLayout,
    QLabel, QRadioButton, QButtonGroup, QComboBox,
    QLineEdit, QPushButton, QWidget, QFrame, QFileDialog,
)
from PyQt6.QtCore import Qt, QSettings

from core.theme import ACCENT

from ui.statusbar import BOARDS as _BOARDS

_EXT = {"python": ".py", "c": ".c", "ino": ".ino", "verilog": ".v"}

# Linguagem padrão suportada por placa (para filtrar radios na pág. de linguagem)
_BOARD_LANGS: dict[str, list[str]] = {
    "rpi_pico":        ["python"],
    "rpi_pico2":       ["python", "c"],
    "esp32":           ["c"],
    "esp32s3":         ["c"],
    "esp32c3":         ["c"],
    "arduino_r4_wifi": ["c", "ino"],
    "pic18f4550":      ["c"],
    "tang_nano_9k":    ["verilog"],
}

_PAGE_QSS = f"""
    QWizardPage {{ background: #1a1a1a; }}
    QLabel {{ color: #aaa; font-size: 12px; background: transparent; }}
    QRadioButton {{
        color: #bbb; font-size: 13px; spacing: 10px; padding: 8px 0;
        background: transparent;
    }}
    QRadioButton::indicator {{
        width: 16px; height: 16px;
        border: 2px solid #3a3a3a; border-radius: 8px; background: #111;
    }}
    QRadioButton::indicator:checked {{
        background: {ACCENT}; border-color: {ACCENT};
    }}
    QRadioButton:disabled {{ color: #444; }}
    QComboBox {{
        background: #111; color: #ddd; border: 1px solid #3a3a3a;
        border-radius: 4px; padding: 5px 10px; font-size: 12px;
        min-height: 28px;
    }}
    QComboBox:focus {{ border-color: {ACCENT}; }}
    QComboBox::drop-down {{ border: none; }}
    QLineEdit {{
        background: #111; color: #ddd; border: 1px solid #3a3a3a;
        border-radius: 4px; padding: 5px 10px; font-size: 12px;
        font-family: Consolas, monospace; min-height: 28px;
    }}
    QLineEdit:focus {{ border-color: {ACCENT}; }}
    QPushButton {{
        background: #2a2a2a; color: #888; border: none;
        border-radius: 3px; padding: 4px 10px; font-size: 11px;
    }}
    QPushButton:hover {{ background: #333; color: #ccc; }}
"""


def _section(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("color:#666; font-size:10px; letter-spacing:0.06em;")
    return lbl


def _sep() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.HLine)
    f.setStyleSheet("color: #2a2a2a; background: #2a2a2a;")
    f.setFixedHeight(1)
    return f


# ── Página 1: Linguagem ───────────────────────────────────────────────────────

class _LanguagePage(QWizardPage):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Linguagem de programação")
        self.setSubTitle("Qual linguagem será usada neste projeto?")
        self.setStyleSheet(_PAGE_QSS)
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(4)

        self._group = QButtonGroup(self)

        self._r_python = QRadioButton("🐍  Python")
        self._r_c      = QRadioButton("⚙   C")
        self._r_ino    = QRadioButton("🔵  Arduino (.ino)")
        self._r_verilog = QRadioButton("🟩  Verilog (FPGA)")

        self._group.addButton(self._r_python, 0)
        self._group.addButton(self._r_c,      1)
        self._group.addButton(self._r_ino,    2)
        self._group.addButton(self._r_verilog, 3)

        self._r_python.setChecked(True)

        for r, hint in [
            (self._r_python, "Scripts Python para Raspberry Pi Pico, ESP32+MicroPython"),
            (self._r_c,      "Código C/C++ para ESP32 (ESP-IDF), PIC18, RP2350"),
            (self._r_ino,    "Sketches Arduino para UNO R4, Nano, Mega, etc."),
            (self._r_verilog, "Hardware descrito em Verilog para a FPGA Tang Nano 9K"),
        ]:
            lay.addWidget(r)
            h = QLabel(hint)
            h.setStyleSheet(
                "color:#444; font-size:10px; padding-left:28px; background:transparent;"
            )
            lay.addWidget(h)
            lay.addSpacing(4)

        lay.addStretch(1)

        # Campo oculto para expor como QWizard.field("language")
        self._field = QLineEdit()
        self._field.setVisible(False)
        self._field.setText("python")
        lay.addWidget(self._field)
        self.registerField("language", self._field)

        self._group.idToggled.connect(self._sync_field)

    def _sync_field(self, btn_id: int, checked: bool):
        if not checked:
            return
        val = {0: "python", 1: "c", 2: "ino", 3: "verilog"}[btn_id]
        self._field.setText(val)

    def selected_language(self) -> str:
        return self._field.text()


# ── Página 2: Placa ───────────────────────────────────────────────────────────

class _BoardPage(QWizardPage):
    _AUTO_ID = "__auto__"

    def __init__(self, parent=None, detected_board_id: str = ""):
        super().__init__(parent)
        self._detected_board_id = detected_board_id
        self.setTitle("Placa alvo")
        self.setSubTitle(
            "Selecione a placa que será usada, ou escolha Auto-detectar "
            "para definir depois."
        )
        self.setStyleSheet(_PAGE_QSS)
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(12)

        lay.addWidget(_section("PLACA / MCU"))

        self._combo = QComboBox()
        self._combo.addItem("🔍  Auto-detectar (definir depois)", self._AUTO_ID)
        for b in _BOARDS:
            self._combo.addItem(f"{b['icon']}  {b['label']}  ·  {b['chip']}", b["id"])
        self._combo.currentIndexChanged.connect(self._on_changed)
        lay.addWidget(self._combo)

        lay.addWidget(_sep())

        self._desc_lbl = QLabel("")
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setStyleSheet("color:#555; font-size:11px; padding:4px 0;")
        lay.addWidget(self._desc_lbl)

        lay.addStretch(1)

        # Campo oculto para field("board")
        self._field = QLineEdit()
        self._field.setVisible(False)
        self._field.setText(self._AUTO_ID)
        lay.addWidget(self._field)
        self.registerField("board", self._field)

        self._on_changed(0)

    def _on_changed(self, _idx: int):
        board_id = self._combo.currentData()
        self._field.setText(board_id or self._AUTO_ID)

        _DESCS = {
            "rpi_pico":        "RP2040 — MicroPython ou C (Pico SDK)",
            "rpi_pico2":       "RP2350 — MicroPython ou C (Pico SDK)",
            "esp32":           "Xtensa LX6 — C com ESP-IDF ou Arduino Framework",
            "esp32s3":         "Xtensa LX7 — C com ESP-IDF, USB-JTAG nativo",
            "esp32c3":         "RISC-V — C com ESP-IDF, USB-JTAG nativo",
            "arduino_r4_wifi": "RA4M1 + ESP32-S3 — C/.ino com arduino-cli",
            "pic18f4550":      "PIC18 — C com XC8 (Microchip) ou mikroC PRO",
            "tang_nano_9k":    "FPGA Gowin GW1NR-9 — Verilog com yosys + nextpnr, grava com openFPGALoader",
        }
        if board_id == self._AUTO_ID:
            self._desc_lbl.setText(
                "A placa será detectada automaticamente quando conectada via USB, "
                "ou pode ser selecionada depois na barra de status."
            )
        else:
            self._desc_lbl.setText(_DESCS.get(board_id, ""))

    def initializePage(self):
        lang  = self.field("language")
        combo = self._combo
        combo.blockSignals(True)

        # Pré-seleciona placa detectada via USB se compatível com a linguagem
        if self._detected_board_id:
            for i in range(combo.count()):
                bid = combo.itemData(i)
                if bid == self._detected_board_id:
                    allowed = _BOARD_LANGS.get(bid, ["python", "c", "ino"])
                    if lang in allowed:
                        combo.setCurrentIndex(i)
                    break
        else:
            # Seleciona o primeiro board compatível com a linguagem
            for i in range(combo.count()):
                bid = combo.itemData(i)
                if bid == self._AUTO_ID:
                    continue
                allowed = _BOARD_LANGS.get(bid, ["python", "c", "ino"])
                if lang in allowed and combo.currentData() == self._AUTO_ID:
                    combo.setCurrentIndex(i)
                    break

        combo.blockSignals(False)
        self._on_changed(combo.currentIndex())

    def selected_board_id(self) -> str:
        bid = self._combo.currentData()
        return "" if bid == self._AUTO_ID else bid


# ── Página 3: Nome e Local ────────────────────────────────────────────────────

class _NamePage(QWizardPage):
    def __init__(self, default_folder: str = "", parent=None):
        super().__init__(parent)
        self.setTitle("Nome e local do projeto")
        self.setSubTitle("Defina o nome do arquivo e onde ele será salvo.")
        self.setStyleSheet(_PAGE_QSS)
        from core.paths import projects_root
        self._default_folder = default_folder or str(projects_root())
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(10)

        # Nome
        lay.addWidget(_section("NOME DO PROJETO"))
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("ex: blink_led")
        self._name_edit.textChanged.connect(self._update_preview)
        self._name_edit.textChanged.connect(self.completeChanged)
        lay.addWidget(self._name_edit)
        self.registerField("project_name*", self._name_edit)

        # Pasta
        lay.addWidget(_section("PASTA DE DESTINO"))
        row = QHBoxLayout()
        row.setSpacing(6)
        self._folder_edit = QLineEdit()
        self._folder_edit.setText(self._default_folder)
        self._folder_edit.textChanged.connect(self._update_preview)
        row.addWidget(self._folder_edit, 1)
        btn = QPushButton("Procurar...")
        btn.clicked.connect(self._browse)
        row.addWidget(btn)
        lay.addLayout(row)
        self.registerField("project_folder", self._folder_edit)

        lay.addWidget(_sep())

        # Preview
        self._preview_lbl = QLabel("")
        self._preview_lbl.setStyleSheet(
            f"color:{ACCENT}; font-size:11px; font-family:Consolas,monospace;"
            " padding:4px 0; background:transparent;"
        )
        lay.addWidget(self._preview_lbl)

        self._warn_lbl = QLabel("")
        self._warn_lbl.setStyleSheet(
            "color:#f44; font-size:10px; background:transparent;"
        )
        lay.addWidget(self._warn_lbl)

        lay.addStretch(1)

    def initializePage(self):
        lang = self.field("language")
        # Sugere um nome padrão baseado na linguagem
        defaults = {"python": "main", "c": "app_main", "ino": "sketch", "verilog": "blink"}
        if not self._name_edit.text():
            self._name_edit.setText(defaults.get(lang, "projeto"))
            self._name_edit.selectAll()
        self._update_preview()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(
            self, "Selecionar pasta do projeto",
            self._folder_edit.text()
        )
        if path:
            self._folder_edit.setText(path)

    def _update_preview(self):
        name   = self._name_edit.text().strip()
        folder = self._folder_edit.text().strip()
        lang   = self.field("language") or "python"
        ext    = _EXT.get(lang, ".py")

        if not name:
            self._preview_lbl.setText("")
            self._warn_lbl.setText("")
            return

        # Remove extensão duplicada se o usuário digitou
        if name.endswith(tuple(_EXT.values())):
            for e in _EXT.values():
                if name.endswith(e):
                    name = name[: -len(e)]
                    break

        invalid = set('\\ / : * ? " < > |')
        bad = [c for c in name if c in invalid]
        if bad:
            self._warn_lbl.setText(f"Caracteres inválidos: {''.join(bad)}")
            self._preview_lbl.setText("")
        else:
            self._warn_lbl.setText("")
            if lang == "ino":
                # arduino-cli exige pasta com mesmo nome do .ino
                filepath = str(Path(folder) / name / f"{name}{ext}") if folder else f"{name}/{name}{ext}"
            else:
                filepath = str(Path(folder) / f"{name}{ext}") if folder else f"{name}{ext}"
            self._preview_lbl.setText(f"→  {filepath}")

    def isComplete(self) -> bool:
        name = self._name_edit.text().strip()
        if not name:
            return False
        invalid = set('\\ / : * ? " < > |')
        if any(c in name for c in invalid):
            return False
        return True

    def project_name(self) -> str:
        name = self._name_edit.text().strip()
        # Remove extensão se usuário a incluiu
        for e in _EXT.values():
            if name.endswith(e):
                name = name[: -len(e)]
                break
        return name

    def project_folder(self) -> str:
        return self._folder_edit.text().strip()

    def final_filename(self, language: str = "") -> str:
        ext = _EXT.get(language or self.field("language"), ".py")
        return f"{self.project_name()}{ext}"


# ── Wizard principal ──────────────────────────────────────────────────────────

class NewProjectWizard(QWizard):
    """
    Wizard de 3 páginas para criação de novo projeto.
    Após exec(), use as propriedades:
        .language       → "python" | "c" | "ino" | "verilog"
        .board_id       → ex: "esp32" ou "" para auto-detectar
        .project_name   → ex: "blink_led"
        .project_folder → ex: "C:/Users/user/programas"
        .filename       → ex: "blink_led.c"
    """

    def __init__(self, parent=None, detected_board_id: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Novo Projeto — Alpha IDE")
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self.setMinimumSize(560, 420)
        self.resize(560, 420)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet(f"""
            QWizard {{ background: #1a1a1a; color: #ccc; }}
            QDialog {{ background: #1a1a1a; }}
        """)

        # Pasta padrão é sempre projects_root() para evitar aninhamento duplo.
        # (project_dir no QSettings aponta para a pasta do projeto atual,
        #  não para o diretório pai onde novos projetos devem ser criados.)
        from core.paths import projects_root
        default_folder = str(projects_root())

        self._lang_page  = _LanguagePage(self)
        self._board_page = _BoardPage(self, detected_board_id=detected_board_id)
        self._name_page  = _NamePage(default_folder, self)

        self.addPage(self._lang_page)
        self.addPage(self._board_page)
        self.addPage(self._name_page)

        # Botão "Finalizar" só aparece na última página (comportamento padrão)
        self.setButtonText(QWizard.WizardButton.FinishButton, "Criar Projeto")
        self.setButtonText(QWizard.WizardButton.CancelButton, "Cancelar")
        self.setButtonText(QWizard.WizardButton.NextButton,   "Próximo  →")
        self.setButtonText(QWizard.WizardButton.BackButton,   "←  Voltar")

    # ── Propriedades de resultado ─────────────────────────────────────────────

    @property
    def language(self) -> str:
        return self._lang_page.selected_language()

    @property
    def board_id(self) -> str:
        return self._board_page.selected_board_id()

    @property
    def project_name(self) -> str:
        return self._name_page.project_name()

    @property
    def project_folder(self) -> str:
        return self._name_page.project_folder()

    @property
    def filename(self) -> str:
        return self._name_page.final_filename(self.language)
