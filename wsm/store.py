"""Reading and writing workspace files: ~/.config/workspace-manager, plus one note in the runtime folder."""
import json
import os
import re
import time

ROOT = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "workspace-manager")
WS_DIR = os.path.join(ROOT, "workspaces")
IGNORE_FILE = os.path.join(ROOT, "ignore.txt")

# Parts of the desktop itself: never saved, never closed. Matched as substrings.
DESKTOP_PARTS = ("gnome-shell", "ding", "gjs")
# Saved and reopened, but never closed, because closing it would also end the
# session this command may be running in. Matched as substrings.
NEVER_CLOSE = ("claude",)


class StoreError(RuntimeError):
    pass


def path(name):
    if not re.fullmatch(r"\w[\w.-]*", name):
        raise StoreError(f"'{name}' is not a valid name. Use letters, digits, - _ and .")
    return os.path.join(WS_DIR, f"{name}.json")


def names():
    try:
        return sorted(f[:-5] for f in os.listdir(WS_DIR) if f.endswith(".json"))
    except OSError:
        return []


def _missing(name):
    return StoreError(f"No workspace named '{name}'. Saved: {', '.join(names()) or '(none)'}")


def load(name):
    try:
        with open(path(name)) as f:
            return json.load(f)
    except FileNotFoundError:
        raise _missing(name) from None
    except ValueError as exc:
        raise StoreError(f"{path(name)} is damaged: {exc}") from None


def save(name, data):
    """Write the file in one step, so a crash can never leave half a workspace."""
    target = path(name)
    os.makedirs(WS_DIR, mode=0o700, exist_ok=True)
    tmp = target + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, target)


def delete(name):
    try:
        os.remove(path(name))
    except FileNotFoundError:
        raise _missing(name) from None


def ignore_list():
    """Your own ignore entries (exact match, any case) from ignore.txt."""
    try:
        with open(IGNORE_FILE) as f:
            lines = [line.split("#", 1)[0].strip().lower() for line in f]
    except OSError:
        return set()
    return {line for line in lines if line}


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ---- sizes we asked for -----------------------------------------------------
# With text or display scaling on, Chromium and Electron apps round the size they
# are given, so a window would grow a pixel or two on every close and open. We note
# the size we asked for. If you have not resized the window since, that is the size
# we save again. The note lives in the runtime folder and is gone after logout.
BOX = ("x", "y", "width", "height")
ROUNDING = 4


def _placed_file():
    folder = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(folder, "workspace-manager.json") if folder else None


def _placed():
    try:
        with open(_placed_file()) as f:
            return json.load(f)
    except (OSError, TypeError, ValueError):
        return {}


def remember_placed(asked, open_windows):
    """asked: {window id: geometry}. Forgets windows that are gone."""
    if not _placed_file():
        return
    notes = {wid: note for wid, note in _placed().items() if wid in open_windows}
    for wid, geometry in asked.items():
        if wid in open_windows and all(k in geometry for k in BOX):
            notes[wid] = {"pid": open_windows[wid]["pid"], **{k: geometry[k] for k in BOX}}
    try:
        with open(_placed_file(), "w") as f:
            json.dump(notes, f)
    except OSError:
        pass  # only costs a pixel or two


def asked_size(win):
    """The size we gave this window, unless it was moved or resized since."""
    note = _placed().get(win["id"])
    if not note or note["pid"] != win["pid"] or any(abs(note[k] - win[k]) > ROUNDING for k in BOX):
        return {}
    return {k: note[k] for k in BOX}
