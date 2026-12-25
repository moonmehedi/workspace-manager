"""Talks to the GNOME Shell extension (org.wsm.Bridge) over the session D-Bus."""
import json
import os

UUID = "workspace-bridge@wsm.local"

SETUP_HELP = f"""The window bridge is not running.

Wayland does not let normal programs see other windows, so this tool uses a
small GNOME Shell extension. One-time setup:
  1. Run ./install.sh
  2. Log out and log back in (GNOME only discovers new extensions at login)

Still not working? See its state with:  gnome-extensions info {UUID}"""

OLD_EXTENSION = ("note: GNOME is still running the previous version of the extension, so monitors are "
                 "not restored yet. Log out and back in once.")


class BridgeError(RuntimeError):
    pass


class Bridge:
    def __init__(self):
        try:
            from gi.repository import Gio, GLib
        except ImportError as exc:
            raise BridgeError(f"python3-gi is required ({exc}). Install it with: sudo apt install python3-gi")
        self._variant = GLib.Variant
        self._error = GLib.Error
        try:
            self._proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                "org.wsm.Bridge", "/org/wsm/Bridge", "org.wsm.Bridge", None)
            running = self._proxy.get_name_owner() is not None
            if running:
                self._call("Ping")
        except GLib.Error as exc:
            raise BridgeError(f"{SETUP_HELP}\n\nDetails: {exc.message}")
        if not running:
            raise BridgeError(SETUP_HELP)

    def _call(self, method, signature=None, *args):
        params = self._variant(signature, args) if signature else None
        return self._proxy.call_sync(method, params, 0, 5000, None).unpack()[0]

    def windows(self):
        """Every normal window, bottom-most first."""
        return json.loads(self._call("ListWindows"))

    def close(self, wid):
        return self._call("Close", "(s)", wid)

    def apply(self, wid, geometry):
        """Put a window back on its monitor and desktop, at its old size and state."""
        try:
            return self._call("Apply", "(ss)", wid, json.dumps(geometry))
        except self._error as exc:
            if "UnknownMethod" not in exc.message:
                raise
            return self._apply_v1(wid, geometry)

    def _apply_v1(self, wid, g):
        """Fallback until the next login loads the current extension."""
        return self._call("Place", "(siiiiib)", wid, g.get("x", 0), g.get("y", 0), g.get("width", 0),
                          g.get("height", 0), g.get("workspace", -1), bool(g.get("maximized")))

    def raise_window(self, wid):
        try:
            return self._call("Raise", "(s)", wid)
        except self._error:
            return False


def session_info():
    return {
        "type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
    }
