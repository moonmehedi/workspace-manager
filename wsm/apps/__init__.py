"""Registry of app handlers. Order matters: the first handler that claims a window wins."""
from .browser import Browser
from .desktop_app import DesktopApp
from .nautilus import Nautilus
from .remmina import Remmina
from .terminal import Terminal
from .vscode import VSCode

HANDLERS = [VSCode(), Browser(), Remmina(), Nautilus(), Terminal(), DesktopApp()]
BY_NAME = {h.name: h for h in HANDLERS}
# Names used in files saved by versions before 1.0.
BY_NAME["edge"] = BY_NAME["browser"]
BY_NAME["generic"] = BY_NAME["app"]
