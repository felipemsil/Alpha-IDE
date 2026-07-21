# NEW_PROJECT_DIALOG.md — Diálogo de configuração de novo projeto

> **Para o Claude Code.**
> Implementa o diálogo de seleção de MCU e linguagem ao iniciar a IDE.
> Dois arquivos alterados/criados. Verifique sintaxe ao final.

---

## Resumo do que foi implementado

| Funcionalidade | Detalhe |
|----------------|---------|
| Diálogo ao iniciar | Aparece quando não há sessão anterior salva |
| Seleção de MCU | Combo com todas as placas suportadas |
| Seleção de linguagem | Radio buttons Python / C, bloqueados pelo MCU |
| Nome do arquivo | Campo editável com sugestão automática por MCU |
| Persistência | MCU + linguagem salvos por arquivo no QSettings |
| Restauração | Ao reabrir um arquivo, MCU e linguagem são restaurados |
| Stubs por MCU | Cada combinação MCU+linguagem gera um template inicial |

---

## Regras de linguagem por MCU (não negociáveis)

| MCU | Linguagens permitidas | Motivo |
|-----|----------------------|--------|
| Orange Pi 4 Pro | **Python only** | OPi.GPIO é Python |
| Raspberry Pi Pico | Python **ou** C | MicroPython ou Pico SDK |
| Raspberry Pi Pico 2 | Python **ou** C | MicroPython ou Pico SDK |
| ESP32 / S3 / C3 | **C only** | ESP-IDF é C |
| Arduino UNO R4 WiFi | **C only** | arduino-cli / XC renesas |
| PIC18F4550 | **C only** | XC8 / mikroC PRO |

---

## Arquivos a adicionar / substituir

### 1. Criar `ui/new_project_dialog.py` (arquivo novo)

Cole o conteúdo completo abaixo:

```python
"""
ui/new_project_dialog.py — Diálogo de configuração de novo projeto.
"""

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
    def __init__(self, parent=None, default_board_id: str = "orangepi4pro"):
        super().__init__(parent)
        self.setWindowTitle("Novo Projeto — GPIO IDE")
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
            f"QPushButton:hover{{background:#ff8c1a;}}"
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
        defaults = [
            "blink_gpio.py","blink_gpio.c","main.py","main.c",
            "app_main.c","sketch.c","sem_titulo.py","sem_titulo.c",
        ]
        if not current or current in defaults:
            self._filename_input.setText(f"{base}{ext}")
            self._filename_input.selectAll()

        ext_label = ".py (Python)" if ext == ".py" else ".c (C)"
        self._filename_hint.setText(
            f"Extensao: {ext_label}  ·  Salvo em: ~/programas/")
        self._validate()

    def _validate(self):
        name = self._filename_input.text().strip()
        ok = bool(name) and not any(c in name for c in r'\/:*?"<>|')
        self._btn_ok.setEnabled(ok)

    def _accept(self):
        lang = self._current_lang()
        name = self._filename_input.text().strip()
        ext  = LANG_EXT[lang]
        if not name.endswith(ext) and "." not in name:
            name += ext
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
```

---

### 2. Substituir em `ui/main_window.py`

Localize o método `_load_project_or_defaults` (e o `_create_untitled` logo abaixo) e substitua **ambos** pelo bloco a seguir.

> **Atenção:** substitua desde a linha `def _load_project_or_defaults` até o fim do
> `def _create_untitled` (inclusive). Não apague nada fora desse intervalo.

```python
    # ── Projeto / Recentes ────────────────────────────────────────────────────
    def _load_project_or_defaults(self):
        last_file = self._settings.value("session/last_file", "")
        last_path = Path(last_file) if last_file else None

        if last_path and last_path.exists():
            self._restore_last_file(last_path)
        else:
            self._show_new_project_dialog()

    def _restore_last_file(self, last_path: Path):
        name = last_path.name
        try:
            content = last_path.read_text(encoding="utf-8")
            entry = FileEntry(name)
            entry.set_plain(content)
            self._files[name] = entry
            self._open_tabs.append(name)
            self._push_recent(str(last_path))
            self._active = name

            # Restaura MCU e linguagem salvos para este arquivo
            file_key    = self._file_settings_key(str(last_path))
            saved_board = self._settings.value(f"{file_key}/board_id", "")
            saved_lang  = self._settings.value(f"{file_key}/language",  "")

            from ui.statusbar import BOARD_BY_ID as _BID
            from ui.new_project_dialog import BOARD_LANGS

            if saved_board and saved_board in _BID:
                board   = _BID[saved_board]
                allowed = BOARD_LANGS.get(saved_board, ["Python", "C"])
                lang    = saved_lang if saved_lang in allowed else board.get("lang", allowed[0])
                self._statusbar.set_board(saved_board)
                self._toolbar.set_gpio_map_enabled(board.get("gpio_map", False))
                self._statusbar.set_language(lang)
                self._editor.set_language("python" if lang == "Python" else "c")
            else:
                self._apply_lang_for_file(name)

        except Exception:
            self._show_new_project_dialog()

    def _show_new_project_dialog(self):
        from ui.new_project_dialog import NewProjectDialog

        default_board = self._settings.value("last_board_id", "orangepi4pro")
        dlg = NewProjectDialog(self, default_board_id=default_board)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            self._create_untitled(board_id="orangepi4pro", language="Python")
            return

        self._settings.setValue("last_board_id", dlg.board_id)
        self._create_project_file(
            filename = dlg.filename,
            board_id = dlg.board_id,
            language = dlg.language,
        )

    def _create_project_file(self, filename: str, board_id: str, language: str):
        from ui.statusbar import BOARD_BY_ID as _BID

        name    = filename
        counter = 1
        base    = Path(filename).stem
        ext     = Path(filename).suffix or (".py" if language == "Python" else ".c")
        while name in self._files:
            name = f"{base}_{counter}{ext}"
            counter += 1

        stub  = self._make_stub(board_id, language, name)
        entry = FileEntry(name)
        entry.set_plain(stub)
        self._files[name] = entry
        self._open_tabs.append(name)
        self._active = name

        board = _BID.get(board_id, _BID["orangepi4pro"])
        self._statusbar.set_board(board_id)
        self._toolbar.set_gpio_map_enabled(board.get("gpio_map", False))
        self._statusbar.set_language(language)
        self._editor.set_language("python" if language == "Python" else "c")

        # Guarda pendente para salvar no QSettings quando o arquivo for gravado
        self._pending_file_board = board_id
        self._pending_file_lang  = language

        self._bottom.log(
            f"Projeto: {name}  |  {board['label']}  |  {language}", "info"
        )

    def _save_file_settings(self, filepath: str, board_id: str, language: str):
        key = self._file_settings_key(filepath)
        self._settings.setValue(f"{key}/board_id", board_id)
        self._settings.setValue(f"{key}/language",  language)

    @staticmethod
    def _file_settings_key(filepath: str) -> str:
        import hashlib
        h = hashlib.md5(filepath.encode()).hexdigest()[:10]
        return f"files/{h}"

    def _make_stub(self, board_id: str, language: str, filename: str) -> str:
        base = Path(filename).stem
        if language == "Python":
            stubs = {
                "orangepi4pro": (
                    "#!/usr/bin/env python\n"
                    "# -*- coding: utf-8 -*-\n"
                    f"# {base} -- Orange Pi 4 Pro\n\n"
                    "import OPi.GPIO as GPIO\n"
                    "from time import sleep\n\n"
                    "GPIO.setboard(GPIO.PCPCPLUS)\n"
                    "GPIO.setmode(GPIO.BCM)\n\n"
                    "try:\n"
                    "    pass\n"
                    "except KeyboardInterrupt:\n"
                    "    pass\n"
                    "finally:\n"
                    "    GPIO.cleanup()\n"
                ),
                "rpi_pico": (
                    "# -*- coding: utf-8 -*-\n"
                    f"# {base} -- Raspberry Pi Pico (MicroPython)\n\n"
                    "from machine import Pin\n"
                    "from time import sleep\n\n"
                    "led = Pin(25, Pin.OUT)\n\n"
                    "while True:\n"
                    "    led.on()\n"
                    "    sleep(0.5)\n"
                    "    led.off()\n"
                    "    sleep(0.5)\n"
                ),
                "rpi_pico2": (
                    "# -*- coding: utf-8 -*-\n"
                    f"# {base} -- Raspberry Pi Pico 2 (MicroPython)\n\n"
                    "from machine import Pin\n"
                    "from time import sleep\n\n"
                    "led = Pin(25, Pin.OUT)\n\n"
                    "while True:\n"
                    "    led.toggle()\n"
                    "    sleep(0.5)\n"
                ),
            }
            return stubs.get(board_id, f"#!/usr/bin/env python\n# {base}\n\n")

        else:  # C
            stubs = {
                "esp32": (
                    f"/* {base} -- ESP32 (ESP-IDF) */\n"
                    "#include <stdio.h>\n"
                    "#include \"freertos/FreeRTOS.h\"\n"
                    "#include \"freertos/task.h\"\n"
                    "#include \"driver/gpio.h\"\n"
                    "#include \"esp_log.h\"\n\n"
                    "static const char *TAG = \"app\";\n\n"
                    "void app_main(void) {\n"
                    "    ESP_LOGI(TAG, \"Iniciando...\");\n"
                    "}\n"
                ),
                "esp32s3": (
                    f"/* {base} -- ESP32-S3 (ESP-IDF) */\n"
                    "#include \"freertos/FreeRTOS.h\"\n"
                    "#include \"driver/gpio.h\"\n\n"
                    "void app_main(void) {\n"
                    "}\n"
                ),
                "esp32c3": (
                    f"/* {base} -- ESP32-C3 (ESP-IDF) */\n"
                    "#include \"freertos/FreeRTOS.h\"\n\n"
                    "void app_main(void) {\n"
                    "}\n"
                ),
                "arduino_r4_wifi": (
                    f"/* {base} -- Arduino UNO R4 WiFi */\n\n"
                    "void setup() {\n"
                    "    Serial.begin(9600);\n"
                    "    pinMode(LED_BUILTIN, OUTPUT);\n"
                    "}\n\n"
                    "void loop() {\n"
                    "    digitalWrite(LED_BUILTIN, HIGH); delay(500);\n"
                    "    digitalWrite(LED_BUILTIN, LOW);  delay(500);\n"
                    "}\n"
                ),
                "pic18f4550": (
                    f"/* {base} -- PIC18F4550 (XC8 / mikroC PRO) */\n"
                    "#pragma config FOSC=HSPLL_HS, PLLDIV=5, CPUDIV=OSC1_PLL2\n"
                    "#pragma config WDT=OFF, MCLRE=ON, LVP=OFF\n\n"
                    "#include <xc.h>\n"
                    "#define _XTAL_FREQ 48000000UL\n\n"
                    "void main(void) {\n"
                    "    // seu codigo aqui\n"
                    "}\n"
                ),
            }
            return stubs.get(board_id, f"/* {base} */\nvoid main(void) {{\n}}\n")

    def _apply_lang_for_file(self, name: str):
        if name.endswith(".py"):
            self._editor.set_language("python")
            self._statusbar.set_language("Python")
        elif name.endswith((".c", ".h", ".ino")):
            self._editor.set_language("c")
            self._statusbar.set_language("C")

    def _create_untitled(self, board_id: str = "orangepi4pro",
                          language: str = "Python"):
        ext  = ".py" if language == "Python" else ".c"
        name = f"sem_titulo{ext}"
        counter = 1
        while name in self._files:
            name = f"sem_titulo_{counter}{ext}"
            counter += 1
        stub  = self._make_stub(board_id, language, name)
        entry = FileEntry(name)
        entry.set_plain(stub)
        self._files[name] = entry
        self._open_tabs.append(name)
        self._active = name
```

---

### 3. Adicionar no `_cmd_save` / `_save_to_disk` (salvar configurações do arquivo)

No método `_save_to_disk` (ou onde o arquivo é gravado em disco pela primeira vez),
adicione logo após a gravação ser bem-sucedida:

```python
# Persiste MCU + linguagem associados ao arquivo (primeira vez que é salvo)
if hasattr(self, "_pending_file_board"):
    self._save_file_settings(
        str(self._project_dir / name),
        self._pending_file_board,
        self._pending_file_lang,
    )
    del self._pending_file_board
    del self._pending_file_lang
```

---

## Verificação após aplicar

```bash
python -m ast ui/new_project_dialog.py ui/main_window.py
python main.py
```

### O que testar:

1. **Primeiro uso** — apague `~/.config/OrangePiGPIO/IDE.ini` (ou equivalente)
   e inicie a IDE. O diálogo deve aparecer.

2. **Placa C-only** — selecione ESP32. Os radio buttons de Python ficam
   desabilitados e aparece o aviso laranja. Apenas C pode ser selecionado.

3. **Placa Python-only** — selecione Orange Pi 4 Pro. Apenas Python disponível.

4. **Pico (ambos)** — selecione Raspberry Pi Pico. Ambos Python e C disponíveis.

5. **Nome automático** — ao trocar a placa, o nome de arquivo muda
   (`blink_gpio.py`, `app_main.c`, `sketch.c`, etc.).

6. **Sessão restaurada** — após criar e salvar um projeto com ESP32/C,
   feche e reabra. O arquivo deve abrir com linguagem C e placa ESP32 selecionados.

7. **Stub correto** — o conteúdo do arquivo criado deve ter o template certo
   (OPi.GPIO para Orange Pi, FreeRTOS para ESP32, XC8 para PIC, etc.).
