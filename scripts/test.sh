#!/usr/bin/env bash
# Lint, format check and tests - the same checks CI runs.
# Extra arguments go to pytest, e.g.: ./scripts/test.sh tests/unit -k presence
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
command -v uv >/dev/null 2>&1 || { echo "ERROR: uv not found. Run ./scripts/setup.sh first." >&2; exit 1; }

echo "==> ruff check";        uv run ruff check .
echo "==> ruff format --check"; uv run ruff format --check .
echo "==> pytest";            uv run pytest "$@"
echo "All checks passed."
