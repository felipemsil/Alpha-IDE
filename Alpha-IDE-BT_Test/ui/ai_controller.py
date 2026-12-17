"""Coordena chat/contexto e FIM sem colocar regras de IA na MainWindow."""
import re
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer

from core.ai_context import EditorContext, McuKnowledge, read_reference
from core.ai_service import OllamaClient, DEFAULT_MODEL


class AiController(QObject):
    def __init__(self, window, panel):
        super().__init__(window)
        self.window, self.panel, self.editor = window, panel, window._editor
        self.knowledge = McuKnowledge()
        self.chat = OllamaClient(self)
        self.completion = OllamaClient(self)
        self.health = OllamaClient(self)
        self._history = []
        self._chat_context = None
        self._question = ""
        self._snapshot = None
        self._context_key = None
        self._inline_enabled = window._settings.value("ai/inline_enabled", True, type=bool)
        panel._inline.setChecked(self._inline_enabled)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(1400)
        self._debounce.timeout.connect(self.request_completion)
        self._context_timer = QTimer(self)
        self._context_timer.setInterval(500)
        self._context_timer.timeout.connect(self.refresh_context)
        self._context_timer.start()
        self.editor.textChanged.connect(self._edited)
        self.editor.cursorPositionChanged.connect(self._edited)
        self.editor.ai_completion_requested.connect(lambda: self.request_completion(manual=True))
        self.editor.ai_suggestion_dismissed.connect(self.cancel_completion)
        panel.send_requested.connect(self.send)
        panel.stop_requested.connect(self.stop_chat)
        panel.clear_requested.connect(self.clear_chat)
        panel.check_requested.connect(self.check_connection)
        panel.inline_changed.connect(self._set_inline)
        panel.insert_requested.connect(self.insert_code)
        self.chat.token.connect(panel.append_token)
        self.chat.completed.connect(self._chat_finished)
        self.chat.failed.connect(self._chat_failed)
        self.completion.completed.connect(self._completion_finished)
        self.completion.failed.connect(self._completion_failed)
        self.health.models_ready.connect(self._models_ready)
        self.health.failed.connect(panel.set_status)
        self.refresh_context()

    def _key(self):
        w = self.window
        name = w._active
        return (str(w._full_path(name)) if name else "", w._get_project_board_id(),
                self.editor.current_language() if name else w._statusbar.current_board["lang"])

    def context(self):
        w, e = self.window, self.editor
        name = w._active
        path = str(w._full_path(name)) if name else ""
        cur = e.textCursor()
        # QTextCursor.position() é UTF-16, diferente de len() com emoji no Python.
        prefix_cursor = e.textCursor()
        prefix_cursor.setPosition(0, prefix_cursor.MoveMode.KeepAnchor)
        position = len(prefix_cursor.selectedText().replace("\u2029", "\n"))
        language = e.current_language() if name else w._statusbar.current_board["lang"]
        language = "Python" if language.lower() == "python" else "C"
        if name.endswith(".ino"):
            language = "Arduino C++"
        metadata = read_reference(Path(path).parent / "alphaide.json", 1000) if path else ""
        return EditorContext(w._get_project_board_id(), language, name, path,
                             e.toPlainText() if name else "", position if name else 0,
                             cur.selectedText().replace("\u2029", "\n") if name else "", metadata)

    def refresh_context(self, force=False):
        key = self._key()
        if not force and key == self._context_key:
            return
        self._context_key = key
        self.cancel_completion()
        context = self.context()
        self.editor.set_api_symbols(self.knowledge.symbols(context), self.knowledge.snippets(context))
        self.panel.set_context(f"{context.board_id} · {context.language}\n" +
                               (context.filename or "Nenhum arquivo aberto"))

    def check_connection(self):
        if not self.chat.busy:
            self.panel.set_status("Verificando Ollama…")
            self.health.list_models()
        self.refresh_context(force=True)

    def _models_ready(self, models):
        self.panel.set_status("Conectado · " + DEFAULT_MODEL if DEFAULT_MODEL in models else
                              f"Modelo ausente. Execute: ollama pull {DEFAULT_MODEL}")

    def send(self, question):
        if self.chat.busy:
            return
        self.health.cancel()
        self.cancel_completion()
        context = self.context()
        if self._chat_context and (context.path, context.board_id, context.language) != (
                self._chat_context.path, self._chat_context.board_id, self._chat_context.language):
            self.clear_chat()
        self._chat_context, self._question = context, question
        self.panel.start_answer(question)
        self.chat.chat(self.knowledge.messages(context, question, self._history))

    def _chat_finished(self, text):
        self._history.extend([{"role": "user", "content": self._question},
                              {"role": "assistant", "content": text}])
        self._history = self._history[-8:]
        self.panel.finish_answer(text)

    def _chat_failed(self, message):
        self.panel.set_busy(False)
        self.panel.set_status(message)

    def stop_chat(self):
        self.chat.cancel()
        self.panel.set_busy(False)
        self.panel.set_status("Geração interrompida")

    def clear_chat(self):
        self.stop_chat()
        self._history = []
        self._chat_context = None
        self.panel.reset()
        self.panel.set_status("Nova conversa · contexto da placa ativa")

    def insert_code(self, code):
        context = self.context()
        original = self._chat_context
        if not context.path:
            self.panel.set_status("Crie ou abra um arquivo para inserir; o código também pode ser copiado.")
            return
        if original and (context.path, context.board_id, context.language) != (
                original.path, original.board_id, original.language):
            self.panel.set_status("O arquivo ou a placa mudou. Volte ao contexto da resposta ou copie o código.")
            return
        if self.editor.isReadOnly():
            self.panel.set_status("Este arquivo é somente leitura. Copie o código para um arquivo fonte.")
            return
        self.cancel_completion()
        cur = self.editor.textCursor()
        cur.clearSelection()  # Inserir não substitui silenciosamente código selecionado.
        cur.beginEditBlock()
        cur.insertText(code)
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()
        self.panel.set_status("Código inserido · Ctrl+Z desfaz · Ctrl+R verifica")

    def _set_inline(self, enabled):
        self._inline_enabled = enabled
        self.window._settings.setValue("ai/inline_enabled", enabled)
        if not enabled:
            self.cancel_completion()

    def cancel_completion(self):
        self._debounce.stop()
        self.completion.cancel()
        self._snapshot = None
        self.editor.clear_ai_suggestion()

    def _edited(self):
        self.cancel_completion()
        if self._inline_enabled and self._can_complete():
            self._debounce.start()

    def _can_complete(self):
        e = self.editor
        return (bool(self.window._active) and e.hasFocus() and not e.isReadOnly()
                and e.current_language() in ("python", "c")
                and not getattr(self.window, "_loading_editor", False)
                and not e.textCursor().hasSelection() and e.textCursor().atBlockEnd()
                and not self.chat.busy)

    def request_completion(self, manual=False):
        self._debounce.stop()
        if not (manual or self._inline_enabled) or not self._can_complete():
            return
        popup = self.editor._completion_popup
        if popup and popup.isVisible():
            if not manual:
                return
            popup.hide()
        context = self.context()
        if len(context.text.strip()) < 3:
            return
        self.cancel_completion()
        self._manual_completion = manual
        self._snapshot = self._key(), self.editor.document().revision(), self.editor.textCursor().position()
        self.completion.complete(context.text[max(0, context.cursor - 5000):context.cursor],
                                 context.text[context.cursor:context.cursor + 1500],
                                 self.knowledge.completion_reference(context))

    def _completion_finished(self, text):
        snapshot = self._key(), self.editor.document().revision(), self.editor.textCursor().position()
        if self._snapshot != snapshot or not self._can_complete():
            return
        # FIM retorna só o trecho novo. Não remover espaços de indentação.
        text = re.sub(r"<\|[^|]+\|>", "", text)
        if text.lstrip().startswith("```"):
            match = re.search(r"```[^\n]*\n(.*?)```", text, re.S)
            text = match.group(1) if match else ""
        if text.strip():
            self.editor.set_ai_suggestion(text[:2000])

    def _completion_failed(self, message):
        if getattr(self, "_manual_completion", False):
            self.window._bottom.log("IA: " + message, "warn")

    def shutdown(self):
        self._context_timer.stop()
        self.cancel_completion()
        self.chat.cancel()
        self.health.cancel()
        if self.editor._completion_popup:
            self.editor._completion_popup.hide()
