<div align="center">

<img src="docs/logo.svg" width="96" alt="">

# Workspace Manager

**Close your work. Open it again, exactly as it was.**

One command saves every open window under a name and closes it.
One command brings it all back: folders, browser tabs, documents, monitors.

[![Tests](https://github.com/moonmehedi/workspace-manager/actions/workflows/tests.yml/badge.svg)](https://github.com/moonmehedi/workspace-manager/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-e95420)](LICENSE)
![GNOME on Wayland](https://img.shields.io/badge/GNOME-Wayland-5e2750)

<a href="https://moonmehedi.github.io/workspace-manager/"><img src="docs/open.gif" width="800" alt="Typing workspace open advanced-ai. VS Code, Edge with three tabs and a PDF appear in their old places after two seconds."></a>

*Recorded in real time.* **[Watch the full demo (1:37, with sound)](https://moonmehedi.github.io/workspace-manager/)**

</div>

## Why

Setting up three apps for one project took 57 seconds by hand in the demo above.
Bringing them back with this tool took 2.2 seconds. If you switch between projects
six times a day, that is about 24 hours a year spent opening windows.

## Use it

```console
$ workspace close advanced-ai
  + Document Viewer    ~/projects/reading/lecture-7.pdf
  + Edge               3 tabs: en.wikipedia.org, numpy.org, docs.python.org
  + VS Code            ~/projects/image-classifier
Saved 3 windows as advanced-ai.
All closed. See you next time.

$ workspace open advanced-ai
```

| Command | What it does |
|---|---|
| `workspace close NAME` | Save the open windows, then close them |
| `workspace open NAME` | Bring them back |
| `workspace save NAME` | Save, but leave everything open |
| `workspace list` | Your saved workspaces |
| `workspace show NAME` | What is inside one |
| `workspace delete NAME` | Remove one |
| `workspace check` | Check that the setup works |

Add `--dry-run` to `close` or `save` to see what would happen first, or
`--only code edge` to include just some apps.

## Install

You need GNOME (the default Ubuntu desktop) and Python 3.10 or newer.

```bash
git clone https://github.com/moonmehedi/workspace-manager
./workspace-manager/install.sh
```

Then **log out and back in once**, and run `workspace check`. GNOME only loads new
extensions at login. Keep the folder: the installed command points to it.

To update, run `git pull` in the folder, then log out and back in.
To remove everything except your saved workspaces, run `./uninstall.sh`.

## What it remembers

| App | Comes back with |
|---|---|
| VS Code, VSCodium, Cursor | The folder or workspace |
| Edge, Chrome, Brave, Chromium, Vivaldi | Every window with its tabs, in your normal profile |
| Files | The folder |
| Terminal | The working folder |
| Remmina | The connection |
| Any other app | The app, and its document when that can be worked out |

For each window it also restores the **monitor**, virtual desktop, position, size,
and whether it was maximized. If a monitor is unplugged, its windows open on the
main screen instead.

## Safe by design

- **Nothing is forced to close.** An app with unsaved changes stays open, and you are told which one.
- **Only saved windows are closed.** If a window cannot be saved, it is left alone and listed.
- **Your files are never touched.** The tool writes only to `~/.config/workspace-manager`.
- **Nothing leaves your computer.** There is no network code.
- **Private browser windows are never saved.**
- The terminal you type in stays open.

Saved workspaces are readable JSON files that contain your tab addresses and folder
names, so treat them as private. To leave an app out for good, add its name to
`~/.config/workspace-manager/ignore.txt`.

## How it works

On Wayland, a normal program cannot see or move other windows. A small GNOME Shell
extension (`extension/`) does that part and offers it to the `workspace` command over
D-Bus. The command itself is plain Python with no dependencies beyond PyGObject,
which Ubuntu already includes.

Browser tabs are read from the session file the browser keeps for its own
"restore tabs" feature. No browser extension or debugging port is needed.

## Good to know

- Tested on Ubuntu 26.04 with GNOME 50. GNOME 48 and 49 should work but are untested. Other desktops are not supported.
- Tested with Edge. The other browsers use the same file format but have had less testing.
- Browser tabs reload when they come back. Pinned tabs return as normal tabs, and tab groups are not kept.
- A terminal comes back in the right folder, but the program that ran in it is not restarted.
- After a browser crash, answer its "restore pages" question before you save. Until then, it does not note its tabs.
- Any program on your computer can ask the extension for window titles, as with X11.

## Help out

Bug reports and new app handlers are welcome. Adding an app usually takes one small
file: see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
