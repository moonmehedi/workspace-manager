"""Files (Nautilus): the folder shown in each window.

Nautilus titles its window with just the folder *name*. We turn that into a real
path by searching your home folder for directories with that name; if several
exist, we ask the kernel which ones Nautilus is actually watching (inotify).
"""
import os
import re

from .base import AppHandler, Skip

SKIP_DIRS = {"node_modules", "snap", "__pycache__", "venv", ".venv"}
VIRTUAL = {"Recent", "Starred", "Trash", "Other Locations", "Network", "Computer"}


def _watched_inodes(pid):
    inodes = set()
    base = f"/proc/{pid}/fdinfo"
    try:
        for fd in os.listdir(base):
            try:
                with open(f"{base}/{fd}") as f:
                    inodes.update(int(i, 16) for i in re.findall(r"^inotify wd:\S+ ino:(\w+)", f.read(), re.M))
            except OSError:
                pass
    except OSError:
        pass
    return inodes


def _index_home(depth=6):
    home = os.path.expanduser("~")
    idx = {}
    for root, dirs, _ in os.walk(home):
        rel = os.path.relpath(root, home)
        level = 0 if rel == "." else rel.count(os.sep) + 1
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS] if level < depth else []
        idx.setdefault(os.path.basename(root), []).append(root)
    return idx


class Nautilus(AppHandler):
    name = "nautilus"

    def claims(self, win):
        return "nautilus" in self.cls(win)

    def capture(self, win, ctx):
        title = win["title"].strip()
        home = os.path.expanduser("~")
        if title == "Home":
            return {"path": home}
        if title in VIRTUAL or not title:
            raise Skip(f"Files is showing '{title}', not a normal folder")
        if "index" not in ctx.cache:
            ctx.cache["index"] = _index_home()
        cands = ctx.cache["index"].get(title, [])
        if not cands:
            raise Skip(f"could not find a folder named '{title}' under your home folder")
        if len(cands) > 1:
            watched = _watched_inodes(win["pid"])
            seen = [c for c in cands if os.stat(c).st_ino in watched]
            cands = seen or sorted(cands, key=os.path.getmtime, reverse=True)
        return {"path": cands[0]}

    def launch(self, entry, ctx):
        self.spawn(["nautilus", "--new-window", entry["path"]])

    def new_window_matches(self, entry):
        return lambda w: self.claims(w)

    def is_open(self, entry, windows, ctx):
        t = "Home" if entry["path"] == os.path.expanduser("~") else os.path.basename(entry["path"])
        return any(self.claims(w) and w["title"].strip() == t for w in windows)

    def describe(self, entry):
        return "Files", self.short(entry["path"])
