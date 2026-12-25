"""Remmina: which saved connection profile each window uses."""
import glob
import os

from .. import procs
from .base import AppHandler, Skip

DIRS = ["~/.local/share/remmina", "~/.remmina"]


def _profiles():
    out = []
    for d in DIRS:
        for f in glob.glob(os.path.expanduser(d) + "/*.remmina"):
            try:
                with open(f, errors="replace") as fh:
                    name = next((line[5:].strip() for line in fh if line.startswith("name=")), "")
            except OSError:
                continue
            out.append((f, name))
    return out


class Remmina(AppHandler):
    name = "remmina"

    def claims(self, win):
        return "remmina" in self.cls(win)

    def capture(self, win, ctx):
        title = win["title"]
        if title.strip().startswith("Remmina Remote Desktop Client"):
            raise Skip("Remmina main window (only connection windows are saved)")
        args = procs.cmdline(win["pid"])
        # 1) command line "-c file.remmina" (only for the first window of the process)
        arg = procs.flag_value(args, "-c") or procs.flag_value(args, "--connect")
        profiles = _profiles()
        match = None
        if arg and os.path.exists(arg):
            match = arg
        else:
            # 2) the window title contains the profile's name
            best = [(len(n), f, n) for f, n in profiles if n and n in title]
            if best:
                match = max(best)[1]
        if not match:
            raise Skip("could not match this Remmina window to a saved profile")
        name = next((n for f, n in profiles if f == match), os.path.basename(match))
        return {"profile": match, "profile_name": name}

    def launch(self, entry, ctx):
        self.spawn(["remmina", "-c", entry["profile"]])

    def new_window_matches(self, entry):
        return lambda w: self.claims(w) and not w["title"].startswith("Remmina Remote Desktop Client")

    def is_open(self, entry, windows, ctx):
        n = entry.get("profile_name", "")
        return any(self.claims(w) and n and n in w["title"] for w in windows)

    def describe(self, entry):
        return "Remmina", entry["profile_name"]
