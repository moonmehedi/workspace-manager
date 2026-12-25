"""Reads which tabs are open from a Chromium-family browser's own session file.

Edge, Chrome, Brave, Chromium and Vivaldi all keep a small journal of their
windows and tabs in <profile>/Sessions/Session_<timestamp>, so they can offer
"restore tabs" after a crash. We replay that journal, read-only. This needs no
debugging port, no browser extension and no special profile.

File layout: b"SNSS", a 32-bit version, then records of
    uint16 length | uint8 command id | payload (length - 1 bytes)
Command ids come from Chromium's components/sessions/core/session_service_commands.cc.
"""
import glob
import os
import struct

SET_TAB_WINDOW = 0
SET_TAB_INDEX = 2
PRUNED_FROM_BACK = 5
UPDATE_NAVIGATION = 6
SELECTED_NAVIGATION = 7
SELECTED_TAB = 8
WINDOW_TYPE = 9
PRUNED_FROM_FRONT = 11
PINNED = 12
TAB_CLOSED = 16
WINDOW_CLOSED = 17
PATH_PRUNED = 24

NORMAL_WINDOW = 0


def _records(data):
    if data[:4] != b"SNSS":
        raise ValueError("not a Chromium session file")
    pos = 8
    while pos + 3 <= len(data):
        size = struct.unpack_from("<H", data, pos)[0]
        if size == 0 or pos + 2 + size > len(data):
            return                              # the browser is still writing this record
        yield data[pos + 2], data[pos + 3:pos + 2 + size]
        pos += 2 + size


def _navigation(payload):
    """Decode (tab id, history index, url, title) from an UPDATE_NAVIGATION record."""
    tab, index, length = struct.unpack_from("<iii", payload, 4)
    url = payload[16:16 + length].decode("utf-8", "replace")
    pos = 16 + (length + 3 & ~3)                # strings are padded to 4 bytes
    count = struct.unpack_from("<i", payload, pos)[0]
    title = payload[pos + 4:pos + 4 + 2 * count].decode("utf-16-le", "replace")
    return tab, index, url, title


def parse(data):
    """Return [{'tabs': [{'url','title','pinned'}], 'active': index}] for the open windows."""
    tabs, windows = {}, {}

    def tab(i):
        return tabs.setdefault(i, {"window": None, "index": 0, "history": {}, "current": None, "pinned": False})

    def window(i):
        return windows.setdefault(i, {"active": 0, "type": NORMAL_WINDOW})

    for command, p in _records(data):
        try:
            if command == UPDATE_NAVIGATION:
                i, index, url, title = _navigation(p)
                tab(i)["history"][index] = (url, title)
                continue
            if command in (TAB_CLOSED, WINDOW_CLOSED):
                (tabs if command == TAB_CLOSED else windows).pop(struct.unpack_from("<i", p)[0], None)
                continue
            if command not in (SET_TAB_WINDOW, SET_TAB_INDEX, PRUNED_FROM_BACK, SELECTED_NAVIGATION,
                               SELECTED_TAB, WINDOW_TYPE, PRUNED_FROM_FRONT, PINNED, PATH_PRUNED):
                continue
            a, b = struct.unpack_from("<iB" if command == PINNED else "<ii", p)
        except struct.error:
            continue
        if command == SET_TAB_WINDOW:
            window(a)
            tab(b)["window"] = a
        elif command == SET_TAB_INDEX:
            tab(a)["index"] = b
        elif command == SELECTED_NAVIGATION:
            tab(a)["current"] = b
        elif command == SELECTED_TAB:
            window(a)["active"] = b
        elif command == WINDOW_TYPE:
            window(a)["type"] = b
        elif command == PINNED:
            tab(a)["pinned"] = bool(b)
        elif command == PRUNED_FROM_BACK:
            t = tab(a)
            t["history"] = {k: v for k, v in t["history"].items() if k < b}
        elif command == PRUNED_FROM_FRONT:
            _drop(tab(a), 0, b)
        elif command == PATH_PRUNED and len(p) >= 12:
            _drop(tab(a), b, struct.unpack_from("<i", p, 8)[0])

    result = []
    for wid, w in windows.items():
        if w["type"] != NORMAL_WINDOW:
            continue
        mine = sorted((t for t in tabs.values() if t["window"] == wid and t["history"]), key=lambda t: t["index"])
        listed, active = [], 0
        for t in mine:
            url, title = t["history"].get(t["current"]) or t["history"][max(t["history"])]
            if t["index"] == w["active"]:
                active = len(listed)
            listed.append({"url": url, "title": title, "pinned": t["pinned"]})
        if listed:
            result.append({"tabs": listed, "active": active})
    return result


def _drop(t, start, count):
    """Forget `count` history entries from `start`; later entries move down."""
    t["history"] = {k if k < start else k - count: v for k, v in t["history"].items()
                    if not start <= k < start + count}
    if t["current"] is not None and t["current"] >= start + count:
        t["current"] -= count


def open_windows(user_data_dir, since=0.0):
    """Windows of every profile in use, each with its 'profile' folder name.

    `since` is when the browser started: older files belong to a previous run.
    """
    found = []
    for folder in glob.glob(os.path.join(glob.escape(user_data_dir), "*", "Sessions")):
        files = [f for f in glob.glob(f"{glob.escape(folder)}/Session_*") if os.path.getmtime(f) >= since - 2]
        if not files:
            continue
        try:
            with open(max(files, key=os.path.getmtime), "rb") as f:
                windows = parse(f.read())
        except (OSError, ValueError):
            continue
        for w in windows:
            w["profile"] = os.path.basename(os.path.dirname(folder))
            found.append(w)
    return found
