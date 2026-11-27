#!/usr/bin/env bash
# One-time (and safe to re-run) setup for macOS and Linux.
# Usage: ./scripts/setup.sh            (add --ai to also install the optional Claude SDK)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

info() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nERROR: %s\n' "$1" >&2; exit 1; }

info "Checking prerequisites"
command -v git >/dev/null 2>&1 || fail "git is not installed.
  macOS:  xcode-select --install   (or: brew install git)
  Linux:  sudo apt install git     (Fedora: sudo dnf install git)"
command -v uv >/dev/null 2>&1 || fail "uv is not installed.
  macOS:  brew install uv
  Linux/macOS: curl -LsSf https://astral.sh/uv/install.sh | sh   (then open a new terminal)
  Docs:   https://docs.astral.sh/uv/getting-started/installation/"
echo "git: $(git --version)"
echo "uv:  $(uv --version)"

info "Installing Python $(cat .python-version) via uv (skipped if already installed)"
uv python install

info "Creating/updating the virtual environment (.venv) from uv.lock"
if [[ "${1:-}" == "--ai" ]]; then
  uv sync --extra ai
else
  uv sync
fi

if [[ ! -f .env ]]; then
  info "Creating .env from .env.example"
  cp .env.example .env
  token="$(uv run python -c 'import secrets; print(secrets.token_urlsafe(24))')"
  uv run python - "$token" <<'PY'
import pathlib, sys
p = pathlib.Path(".env")
p.write_text(p.read_text(encoding="utf-8").replace("INGEST_TOKEN=\n", f"INGEST_TOKEN={sys.argv[1]}\n", 1), encoding="utf-8")
PY
  echo "Generated a random INGEST_TOKEN in .env (keep it private)."
else
  info ".env already exists - leaving it unchanged"
fi

info "Running lint and tests"
"$ROOT/scripts/test.sh"

info "Setup complete. Start the app with: ./scripts/run.sh  ->  http://127.0.0.1:8000"
