"""Chat lateral local: streaming, cancelamento e inserção explícita de código."""
import html
import re

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QSize
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit,
    QTextBrowser, QComboBox, QCheckBox, QApplication, QToolButton,
)

from core.ai_service import DEFAULT_MODEL
from core.icons import icon_ai_chat, icon_add, icon_close, icon_refresh
from core.theme import BG_SIDEBAR, BG_SIDEBAR_HDR, BORDER_MID, ACCENT


def code_blocks(text):
    return re.findall(r"```[^\n`]*\n(.*?)```", text, re.S)


def message_html(text):
    """Só marcação produzida pela IDE entra no browser; HTML do modelo é texto."""
    parts = re.split(r"(```[^\n`]*\n.*?```)", text, flags=re.S)
    output = []
    for part in parts:
        if part.startswith("```") and part.endswith("```"):
            body = part.split("\n", 1)[1][:-3]
            output.append('<pre style="background:#111;padding:10px;color:#b8d6c2;">' +
                          html.escape(body) + "</pre>")
        else:
            output.append("<p>" + html.escape(part).replace("\n", "<br>") + "</p>")
    return "".join(output)


class ChatInput(QPlainTextEdit):
    submitted = pyqtSignal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
                event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class AiPanel(QWidget):
    send_requested = pyqtSignal(str)
    stop_requested = pyqtSignal()
    clear_requested = pyqtSignal()
    close_requested = pyqtSignal()
    check_requested = pyqtSignal()
    insert_requested = pyqtSignal(str)
    inline_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(290)
        self.setObjectName("aiPanel")
        self.setStyleSheet("""
            QWidget#aiPanel { background:#161616; border-left:1px solid #222; }
            QTextBrowser { background:#161616; border:0; padding:4px; color:#ccc; }
            QPlainTextEdit { background:#1e1e1e; border:1px solid #3a3a3a; border-radius:0;
                             padding:8px; color:#ddd; selection-background-color:#264f78; }
            QPlainTextEdit:focus { border-color:#8b3434; }
            QComboBox { background:#1e1e1e; border:1px solid #3a3a3a; border-radius:0; padding:4px; color:#ccc; }
            QCheckBox { color:#aaa; font-size:11px; }
            QPushButton { border-radius:0; }
            QToolButton { background:transparent; border:none; border-radius:0; padding:0; }
            QToolButton:hover { background:#2b2b2b; }
            QToolButton:pressed { background:#373737; }
            QToolButton:disabled { background:transparent; }
            QPushButton#aiSend { background:#6b1414; color:#eee; border:1px solid #803030; }
            QPushButton#aiSend:hover { background:#802020; }
        """)
        self._messages = []
        self._blocks = []
        self._busy = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header_widget = QWidget(self)
        header_widget.setObjectName("aiHeader")
        header_widget.setFixedHeight(36)
        header_widget.setStyleSheet(
            f"QWidget#aiHeader {{ background:{BG_SIDEBAR_HDR}; border-bottom:1px solid {BORDER_MID}; }}"
        )
        header = QHBoxLayout(header_widget)
        header.setContentsMargins(10, 0, 6, 0)
        header.setSpacing(4)
        emblem = QLabel()
        emblem.setPixmap(icon_ai_chat().pixmap(QSize(18, 18)))
        emblem.setFixedWidth(22)
        emblem.setStyleSheet("background:transparent;")
        header.addWidget(emblem)
        title = QLabel("ASSISTENTE")
        title.setStyleSheet("color:#ddd;font-size:11px;background:transparent;")
        header.addWidget(title)
        header.addStretch()
        self._new = self._icon_button(icon_add(), "Nova conversa")
        self._new.clicked.connect(self.clear_requested)
        close = self._icon_button(icon_close(), "Fechar chat (Ctrl+Alt+A)")
        close.clicked.connect(self.close_requested)
        header.addWidget(self._new)
        check = self._icon_button(icon_refresh(), "Verificar conexão com Ollama")
        check.clicked.connect(self.check_requested)
        header.addWidget(check)
        header.addWidget(close)
        outer.addWidget(header_widget)
        content = QWidget(self)
        content.setObjectName("aiContent")
        content.setStyleSheet(f"QWidget#aiContent {{ background:{BG_SIDEBAR}; }}")
        root = QVBoxLayout(content)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        outer.addWidget(content, 1)
        model_row = QHBoxLayout()
        model = QLabel(DEFAULT_MODEL)
        model.setStyleSheet("color:#bbb;font-size:11px;background:transparent;")
        model_row.addWidget(model)
        model_row.addStretch()
        local = QLabel("LOCAL")
        local.setStyleSheet("color:#999;background:#202020;border:1px solid #333;padding:2px 5px;font-size:9px;")
        model_row.addWidget(local)
        root.addLayout(model_row)
        self._context = QLabel("Escolha a placa na barra inferior")
        self._context.setWordWrap(True)
        self._context.setStyleSheet(
            f"color:#999;background:#141414;font-size:11px;padding:6px 8px;border-left:2px solid {ACCENT};"
        )
        root.addWidget(self._context)
        self._view = QTextBrowser()
        self._view.setOpenExternalLinks(False)
        self._view.setOpenLinks(False)
        root.addWidget(self._view, 1)
        self._code_choice = QComboBox()
        self._code_choice.setToolTip("Blocos de código da última resposta completa")
        root.addWidget(self._code_choice)
        actions = QHBoxLayout()
        self._copy = QPushButton("Copiar código")
        self._insert = QPushButton("Inserir no cursor")
        self._copy.clicked.connect(self._copy_code)
        self._insert.clicked.connect(self._insert_code)
        actions.addWidget(self._copy)
        actions.addWidget(self._insert)
        root.addLayout(actions)
        self._inline = QCheckBox("Sugestões de IA ao digitar")
        self._inline.setToolTip("Texto cinza: Tab aceita, Esc descarta. Alt+\\ solicita uma sugestão.")
        self._inline.toggled.connect(self.inline_changed)
        root.addWidget(self._inline)
        self._input = ChatInput()
        self._input.setPlaceholderText("Peça código ou explique uma seleção…")
        self._input.setFixedHeight(88)
        self._input.submitted.connect(self._submit)
        root.addWidget(self._input)
        hint = QLabel("Enter envia · Shift+Enter quebra linha · Ctrl+Espaço completa APIs")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#888;font-size:10px;")
        root.addWidget(hint)
        buttons = QHBoxLayout()
        self._status = QLabel("Ollama local · arquivo e seleção como contexto")
        self._status.setWordWrap(True)
        self._status.setStyleSheet("color:#888;font-size:11px;")
        buttons.addWidget(self._status, 1)
        self._send = QPushButton("Enviar")
        self._send.setObjectName("aiSend")
        self._send.clicked.connect(self._submit)
        self._stop = QPushButton("Parar")
        self._stop.clicked.connect(self.stop_requested)
        self._stop.hide()
        buttons.addWidget(self._send)
        buttons.addWidget(self._stop)
        root.addLayout(buttons)
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(80)
        self._render_timer.timeout.connect(self._render)
        self.reset()

    def _icon_button(self, icon, tooltip):
        button = QToolButton(self)
        button.setIcon(icon)
        button.setIconSize(QSize(16, 16))
        button.setFixedSize(26, 26)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _submit(self):
        question = self._input.toPlainText().strip()
        if question and not self._busy:
            self.send_requested.emit(question)

    def set_context(self, label):
        self._context.setText(label)

    def set_status(self, text):
        self._status.setText(text)

    def set_busy(self, busy):
        self._busy = busy
        self._send.setVisible(not busy)
        self._stop.setVisible(busy)
        self._new.setEnabled(not busy)

    def reset(self):
        self._messages = []
        self._set_blocks([])
        self._render()

    def start_answer(self, question):
        self._input.clear()
        self._messages.extend([("Você", question), ("Qwen", "")])
        self._messages = self._messages[-12:]
        self._set_blocks([])
        self.set_busy(True)
        self.set_status("Gerando… O primeiro uso pode carregar o modelo.")
        self._render()

    def append_token(self, token):
        if self._messages:
            role, text = self._messages[-1]
            self._messages[-1] = role, text + token
            if not self._render_timer.isActive():
                self._render_timer.start()

    def finish_answer(self, text):
        self.set_busy(False)
        self._set_blocks(code_blocks(text))
        self.set_status("Resposta pronta · revise e compile antes de gravar")
        self._render()

    def _set_blocks(self, blocks):
        self._blocks = blocks
        self._code_choice.clear()
        for i, code in enumerate(blocks):
            first = code.strip().splitlines()[0] if code.strip() else "(vazio)"
            self._code_choice.addItem(f"Bloco {i + 1} · {first[:45]}")
        for widget in (self._code_choice, self._copy, self._insert):
            widget.setVisible(bool(blocks))

    def _copy_code(self):
        i = self._code_choice.currentIndex()
        if 0 <= i < len(self._blocks):
            QApplication.clipboard().setText(self._blocks[i])
            self.set_status("Código copiado")

    def _insert_code(self):
        i = self._code_choice.currentIndex()
        if 0 <= i < len(self._blocks):
            self.insert_requested.emit(self._blocks[i])

    def _render(self):
        bar = self._view.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 30
        old = bar.value()
        if not self._messages:
            body = ('<h3 style="color:#ddd">Código para a sua placa</h3>'
                    '<p>Gere, explique ou revise código com as bibliotecas da Alpha IDE.</p>'
                    '<p style="color:#999">Selecione um trecho no editor e descreva o que precisa. '
                    'O arquivo ativo e as APIs da placa acompanham a conversa.</p>'
                    '<p style="color:#8fb897">Executado no Ollama deste computador.</p>')
        else:
            body = "".join('<p style="color:#8fb897"><b>' + role + '</b></p>' +
                           message_html(text or "…") for role, text in self._messages)
        self._view.setHtml('<body style="font-family:Segoe UI;font-size:12px;color:#ccc">' + body + '</body>')
        bar.setValue(bar.maximum() if follow else old)
