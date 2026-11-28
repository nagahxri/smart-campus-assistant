# Hardware integration: Infineon PSoC™ Edge E84 via Infineon Live Lab

> **Current demo path (no Live Lab access):** a **simulated** Seeed XIAO ESP32-S3 Sense in the Velxio browser
> simulator acts as the room board (path C below, with a simulated board). Its readings are labelled
> `simulated_board`, never `hardware`. See [velxio-board.md](velxio-board.md).
> Everything below about the PSoC™ Edge E84 is still unverified.

**Status: integration mechanism NOT yet verified.** Until it is, the app runs on clearly labelled
simulated signals, and the code contains no assumptions about the board's APIs, protocols or sensors.
Fill in the "Findings" table as facts are confirmed, with sources.

## 1. What the board must do in our demo

The board supplies the **presence signal**: is someone in the room? Combined with the booking, that
signal is the only thing that tells a ghost booking apart from a real one. Without it the app
can only show bookings, so the hardware plays a central role and isn't decoration.

Minimum we need: per room (or for one demo room), a periodic value we can map to
`presence` 0.0 (nobody) … 1.0 (someone), plus a timestamp.

## 2. Open questions to answer first (Member 4, hours 0–6)

Answer from official Infineon documentation, Live Lab instructions or organisers. Record the source.

**Board / sensors**
- [ ] Which exact kit is in Live Lab (e.g. the PSoC™ Edge E84 evaluation or AI kit) and which sensors are attached/enabled?
- [ ] Is there a sensor we can use for presence/occupancy (e.g. radar, microphone, motion, camera)? Which example firmware/model supports it?
- [ ] Does Infineon provide a ready-made presence/people-detection example (ModusToolbox™ code example, DEEPCRAFT™ model)?
- [ ] What is the output format of that example (text over UART, structured data, LEDs/display only)?

**Live Lab access**
- [ ] How do we access the board: browser IDE, remote desktop, remote debugger, webcam view?
- [ ] Can we flash our own firmware, or only run predefined examples?
- [ ] Can we see the board's serial/console output? Can we **export** it (download log, copy, stream)?
- [ ] Can the board or Live Lab make outbound network requests (HTTP to our laptop/server)? Probably not, so verify.
- [ ] Can we inject or simulate sensor input in Live Lab (allowed per challenge rules), and how?
- [ ] Session limits: time slots, how many team members at once, reservation needed?
- [ ] What happens on disconnect: does the board keep running?

**Demo**
- [ ] Can we show Live Lab live during the final presentation (network, login, slot booking)?
- [ ] Backup: can we record a video of the board producing the signal?

### Findings (fill in)

| Question | Answer | Source (doc/link/person) | Date |
|---|---|---|---|
| Kit / sensors available | | | |
| Presence-capable signal | | | |
| Output channel & format | | | |
| Network from board/Live Lab | | | |
| Signal injection / simulation | | | |

## 3. Architecture: keep the board isolated

```
[PSoC Edge E84 in Live Lab] --(mechanism TBD)--> [bridge script] --HTTP POST--> /api/v1/sensors/readings
                                                                                   │
                                          IngestSensorAdapter (source="hardware") ─┘
SimulatedSensorAdapter (source="simulated")  ── same SensorAdapter interface ──>  RoomService
```

- Board-specific code lives **only** in `app/hardware/` and in a bridge script (`scripts/` or a new `bridge/` folder).
- The app depends only on `SensorAdapter.read(room_id, sensor_type) -> SensorReading`.
- The **ingest endpoint** is deliberately protocol-neutral: whatever the real mechanism is (serial
  output, log file, Live Lab export, manual relay), a bridge parses it and POSTs a reading.
  `scripts/send_reading.py` is the template for that bridge.

### Common sensor-data interface

```json
{ "room_id": "HS-101", "sensor_type": "presence", "value": 1.0,
  "device_id": "psoc-e84-livelab", "timestamp": "2026-11-27T17:31:22Z" }
```
Map the board's raw output to `value` in the bridge (e.g. "person detected" → 1.0, "none" → 0.0,
a confidence score → that score). Keep the raw→value mapping in **one** function with a unit test.
New sensor types are added to `SensorType` only once the signal is confirmed.

## 4. Candidate integration paths (choose after verification)

| Path | When it applies | Bridge does |
|---|---|---|
| A. Serial/console stream | We can read board output live on a machine we control | Read lines (e.g. with `pyserial`, added only then), parse, POST |
| B. Exported log | Live Lab lets us download/copy output | Parse file → POST readings (replay with real timestamps clearly stated) |
| C. Network from board | Board can reach our server | Firmware POSTs JSON directly to the ingest endpoint |
| D. Manual relay | Only a visual readout (LED/display/webcam) | Operator presses a key / runs `send_reading.py`. Say so honestly in the demo. |

None of these is assumed to work until verified. Prefer the simplest one that works reliably.

## 5. Developing without hardware

- Default `SENSOR_MODE=simulated`: five demo rooms, readings labelled `simulated`, yellow badge in UI.
- Change simulated values live: `PUT /api/v1/simulator/rooms/STUR02/presence {"value": 1.0}`.
- Test the ingest path with no board:
  ```bash
  # .env: SENSOR_MODE=ingest   (INGEST_TOKEN was generated by setup)
  uv run python -m app
  uv run python scripts/send_reading.py STUR02 0.0     # in a second terminal
  ```
  STUR02 becomes `ghost_booking` with `data_source: "hardware"`, because it came through the hardware path.
  For honesty, use `--device-id manual-cli` for hand-typed values; in the demo, only board-originated
  readings count as hardware data.
- All automated tests run without hardware (`tests/unit/test_hardware_abstraction.py`).

## 6. Switching between simulation and hardware

| `.env` setting | Behaviour |
|---|---|
| `SENSOR_MODE=simulated` | Simulator only |
| `SENSOR_MODE=ingest` | Only readings pushed by the bridge; no data → rooms `unknown` |
| `SENSOR_MODE=ingest` + `SENSOR_FALLBACK_TO_SIMULATION=true` | Bridge data when fresh, else simulator (still labelled `simulated`) |
| `SENSOR_MODE=ingest` + `INGEST_SOURCE_LABEL=simulated_board` | Readings from the simulated Velxio room board, labelled `simulated_board` ("Simulated board (Velxio)" badge) |

`INGEST_SOURCE_LABEL` defaults to `hardware`. Set it to `hardware` only when a **physical** board sends the data.

Restart the app after changing `.env`. `/health` shows the active mode.

## 7. Failures and unavailable hardware

- No reading yet, or older than `SENSOR_STALE_AFTER_SECONDS` → `HardwareUnavailableError` → room `unknown`.
  The assistant explicitly says it has no data for those rooms. It never claims "free".
- Bridge should retry POSTs with backoff and log failures; the app keeps serving the last fresh reading.
- Live Lab session lost during demo → switch to fallback mode or play the recorded video, and **say so** on stage.
- Wrong token → `401`; app in wrong mode → `409`. Check `/health` and `.env`.
