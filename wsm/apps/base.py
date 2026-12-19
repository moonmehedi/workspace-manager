"""Base class for per-app handlers.

To support a new app, copy one of the small files in this folder, subclass
AppHandler, and add the class to HANDLERS in apps/__init__.py. Nothing else
needs to change.
"""
import subprocess


class Skip(Exception):
    """Raised by capture() when a window cannot be saved; the message says why."""


class Context:
    """Shared scratch space for one run (so expensive lookups happen once)."""
    def __init__(self, all_windows):
        self.windows = all_windows
        self.cache = {}


class AppHandler:
    name = "app"

    def claims(self, win):
        """True if this handler understands the given window."""
        raise NotImplementedError

    def capture(self, win, ctx):
        """Return a dict describing how to reopen this window. Raise Skip(reason) to skip."""
        raise NotImplementedError

    def launch(self, entry, ctx):
        """Start the app so this entry's window appears."""
        raise NotImplementedError

    def new_window_matches(self, entry):
        """Return a function(win)->bool recognising the window launch() creates."""
        return lambda w: False

    def is_open(self, entry, windows, ctx):
        """True if this entry is already open (so 'open' must not duplicate it)."""
        return False

    # helper
    @staticmethod
    def spawn(cmd):
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    @staticmethod
    def cls(win):
        return f"{win.get('wm_class', '')} {win.get('app_id', '')}".lower()
