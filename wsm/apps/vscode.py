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

CONFIG_DIRS = ["~/.config/Code", "~/snap/code/current/.config/Code", "~/.config/Code - Insiders"]


def _uri_name(uri):
    name = unquote(uri.rstrip("/").rsplit("/", 1)[-1])
    return re.sub(r"\.code-workspace$", "", name)


class VSCode(AppHandler):
    name = "vscode"

    def claims(self, win):
        c = self.cls(win)
        return c.startswith("code") or " code" in c or "visual studio code" in win["title"].lower()

    def _candidates(self, ctx):
        """List of {'uri','kind'} known to VS Code, open windows first, then most recent."""
        if "vscode" in ctx.cache:
            return ctx.cache["vscode"]
        cands = []
        for d in CONFIG_DIRS:
            d = os.path.expanduser(d)
            try:
                st = json.load(open(f"{d}/User/globalStorage/storage.json")).get("windowsState", {})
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
                    j = json.load(open(f))
                except (OSError, ValueError):
                    continue
                if j.get("folder"):
                    cands.append({"uri": j["folder"], "kind": "folder"})
                elif j.get("workspace"):
                    cands.append({"uri": j["workspace"], "kind": "workspace"})
        ctx.cache["vscode"] = cands
        return cands

    def capture(self, win, ctx):
        parts = [p for p in win["title"].split(" - ") if p]
        if parts and parts[-1].startswith("Visual Studio Code"):
            parts = parts[:-1]
        if not parts:
            raise Skip("VS Code window with no folder open")
        name = re.sub(r"\s*\[[^\]]*\]$", "", parts[-1] if len(parts) >= 2 else parts[0])
        name = re.sub(r"\s*\(Workspace\)$", "", name)
        used = ctx.cache.setdefault("vscode_used", set())
        match = None
        for c in self._candidates(ctx):
            if _uri_name(c["uri"]) == name and c["uri"] not in used:
                match = c
                break
        if not match:
            for c in self._candidates(ctx):
                if _uri_name(c["uri"]) == name:
                    match = c
                    break
        if not match:
            raise Skip(f"could not work out which folder '{name}' is")
        used.add(match["uri"])
        return {"uri": match["uri"], "kind": match["kind"], "name": name}

    def launch(self, entry, ctx):
        exe = shutil.which("code") or "code"
        flag = "--file-uri" if entry["kind"] == "workspace" else "--folder-uri"
        self.spawn([exe, "--new-window", flag, entry["uri"]])

    def new_window_matches(self, entry):
        return lambda w: self.claims(w)

    def is_open(self, entry, windows, ctx):
        n = entry.get("name", "")
        return any(self.claims(w) and f"{n} - Visual Studio Code" in w["title"] for w in windows)
