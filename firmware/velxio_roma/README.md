# Room board: PIR + HC-SR04 (Velxio, simulated ESP32 DevKit V1)

**This is a simulated board.** Its readings are stored as `simulated_board` and the UI says
"Simulated board (Velxio)". Never present them as hardware data.

The board decides; the backend only records (rules: [docs/booking.md](../../docs/booking.md)).

| Sensor | Question | Rule on the board | Backend call |
|---|---|---|---|
| PIR motion | Is someone in the room? | Booking running, no motion for 20 min | `POST /api/v1/bookings/{id}/ghost` |
| HC-SR04 | Is something left on the desk? | 1 min after the end, nobody moving, object closer than 50 cm | `POST /api/v1/bookings/{id}/belongings` |

The board also sends presence (`1` = motion in the last 60 s) to `POST /api/v1/sensors/readings`
and polls `GET /api/v1/rooms/{ROOM_ID}/board` every 3 s. No extra libraries are needed.

## Wiring (change the pin constants if yours differ)

In Velxio, pick the **ESP32 DevKit V1** board. On it the label `Dn` is `GPIOn`.

| Part | DevKit V1 pin | Sketch constant |
|---|---|---|
| PIR OUT | D4 | `PIN_PIR = 4` |
| HC-SR04 TRIG | D5 | `PIN_US_TRIG = 5` |
| HC-SR04 ECHO | D19 | `PIN_US_ECHO = 19` |
| PIR / HC-SR04 VCC | VIN (5V) or 3V3 | |
| PIR / HC-SR04 GND | GND | |

Do not use GPIO6 to GPIO11: on the DevKit V1 they are wired to the flash chip.

The HC-SR04 is mounted above the desk, pointing down. An empty desk reads farther than
`ITEM_DISTANCE_CM` (50 cm); a bag or laptop on it reads closer.
On a real board, the 5 V ECHO signal needs a voltage divider before an ESP32 pin.

## Run it (Velxio in Docker, backend on the same Mac)

1. Backend `.env`:
   ```
   SENSOR_MODE=ingest
   SENSOR_FALLBACK_TO_SIMULATION=false
   INGEST_SOURCE_LABEL=simulated_board
   INGEST_TOKEN=<your token>
   ```
2. `uv run python -m app`
3. Paste `velxio_roma.ino` into the Velxio sketch and set `INGEST_TOKEN` to the same value.
   Never commit the sketch with a real token.
4. Start the simulation. Serial monitor:
   - `[wifi] connecting... ok` then `[pir] presence=0 -> HTTP 201`
   - `[ghost] watching booking N` once a booking is running
   - `[ghost] ... ghosted: HTTP 200` or `[sonar] booking N belongings LEFT -> HTTP 200`

## Demo without waiting 20 minutes

Set `GHOST_AFTER_S = 60` in the sketch for the demo and say so. Book STUR02 starting now, keep the
PIR still: after 60 s the booking is released. For belongings, book a short slot, let it end, set
the HC-SR04 distance below 50 cm and keep the PIR still: one minute after the end the room card says
"Left belongings". Move the distance back above 50 cm and the note disappears.

## Not verified

- Compiled only as a syntax check on a laptop, not with the ESP32 core. Velxio is the first real compile.
- How the Velxio PIR and HC-SR04 parts behave (PIR pulse length, distance control) is not verified.
- After a reboot the board starts its 20-minute watch again, so it never releases a booking it
  did not watch for the full time. Motion before the reboot is not known.
