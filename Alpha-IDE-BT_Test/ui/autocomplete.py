"""
ui/autocomplete.py — Popup de autocomplete para snippets e API GPIO.
"""

import re
from PyQt6.QtWidgets import QListWidget, QListWidgetItem, QToolTip
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor


API_DOCS = {
    "GPIO.setup":         "GPIO.setup(pin, direction, pull_up_down=PUD_OFF)\nConfigura um pino GPIO.",
    "GPIO.output":        "GPIO.output(pin, value)\nDefine nível lógico do pino.",
    "GPIO.input":         "GPIO.input(pin) -> int\nLê o nível lógico do pino.",
    "GPIO.cleanup":       "GPIO.cleanup()\nLibera todos os pinos configurados.",
    "GPIO.setmode":       "GPIO.setmode(mode)\nDefine modo de numeração (BCM / BOARD / SUNXI).",
    "GPIO.setboard":      "GPIO.setboard(board)\nSeleciona a placa GPIO alvo.",
    "GPIO.add_event_detect": "GPIO.add_event_detect(pin, edge, callback, bouncetime)\nDetecção de borda.",
    "machine.Pin":        "machine.Pin(id, mode, pull)\nControla pino GPIO no MicroPython.",
    "machine.PWM":        "machine.PWM(pin, freq, duty)\nPWM por software no MicroPython.",
    "machine.I2C":        "machine.I2C(id, scl, sda, freq)\nBarramento I2C no MicroPython.",
    "machine.SPI":        "machine.SPI(id, baudrate, ...)\nBarramento SPI no MicroPython.",
    "machine.UART":       "machine.UART(id, baudrate)\nComunicação serial UART.",
    "machine.ADC":        "machine.ADC(pin)\nLeitura analógica no MicroPython.",
    "machine.Timer":      "machine.Timer(id)\nTimer por software no MicroPython.",
    "time.sleep":         "time.sleep(seconds)\nPausa em segundos.",
    "time.sleep_ms":      "time.sleep_ms(ms)\nPausa em milissegundos (MicroPython).",
    "time.time":          "time.time() -> float\nTimestamp Unix em segundos.",
    "time.monotonic":     "time.monotonic() -> float\nTempo monotônico em segundos.",
    "os.listdir":         "os.listdir(path='.') -> list\nLista conteúdo de diretório.",
    "os.getcwd":          "os.getcwd() -> str\nDiretório de trabalho atual.",
    "os.path":            "os.path — módulo de utilitários de caminhos.",
    "os.remove":          "os.remove(path)\nRemove um arquivo.",
}

MODULE_COMPLETIONS: dict[str, list[tuple[str, str]]] = {
    "GPIO.": [
        ("GPIO.setup(pin, GPIO.OUT)",           "Configura pino como saída"),
        ("GPIO.setup(pin, GPIO.IN)",             "Configura pino como entrada"),
        ("GPIO.output(pin, GPIO.HIGH)",          "Saída HIGH"),
        ("GPIO.output(pin, GPIO.LOW)",           "Saída LOW"),
        ("GPIO.input(pin)",                      "Lê pino"),
        ("GPIO.cleanup()",                       "Libera todos os pinos"),
        ("GPIO.setmode(GPIO.BCM)",               "Modo BCM"),
        ("GPIO.setmode(GPIO.BOARD)",             "Modo BOARD"),
        ("GPIO.setboard(GPIO.FOUR_PRO)",         "Seleciona board GPIO"),
        ("GPIO.add_event_detect(pin, GPIO.RISING, callback)", "Detecção de borda"),
        ("GPIO.PWM(pin, freq)",                  "Cria objeto PWM"),
        ("GPIO.BCM",                             "Constante BCM"),
        ("GPIO.BOARD",                           "Constante BOARD"),
        ("GPIO.OUT",                             "Direção saída"),
        ("GPIO.IN",                              "Direção entrada"),
        ("GPIO.HIGH",                            "Nível alto"),
        ("GPIO.LOW",                             "Nível baixo"),
    ],
    "machine.": [
        ("machine.Pin(id, machine.Pin.OUT)",     "Pino saída MicroPython"),
        ("machine.Pin(id, machine.Pin.IN)",      "Pino entrada MicroPython"),
        ("machine.PWM(pin)",                     "PWM MicroPython"),
        ("machine.I2C(0, scl=Pin(1), sda=Pin(0))", "I2C MicroPython"),
        ("machine.SPI(0, baudrate=1000000)",     "SPI MicroPython"),
        ("machine.UART(0, baudrate=9600)",       "UART MicroPython"),
        ("machine.ADC(Pin(26))",                 "ADC MicroPython"),
        ("machine.Timer(-1)",                    "Timer MicroPython"),
        ("machine.reset()",                      "Reinicia a placa"),
        ("machine.freq()",                       "Frequência do CPU"),
    ],
    "time.": [
        ("time.sleep(1)",                        "Pausa 1 segundo"),
        ("time.sleep_ms(500)",                   "Pausa 500ms (MicroPython)"),
        ("time.sleep_us(100)",                   "Pausa 100µs (MicroPython)"),
        ("time.time()",                          "Timestamp Unix"),
        ("time.monotonic()",                     "Tempo monotônico"),
        ("time.localtime()",                     "Hora local"),
    ],
    "os.": [
        ("os.listdir('.')",                      "Lista diretório"),
        ("os.getcwd()",                          "Diretório atual"),
        ("os.path.exists(path)",                 "Verifica existência"),
        ("os.path.join(a, b)",                   "Une caminhos"),
        ("os.remove(path)",                      "Remove arquivo"),
        ("os.mkdir(path)",                       "Cria diretório"),
        ("os.uname()",                           "Info do sistema (MicroPython)"),
    ],
}

_ICON_MAP = {
    "GPIO.":   "⚡",
    "machine.":"⚡",
    "time.":   "🐍",
    "os.":     "📦",
    "snippet": "✂",
    "word":    "🐍",
}


class CompletionPopup(QListWidget):
    """Popup de autocomplete — aparece abaixo do cursor."""

    item_selected = pyqtSignal(str, str)   # (texto_a_inserir, tipo)

    def __init__(self, parent=None):
        super().__init__(parent)
        # Widget filho: não ativa uma janela nativa nem captura a digitação.
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        self.setStyleSheet("""
            QListWidget {
                background: #1e1e1e;
                color: #ccc;
                border: 1px solid #444;
                border-radius: 4px;
                font-size: 12px;
                font-family: monospace;
                padding: 2px;
            }
            QListWidget::item { padding: 3px 8px; }
            QListWidget::item:selected {
                background: #264f78;
                color: #fff;
                border-radius: 3px;
            }
        """)
        self.setMaximumHeight(200)
        self.setFixedWidth(320)
        self.itemActivated.connect(self._on_select)
        self.itemClicked.connect(self._on_select)
        self.currentItemChanged.connect(self._on_hover)

    def _on_select(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        self.hide()
        if data:
            self.item_selected.emit(data["insert"], data["type"])

    def populate_symbols(self, prefix, symbols, doc_words, snippets=None):
        self.clear()
        for name, snippet in (snippets or {}).items():
            if name.startswith(prefix):
                item = QListWidgetItem(f"{name}    {snippet['desc']}")
                item.setForeground(QColor("#dcdcaa"))
                item.setData(Qt.ItemDataRole.UserRole,
                             {"insert": snippet["body"], "type": "snippet", "doc": snippet["desc"]})
                self.addItem(item)
        seen = set()
        for word, doc in [*symbols, *((w, "Arquivo atual") for w in doc_words)]:
            if word in seen or word == prefix or not word.lower().startswith(prefix.lower()):
                continue
            seen.add(word)
            item = QListWidgetItem(f"{word}    {doc[:80]}")
            item.setForeground(QColor("#9cdcfe"))
            item.setData(Qt.ItemDataRole.UserRole,
                         {"insert": word, "type": "word", "doc": doc})
            self.addItem(item)
            if self.count() >= 30:
                break

    def _on_hover(self, item: QListWidgetItem, _):
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and data.get("doc"):
            QToolTip.showText(self.mapToGlobal(self.visualItemRect(item).topRight()),
                              data["doc"], self)

    def populate_snippets(self, prefix: str):
        from core.snippets import SNIPPETS
        self.clear()
        for key, val in SNIPPETS.items():
            if key.startswith(prefix.lower()):
                item = QListWidgetItem(f"✂ {key}  —  {val['desc']}")
                item.setForeground(QColor("#dcdcaa"))
                item.setData(Qt.ItemDataRole.UserRole,
                             {"insert": val["body"], "type": "snippet", "doc": val.get("desc", "")})
                self.addItem(item)

    def populate_completions(self, prefix: str):
        """Preenche completions para um prefixo de módulo (ex: 'GPIO.', 'machine.')."""
        from core.snippets import GPIO_COMPLETIONS
        self.clear()
        completions = MODULE_COMPLETIONS.get(prefix)
        if completions:
            icon = _ICON_MAP.get(prefix, "◈")
            for text, desc in completions:
                item = QListWidgetItem(f"{icon} {text[:50]}  —  {desc}")
                item.setForeground(QColor("#6B1414" if "GPIO" in prefix else "#5aaaee"))
                doc = API_DOCS.get(text.split("(")[0], "")
                item.setData(Qt.ItemDataRole.UserRole,
                             {"insert": text, "type": "completion", "doc": doc})
                self.addItem(item)
        else:
            for text, desc in GPIO_COMPLETIONS:
                if prefix.lower() in text.lower():
                    item = QListWidgetItem(f"◈ {text[:52]}  —  {desc}")
                    item.setData(Qt.ItemDataRole.UserRole,
                                 {"insert": text, "type": "completion", "doc": ""})
                    self.addItem(item)

    def populate_word_completions(self, prefix: str, doc_words: list[str]):
        """Completions para palavras do documento + snippets (3+ chars)."""
        from core.snippets import SNIPPETS
        self.clear()
        seen: set[str] = set()
        count = 0

        # Snippets primeiro
        for key, val in SNIPPETS.items():
            if key.startswith(prefix) and key not in seen:
                item = QListWidgetItem(f"✂ {key}  —  {val['desc']}")
                item.setForeground(QColor("#dcdcaa"))
                item.setData(Qt.ItemDataRole.UserRole,
                             {"insert": val["body"], "type": "snippet", "doc": val.get("desc", "")})
                self.addItem(item)
                seen.add(key)
                count += 1
                if count >= 12:
                    return

        # Palavras do documento
        for word in doc_words:
            if word.startswith(prefix) and word != prefix and word not in seen:
                item = QListWidgetItem(f"🐍 {word}")
                item.setForeground(QColor("#9cdcfe"))
                item.setData(Qt.ItemDataRole.UserRole,
                             {"insert": word, "type": "word", "doc": ""})
                self.addItem(item)
                seen.add(word)
                count += 1
                if count >= 12:
                    return

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Tab):
            if self.currentItem():
                self._on_select(self.currentItem())
        elif event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)
