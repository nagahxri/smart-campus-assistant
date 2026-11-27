# ADR 0001: Initial architecture and stack

- **Status:** accepted (workspace setup)
- **Date:** 2026-11-27

## Context
48-hour hackathon, four students with mixed experience on macOS, Windows 11 and Linux. We must use the
PSoC™ Edge E84 via Infineon Live Lab, but how data leaves Live Lab is not yet known.

## Decision
- Single FastAPI app; server-rendered Jinja2 page + plain JS; SQLite via stdlib; uv; pytest; Ruff.
- Hardware behind a `SensorAdapter` interface; simulator + protocol-neutral HTTP ingest endpoint; every
  reading labelled `simulated`/`hardware`.
- AI behind an `Assistant` interface; offline rule-based default, optional Claude adapter with automatic fallback.
- Scenario: ghost bookings + genuinely free rooms (one dataset serves both).

## Consequences
- Anyone can develop and test with no board, no API key and no network.
- The hardware path is decided later (ADR 0002) without changing app code outside `app/hardware/` and a bridge script.
- No frontend framework: less polish potential, but zero build tooling on four laptops.

## Template for new ADRs
Copy this file to `NNNN-short-title.md` with Context / Decision / Consequences. Keep it under a page.
