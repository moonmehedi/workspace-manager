#!/usr/bin/env bash
# Installs the `workspace` command for your user only (nothing system-wide, no sudo
# unless a missing package must be installed, and then it asks first).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UUID="workspace-bridge@wsm.local"
EXT_DIR="$HOME/.local/share/gnome-shell/extensions"
CONF="$HOME/.config/workspace-manager"
EDGE_PORT=9222

say() { printf '\n== %s\n' "$*"; }

say "Checking dependencies"
missing=()
python3 -c 'import gi' 2>/dev/null || missing+=(python3-gi)
command -v gnome-extensions >/dev/null || missing+=(gnome-shell-extension-prefs)
if ((${#missing[@]})); then
  echo "Missing packages: ${missing[*]}"
  read -r -p "Install them with apt now (needs sudo)? [y/N] " ans
  if [[ "$ans" =~ ^[Yy] ]]; then sudo apt install -y "${missing[@]}"; else echo "Cannot continue without them."; exit 1; fi
fi
for app in code microsoft-edge-stable remmina nautilus; do
  command -v "$app" >/dev/null && echo "found: $app" || echo "not installed (that app will just be unsupported): $app"
done
echo "session: ${XDG_SESSION_TYPE:-unknown}"

say "Putting 'workspace' on your PATH"
mkdir -p "$HOME/.local/bin"
ln -sfn "$HERE/workspace" "$HOME/.local/bin/workspace"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "NOTE: add ~/.local/bin to your PATH (open a new terminal or log in again).";; esac

say "Installing the GNOME Shell window-bridge extension"
mkdir -p "$EXT_DIR"
ln -sfn "$HERE/extension/$UUID" "$EXT_DIR/$UUID"
# Mark it enabled so GNOME turns it on at the next login (works even before GNOME has seen it).
current="$(gsettings get org.gnome.shell enabled-extensions)"
if [[ "$current" != *"$UUID"* ]]; then
  if [[ "$current" == "@as []" || "$current" == "[]" ]]; then new="['$UUID']"; else new="${current%]}, '$UUID']"; fi
  gsettings set org.gnome.shell enabled-extensions "$new"
fi
gnome-extensions enable "$UUID" 2>/dev/null || true

say "Config folder and ignore list"
mkdir -p "$CONF/workspaces"
[[ -f "$CONF/ignore.txt" ]] || printf '# One WM_CLASS or app id per line. Matching windows are never saved or closed.\n' > "$CONF/ignore.txt"

say "Tab completion"
mkdir -p "$HOME/.local/share/bash-completion/completions"
ln -sfn "$HERE/completions/workspace.bash" "$HOME/.local/share/bash-completion/completions/workspace"

say "Edge launcher (so Edge tabs can be read)"
SRC=/usr/share/applications/microsoft-edge.desktop
if [[ -f "$SRC" ]]; then
  mkdir -p "$HOME/.local/share/applications"
  sed "s#/usr/bin/microsoft-edge-stable#/usr/bin/microsoft-edge-stable --user-data-dir=$CONF/edge-profile --remote-debugging-port=$EDGE_PORT#" \
    "$SRC" > "$HOME/.local/share/applications/microsoft-edge.desktop"
  update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
  echo "Edge now starts from the app menu with a debug port and its own profile folder:"
  echo "  $CONF/edge-profile   (sign in to your sites once there)"
fi

say "Done"
echo "1. Log out and log back in ONCE so GNOME loads the extension."
echo "2. Then run:  workspace check"
