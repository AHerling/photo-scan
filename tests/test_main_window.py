"""Tests for the real main window, driven against a fake `scanimage`.

The fake knows two scanners: `dev:a` goes up to 1200 dpi, `dev:b` to 600. It
logs every command line, so the tests check what the scanner would be told.
A scan is a page with one photograph on it.
"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
from PySide6.QtWidgets import QApplication

from scan_gui import config
from scan_gui.state import AppState
from scan_gui.ui.main_window import _MODE_PRO, _MODE_SIMPLE, MainWindow

FAKE_SCANIMAGE = '''#!@PYTHON@
import json, os, sys, time
from pathlib import Path
here = Path(__file__).parent
args = sys.argv[1:]
with open(here / "log", "a") as log:
    log.write(json.dumps(args) + "\\n")
if "-L" in args:
    if (here / "fail").exists():
        sys.exit("discovery broke")
    for name in (here / "devices").read_text().split():
        print(f"device `{name}' is a Scanner {name}")
elif "-A" in args:
    high = {"dev:a": 1200, "dev:b": 600}[args[args.index("-d") + 1]]
    print(f"""    --mode Color|Gray [Color]
        Mode
    --resolution 75..{high}dpi (in steps of 1) [75]
        Resolution
    --brightness -100..100% (in steps of 1) [0]
        Brightness
    --gamma-correction[=(yes|no)] [yes]
        Gamma
    -l 0..215.9mm [0]
        Left""", flush=True)
    time.sleep(float((here / "delay").read_text()))
else:
    import signal
    def interrupted(*_):
        (here / "interrupted").touch()
        sys.exit(9)
    signal.signal(signal.SIGINT, interrupted)
    print("Progress: 1.0%", end="\\r", file=sys.stderr, flush=True)
    time.sleep(float((here / "delay").read_text()))
    Path(args[args.index("-o") + 1]).write_bytes((here / "page.tiff").read_bytes())
'''


class MainWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scans = self.root / "scans"
        script = self.root / "scanimage"
        script.write_text(FAKE_SCANIMAGE.replace("@PYTHON@", sys.executable))
        script.chmod(0o755)
        self.set_devices("dev:a", "dev:b")
        self.set_delay(0)
        page = np.full((800, 1000, 3), 255, dtype=np.uint8)
        page[100:500, 100:400] = 60
        cv2.imwrite(str(self.root / "page.tiff"), page)

        self.config_path = self.root / "config.json"
        self.config_path.write_text(
            json.dumps({"last_device": "dev:a", "raw_dir": str(self.scans)})
        )
        for patcher in (
            patch.dict(os.environ, PATH=f"{self.root}{os.pathsep}{os.environ['PATH']}"),
            patch.object(config, "APP_CONFIG_DIR", self.root),
            patch.object(config, "CONFIG_PATH", self.config_path),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

        self.window = MainWindow()
        self.addCleanup(self.window.close)
        self.wait_for(lambda: self.window._options)

    # ---- helpers ----

    def set_devices(self, *names):
        (self.root / "devices").write_text("\n".join(names))

    def set_delay(self, seconds):
        (self.root / "delay").write_text(str(seconds))

    def wait_for(self, condition, timeout=10):
        deadline = time.monotonic() + timeout
        while not condition():
            self.assertLess(time.monotonic(), deadline, "timed out")
            self.app.processEvents()
            time.sleep(0.005)

    def refresh(self):
        self.window._scanner.refresh()
        self.wait_for(lambda: not self.window._scanner.busy)

    def editor(self, name):
        page = self.window._options_page
        for descriptor, widget in zip(page._descriptors, page._widgets):
            if descriptor.name == name:
                return widget
        self.fail(f"no option {name}")

    def scan_command(self):
        """Scan in Pro mode and return the scanimage command line."""
        self.window._mode_combo.setCurrentIndex(_MODE_PRO)
        self.window._start_scan()
        self.wait_for(lambda: self.window._state.state == AppState.DONE)
        return json.loads((self.root / "log").read_text().splitlines()[-1])

    def saved_device(self):
        return json.loads(self.config_path.read_text())["last_device"]

    # ---- options reach the scanner ----

    def test_edited_numbers_are_sent(self):
        self.editor("brightness")._spin.setValue(40)
        self.editor("l")._spin.setValue(12.5)
        command = self.scan_command()
        self.assertEqual(command[command.index("--brightness") + 1], "40")
        self.assertEqual(command[command.index("-l") + 1], "12.5")

    def test_untouched_options_are_not_sent(self):
        command = self.scan_command()
        self.assertNotIn("--brightness", command)
        self.assertNotIn("-l", command)
        self.assertFalse([arg for arg in command if "gamma" in arg])

    def test_a_number_edited_after_revert_is_sent(self):
        self.window._options_page._revert()
        self.editor("resolution")._spin.setValue(300)
        command = self.scan_command()
        self.assertEqual(command[command.index("--resolution") + 1], "300")

    def test_the_minimum_is_a_value_of_its_own(self):
        widget = self.editor("brightness")
        self.assertEqual(widget.value(), "")
        self.assertEqual(widget._spin.text(), "--")
        widget._spin.stepUp()
        self.assertEqual(widget.value(), "-100")
        widget.set_value("")
        self.assertEqual(widget.value(), "")

    def test_a_typed_number_below_the_minimum_is_corrected(self):
        widget = self.editor("l")
        widget._spin.setValue(-0.05)
        self.assertEqual(widget.value(), "0")
        widget._spin.editingFinished.emit()
        self.assertEqual(widget._spin.value(), 0)

    def test_yes_no_options_are_sent(self):
        for value in ("yes", "no"):
            self.editor("gamma-correction").set_value(value)
            self.assertIn(f"--gamma-correction={value}", self.scan_command())

    # ---- refresh ----

    def test_refresh_keeps_the_scanner_and_its_settings(self):
        self.editor("brightness")._spin.setValue(40)
        self.refresh()
        self.assertEqual(self.window._device.name, "dev:a")
        self.assertEqual(self.window._device_page.selected_device().name, "dev:a")
        self.assertEqual(self.saved_device(), "dev:a")
        self.assertEqual(self.editor("brightness").value(), "40")

    def test_a_scanner_that_vanished_is_picked_again_when_it_returns(self):
        self.set_devices("dev:b")
        self.refresh()
        self.assertIsNone(self.window._device)
        self.assertEqual(self.saved_device(), "dev:a")
        self.set_devices("dev:a", "dev:b")
        self.refresh()
        self.assertEqual(self.window._device.name, "dev:a")

    def test_a_failed_refresh_keeps_the_scanner(self):
        (self.root / "fail").touch()
        self.refresh()
        self.assertEqual(self.window._device.name, "dev:a")
        self.assertEqual(self.saved_device(), "dev:a")

    # ---- switching scanners ----

    def test_quick_switch_loads_the_options_of_the_last_pick(self):
        self.set_delay(0.5)
        simple = self.window._simple_page
        simple.printer_selected.emit("dev:b")
        simple.printer_selected.emit("dev:a")
        simple.printer_selected.emit("dev:b")
        self.assertFalse(simple._start_button.isEnabled())
        self.assertEqual(simple.current_values(), {})
        self.wait_for(lambda: self.window._options)
        self.assertEqual(self.window._device.name, "dev:b")
        self.assertEqual(simple.current_values()["resolution"], "600")
        self.assertTrue(simple._start_button.isEnabled())
        self.assertEqual(self.window._device_page.selected_device().name, "dev:b")

    def test_deselecting_while_loading_discards_the_options(self):
        self.set_delay(0.3)
        self.window._simple_page.printer_selected.emit("dev:b")
        self.window._simple_page.printer_selected.emit("")
        self.wait_for(lambda: not self.window._loader.busy)
        self.assertEqual(self.window._options, [])
        self.assertEqual(self.window._state.state, AppState.NO_DEVICE)

    # ---- scans and modes ----

    def finish(self):
        self.wait_for(lambda: self.window._state.state == AppState.DONE)

    def test_simple_mode_shows_the_photographs(self):
        self.window.show()
        simple = self.window._simple_page
        simple._start_button.click()
        self.finish()
        self.assertTrue(simple._results.isVisible())
        self.assertEqual(simple._results._grid.count(), 1)
        self.assertTrue((self.scans / "000001.jpg").exists())
        self.assertTrue(self.window._scan_page._preview_button.isEnabled())

    def test_the_mode_a_scan_started_in_decides_what_happens(self):
        for start, other, jpgs in (
            (_MODE_SIMPLE, _MODE_PRO, 1),
            (_MODE_PRO, _MODE_SIMPLE, 0),
        ):
            with self.subTest(start=start):
                shutil.rmtree(self.scans, ignore_errors=True)
                self.set_delay(0.2)
                self.window._mode_combo.setCurrentIndex(start)
                self.window._start_scan()
                self.window._mode_combo.setCurrentIndex(other)
                self.assertEqual(self.window._state.state, AppState.SCANNING)
                self.finish()
                self.assertEqual(len(list(self.scans.glob("*.jpg"))), jpgs)

    def test_the_next_file_is_shown_after_a_scan(self):
        for number, mode in enumerate((_MODE_SIMPLE, _MODE_PRO), start=1):
            with self.subTest(mode=mode):
                self.window._mode_combo.setCurrentIndex(mode)
                self.window._start_scan()
                self.finish()
                self.assertTrue((self.scans / f"{number:06d}.tiff").exists())
                self.assertIn(
                    f"{number + 1:06d}.tiff",
                    self.window._scan_page._output_label.text(),
                )
        self.assertIn(
            "000001.tiff", self.window._simple_page._results._summary.text()
        )

    def test_a_preview_leaves_simple_mode_usable(self):
        self.window._mode_combo.setCurrentIndex(_MODE_PRO)
        self.window._start_preview()
        self.wait_for(lambda: not self.window._scan_job.busy)
        self.assertTrue(self.window._simple_page._start_button.isEnabled())
        self.assertEqual(self.window._state.state, AppState.OPTIONS_LOADED)

    def test_cancel_lets_scanimage_stop_the_scanner(self):
        self.set_delay(30)
        simple = self.window._simple_page
        self.assertFalse(simple._cancel_button.isEnabled())
        simple._start_button.click()
        self.wait_for(lambda: self.window._scan_job._percent == 1)
        simple._cancel_button.click()
        self.wait_for(lambda: not self.window._scan_job.busy)
        self.assertTrue((self.root / "interrupted").exists())
        self.assertTrue(simple._start_button.isEnabled())
        self.assertFalse(simple._cancel_button.isEnabled())

    # ---- settings ----

    def test_the_only_preset_can_be_loaded(self):
        page = self.window._options_page
        self.window._on_preset_save("P", {"brightness": "40"})
        for _ in range(2):  # picking the entry already shown works too
            page._revert()
            page._preset_combo.setCurrentIndex(0)
            page._preset_combo.textActivated.emit("P")
            self.assertEqual(self.editor("brightness").value(), "40")

    def test_bad_settings_do_not_stop_the_app(self):
        for settings in (
            {"raw_dir": "/proc/nope"}, {"raw_dir": 5}, {"presets": [1]},
            {"presets": {"P": 3}}, [], "x",
        ):
            with self.subTest(settings=settings):
                self.config_path.write_text(json.dumps(settings))
                MainWindow().close()

    def test_an_unusable_folder_is_reported(self):
        self.window._on_output_dir_chosen("/proc/nope")
        self.window._simple_page._start_button.click()
        self.assertIn("/proc/nope", self.window._simple_page._status.text())
        self.assertTrue(self.window._simple_page._start_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
