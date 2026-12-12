"""Envio BLE ao Cardputer com um launcher falso. python -B -m unittest discover -s tests -v"""
import asyncio
import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from core.ble_transfer import (
    CONTROL_UUID, DATA_UUID, JANELA, SERVICE_UUID,
    BleWorker, ErroBle, SessaoBle, analisar_bin, nome_seguro,
)

APP = QApplication.instance() or QApplication([])


def bin_s3(tamanho=10000, completa=False, chip=9):
    dados = bytearray((i * 7 + 3) & 0xFF for i in range(tamanho))
    dados[0] = 0xE9
    dados[12:14] = struct.pack("<H", chip)
    if len(dados) > 0x8002:
        dados[0x8000:0x8002] = b"\xaa\x50" if completa else b"\x00\x00"
    return bytes(dados)


class FakeServices:
    def get_service(self, uuid):
        return object() if uuid == SERVICE_UUID else None


class FakeCardputer:
    """Simula o lado do launcher descrito em PROTOCOLO_BLE.md."""

    def __init__(self, chunk=200, mtu=247, perder=(), versao=1, corromper=False):
        self.chunk, self.mtu_size, self.versao = chunk, mtu, versao
        self.perder = set(perder)
        self.corromper = corromper
        self.cb = None
        self.comandos = []
        self.recebido = bytearray()
        self.total = self.crc = 0
        self.modo = self.nome = None
        self.maior_pacote = 0
        self.services = FakeServices()
        self.conectado = False

    async def connect(self):
        self.conectado = True

    async def disconnect(self):
        self.conectado = False

    async def start_notify(self, uuid, cb):
        assert uuid == CONTROL_UUID
        self.cb = cb

    def _n(self, texto):
        self.cb(None, bytearray(texto.encode()))

    async def write_gatt_char(self, uuid, data, response=None):
        if uuid == CONTROL_UUID:
            assert response is True
            cmd = bytes(data).decode()
            self.comandos.append(cmd)
            p = cmd.split()
            if p[0] == "HELLO":
                self._n(f"OK HELLO {self.versao} {self.chunk} AlphaLauncher 0.1")
            elif p[0] == "START":
                self.modo, self.total, self.crc, self.nome = p[1], int(p[2]), int(p[3], 16), p[4]
                self.recebido = bytearray()
                self._n("OK START")
            elif p[0] == "SYNC":
                self._n(f"ACK {len(self.recebido)}")
            elif p[0] == "END":
                dados = bytes(self.recebido)
                if self.corromper:
                    dados = dados[:-1] + b"\x00"
                self._n("INFO conferindo CRC")
                ok = len(dados) == self.total and (zlib.crc32(dados) & 0xFFFFFFFF) == self.crc
                self._n("OK END" if ok else "ERR CRC")
            elif p[0] == "ABORT":
                self._n("OK ABORT")
            return
        assert uuid == DATA_UUID and response is False
        offset = struct.unpack_from("<I", data)[0]
        carga = bytes(data[4:])
        self.maior_pacote = max(self.maior_pacote, len(data))
        if offset in self.perder:
            self.perder.discard(offset)
            return
        if offset != len(self.recebido):
            return
        self.recebido += carga
        n = len(self.recebido)
        if n % JANELA == 0 or n == self.total:
            self._n(f"ACK {n}")


def rodar(fake, dados, modo="sd", progresso=None, antes=None):
    logs = []

    async def principal():
        s = SessaoBle(fake, lambda m, n="muted": logs.append((n, m)), timeout=0.3)
        await s.iniciar()
        if antes:
            antes(s)
        info = analisar_bin("jogo teste.bin", dados)
        return s, await s.enviar(dados, info, modo, progresso)

    sessao, resp = asyncio.run(principal())
    return sessao, resp, logs


class AnaliseTests(unittest.TestCase):
    def test_app_e_completa(self):
        self.assertEqual(analisar_bin("a.bin", bin_s3()).tipo, "app")
        info = analisar_bin("b.bin", bin_s3(0x9000, completa=True))
        self.assertEqual(info.tipo, "completa")
        self.assertEqual(info.crc32, zlib.crc32(bin_s3(0x9000, completa=True)) & 0xFFFFFFFF)

    def test_recusa_outro_chip_e_arquivo_invalido(self):
        with self.assertRaisesRegex(ErroBle, "ESP32-C3"):
            analisar_bin("c3.bin", bin_s3(chip=5))
        with self.assertRaisesRegex(ErroBle, "0xE9"):
            analisar_bin("x.bin", b"\x00" * 100)
        with self.assertRaisesRegex(ErroBle, "vazio"):
            analisar_bin("v.bin", b"")

    def test_nome_seguro(self):
        self.assertEqual(nome_seguro("C:/x/Meu Jogo (v2).bin"), "Meu_Jogo__v2_.bin")
        self.assertEqual(nome_seguro("firmware"), "firmware.bin")
        self.assertLessEqual(len(nome_seguro("a" * 200)), 64)


class SessaoTests(unittest.TestCase):
    def test_envio_completo(self):
        fake = FakeCardputer()
        dados = bin_s3(10000)
        passos = []
        sessao, resp, _ = rodar(fake, dados, progresso=lambda f, t: passos.append((f, t)))
        self.assertEqual(resp, "OK END")
        self.assertEqual(bytes(fake.recebido), dados)
        self.assertEqual((fake.modo, fake.nome), ("sd", "jogo_teste.bin"))
        self.assertEqual(sessao.chunk, 200)
        self.assertEqual(sessao.saudacao, "AlphaLauncher 0.1")
        self.assertEqual(passos, [(4096, 10000), (8192, 10000), (10000, 10000)])

    def test_pacote_limitado_pelo_mtu(self):
        fake = FakeCardputer(chunk=500, mtu=23)
        sessao, _, _ = rodar(fake, bin_s3(1000), modo="ota")
        self.assertEqual(sessao.chunk, 16)
        self.assertLessEqual(fake.maior_pacote, 23 - 3)
        self.assertEqual(fake.modo, "ota")

    def test_pacote_perdido_e_reenviado(self):
        fake = FakeCardputer(perder={200, JANELA + 200})   # um pacote em cada janela
        dados = bin_s3(9000)
        _, resp, logs = rodar(fake, dados)
        self.assertEqual(resp, "OK END")
        self.assertEqual(bytes(fake.recebido), dados)
        self.assertEqual(fake.comandos.count("SYNC"), 2)
        self.assertTrue(any(n == "warn" for n, _ in logs))

    def test_crc_errado_vira_erro(self):
        with self.assertRaisesRegex(ErroBle, "CRC"):
            rodar(FakeCardputer(corromper=True), bin_s3(5000))

    def test_cancelar_manda_abort(self):
        fake = FakeCardputer()
        estado = {}

        def progresso(feito, total):
            estado["s"].cancelar()

        with self.assertRaisesRegex(ErroBle, "cancelado"):
            rodar(fake, bin_s3(20000), progresso=progresso,
                  antes=lambda s: estado.update(s=s))
        self.assertIn("ABORT", fake.comandos)
        self.assertEqual(len(fake.recebido), JANELA)

    def test_protocolo_diferente(self):
        with self.assertRaisesRegex(ErroBle, "protocolo 2"):
            rodar(FakeCardputer(versao=2), bin_s3())


class FakeDev:
    def __init__(self, address, name):
        self.address, self.name = address, name


class FakeAdv:
    def __init__(self, local_name, rssi, uuids):
        self.local_name, self.rssi, self.service_uuids = local_name, rssi, uuids


def esperar(cond, ms=5000):
    passado = 0
    while not cond() and passado < ms:
        QTest.qWait(20)
        passado += 20
    return cond()


class WorkerTests(unittest.TestCase):
    def test_buscar_conectar_enviar(self):
        fake = FakeCardputer()

        async def scanner(_t):
            return [(FakeDev("CC:00", None), FakeAdv(None, -40, [])),
                    (FakeDev("AA:01", "Cardputer-Alpha"),
                     FakeAdv("Cardputer-Alpha", -60, [SERVICE_UUID]))]

        w = BleWorker(scanner=scanner, client_factory=lambda dev, cb: fake)
        achados, conectado, fim, logs = [], [], [], []
        w.devices_found.connect(achados.append)
        w.connected.connect(lambda n, s: conectado.append(n))
        w.upload_finished.connect(lambda ok, m: fim.append((ok, m)))
        w.log_line.connect(lambda m, n: logs.append((n, m)))
        try:
            self.assertTrue(w.scan(0.1))
            self.assertTrue(esperar(lambda: achados))
            self.assertEqual(achados[0][0]["endereco"], "AA:01")   # launcher Alpha primeiro
            self.assertTrue(achados[0][0]["alpha"])
            self.assertTrue(esperar(lambda: not w._ocupado))
            w.connect_to("AA:01")
            self.assertTrue(esperar(lambda: conectado), logs)
            self.assertEqual(conectado, ["Cardputer-Alpha"])
            self.assertTrue(esperar(lambda: not w._ocupado))
            with tempfile.TemporaryDirectory() as tmp:
                caminho = Path(tmp) / "app.bin"
                caminho.write_bytes(bin_s3(6000))
                w.send_file(str(caminho), "ota")
                self.assertTrue(esperar(lambda: fim), logs)
            self.assertTrue(fim[0][0], fim)
            self.assertEqual(fake.modo, "ota")
        finally:
            w.stop()
        self.assertFalse(w.isRunning())
        self.assertFalse(fake.conectado)

    def test_enviar_sem_conexao_avisa(self):
        w = BleWorker(scanner=lambda t: None, client_factory=lambda d, c: None)
        fim = []
        w.upload_finished.connect(lambda ok, m: fim.append((ok, m)))
        try:
            w.send_file("x.bin", "sd")
            self.assertTrue(esperar(lambda: fim))
            self.assertFalse(fim[0][0])
            self.assertIn("Conecte", fim[0][1])
        finally:
            w.stop()


class PanelTests(unittest.TestCase):
    def test_aba_bluetooth_no_painel_inferior(self):
        from ui.bottom_panel import BottomPanel
        painel = BottomPanel()
        self.assertIn("Bluetooth", painel._extra_tab_names)
        bt = painel._bluetooth
        self.assertFalse(bt._btn_enviar.isEnabled())   # sem conexão não envia
        self.assertIsNone(bt._worker)                  # thread só nasce no primeiro uso
        bt.shutdown()
        painel.deleteLater()
        APP.processEvents()


if __name__ == "__main__":
    unittest.main()
