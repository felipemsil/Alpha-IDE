"""Tang Nano 9K (FPGA Gowin) sem placa nem ferramentas reais. python -B -m unittest discover -s tests -v"""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QTextDocument
from PyQt6.QtWidgets import QApplication

from core import fpga_gowin

APP = QApplication.instance() or QApplication([])

FERRAMENTAS = {n: f"C:/oss/{n}.exe" for n in fpga_gowin.FERRAMENTAS}


class FpgaGowinTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_modulo_topo_ignora_comentarios(self):
        texto = "// module falso\n/* module outro */\nmodule  pisca (input clk);\nendmodule\n"
        self.assertEqual(fpga_gowin.modulo_topo(texto), "pisca")
        self.assertEqual(fpga_gowin.modulo_topo("sem módulo"), "top")
        self.assertEqual(fpga_gowin.modulo_topo(fpga_gowin.modelo_verilog("x")), "top")

    def test_achar_cst(self):
        src = self.pasta / "blink.v"
        src.write_text("module top; endmodule")
        self.assertIsNone(fpga_gowin.achar_cst(src))
        (self.pasta / "pinos.cst").write_text("")
        self.assertEqual(fpga_gowin.achar_cst(src).name, "pinos.cst")
        (self.pasta / "blink.cst").write_text("")
        self.assertEqual(fpga_gowin.achar_cst(src).name, "blink.cst")

    def test_comandos_sintese_e_gravar(self):
        src = self.pasta / "blink.v"
        src.write_text("module top; endmodule")
        (self.pasta / "uart.v").write_text("module uart; endmodule")
        cst = self.pasta / "blink.cst"
        yosys, pnr, pack = fpga_gowin.comandos_sintese(src, cst, FERRAMENTAS, "top")
        self.assertEqual(yosys[0], FERRAMENTAS["yosys"])
        self.assertIn("synth_gowin -top top", yosys[-1])
        self.assertIn("uart.v", yosys[-1])                    # lê todos os .v da pasta
        self.assertIn("GW1NR-LV9QN88PC6/I5", pnr)
        self.assertIn("family=GW1N-9C", pnr)
        self.assertIn(f"cst={cst}", pnr)
        self.assertEqual(pack[-3:-1], ["-o", str(src.with_suffix(".fs"))])
        fs = src.with_suffix(".fs")
        self.assertEqual(fpga_gowin.comando_gravar(fs, FERRAMENTAS),
                         [FERRAMENTAS["openFPGALoader"], "-b", "tangnano9k", str(fs)])
        self.assertIn("-f", fpga_gowin.comando_gravar(fs, FERRAMENTAS, flash=True))

    def test_faltando(self):
        with patch("core.fpga_gowin.shutil.which", return_value=None):
            achadas = fpga_gowin.achar_ferramentas()
        self.assertEqual(fpga_gowin.faltando(achadas), list(fpga_gowin.FERRAMENTAS))
        self.assertEqual(fpga_gowin.faltando(FERRAMENTAS), [])

    def test_cst_do_modelo_cobre_as_portas(self):
        for porta in ["clk", "rst_n"] + [f"led[{i}]" for i in range(6)]:
            self.assertIn(f'IO_LOC "{porta}"', fpga_gowin.MODELO_CST)


class VerilogHighlightTests(unittest.TestCase):
    def test_palavras_e_numeros(self):
        from ui.editor import CHighlighter, VerilogHighlighter
        doc = QTextDocument("module top; reg [3:0] a = 4'b1010; // fim")
        h = VerilogHighlighter(doc)
        h.rehighlight()
        formatos = doc.firstBlock().layout().formats()
        inicio = {f.start for f in formatos}
        self.assertIn(0, inicio)                                  # module
        self.assertIn(doc.toPlainText().index("4'b1010"), inicio)
        # o C continua com as regras próprias
        self.assertIn("#\\s*\\w+", [p.pattern for p, _ in CHighlighter(QTextDocument())._rules])


class WizardTests(unittest.TestCase):
    def test_verilog_escolhe_a_tang_nano(self):
        from ui.new_project_wizard import NewProjectWizard
        wiz = NewProjectWizard()
        wiz._lang_page._r_verilog.setChecked(True)
        self.assertEqual(wiz.language, "verilog")
        wiz._board_page.initializePage()
        self.assertEqual(wiz.board_id, "tang_nano_9k")
        wiz.deleteLater()


class MainWindowFpgaTests(unittest.TestCase):
    def _janela(self, tmp):
        from ui.main_window import MainWindow
        settings = QSettings(str(Path(tmp) / "test.ini"), QSettings.Format.IniFormat)
        settings.setValue("project_dir", tmp)
        with patch("ui.main_window.QSettings", return_value=settings), \
             patch("ui.main_window.QTimer.singleShot"), \
             patch("ui.repl_panel.ReplPanel._start_python"):
            window = MainWindow()
        return window, settings

    def _esperar(self, cond, segundos=10):
        fim = time.time() + segundos
        while not cond() and time.time() < fim:
            APP.processEvents()
            time.sleep(0.01)
        APP.processEvents()

    def test_ctrl_e_sintetiza_e_grava_na_flash(self):
        with tempfile.TemporaryDirectory() as tmp:
            projeto = Path(tmp) / "blink"
            projeto.mkdir()
            src = projeto / "blink.v"
            src.write_text(fpga_gowin.modelo_verilog("blink"), encoding="utf-8")
            (projeto / "blink.cst").write_text(fpga_gowin.MODELO_CST, encoding="utf-8")
            window, settings = self._janela(tmp)
            window._open_file_by_path(str(src))
            self.assertEqual(window._editor.current_language(), "verilog")
            window._menubar._actions["fpga_flash"].setChecked(True)
            self.assertTrue(settings.value("fpga/flash", False, type=bool))

            chamadas = []

            def falso(cmd, **_kw):
                chamadas.append(cmd)
                return subprocess.CompletedProcess(cmd, 0, "", "Info: ok\n")

            with patch("core.fpga_gowin.achar_ferramentas", return_value=FERRAMENTAS), \
                 patch("core.xc8_compiler.subprocess.run", side_effect=falso):
                window._cmd_run_script()
                self._esperar(lambda: len(chamadas) == 4 and window._compile_thread is None)

            self.assertEqual([c[0] for c in chamadas],
                             [FERRAMENTAS[n] for n in fpga_gowin.FERRAMENTAS])
            self.assertIn("-f", chamadas[-1])
            self.assertTrue((projeto / "build").is_dir())
            window.close()
            window.deleteLater()
            APP.processEvents()

    def test_novo_projeto_cria_v_e_cst(self):
        with tempfile.TemporaryDirectory() as tmp:
            window, _ = self._janela(tmp)

            class WizFalso:
                language, board_id, project_name = "verilog", "tang_nano_9k", "blink"
                project_folder, filename = tmp, "blink.v"

                def __init__(self, *a, **k):
                    pass

                def exec(self):
                    return True

            with patch("ui.new_project_wizard.NewProjectWizard", WizFalso):
                window._show_new_project_dialog()
            pasta = Path(tmp) / "blink"
            self.assertIn("module top", (pasta / "blink.v").read_text(encoding="utf-8"))
            self.assertEqual((pasta / "blink.cst").read_text(encoding="utf-8"), fpga_gowin.MODELO_CST)
            self.assertIn('"placa": "tang_nano_9k"', (pasta / "alphaide.json").read_text(encoding="utf-8"))
            self.assertEqual(window._statusbar.current_language, "Verilog")
            window.close()
            window.deleteLater()
            APP.processEvents()

    def test_sem_ferramentas_explica_e_nao_roda(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "a.v"
            src.write_text("module top; endmodule", encoding="utf-8")
            window, _ = self._janela(tmp)
            window._open_file_by_path(str(src))
            with patch("core.fpga_gowin.achar_ferramentas",
                       return_value=dict.fromkeys(fpga_gowin.FERRAMENTAS)), \
                 patch.object(window._bottom, "log") as log:
                window._cmd_verify()
            self.assertIsNone(window._compile_thread)
            textos = " ".join(c.args[0] for c in log.call_args_list)
            self.assertIn("OSS CAD Suite", textos)
            window.close()
            window.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
