"""Every other app: reopen it, with the document it had open when we can tell.

The app is started through its menu entry (.desktop file), the same way GNOME
starts it. That also works for snaps, Flatpaks and single-instance apps, where
re-running the raw command line often does nothing.
"""
import os
import re
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlparse

from .. import procs
from .base import AppHandler, Skip

RECENT_FILES = "~/.local/share/recently-used.xbel"


def _menu_entry_path(desktop_id):
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    shared = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    for folder in [data, *shared.split(":")]:
        path = os.path.join(folder, "applications", desktop_id)
        if os.path.isfile(path):
            return path
    return None


def _is_dbus_activatable(launcher):
    with open(launcher, errors="replace") as f:
        return re.search(r"^DBusActivatable\s*=\s*true", f.read(), re.M) is not None


def _recent_documents():
    """Files opened lately in any app, newest first (GNOME's own "Recent" list)."""
    try:
        root = ET.parse(os.path.expanduser(RECENT_FILES)).getroot()
    except (OSError, ET.ParseError):
        return []
    marks = sorted(root.iter("bookmark"), key=lambda b: b.get("visited", ""), reverse=True)
    paths = [unquote(urlparse(b.get("href", "")).path) for b in marks if b.get("href", "").startswith("file://")]
    return [p for p in paths if os.path.isfile(p)]


def _argument_files(pid):
    folder = procs.cwd(pid) or "/"
    found = []
    for a in procs.cmdline(pid)[1:]:
        path = unquote(urlparse(a).path) if a.startswith("file://") else os.path.join(folder, a)
        if not a.startswith("-") and os.path.isfile(path):
            found.append(path)
    return found


def _in_title(path, title):
    """True if the window title mentions this file, with or without its extension."""
    name = os.path.basename(path)
    stem = os.path.splitext(name)[0]
    return any(n and re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", title) for n in (name, stem))


def _path_in_title(title):
    """'• notes.md (~/papers) - Text Editor' -> /home/me/papers/notes.md, if it exists."""
    m = re.match(r"[•*\s]*(.+?) \((~?/?[^()]*)\)", title)
    path = os.path.join(os.path.expanduser(m[2]), m[1]) if m else ""
    return path if os.path.isabs(path) and os.path.isfile(path) else None


def find_document(title, candidates):
    matches = [p for p in candidates if _in_title(p, title)]
    # Prefer a full "name.ext" match, then the longest name, then the most recent.
    return max(matches, key=lambda p: (os.path.basename(p) in title, len(os.path.basename(p))), default=None)


class DesktopApp(AppHandler):
    name = "app"

    def claims(self, win):
        return True

    def capture(self, win, ctx):
        entry = {"desktop_id": win.get("desktop_id", ""), "app_name": win.get("app_name", ""),
                 "wm_class": win["wm_class"], "app_id": win["app_id"], "cmd": procs.cmdline(win["pid"])}
        if not entry["desktop_id"] and not entry["cmd"]:
            raise Skip("could not work out how this app is started")
        arguments = _argument_files(win["pid"])
        document = (_path_in_title(win["title"])
                    or find_document(win["title"], arguments + _recent_documents()))
        if not document and len(arguments) == 1 and self._only_window(win, ctx):
            document = arguments[0]             # e.g. a PDF viewer that shows the paper's title
        if document:
            entry["document"] = document
        return entry

    @staticmethod
    def _only_window(win, ctx):
        return sum(w["pid"] == win["pid"] for w in ctx.windows) == 1

    def launch(self, entry, ctx):
        if entry.get("desktop_id") and self._launch_menu_entry(entry):
            return
        if not entry.get("cmd"):
            raise Skip("this app is no longer installed")
        self.spawn(entry["cmd"])

    def _launch_menu_entry(self, entry):
        from gi.repository import GLib
        launcher = _menu_entry_path(entry["desktop_id"])
        if not launcher:
            return False
        document = entry.get("document")
        if document and not os.path.exists(document):
            document = None
        if _is_dbus_activatable(launcher):
            # `gio launch` can exit before its message reaches such an app, and
            # then nothing opens. Calling the app directly waits for the answer.
            app = entry["desktop_id"].removesuffix(".desktop")
            call = ["gdbus", "call", "--session", "--dest", app, "--object-path",
                    "/" + app.replace(".", "/").replace("-", "_"), "--method"]
            if document:
                uri = GLib.Variant("as", [GLib.filename_to_uri(document)]).print_(False)
                self.spawn(call + ["org.freedesktop.Application.Open", uri, "{}"])
            else:
                self.spawn(call + ["org.freedesktop.Application.Activate", "{}"])
        else:
            self.spawn(["gio", "launch", launcher] + ([document] if document else []))
        return True

    def _same_app(self, entry):
        return lambda w: w["wm_class"] == entry["wm_class"] and w["app_id"] == entry["app_id"]

    def new_window_matches(self, entry):
        return self._same_app(entry)

    def is_open(self, entry, windows, ctx):
        document = entry.get("document")
        return any(self._same_app(entry)(w) and (not document or _in_title(document, w["title"])
                                                 or w["title"] == entry.get("window_title"))
                   for w in windows)

    def describe(self, entry):
        name = entry.get("app_name") or entry["wm_class"] or "App"
        return name, self.short(entry["document"]) if entry.get("document") else ""
