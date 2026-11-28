# Room board firmware (SIMULATED XIAO ESP32-S3 Sense in Velxio)

Arduino sketch for a **Seeed XIAO ESP32-S3 Sense** (Arduino-ESP32 core **3.x**) that runs in the
[Velxio](https://velxio.dev) browser simulator. It is a **simulated board**: its readings are
stored as `source: "simulated_board"` and the UI says "Simulated board (Velxio)".

The room logic runs **on the board**: it reads presence, decides whether the booked person came,
and shows the result (NeoPixel, ILI9341 monitor, serial log). The backend only stores and serves data.

**Live updates:** a FreeRTOS task (`networkTask`) long-polls
`GET /api/v1/rooms/{id}/board?wait=LONGPOLL_WAIT_S&version=<v>`; the backend answers as soon as the room's
status changes, and `loop()` copies the new data (under a mutex) to the state machine and the monitor.
`LONGPOLL_WAIT_S 0` falls back to plain polling every `POLL_MS`.
Full demo steps, wiring and troubleshooting: [docs/velxio-board.md](../../docs/velxio-board.md).

> **Not compiled or run by the author.** No Arduino toolchain or Velxio was available while
> writing it. It was only syntax-checked against stub headers. The firmware teammate must build it in Velxio.

## Files

| File | Committed? | Purpose |
|---|---|---|
| `velxio_room_board.ino` | yes | the sketch (state machine, networking, display) |
| `config.example.h` | yes | all settings with placeholders |
| `config.h` | **no** (gitignored) | your copy with the real tunnel URL and `INGEST_TOKEN` |

If `config.h` is missing, the sketch falls back to `config.example.h` (`__has_include`), so a
single-file editor still compiles. Never commit real values in either file.

## Libraries

| Library | Notes |
|---|---|
| `WiFi`, `WiFiClient`, `WiFiClientSecure`, `HTTPClient`, `SPI` | part of the Arduino-ESP32 core (FreeRTOS too) |
| **ArduinoJson 7.x** (Benoit Blanchon) | uses the v7 `JsonDocument` API; v6 will NOT compile |
| **Adafruit NeoPixel** | 1 pixel |
| **Adafruit GFX Library** + **Adafruit ILI9341** | 320×240 SPI TFT monitor (landscape) |

Board: XIAO ESP32-S3 **Sense** (Arduino board `XIAO_ESP32S3`). GPIO21 (microSD chip select on the Sense's
SPI bus) is held HIGH so the SD card never talks over the TFT. Camera, microSD and microphone are not used.

No `ledcSetup` / `ledcAttachPin` (removed in core 3.x). No PIR or camera (not verified in Velxio):
presence comes from a button or a potentiometer behind `read_presence()`.

## State machine

| State | NeoPixel | Enter when |
|---|---|---|
| `FREE` | green | no current booking; booking ended; nobody detected for `EMPTY_RELEASE_SECONDS` |
| `BOOKED_WAITING` | amber | a booking has started and nobody checked in. Countdown on the monitor |
| `IN_USE` | blue (red = checked in, but empty right now) | presence detected or "I'm here" pressed → `POST /check-in` |
| `GHOST_RELEASED` | amber blinking | grace period over, nobody seen → `POST /ghost` |

Safety rules in the code: the board only sends `ghost` if the backend is reachable and its data
is fresh, presence was readable the whole time (`PRESENCE_UNKNOWN` blocks it), the board has
observed the room for at least `MIN_WATCH_SECONDS` itself, and the grace period
(`GHOST_GRACE_SECONDS`, counted from the booking start via `seconds_since_start`) is over.
Backend unreachable → the board keeps its last state and retries.

## TLS: demo only

The quick-tunnel URL changes every run, so the sketch calls `WiFiClientSecure::setInsecure()`:
traffic is encrypted, but the server certificate is **not verified**. That's acceptable for a
hackathon demo with a throwaway token. Never ship it like this. An `http://` `BACKEND_URL` uses a
plain `WiFiClient`.
