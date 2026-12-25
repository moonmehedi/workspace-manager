#!/usr/bin/env bash
# Removes everything install.sh added. Your saved workspaces are kept.
set -euo pipefail
UUID="workspace-bridge@wsm.local"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/workspace-manager"

gnome-extensions disable "$UUID" 2>/dev/null || true
rm -f "$HOME/.local/bin/workspace" "$DATA/bash-completion/completions/workspace" "$DATA/gnome-shell/extensions/$UUID"
echo "Uninstalled. Your saved workspaces are still in $CONF"
