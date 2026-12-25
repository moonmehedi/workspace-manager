"""VS Code: folder or .code-workspace per window.

VS Code windows share one process, so the command line cannot say which folder
each window has. Instead we combine two reliable sources:
  * the window title ("<file> - <folder> - Visual Studio Code")
  * VS Code's own state files (storage.json lists open windows; workspaceStorage
    remembers every folder ever opened) to turn the folder *name* into a full path/URI.
"""
import glob
import json
import os
import re
import shutil
from urllib.parse import unquote

from .base import AppHandler, Skip

# window class -> (label, command, settings folders)
EDITORS = {
    "code": ("VS Code", "code", ["~/.config/Code", "~/snap/code/current/.config/Code"]),
    "code-insiders": ("VS Code Insiders", "code-insiders", ["~/.config/Code - Insiders"]),
    "code - insiders": ("VS Code Insiders", "code-insiders", ["~/.config/Code - Insiders"]),
    "codium": ("VSCodium", "codium", ["~/.config/VSCodium"]),
    "vscodium": ("VSCodium", "codium", ["~/.config/VSCodium"]),
    "cursor": ("Cursor", "cursor", ["~/.config/Cursor"]),
}
APP_TITLES = ("Visual Studio Code", "VSCodium", "Cursor")


def _editor(win):
    return next((k for k in (win["wm_class"].lower(), win["app_id"].lower()) if k in EDITORS), None)


def _uri_name(uri):
    name = unquote(uri.rstrip("/").rsplit("/", 1)[-1])
    return re.sub(r"\.code-workspace$", "", name)


def folder_name(title):
    """'main.py - my-project - Visual Studio Code' -> 'my-project' (or None)."""
    parts = [p for p in title.split(" - ") if p]
    if parts and parts[-1].startswith(APP_TITLES):
        parts.pop()
    elif not parts or len(parts) < 2:
        return None
    if not parts:
        return None
    name = re.sub(r"\s*\[[^\]]*\]$", "", parts[-1])             # "project [SSH: host]"
    return re.sub(r"\s*\(Workspace\)$", "", name).lstrip("● ")


class VSCode(AppHandler):
    name = "vscode"

    def claims(self, win):
        return _editor(win) is not None

    def _candidates(self, editor, ctx):
        """List of {'uri','kind'} known to VS Code, open windows first, then most recent."""
        if ("vscode", editor) in ctx.cache:
            return ctx.cache["vscode", editor]
        cands = []
        for d in EDITORS[editor][2]:
            d = os.path.expanduser(d)
            try:
                with open(f"{d}/User/globalStorage/storage.json") as f:
                    st = json.load(f).get("windowsState", {})
                wins = list(st.get("openedWindows", []))
                if st.get("lastActiveWindow"):
                    wins.append(st["lastActiveWindow"])
                for w in wins:
                    if w.get("folder"):
                        cands.append({"uri": w["folder"], "kind": "folder"})
                    elif w.get("workspace", {}).get("configURIPath"):
                        cands.append({"uri": w["workspace"]["configURIPath"], "kind": "workspace"})
            except (OSError, ValueError):
                pass
            files = sorted(glob.glob(f"{d}/User/workspaceStorage/*/workspace.json"),
                           key=os.path.getmtime, reverse=True)
            for f in files:
                try:
                    with open(f) as fh:
                        j = json.load(fh)
                except (OSError, ValueError):
                    continue
                if j.get("folder"):
                    cands.append({"uri": j["folder"], "kind": "folder"})
                elif j.get("workspace"):
                    cands.append({"uri": j["workspace"], "kind": "workspace"})
        ctx.cache["vscode", editor] = cands
        return cands

    def capture(self, win, ctx):
        editor = _editor(win)
        name = folder_name(win["title"])
        if not name:
            raise Skip("no folder is open in this window")
        used = ctx.cache.setdefault("vscode_used", set())
        matches = [c for c in self._candidates(editor, ctx) if _uri_name(c["uri"]) == name]
        # Two folders with the same name: give each window a different one.
        match = next((c for c in matches if c["uri"] not in used), matches[0] if matches else None)
        if not match:
            raise Skip(f"could not work out which folder '{name}' is")
        used.add(match["uri"])
        return {"editor": editor, "uri": match["uri"], "kind": match["kind"], "name": name}

    def launch(self, entry, ctx):
        command = EDITORS[entry.get("editor", "code")][1]
        flag = "--file-uri" if entry["kind"] == "workspace" else "--folder-uri"
        self.spawn([shutil.which(command) or command, "--new-window", flag, entry["uri"]])

    def new_window_matches(self, entry):
        return lambda w: _editor(w) == entry.get("editor", "code")

    def is_open(self, entry, windows, ctx):
        return any(self.claims(w) and folder_name(w["title"]) == entry["name"] for w in windows)

    def describe(self, entry):
        uri = entry["uri"]
        path = self.short(unquote(uri[7:])) if uri.startswith("file://") else unquote(uri)
        return EDITORS[entry.get("editor", "code")][0], path
