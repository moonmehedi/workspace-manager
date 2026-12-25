"""Base class for per-app handlers.

To support a new app, copy one of the small files in this folder, subclass
AppHandler, and add it to HANDLERS in apps/__init__.py. Nothing else changes.
"""
import os
import subprocess


class Skip(Exception):
    """Raised when a window cannot be saved or reopened; the message says why."""


class Context:
    """Shared scratch space for one run, so expensive lookups happen once."""

    def __init__(self, all_windows):
        self.windows = all_windows
        self.cache = {}


class AppHandler:
    name = "app"

    def claims(self, win):
        """True if this handler understands the given window."""
        raise NotImplementedError

    def capture(self, win, ctx):
        """Return a dict describing how to reopen this window, or raise Skip(reason)."""
        raise NotImplementedError

    def launch(self, entry, ctx):
        """Start the app so that this entry's window appears."""
        raise NotImplementedError

    def new_window_matches(self, entry):
        """Return a function(win) -> bool that recognises the window launch() creates."""
        raise NotImplementedError

    def is_open(self, entry, windows, ctx):
        """True if this entry is already open, so `open` must not duplicate it."""
        return False

    def describe(self, entry):
        """Return (app label, detail) for messages."""
        raise NotImplementedError

    @staticmethod
    def spawn(cmd):
        """Start a program that keeps running after this command ends."""
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    @staticmethod
    def cls(win):
        return f"{win['wm_class']} {win['app_id']}".lower()

    @staticmethod
    def short(path):
        """Show /home/me/x as ~/x."""
        home = os.path.expanduser("~")
        return "~" + path[len(home):] if path == home or path.startswith(home + "/") else path
