import os
import struct
import tempfile
import unittest

from wsm import chromium_session as cs


def record(command, payload):
    return struct.pack("<HB", len(payload) + 1, command) + payload


def pair(command, a, b):
    return record(command, struct.pack("<ii", a, b))


def visit(tab, index, url, title):
    raw, text = url.encode(), title.encode("utf-16-le")
    body = struct.pack("<iii", tab, index, len(raw)) + raw + b"\0" * (-len(raw) % 4)
    body += struct.pack("<i", len(title)) + text + b"\0" * (-len(text) % 4)
    return record(cs.UPDATE_NAVIGATION, struct.pack("<i", len(body)) + body)


def new_tab(window, tab, index, url, title="Page"):
    return (pair(cs.SET_TAB_WINDOW, window, tab) + pair(cs.SET_TAB_INDEX, tab, index)
            + visit(tab, 0, url, title) + pair(cs.SELECTED_NAVIGATION, tab, 0))


def session(*records):
    return b"SNSS" + struct.pack("<i", 3) + b"".join(records)


def urls(data):
    return [[t["url"] for t in w["tabs"]] for w in cs.parse(data)]


class ParseTest(unittest.TestCase):
    def test_tabs_come_back_in_strip_order(self):
        data = session(new_tab(1, 11, 1, "https://b.example/"), new_tab(1, 10, 0, "https://a.example/"))
        self.assertEqual(urls(data), [["https://a.example/", "https://b.example/"]])

    def test_active_and_pinned_tab(self):
        data = session(new_tab(1, 10, 0, "https://a.example/"), new_tab(1, 11, 1, "https://b.example/", "Zwei ü"),
                       record(cs.PINNED, struct.pack("<iB3x", 10, 1)), pair(cs.SELECTED_TAB, 1, 1))
        window, = cs.parse(data)
        self.assertEqual(window["active"], 1)
        self.assertEqual([t["pinned"] for t in window["tabs"]], [True, False])
        self.assertEqual(window["tabs"][1]["title"], "Zwei ü")

    def test_closed_tabs_and_windows_are_gone(self):
        data = session(new_tab(1, 10, 0, "https://a.example/"), new_tab(1, 11, 1, "https://b.example/"),
                       new_tab(2, 20, 0, "https://c.example/"),
                       record(cs.TAB_CLOSED, struct.pack("<iiq", 11, 0, 0)),
                       record(cs.WINDOW_CLOSED, struct.pack("<iiq", 2, 0, 0)))
        self.assertEqual(urls(data), [["https://a.example/"]])

    def test_going_back_gives_the_page_on_screen(self):
        data = session(new_tab(1, 10, 0, "https://first.example/"), visit(10, 1, "https://second.example/", "2"),
                       pair(cs.SELECTED_NAVIGATION, 10, 1), pair(cs.SELECTED_NAVIGATION, 10, 0))
        self.assertEqual(urls(data), [["https://first.example/"]])

    def test_popup_windows_are_not_listed(self):
        data = session(new_tab(1, 10, 0, "https://a.example/"), pair(cs.WINDOW_TYPE, 1, 1))
        self.assertEqual(cs.parse(data), [])

    def test_half_written_record_is_ignored(self):
        data = session(new_tab(1, 10, 0, "https://a.example/"), new_tab(1, 11, 1, "https://b.example/"))
        self.assertEqual(urls(data[:-20])[0][0], "https://a.example/")

    def test_other_files_are_refused(self):
        with self.assertRaises(ValueError):
            cs.parse(b"something else")


class OpenWindowsTest(unittest.TestCase):
    def test_reads_newest_file_and_skips_earlier_runs(self):
        with tempfile.TemporaryDirectory() as root:
            for profile, when in (("Default", 1000), ("Profile 1", 5000)):
                folder = os.path.join(root, profile, "Sessions")
                os.makedirs(folder)
                path = os.path.join(folder, "Session_1")
                with open(path, "wb") as f:
                    f.write(session(new_tab(1, 10, 0, f"https://{when}.example/")))
                os.utime(path, (when, when))
            found = cs.open_windows(root, since=4000)
        self.assertEqual([w["profile"] for w in found], ["Profile 1"])


if __name__ == "__main__":
    unittest.main()
