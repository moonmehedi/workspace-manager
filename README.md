# workspace-manager

Save everything you have open (VS Code folders, Edge tabs, Remmina sessions, Files
folders, terminals, other apps) under a name, close it all, and bring it back later
with one command. Nothing to configure by hand: the tool looks at what is open.

```
workspace close usability     # save what is open as "usability", then close those windows
workspace open  usability     # reopen it
workspace save  aging         # save without closing
workspace list | show NAME | delete NAME
workspace check               # is the setup working?
```
Options for `save`/`close`: `--dry-run` (show what would be captured, change nothing),
`--only CLASS...` (limit to certain apps). Options for `open`: `--no-place`.

## Demo (60 s)
[![Watch the demo](docs/demo-poster.png)](docs/demo.webm)

The video uses made-up example data only. `docs/make_demo.py` regenerates it.

## Setup (once)
1. `./install.sh` (asks before installing any package; only touches your home folder).
2. **Log out and back in once.** On Wayland, GNOME only loads new extensions at login.
3. `workspace check` should say `Bridge: running`.
4. Start Edge from the app menu from now on (the installer made it start with a
   debug port and its own profile; sign in to your sites once in that profile).

## Wayland, in plain words
Wayland stops normal programs from seeing other windows, so `wmctrl`/`xdotool` do
not work. Instead a ~100-line GNOME Shell extension (`extension/`) runs inside the
desktop and answers four questions over D-Bus: list windows, close one, move one,
ping. Everything else is Python in `wsm/`. No Xorg login needed.

## What is saved
| App | Saved | Restored with |
|---|---|---|
| VS Code | folder / .code-workspace (from title + VS Code's state files) | `code --new-window --folder-uri` |
| Edge | each window's tab URLs, profile folder | `msedge --user-data-dir ... --new-window urls` |
| Remmina | connection profile | `remmina -c profile.remmina` |
| Files | folder | `nautilus --new-window` |
| Terminal | working directory | `ptyxis -d dir` (also gnome-terminal, kgx) |
| anything else | its command line | the same command |

Plus size, position, maximized state and virtual desktop. Files live in
`~/.config/workspace-manager/workspaces/NAME.json` (human readable).

## Safety
* Only files in `~/.config/workspace-manager/` are written. Project files are never touched.
* Only windows that were successfully saved are closed. Skipped ones stay open and are listed.
* Windows are closed politely. If an app shows an unsaved-changes dialog it stays open
  and the tool tells you which one. Nothing is force-killed.
* Never saved or closed: GNOME Shell and the desktop icons. The Claude app is saved and reopened but never closed. Also ignored: anything
  listed in `~/.config/workspace-manager/ignore.txt` (one WM_CLASS or app id per line).

## Known limitations
* **Edge tabs**: Chromium only exposes tabs over the debug port, and refuses it for the
  default profile, hence the separate profile. Tab *order* and *pinned* state are not
  available through that interface, so tabs come back as normal tabs, possibly reordered.
  The debug port (127.0.0.1:9222) lets any program on your computer control that Edge.
* Wayland apps cannot place themselves: windows open, then jump to the saved spot.
* Several VS Code windows on same-named folders, or several tabs per terminal window,
  can be matched imperfectly. Files uses the folder *name* to find the path.
* Folders outside your home folder are not found by the Files handler and are skipped.
* Not built: auto-save at logout and per-workspace app-menu shortcuts.

## Adding an app
Copy a small file in `wsm/apps/` (e.g. `remmina.py`), implement `claims`, `capture`,
`launch`, and add it to `HANDLERS` in `wsm/apps/__init__.py`.
