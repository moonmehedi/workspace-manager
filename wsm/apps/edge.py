"""Microsoft Edge: every window with its tab URLs.

Edge only tells us its tabs if it was started with --remote-debugging-port and a
dedicated --user-data-dir (Chromium refuses the port for the default profile).
`install.sh` sets up an Edge launcher that does this. Edge windows started any
other way are skipped (and NOT closed) with a clear message.
"""
import shutil

from .. import cdp, procs
from .base import AppHandler, Skip


class Edge(AppHandler):
    name = "edge"

    def claims(self, win):
        return "edge" in self.cls(win)

    def capture(self, win, ctx):
        args = procs.cmdline(win["pid"])
        port = procs.flag_value(args, "--remote-debugging-port")
        udd = procs.flag_value(args, "--user-data-dir")
        if not port or not udd:
            raise Skip("Edge was not started with the workspace launcher (no debug port); "
                       "start it from the app menu after running install.sh")
        groups = ctx.cache.get(("edge", port))
        if groups is None:
            try:
                groups = cdp.tabs_by_window(int(port))
            except Exception as exc:
                raise Skip(f"could not read Edge tabs on port {port}: {exc}")
            ctx.cache[("edge", port)] = groups
        # Pick the tab group whose tab title appears in this window's title.
        free = [g for g in groups if not g.get("taken")]
        pick = next((g for g in free if any(t["title"] and win["title"].startswith(t["title"])
                                           for t in g["tabs"])), None) or (free[0] if free else None)
        if not pick:
            raise Skip("no tabs found for this Edge window")
        pick["taken"] = True
        entry = {"exe": args[0], "user_data_dir": udd, "port": int(port),
                 "tabs": [{"url": t["url"], "title": t["title"]} for t in pick["tabs"]]}
        prof = procs.flag_value(args, "--profile-directory")
        if prof:
            entry["profile_directory"] = prof
        return entry

    def launch(self, entry, ctx):
        exe = entry.get("exe") or shutil.which("microsoft-edge-stable") or "microsoft-edge"
        cmd = [exe, f"--user-data-dir={entry['user_data_dir']}",
               f"--remote-debugging-port={entry['port']}"]
        if entry.get("profile_directory"):
            cmd.append(f"--profile-directory={entry['profile_directory']}")
        cmd += ["--new-window"] + [t["url"] for t in entry["tabs"]]
        self.spawn(cmd)

    def new_window_matches(self, entry):
        return lambda w: self.claims(w)

    def is_open(self, entry, windows, ctx):
        if not any(self.claims(w) for w in windows):
            return False
        try:
            groups = cdp.tabs_by_window(entry["port"])
        except Exception:
            return False
        want = {t["url"] for t in entry["tabs"]}
        return any(want <= {t["url"] for t in g["tabs"]} for g in groups)
