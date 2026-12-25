import os
import tempfile
import unittest

from wsm.apps import HANDLERS, browser
from wsm.apps.desktop_app import _path_in_title, find_document
from wsm.apps.vscode import folder_name
from wsm.procs import flag_value


def window(wm_class, title="", **more):
    return {"id": "1", "wm_class": wm_class, "app_id": "", "title": title, "pid": 1, **more}


def handler(wm_class):
    return next(h for h in HANDLERS if h.claims(window(wm_class))).name


class HandlerChoiceTest(unittest.TestCase):
    def test_each_app_gets_its_handler(self):
        expected = {"code": "vscode", "microsoft-edge": "browser", "google-chrome": "browser",
                    "org.remmina.Remmina": "remmina", "org.gnome.Nautilus": "nautilus",
                    "org.gnome.Ptyxis": "terminal", "org.gnome.Calculator": "app"}
        self.assertEqual({c: handler(c) for c in expected}, expected)


class VSCodeTitleTest(unittest.TestCase):
    def test_folder_name(self):
        for title, name in {
            "main.py - my-project - Visual Studio Code": "my-project",
            "my-project - Visual Studio Code": "my-project",
            "● main.py - api [SSH: server] - Visual Studio Code": "api",
            "main.py - team (Workspace) - Visual Studio Code": "team",
            "Visual Studio Code": None,
        }.items():
            with self.subTest(title):
                self.assertEqual(folder_name(title), name)


class DocumentTest(unittest.TestCase):
    def test_title_picks_the_right_file(self):
        files = ["/x/plan.odt", "/x/interview-plan.odt", "/x/notes.md"]
        self.assertEqual(find_document("interview-plan.odt — LibreOffice Writer", files), "/x/interview-plan.odt")
        self.assertIsNone(find_document("Calculator", files))

    def test_path_written_in_the_title(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "notes.md")
            with open(path, "w"):
                pass
            self.assertEqual(_path_in_title(f"• notes.md ({folder}) - Text Editor"), path)
            self.assertIsNone(_path_in_title(f"gone.md ({folder}) - Text Editor"))


class BrowserTest(unittest.TestCase):
    group = {"active": 0, "tabs": [{"url": "https://a.example/", "title": "Ann"},
                                   {"url": "https://b.example/", "title": "Bob"}]}

    def test_waits_until_the_tab_count_matches_the_title(self):
        self.assertTrue(browser._up_to_date(["Ann and 1 more page - Edge"], [self.group]))
        self.assertFalse(browser._up_to_date(["Ann and 2 more pages - Edge"], [self.group]))
        self.assertFalse(browser._up_to_date(["Something new - Edge"], [self.group]))

    def test_private_windows_are_recognised(self):
        self.assertTrue(browser.PRIVATE.search("News - [InPrivate] - Edge"))
        self.assertTrue(browser.PRIVATE.search("News - Google Chrome (Incognito)"))


class FlagTest(unittest.TestCase):
    def test_both_spellings(self):
        self.assertEqual(flag_value(["x", "--dir=/a"], "--dir"), "/a")
        self.assertEqual(flag_value(["x", "--dir", "/a"], "--dir"), "/a")
        self.assertIsNone(flag_value(["x"], "--dir"))


if __name__ == "__main__":
    unittest.main()
