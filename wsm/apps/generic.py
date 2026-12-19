"""Fallback for any other app: remember its command line and run it again."""
from .. import procs
from .base import AppHandler, Skip


class Generic(AppHandler):
    name = "generic"

    def claims(self, win):
        return True

    def capture(self, win, ctx):
        args = procs.cmdline(win["pid"])
        if not args:
            raise Skip("could not read the program's command line")
        return {"cmd": args, "wm_class": win["wm_class"], "app_id": win["app_id"]}

    def launch(self, entry, ctx):
        self.spawn(entry["cmd"])

    def new_window_matches(self, entry):
        return lambda w: w["wm_class"] == entry["wm_class"] and w["app_id"] == entry["app_id"]

    def is_open(self, entry, windows, ctx):
        return any(w["wm_class"] == entry["wm_class"] and w["app_id"] == entry["app_id"] for w in windows)
