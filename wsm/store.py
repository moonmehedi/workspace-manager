"""Reading and writing workspace files. Only ever touches ~/.config/workspace-manager."""
import json
import os
import re
import time

ROOT = os.path.expanduser("~/.config/workspace-manager")
WS_DIR = f"{ROOT}/workspaces"
IGNORE_FILE = f"{ROOT}/ignore.txt"
# Windows we never save or close, whatever the ignore file says.
DEFAULT_IGNORE = ["gnome-shell", "ding", "gjs"]   # matched as substrings
# Saved and reopened by `workspace open`, but never closed by `workspace close`
# (closing the Claude app would end the session that is running the command).
NEVER_CLOSE = ["claude"]

IGNORE_TEMPLATE = """# One WM_CLASS or app id per line (case-insensitive). Matching windows are
# never saved or closed. Run `workspace save x --dry-run` to see class names.
"""


def valid_name(name):
    if not re.fullmatch(r"[\w.-]+", name):
        raise SystemExit(f"Invalid workspace name '{name}': use letters, digits, - _ .")
    return name


def path(name):
    return f"{WS_DIR}/{valid_name(name)}.json"


def names():
    try:
        return sorted(f[:-5] for f in os.listdir(WS_DIR) if f.endswith(".json"))
    except OSError:
        return []


def load(name):
    try:
        with open(path(name)) as f:
            return json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"No workspace named '{name}'. Saved: {', '.join(names()) or '(none)'}")


def save(name, data):
    os.makedirs(WS_DIR, exist_ok=True)
    tmp = path(name) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path(name))


def delete(name):
    try:
        os.remove(path(name))
    except FileNotFoundError:
        raise SystemExit(f"No workspace named '{name}'")


def is_default_ignored(keys):
    return any(d in k for d in DEFAULT_IGNORE for k in keys)


def is_never_close(keys):
    return any(d in k for d in NEVER_CLOSE for k in keys)


def ignore_list():
    """User-chosen ignore entries (exact, case-insensitive) from ignore.txt."""
    items = set()
    try:
        for line in open(IGNORE_FILE):
            line = line.split("#", 1)[0].strip().lower()
            if line:
                items.add(line)
    except OSError:
        pass
    return items


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")
