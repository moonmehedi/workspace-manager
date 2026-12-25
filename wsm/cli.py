"""Command line: workspace close|open|save|list|show|delete|check."""
import argparse
import json
import os
import sys
import time

from . import __version__, store
from .apps import BY_NAME, HANDLERS
from .apps.base import Context, Skip
from .bridge import OLD_EXTENSION, Bridge, BridgeError, session_info

GEOMETRY = ("x", "y", "width", "height", "workspace", "monitor", "maximized", "fullscreen", "minimized", "stacking")
OPEN_TIMEOUT = 30
CLOSE_TIMEOUT = 12


# ---- output -----------------------------------------------------------------

def style(text, code):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() and not os.environ.get("NO_COLOR") else text


def green(t): return style(t, "32")
def yellow(t): return style(t, "33")
def dim(t): return style(t, "2")
def bold(t): return style(t, "1")


def line(mark, entry, note=""):
    label, detail = BY_NAME[entry["app"]].describe(entry)
    print(f"  {mark} {label:<18} {detail}{'  ' + dim(note) if note else ''}".rstrip(), flush=True)


def windows(n):
    return f"{n} window{'s' * (n != 1)}"


# ---- save and close ---------------------------------------------------------

def _keys(win):
    return {win["wm_class"].lower(), win["app_id"].lower(),
            win.get("desktop_id", "").lower().removesuffix(".desktop")} - {""}


def _matches_any(parts, keys):
    return any(p in k for p in parts for k in keys)


def _own_terminal(wins):
    """Ids of terminal windows that must stay open: the one this command is typed in."""
    if not sys.stdin.isatty():
        return set()
    terminals = [w for w in wins if BY_NAME["terminal"].claims(w)]
    focused = {w["id"] for w in terminals if w.get("focused")}
    # If we cannot tell which one it is, keep them all rather than cut ourselves off.
    return focused or {w["id"] for w in terminals}


def capture(bridge, only=()):
    """Look at every open window. Returns (entries, skipped, ids to close)."""
    wins = bridge.windows()
    ctx = Context(wins)
    ignore, own = store.ignore_list(), _own_terminal(wins)
    entries, skipped, to_close = [], [], []
    for w in wins:
        keys = _keys(w)
        if _matches_any(store.DESKTOP_PARTS, keys) or keys & ignore or w["id"] in own:
            continue
        if only and not _matches_any(only, keys):
            continue
        handler = next(h for h in HANDLERS if h.claims(w))
        try:
            entry = {"app": handler.name, **handler.capture(w, ctx)}
        except Skip as why:
            skipped.append({"title": w["title"], "wm_class": w["wm_class"], "reason": str(why)})
            continue
        entry["window_title"] = w["title"]
        entry["geometry"] = {k: w[k] for k in GEOMETRY if k in w}
        entry["geometry"].update(store.asked_size(w))
        if _matches_any(store.NEVER_CLOSE, keys):
            entry["keep_open"] = True
        else:
            to_close.append((w["id"], entry))
        entries.append(entry)
    return entries, skipped, to_close


def cmd_save(args, close=False):
    bridge = Bridge()
    entries, skipped, to_close = capture(bridge, [c.lower() for c in args.only or ()])
    if not entries:
        raise store.StoreError("No windows to save.")
    for e in entries:
        line(green("+"), e, "stays open" if close and e.get("keep_open") else "")
    for s in skipped:
        print(f"  {yellow('-')} {s['title'][:40] or s['wm_class']}  {dim('left open: ' + s['reason'])}")
    if args.dry_run:
        print("Dry run: nothing was saved or closed.")
        return 0
    store.save(args.name, {"name": args.name, "saved_at": store.now(), "version": __version__,
                           "session": session_info(), "windows": entries, "skipped": skipped})
    print(f"Saved {windows(len(entries))} as {bold(args.name)}.")
    return close_windows(bridge, to_close) if close else 0


def close_windows(bridge, to_close):
    for wid, _ in to_close:
        bridge.close(wid)
    left = {wid for wid, _ in to_close}
    deadline = time.time() + CLOSE_TIMEOUT
    while left and time.time() < deadline:
        time.sleep(0.2)
        left &= {w["id"] for w in bridge.windows()}
    if not left:
        print(green("All closed. See you next time."))
        return 0
    print(yellow("Still open, waiting for an answer from you (unsaved changes?). Nothing was forced:"))
    for wid, entry in to_close:
        if wid in left:
            line(yellow("!"), entry)
    print("Your workspace is saved. Answer the question in that window to finish.")
    return 1


# ---- open -------------------------------------------------------------------

def cmd_open(args):
    data = store.load(args.name)
    bridge = Bridge()
    started = time.time()
    wins = bridge.windows()
    ctx = Context(wins)
    queues, already = {}, 0
    for e in data["windows"]:
        if BY_NAME[e["app"]].is_open(e, wins, ctx):
            line(dim("="), e, "already open")
            already += 1
        else:
            # One queue per app. Different apps start side by side; two windows of
            # the same app start one after the other, so we know which is which.
            queues.setdefault((e["app"], e.get("wm_class"), e.get("browser"), e.get("editor")), []).append(e)

    known = {w["id"] for w in wins}
    waiting, placed, failed = {}, [], []

    def start_next(key):
        while queues[key]:
            entry = queues[key].pop(0)
            try:
                BY_NAME[entry["app"]].launch(entry, ctx)
            except (Skip, OSError) as why:
                failed.append((entry, str(why)))
                continue
            waiting[key] = (entry, time.time() + OPEN_TIMEOUT)
            return
        waiting.pop(key, None)

    for key in queues:
        start_next(key)
    while waiting:
        time.sleep(0.15)
        fresh = [w for w in bridge.windows() if w["id"] not in known]
        for key, (entry, deadline) in list(waiting.items()):
            win = next((w for w in fresh if BY_NAME[entry["app"]].new_window_matches(entry)(w)), None)
            if win:
                known.add(win["id"])
                fresh.remove(win)
                if not args.no_place:
                    bridge.apply(win["id"], entry["geometry"])
                placed.append((win["id"], entry, time.time()))
                line(green("+"), entry)
                start_next(key)
            elif time.time() > deadline:
                failed.append((entry, "its window did not appear in time"))
                start_next(key)
    if not args.no_place:
        _settle(bridge, placed)
    for entry, why in failed:
        line(yellow("!"), entry, why)
    seconds = f"{time.time() - started:.0f}"
    print(green(f"Opened {windows(len(placed))} in {seconds} s.") if placed or not already
          else "Everything is already open.")
    return 1 if failed else 0


def _settle(bridge, placed):
    """Place windows once more and restore their stacking order.

    Some apps restore their own last size shortly after appearing, which would
    undo ours, so we check again a moment later.
    """
    if not placed:
        return
    time.sleep(max(0.0, 1.0 - (time.time() - max(t for _, _, t in placed))))
    now = {w["id"]: w for w in bridge.windows()}
    for wid, entry, _ in placed:
        w, g = now.get(wid), entry["geometry"]
        if w and any(w.get(k) != g[k] for k in GEOMETRY if k in g and k != "stacking"):
            bridge.apply(wid, g)
    store.remember_placed({wid: entry["geometry"] for wid, entry, _ in placed}, now)
    for wid, entry, _ in sorted(placed, key=lambda p: p[1]["geometry"].get("stacking", 0)):
        if not entry["geometry"].get("minimized"):
            bridge.raise_window(wid)


# ---- the small commands -----------------------------------------------------

def cmd_list(_args):
    if not store.names():
        print("No workspaces yet. Save what is open now with: workspace save NAME")
        return 0
    for n in store.names():
        d = store.load(n)
        labels = list(dict.fromkeys(BY_NAME[e["app"]].describe(e)[0] for e in d["windows"]))
        print(f"{bold(f'{n:<20}')} {', '.join(labels)}  {dim('saved ' + d['saved_at'])}")
    return 0


def _where(g):
    parts = []
    if (g.get("monitor") or {}).get("connector"):
        parts.append(g["monitor"]["connector"])
    if g.get("workspace", -1) >= 0:
        parts.append(f"desktop {g['workspace'] + 1}")
    parts.append("maximized" if g.get("maximized") else f"{g['width']}x{g['height']}")
    return ", ".join(parts)


def cmd_show(args):
    d = store.load(args.name)
    if args.json:
        print(json.dumps(d, indent=2, ensure_ascii=False))
        return 0
    print(f"{bold(d['name'])}  {dim('saved ' + d['saved_at'])}")
    for e in d["windows"]:
        line("-", e, _where(e["geometry"]))
        for t in e.get("tabs", []):
            print(dim(f"      {t['url']}"))
    return 0


def cmd_delete(args):
    store.delete(args.name)
    print(f"Deleted workspace {bold(args.name)}. No open windows or files were touched.")
    return 0


def cmd_check(_args):
    s = session_info()
    print(f"workspace {__version__}")
    print(f"Session: {s['type']} ({s['desktop']})")
    if "GNOME" not in s["desktop"].upper():
        print("This tool needs GNOME. Other desktops are not supported.")
    wins = Bridge().windows()
    print(green(f"Bridge: running, {windows(len(wins))} visible."))
    if wins and "monitor" not in wins[0]:
        print(yellow(OLD_EXTENSION))
    screens = {m["connector"]: m for m in (w.get("monitor") for w in wins) if m}
    for name, m in sorted(screens.items()):
        print(f"Monitor in use: {name or '?'} ({m['width']}x{m['height']})")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="workspace", description="Save everything you have open under a name, and bring it back later.",
        epilog="Example: workspace close thesis   ...   workspace open thesis")
    p.add_argument("--version", action="version", version=f"workspace {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def add(name, fn, help_, takes_name=True):
        sp = sub.add_parser(name, help=help_, description=help_)
        if takes_name:
            sp.add_argument("name")
        sp.set_defaults(fn=fn)
        return sp

    for sp in (add("close", lambda a: cmd_save(a, close=True), "save the open windows, then close them"),
               add("save", cmd_save, "save the open windows and leave them open")):
        sp.add_argument("--dry-run", action="store_true", help="show what would be saved, change nothing")
        sp.add_argument("--only", nargs="+", metavar="APP", help="only windows whose app name contains APP")
    add("open", cmd_open, "reopen a saved workspace").add_argument(
        "--no-place", action="store_true", help="do not restore monitor, desktop, position and size")
    add("list", cmd_list, "list saved workspaces", takes_name=False)
    add("show", cmd_show, "show what a workspace contains").add_argument(
        "--json", action="store_true", help="print the raw saved file")
    add("delete", cmd_delete, "delete a saved workspace")
    add("check", cmd_check, "check that the setup works", takes_name=False)
    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except (BridgeError, store.StoreError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
