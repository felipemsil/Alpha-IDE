"""
core/ble_transfer.py — Envio de firmware .bin ao M5Stack Cardputer ADV por BLE.

O Cardputer ADV (ESP32-S3) só tem Bluetooth Low Energy. O launcher que roda
nele expõe o serviço "Alpha BLE Upload"; o protocolo está em PROTOCOLO_BLE.md.

SessaoBle fala o protocolo com qualquer cliente no formato do BleakClient
(start_notify, write_gatt_char, mtu_size) — os testes usam um cliente falso.
BleWorker roda o bleak numa QThread com loop asyncio próprio: fora da thread
da interface, o WinRT não disputa o apartamento COM com o Qt.
"""
from __future__ import annotations

import asyncio
import importlib.util
import re
import struct
import threading
import zlib
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

SERVICE_UUID = "5a1f0001-8b3e-4c2d-9f61-a1fa1de0b1e0"
CONTROL_UUID = "5a1f0002-8b3e-4c2d-9f61-a1fa1de0b1e0"
DATA_UUID    = "5a1f0003-8b3e-4c2d-9f61-a1fa1de0b1e0"

PROTOCOLO    = 1
JANELA       = 4096                 # bytes entre dois ACK (um setor de flash)
CHUNK_PADRAO = 180
MAX_FIRMWARE = 8 * 1024 * 1024      # flash do Cardputer ADV (StampS3A, 8 MB)
MAX_TENTATIVAS = 5
MODOS = {
    "sd":  "Salvar no cartão SD",
    "ota": "Instalar e reiniciar (OTA)",
}

_MAGIA_ESP = 0xE9
_CHIP_ESP32S3 = 9
_CHIPS = {0: "ESP32", 2: "ESP32-S2", 5: "ESP32-C3", 9: "ESP32-S3",
          12: "ESP32-C2", 13: "ESP32-C6", 16: "ESP32-H2", 18: "ESP32-P4"}


class ErroBle(Exception):
    """Falha com mensagem pronta para o usuário."""


class _SemResposta(ErroBle):
    """O Cardputer ficou calado além do tempo limite."""


class _Cancelado(Exception):
    pass


def bleak_disponivel() -> bool:
    return importlib.util.find_spec("bleak") is not None


# ══ Análise do .bin ═════════════════════════════════════════════════════════

@dataclass
class InfoFirmware:
    nome: str
    tamanho: int
    crc32: int
    tipo: str           # "app" (só o aplicativo) | "completa" (bootloader + partições + app)
    chip: str

    @property
    def descricao(self) -> str:
        tipo = ("imagem completa (bootloader + partições + app)"
                if self.tipo == "completa" else "aplicativo")
        return (f"{self.nome} — {self.tamanho / 1024:.1f} KB, {tipo}, "
                f"{self.chip}, CRC32 {self.crc32:08x}")


def nome_seguro(nome: str) -> str:
    """Nome sem espaços nem caracteres especiais (o comando START é separado por espaço)."""
    base = re.sub(r"[^A-Za-z0-9._-]", "_", Path(nome).name) or "firmware"
    if not base.lower().endswith(".bin"):
        base += ".bin"
    if len(base) > 64:
        base = base[:60] + ".bin"
    return base


def analisar_bin(nome: str, dados: bytes) -> InfoFirmware:
    """Confere se o arquivo é um firmware de ESP32-S3 e diz de que tipo."""
    if not dados:
        raise ErroBle(f"{nome} está vazio.")
    if len(dados) > MAX_FIRMWARE:
        raise ErroBle(f"{nome} tem {len(dados) / 1048576:.1f} MB; "
                      "a flash do Cardputer ADV tem 8 MB.")
    if len(dados) < 24 or dados[0] != _MAGIA_ESP:
        raise ErroBle(f"{nome} não é um firmware de ESP32: "
                      "o primeiro byte deveria ser 0xE9.")
    chip_id = struct.unpack_from("<H", dados, 12)[0]
    if chip_id != _CHIP_ESP32S3:
        chip = _CHIPS.get(chip_id, f"chip desconhecido ({chip_id})")
        raise ErroBle(f"{nome} foi compilado para {chip}; o Cardputer ADV usa ESP32-S3.")
    # Imagem "merged": tabela de partições (magia AA 50) em 0x8000.
    completa = len(dados) > 0x8002 and dados[0x8000:0x8002] == b"\xaa\x50"
    return InfoFirmware(
        nome=nome_seguro(nome),
        tamanho=len(dados),
        crc32=zlib.crc32(dados) & 0xFFFFFFFF,
        tipo="completa" if completa else "app",
        chip="ESP32-S3",
    )


# ══ Protocolo ═══════════════════════════════════════════════════════════════

class SessaoBle:
    """Uma conexão com o launcher: HELLO, depois START → dados → END."""

    def __init__(self, client, log=None, timeout: float = 10.0, timeout_fim: float = 120.0):
        self._c = client
        self._log = log or (lambda msg, nivel="muted": None)
        self.timeout = timeout
        self.timeout_fim = timeout_fim     # END: conferir CRC e gravar a flash demora
        self.chunk = CHUNK_PADRAO
        self.saudacao = ""
        self._fila: asyncio.Queue | None = None
        self._cancelar = False

    async def iniciar(self) -> str:
        self._fila = asyncio.Queue()
        await self._c.start_notify(CONTROL_UUID, self._ao_notificar)
        resp = await self.comando(f"HELLO {PROTOCOLO}", "OK HELLO")
        partes = resp.split()
        try:
            versao = int(partes[2])
            chunk = int(partes[3]) if len(partes) > 3 else CHUNK_PADRAO
        except (IndexError, ValueError):
            raise ErroBle(f"Resposta inesperada do Cardputer: {resp}")
        if versao != PROTOCOLO:
            raise ErroBle(f"O launcher usa o protocolo {versao}; a IDE fala o {PROTOCOLO}.")
        mtu = int(getattr(self._c, "mtu_size", 23) or 23)
        # 3 bytes do cabeçalho ATT + 4 do offset de cada pacote
        self.chunk = max(16, min(chunk, mtu - 3 - 4))
        self.saudacao = " ".join(partes[4:])
        return resp

    def cancelar(self):
        self._cancelar = True

    def _ao_notificar(self, _caracteristica, dados) -> None:
        texto = bytes(dados).decode("utf-8", "replace").strip()
        if not texto:
            return
        if texto.startswith("INFO "):
            self._log(texto[5:], "info")
            return
        if self._fila is not None:
            self._fila.put_nowait(texto)

    def _esvaziar(self):
        while self._fila is not None and not self._fila.empty():
            self._log(f"Resposta antiga ignorada: {self._fila.get_nowait()}", "muted")

    async def _resposta(self, esperado: str, timeout: float) -> str:
        while True:
            try:
                texto = await asyncio.wait_for(self._fila.get(), timeout)
            except asyncio.TimeoutError:
                raise _SemResposta(f"O Cardputer não respondeu em {timeout:.0f} s "
                                   f"(esperava {esperado}).")
            if texto.startswith("ERR"):
                raise ErroBle("O Cardputer recusou: " + (texto[3:].strip() or "erro sem detalhe"))
            if texto.startswith(esperado):
                return texto
            if texto.startswith("PROG "):
                self._log(f"Gravando no Cardputer: {texto[5:]}", "muted")
                continue
            self._log(f"Resposta ignorada: {texto}", "muted")

    async def comando(self, texto: str, esperado: str, timeout: float | None = None) -> str:
        self._esvaziar()
        await self._c.write_gatt_char(CONTROL_UUID, texto.encode("utf-8"), response=True)
        return await self._resposta(esperado, self.timeout if timeout is None else timeout)

    @staticmethod
    def _ler_ack(resp: str) -> int:
        try:
            return int(resp.split()[1])
        except (IndexError, ValueError):
            raise ErroBle(f"ACK inválido do Cardputer: {resp}")

    async def _abortar(self):
        try:
            await self.comando("ABORT", "OK ABORT", timeout=3)
        except Exception:
            pass

    async def enviar(self, dados: bytes, info: InfoFirmware, modo: str, progresso=None) -> str:
        if modo not in MODOS:
            raise ErroBle(f"Modo de envio desconhecido: {modo}")
        self._cancelar = False
        total = len(dados)
        await self.comando(f"START {modo} {total} {info.crc32:08x} {info.nome}", "OK START")
        enviado = 0
        tentativas = 0
        try:
            while enviado < total:
                fim = min((enviado // JANELA + 1) * JANELA, total)
                pos = enviado
                while pos < fim:
                    if self._cancelar:
                        raise _Cancelado
                    pedaco = dados[pos:min(pos + self.chunk, fim)]
                    await self._c.write_gatt_char(
                        DATA_UUID, struct.pack("<I", pos) + pedaco, response=False)
                    pos += len(pedaco)
                try:
                    recebido = self._ler_ack(await self._resposta("ACK", self.timeout))
                except _SemResposta:
                    # Pacote perdido: o launcher para de contar; SYNC diz até onde chegou.
                    recebido = self._ler_ack(await self.comando("SYNC", "ACK"))
                if recebido == fim:
                    enviado = fim
                    tentativas = 0
                    if progresso:
                        progresso(enviado, total)
                    continue
                if recebido < 0 or recebido > fim:
                    raise ErroBle(f"O Cardputer diz ter recebido {recebido} bytes de {total}.")
                tentativas += 1
                if tentativas > MAX_TENTATIVAS:
                    raise ErroBle("Muitos pacotes perdidos; aproxime o Cardputer e tente de novo.")
                self._log(f"O Cardputer recebeu {recebido} de {fim} bytes; reenviando dali.", "warn")
                enviado = recebido
        except _Cancelado:
            await self._abortar()
            raise ErroBle("Envio cancelado.")
        except ErroBle:
            await self._abortar()
            raise
        return await self.comando("END", "OK END", timeout=self.timeout_fim)


# ══ bleak real ══════════════════════════════════════════════════════════════

async def _buscar_bleak(timeout: float) -> list:
    try:
        from bleak import BleakScanner
    except ImportError:
        raise ErroBle("A biblioteca bleak não está instalada: python -m pip install bleak")
    try:
        achados = await BleakScanner.discover(timeout=timeout, return_adv=True)
    except Exception as exc:
        raise ErroBle(f"Não consegui usar o Bluetooth do computador ({exc}). "
                      "Confira se ele está ligado.")
    return list(achados.values())


def _cliente_bleak(dispositivo, ao_desconectar):
    try:
        from bleak import BleakClient
    except ImportError:
        raise ErroBle("A biblioteca bleak não está instalada: python -m pip install bleak")
    return BleakClient(dispositivo, disconnected_callback=ao_desconectar, timeout=20.0)


# ══ Thread ══════════════════════════════════════════════════════════════════

class BleWorker(QThread):
    """
    Loop asyncio do bleak numa thread própria. Os métodos públicos são
    chamados da thread da interface; o resultado volta só por sinais.
    """

    log_line        = pyqtSignal(str, str)
    devices_found   = pyqtSignal(list)       # [{"nome", "endereco", "rssi", "alpha"}]
    connected       = pyqtSignal(str, str)   # (nome, saudação do launcher)
    disconnected    = pyqtSignal()
    progress        = pyqtSignal(int, int)   # (bytes confirmados, total)
    busy_changed    = pyqtSignal(bool)
    upload_finished = pyqtSignal(bool, str)  # (sucesso, mensagem)

    def __init__(self, parent=None, scanner=None, client_factory=None):
        super().__init__(parent)
        self._scanner = scanner or _buscar_bleak
        self._client_factory = client_factory or _cliente_bleak
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pronto = threading.Event()
        self._aparelhos: dict = {}
        self._client = None
        self._sessao: SessaoBle | None = None
        self._ocupado = False

    # ── thread ───────────────────────────────────────────────────────────────

    def run(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._pronto.set()
        try:
            loop.run_forever()
            pendentes = asyncio.all_tasks(loop)
            for tarefa in pendentes:
                tarefa.cancel()
            if pendentes:
                loop.run_until_complete(asyncio.gather(*pendentes, return_exceptions=True))
            loop.run_until_complete(self._fechar_conexao())
        finally:
            loop.close()
            self._loop = None

    def stop(self):
        if not self.isRunning():
            return
        self.cancel()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
        self.wait(8000)
        self._pronto.clear()

    def _iniciar_op(self, coro) -> bool:
        if self._ocupado:
            coro.close()
            self.log_line.emit("Aguarde a operação Bluetooth atual terminar.", "warn")
            return False
        if not self.isRunning():
            self.start()
        if not self._pronto.wait(5) or self._loop is None:
            coro.close()
            self.log_line.emit("A thread do Bluetooth não iniciou.", "err")
            return False
        self._ocupado = True
        asyncio.run_coroutine_threadsafe(self._executar(coro), self._loop)
        return True

    async def _executar(self, coro):
        self.busy_changed.emit(True)
        try:
            await coro
        except ErroBle as exc:
            self.log_line.emit(str(exc), "err")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.log_line.emit(f"Erro no Bluetooth: {type(exc).__name__}: {exc}", "err")
        finally:
            self._ocupado = False
            self.busy_changed.emit(False)

    # ── API (thread da interface) ────────────────────────────────────────────

    def scan(self, timeout: float = 5.0) -> bool:
        return self._iniciar_op(self._buscar(timeout))

    def connect_to(self, endereco: str) -> bool:
        return self._iniciar_op(self._conectar(endereco))

    def disconnect_device(self) -> bool:
        return self._iniciar_op(self._fechar_conexao())

    def send_file(self, caminho: str, modo: str) -> bool:
        return self._iniciar_op(self._enviar(caminho, modo))

    def cancel(self):
        sessao, loop = self._sessao, self._loop
        if sessao is not None and loop is not None:
            loop.call_soon_threadsafe(sessao.cancelar)

    # ── operações (thread do Bluetooth) ──────────────────────────────────────

    async def _buscar(self, timeout: float):
        self.log_line.emit(f"Procurando aparelhos BLE por {timeout:.0f} s...", "info")
        achados = await self._scanner(timeout)
        self._aparelhos.clear()
        lista = []
        for dispositivo, adv in achados:
            uuids = [str(u).lower() for u in (getattr(adv, "service_uuids", None) or [])]
            nome = (getattr(adv, "local_name", None) or getattr(dispositivo, "name", None)
                    or "(sem nome)")
            self._aparelhos[dispositivo.address] = dispositivo
            lista.append({
                "nome": nome,
                "endereco": dispositivo.address,
                "rssi": getattr(adv, "rssi", None),
                "alpha": SERVICE_UUID in uuids,
            })
        lista.sort(key=lambda a: (not a["alpha"],
                                  -(a["rssi"] if a["rssi"] is not None else -999)))
        self.devices_found.emit(lista)

    async def _conectar(self, endereco: str):
        await self._fechar_conexao()
        dispositivo = self._aparelhos.get(endereco, endereco)
        self.log_line.emit(f"Conectando a {endereco}...", "info")
        client = self._client_factory(dispositivo, self._ao_cair)
        try:
            await client.connect()
        except Exception as exc:
            raise ErroBle(f"Não consegui conectar a {endereco}: {exc}")
        self._client = client
        servicos = getattr(client, "services", None)
        if servicos is not None and servicos.get_service(SERVICE_UUID) is None:
            await self._fechar_conexao()
            raise ErroBle("Esse aparelho não tem o serviço de envio da Alpha IDE. "
                          "O launcher está aberto no Cardputer?")
        sessao = SessaoBle(client, self.log_line.emit)
        try:
            await sessao.iniciar()
        except Exception:
            await self._fechar_conexao()
            raise
        self._sessao = sessao
        nome = getattr(dispositivo, "name", None) or endereco
        self.connected.emit(nome, sessao.saudacao)
        self.log_line.emit(f"Conectado a {nome} (pacotes de {sessao.chunk} bytes).", "ok")

    def _ao_cair(self, _client):
        # Só avisa se a queda não foi pedida (_fechar_conexao já zerou o cliente).
        if self._client is None:
            return
        self._client = None
        self._sessao = None
        self.log_line.emit("A conexão Bluetooth caiu.", "warn")
        self.disconnected.emit()

    async def _fechar_conexao(self):
        client, self._client, self._sessao = self._client, None, None
        if client is None:
            return
        try:
            await client.disconnect()
        except Exception:
            pass
        self.log_line.emit("Desconectado.", "muted")
        self.disconnected.emit()

    async def _enviar(self, caminho: str, modo: str):
        try:
            if self._sessao is None:
                raise ErroBle("Conecte ao Cardputer antes de enviar.")
            if modo not in MODOS:
                raise ErroBle(f"Modo de envio desconhecido: {modo}")
            try:
                dados = Path(caminho).read_bytes()
            except OSError as exc:
                raise ErroBle(f"Não consegui ler {caminho}: {exc}")
            info = analisar_bin(Path(caminho).name, dados)
            self.log_line.emit(f"Enviando {info.descricao} — {MODOS[modo]}", "info")
            inicio = asyncio.get_running_loop().time()
            await self._sessao.enviar(dados, info, modo, self.progress.emit)
        except ErroBle as exc:
            self.upload_finished.emit(False, str(exc))
            raise
        segundos = max(asyncio.get_running_loop().time() - inicio, 0.001)
        msg = (f"{info.nome} enviado em {segundos:.1f} s "
               f"({info.tamanho / 1024 / segundos:.1f} KB/s).")
        self.log_line.emit(msg, "ok")
        self.upload_finished.emit(True, msg)
