"""Git em repositórios temporários: histórico, diff, índice preservado e cancelamento."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import QEventLoop, QTimer, QProcess
from PyQt6.QtWidgets import QApplication
from ui.git_dialog import GitDialog

APP = QApplication.instance() or QApplication([])


class GitDialogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="alpha-git-test-")
        self.root = Path(self.tmp.name).resolve()
        self.dialog = None

    def tearDown(self):
        if self.dialog:
            self.dialog.reject()
            self.dialog.deleteLater()
            APP.processEvents()
        self.assertEqual(self.root.parent, Path(tempfile.gettempdir()).resolve())
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Alpha test", "-c", "user.email=alpha-test@localhost",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + str(self.root / "no-hooks"),
             "-C", str(self.root), *args], stderr=subprocess.STDOUT, timeout=10,
        )

    def read_dialog(self):
        self.dialog = GitDialog(self.root)
        loop = QEventLoop()
        self.dialog.refreshed.connect(loop.quit)
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(10000)
        loop.exec()
        timer.stop()
        self.assertEqual(self.dialog._process.state(), QProcess.ProcessState.NotRunning)
        self.assertTrue(self.dialog._refresh.isEnabled())

    def test_history_diff_and_untracked_without_modifying_index(self):
        self.git("init")
        source = self.root / "main.c"
        source.write_text("old\n", encoding="utf-8")
        self.git("add", "main.c")
        self.git("commit", "-m", "Initial version")
        source.write_text("new\n", encoding="utf-8")
        (self.root / "untracked.py").write_text("print(1)\n", encoding="utf-8")
        before = self.git("status", "--porcelain")
        index = (self.root / ".git/index").read_bytes()
        self.read_dialog()
        self.assertIn("Initial version", self.dialog._views["log"].toPlainText())
        self.assertIn("+new", self.dialog._views["diff"].toPlainText())
        self.assertIn("?? untracked.py", self.dialog._views["status"].toPlainText())
        self.assertEqual(index, (self.root / ".git/index").read_bytes())
        self.assertEqual(before, self.git("status", "--porcelain"))

    def test_repository_without_commits_shows_staged_diff(self):
        self.git("init")
        (self.root / "new.py").write_text("new code\n", encoding="utf-8")
        self.git("add", "new.py")
        self.read_dialog()
        self.assertIn("pode não haver commits", self.dialog._views["log"].toPlainText())
        self.assertIn("+new code", self.dialog._views["diff"].toPlainText())

    def test_folder_without_git_reports_problem(self):
        self.read_dialog()
        self.assertIn("não contém", self.dialog._status.text())
        self.assertFalse((self.root / ".git").exists())

    def test_close_stops_query(self):
        self.git("init")
        self.dialog = GitDialog(self.root)
        self.dialog.reject()
        APP.processEvents()
        self.assertEqual(self.dialog._process.state(), QProcess.ProcessState.NotRunning)
        self.assertFalse(self.dialog._timer.isActive())
