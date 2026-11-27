# 48-hour timeline

All times in **Austrian local time (CET, UTC+1; late March–late October it is CEST, UTC+2)**.
**Assumption:** start Friday 18:00, end Sunday 18:00. If the real start differs, shift every row by the
same amount. The `T+` column is what matters.

| T+ | Local time | Milestone | Who |
|---|---|---|---|
| 0:00 | Fri 18:00 | Kickoff meeting (checklist below), confirm scenario & roles | all |
| 0:30 | Fri 18:30 | Everyone set up: `setup` script green, app runs, Claude Code logged in | all |
| 0:30–6:00 | Fri 18:30–00:00 | Hardware fact-finding in Live Lab (answer the open questions) | M4 (+M1 support) |
| 0:30–6:00 | | Backend: real room model & data needs; frontend: UI sketch; AI: question set | M1, M2, M3 |
| 6:00 | Sat 00:00 | **Decision point:** which hardware integration path (A–D)? Record an ADR in `docs/decisions/` | all |
| 6:00–8:00 | | Short night or continue; agree on who sleeps when | |
| 12:00 | Sat 06:00 | **Integration #1:** merge whatever works; `main` green | M1 |
| 12:00–24:00 | Sat 06:00–18:00 | Build the scenario end to end. First real board signal into the app | all |
| 24:00 | Sat 18:00 | **Integration #2 / midpoint review:** full demo flow works (simulated OK); hardware status? | all |
| 24:00–36:00 | Sat 18:00–Sun 06:00 | Hardware path working; AI answers polished; UI polish; tests | all |
| 36:00 | Sun 06:00 | **Integration #3:** demo runs on `main` with board input | M1 |
| 40:00 | Sun 10:00 | **Feature freeze.** Only bug fixes and demo polish | all |
| 40:00–44:00 | Sun 10:00–14:00 | Record backup demo video; write slides; rehearse 2× with timer | M2 lead |
| 44:00 | Sun 14:00 | Final `main` tagged: `git tag demo-final && git push --tags` | M1 |
| 46:00 | Sun 16:00 | Final rehearsal on the presentation laptop | all |
| 48:00 | Sun 18:00 | Submission / presentation | all |

## Rules of thumb

- If the real hardware signal isn't in the app by **T+30h**, switch the demo plan to whichever path is
  guaranteed to work (D or B), and be transparent about it.
- Sleep in shifts; no one codes 48 h straight. Tired code breaks `main`.
- The demo laptop is decided at T+24h and only gets `main`.
