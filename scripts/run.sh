#!/usr/bin/env bash
# Start the development server (auto-reload). Host/port come from .env.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
command -v uv >/dev/null 2>&1 || { echo "ERROR: uv not found. Run ./scripts/setup.sh first." >&2; exit 1; }
[[ -f .env ]] || echo "Note: no .env found - using defaults. Run ./scripts/setup.sh to create one."
exec uv run python -m app
