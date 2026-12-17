"""
ui/editor.py — Editor Python/C com syntax highlight, breakpoints e autocomplete.
"""

import re
from PyQt6.QtWidgets import QWidget, QPlainTextEdit, QTextEdit
from PyQt6.QtGui import (
    QPainter, QColor, QTextFormat, QFont,
    QSyntaxHighlighter, QTextCharFormat, QFontMetrics,
    QTextCursor, QTextDocument,
)
from PyQt6.QtCore import Qt, QRect, QSize, pyqtSignal

from core.theme import (
    BG_EDITOR, TEXT_MAIN, SYN_KW, SYN_FN, SYN_STR,
    SYN_NUM, SYN_CMT, SYN_TYPE, SYN_GPIO, SYN_INC,
)

_GPIO_METHODS = [
    "setboard", "setmode", "setup", "cleanup", "setwarnings",
    "output", "input",
    "add_event_detect", "remove_event_detect", "add_event_callback",
    "wait_for_edge", "event_detected",
    "PWM", "start", "stop", "ChangeDutyCycle", "ChangeFrequency",
    "wiringPiSetup", "pinMode", "digitalWrite", "digitalRead",
    "pullUpDnControl", "delay", "delayMicroseconds",
    "analogRead", "analogWrite",
]

_GPIO_CONSTANTS = [
    "BCM", "BOARD", "OUT", "IN", "HIGH", "LOW",
    "PUD_UP", "PUD_DOWN", "PUD_OFF",
    "PC", "PCPCPLUS", "ZERO", "ZEROPLUS", "ZEROPLUS2H3",
    "ZEROPLUS2H5", "ONE", "ONEPLUS", "LITE", "LITEPLUS",
    "LITE2", "TWO", "TWOPLUS", "THREE", "THREE_LTS",
    "FOUR_LTS", "FIVE_PRO", "FOUR_PRO",
    "RISING", "FALLING", "BOTH",
    "SUNXI", "CUSTOM",
]

_GPIO_MODULES = [
    "GPIO", "machine",
    "time", "sleep",
    "threading", "Thread",
    "sys", "os", "signal",
    "smbus", "spidev",
]

# Prefixos de módulo reconhecidos para autocomplete
_MODULE_PREFIXES = ("GPIO.", "machine.", "time.", "os.")


class PythonHighlighter(QSyntaxHighlighter):

    STATE_NORMAL  = 0
    STATE_STR3_DQ = 1
    STATE_STR3_SQ = 2

    def __init__(self, doc):
        super().__init__(doc)
        self._build_rules()

    def _fmt(self, color: str, bold=False, italic=False) -> QTextCharFormat:
        f = QTextCharFormat()
        f.setForeground(QColor(color))
        if bold:   f.setFontWeight(700)
        if italic: f.setFontItalic(True)
        return f

    def _build_rules(self):
        kw   = self._fmt(SYN_KW)
        fn   = self._fmt(SYN_FN)
        st   = self._fmt(SYN_STR)
        num  = self._fmt(SYN_NUM)
        cmt  = self._fmt(SYN_CMT, italic=True)
        typ  = self._fmt(SYN_TYPE)
        gpio = self._fmt(SYN_GPIO)
        blt  = self._fmt(SYN_INC)
        dec  = self._fmt(SYN_GPIO)

        _keywords = [
            "False","None","True","and","as","assert","async","await",
            "break","class","continue","def","del","elif","else","except",
            "finally","for","from","global","if","import","in","is",
            "lambda","nonlocal","not","or","pass","raise","return",
            "try","while","with","yield",
        ]
        _builtins = [
            "print","len","range","type","int","str","float","list","dict",
            "tuple","set","bool","open","input","enumerate","zip","map",
            "filter","sorted","reversed","max","min","sum","abs","round",
            "isinstance","issubclass","hasattr","getattr","setattr","delattr",
            "super","property","staticmethod","classmethod","repr","hex","bin",
            "oct","chr","ord","format","vars","dir","id","hash","callable",
            "iter","next","any","all","bytes","bytearray","memoryview",
            "Exception","ValueError","TypeError","RuntimeError","IOError",
            "OSError","KeyboardInterrupt","StopIteration","GeneratorExit",
        ]

        self._rules: list[tuple] = []
        self._rules.append((re.compile(r'^#!.+'),         cmt))
        self._rules.append((re.compile(r'^#.*coding.*'),  cmt))
        for w in _keywords:
            self._rules.append((re.compile(r'\b' + w + r'\b'), kw))
        for b in _builtins:
            self._rules.append((re.compile(r'\b' + b + r'\b'), blt))
        for c in _GPIO_CONSTANTS:
            self._rules.append((re.compile(r'\b' + re.escape(c) + r'\b'), gpio))
        for m in _GPIO_MODULES:
            self._rules.append((re.compile(r'\b' + re.escape(m) + r'\b'), gpio))
        for mth in _GPIO_METHODS:
            self._rules.append((re.compile(r'\.' + re.escape(mth) + r'\b'), gpio))
        self._rules.append((re.compile(r'\bclass\s+([A-Za-z_]\w*)'), typ))
        self._rules.append((re.compile(r'\bdef\s+([A-Za-z_]\w*)'),   fn))
        self._rules.append((re.compile(r'\b([A-Za-z_]\w*)\s*(?=\()'), fn))
        self._rules.append((re.compile(r'@[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*'), dec))
        self._rules.append((re.compile(
            r'\b(0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+'
            r'|\d+\.\d*([eE][+-]?\d+)?|\d+[jJ]|\d+)\b'
        ), num))
        _str_prefix = r'(?:f|r|b|fr|rb|br|rf|bf)?'
        self._rules.append((re.compile(_str_prefix + r'"(?:[^"\\]|\\.)*"'), st))
        self._rules.append((re.compile(_str_prefix + r"'(?:[^'\\]|\\.)*'"), st))
        self._cmt_re    = re.compile(r'#[^\n]*')
        self._cmt_fmt   = cmt
        self._str_fmt   = st
        self._tri_dq_open = re.compile(r'"""')
        self._tri_sq_open = re.compile(r"'''")

    def highlightBlock(self, text: str):
        prev = self.previousBlockState()
        if prev == self.STATE_STR3_DQ:
            end = text.find('"""')
            if end == -1:
                self.setFormat(0, len(text), self._str_fmt)
                self.setCurrentBlockState(self.STATE_STR3_DQ)
                return
            self.setFormat(0, end + 3, self._str_fmt)
            self._highlight_inline(text[end + 3:], offset=end + 3)
            self.setCurrentBlockState(self.STATE_NORMAL)
            return
        if prev == self.STATE_STR3_SQ:
            end = text.find("'''")
            if end == -1:
                self.setFormat(0, len(text), self._str_fmt)
                self.setCurrentBlockState(self.STATE_STR3_SQ)
                return
            self.setFormat(0, end + 3, self._str_fmt)
            self._highlight_inline(text[end + 3:], offset=end + 3)
            self.setCurrentBlockState(self.STATE_NORMAL)
            return
        self.setCurrentBlockState(self.STATE_NORMAL)
        self._highlight_inline(text, offset=0)
        for pattern, state in [
            (self._tri_dq_open, self.STATE_STR3_DQ),
            (self._tri_sq_open, self.STATE_STR3_SQ),
        ]:
            m = pattern.search(text)
            if m:
                close_pat = '"""' if state == self.STATE_STR3_DQ else "'''"
                rest = text[m.start() + 3:]
                if close_pat not in rest:
                    self.setFormat(m.start(), len(text) - m.start(), self._str_fmt)
                    self.setCurrentBlockState(state)
                    return
                else:
                    close_idx = rest.find(close_pat)
                    total_end = m.start() + 3 + close_idx + 3
                    self.setFormat(m.start(), total_end - m.start(), self._str_fmt)

    def _highlight_inline(self, text: str, offset: int = 0):
        for pattern, fmt in self._rules:
            for m in pattern.finditer(text):
                self.setFormat(offset + m.start(), m.end() - m.start(), fmt)
        for m in self._cmt_re.finditer(text):
            self.setFormat(offset + m.start(), m.end() - m.start(), self._cmt_fmt)


class CHighlighter(QSyntaxHighlighter):
    KEYWORDS = [
        "if","else","while","for","return","void","int","char","float",
        "double","long","short","unsigned","static","inline","volatile",
        "const","struct","typedef","enum","switch","case","break",
        "continue","extern","sizeof","define","pragma","include",
    ]
    TYPES = ["int","void","char","float","double","long","short",
             "unsigned","bool","size_t","uint8_t","uint16_t","uint32_t"]
    GPIO_WORDS = [
        "pinMode","digitalWrite","digitalRead","delay","delayMicroseconds",
        "wiringPiSetup","pullUpDnControl","analogRead","analogWrite",
        "HIGH","LOW","OUTPUT","INPUT","INPUT_PULLUP","PUD_UP","PUD_DOWN",
    ]

    def __init__(self, doc):
        super().__init__(doc)
        self._rules: list = []
        self._build_rules()

    def _fmt(self, color, bold=False, italic=False):
        f = QTextCharFormat()
        f.setForeground(QColor(color))
        if bold:   f.setFontWeight(700)
        if italic: f.setFontItalic(True)
        return f

    def _build_rules(self):
        kw   = self._fmt(SYN_KW)
        fn   = self._fmt(SYN_FN)
        st   = self._fmt(SYN_STR)
        num  = self._fmt(SYN_NUM)
        cmt  = self._fmt(SYN_CMT, italic=True)
        typ  = self._fmt(SYN_TYPE)
        gpio = self._fmt(SYN_GPIO)

        keywords, c_types, gpio_words = self.KEYWORDS, self.TYPES, self.GPIO_WORDS
        for w in keywords:
            self._rules.append((re.compile(r'\b' + w + r'\b'), kw))
        for t in c_types:
            self._rules.append((re.compile(r'\b' + t + r'\b'), typ))
        for g in gpio_words:
            self._rules.append((re.compile(r'\b' + g + r'\b'), gpio))
        self._rules.append((re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"'), st))
        self._rules.append((re.compile(r"'[^'\\]*(?:\\.[^'\\]*)*'"), st))
        self._rules.append((re.compile(r'\b\d+(\.\d+)?\b'), num))
        self._extra_rules(kw, st, num)
        self._rules.append((re.compile(r'\b([A-Za-z_]\w*)\s*(?=\()'), fn))
        self._cmt_line  = re.compile(r'//[^\n]*')
        self._cmt_start = re.compile(r'/\*')
        self._cmt_end   = re.compile(r'\*/')
        self._cmt_fmt   = cmt

    def _extra_rules(self, kw, st, num):
        """Diretivas e <header> do C (o Verilog usa < e > como operadores)."""
        self._rules.append((re.compile(r'#\s*\w+'), kw))
        self._rules.append((re.compile(r'<[^>]+>'), st))

    def highlightBlock(self, text: str):
        for pattern, fmt in self._rules:
            for m in pattern.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)
        for m in self._cmt_line.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self._cmt_fmt)
        self.setCurrentBlockState(0)
        start = 0
        if self.previousBlockState() != 1:
            m = self._cmt_start.search(text)
            start = m.start() if m else -1
        while start >= 0:
            m_end = self._cmt_end.search(text, start)
            if m_end:
                length = m_end.end() - start
                self.setFormat(start, length, self._cmt_fmt)
                mn = self._cmt_start.search(text, start + length)
                start = mn.start() if mn else -1
            else:
                self.setCurrentBlockState(1)
                self.setFormat(start, len(text) - start, self._cmt_fmt)
                break


class VerilogHighlighter(CHighlighter):
    """Verilog/SystemVerilog: mesmas cores e comentários do C."""
    KEYWORDS = [
        "module","endmodule","input","output","inout","wire","reg","logic",
        "always","always_ff","always_comb","initial","begin","end","if","else",
        "case","casez","casex","endcase","default","assign","parameter",
        "localparam","generate","endgenerate","genvar","for","function",
        "endfunction","task","endtask","posedge","negedge","or","and","not",
    ]
    TYPES = ["integer", "signed", "unsigned"]
    GPIO_WORDS = ["clk", "rst_n", "led"]

    def _extra_rules(self, kw, st, num):
        self._rules.append((re.compile(r"`\w+"), kw))   # `define, `timescale
        self._rules.append((re.compile(r"\b\d*'[sS]?[bodhBODH][0-9a-fA-F_xzXZ?]+"), num))
        self._rules.append((re.compile(r'\$\w+'), kw))   # $display, $clog2


class LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self._editor.line_number_area_paint_event(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            y = event.pos().y()
            block = self._editor.firstVisibleBlock()
            while block.isValid():
                top = round(
                    self._editor.blockBoundingGeometry(block)
                    .translated(self._editor.contentOffset()).top()
                )
                bottom = top + round(self._editor.blockBoundingRect(block).height())
                if top <= y < bottom:
                    self._editor.toggle_breakpoint(block.blockNumber())
                    break
                block = block.next()


class CodeEditor(QPlainTextEdit):
    cursorPositionChanged_signal = pyqtSignal(int, int)
    ai_completion_requested = pyqtSignal()
    ai_suggestion_dismissed = pyqtSignal()

    _PAIRS   = {'(': ')', '[': ']', '{': '}', '"': '"', "'": "'"}
    _CLOSERS = set(_PAIRS.values())

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_appearance()
        self._line_number_area = LineNumberArea(self)
        self._highlighter: QSyntaxHighlighter | None = None
        self.set_language("python")

        self._find_selections:       list = []
        self._lint_selections:       list = []
        self._debug_selections:      list = []
        self._identifier_selections: list = []
        self._error_selections:      list = []
        self._breakpoints:      set[int] = set()   # 0-based line numbers
        self._debug_line:       int = -1
        self._last_highlighted_word: str = ""
        self._completion_popup = None
        self._api_symbols = []
        self._context_snippets = None
        self._ai_suggestion = ""
        self._ai_anchor = None
        self.textChanged.connect(self.clear_ai_suggestion)
        self.cursorPositionChanged.connect(self.clear_ai_suggestion)

        self.blockCountChanged.connect(self._update_line_number_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self._update_line_number_width(0)

    def _setup_appearance(self):
        font = QFont()
        for name in ["SF Mono", "Cascadia Code", "Fira Code", "Consolas",
                     "Menlo", "DejaVu Sans Mono", "Courier New"]:
            test = QFont(name)
            if QFontMetrics(test).averageCharWidth() > 0:
                font = test
                break
        font.setPointSize(12)
        font.setFixedPitch(True)
        self.setFont(font)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(QFontMetrics(font).horizontalAdvance(" ") * 4)
        self.setStyleSheet(f"""
            QPlainTextEdit {{
                background: {BG_EDITOR};
                color: {TEXT_MAIN};
                border: none;
                selection-background-color: #264f78;
                selection-color: #ffffff;
                padding: 8px 0;
            }}
        """)

    def set_language(self, lang: str):
        self._lang = lang
        if self._highlighter:
            self._highlighter.setDocument(None)
            self._highlighter = None
        if lang == "python":
            self._highlighter = PythonHighlighter(self.document())
        elif lang == "c":
            self._highlighter = CHighlighter(self.document())
        elif lang == "verilog":
            self._highlighter = VerilogHighlighter(self.document())

    def current_language(self) -> str:
        return getattr(self, "_lang", "none")

    # ── Teclas inteligentes ───────────────────────────────────────────────────
    def keyPressEvent(self, event):
        key  = event.key()
        mods = event.modifiers()
        text = event.text()
        cur  = self.textCursor()

        if key == Qt.Key.Key_Space and mods == Qt.KeyboardModifier.ControlModifier:
            self._show_api_completions(manual=True)
            return
        if key == Qt.Key.Key_Backslash and mods == Qt.KeyboardModifier.AltModifier:
            self.ai_completion_requested.emit()
            return
        popup = self._completion_popup
        if key == Qt.Key.Key_Escape:
            self.clear_ai_suggestion()
            if popup:
                popup.hide()
            self.ai_suggestion_dismissed.emit()
            return
        if popup and popup.isVisible():
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                delta = 1 if key == Qt.Key.Key_Down else -1
                popup.setCurrentRow((popup.currentRow() + delta) % max(1, popup.count()))
                return
            if key in (Qt.Key.Key_Tab, Qt.Key.Key_Return, Qt.Key.Key_Enter) and not mods:
                if popup.currentItem():
                    popup._on_select(popup.currentItem())
                return
            popup.hide()
        if key == Qt.Key.Key_Tab and not mods and self._ai_suggestion:
            if self._ai_anchor == (self.document().revision(), cur.position()) and not self.isReadOnly():
                suggestion = self._ai_suggestion
                self.clear_ai_suggestion()
                cur.beginEditBlock()
                cur.insertText(suggestion)
                cur.endEditBlock()
                self.setTextCursor(cur)
                return

        # QPlainTextEdit bloqueia escrita em read-only, mas as ações customizadas
        # abaixo usam QTextCursor diretamente e precisam da mesma proteção.
        if self.isReadOnly():
            super().keyPressEvent(event)
            return

        if key == Qt.Key.Key_D and mods == Qt.KeyboardModifier.ControlModifier:
            self._duplicate_line(cur)
            return
        if key == Qt.Key.Key_Tab and not mods:
            if cur.hasSelection():
                self._indent_selection(cur, indent=True)
            else:
                if not self._try_expand_snippet(cur):
                    cur.insertText("    ")
            return
        if key == Qt.Key.Key_Backtab:
            if cur.hasSelection():
                self._indent_selection(cur, indent=False)
            else:
                self._dedent_line(cur)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._smart_enter(cur)
            return
        if key == Qt.Key.Key_Backspace and not cur.hasSelection():
            if self._backspace_pair(cur):
                return
        if text in self._PAIRS and not mods & Qt.KeyboardModifier.ControlModifier:
            if self._auto_pair(cur, text):
                return
        if text in self._CLOSERS and not cur.hasSelection():
            if self._skip_closer(cur, text):
                return

        super().keyPressEvent(event)

        if text == '.':
            self._maybe_show_completions()
        elif (text and re.match(r'[A-Za-z_0-9]', text)) or key == Qt.Key.Key_Backspace:
            self._maybe_show_word_completions()

    def set_api_symbols(self, symbols, snippets=None):
        self._api_symbols = symbols
        self._context_snippets = snippets
        if self._completion_popup:
            self._completion_popup.hide()
        self.clear_ai_suggestion()

    def clear_ai_suggestion(self):
        self._ai_suggestion = ""
        self._ai_anchor = None
        self.viewport().update()

    def set_ai_suggestion(self, text):
        cur = self.textCursor()
        if not text or self.isReadOnly() or cur.hasSelection() or not cur.atBlockEnd():
            return
        if self._completion_popup and self._completion_popup.isVisible():
            return
        self._ai_suggestion = text
        self._ai_anchor = self.document().revision(), cur.position()
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._ai_suggestion or not self.hasFocus():
            return
        painter = QPainter(self.viewport())
        painter.setFont(self.font())
        painter.setPen(QColor("#7b887e"))
        rect = self.cursorRect()
        lines = self._ai_suggestion.splitlines()
        preview = lines[0] if lines and lines[0] else "↵ " + (lines[1].strip() if len(lines) > 1 else "")
        if len(lines) > 1:
            preview += " …"
        preview += "  ⇥ Tab"
        metrics = painter.fontMetrics()
        preview = metrics.elidedText(preview, Qt.TextElideMode.ElideRight,
                                     max(0, self.viewport().width() - rect.x() - 8))
        painter.drawText(rect.x(), rect.y() + metrics.ascent(), preview)
        painter.end()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.clear_ai_suggestion()
        if self._completion_popup:
            self._completion_popup.hide()

    def _smart_enter(self, cur: QTextCursor):
        block_text = cur.block().text()
        indent  = len(block_text) - len(block_text.lstrip())
        spaces  = block_text[:indent]
        if block_text.rstrip().endswith(":"):
            spaces += "    "
        pos        = cur.positionInBlock()
        char_before = block_text[pos - 1] if pos > 0 else ""
        char_after  = block_text[pos]     if pos < len(block_text) else ""
        if char_before in "({[" and char_after in ")}]":
            cur.beginEditBlock()
            cur.insertText("\n" + spaces + "    ")
            saved = cur.position()
            cur.insertText("\n" + spaces)
            cur.setPosition(saved)
            self.setTextCursor(cur)
            cur.endEditBlock()
            return
        cur.insertText("\n" + spaces)

    def _indent_selection(self, cur: QTextCursor, indent: bool):
        start = cur.selectionStart()
        end   = cur.selectionEnd()
        cur.setPosition(start)
        cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cur.beginEditBlock()
        while cur.position() <= end:
            cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            if indent:
                cur.insertText("    ")
                end += 4
            else:
                line   = cur.block().text()
                remove = min(4, len(line) - len(line.lstrip()))
                for _ in range(remove):
                    cur.deleteChar()
                    end = max(end - 1, start)
            if not cur.movePosition(QTextCursor.MoveOperation.NextBlock):
                break
        cur.endEditBlock()

    def _dedent_line(self, cur: QTextCursor):
        line   = cur.block().text()
        remove = min(4, len(line) - len(line.lstrip()))
        if remove:
            cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            cur.beginEditBlock()
            for _ in range(remove):
                cur.deleteChar()
            cur.endEditBlock()

    def _auto_pair(self, cur: QTextCursor, char: str) -> bool:
        close = self._PAIRS[char]
        if char in ('"', "'"):
            pos  = cur.positionInBlock()
            text = cur.block().text()
            if pos < len(text) and text[pos] == close:
                return False
        if cur.hasSelection():
            sel = cur.selectedText()
            cur.insertText(char + sel + close)
            return True
        cur.insertText(char + close)
        cur.movePosition(QTextCursor.MoveOperation.Left)
        self.setTextCursor(cur)
        return True

    def _skip_closer(self, cur: QTextCursor, char: str) -> bool:
        pos  = cur.positionInBlock()
        text = cur.block().text()
        if pos < len(text) and text[pos] == char:
            cur.movePosition(QTextCursor.MoveOperation.Right)
            self.setTextCursor(cur)
            return True
        return False

    def _backspace_pair(self, cur: QTextCursor) -> bool:
        pos  = cur.positionInBlock()
        text = cur.block().text()
        if pos > 0 and pos < len(text):
            before = text[pos - 1]
            after  = text[pos]
            if self._PAIRS.get(before) == after:
                cur.beginEditBlock()
                cur.deleteChar()
                cur.deletePreviousChar()
                cur.endEditBlock()
                return True
        return False

    def _duplicate_line(self, cur: QTextCursor):
        cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cur.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                         QTextCursor.MoveMode.KeepAnchor)
        line = cur.selectedText()
        cur.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        cur.beginEditBlock()
        cur.insertText("\n" + line)
        cur.endEditBlock()

    # ── Números de linha ──────────────────────────────────────────────────────
    def line_number_area_width(self) -> int:
        digits = max(1, len(str(max(1, self.blockCount()))))
        return 20 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect, dy):
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(
                0, rect.y(), self._line_number_area.width(), rect.height()
            )
        if rect.contains(self.viewport().rect()):
            self._update_line_number_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def line_number_area_paint_event(self, event):
        p = QPainter(self._line_number_area)
        p.fillRect(event.rect(), QColor("#191919"))

        block     = self.firstVisibleBlock()
        num       = block.blockNumber()
        top       = round(self.blockBoundingGeometry(block)
                          .translated(self.contentOffset()).top())
        bottom    = top + round(self.blockBoundingRect(block).height())
        h         = self.fontMetrics().height()
        cur_block = self.textCursor().blockNumber()
        w_area    = self._line_number_area.width()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                is_cur   = (num == cur_block)
                is_bp    = (num in self._breakpoints)
                is_debug = (num == self._debug_line)

                if is_debug:
                    p.fillRect(0, top, w_area, h, QColor("#3a3000"))
                elif is_cur:
                    p.fillRect(0, top, w_area, h, QColor("#242424"))

                if is_bp:
                    p.setPen(QColor("#cc3333"))
                    p.setFont(QFont("", 10))
                    p.drawText(2, top, 14, h, Qt.AlignmentFlag.AlignCenter, "●")

                p.setPen(QColor("#c0c0c0" if is_cur else "#3a3a3a"))
                p.drawText(0, top, w_area - 6, h,
                           Qt.AlignmentFlag.AlignRight, str(num + 1))

            block  = block.next()
            top    = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            num   += 1
        p.end()

    # ── Breakpoints ───────────────────────────────────────────────────────────
    def toggle_breakpoint(self, line: int):
        if line in self._breakpoints:
            self._breakpoints.discard(line)
        else:
            self._breakpoints.add(line)
        self._line_number_area.update()

    def set_breakpoint(self, line: int):
        self._breakpoints.add(line)
        self._line_number_area.update()

    def clear_breakpoints(self):
        self._breakpoints.clear()
        self._line_number_area.update()

    # ── Debug line highlight ──────────────────────────────────────────────────
    def highlight_current_debug_line(self, line: int):
        """Destaca a linha atual do debugger (line é 1-based)."""
        self._debug_line = line - 1   # converte para 0-based
        block = self.document().findBlockByLineNumber(self._debug_line)
        self._debug_selections = []
        if block.isValid():
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor("#3a3000"))
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = QTextCursor(block)
            sel.cursor.clearSelection()
            self._debug_selections = [sel]
        self._refresh_extra_selections()
        self._line_number_area.update()
        # Navega até a linha
        if block.isValid():
            cur = QTextCursor(block)
            self.setTextCursor(cur)
            self.centerCursor()

    def clear_debug_highlight(self):
        self._debug_line = -1
        self._debug_selections = []
        self._refresh_extra_selections()
        self._line_number_area.update()

    # ── Ir para linha ─────────────────────────────────────────────────────────
    def go_to_line(self, n: int):
        block = self.document().findBlockByLineNumber(n - 1)
        if block.isValid():
            cur = QTextCursor(block)
            cur.movePosition(QTextCursor.MoveOperation.EndOfLine)
            self.setTextCursor(cur)
            self.centerCursor()

    # ── Cursor / linha atual ──────────────────────────────────────────────────
    def _on_cursor_moved(self):
        if self._completion_popup:
            self._completion_popup.hide()
        cur = self.textCursor()
        self.cursorPositionChanged_signal.emit(
            cur.blockNumber() + 1, cur.columnNumber() + 1
        )
        self._refresh_extra_selections()
        self._line_number_area.update()
        # Highlight de identificadores (Thonny-style)
        word = self.word_under_cursor()
        if word != self._last_highlighted_word:
            self._last_highlighted_word = word
            self.highlight_all_occurrences(word)

    def _refresh_extra_selections(self):
        extra = QTextEdit.ExtraSelection()
        extra.format.setBackground(QColor("#242424"))
        extra.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        extra.cursor = self.textCursor()
        extra.cursor.clearSelection()
        self.setExtraSelections(
            [extra] +
            self._find_selections +
            self._identifier_selections +
            self._lint_selections +
            self._debug_selections +
            self._error_selections
        )

    # ── Carregar conteúdo ─────────────────────────────────────────────────────
    def load_lines(self, lines):
        text = "\n".join("".join(tok.text for tok in line) for line in lines)
        self.setPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    # ── Busca e substituição ──────────────────────────────────────────────────
    def find(self, text: str, forward: bool = True, case_sensitive: bool = False) -> bool:
        if not text:
            return False
        flags = QTextDocument.FindFlag(0)
        if not forward:
            flags |= QTextDocument.FindFlag.FindBackward
        if case_sensitive:
            flags |= QTextDocument.FindFlag.FindCaseSensitively
        found = self.document().find(text, self.textCursor(), flags)
        if found.isNull():
            cur = QTextCursor(self.document())
            if not forward:
                cur.movePosition(QTextCursor.MoveOperation.End)
            found = self.document().find(text, cur, flags)
        if not found.isNull():
            self.setTextCursor(found)
            return True
        return False

    def replace_current(self, old: str, new: str, case_sensitive: bool = False) -> bool:
        cur = self.textCursor()
        if cur.hasSelection():
            compare = cur.selectedText()
            if compare == old or (not case_sensitive and compare.lower() == old.lower()):
                cur.insertText(new)
                return True
        return self.find(old, True, case_sensitive)

    def replace_all(self, old: str, new: str, case_sensitive: bool = False) -> int:
        if not old:
            return 0
        flags = QTextDocument.FindFlag(0)
        if case_sensitive:
            flags |= QTextDocument.FindFlag.FindCaseSensitively
        count = 0
        cur = QTextCursor(self.document())
        cur.beginEditBlock()
        while True:
            found = self.document().find(old, cur, flags)
            if found.isNull():
                break
            found.insertText(new)
            cur = found
            count += 1
        cur.endEditBlock()
        return count

    def highlight_occurrences(self, text: str, case_sensitive: bool = False) -> int:
        self._find_selections = []
        if not text:
            self._refresh_extra_selections()
            return 0
        flags = QTextDocument.FindFlag(0)
        if case_sensitive:
            flags |= QTextDocument.FindFlag.FindCaseSensitively
        selections = []
        cur = QTextCursor(self.document())
        while True:
            found = self.document().find(text, cur, flags)
            if found.isNull():
                break
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor("#504010"))
            sel.cursor = found
            selections.append(sel)
            cur = found
        self._find_selections = selections
        self._refresh_extra_selections()
        return len(selections)

    def count_occurrences(self, text: str, case_sensitive: bool = False) -> int:
        if not text:
            return 0
        flags = QTextDocument.FindFlag(0)
        if case_sensitive:
            flags |= QTextDocument.FindFlag.FindCaseSensitively
        count = 0
        cur = QTextCursor(self.document())
        while True:
            found = self.document().find(text, cur, flags)
            if found.isNull():
                break
            count += 1
            cur = found
        return count

    def highlight_lint_issues(self, issues: list) -> None:
        self._lint_selections = []
        for issue in issues:
            line_num = issue.get("line", 0) - 1
            if line_num < 0:
                continue
            block = self.document().findBlockByLineNumber(line_num)
            if not block.isValid():
                continue
            sel = QTextEdit.ExtraSelection()
            color = QColor("#500000") if issue.get("severity") == "err" else QColor("#504000")
            sel.format.setBackground(color)
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = QTextCursor(block)
            sel.cursor.clearSelection()
            self._lint_selections.append(sel)
        self._refresh_extra_selections()

    # ── Snippets ──────────────────────────────────────────────────────────────
    def _try_expand_snippet(self, cur: QTextCursor) -> bool:
        word = self._word_before_cursor(cur)
        if not word:
            return False
        from core.snippets import SNIPPETS
        snippets = self._context_snippets if self._context_snippets is not None else SNIPPETS
        if word not in snippets:
            return False
        body = snippets[word]["body"]
        for _ in range(len(word)):
            cur.deletePreviousChar()
        # Posiciona no $1 se existir, senão apenas insere
        first_stop = re.search(r'\$1', body)
        if first_stop:
            clean = re.sub(r'\$\d+', '', body)
            before = re.sub(r'\$\d+', '', body[:first_stop.start()])
            cur.insertText(clean)
            # Recalcula posição do cursor no $1
            start = cur.position() - len(clean) + len(before)
            cur.setPosition(start)
        else:
            clean = re.sub(r'\$\d+', '', body)
            cur.insertText(clean)
        self.setTextCursor(cur)
        return True

    def _word_before_cursor(self, cur: QTextCursor) -> str:
        pos  = cur.positionInBlock()
        text = cur.block().text()[:pos]
        m    = re.search(r'[A-Za-z_]\w*$', text)
        return m.group() if m else ""

    # ── Autocomplete ──────────────────────────────────────────────────────────
    def _ensure_popup(self):
        if self._completion_popup is None:
            from ui.autocomplete import CompletionPopup
            self._completion_popup = CompletionPopup(self)
            self._completion_popup.item_selected.connect(self._insert_completion)
        return self._completion_popup

    def _maybe_show_completions(self):
        """Chamado após digitar '.' — detecta prefixo de módulo."""
        cur        = self.textCursor()
        block_text = cur.block().text()[:cur.positionInBlock()]
        matched_prefix = None
        for prefix in _MODULE_PREFIXES:
            if block_text.endswith(prefix):
                matched_prefix = prefix
                break
        if not matched_prefix:
            return
        popup = self._ensure_popup()
        popup.clear()
        popup.populate_completions(matched_prefix)
        if popup.count() == 0:
            return
        self._show_popup(popup)

    def _maybe_show_word_completions(self):
        self._show_api_completions()

    def _show_api_completions(self, manual=False):
        """Lista de APIs da placa e símbolos locais, sem roubar foco do editor."""
        if self.isReadOnly():
            return
        cur  = self.textCursor()
        word = self._word_before_cursor(cur)
        if len(word) < 2 and not manual:
            return
        # Coleta palavras únicas do documento
        doc_text  = self.toPlainText()
        doc_words = list(dict.fromkeys(
            w for w in re.findall(r'[A-Za-z_]\w{2,}', doc_text)
            if w != word
        ))
        popup = self._ensure_popup()
        popup.clear()
        if self._api_symbols:
            popup.populate_symbols(word, self._api_symbols, doc_words, self._context_snippets)
        else:
            popup.populate_word_completions(word, doc_words)
        if popup.count() == 0:
            return
        self._show_popup(popup)

    def _show_popup(self, popup):
        self.clear_ai_suggestion()
        cur_rect   = self.cursorRect()
        pos = self.viewport().mapTo(self, cur_rect.bottomLeft())
        popup.setFixedWidth(min(460, max(160, self.width() - 12)))
        popup.setFixedHeight(min(200, popup.count() * 25 + 8))
        x = max(0, min(pos.x(), self.width() - popup.width() - 4))
        y = pos.y() if pos.y() + popup.height() < self.height() else max(0, pos.y() - popup.height() - cur_rect.height())
        popup.move(x, y)
        popup.show()
        popup.raise_()
        popup.setCurrentRow(0)

    def _insert_completion(self, text: str, kind: str):
        if self.isReadOnly():
            return
        cur = self.textCursor()
        if kind == "completion":
            block_text = cur.block().text()[:cur.positionInBlock()]
            # Remove o prefixo já digitado (incluindo o '.')
            for prefix in _MODULE_PREFIXES:
                idx = block_text.rfind(prefix)
                if idx >= 0:
                    n = len(block_text) - idx
                    for _ in range(n):
                        cur.deletePreviousChar()
                    break
        elif kind in ("snippet", "word"):
            word = self._word_before_cursor(cur)
            for _ in range(len(word)):
                cur.deletePreviousChar()
            # Para snippets com tab stops
            first_stop = re.search(r'\$1', text)
            if first_stop:
                before = re.sub(r'\$\d+', '', text[:first_stop.start()])
                clean  = re.sub(r'\$\d+', '', text)
                cur.insertText(clean)
                start = cur.position() - len(clean) + len(before)
                cur.setPosition(start)
                self.setTextCursor(cur)
                return
            text = re.sub(r'\$\d+', '', text)
        cur.insertText(text)
        self.setTextCursor(cur)

    # ── Palavra sob o cursor ──────────────────────────────────────────────────
    def word_under_cursor(self) -> str:
        """Retorna o identificador sob o cursor (vazio se não for identificador)."""
        cur = self.textCursor()
        cur.select(QTextCursor.SelectionType.WordUnderCursor)
        word = cur.selectedText().strip()
        return word if word.isidentifier() else ""

    # ── Highlight de ocorrências de identificador (Thonny-style, azul) ────────
    def highlight_all_occurrences(self, word: str) -> int:
        """Destaca todas as ocorrências do identificador com fundo azul."""
        self._identifier_selections = []
        if not word or len(word) < 2:
            self._refresh_extra_selections()
            return 0
        flags = QTextDocument.FindFlag(0)
        flags |= QTextDocument.FindFlag.FindWholeWords
        selections = []
        cur = QTextCursor(self.document())
        while True:
            found = self.document().find(word, cur, flags)
            if found.isNull():
                break
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor("#264f78"))
            sel.cursor = found
            selections.append(sel)
            cur = found
        self._identifier_selections = selections
        self._refresh_extra_selections()
        return len(selections)

    # ── Highlight de linha de erro (vermelho, como Thonny) ────────────────────
    def highlight_error_line(self, line: int):
        """Destaca a linha de erro em vermelho escuro."""
        block = self.document().findBlockByLineNumber(line - 1)
        if not block.isValid():
            return
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor("#3a0000"))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        cur = QTextCursor(block)
        cur.clearSelection()
        sel.cursor = cur
        self._error_selections = [sel]
        self._refresh_extra_selections()
        self.setTextCursor(cur)
        self.centerCursor()

    def clear_error_highlight(self):
        self._error_selections = []
        self._refresh_extra_selections()

    # ── Highlight de linha do step debugger (azul) ────────────────────────────
    def highlight_debug_line(self, line: int, color: str = "#1a2a4a"):
        """Destaca a linha atual do step debugger em azul escuro."""
        block = self.document().findBlockByLineNumber(line - 1)
        if not block.isValid():
            return
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(color))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        cur = QTextCursor(block)
        cur.clearSelection()
        sel.cursor = cur
        self._debug_selections = [sel]
        self._debug_line = line - 1
        self._refresh_extra_selections()
        self._line_number_area.update()
        self.setTextCursor(cur)
        self.centerCursor()
