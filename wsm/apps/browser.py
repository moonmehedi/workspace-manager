"""Edge, Chrome, Brave, Chromium and Vivaldi: every window with its tabs.

Tabs are read from the browser's own session file (see chromium_session.py), so
your normal profile, logins and extensions are used as they are.
"""
import os
import re
import shutil
import time

from .. import chromium_session, procs
from .base import AppHandler, Skip

# window class -> (label, commands to try, places its profile folder can be)
BROWSERS = {
    "microsoft-edge": ("Edge", ["microsoft-edge-stable", "microsoft-edge"], ["~/.config/microsoft-edge"]),
    "google-chrome": ("Chrome", ["google-chrome-stable", "google-chrome"], ["~/.config/google-chrome"]),
    "brave-browser": ("Brave", ["brave-browser", "brave"],
                      ["~/snap/brave/current/.config/BraveSoftware/Brave-Browser",
                       "~/.config/BraveSoftware/Brave-Browser"]),
    "chromium": ("Chromium", ["chromium", "chromium-browser"],
                 ["~/snap/chromium/common/chromium", "~/.config/chromium"]),
    "vivaldi-stable": ("Vivaldi", ["vivaldi-stable", "vivaldi"], ["~/.config/vivaldi"]),
}
ALIASES = {"brave": "brave-browser", "chromium-browser": "chromium", "vivaldi": "vivaldi-stable",
           "microsoft-edge-stable": "microsoft-edge"}
PRIVATE = re.compile(r"\[InPrivate\]|\(Incognito\)|\(Private\)|\[Private\]", re.I)
MORE_TABS = re.compile(r" and (\d+) more pages?\b")  # Edge puts its tab count in the title
# Browsers write their session file up to about 3 seconds after a change.
WRITE_DELAY = 4.0
# Pages that cannot, or should not, be passed on the command line.
UNRESTORABLE = ("chrome-extension://", "devtools://", "javascript:")


def _kind(win):
    for key in (win["wm_class"].lower(), win["app_id"].lower()):
        key = ALIASES.get(key, key)
        if key in BROWSERS:
            return key
    return None


def _clean(title):
    return re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", title).strip()


def _active_title(group):
    return _clean(group["tabs"][group["active"]]["title"])


def _up_to_date(titles, groups):
    """Does the session file agree with what the window titles say?"""
    for title in titles:
        fits = [g for g in groups if _active_title(g) and title.startswith(_active_title(g))]
        count = MORE_TABS.search(title)
        if count:
            fits = [g for g in fits if len(g["tabs"]) == int(count.group(1)) + 1]
        if not fits:
            return False
    return True


class Browser(AppHandler):
    name = "browser"

    def claims(self, win):
        return _kind(win) is not None

    def _profile_folder(self, kind, pid):
        """Return (folder, was it set explicitly with --user-data-dir)."""
        explicit = procs.flag_value(procs.cmdline(pid), "--user-data-dir")
        if explicit:
            return explicit, True
        for d in map(os.path.expanduser, BROWSERS[kind][2]):
            if os.path.isdir(d):
                return d, False
        raise Skip(f"could not find the {BROWSERS[kind][0]} profile folder")

    def _windows(self, kind, pid, ctx, wait=False):
        """Open windows of this browser process, read once per run."""
        key = ("browser", pid)
        if key not in ctx.cache:
            folder, explicit = self._profile_folder(kind, pid)
            titles = [_clean(w["title"]) for w in ctx.windows
                      if w["pid"] == pid and _kind(w) == kind and not PRIVATE.search(w["title"])]
            deadline = time.time() + WRITE_DELAY
            while True:
                groups = chromium_session.open_windows(folder, procs.started(pid))
                if not wait or _up_to_date(titles, groups) or time.time() > deadline:
                    break
                time.sleep(0.25)
            ctx.cache[key] = (folder if explicit else None, groups)
        return ctx.cache[key]

    def capture(self, win, ctx):
        kind = _kind(win)
        if PRIVATE.search(win["title"]):
            raise Skip("private window (never saved)")
        folder, groups = self._windows(kind, win["pid"], ctx, wait=True)
        title = _clean(win["title"])
        free = [g for g in groups if not g.get("taken")]

        # A browser window is titled after its active tab. Longest match wins.
        matches = [g for g in free if _active_title(g) and title.startswith(_active_title(g))]
        pick = max(matches, key=lambda g: len(_active_title(g)), default=None)
        if pick is None:
            pick = next((g for g in free if any(t["title"] and title.startswith(_clean(t["title"]))
                                               for t in g["tabs"])), free[0] if free else None)
        if pick is None:
            raise Skip("the browser has not noted its tabs yet. If it is asking to restore pages "
                       "after a crash, answer that first")
        pick["taken"] = True
        tabs = [t for t in pick["tabs"] if t["url"] and not t["url"].startswith(UNRESTORABLE)]
        if not tabs:
            raise Skip("only internal pages are open")
        return {"browser": kind, "user_data_dir": folder, "profile_directory": pick["profile"], "tabs": tabs}

    def launch(self, entry, ctx):
        kind = entry.get("browser", "microsoft-edge")
        exe = next(filter(None, map(shutil.which, BROWSERS[kind][1])), None) or entry.get("exe")
        if not exe:
            raise Skip(f"{BROWSERS[kind][0]} is not installed")
        cmd = [exe]
        if entry.get("user_data_dir"):
            cmd.append(f"--user-data-dir={entry['user_data_dir']}")
        if entry.get("profile_directory"):
            cmd.append(f"--profile-directory={entry['profile_directory']}")
        self.spawn(cmd + ["--new-window"] + [t["url"] for t in entry["tabs"]])

    def new_window_matches(self, entry):
        return lambda w: _kind(w) == entry.get("browser", "microsoft-edge")

    def is_open(self, entry, windows, ctx):
        kind = entry.get("browser", "microsoft-edge")
        want = {t["url"] for t in entry["tabs"]}
        for pid in {w["pid"] for w in windows if _kind(w) == kind}:
            try:
                _, groups = self._windows(kind, pid, ctx)
            except Skip:
                continue
            if any(want <= {t["url"] for t in g["tabs"]} for g in groups):
                return True
        return False

    def describe(self, entry):
        n = len(entry["tabs"])
        sites = []
        for t in entry["tabs"]:
            site = re.sub(r"^\w+://(www\.)?", "", t["url"]).split("/")[0]
            if site and site not in sites:
                sites.append(site)
        more = f" +{len(sites) - 3}" if len(sites) > 3 else ""
        return BROWSERS[entry.get("browser", "microsoft-edge")][0], \
            f"{n} tab{'s' * (n != 1)}: {', '.join(sites[:3])}{more}"
