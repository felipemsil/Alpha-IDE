"""
core/mikroe_hid_session.py — Sessão HID com o bootloader mikroElektronika.

Igual ao mikroBootloader: assim que o PIC enumera, conecta e SEGURA o
bootloader (INFO → BOOT → SYNC) até o usuário gravar, reiniciar ou
desconectar o USB.

    conectar:  INFO → BOOT → SYNC            (bootloader fica preso)
    gravar:    validar .hex (sem tocar na flash) → ERASE/WRITE bloco a bloco → REBOOT
    reiniciar: REBOOT

Validação reprovada → nada é apagado e a sessão continua segurando o PIC,
para o usuário recompilar e tentar de novo.
"""
from __future__ import annotations

import queue
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal


class MikroeHidSession(QThread):
    """
    Sinais:
        connected(dict)          — bootloader segurado; bootinfo (BootStart, ...)
        lost(bool)               — sessão terminou; True se terminou com REBOOT
        log_line(str, str)       — (mensagem, level) para o terminal da IDE
        upload_progress(int,int) — (blocos_gravados, total_blocos)
        upload_finished(int)     — 0=sucesso, !=0=erro
    """

    connected        = pyqtSignal(dict)
    lost             = pyqtSignal(bool)
    log_line         = pyqtSignal(str, str)
    upload_progress  = pyqtSignal(int, int)
    upload_finished  = pyqtSignal(int)

    _PRESENCE_CHECK_S = 1.0

    def __init__(self, vid: int, pid: int, parent=None):
        super().__init__(parent)
        self._vid = vid
        self._pid = pid
        self._queue: queue.Queue = queue.Queue()
        self.held = False       # BOOT aceito — bootloader segurado
        self.writing = False    # entre o primeiro ERASE e o fim da gravação
        self.busy = False       # upload em processamento
        self._rebooted = False

    # ── API pública (thread-safe) ─────────────────────────────────────────────

    def request_upload(self, hex_path: Path):
        self.busy = True
        self._queue.put(("upload", Path(hex_path)))

    def request_reboot(self):
        self._queue.put(("reboot",))

    # ── QThread ───────────────────────────────────────────────────────────────

    def run(self):
        try:
            self._run_session()
        except Exception as exc:
            self.log_line.emit(f"Erro inesperado na sessão HID: {exc}", "err")
        finally:
            self.held = self.writing = self.busy = False
            # Upload pedido que não chegou a rodar
            while not self._queue.empty():
                if self._queue.get_nowait()[0] == "upload":
                    self.upload_finished.emit(1)
            self.lost.emit(self._rebooted)

    def _run_session(self):
        try:
            import hid as _hid
        except ImportError:
            self.log_line.emit("hidapi não instalado. Execute: pip install hidapi", "err")
            return

        from core.mikroe_uhb.hid.generic import HidApiWrapper
        from core.mikroe_uhb.device import Device

        try:
            h = _hid.device()
            h.open(self._vid, self._pid)
            h.set_nonblocking(False)
        except (IOError, OSError) as exc:
            self.log_line.emit(
                f"Falha ao abrir HID: {exc}\n"
                "  Se o mikroBootloader.exe estiver aberto, feche-o.",
                "err",
            )
            return

        try:
            dev = Device(HidApiWrapper(h))
            # Mesma ordem do mikroe-uhb / mikroBootloader
            try:
                bootinfo = dev.cmd_info()
                dev.cmd_boot()
                dev.cmd_sync()
            except Exception as exc:
                self.log_line.emit(
                    f"Bootloader não respondeu ao conectar: {exc}\n"
                    "  Resete o PIC — a IDE conecta assim que ele enumerar.",
                    "err",
                )
                return

            self.held = True
            bi = {k: bootinfo.get(k, 0) for k in
                  ("McuType", "BootStart", "McuSize", "EraseBlock", "WriteBlock", "BootRev")}
            self.connected.emit(bi)
            self._command_loop(dev, bootinfo, _hid)
        finally:
            try:
                h.close()
            except Exception:
                pass

    def _command_loop(self, dev, bootinfo, _hid):
        while True:
            try:
                cmd = self._queue.get(timeout=self._PRESENCE_CHECK_S)
            except queue.Empty:
                if not _hid.enumerate(self._vid, self._pid):
                    self.log_line.emit("PIC18F4550 desconectado do USB.", "warn")
                    return
                continue

            if cmd[0] == "reboot":
                self.log_line.emit("Liberando PIC (REBOOT) — executando o programa gravado.", "info")
                try:
                    dev.cmd_reboot()
                except Exception:
                    pass
                self._rebooted = True
                return

            if cmd[0] == "upload":
                rc, keep_holding = self._do_upload(dev, bootinfo, cmd[1])
                self.busy = False
                self.upload_finished.emit(rc)
                if not keep_holding:
                    return

    def _do_upload(self, dev, bootinfo, hex_path: Path) -> tuple[int, bool]:
        """Retorna (rc, continuar_segurando)."""
        from core.pic18_hid_flash import build_plan, FlashPlanError

        # 1. Validação completa — nada foi enviado ao PIC ainda
        try:
            plan = build_plan(bootinfo, hex_path)
        except FlashPlanError as exc:
            self.log_line.emit(f"Gravação recusada — nada foi apagado.\n  {exc}", "err")
            return 1, True
        for w in plan.warnings:
            self.log_line.emit(f"  {w}", "warn")
        self.log_line.emit(
            f"  {hex_path.name}: 0x{plan.app_min:04X}–0x{plan.app_max:04X}, "
            f"entrada 0x{plan.app_entry:04X}, {plan.block_count} bloco(s).",
            "muted",
        )

        # 2. Confirma que o bootloader ainda responde antes de apagar
        try:
            dev.cmd_sync()
        except Exception as exc:
            self.log_line.emit(f"Bootloader não respondeu (nada foi apagado): {exc}", "err")
            return 1, False

        # 3. Gravação bloco a bloco (bloco 0 primeiro)
        self.log_line.emit(f"Gravando {plan.block_count} bloco(s)...", "info")
        self.upload_progress.emit(0, plan.block_count)
        self.writing = True
        try:
            plan.kit.transfer(dev, on_progress=lambda d, t: self.upload_progress.emit(d, t))
        except Exception as exc:
            self.writing = False
            self.log_line.emit(
                f"Erro durante a gravação: {exc}\n"
                "  O vetor de reset já aponta para o bootloader: resete o PIC\n"
                "  e grave de novo (Ctrl+E). Não é preciso ICSP.",
                "err",
            )
            return 1, False
        self.writing = False

        # 4. REBOOT — roda a aplicação
        try:
            dev.cmd_reboot()
        except Exception:
            pass
        self._rebooted = True
        self.log_line.emit("✓ Gravação concluída — PIC reiniciando no programa.", "ok")
        return 0, False
