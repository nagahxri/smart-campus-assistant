## What does this PR do?
<!-- One or two sentences. Link the issue: "Closes #12" -->

## Area
- [ ] Backend API / services
- [ ] Frontend
- [ ] AI assistant
- [ ] Hardware integration
- [ ] Docs / tooling

## Shared contract changes
- [ ] No changes to `app/models/schemas.py`, `/api/v1` routes, `main.py`, `pyproject.toml`/`uv.lock`
- [ ] Yes — announced to the team, and `docs/api-contracts.md` is updated

## How was it tested?
<!-- Commands you ran and what you saw. Be exact. -->
- [ ] `uv run ruff check .` passes
- [ ] `uv run ruff format --check .` passes
- [ ] `uv run pytest` passes (count: __ passed)
- [ ] Tried it in the browser / via curl (describe)

## Checklist
- [ ] Simulated data is never presented as hardware data
- [ ] No secrets, `.env`, or personal config committed
- [ ] Works without the physical board (simulator/fakes)
- [ ] `.sh` and `.ps1` scripts kept in sync (if touched)
