"""Registry of app handlers. Order matters: the first handler that claims a window wins."""
from .edge import Edge
from .generic import Generic
from .nautilus import Nautilus
from .remmina import Remmina
from .terminal import Terminal
from .vscode import VSCode

HANDLERS = [VSCode(), Edge(), Remmina(), Nautilus(), Terminal(), Generic()]
BY_NAME = {h.name: h for h in HANDLERS}
