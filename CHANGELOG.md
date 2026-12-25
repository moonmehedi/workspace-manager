# Changelog

## 1.0.0 (2026-12-25)

First stable release.

### Added
- Windows return to the monitor they were on. If it is unplugged, they open on the main screen.
- Browser tabs are read from your normal profile, for Edge, Chrome, Brave, Chromium and Vivaldi.
- VSCodium, Cursor and VS Code Insiders.
- Other apps reopen with their document when it can be worked out.
- Stacking order, full screen and minimized state are restored.
- `workspace show --json`, `workspace --version` and `uninstall.sh`.
- Tests, and checks on every pull request.

### Changed
- Apps start side by side, so a workspace opens faster.
- The terminal you type in is never saved or closed.

### Fixed
- Windows no longer grow by a pixel or two each time when text scaling is on.
- Tabs opened just before saving are no longer missed.
- Floating panels, such as the LibreOffice Navigator, are no longer saved as separate windows.

### Removed
- The separate Edge profile with a debugging port. `install.sh` gives you back the original Edge launcher.
