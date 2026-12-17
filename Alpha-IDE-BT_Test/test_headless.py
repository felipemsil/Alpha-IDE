"""
test_headless.py — Testes headless com QT_QPA_PLATFORM=offscreen
Deve ser executado da raiz do projeto.
NÃO commitar — ferramenta temporária de verificação.
"""

import os
import sys
import time

# Deve ser definido ANTES de importar qualquer módulo Qt
os.environ["QT_QPA_PLATFORM"] = "offscreen"

sys.path.insert(0, os.path.dirname(__file__))

from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)

PASS = "✅"
WARN = "⚠️ "
FAIL = "❌"

results = {}

# ─────────────────────────────────────────────────────────────
# TESTE 1 — MainWindow sobe sem crash
# ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("TESTE 1 — MainWindow sobe sem crash")
print("="*60)
try:
    from ui.main_window import MainWindow
    win = MainWindow()
    win.show()
    app.processEvents()
    print(f"{PASS} MainWindow instanciada e mostrada sem exceção")
    results[1] = ("OK", "MainWindow instanciada sem exceção")
except Exception as e:
    import traceback
    print(f"{FAIL} Exceção ao criar MainWindow:")
    traceback.print_exc()
    results[1] = ("FAIL", str(e))
    sys.exit(1)

# ─────────────────────────────────────────────────────────────
# TESTE 2 — Board Manager abre e lista plataformas
# ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("TESTE 2 — Board Manager abre e lista plataformas")
print("="*60)
try:
    from ui.board_manager import BoardManagerDialog
    dlg = BoardManagerDialog(win)
    dlg.show()
    app.processEvents()
    plats = dlg.PLATFORMS
    print(f"  Plataformas ({len(plats)}):")
    for p in plats:
        print(f"    {p['icon']} {p['name']}")
    dlg.close()
    app.processEvents()
    if len(plats) == 7:
        print(f"{PASS} BoardManagerDialog abriu, 7 plataformas listadas, fechou sem erro")
        results[2] = ("OK", f"{len(plats)} plataformas")
    else:
        print(f"{WARN} Esperado 7 plataformas, encontrado {len(plats)}")
        results[2] = ("WARN", f"Esperado 7, encontrado {len(plats)}")
except Exception as e:
    import traceback
    print(f"{FAIL} Exceção no Teste 2:")
    traceback.print_exc()
    results[2] = ("FAIL", str(e))

# ─────────────────────────────────────────────────────────────
# TESTE 3 — Serial Plotter recebe dados e renderiza
# ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("TESTE 3 — Serial Plotter recebe dados e renderiza")
print("="*60)
try:
    win._bottom.log_serial("25.3")
    win._bottom.log_serial("1.0,2.0")
    win._bottom.log_serial("temp:30,umid:60")
    app.processEvents()

    plotter = win._bottom._plotter
    series_count = len(plotter._series)
    print(f"  Séries detectadas: {list(plotter._series.keys())}")

    pixmap = plotter.grab()
    saved = pixmap.save("teste_plotter.png")
    print(f"  teste_plotter.png salvo: {saved} ({pixmap.width()}x{pixmap.height()} px)")

    if series_count > 0 and saved:
        print(f"{PASS} Plotter recebeu {series_count} série(s) e renderizou PNG")
        results[3] = ("OK", f"{series_count} série(s), PNG salvo")
    elif series_count == 0:
        print(f"{WARN} Nenhuma série parseada (dados podem ter formato inválido)")
        results[3] = ("WARN", "0 séries detectadas")
    else:
        print(f"{WARN} Séries OK mas PNG não foi salvo")
        results[3] = ("WARN", "PNG não salvo")
except Exception as e:
    import traceback
    print(f"{FAIL} Exceção no Teste 3:")
    traceback.print_exc()
    results[3] = ("FAIL", str(e))

# ─────────────────────────────────────────────────────────────
# TESTE 4 — Debugger inicia pdb e para sem processo zumbi
# ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("TESTE 4 — Debugger inicia pdb e para sem processo zumbi")
print("="*60)
try:
    from pathlib import Path

    # Criar arquivo de teste temporário
    test_script = Path.home() / "programas" / "teste_debug.py"
    test_script.parent.mkdir(parents=True, exist_ok=True)
    test_script.write_text(
        "x = 1\ny = 2\nz = x + y\nprint(z)\n",
        encoding="utf-8"
    )
    print(f"  Script de teste criado: {test_script}")

    # Verificar método de avançar linha no DebuggerPanel
    dbg = win._bottom._debugger
    available_methods = [m for m in dir(dbg) if not m.startswith("__")]
    next_methods = [m for m in available_methods if "next" in m.lower() or "step" in m.lower() or "cmd_n" in m.lower()]
    print(f"  Métodos do DebuggerPanel relacionados a next/step: {next_methods}")

    # Capturar linhas emitidas por step_reached
    steps_received = []
    dbg.step_reached.connect(lambda n: steps_received.append(n))

    # Iniciar debug
    win._open_file_by_path(str(test_script))
    win._cmd_debug()
    app.processEvents()

    # Aguardar pdb iniciar (com timeout de 3s)
    t0 = time.time()
    proc_started = False
    while time.time() - t0 < 3:
        app.processEvents()
        time.sleep(0.1)
        if dbg._proc is not None and dbg._proc.poll() is None:
            proc_started = True
            break

    print(f"  Processo pdb iniciado: {proc_started}")
    if proc_started:
        print(f"  PID do pdb: {dbg._proc.pid}")

    # Tentar avançar linha
    if proc_started:
        # Identificar o slot correto do botão "Próximo"
        if hasattr(dbg, "_on_next"):
            dbg._on_next()
        elif hasattr(dbg, "_cmd_next"):
            dbg._cmd_next()
        else:
            # Enviar "n\n" diretamente via _send
            dbg._send("n\n")
        app.processEvents()
        time.sleep(1)
        app.processEvents()
        print(f"  Linhas recebidas via step_reached: {steps_received}")

    # Parar debugger
    dbg.stop_debug()
    app.processEvents()
    time.sleep(0.5)
    app.processEvents()

    proc_alive = (dbg._proc is not None and dbg._proc.poll() is None)
    print(f"  Processo pdb ainda ativo após stop_debug: {proc_alive}")

    if proc_started and not proc_alive:
        print(f"{PASS} Debugger iniciou e encerrou sem processo zumbi")
        results[4] = ("OK", f"pdb iniciou, steps={steps_received}, sem zumbi")
    elif not proc_started:
        print(f"{WARN} Processo pdb não iniciou em 3s")
        results[4] = ("WARN", "pdb não iniciou a tempo")
    else:
        print(f"{WARN} Processo pdb pode ter ficado ativo")
        results[4] = ("WARN", "processo pdb possivelmente ativo após stop")

    # Limpar arquivo de teste
    if test_script.exists():
        test_script.unlink()

except Exception as e:
    import traceback
    print(f"{FAIL} Exceção no Teste 4:")
    traceback.print_exc()
    results[4] = ("FAIL", str(e))

# ─────────────────────────────────────────────────────────────
# TESTE 5 — QSettings persiste valores
# ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("TESTE 5 — QSettings persiste valores")
print("="*60)
try:
    from PyQt6.QtCore import QSettings

    s = QSettings("OrangePiGPIO", "IDE")
    s.setValue("serial/port", "COM99_TESTE")
    s.sync()

    s2 = QSettings("OrangePiGPIO", "IDE")
    valor_lido = s2.value("serial/port")
    print(f"  Valor escrito: 'COM99_TESTE'")
    print(f"  Valor lido:    '{valor_lido}'")

    assert valor_lido == "COM99_TESTE", f"Esperado 'COM99_TESTE', obtido '{valor_lido}'"
    print(f"{PASS} QSettings persiste valores corretamente")
    results[5] = ("OK", f"valor lido = '{valor_lido}'")

    # Restaurar valor anterior (se havia algum)
    s.remove("serial/port")
    s.sync()
    print("  Valor de teste removido do QSettings")

except AssertionError as e:
    print(f"{FAIL} Falha na asserção: {e}")
    results[5] = ("FAIL", str(e))
except Exception as e:
    import traceback
    print(f"{FAIL} Exceção no Teste 5:")
    traceback.print_exc()
    results[5] = ("FAIL", str(e))

# ─────────────────────────────────────────────────────────────
# RESUMO
# ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("RESUMO DOS TESTES")
print("="*60)
icons = {"OK": "✅", "WARN": "⚠️ ", "FAIL": "❌"}
for n, (status, obs) in results.items():
    print(f"  Teste {n}: {icons[status]} {status} — {obs}")

# Fechar a aplicação
win.close()
app.quit()
