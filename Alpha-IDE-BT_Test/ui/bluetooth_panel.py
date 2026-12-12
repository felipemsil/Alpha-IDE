"""
ui/bluetooth_panel.py — Aba Bluetooth do painel inferior.

Envia firmware .bin ao M5Stack Cardputer ADV pelo launcher BLE da Alpha IDE
(protocolo em PROTOCOLO_BLE.md). Toda a conversa BLE roda em BleWorker;
este widget só recebe sinais.
"""
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QLineEdit, QComboBox, QProgressBar, QFileDialog,
)
from PyQt6.QtCore import QSettings, QCoreApplication, pyqtSignal

from core.theme import BG_TOPBAR, TEXT_MUTED
from core.ble_transfer import BleWorker, ErroBle, MODOS, analisar_bin, bleak_disponivel
from ui.bottom_panel import TerminalOutput

_EDIT = ("background:#111; color:#ddd; border:1px solid #333;"
         "border-radius:3px; padding:2px 6px; font-size:11px;")
_COMBO = ("QComboBox{background:#111;color:#ddd;border:1px solid #333;"
          "border-radius:3px;padding:2px 4px;font-size:11px;}"
          "QComboBox::drop-down{border:none;}"
          "QComboBox QAbstractItemView{background:#1e1e1e;color:#ddd;}")
_BTN = ("QPushButton{background:#222;color:#888;border:none;"
        "border-radius:3px;padding:0 8px;font-size:11px;}"
        "QPushButton:hover{background:#333;color:#bbb;}"
        "QPushButton:disabled{color:#444;}")
_BTN_VERDE = ("QPushButton{background:#1a3a1a;color:#6dba6d;border:none;"
              "border-radius:3px;padding:0 10px;font-size:11px;}"
              "QPushButton:hover{background:#1e4a1e;}"
              "QPushButton:checked{background:#3a1a1a;color:#e07070;}"
              "QPushButton:checked:hover{background:#4a1e1e;}"
              "QPushButton:disabled{background:#1a1a1a;color:#444;}")
_PROGRESSO = ("QProgressBar{background:#111;border:1px solid #333;border-radius:3px;"
              "color:#aaa;font-size:10px;text-align:center;}"
              "QProgressBar::chunk{background:#2f6f2f;border-radius:2px;}")


class BluetoothPanel(QWidget):
    """Buscar → Conectar → escolher .bin → Enviar (SD ou OTA)."""

    message = pyqtSignal(str, str)   # resumo para o Terminal principal

    def __init__(self, parent=None, worker_factory=None):
        super().__init__(parent)
        self._settings = QSettings("OrangePiGPIO", "IDE")
        self._worker_factory = worker_factory or BleWorker
        self._worker = None
        self._conectado = False
        self._ocupado = False
        self._enviando = False
        self._nomes: dict[str, str] = {}
        self._tem_bleak = bleak_disponivel()
        self._build()
        self._restaurar()
        self._atualizar_botoes()
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

    # ── Construção ───────────────────────────────────────────────────────────

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._barra_aparelho())
        root.addWidget(self._barra_envio())
        self._output = TerminalOutput()
        self._output.clear()
        root.addWidget(self._output, 1)
        self._output.log(
            "Bluetooth (BLE) — envia firmware .bin ao Cardputer ADV pelo launcher Alpha.", "muted")
        if self._tem_bleak:
            self._output.log(
                "Abra o launcher no Cardputer, clique em Buscar, escolha o aparelho "
                "(★ = launcher Alpha) e Conectar.", "info")
        else:
            self._output.log(
                "A biblioteca bleak não está instalada: python -m pip install bleak", "err")

    def _barra(self):
        bar = QWidget()
        bar.setFixedHeight(30)
        bar.setStyleSheet(f"background: {BG_TOPBAR}; border-bottom: 1px solid #1e1e1e;")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(6)
        return bar, lay

    @staticmethod
    def _rotulo(texto: str) -> QLabel:
        lbl = QLabel(texto)
        lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")
        return lbl

    @staticmethod
    def _botao(texto: str, estilo: str, slot) -> QPushButton:
        btn = QPushButton(texto)
        btn.setFixedHeight(22)
        btn.setStyleSheet(estilo)
        btn.clicked.connect(slot)
        return btn

    def _barra_aparelho(self) -> QWidget:
        bar, lay = self._barra()
        self._combo = QComboBox()
        self._combo.setMinimumWidth(280)
        self._combo.setStyleSheet(_COMBO)
        self._combo.currentIndexChanged.connect(lambda _: self._atualizar_botoes())
        self._btn_buscar = self._botao("Buscar", _BTN, self._buscar)
        self._btn_conectar = self._botao("● Conectar", _BTN_VERDE, self._alternar_conexao)
        self._btn_conectar.setCheckable(True)
        self._status = QLabel("Desconectado")
        self._status.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")
        btn_limpar = self._botao("Limpar", _BTN, lambda: self._output.clear())

        lay.addWidget(self._rotulo("Aparelho:"))
        lay.addWidget(self._combo)
        lay.addWidget(self._btn_buscar)
        lay.addWidget(self._btn_conectar)
        lay.addWidget(self._status)
        lay.addStretch(1)
        lay.addWidget(btn_limpar)
        return bar

    def _barra_envio(self) -> QWidget:
        bar, lay = self._barra()
        self._arquivo = QLineEdit()
        self._arquivo.setPlaceholderText("Arquivo .bin do Cardputer ADV")
        self._arquivo.setStyleSheet(_EDIT)
        self._arquivo.editingFinished.connect(self._analisar_arquivo)
        self._btn_escolher = self._botao("…", _BTN, self._escolher)
        self._modo = QComboBox()
        self._modo.setStyleSheet(_COMBO)
        for chave, texto in MODOS.items():
            self._modo.addItem(texto, chave)
        self._btn_enviar = self._botao("▲ Enviar", _BTN_VERDE, self._enviar)
        self._btn_cancelar = self._botao("Cancelar", _BTN, self._cancelar)
        self._progresso = QProgressBar()
        self._progresso.setFixedWidth(160)
        self._progresso.setFixedHeight(16)
        self._progresso.setRange(0, 100)
        self._progresso.setValue(0)
        self._progresso.setStyleSheet(_PROGRESSO)

        lay.addWidget(self._rotulo("Firmware:"))
        lay.addWidget(self._arquivo, 1)
        lay.addWidget(self._btn_escolher)
        lay.addWidget(self._modo)
        lay.addWidget(self._btn_enviar)
        lay.addWidget(self._btn_cancelar)
        lay.addWidget(self._progresso)
        return bar

    def _restaurar(self):
        self._arquivo.setText(str(self._settings.value("bluetooth/firmware", "") or ""))
        idx = self._modo.findData(self._settings.value("bluetooth/modo", "sd"))
        if idx >= 0:
            self._modo.setCurrentIndex(idx)
        endereco = str(self._settings.value("bluetooth/endereco", "") or "")
        if endereco:
            nome = str(self._settings.value("bluetooth/nome", "") or "Último aparelho")
            self._nomes[endereco] = nome
            self._combo.addItem(f"{nome}  {endereco}", endereco)

    # ── Worker ───────────────────────────────────────────────────────────────

    def _obter_worker(self):
        if self._worker is None:
            w = self._worker_factory(self)
            w.log_line.connect(self._output.log)
            w.devices_found.connect(self._ao_encontrar)
            w.connected.connect(self._ao_conectar)
            w.disconnected.connect(self._ao_desconectar)
            w.progress.connect(self._ao_progresso)
            w.busy_changed.connect(self._ao_ocupado)
            w.upload_finished.connect(self._ao_terminar_envio)
            self._worker = w
        return self._worker

    def shutdown(self):
        """Desconecta e encerra a thread do Bluetooth (ao fechar a IDE)."""
        if self._worker is not None:
            self._worker.stop()
            self._worker = None

    # ── Ações ────────────────────────────────────────────────────────────────

    def _buscar(self):
        self._obter_worker().scan(5.0)

    def _alternar_conexao(self):
        if self._conectado:
            self._obter_worker().disconnect_device()
        else:
            endereco = self._combo.currentData()
            if not endereco:
                self._output.log("Clique em Buscar e escolha o Cardputer na lista.", "warn")
            else:
                self._obter_worker().connect_to(endereco)
        self._atualizar_botoes()

    def _escolher(self):
        atual = self._arquivo.text().strip()
        pasta = str(Path(atual).parent) if atual else ""
        caminho, _ = QFileDialog.getOpenFileName(
            self, "Escolher firmware do Cardputer ADV", pasta,
            "Firmware ESP32 (*.bin);;Todos os arquivos (*)")
        if caminho:
            self._arquivo.setText(caminho)
            self._analisar_arquivo()

    def _analisar_arquivo(self) -> bool:
        caminho = self._arquivo.text().strip()
        if not caminho:
            return False
        try:
            info = analisar_bin(Path(caminho).name, Path(caminho).read_bytes())
        except OSError as exc:
            self._output.log(f"Não consegui ler {caminho}: {exc}", "err")
            return False
        except ErroBle as exc:
            self._output.log(str(exc), "err")
            return False
        self._output.log(info.descricao, "info")
        if info.tipo == "completa" and self._modo.currentData() == "ota":
            self._output.log(
                "Imagem completa em OTA: o launcher grava só a parte do aplicativo.", "muted")
        return True

    def _enviar(self):
        if not self._conectado:
            self._output.log("Conecte ao Cardputer antes de enviar.", "warn")
            return
        if not self._analisar_arquivo():
            if not self._arquivo.text().strip():
                self._output.log("Escolha um arquivo .bin.", "warn")
            return
        caminho = self._arquivo.text().strip()
        modo = self._modo.currentData()
        self._settings.setValue("bluetooth/firmware", caminho)
        self._settings.setValue("bluetooth/modo", modo)
        self._progresso.setValue(0)
        self._progresso.setFormat("%p%")
        if self._obter_worker().send_file(caminho, modo):
            self._enviando = True
        self._atualizar_botoes()

    def _cancelar(self):
        if self._worker is not None:
            self._worker.cancel()

    # ── Sinais do worker ─────────────────────────────────────────────────────

    def _ao_encontrar(self, lista: list):
        atual = self._combo.currentData() or self._settings.value("bluetooth/endereco", "")
        self._combo.blockSignals(True)
        self._combo.clear()
        for a in lista:
            self._nomes[a["endereco"]] = a["nome"]
            rssi = f"  {a['rssi']} dBm" if a.get("rssi") is not None else ""
            estrela = "★ " if a["alpha"] else ""
            self._combo.addItem(f"{estrela}{a['nome']}  {a['endereco']}{rssi}", a["endereco"])
        idx = self._combo.findData(atual)
        self._combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._combo.blockSignals(False)
        alpha = sum(1 for a in lista if a["alpha"])
        if not lista:
            self._output.log("Nenhum aparelho BLE encontrado. O Bluetooth do PC está ligado?", "warn")
        elif alpha:
            self._output.log(f"{len(lista)} aparelho(s); {alpha} com o launcher Alpha (★).", "ok")
        else:
            self._output.log(
                f"{len(lista)} aparelho(s), nenhum com o launcher Alpha. "
                "Ele está aberto no Cardputer?", "warn")
        self._atualizar_botoes()

    def _ao_conectar(self, nome: str, saudacao: str):
        self._conectado = True
        endereco = self._combo.currentData() or ""
        self._settings.setValue("bluetooth/endereco", endereco)
        self._settings.setValue("bluetooth/nome", self._nomes.get(endereco, nome))
        extra = f" — {saudacao}" if saudacao else ""
        self._status.setText(f"Conectado: {nome}{extra}")
        self._status.setStyleSheet("color: #6dba6d; font-size: 11px;")
        self.message.emit(f"Bluetooth: conectado a {nome}{extra}", "ok")
        self._atualizar_botoes()

    def _ao_desconectar(self):
        self._conectado = False
        self._status.setText("Desconectado")
        self._status.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")
        self._atualizar_botoes()

    def _ao_progresso(self, feito: int, total: int):
        if total > 0:
            self._progresso.setValue(int(feito * 100 / total))
            self._progresso.setFormat(f"{feito // 1024} / {total // 1024} KB")

    def _ao_ocupado(self, ocupado: bool):
        self._ocupado = ocupado
        self._atualizar_botoes()

    def _ao_terminar_envio(self, ok: bool, msg: str):
        self._enviando = False
        if ok:
            self._progresso.setValue(100)
        self.message.emit(f"Bluetooth: {msg}", "ok" if ok else "err")
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        livre = self._tem_bleak and not self._ocupado
        self._btn_buscar.setEnabled(livre and not self._conectado)
        self._btn_conectar.setEnabled(
            livre and (self._conectado or self._combo.currentData() is not None))
        self._btn_conectar.setChecked(self._conectado)
        self._btn_conectar.setText("■ Desconectar" if self._conectado else "● Conectar")
        self._btn_enviar.setEnabled(livre and self._conectado)
        self._btn_cancelar.setEnabled(self._enviando)
        self._combo.setEnabled(livre and not self._conectado)
