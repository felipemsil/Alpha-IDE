"""
ui/library_manager.py — Gerenciador de bibliotecas por plataforma.

Mostra só as bibliotecas da placa + linguagem selecionadas na barra inferior:
    PIC18F4550 · C (XC8)        → bibliotecas/pic18_xc8
    ESP32 / UNO R4 · Arduino    → arduino-cli
    Pico / ESP32 · MicroPython  → /lib da placa (mpremote)

Abas: Catálogo · Instaladas · Instalar manualmente.
"Adicionar ao código" emite `adicionar_ao_codigo(linha)` para a MainWindow.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QLineEdit,
    QTextEdit, QWidget, QScrollArea, QFrame, QSizePolicy, QTabWidget,
    QComboBox, QFileDialog, QMessageBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread

from core.libraries import (
    Biblioteca, ErroBiblioteca, Plataforma, backend_para,
)

_ICONE_PLATAFORMA = {"pic18_xc8": "🔴", "arduino": "⚡", "micropython": "🐍"}


# ── Tarefa em thread ──────────────────────────────────────────────────────────

class _Tarefa(QThread):
    """Roda fn(log) fora da UI. Resultado/erro voltam por sinal."""
    linha     = pyqtSignal(str)
    concluida = pyqtSignal(object)
    falhou    = pyqtSignal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self.concluida.emit(self._fn(self.linha.emit))
        except ErroBiblioteca as exc:
            self.falhou.emit(str(exc))
        except Exception as exc:                      # noqa: BLE001 — mostra ao usuário
            self.falhou.emit(f"Erro inesperado: {exc}")


# ── Card de biblioteca ────────────────────────────────────────────────────────

_BTN = {
    "verde":    ("#1a3a1a", "#6dba6d", "#1e4a1e"),
    "vermelho": ("#3a1a1a", "#f66",    "#4a1a1a"),
    "azul":     ("#1a2a3a", "#5aaaee", "#1e3a4a"),
}


def _estilo_btn(btn: QPushButton, cor: str):
    bg, fg, hover = _BTN[cor]
    btn.setStyleSheet(
        f"QPushButton {{ background:{bg}; color:{fg}; border:none; border-radius:3px;"
        f" font-size:11px; padding:0 10px; }}"
        f"QPushButton:hover {{ background:{hover}; }}"
        "QPushButton:disabled { background:#222; color:#555; }"
    )


class _CardBiblioteca(QFrame):
    instalar  = pyqtSignal(object, str)     # (Biblioteca, versão)
    remover   = pyqtSignal(object)
    adicionar = pyqtSignal(object)

    def __init__(self, bib: Biblioteca, pode_instalar: bool = True, parent=None):
        super().__init__(parent)
        self.bib = bib
        self._pode_instalar = pode_instalar
        self.setObjectName("Card")
        self.setStyleSheet(
            "#Card { background:#1e1e1e; border:1px solid #2a2a2a; border-radius:4px; }"
            "#Card:hover { border-color:#3a3a3a; }"
            "QLabel { background:transparent; border:none; }"
        )
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)

        topo = QHBoxLayout()
        nome = QLabel(bib.nome)
        nome.setStyleSheet("color:#e8e8e8; font-size:13px; font-weight:bold;")
        topo.addWidget(nome)
        if bib.autor:
            autor = QLabel(f"por {bib.autor}")
            autor.setStyleSheet("color:#555; font-size:11px;")
            topo.addWidget(autor)
        topo.addStretch(1)
        if bib.origem == "ide":
            selo = QLabel("Alpha IDE")
            selo.setStyleSheet("color:#e8720c; font-size:10px;")
            topo.addWidget(selo)
        lay.addLayout(topo)

        if bib.descricao:
            desc = QLabel(bib.descricao)
            desc.setWordWrap(True)
            desc.setStyleSheet("color:#888; font-size:11px;")
            lay.addWidget(desc)

        tags = [t for t in bib.tags if t]
        if tags:
            t = QLabel("  ".join(f"[{x}]" for x in tags))
            t.setStyleSheet("color:#8a3a3a; font-size:10px;")
            lay.addWidget(t)

        base = QHBoxLayout()
        base.setSpacing(6)
        if bib.instalada:
            status = f"✓ instalada ({bib.instalada})" if bib.instalada not in ("instalada", "—") \
                else "✓ instalada"
            cor = "#6dba6d"
        else:
            status, cor = "não instalada", "#555"
        self._status = QLabel(status)
        self._status.setStyleSheet(f"color:{cor}; font-size:10px;")
        base.addWidget(self._status)
        base.addStretch(1)

        self._versao = QComboBox()
        self._versao.addItems(list(reversed(bib.versoes)) or ["—"])
        self._versao.setFixedHeight(24)
        self._versao.setMinimumWidth(90)
        self._versao.setToolTip("Versão")
        self._versao.setStyleSheet(
            "QComboBox { background:#111; color:#bbb; border:1px solid #333; border-radius:3px;"
            " padding:0 6px; font-size:11px; }"
            "QComboBox QAbstractItemView { background:#1e1e1e; color:#ccc; }"
        )
        self._versao.setEnabled(len(bib.versoes) > 1)
        base.addWidget(self._versao)

        self._btn_instalar = QPushButton()
        self._btn_instalar.setFixedHeight(24)
        self._btn_instalar.clicked.connect(
            lambda: self.instalar.emit(self.bib, self._versao.currentText())
        )
        self._btn_remover = QPushButton("Remover")
        self._btn_remover.setFixedHeight(24)
        self._btn_remover.clicked.connect(lambda: self.remover.emit(self.bib))
        self._btn_adicionar = QPushButton("Adicionar ao código")
        self._btn_adicionar.setFixedHeight(24)
        self._btn_adicionar.setToolTip(bib.incluir)
        self._btn_adicionar.clicked.connect(lambda: self.adicionar.emit(self.bib))
        _estilo_btn(self._btn_instalar, "verde")
        _estilo_btn(self._btn_remover, "vermelho")
        _estilo_btn(self._btn_adicionar, "azul")
        for b in (self._btn_instalar, self._btn_remover, self._btn_adicionar):
            base.addWidget(b)
        lay.addLayout(base)
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        b = self.bib
        instalavel = self._pode_instalar
        self._btn_instalar.setText("Reinstalar" if b.instalada else "Instalar")
        self._btn_instalar.setVisible(instalavel)
        self._btn_remover.setVisible(bool(b.instalada) and b.removivel)
        self._btn_adicionar.setVisible(bool(b.instalada) and bool(b.incluir))

    def set_ocupado(self, ocupado: bool):
        for w in (self._btn_instalar, self._btn_remover, self._btn_adicionar, self._versao):
            w.setEnabled(not ocupado and (w is not self._versao or len(self.bib.versoes) > 1))


# ── Janela ────────────────────────────────────────────────────────────────────

class LibraryManagerDialog(QDialog):
    adicionar_ao_codigo = pyqtSignal(str)
    alterado            = pyqtSignal()            # instalou/removeu algo

    ABA_CATALOGO, ABA_INSTALADAS, ABA_MANUAL = range(3)

    def __init__(self, plataforma: Plataforma | None, porta: str = "",
                 liberar_porta=None, aba_inicial: int = 0, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bibliotecas — Alpha IDE")
        self.resize(760, 600)
        self.setMinimumSize(640, 480)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet("QDialog { background:#1a1a1a; color:#ccc; } QLabel { color:#aaa; }")

        self._plataforma = plataforma
        self._backend = None
        self._tarefas: list[_Tarefa] = []
        self._ocupado = False
        self._catalogo: list[Biblioteca] = []
        self._instaladas: list[Biblioteca] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._cabecalho())

        if plataforma is None:
            root.addWidget(self._sem_plataforma(), 1)
        else:
            try:
                self._backend = backend_para(plataforma, porta, liberar_porta)
            except ErroBiblioteca as exc:
                root.addWidget(self._mensagem(str(exc)), 1)
            else:
                root.addWidget(self._abas(aba_inicial), 1)
                root.addWidget(self._painel_log())
        root.addWidget(self._rodape())

        if self._backend is not None:
            self._carregar()

    # ── Construção ────────────────────────────────────────────────────────────
    def _cabecalho(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(52)
        w.setStyleSheet("background:#111; border-bottom:1px solid #2a2a2a;")
        l = QHBoxLayout(w)
        l.setContentsMargins(16, 0, 16, 0)
        titulo = QLabel("Bibliotecas")
        titulo.setStyleSheet("color:#eee; font-size:15px;")
        l.addWidget(titulo)
        l.addStretch(1)
        p = self._plataforma
        chip = QLabel(
            f"{_ICONE_PLATAFORMA.get(p.id, '')} {p.titulo}" if p else "nenhuma placa compatível"
        )
        chip.setObjectName("chip_plataforma")
        chip.setStyleSheet(
            "color:#ddd; background:#262626; border:1px solid #3a3a3a; border-radius:10px;"
            " padding:3px 12px; font-size:11px;"
        )
        l.addWidget(chip)
        return w

    def _mensagem(self, texto: str) -> QWidget:
        lbl = QLabel(texto)
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color:#777; font-size:12px; padding:40px;")
        return lbl

    def _sem_plataforma(self) -> QWidget:
        return self._mensagem(
            "Selecione na barra inferior uma placa e linguagem com bibliotecas:\n\n"
            "🔴  PIC18F4550 · C (XC8)\n"
            "⚡  ESP32 / ESP32-S3 / ESP32-C3 / UNO R4 WiFi · C (Arduino)\n"
            "🐍  Raspberry Pi Pico / ESP32 · Python (MicroPython)"
        )

    def _abas(self, aba_inicial: int) -> QWidget:
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet("""
            QTabWidget::pane { border:none; background:#1a1a1a; }
            QTabBar::tab { background:#141414; color:#666; padding:8px 18px;
                           border-top:2px solid transparent; font-size:12px; }
            QTabBar::tab:selected { color:#ddd; border-top:2px solid #6B1414; background:#1a1a1a; }
            QTabBar::tab:hover { color:#aaa; }
        """)
        self._tabs.addTab(self._aba_lista(catalogo=True), "Catálogo")
        self._tabs.addTab(self._aba_lista(catalogo=False), "Instaladas")
        self._tabs.addTab(self._aba_manual(), "Instalar manualmente")
        self._tabs.setCurrentIndex(aba_inicial)
        return self._tabs

    def _aba_lista(self, catalogo: bool) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        barra = QWidget()
        barra.setStyleSheet("background:#161616; border-bottom:1px solid #222;")
        bl = QHBoxLayout(barra)
        bl.setContentsMargins(12, 6, 12, 6)
        busca = QLineEdit()
        arduino = self._plataforma.id == "arduino"
        busca.setPlaceholderText(
            "Buscar no índice do Arduino (Enter)..." if (catalogo and arduino)
            else "Filtrar por nome, autor ou tag..."
        )
        busca.setStyleSheet(
            "QLineEdit { background:#0e0e0e; color:#ccc; border:1px solid #333;"
            " border-radius:3px; padding:4px 10px; font-size:11px; }"
            "QLineEdit:focus { border-color:#6B1414; }"
        )
        bl.addWidget(busca, 1)
        contagem = QLabel("")
        contagem.setStyleSheet("color:#555; font-size:10px; border:none;")
        bl.addWidget(contagem)
        btn_atualizar = QPushButton("↻")
        btn_atualizar.setFixedSize(26, 24)
        btn_atualizar.setToolTip("Recarregar")
        btn_atualizar.setStyleSheet(
            "QPushButton { background:#222; color:#888; border:none; border-radius:3px; }"
            "QPushButton:hover { color:#ddd; }"
        )
        btn_atualizar.clicked.connect(self._carregar)
        bl.addWidget(btn_atualizar)
        lay.addWidget(barra)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background:#1a1a1a; border:none; }"
            "QScrollBar:vertical { background:#111; width:8px; }"
            "QScrollBar::handle:vertical { background:#333; border-radius:4px; min-height:20px; }"
        )
        cont = QWidget()
        cont.setStyleSheet("background:#1a1a1a;")
        cards = QVBoxLayout(cont)
        cards.setContentsMargins(12, 10, 12, 10)
        cards.setSpacing(8)
        cards.addStretch(1)
        scroll.setWidget(cont)
        lay.addWidget(scroll, 1)

        if catalogo:
            self._busca_cat, self._cards_cat, self._cont_cat = busca, cards, contagem
            if arduino:
                busca.returnPressed.connect(self._buscar_arduino)
                busca.textChanged.connect(lambda t: t or self._render(True))
            else:
                busca.textChanged.connect(lambda _t: self._render(True))
        else:
            self._busca_inst, self._cards_inst, self._cont_inst = busca, cards, contagem
            busca.textChanged.connect(lambda _t: self._render(False))
        return w

    def _aba_manual(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        pid = self._plataforma.id
        textos = {
            "pic18_xc8": (
                "Instale uma biblioteca C para o PIC a partir de uma pasta ou .zip.\n"
                "A pasta precisa ter os arquivos .h e .c na raiz. Ela será copiada para\n"
                "bibliotecas/pic18_xc8/ e o Ctrl+R passa a compilá-la junto quando\n"
                "o programa fizer #include \"nome.h\"."
            ),
            "arduino": (
                "Instale uma biblioteca Arduino a partir de uma pasta ou .zip (por exemplo,\n"
                "baixado do GitHub). Ela será copiada para a pasta de bibliotecas do\n"
                "arduino-cli (Documentos/Arduino/libraries)."
            ),
            "micropython": (
                "Copie módulos .py/.mpy (ou uma pasta de pacote) para /lib da placa.\n"
                "A placa precisa estar conectada."
            ),
        }
        explicacao = QLabel(textos[pid])
        explicacao.setStyleSheet("color:#999; font-size:12px;")
        lay.addWidget(explicacao)

        botoes = QHBoxLayout()
        if pid == "micropython":
            b1 = QPushButton("Escolher arquivos .py / .mpy...")
            b1.clicked.connect(self._manual_arquivos_py)
        else:
            b1 = QPushButton("Escolher arquivo .zip...")
            b1.clicked.connect(self._manual_zip)
        b2 = QPushButton("Escolher pasta...")
        b2.clicked.connect(self._manual_pasta)
        for b in (b1, b2):
            b.setFixedHeight(30)
            _estilo_btn(b, "verde")
            botoes.addWidget(b)
        botoes.addStretch(1)
        lay.addLayout(botoes)
        self._manual_resultado = QLabel("")
        self._manual_resultado.setWordWrap(True)
        self._manual_resultado.setStyleSheet("font-size:12px;")
        lay.addWidget(self._manual_resultado)
        lay.addStretch(1)
        return w

    def _painel_log(self) -> QWidget:
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setFixedHeight(110)
        self._log.setStyleSheet(
            "QTextEdit { background:#0e0e0e; color:#888; border:none; border-top:1px solid #2a2a2a;"
            " font-size:10px; font-family:Consolas,monospace; padding:4px 12px; }"
        )
        return self._log

    def _rodape(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(44)
        w.setStyleSheet("background:#111; border-top:1px solid #2a2a2a;")
        l = QHBoxLayout(w)
        l.setContentsMargins(14, 8, 14, 8)
        self._status = QLabel("")
        self._status.setStyleSheet("color:#777; font-size:11px;")
        l.addWidget(self._status, 1)
        fechar = QPushButton("Fechar")
        fechar.setStyleSheet(
            "QPushButton { background:#2a2a2a; color:#aaa; border:none; border-radius:3px;"
            " padding:4px 14px; font-size:12px; }"
            "QPushButton:hover { background:#333; color:#fff; }"
        )
        fechar.clicked.connect(self.accept)
        l.addWidget(fechar)
        return w

    # ── Tarefas ───────────────────────────────────────────────────────────────
    def _rodar(self, fn, ao_concluir, mensagem: str):
        if self._ocupado:
            self._status.setText("Aguarde a operação atual terminar...")
            return
        self._ocupado = True
        self._status.setText(mensagem)
        tarefa = _Tarefa(fn, self)
        tarefa.linha.connect(self._log.append)
        tarefa.concluida.connect(lambda r: self._fim_tarefa(ao_concluir, r))
        tarefa.falhou.connect(self._falha_tarefa)
        tarefa.finished.connect(lambda: self._tarefas.remove(tarefa) if tarefa in self._tarefas else None)
        tarefa.finished.connect(tarefa.deleteLater)
        self._tarefas.append(tarefa)
        tarefa.start()

    def _fim_tarefa(self, ao_concluir, resultado):
        self._ocupado = False
        self._status.setText("")
        ao_concluir(resultado)

    def _falha_tarefa(self, msg: str):
        self._ocupado = False
        self._status.setText("")
        self._log.append(f"✗ {msg}")
        if hasattr(self, "_manual_resultado"):
            self._manual_resultado.setStyleSheet("color:#f66; font-size:12px;")
            self._manual_resultado.setText(msg)
        for card in self._todos_cards():
            card.set_ocupado(False)

    def closeEvent(self, event):
        if self._ocupado:
            self._status.setText("Aguarde a operação terminar antes de fechar.")
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self):
        if self._ocupado:
            self._status.setText("Aguarde a operação terminar antes de fechar.")
            return
        super().reject()

    def accept(self):
        if self._ocupado:
            self._status.setText("Aguarde a operação terminar antes de fechar.")
            return
        super().accept()

    # ── Carregamento e renderização ───────────────────────────────────────────
    def _carregar(self):
        backend = self._backend

        def fn(log):
            cat = backend.catalogo(log)
            inst = [b for b in cat if b.instalada]
            if self._plataforma.id != "pic18_xc8":
                nomes = {b.nome for b in inst}
                try:
                    extras = [b for b in backend.listar(log) if b.nome not in nomes]
                except ErroBiblioteca as exc:
                    log(str(exc))
                    extras = []
                inst += extras
            return cat, inst

        self._rodar(fn, self._carregado, "Carregando bibliotecas...")

    def _carregado(self, resultado):
        self._catalogo, self._instaladas = resultado
        self._render(True)
        self._render(False)

    def _limpar_cards(self, layout: QVBoxLayout):
        while layout.count() > 1:
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def _todos_cards(self) -> list[_CardBiblioteca]:
        cards = []
        for lay in (getattr(self, "_cards_cat", None), getattr(self, "_cards_inst", None)):
            if lay is None:
                continue
            for i in range(lay.count()):
                w = lay.itemAt(i).widget()
                if isinstance(w, _CardBiblioteca):
                    cards.append(w)
        return cards

    def _render(self, catalogo: bool, libs: list[Biblioteca] | None = None):
        if catalogo:
            layout, busca, contagem = self._cards_cat, self._busca_cat, self._cont_cat
            fonte = self._catalogo if libs is None else libs
        else:
            layout, busca, contagem = self._cards_inst, self._busca_inst, self._cont_inst
            fonte = self._instaladas
        filtro = busca.text().strip().lower()
        if libs is None and catalogo and self._plataforma.id == "arduino":
            filtro = ""          # no Arduino, a busca do catálogo é pelo Enter
        visiveis = [
            b for b in fonte
            if not filtro or filtro in f"{b.nome} {b.autor} {b.descricao} {' '.join(b.tags)}".lower()
        ]
        self._limpar_cards(layout)
        for b in visiveis:
            card = _CardBiblioteca(b, pode_instalar=self._plataforma.id != "pic18_xc8")
            card.instalar.connect(self._instalar)
            card.remover.connect(self._remover)
            card.adicionar.connect(lambda bib: self.adicionar_ao_codigo.emit(bib.incluir))
            layout.insertWidget(layout.count() - 1, card)
        contagem.setText(f"{len(visiveis)} biblioteca(s)")
        if not visiveis:
            vazio = QLabel("Nenhuma biblioteca instalada." if not catalogo
                           else "Nenhuma biblioteca encontrada.")
            vazio.setAlignment(Qt.AlignmentFlag.AlignCenter)
            vazio.setStyleSheet("color:#444; font-size:12px; padding:30px;")
            layout.insertWidget(0, vazio)

    def _buscar_arduino(self):
        termo = self._busca_cat.text().strip()
        if not termo:
            self._render(True)
            return
        instaladas = {b.nome: b.instalada for b in self._instaladas}

        def fn(log):
            libs = self._backend.buscar(termo, log)
            for b in libs:
                b.instalada = instaladas.get(b.nome, "")
            return libs

        self._rodar(fn, lambda libs: self._render(True, libs[:60]), f"Buscando '{termo}'...")

    # ── Ações ─────────────────────────────────────────────────────────────────
    def _instalar(self, bib: Biblioteca, versao: str):
        if versao in ("—", "mais recente"):
            versao = ""
        self._log.clear()
        self._rodar(lambda log: self._backend.instalar(bib, versao, log),
                    lambda _r: self._pos_alteracao(f"✓ {bib.nome} instalada."),
                    f"Instalando {bib.nome} {versao}...")

    def _remover(self, bib: Biblioteca):
        box = QMessageBox(self)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setWindowTitle("Remover biblioteca")
        box.setText(f"Remover '{bib.nome}'?")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        self._log.clear()
        self._rodar(lambda log: self._backend.remover(bib, log),
                    lambda _r: self._pos_alteracao(f"✓ {bib.nome} removida."),
                    f"Removendo {bib.nome}...")

    def _pos_alteracao(self, msg: str):
        self._log.append(msg)
        self.alterado.emit()
        self._carregar()

    def _manual(self, origem):
        self._log.clear()
        self._manual_resultado.setText("")

        def ok(nome):
            self._manual_resultado.setStyleSheet("color:#6dba6d; font-size:12px;")
            self._manual_resultado.setText(f"✓ Instalada: {nome}")
            self._pos_alteracao(f"✓ {nome} instalada manualmente.")

        self._rodar(lambda log: self._backend.instalar_manual(origem, log), ok,
                    "Instalando biblioteca...")

    def _manual_zip(self):
        caminho, _ = QFileDialog.getOpenFileName(self, "Biblioteca .zip", str(Path.home()),
                                                 "Arquivo ZIP (*.zip)")
        if caminho:
            self._manual(Path(caminho))

    def _manual_pasta(self):
        caminho = QFileDialog.getExistingDirectory(self, "Pasta da biblioteca", str(Path.home()))
        if caminho:
            self._manual(Path(caminho))

    def _manual_arquivos_py(self):
        caminhos, _ = QFileDialog.getOpenFileNames(self, "Módulos MicroPython", str(Path.home()),
                                                   "MicroPython (*.py *.mpy)")
        if caminhos:
            self._manual([Path(c) for c in caminhos])
