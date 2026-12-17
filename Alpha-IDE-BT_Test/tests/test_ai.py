"""Regressões da integração local. python -B -m unittest discover -s tests -v"""
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import Qt, QSettings, QEventLoop, QTimer
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

from core.ai_context import EditorContext, McuKnowledge
from core.ai_service import OllamaClient, DEFAULT_MODEL
from ui.editor import CodeEditor
from ui.ai_panel import AiPanel, code_blocks, message_html
from ui.ai_controller import AiController

APP = QApplication.instance() or QApplication([])


def events(ms=25):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.k = McuKnowledge()

    def test_platforms_do_not_mix_libraries(self):
        pic = self.k.reference(EditorContext("pic18f4550", "C"), "OLED")
        pico = self.k.reference(EditorContext("rpi_pico", "Python"))
        r4 = self.k.reference(EditorContext("arduino_r4_wifi", "Arduino C++"))
        self.assertIn("OLED_Texto", pic)
        self.assertNotIn("class OledLobo", pic)
        self.assertIn("def texto", pico)
        self.assertNotIn("DAC_", pico)
        self.assertIn("WiFiS3.h", r4)
        self.assertIn("textoGrande", r4)

    def test_real_header_symbols(self):
        symbols = dict(self.k.symbols(EditorContext("pic18f4550", "C")))
        self.assertIn("OLED_Texto", symbols)
        self.assertIn("DAC_Escrever", symbols)
        self.assertIn("ESP_Comando", symbols)
        self.assertNotIn("digitalWrite", symbols)
        python_symbols = dict(self.k.symbols(EditorContext("rpi_pico", "Python")))
        self.assertIn("OledLobo", python_symbols)
        self.assertIn("LOBO", python_symbols)

    def test_context_limits_and_unicode(self):
        c = EditorContext("pic18f4550", "C", "main.c", text="á" * 100000,
                          cursor=80000, selection="x" * 20000)
        messages = self.k.messages(c, "oled " * 10000,
                                   [{"role": "user", "content": "y" * 10000}] * 20)
        self.assertLess(sum(len(m["content"]) for m in messages), 23000)
        self.assertEqual(messages[-1]["role"], "user")
        self.assertIn("placa", messages[-1]["content"])

    def test_untrusted_markup_is_escaped(self):
        rendered = message_html('<img src="http://x/a">\n```c\nx < 2;\n```')
        self.assertNotIn('<img', rendered)
        self.assertIn('x &lt; 2;', rendered)
        self.assertEqual(code_blocks('a\n```c\nx();\n```'), ['x();\n'])


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.e = CodeEditor()
        self.e.resize(800, 400)
        self.e.show()
        self.e.setFocus()
        APP.processEvents()

    def tearDown(self):
        if self.e._completion_popup:
            self.e._completion_popup.hide()
        self.e.close()
        self.e.deleteLater()
        APP.processEvents()

    def test_inline_tab_and_undo(self):
        self.e.setPlainText("OLED_")
        self.e.moveCursor(QTextCursor.MoveOperation.End)
        self.e.set_ai_suggestion('Texto(0, 0, "Olá");')
        QTest.keyClick(self.e, Qt.Key.Key_Tab)
        self.assertEqual(self.e.toPlainText(), 'OLED_Texto(0, 0, "Olá");')
        self.e.undo()
        self.assertEqual(self.e.toPlainText(), "OLED_")

    def test_edit_and_cursor_invalidate_suggestion(self):
        self.e.setPlainText("abc")
        self.e.moveCursor(QTextCursor.MoveOperation.End)
        self.e.set_ai_suggestion("def")
        QTest.keyClick(self.e, Qt.Key.Key_Left)
        self.assertFalse(self.e._ai_suggestion)
        self.e.moveCursor(QTextCursor.MoveOperation.End)
        self.e.set_ai_suggestion("def")
        QTest.keyClicks(self.e, "x")
        self.assertFalse(self.e._ai_suggestion)

    def test_popup_keeps_focus_and_filters_as_you_type(self):
        self.e.set_api_symbols([("OLED_Texto", "texto"), ("OLED_Limpar", "limpa")])
        QTest.keyClicks(self.e, "OLED_T")
        APP.processEvents()
        self.assertTrue(self.e.hasFocus())
        self.assertEqual(self.e._completion_popup.count(), 1)
        QTest.keyClick(self.e, Qt.Key.Key_Tab)
        self.assertEqual(self.e.toPlainText(), "OLED_Texto")

    def test_readonly_never_accepts_custom_edit(self):
        self.e.setPlainText("abc")
        self.e.moveCursor(QTextCursor.MoveOperation.End)
        self.e.setReadOnly(True)
        self.e.set_ai_suggestion("def")
        self.e._insert_completion("danger", "word")
        QTest.keyClick(self.e, Qt.Key.Key_Tab)
        QTest.keyClick(self.e, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.e.toPlainText(), "abc")

    def test_ctrl_space_and_escape(self):
        self.e.set_api_symbols([("OLED_Texto", "texto")])
        QTest.keyClick(self.e, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(self.e._completion_popup.isVisible())
        QTest.keyClick(self.e, Qt.Key.Key_Escape)
        self.assertFalse(self.e._completion_popup.isVisible())

    def test_snippets_match_language(self):
        knowledge = McuKnowledge()
        context = EditorContext("pic18f4550", "C")
        self.e.set_api_symbols(knowledge.symbols(context), knowledge.snippets(context))
        QTest.keyClicks(self.e, "while")
        QTest.keyClick(self.e, Qt.Key.Key_Tab)
        self.assertIn("while (1) {", self.e.toPlainText())
        self.assertNotIn("GPIO", self.e.toPlainText())


class FakeWindow(QWidget):
    def __init__(self, settings):
        super().__init__()
        self._settings = settings
        self._active = "main.c"
        self.board = "pic18f4550"
        self._loading_editor = False
        self._editor = CodeEditor(self)
        self._editor.set_language("c")
        self._statusbar = type("Status", (), {"current_board": {"lang": "C"}})()
        self._bottom = type("Log", (), {"log": lambda *args: None})()

    def _full_path(self, name):
        return Path("/isolated") / name

    def _get_project_board_id(self):
        return self.board


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        s = QSettings(str(Path(self.tmp.name) / "test.ini"), QSettings.Format.IniFormat)
        self.w = FakeWindow(s)
        self.p = AiPanel(self.w)
        self.c = AiController(self.w, self.p)
        self.w.show()
        self.w._editor.setFocus()
        APP.processEvents()

    def tearDown(self):
        self.c.shutdown()
        self.w.close()
        self.w.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def test_utf16_cursor_uses_python_index(self):
        self.w._editor.setPlainText("// 🐺\nOLED_")
        self.w._editor.moveCursor(QTextCursor.MoveOperation.End)
        context = self.c.context()
        self.assertEqual(context.cursor, len(context.text))

    def test_stale_response_discarded(self):
        e = self.w._editor
        e.setPlainText("OLED_")
        e.moveCursor(QTextCursor.MoveOperation.End)
        self.c._snapshot = self.c._key(), e.document().revision(), e.textCursor().position()
        self.w.board = "esp32"
        self.c._completion_finished("Texto")
        self.assertFalse(e._ai_suggestion)

    def test_insert_refuses_different_file(self):
        self.c._chat_context = self.c.context()
        self.w._active = "other.c"
        self.c.insert_code("danger")
        self.assertEqual(self.w._editor.toPlainText(), "")

    def test_insert_is_undoable_and_does_not_replace_selection(self):
        e = self.w._editor
        e.setPlainText("keep")
        e.selectAll()
        self.c._chat_context = self.c.context()
        self.c.insert_code("new")
        self.assertEqual(e.toPlainText(), "keepnew")
        e.undo()
        self.assertEqual(e.toPlainText(), "keep")

    def test_switch_board_resets_chat_history(self):
        self.c._chat_context = self.c.context()
        self.c._history = [{"role": "user", "content": "old PIC request"}]
        self.w.board = "esp32"
        with patch.object(self.c.chat, "chat") as send:
            self.c.send("blink")
            self.assertNotIn("old PIC request", str(send.call_args))


class Handler(BaseHTTPRequestHandler):
    payloads = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"models": [{"name": DEFAULT_MODEL}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.payloads.append(body)
        self.send_response(200)
        self.end_headers()
        if body["model"] == "missing":
            self.wfile.write(b'{"error":"model missing"}\n')
            return
        key = "message" if self.path.endswith("chat") else "response"
        for text, done in [("Ol", False), ("á", True)]:
            data = {key: {"content": text} if key == "message" else text, "done": done}
            encoded = (json.dumps(data, ensure_ascii=False) + "\n").encode()
            # Fragmenta inclusive caracteres UTF-8: parser só decodifica linha completa.
            for byte in encoded:
                self.wfile.write(bytes([byte]))
                self.wfile.flush()


class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def setUp(self):
        self.c = OllamaClient(base_url=f"http://127.0.0.1:{self.server.server_port}")
        self.results, self.errors, self.models, self.tokens = [], [], [], []
        self.c.completed.connect(self.results.append)
        self.c.failed.connect(self.errors.append)
        self.c.models_ready.connect(self.models.append)
        self.c.token.connect(self.tokens.append)

    def tearDown(self):
        self.c.cancel()
        self.c.deleteLater()
        APP.processEvents()

    def wait(self):
        for _ in range(260):
            events(25)
            if not self.c.busy:
                return
        self.fail("transport timeout")

    def test_chat_stream_and_unicode(self):
        self.c.chat([{"role": "user", "content": "oi"}])
        self.wait()
        self.assertEqual(self.results, ["Olá"])
        self.assertEqual("".join(self.tokens), "Olá")
        self.assertFalse(self.errors)

    def test_eof_fim_is_raw(self):
        self.c.complete("abc", "", "// API\n")
        self.wait()
        payload = Handler.payloads[-1]
        self.assertTrue(payload["raw"])
        self.assertIn("<|fim_suffix|><|fim_middle|>", payload["prompt"])
        self.assertEqual(self.results, ["Olá"])

    def test_model_error_is_reported(self):
        self.c.chat([], model="missing")
        self.wait()
        self.assertIn("model missing", self.errors[0])
        self.assertFalse(self.results)

    def test_models_list(self):
        self.c.list_models()
        self.wait()
        self.assertEqual(self.models, [[DEFAULT_MODEL]])

    def test_cancel_drops_late_signals(self):
        self.c.chat([])
        self.c.cancel()
        events(80)
        self.assertFalse(self.results)
        self.assertFalse(self.errors)
        self.assertFalse(self.c.busy)

    def test_timeout_cancels_request(self):
        self.c.chat([])
        self.c._timeout()
        events(80)
        self.assertFalse(self.c.busy)
        self.assertEqual(len(self.errors), 1)
        self.assertFalse(self.results)

    def test_offline_error_is_actionable(self):
        # Reserva/libera uma porta sem serviço, sem depender do Ollama real.
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.c.base_url = f"http://127.0.0.1:{port}"
        self.c.list_models()
        self.wait()
        self.assertIn("ollama serve", self.errors[0])


class MainWindowIntegrationTests(unittest.TestCase):
    def test_panel_wiring_and_close_cancel_requests(self):
        from ui.main_window import MainWindow
        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "test.ini"), QSettings.Format.IniFormat)
            settings.setValue("project_dir", tmp)
            with patch("ui.main_window.QSettings", return_value=settings), \
                 patch("ui.main_window.QTimer.singleShot"), \
                 patch("ui.repl_panel.ReplPanel._start_python"):
                window = MainWindow()
            window.show()
            APP.processEvents()
            with patch.object(window._ai, "check_connection"):
                window._toolbar._btn_ai.click()
                self.assertTrue(window._ai_panel.isVisible())
                self.assertTrue(window._toolbar._btn_ai.isChecked())
                self.assertIs(window._main_splitter.widget(2), window._ai_panel)
                window._menubar._actions["ai_chat"].trigger()
                self.assertFalse(window._ai_panel.isVisible())
            window.close()
            self.assertFalse(window._ai._context_timer.isActive())
            self.assertFalse(window._ai.chat.busy)
            window.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
