# Demo script (target: 4–5 minutes)

Scenario: **"Is that booked room actually free?"** ghost booking detection. Update this file as the
product evolves; rehearse with a timer.

## Setup before going on stage

- [ ] Presentation laptop on latest `main` (`git pull && uv sync`), `.env` set for the demo mode
- [ ] App running: `uv run python -m app`. `/health` shows the expected `sensor_mode` and `assistant`
- [ ] Live Lab session open and board running (or fallback ready, see below)
- [ ] Browser: app at http://127.0.0.1:8000, Live Lab tab, slides. Zoom 125%+ so the audience can read it
- [ ] Backup video of the hardware working, ready to play offline

## Flow

| # | Time | What we show | Say |
|---|---|---|---|
| 1 | 0:00–0:40 | **Problem.** Slide: student Lena needs a quiet room; the booking system says everything is taken | "Rooms are booked, but are they used? Around campus, booked rooms often sit empty." |
| 2 | 0:40–1:20 | **User asks.** Type in the app: *"Where can I study right now?"* | "Lena asks our assistant in plain language." |
| 3 | 1:20–2:30 | **Board provides input.** Live Lab tab: the PSoC™ Edge E84 producing the presence signal for Lecture Hall 101 | "This is the real board in Infineon Live Lab. It reports whether anyone is in the room." (Only say "real" if it is.) |
| 4 | 2:30–3:20 | **Assistant processes.** Room card for STUR02 turns **Reserved / Not in use**; source label shows `hardware` | "Booking says taken, the sensor says empty, so the assistant flags a ghost booking." |
| 5 | 3:20–4:10 | **Useful answer.** Assistant suggests a free room / the ghost-booked room with a note | "Lena gets a room in seconds instead of walking the floor." |
| 6 | 4:10–4:40 | **Wrap-up.** Architecture slide: board → bridge → app → assistant; what's next | "The board does the sensing. Without it, all we could show is the booking calendar." |

## Honesty rules

- If any part uses simulated signals, **say so** ("this reading is simulated; the badge shows it").
- Never describe manual or simulated input as a live hardware reading.
- If we use the fallback, say so.

## Fallbacks

| Failure | Action |
|---|---|
| Live Lab down / no slot | Play the backup video of the board; switch the app to `SENSOR_FALLBACK_TO_SIMULATION=true`; badge shows simulated |
| Wi-Fi down | Everything runs on localhost; use the default `AI_PROVIDER=rule_based` (no network needed) |
| Ollama not running / too slow | App automatically falls back to the rule-based answer |
| App crashes | `Ctrl+C`, `uv run python -m app` (starts in ~2 s; demo bookings are re-seeded only if `DEMO_SEED_BOOKINGS=true`) |

## Likely jury questions (prepare answers)

- What exactly does the board sense, and how does the data reach the app?
- What happens if the sensor is wrong or offline? (→ `unknown`, never "free")
- Privacy: no cameras/identities; only presence yes/no.
- How would this scale to a whole campus?
