"""Talks to the GNOME Shell extension (org.wsm.Bridge) over the session D-Bus."""
import json
import os
import time

SETUP_HELP = """The window bridge is not running.

Wayland does not let normal programs see other windows, so this tool needs its
small GNOME Shell extension. One-time setup:
  1. Run ./install.sh (it installs and enables the extension)
  2. Log out and log back in (GNOME only discovers new extensions at login)
Then try again. Check with:  gnome-extensions info workspace-bridge@wsm.local"""


class BridgeError(RuntimeError):
    pass


class Bridge:
    def __init__(self):
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio, GLib
        except Exception as exc:  # pragma: no cover
            raise BridgeError(f"python3-gi is required ({exc}). Install: sudo apt install python3-gi")
        self._GLib = GLib
        try:
            self._proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                "org.wsm.Bridge", "/org/wsm/Bridge", "org.wsm.Bridge", None)
            if self._proxy.get_name_owner() is None:
                raise BridgeError(SETUP_HELP)
            self._call("Ping")
        except BridgeError:
            raise
        except Exception:
            raise BridgeError(SETUP_HELP)

    def _call(self, method, params=None):
        result = self._proxy.call_sync(method, params, 0, 5000, None)
        return result.unpack()[0]

    def windows(self):
        return json.loads(self._call("ListWindows"))

    def close(self, wid):
        return self._call("Close", self._GLib.Variant("(s)", (wid,)))

    def place(self, wid, geo):
        v = self._GLib.Variant("(siiiiib)", (
            wid, int(geo.get("x", 0)), int(geo.get("y", 0)), int(geo.get("width", 0)),
            int(geo.get("height", 0)), int(geo.get("workspace", -1)), bool(geo.get("maximized", False))))
        return self._call("Place", v)

    def wait_for_new_window(self, known_ids, matches, timeout=25.0):
        """Poll until a window that is not in known_ids and satisfies matches(win) appears."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            for w in self.windows():
                if w["id"] not in known_ids and matches(w):
                    return w
            time.sleep(0.4)
        return None


def session_info():
    return {
        "type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
    }
