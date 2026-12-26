"""Exercise the native queue with the offscreen Qt platform, without using the network."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_pipeline import fixture

from minecraft_studio.core.store import Store
from minecraft_studio.ui.shared import Links
from minecraft_studio.ui.theme import setup_app
from minecraft_studio.ui.window import StudioWindow


class TestWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        setup_app(cls.app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.db = Store(self.base / "state.sqlite")
        self.win = StudioWindow(self.db, self.base / "exports")
        self.win.resize(1080, 710)
        self.win.show()
        self.app.processEvents()

    def tearDown(self):
        if self.win.worker:
            self.until(lambda: self.win.worker is None)
        self.win.close()
        self.app.processEvents()
        self.temp.cleanup()

    def until(self, predicate, timeout=40):
        t = time.monotonic()
        while time.monotonic() - t < timeout:
            self.app.processEvents()
            time.sleep(0.025)
            if predicate():
                return
        self.fail("Timed out waiting for desktop worker")

    def test_link_dialog_and_validation(self):
        dlg = Links(self.win)
        dlg.text.setPlainText(
            "https://youtu.be/oooooAAAAAA\nhttps://www.youtube.com/watch?v=00000000001"
        )
        dlg.confirm()
        self.assertEqual(len(dlg.urls), 2)
        self.assertEqual(dlg.quality.currentData(), 720)
        dlg.quality.setCurrentIndex(1)
        with (
            patch("minecraft_studio.ui.window.Links", return_value=dlg),
            patch.object(dlg, "exec", return_value=dlg.DialogCode.Accepted),
        ):
            self.win.links()
        self.assertEqual([j.download_height for j in self.db.load()], [1080, 1080])
        self.assertEqual(len(self.win.jobs), 2)
        with patch("minecraft_studio.ui.window.alert") as alert:
            self.win.add_sources(dlg.urls)
            self.assertEqual(len(self.win.jobs), 2)
            alert.assert_called_once()
            self.win.start_btn.click()
            self.assertEqual(self.win.worker, None)
            self.assertIn("heading", alert.call_args.args[2])
        QTest.keyClicks(self.win.first, "First")
        QTest.keyClicks(self.win.credit, "@demo")
        self.win.apply_btn.click()
        self.win.table.setCurrentRow(1)
        self.assertEqual(self.win.credit.text(), "@demo")
        self.assertFalse(self.win.first.text())
        self.assertEqual(self.db.load()[0].first, "First")
        self.win.crop.click()
        self.assertTrue(self.db.load()[1].crop)
        self.win.after.click()
        self.assertTrue(self.win.preview.after)

    def test_worker_two_files_and_confirmation(self):
        a, b = self.base / "First.mp4", self.base / "Second.mp4"
        fixture(a, seconds=1.8)
        fixture(b, seconds=1.3, audio=False)
        w = self.win
        w.add_sources([str(a), str(b)])
        QTest.keyClicks(w.first, "First")
        w.table.setCurrentRow(1)
        QTest.keyClicks(w.first, "Second")
        self.until(lambda: w.preview.thumb is not None)
        self.assertEqual(w.preview.count, 1)
        self.assertFalse(w.preview.thumb.isNull())
        with (
            patch("minecraft_studio.ui.window.alert", return_value=True),
            patch("minecraft_studio.ui.posting.alert", return_value=True),
        ):
            w.start_btn.click()
            self.until(lambda: w.worker is None)
            self.assertEqual(
                [j.status for j in w.jobs],
                ["Ready", "Ready"],
                [j.error for j in w.jobs],
            )
            self.assertEqual(w.pages.currentIndex(), 1)
            self.assertEqual(len(w.posts.items), 2)
            self.assertTrue(w.posts.mark.isEnabled())
            w.posts.table.setCurrentRow(1)
            self.assertFalse(w.posts.mark.isEnabled())
            w.posts.table.setCurrentRow(0)
            w.posts.copy.click()
            self.assertIn("First", self.app.clipboard().text())
            w.posts.mark.click()
            self.assertEqual(w.posts.table.currentRow(), 1)
            w.posts.mark.click()
            self.assertTrue(all(j.status == "Posted" for j in self.db.load()))
            self.assertFalse(w.posts.mark.isEnabled())

    def test_pause_and_resume(self):
        file = self.base / "Main.mp4"
        fixture(file, seconds=2)
        w = self.win
        w.add_sources([str(file)])
        QTest.keyClicks(w.first, "First")
        with (
            patch("minecraft_studio.ui.window.alert", return_value=True),
            patch("minecraft_studio.ui.posting.alert", return_value=True),
        ):
            w.start_btn.click()
            w.start_btn.click()
            self.until(lambda: w.worker is None)
            self.assertIn(w.jobs[0].status, ("Queued", "Paused", "Ready"))
            if not w.jobs[0].done:
                w.start_btn.click()
                self.until(lambda: w.worker is None)
            self.assertTrue(w.jobs[0].done)


if __name__ == "__main__":
    unittest.main()
