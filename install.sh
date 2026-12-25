#!/usr/bin/env bash
# Installs the `workspace` command for your user only. Nothing is installed
# system-wide; sudo is used only to add a missing package, and it asks first.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UUID="workspace-bridge@wsm.local"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/workspace-manager"

step() { printf '  \033[32m+\033[0m %s\n' "$*"; }
fail() { printf 'error: %s\n' "$*" >&2; exit 1; }

command -v gnome-shell >/dev/null || fail "this tool needs the GNOME desktop."
if ! python3 -c 'from gi.repository import Gio' 2>/dev/null; then
  command -v apt >/dev/null || fail "please install PyGObject (python3-gi) first."
  read -r -p "The package python3-gi is missing. Install it with sudo apt? [y/N] " answer
  [[ "$answer" =~ ^[Yy] ]] || fail "python3-gi is required."
  sudo apt install -y python3-gi
fi

mkdir -p "$HOME/.local/bin" "$DATA/gnome-shell/extensions" "$DATA/bash-completion/completions" "$CONF/workspaces"

ln -sfn "$HERE/workspace" "$HOME/.local/bin/workspace"
step "command:    ~/.local/bin/workspace"

ln -sfn "$HERE/completions/workspace.bash" "$DATA/bash-completion/completions/workspace"
step "completion: bash"

ln -sfn "$HERE/extension/$UUID" "$DATA/gnome-shell/extensions/$UUID"
# GNOME has not seen a new extension yet, so `gnome-extensions enable` would fail.
# Adding it to the list directly makes GNOME switch it on at the next login.
python3 - "$UUID" <<'PY'
import sys
from gi.repository import Gio
s = Gio.Settings.new("org.gnome.shell")
on = s.get_strv("enabled-extensions")
if sys.argv[1] not in on:
    s.set_strv("enabled-extensions", on + [sys.argv[1]])
off = s.get_strv("disabled-extensions")
if sys.argv[1] in off:
    s.set_strv("disabled-extensions", [e for e in off if e != sys.argv[1]])
Gio.Settings.sync()
PY
step "extension:  $UUID"

[[ -f "$CONF/ignore.txt" ]] || cat > "$CONF/ignore.txt" <<'TXT'
# One app per line, for example:  org.gnome.Calculator
# Windows of these apps are never saved and never closed.
TXT
step "settings:   $CONF"

# Versions before 1.0 replaced the Edge launcher to open a debugging port.
# That is no longer needed, so give the original launcher back.
OLD_EDGE="$DATA/applications/microsoft-edge.desktop"
if [[ -f "$OLD_EDGE" ]] && grep -q "workspace-manager/edge-profile" "$OLD_EDGE"; then
  rm "$OLD_EDGE"
  step "removed the old Edge launcher; Edge uses your normal profile again"
fi

echo
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Note: ~/.local/bin is not on your PATH yet. It will be after you log in again." ;; esac
echo "Last step: log out and back in once, then run:  workspace check"
