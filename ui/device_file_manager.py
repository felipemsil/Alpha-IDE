"""
ui/device_file_manager.py — Gerenciador de arquivos do dispositivo MicroPython.

Estilo Thonny: lista local (topo) + lista do dispositivo (base) com
botões de transferência. Todas as operações usam mpremote fs via
a venv fixa (core/tools_paths.py).
"""

import threading
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal, QObject
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QMenu, QInputDialog, QFileDialog,
    QMessageBox,
)


# ── Worker para operações mpremote fs ─────────────────────────────────────────

class _FsWorker(QObject):
    """Executa um comando mpremote fs em thread separada."""
    done = pyqtSignal(int, str, str)   # (returncode, stdout, stderr)

    def __init__(self, cmd: list):
        super().__init__()
        self._cmd = cmd

    def run(self):
        import subprocess, sys
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            r = subprocess.run(
                self._cmd, capture_output=True, text=True,
                timeout=15, creationflags=flags,
            )
            self.done.emit(r.returncode, r.stdout, r.stderr)
        except subprocess.TimeoutExpired:
            self.done.emit(-1, "", "Timeout na operação (>15s)")
        except Exception as e:
            self.done.emit(-1, "", str(e))


# ── Widget principal ───────────────────────────────────────────────────────────

class DeviceFileManager(QWidget):
    """
    Painel de gerenciamento de arquivos:
    - Topo  : arquivos locais da pasta do projeto
    - Base  : arquivos na memória do dispositivo MicroPython
    - Centro: botões Enviar / Baixar
    """

    _SS_LIST = (
        "QListWidget{background:#141414;border:none;color:#ccc;"
        "font-size:11px;font-family:monospace;}"
        "QListWidget::item{padding:3px 8px;border-bottom:1px solid #1a1a1a;}"
        "QListWidget::item:selected{background:#264f78;color:#fff;}"
        "QListWidget::item:hover{background:#1e1e1e;}"
    )
    _SS_HDR = (
        "background:#111;color:#555;font-size:10px;"
        "letter-spacing:.06em;padding:3px 8px;"
        "border-bottom:1px solid #2a2a2a;"
    )
    _SS_BTN = (
        "QPushButton{background:#1e1e1e;color:#888;border:1px solid #2a2a2a;"
        "border-radius:3px;padding:3px 8px;font-size:10px;}"
        "QPushButton:hover{background:#252525;color:#ccc;border-color:#444;}"
        "QPushButton:disabled{background:#111;color:#333;border-color:#1a1a1a;}"
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._port: str = ""
        self._local_dir: Path = Path.home()
        self._busy = False        # operação em andamento
        self._threads: list = []
        self._build()

    # ── Construção da UI ──────────────────────────────────────────────────────

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Seção local ──────────────────────────────────────────────────────
        hdr_local = QWidget()
        hdr_local.setFixedHeight(22)
        hdr_local.setStyleSheet(self._SS_HDR)
        hl = QHBoxLayout(hdr_local)
        hl.setContentsMargins(8, 0, 4, 0)
        hl.addWidget(QLabel("LOCAL"))
        hl.addStretch(1)
        root.addWidget(hdr_local)

        self._local_list = QListWidget()
        self._local_list.setStyleSheet(self._SS_LIST)
        self._local_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._local_list.customContextMenuRequested.connect(
            self._local_context_menu
        )
        root.addWidget(self._local_list, 3)

        # ── Botões de transferência ──────────────────────────────────────────
        btn_bar = QWidget()
        btn_bar.setFixedHeight(30)
        btn_bar.setStyleSheet("background:#0e0e0e;border-top:1px solid #222;"
                              "border-bottom:1px solid #222;")
        bl = QHBoxLayout(btn_bar)
        bl.setContentsMargins(4, 3, 4, 3)
        bl.setSpacing(4)

        self._btn_send = QPushButton("→ Enviar")
        self._btn_recv = QPushButton("← Baixar")
        for b in (self._btn_send, self._btn_recv):
            b.setStyleSheet(self._SS_BTN)
            b.setFixedHeight(22)
        self._btn_send.clicked.connect(self._send_to_device)
        self._btn_recv.clicked.connect(self._recv_from_device)
        bl.addWidget(self._btn_send)
        bl.addWidget(self._btn_recv)
        root.addWidget(btn_bar)

        # ── Seção dispositivo ────────────────────────────────────────────────
        hdr_dev = QWidget()
        hdr_dev.setFixedHeight(22)
        hdr_dev.setStyleSheet(self._SS_HDR)
        hd = QHBoxLayout(hdr_dev)
        hd.setContentsMargins(8, 0, 4, 0)
        hd.addWidget(QLabel("DISPOSITIVO"))
        hd.addStretch(1)
        self._btn_refresh = QPushButton("↻")
        self._btn_refresh.setFixedSize(18, 18)
        self._btn_refresh.setToolTip("Atualizar lista do dispositivo")
        self._btn_refresh.setStyleSheet(
            "QPushButton{background:#222;border:none;color:#555;"
            "border-radius:3px;font-size:11px;}"
            "QPushButton:hover{color:#aaa;}"
        )
        self._btn_refresh.clicked.connect(self.refresh_device)
        hd.addWidget(self._btn_refresh)
        root.addWidget(hdr_dev)

        self._device_list = QListWidget()
        self._device_list.setStyleSheet(self._SS_LIST)
        self._device_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._device_list.customContextMenuRequested.connect(
            self._device_context_menu
        )
        root.addWidget(self._device_list, 3)

        # ── Status bar ───────────────────────────────────────────────────────
        self._status = QLabel("Conecte uma placa MicroPython.")
        self._status.setStyleSheet(
            "color:#555;font-size:10px;padding:3px 8px;"
            "background:#0a0a0a;border-top:1px solid #1a1a1a;"
        )
        self._status.setWordWrap(True)
        root.addWidget(self._status)

    # ── API pública ───────────────────────────────────────────────────────────

    def set_port(self, port: str):
        self._port = port
        if port:
            self._status.setText(f"Porta: {port}")
            self.refresh_local()
            self.refresh_device()
        else:
            self._status.setText("Conecte uma placa MicroPython.")
            self._device_list.clear()

    def set_local_dir(self, path: Path):
        self._local_dir = path
        self.refresh_local()

    def refresh_local(self):
        self._local_list.clear()
        try:
            files = sorted(self._local_dir.iterdir(),
                           key=lambda f: (f.is_dir(), f.name))
            for f in files:
                icon = "📁" if f.is_dir() else "📄"
                item = QListWidgetItem(f"{icon} {f.name}")
                item.setData(Qt.ItemDataRole.UserRole, str(f))
                if f.is_dir():
                    item.setForeground(QColor("#888"))
                self._local_list.addItem(item)
        except Exception as e:
            self._set_status(f"Erro local: {e}", error=True)

    def refresh_device(self):
        if not self._port:
            return
        self._set_status("Listando arquivos da placa...")
        self._device_list.clear()
        self._run_fs(["ls", "/"], self._on_ls_done)

    # ── Operações ─────────────────────────────────────────────────────────────

    def _send_to_device(self):
        item = self._local_list.currentItem()
        if not item:
            return
        local = Path(item.data(Qt.ItemDataRole.UserRole))
        if local.is_dir():
            self._set_status("Envio de pastas não suportado — selecione um arquivo.", error=True)
            return
        self._set_status(f"Enviando {local.name}...")
        self._run_fs(
            ["cp", str(local), f":{local.name}"],
            lambda rc, out, err: self._on_simple_done(rc, err, f"{local.name} enviado."),
        )

    def _recv_from_device(self):
        item = self._device_list.currentItem()
        if not item:
            return
        dev_name = item.data(Qt.ItemDataRole.UserRole)
        if not dev_name:
            return
        dest = self._local_dir / Path(dev_name).name
        self._set_status(f"Baixando {dev_name}...")
        self._run_fs(
            ["cp", f":{dev_name}", str(dest)],
            lambda rc, out, err: self._on_simple_done(rc, err, f"{dev_name} baixado para {dest.name}."),
        )

    def _delete_device(self, dev_path: str):
        self._set_status(f"Apagando {dev_path}...")
        self._run_fs(
            ["rm", f":{dev_path}"],
            lambda rc, out, err: self._on_simple_done(rc, err, f"{dev_path} apagado."),
        )

    def _mkdir_device(self):
        name, ok = QInputDialog.getText(self, "Nova pasta", "Nome da pasta:")
        if not ok or not name.strip():
            return
        self._set_status(f"Criando pasta /{name}...")
        self._run_fs(
            ["mkdir", f":/{name.strip()}"],
            lambda rc, out, err: self._on_simple_done(rc, err, f"Pasta /{name} criada."),
        )

    def _rename_device(self, old_path: str):
        name, ok = QInputDialog.getText(
            self, "Renomear", "Novo nome:", text=Path(old_path).name
        )
        if not ok or not name.strip():
            return
        new_path = str(Path(old_path).parent / name.strip())
        self._set_status(f"Renomeando {old_path} → {new_path}...")
        # mpremote não tem rename — cp + rm
        def _after_cp(rc, out, err):
            if rc == 0:
                self._run_fs(
                    ["rm", f":{old_path}"],
                    lambda rc2, _, err2: self._on_simple_done(
                        rc2, err2, f"Renomeado para {name}."
                    ),
                )
            else:
                self._on_simple_done(rc, err, "")
        self._run_fs(["cp", f":{old_path}", f":{new_path}"], _after_cp)

    # ── Menus de contexto ─────────────────────────────────────────────────────

    def _device_context_menu(self, pos):
        item = self._device_list.itemAt(pos)
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#1e1e1e;color:#ccc;border:1px solid #333;"
            "border-radius:4px;padding:4px 0;}"
            "QMenu::item{padding:5px 16px;}"
            "QMenu::item:selected{background:#264f78;}"
        )
        a_refresh = menu.addAction("↻ Atualizar")
        a_mkdir   = menu.addAction("Nova pasta")
        if item:
            menu.addSeparator()
            dev_path = item.data(Qt.ItemDataRole.UserRole)
            a_rename = menu.addAction("Renomear")
            a_del    = menu.addAction("Apagar")
        action = menu.exec(self._device_list.viewport().mapToGlobal(pos))
        if action == a_refresh:
            self.refresh_device()
        elif action == a_mkdir:
            self._mkdir_device()
        elif item and action == a_rename:
            self._rename_device(dev_path)
        elif item and action == a_del:
            self._delete_device(dev_path)

    def _local_context_menu(self, pos):
        item = self._local_list.itemAt(pos)
        if not item:
            return
        local = Path(item.data(Qt.ItemDataRole.UserRole))
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#1e1e1e;color:#ccc;border:1px solid #333;"
            "border-radius:4px;padding:4px 0;}"
            "QMenu::item{padding:5px 16px;}"
            "QMenu::item:selected{background:#264f78;}"
        )
        a_send = menu.addAction("→ Enviar para placa")
        action = menu.exec(self._local_list.viewport().mapToGlobal(pos))
        if action == a_send:
            self._local_list.setCurrentItem(item)
            self._send_to_device()

    # ── mpremote fs helpers ───────────────────────────────────────────────────

    def _mpremote_cmd(self) -> list:
        from core.tools_paths import MPREMOTE
        if not MPREMOTE.exists():
            return []
        cmd = [str(MPREMOTE)]
        if self._port:
            cmd += ["connect", self._port]
        return cmd

    def _run_fs(self, args: list, callback):
        base = self._mpremote_cmd()
        if not base:
            self._set_status(
                "mpremote não encontrado. Abra Gerenciador de Placas e instale "
                "'Raspberry Pi Pico (MicroPython)'.",
                error=True,
            )
            return
        cmd = base + ["fs"] + args
        worker = _FsWorker(cmd)
        worker.done.connect(lambda rc, out, err: callback(rc, out, err))

        t = threading.Thread(
            target=worker.run, daemon=True
        )
        self._threads.append(t)
        t.start()

    def _on_ls_done(self, rc: int, stdout: str, stderr: str):
        self._device_list.clear()
        if rc != 0:
            self._set_status(
                stderr.strip() or f"Erro ao listar (código {rc})", error=True
            )
            return
        # Formato de saída do mpremote fs ls:
        #   "       139 boot.py"   (arquivo)
        #   "           lib/"      (diretório, sem tamanho)
        count = 0
        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) == 2:
                try:
                    size = int(parts[0])
                    name = parts[1].strip()
                    is_dir = name.endswith("/")
                    display = f"{'📁' if is_dir else '📄'} {name}  ({size} B)"
                    dev_path = f"/{name.rstrip('/')}" if is_dir else f"/{name}"
                except ValueError:
                    # Sem tamanho numérico → diretório
                    name = parts[1].strip()
                    display = f"📁 {name}"
                    dev_path = f"/{name.rstrip('/')}"
            elif len(parts) == 1:
                name = parts[0].strip()
                is_dir = name.endswith("/")
                display = f"{'📁' if is_dir else '📄'} {name}"
                dev_path = f"/{name.rstrip('/')}"
            else:
                continue
            item = QListWidgetItem(display)
            item.setData(Qt.ItemDataRole.UserRole, dev_path)
            self._device_list.addItem(item)
            count += 1
        self._set_status(f"{count} arquivo(s) na placa.")

    def _on_simple_done(self, rc: int, stderr: str, success_msg: str):
        if rc == 0:
            self._set_status(success_msg)
            self.refresh_device()
        else:
            self._set_status(
                stderr.strip() or f"Operação falhou (código {rc})", error=True
            )

    def _set_status(self, msg: str, *, error: bool = False):
        self._status.setText(msg)
        color = "#f66" if error else "#555"
        self._status.setStyleSheet(
            f"color:{color};font-size:10px;padding:3px 8px;"
            "background:#0a0a0a;border-top:1px solid #1a1a1a;"
        )

    # ── Aviso de porta ocupada ────────────────────────────────────────────────

    def warn_if_busy(self, is_busy: bool) -> bool:
        """
        Retorna True se a porta está ocupada (script rodando / monitor ativo).
        Exibe aviso ao usuário. Deve ser chamado antes de qualquer operação.
        """
        if is_busy:
            self._set_status(
                "Pare a execução/monitor serial antes de gerenciar arquivos.",
                error=True,
            )
        return is_busy
