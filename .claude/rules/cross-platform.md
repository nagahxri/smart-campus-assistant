# Cross-platform rules (macOS, Windows 11, Linux)

- Paths: use `pathlib.Path` and `PROJECT_ROOT` from `app.core.config`. Never hard-code `/` or `\\`
  separators, absolute paths, or home directories. Paths may contain spaces.
- Files: always pass `encoding="utf-8"` when reading/writing text.
- Time: store and compare UTC-aware datetimes; convert to `Europe/Vienna` (zoneinfo + `tzdata`) only for display.
- No shell-specific commands in Python (`os.system`, `subprocess(..., shell=True)`).
- Commands in docs must be given for both bash/zsh and PowerShell when they differ.
  Prefer `uv run ...` commands, which are identical everywhere.
- Every `scripts/*.sh` must have a `scripts/*.ps1` twin doing the same thing (and vice versa).
  PowerShell scripts: ASCII only, work in Windows PowerShell 5.1, check `$LASTEXITCODE` after native commands.
- Line endings are handled by `.gitattributes` (LF, except `.ps1` = CRLF). Don't fight it in your editor.
- Don't rely on case-insensitive file names (macOS/Windows) — Linux and CI are case-sensitive.
- CI runs tests on ubuntu, windows and macos. A change that passes locally on one OS is not done until CI is green.
