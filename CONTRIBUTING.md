# Contributing

Thank you for helping. Small, focused pull requests are easiest to review.

## Try your change

```bash
git clone https://github.com/moonmehedi/workspace-manager
cd workspace-manager
./workspace save test --dry-run     # runs straight from the folder
python3 -m unittest                 # the tests need no desktop
uvx ruff check .                    # the linter
```

Changes in `extension/` take effect after you log out and back in.

## Where things are

| Path | What it does |
|---|---|
| `wsm/cli.py` | The commands |
| `wsm/apps/` | One small file per kind of app |
| `wsm/chromium_session.py` | Reads browser tabs from the session file |
| `wsm/bridge.py` | Talks to the GNOME extension |
| `wsm/store.py` | Reads and writes saved workspaces |
| `extension/` | Lists, closes and places windows inside GNOME |

## Add an app

Any app already reopens through the general handler, `wsm/apps/desktop_app.py`. Write
a special one only when the app has something more to restore.

1. Copy `wsm/apps/remmina.py` and change it. `wsm/apps/base.py` explains each method.
2. Add it to `HANDLERS` in `wsm/apps/__init__.py`, before `DesktopApp`.
3. Add a test in `tests/test_apps.py`.

`workspace save x --dry-run` shows what your handler captures.

## Two rules

- Never close a window that was not saved, and never force an app to close.
- Never write outside `~/.config/workspace-manager`, except the small note in the runtime folder.
