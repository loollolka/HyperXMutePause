import tempfile
import unittest
import winreg
from pathlib import Path
from unittest import mock

from mutepause import settings, system
from mutepause.log import Log
from mutepause.system import Autostart, OldVersion, is_old_script, split_command

TEST_KEY = r"Software\HyperXMutePause-unittest"  # not a key that Windows starts programs from


class StartWithWindows(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(self.remove_keys)
        self.exe = Path(self.folder.name, "a b", "HyperXMutePause.exe")
        self.exe.parent.mkdir()
        self.exe.touch()

    @staticmethod
    def remove_keys():
        for key in (TEST_KEY + r"\Run", TEST_KEY + r"\Approved", TEST_KEY):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
            except FileNotFoundError:
                pass

    def autostart(self, exe) -> Autostart:
        return Autostart(f'"{exe}" --tray', "Test", TEST_KEY + r"\Run", TEST_KEY + r"\Approved")

    def mark(self, data: bytes):  # what Task Manager writes
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, TEST_KEY + r"\Approved") as key:
            winreg.SetValueEx(key, "Test", 0, winreg.REG_BINARY, data)

    def test_on_and_off(self):
        autostart = self.autostart(self.exe)
        self.assertFalse(autostart.enabled())
        autostart.set(False)  # nothing there yet
        autostart.set(True)
        self.assertTrue(autostart.enabled())
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TEST_KEY + r"\Run") as key:
            self.assertEqual(winreg.QueryValueEx(key, "Test"), (f'"{self.exe}" --tray', winreg.REG_SZ))
        autostart.set(False)
        self.assertFalse(autostart.enabled())

    def test_switched_off_in_task_manager(self):
        autostart = self.autostart(self.exe)
        autostart.set(True)
        self.mark(bytes([3]) + bytes(11))
        self.assertFalse(autostart.enabled())
        autostart.set(True)
        self.assertTrue(autostart.enabled())
        self.mark(bytes([2]) + bytes(11))
        self.assertTrue(autostart.enabled())

    def test_path_is_corrected_only_if_the_old_file_is_gone(self):
        self.assertFalse(self.autostart(self.exe).repair())  # off stays off
        self.assertFalse(self.autostart(self.exe).enabled())
        self.autostart(self.exe).set(True)
        moved = self.autostart(self.exe.with_name("moved.exe"))
        self.assertFalse(moved.repair())
        self.exe.unlink()
        self.assertTrue(moved.repair())
        self.assertEqual(moved._read(TEST_KEY + r"\Run"), moved.command)


class TheOldVersion(unittest.TestCase):
    def test_old_and_new_script(self):
        with tempfile.TemporaryDirectory() as name:
            old, new = Path(name, "old copy"), Path(name, "new")
            old.mkdir()
            (new / "mutepause").mkdir(parents=True)
            self.assertTrue(is_old_script(rf'"C:\Python 314\pythonw.exe" "{old}\hyperx_mute_pause.py"'))
            self.assertTrue(is_old_script("pythonw hyperx_mute_pause.py"))
            self.assertFalse(is_old_script(rf'pythonw "{new}\hyperx_mute_pause.py" --tray'))
        for command in ("", "python", "python other.py", "python -m unittest", r'python "C:\x\hid_listen.py"'):
            self.assertFalse(is_old_script(command))

    def test_own_process_does_not_count(self):
        import os
        old = OldVersion()
        everything = [(os.getpid(), 0, "python.exe"), (os.getppid(), 0, "python.exe"), (4, 0, "System")]
        with mock.patch.object(system, "processes", lambda: everything), \
                mock.patch.object(system, "command_line", lambda process: "python hyperx_mute_pause.py"):
            self.assertEqual(old.running(), [])

    def test_the_process_list_is_real(self):
        import os
        names = {pid: name for pid, _, name in system.processes()}
        self.assertTrue(names[os.getpid()].lower().startswith("python"))

    def test_remove_reports_a_task_that_stays(self):
        for has_task, code, expected in ((False, 0, True), (True, 0, True), (True, 1, False)):
            old = OldVersion()
            calls = []
            old.has_task = lambda has_task=has_task: has_task
            old.running = lambda: []
            old._schtasks = lambda *arguments, code=code: calls.append(arguments) or code
            self.assertEqual(old.remove(), expected)
            self.assertEqual(calls, [("/delete", "/tn", "HyperX Mute Pause", "/f")] if has_task else [])


class SmallThings(unittest.TestCase):
    def test_split_command(self):
        self.assertEqual(split_command(r'"C:\a b\c.exe" --tray'), [r"C:\a b\c.exe", "--tray"])
        self.assertEqual(split_command("  "), [])

    def test_names_of_players_that_are_not_in_the_start_menu(self):
        for app_id, name in (("no-such-player.exe", "no-such-player"), (r"C:\x\no-such.exe", "no-such"), ("", "?"),
                             ("Maker.NoSuchPlayer_abc123!App", "NoSuchPlayer"), ("Maker.X_abc!Maker.NoSuchApp", "NoSuchApp")):
            self.assertEqual(system.app_name(app_id), name)

    def test_instance_names(self):
        self.assertEqual(system.instance_name(system.data_folder()), "HyperXMutePause")
        self.assertRegex(system.instance_name(Path("somewhere")), r"^HyperXMutePause-[0-9a-f]{8}$")

    def test_settings(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name, "new folder", "settings.json")
            self.assertEqual(settings.load(path), settings.Settings("en", True, False))
            settings.save(path, settings.Settings("ru", False, True))
            self.assertEqual(settings.load(path), settings.Settings("ru", False, True))
            for text in ("", "[]", "{", '{"language": 5, "continue_on_press": "no", "other": 1}'):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(settings.load(path), settings.Settings())

    def test_log_starts_a_new_file(self):
        with tempfile.TemporaryDirectory() as name, mock.patch("mutepause.log.MAX_BYTES", 100), \
                mock.patch("sys.stdout", None):
            log = Log(Path(name, "log.txt"))
            for number in range(20):
                log(f"line {number}")
            self.assertEqual(sorted(path.name for path in Path(name).iterdir()), ["log.old.txt", "log.txt"])
            self.assertIn("line 19", (Path(name) / "log.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
