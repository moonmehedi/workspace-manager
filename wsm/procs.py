"""Small helpers for reading /proc (process command lines, working directories)."""
import os
import time


def cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        # Chromium/Electron rewrite their process title, which glues every argument
        # into one space-separated string; split it back apart.
        if len(args) == 1 and " --" in args[0]:
            args = args[0].split(" ")
        return args
    except OSError:
        return []


def cwd(pid):
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None


def started(pid):
    """Unix time at which a process started (0 if unknown)."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            ticks = int(f.read().rsplit(")", 1)[1].split()[19])
        with open("/proc/uptime") as f:
            uptime = float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0
    return time.time() - uptime + ticks / os.sysconf("SC_CLK_TCK")


def children(pid):
    out = []
    try:
        for p in os.listdir("/proc"):
            if p.isdigit():
                try:
                    with open(f"/proc/{p}/stat") as f:
                        ppid = int(f.read().rsplit(")", 1)[1].split()[1])
                    if ppid == pid:
                        out.append(int(p))
                except (OSError, ValueError, IndexError):
                    pass
    except OSError:
        pass
    return out


def descendants(pid):
    found, stack = [], [pid]
    while stack:
        for c in children(stack.pop()):
            found.append(c)
            stack.append(c)
    return found


def flag_value(args, name):
    """Return the value of --name=value or '--name value' from an argument list."""
    for i, a in enumerate(args):
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
        if a == name and i + 1 < len(args):
            return args[i + 1]
    return None
