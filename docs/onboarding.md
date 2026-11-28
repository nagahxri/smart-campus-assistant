# Onboarding: set up your laptop (≈15 minutes)

Every member does this once. Afterwards you can run the app, run the tests and start Claude Code
with the shared project instructions.

## 1. Install prerequisites

You need **Git**, **uv** and an editor. You do **not** need to install Python yourself: uv installs the
pinned version (3.12) into the project.

### macOS (Member 1)
```bash
xcode-select --install          # provides git (skip if `git --version` works)
brew install uv                 # or: curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Windows 11 (Members 2 & 3), in PowerShell
```powershell
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
# Close and reopen PowerShell so PATH updates, then check:
git --version
uv --version
```
If `winget` is unavailable: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
and Git from https://git-scm.com/download/win. Git Bash is **not** required.

Recommended once: `git config --global core.autocrlf false`. Our `.gitattributes` handles line endings.

### Linux (Member 4)
```bash
sudo apt install git curl            # Fedora: sudo dnf install git curl
curl -LsSf https://astral.sh/uv/install.sh | sh
exec $SHELL                           # reload PATH
```

### Everyone: identify yourself to Git
```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

## 2. Clone and set up

**macOS / Linux**
```bash
git clone https://github.com/<ORG_OR_USER>/smart-campus-assistant.git
cd smart-campus-assistant
./scripts/setup.sh
```

**Windows PowerShell**
```powershell
git clone https://github.com/<ORG_OR_USER>/smart-campus-assistant.git
cd smart-campus-assistant
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```
(To skip `-ExecutionPolicy Bypass` from now on, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. After that, `.\scripts\setup.ps1` works.)

The setup script:
1. checks Git and uv and tells you how to install whichever is missing,
2. installs Python 3.12 (`uv python install`),
3. creates `.venv` from `uv.lock` (`uv sync`),
4. creates `.env` from `.env.example` with a random `INGEST_TOKEN` (only if `.env` doesn't exist yet),
5. runs Ruff and pytest.

Expected end of output:
```
==> pytest
...
31 passed, 1 skipped in 0.5s        (the skipped test needs the optional AI extra)
All checks passed.
==> Setup complete. Start the app with: ./scripts/run.sh  ->  http://127.0.0.1:8000
```
The script is safe to run again at any time, for example after pulling new dependencies.
Optional local LLM answers (Member 3 / demo laptop): install [Ollama](https://ollama.com), run
`ollama pull llama3.2:3b`, then set `AI_PROVIDER=ollama` in `.env`. No API key or extra Python package needed.

## 3. Run the app

| OS | Command |
|---|---|
| macOS / Linux | `./scripts/run.sh` |
| Windows | `.\scripts\run.ps1` |
| Any OS | `uv run python -m app` |

Open http://127.0.0.1:8000. Check http://127.0.0.1:8000/health, which should return
`{"status":"ok", ..., "sensor_mode":"simulated", "assistant":"rule_based"}`. Stop with `Ctrl+C`.

## 4. Open the project in your IDE

### VS Code
1. `code .` from the repo root (or *File → Open Folder…*).
2. Accept **"Install recommended extensions"**: Python, Pylance, Ruff, Claude Code, EditorConfig, GitHub PRs
   (listed in `.vscode/extensions.json`).
3. Select the interpreter: `Ctrl/Cmd+Shift+P` → *Python: Select Interpreter* → `.venv`
   (macOS/Linux: `.venv/bin/python`, Windows: `.venv\Scripts\python.exe`).
4. Testing tab (flask icon) discovers the pytest tests. *Run and Debug* has "Run app (debug)" and "Debug tests".
   Files are formatted with Ruff on save.

### IntelliJ IDEA (Ultimate or Community + Python plugin) / PyCharm
1. Install plugins: **Python** (Community: "Python Community Edition"), **Ruff** (by koxudaxi),
   **EditorConfig** (bundled), and optionally **Claude Code [Beta]**.
2. *File → Open…* → select the repo folder.
3. *File → Project Structure → SDKs → Add Python SDK → Existing environment* (or *uv* if offered) →
   pick `.venv/bin/python` (macOS/Linux) or `.venv\Scripts\python.exe` (Windows). Set it as the project SDK.
4. *Settings → Tools → Python Integrated Tools → Default test runner: pytest*.
5. *Settings → Tools → Ruff*: enable "Run ruff when the python file is saved".
6. Run configuration: *Run → Edit Configurations → + → Python* → **Module name** `app`,
   working directory = repo root. Tests: right-click `tests` → *Run 'pytest in tests'*.
7. `.idea/` is git-ignored, so your IDE settings stay personal.

Nobody has to use the same IDE. The shared settings live in `pyproject.toml`, `.editorconfig` and `.gitattributes`.

## 5. Claude Code

Each person uses **their own** account. Never share credentials, `~/.claude`, API keys or session files.

```bash
# install (once): see https://docs.claude.com/en/docs/claude-code (native installer or npm)
cd smart-campus-assistant        # ALWAYS start from the repo root
claude                           # first run: log in with YOUR account
```
Starting from the repo root makes Claude Code load the shared configuration:
- `CLAUDE.md`: project context, commands, rules, what to ask before changing
- `.claude/rules/*.md`: coding, testing, security, cross-platform, git rules
- `.claude/skills/`: `/feature`, `/review`, `/testing`, `/integration`
- `.claude/settings.json`: shared permissions (allows `uv run pytest`/`ruff`, denies reading `.env` and force-push)

Personal tweaks go in `.claude/settings.local.json` or `CLAUDE.local.md`. Both are git-ignored.

Typical use:
```
/feature add a "last updated" time to each room card
/testing
/review
/integration feature/frontend feature/backend-api
```
In VS Code / IntelliJ you can use the Claude Code extension/plugin. It uses the same files.

## 6. Pick up your branch

```bash
git switch -c feature/<your-area>      # backend-api | frontend | ai-assistant | hardware-integration
git push -u origin HEAD
```
Then read [team-workflow.md](team-workflow.md) and [CONTRIBUTING.md](../CONTRIBUTING.md).

## Creating the GitHub repository (one person, once)

Website: GitHub → **New repository** → name `smart-campus-assistant`, **no** README/.gitignore/license
(the repo already has them). Then from the project folder:
```bash
git remote add origin https://github.com/<ORG_OR_USER>/smart-campus-assistant.git
git push -u origin main
```
Or with the GitHub CLI (`brew install gh` / `winget install GitHub.cli`, then `gh auth login`):
```bash
gh repo create smart-campus-assistant --private --source . --remote origin --push
```
Then: *Settings → Collaborators* → invite the three teammates, and set up branch protection
([CONTRIBUTING.md](../CONTRIBUTING.md#setting-up-branch-protection-repo-owner-once)).

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv: command not found` / `uv is not recognized` | Open a **new** terminal after installing. On Linux, run `exec $SHELL`. Check `~/.local/bin` is on PATH. |
| PowerShell: "running scripts is disabled on this system" | Use `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1`, or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `./scripts/setup.sh: Permission denied` | `chmod +x scripts/*.sh` (or `bash scripts/setup.sh`) |
| `$'\r': command not found` in a `.sh` script | The file was saved with CRLF endings (usually by an editor). Restore it: `git checkout -- scripts/setup.sh`, or run it with `bash scripts/setup.sh` after converting it to LF in your editor |
| `Address already in use` / port 8000 busy | Set `PORT=8001` in `.env`, or stop the other server |
| `uv sync` says lockfile is outdated | Someone changed `pyproject.toml` without `uv.lock`. Run `uv lock`, commit both, tell them. |
| IDE shows unresolved imports | The interpreter isn't `.venv`. Select it (step 4). |
| Tests fail only on your machine | Run `uv sync` and check `git status` for local changes. Tests ignore `.env`, so it's not your config. |
| `/health` shows `"sensor_mode":"ingest"` and rooms show "Unknown" | Expected when no bridge is sending data. Use `SENSOR_MODE=simulated` or send readings (hardware docs). |
| `/health` shows `"assistant":"ollama"` but answers say `rule_based` | Ollama isn't running or the model isn't pulled: start Ollama, run `ollama pull llama3.2:3b` (or the `OLLAMA_MODEL` you set) |
