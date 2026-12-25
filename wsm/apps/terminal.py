"""Terminal windows: reopen a terminal in the same working directory (best effort).

Terminal apps share one process for many windows, so we pair windows with the
shells found underneath them in order. With one shell per window this is exact.
"""
import os
import shutil

from .. import procs
from .base import AppHandler, Skip

SHELLS = {"bash", "zsh", "fish", "sh", "dash"}
LAUNCH = {   # key found in window class -> command template ({cwd} replaced)
    "ptyxis": ["ptyxis", "--new-window", "-d", "{cwd}"],
    "gnome-terminal": ["gnome-terminal", "--working-directory={cwd}"],
    "org.gnome.console": ["kgx", "--working-directory={cwd}"],
}


class Terminal(AppHandler):
    name = "terminal"

    def _kind(self, win):
        c = self.cls(win)
        return next((k for k in LAUNCH if k in c), None)

    def claims(self, win):
        return self._kind(win) is not None

    def _shell_cwds(self, win):
        pids = procs.descendants(win["pid"])
        # ptyxis keeps its shells under a separate helper process
        for p in os.listdir("/proc"):
            if p.isdigit() and any(a.endswith("ptyxis-agent") for a in procs.cmdline(int(p))[:1]):
                pids += procs.descendants(int(p))
        out = []
        for p in sorted(set(pids)):
            cmd = procs.cmdline(p)
            if cmd and cmd[0].lstrip("-").rsplit("/", 1)[-1] in SHELLS:
                d = procs.cwd(p)
                if d:
                    out.append(d)
        return out

    def capture(self, win, ctx):
        kind = self._kind(win)
        key = ("terms", kind)
        if key not in ctx.cache:
            same = sorted((w for w in ctx.windows if self._kind(w) == kind), key=lambda w: int(w["id"]))
            ctx.cache[key] = (same, self._shell_cwds(win))
        same, cwds = ctx.cache[key]
        i = next((n for n, w in enumerate(same) if w["id"] == win["id"]), 0)
        if i >= len(cwds):
            raise Skip("could not find this terminal's working directory")
        return {"kind": kind, "cwd": cwds[i]}

    def launch(self, entry, ctx):
        cmd = [a.replace("{cwd}", entry["cwd"]) for a in LAUNCH[entry["kind"]]]
        cmd[0] = shutil.which(cmd[0]) or cmd[0]
        self.spawn(cmd)

    def new_window_matches(self, entry):
        return lambda w: self._kind(w) == entry["kind"]

    def describe(self, entry):
        return "Terminal", self.short(entry["cwd"])
