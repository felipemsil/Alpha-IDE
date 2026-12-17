"""Cliente Ollama assíncrono. Todo I/O usa o event loop Qt, sem threads soltas."""
import json

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkProxy, QNetworkReply

DEFAULT_MODEL = "qwen2.5-coder:7b"
OLLAMA_URL = "http://127.0.0.1:11434"


class OllamaClient(QObject):
    token = pyqtSignal(str)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)
    models_ready = pyqtSignal(list)

    def __init__(self, parent=None, base_url=OLLAMA_URL):
        super().__init__(parent)
        self.base_url = base_url.rstrip("/")
        self._manager = QNetworkAccessManager(self)
        self._manager.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._reply = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._timeout)
        self._buffer = b""
        self._text = ""
        self._done = False
        self._error = ""
        self._mode = ""

    @property
    def busy(self):
        return self._reply is not None

    def cancel(self):
        self._timer.stop()
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.abort()
            reply.deleteLater()

    def _timeout(self):
        self.cancel()
        self.failed.emit("O Ollama demorou para responder. Tente novamente ou reduza o contexto.")

    def list_models(self):
        self._start("tags", None, 5000)

    def chat(self, messages, model=DEFAULT_MODEL):
        self._start("chat", {
            "model": model, "messages": messages, "stream": True,
            "keep_alive": "10m",
            "options": {"num_ctx": 8192, "num_predict": 2048, "temperature": 0.2},
        }, 180000)

    def complete(self, prefix, suffix, reference, model=DEFAULT_MODEL):
        # FIM explícito: funciona também no EOF, quando suffix é vazio e o
        # template Ollama do Qwen cairia no modo de conversa.
        prompt = ("<|fim_prefix|>" + reference + prefix +
                  "<|fim_suffix|>" + suffix + "<|fim_middle|>")
        self._start("generate", {
            "model": model, "prompt": prompt, "raw": True, "stream": True,
            "keep_alive": "10m",
            "options": {"num_ctx": 8192, "num_predict": 128, "temperature": 0,
                        "stop": ["<|fim_pad|>", "<|endoftext|>", "<|im_end|>",
                                 "<|fim_prefix|>", "<|fim_suffix|>", "<|fim_middle|>"]},
        }, 90000)

    def _start(self, mode, payload, timeout):
        self.cancel()
        self._mode, self._buffer, self._text = mode, b"", ""
        self._done, self._error = False, ""
        request = QNetworkRequest(QUrl(f"{self.base_url}/api/{mode}"))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        reply = (self._manager.get(request) if payload is None else
                 self._manager.post(request, json.dumps(payload).encode("utf-8")))
        self._reply = reply
        reply.readyRead.connect(lambda: self._read(reply))
        reply.finished.connect(lambda: self._finish(reply))
        self._timer.start(timeout)

    def _read(self, reply):
        if reply is not self._reply:
            return
        self._buffer += bytes(reply.readAll())
        if self._mode == "tags":
            return
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            self._consume(line)

    def _consume(self, line):
        if not line.strip():
            return
        try:
            data = json.loads(line)
            if data.get("error"):
                self._error = str(data["error"])
                return
            piece = (data.get("message", {}).get("content", "")
                     if self._mode == "chat" else data.get("response", ""))
            self._text += piece
            if piece:
                self.token.emit(piece)
            self._done = self._done or bool(data.get("done"))
        except (ValueError, AttributeError, TypeError):
            self._error = "Resposta inválida recebida do Ollama."

    def _finish(self, reply):
        if reply is not self._reply:
            return
        self._read(reply)
        self._timer.stop()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        network_error = reply.error()
        if self._mode != "tags":
            self._consume(self._buffer)
        self._reply = None
        reply.deleteLater()
        if self._error:
            self.failed.emit(self._error + " Verifique o modelo selecionado no Ollama.")
        elif network_error != QNetworkReply.NetworkError.NoError or (status is not None and status >= 400):
            self.failed.emit("Não foi possível acessar o Ollama local. Abra o Ollama ou execute ollama serve.")
        elif self._mode == "tags":
            try:
                data = json.loads(self._buffer)
                self.models_ready.emit([m["name"] for m in data["models"]])
            except (ValueError, KeyError, TypeError):
                self.failed.emit("Lista de modelos inválida recebida do Ollama.")
        elif not self._done:
            self.failed.emit("A resposta foi interrompida antes de terminar. Tente novamente.")
        else:
            self.completed.emit(self._text)
