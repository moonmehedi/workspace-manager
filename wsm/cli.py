"""Command line: workspace close|open|save|list|show|delete|check <name>."""
import argparse
import json
import os
import sys
import time

from . import store
from .apps import BY_NAME, HANDLERS
from .apps.base import Context, Skip
from .bridge import Bridge, BridgeError, session_info


def _bridge():
    try:
        return Bridge()
    except BridgeError as exc:
        raise SystemExit(f"error: {exc}")


def _is_ignored(win, ignore, only):
    keys = {win["wm_class"].lower(), win["app_id"].lower()} - {""}
    if store.is_default_ignored(keys):
        return True          # never touch the desktop shell or the Claude app
    if only:
        return not (keys & only)
    return store.is_default_ignored(keys) or bool(keys & ignore)


def capture(bridge, only):
    """Look at every open window. Returns (entries, skipped, window_ids_to_close)."""
    wins = bridge.windows()
    ctx = Context(wins)
    ignore = store.ignore_list()
    entries, skipped, ids = [], [], []
    for w in sorted(wins, key=lambda w: int(w["id"])):
        if _is_ignored(w, ignore, only):
            continue
        handler = next(h for h in HANDLERS if h.claims(w))
        try:
            entry = handler.capture(w, ctx)
        except Skip as why:
            skipped.append({"title": w["title"], "wm_class": w["wm_class"], "reason": str(why)})
            continue
        entry["app"] = handler.name
        entry["window_title"] = w["title"]
        entry["geometry"] = {k: w[k] for k in ("x", "y", "width", "height", "workspace", "maximized")}
        entries.append(entry)
        keys = {w["wm_class"].lower(), w["app_id"].lower()} - {""}
        if store.is_never_close(keys):
            entry["keep_open"] = True    # reopened by `open`, never closed by `close`
        else:
            ids.append(w["id"])
    return entries, skipped, ids


def describe(e):
    a = e["app"]
    if a == "vscode":
        return f"VS Code      {e['uri']}"
    if a == "edge":
        return f"Edge         {len(e['tabs'])} tab(s): " + ", ".join(t["url"][:40] for t in e["tabs"][:3])
    if a == "remmina":
        return f"Remmina      {e['profile_name']}"
    if a == "nautilus":
        return f"Files        {e['path']}"
    if a == "terminal":
        return f"Terminal     {e['cwd']}"
    return f"{e.get('wm_class') or 'app':12} {' '.join(e['cmd'])[:70]}"


def cmd_save(args, close=False):
    bridge = _bridge()
    only = {c.lower() for c in args.only} if args.only else set()
    entries, skipped, ids = capture(bridge, only)
    print(f"Captured {len(entries)} window(s):")
    for e in entries:
        print("  +", describe(e), "  (kept open on close)" if e.get("keep_open") else "")
    if skipped:
        print(f"Skipped {len(skipped)} window(s) (left open):")
        for s in skipped:
            print(f"  - [{s['wm_class']}] {s['title'][:50]!r}: {s['reason']}")
    if args.dry_run:
        print("Dry run: nothing saved or closed.")
        return
    if not entries:
        raise SystemExit("Nothing to save; workspace file not written.")
    store.save(args.name, {"name": args.name, "saved_at": store.now(), "session": session_info(),
                           "windows": entries, "skipped": skipped})
    print(f"Saved -> {store.path(args.name)}")
    if close:
        close_windows(bridge, ids, entries)


def close_windows(bridge, ids, entries):
    entries = [e for e in entries if not e.get("keep_open")]
    for wid in ids:
        bridge.close(wid)
    deadline = time.time() + 12
    left = set(ids)
    while left and time.time() < deadline:
        time.sleep(0.5)
        left &= {w["id"] for w in bridge.windows()}
    if not left:
        print("All captured windows closed.")
        return
    print("These windows did NOT close (probably an unsaved-changes dialog); nothing was forced:")
    for wid in left:
        e = entries[ids.index(wid)]
        print("  !", describe(e))
    print("Save or discard your work there, then close them yourself. Your workspace is already saved.")


def cmd_open(args):
    bridge = _bridge()
    data = store.load(args.name)
    ctx = Context(bridge.windows())
    opened = skipped = 0
    for e in data["windows"]:
        h = BY_NAME[e["app"]]
        current = bridge.windows()
        ctx.windows = current
        if h.is_open(e, current, ctx):
            print(f"  = already open: {describe(e)}")
            skipped += 1
            continue
        known = {w["id"] for w in current}
        print(f"  > opening: {describe(e)}")
        h.launch(e, ctx)
        win = bridge.wait_for_new_window(known, h.new_window_matches(e))
        if not win:
            print("    (window did not appear in time; continuing)")
            continue
        opened += 1
        if not args.no_place:
            time.sleep(0.5)
            bridge.place(win["id"], e["geometry"])
    print(f"Done: {opened} opened, {skipped} already open.")


def cmd_list(_args):
    for n in store.names():
        d = store.load(n)
        apps = sorted({w["app"] for w in d["windows"]})
        print(f"{n:20} {len(d['windows'])} window(s)  [{', '.join(apps)}]  saved {d['saved_at']}")
    if not store.names():
        print("No workspaces saved yet. Try: workspace save <name>")


def cmd_show(args):
    d = store.load(args.name)
    print(f"{d['name']}  (saved {d['saved_at']})")
    for e in d["windows"]:
        g = e["geometry"]
        print(f"  {describe(e)}   [desktop {g['workspace'] + 1}, {g['width']}x{g['height']}]")
    if args.json:
        print(json.dumps(d, indent=2))


def cmd_delete(args):
    store.delete(args.name)
    print(f"Deleted workspace '{args.name}'.")


def cmd_check(_args):
    s = session_info()
    print(f"Session: {s['type']} ({s['desktop']})")
    if s["type"] == "wayland":
        print("Wayland: fine. Window control goes through the GNOME extension (no Xorg login needed).")
    try:
        b = Bridge()
        print(f"Bridge: running, {len(b.windows())} window(s) visible.")
    except BridgeError as exc:
        print(f"Bridge: NOT running.\n{exc}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="workspace", description="Save and restore sets of open windows.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, need_name=True, **flags):
        sp = sub.add_parser(name, help=help_)
        if need_name:
            sp.add_argument("name")
        if flags.get("capture"):
            sp.add_argument("--only", nargs="+", metavar="CLASS", help="only these WM_CLASS/app ids")
            sp.add_argument("--dry-run", action="store_true", help="show what would be captured, change nothing")
        sp.set_defaults(fn=fn)
        return sp

    add("close", lambda a: cmd_save(a, close=True), "save the current windows, then close them", capture=True)
    add("save", cmd_save, "save the current windows without closing", capture=True)
    add("open", cmd_open, "reopen a saved workspace").add_argument("--no-place", action="store_true",
                                                                  help="do not restore position/desktop")
    add("list", cmd_list, "list saved workspaces", need_name=False)
    sp = add("show", cmd_show, "show what a workspace contains")
    sp.add_argument("--json", action="store_true")
    add("delete", cmd_delete, "delete a saved workspace")
    add("check", cmd_check, "check the session type and window bridge", need_name=False)
    args = p.parse_args(argv)
    args.fn(args)
