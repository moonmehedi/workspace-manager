"""Runs the real commands against a pretend desktop."""
import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from wsm import cli, store
from wsm.apps.desktop_app import DesktopApp

MONITOR = {"index": 0, "connector": "eDP-1", "x": 0, "y": 0, "width": 1920, "height": 1080}


def window(wid, app, **more):
    return {"id": wid, "wm_class": app, "app_id": app, "desktop_id": f"{app}.desktop", "app_name": app.title(),
            "title": app, "pid": os.getpid(), "x": 10, "y": 20, "width": 800, "height": 600, "workspace": 0,
            "monitor": MONITOR, "maximized": False, "fullscreen": False, "minimized": False,
            "focused": False, "stacking": int(wid), **more}


class Desktop:
    """Stands in for the GNOME extension."""

    def __init__(self, *windows):
        self.open = list(windows)
        self.stubborn = set()
        self.applied = {}
        self.next_id = 100

    def windows(self):
        return [dict(w) for w in self.open]

    def close(self, wid):
        self.open = [w for w in self.open if w["id"] != wid or wid in self.stubborn]

    def apply(self, wid, geometry):
        self.applied[wid] = geometry

    def raise_window(self, wid):
        pass

    def launch(self, _handler, entry, _ctx):
        self.next_id += 1
        self.open.append(window(str(self.next_id), entry["wm_class"]))


class CommandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.desktop = Desktop(window("1", "notes"), window("2", "paint", x=300))
        for target, name, value in (
                (store, "WS_DIR", os.path.join(folder.name, "workspaces")),
                (store, "IGNORE_FILE", os.path.join(folder.name, "ignore.txt")),
                (store, "_placed_file", lambda: os.path.join(folder.name, "placed.json")),
                (cli, "Bridge", lambda: self.desktop), (cli, "CLOSE_TIMEOUT", 0.3), (cli, "OPEN_TIMEOUT", 0.5),
                (DesktopApp, "launch", lambda h, e, c: self.desktop.launch(h, e, c))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.ignore_file = os.path.join(folder.name, "ignore.txt")

    def run_command(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def apps(self):
        return sorted(w["wm_class"] for w in self.desktop.open)

    def test_close_then_open_brings_everything_back(self):
        self.assertEqual(self.run_command("close", "study")[0], 0)
        self.assertEqual(self.apps(), [])
        self.assertEqual(self.run_command("open", "study")[0], 0)
        self.assertEqual(self.apps(), ["notes", "paint"])
        self.assertEqual({g["x"] for g in self.desktop.applied.values()}, {10, 300})

    def test_open_twice_makes_no_duplicates(self):
        self.run_command("save", "study")
        _, out = self.run_command("open", "study")
        self.assertIn("already open", out)
        self.assertEqual(self.apps(), ["notes", "paint"])

    def test_dry_run_changes_nothing(self):
        self.run_command("close", "study", "--dry-run")
        self.assertEqual(self.apps(), ["notes", "paint"])
        self.assertEqual(store.names(), [])

    def test_window_that_will_not_close_is_reported(self):
        self.desktop.stubborn = {"2"}
        code, out = self.run_command("close", "study")
        self.assertEqual(code, 1)
        self.assertIn("Still open", out)
        self.assertEqual(self.apps(), ["paint"])

    def test_ignored_and_protected_apps(self):
        with open(self.ignore_file, "w") as f:
            f.write("Paint  # my drawing\n")
        self.desktop.open.append(window("3", "com.anthropic.claude"))
        self.run_command("close", "study")
        self.assertEqual(self.apps(), ["com.anthropic.claude", "paint"])
        self.assertEqual([e["wm_class"] for e in store.load("study")["windows"]], ["notes", "com.anthropic.claude"])

    def test_only(self):
        self.run_command("close", "study", "--only", "note")
        self.assertEqual(self.apps(), ["paint"])

    def test_rounded_size_does_not_creep(self):
        note = {"1": {"x": 10, "y": 20, "width": 798, "height": 599}}
        store.remember_placed(note, {w["id"]: w for w in self.desktop.open})
        self.run_command("save", "study")
        self.assertEqual(store.load("study")["windows"][0]["geometry"]["width"], 798)
        self.desktop.open[0]["width"] = 1000             # resized by hand since
        self.run_command("save", "study")
        self.assertEqual(store.load("study")["windows"][0]["geometry"]["width"], 1000)

    def test_clear_errors(self):
        self.assertIn("No workspace named 'nope'", self.run_command("open", "nope")[1])
        self.assertIn("not a valid name", self.run_command("show", "../etc")[1])

    def test_delete(self):
        self.run_command("save", "study")
        self.assertEqual(self.run_command("delete", "study")[0], 0)
        self.assertEqual(store.names(), [])


if __name__ == "__main__":
    unittest.main()
