// Room board configuration. Copy this file to config.h (gitignored) and fill in
// BACKEND_URL and INGEST_TOKEN. Never commit config.h: it contains the token.
//
// If your editor/simulator only supports a single sketch file, the sketch falls
// back to this example file automatically (see velxio_room_board.ino); in that
// case edit the values here locally and do NOT commit them.
#pragma once

// --- Wi-Fi (simulated, open network) ------------------------------------------
// The SSID of the simulated Wi-Fi differs between sources ("Velxio-GUEST" vs.
// "PICSimLabWifi" / "Espressif"). Use the one Velxio's own Wi-Fi example uses.
#define WIFI_SSID "Velxio-GUEST"
#define WIFI_PASSWORD ""   // open network
#define WIFI_CHANNEL 0     // 0 = scan all channels

// --- Backend --------------------------------------------------------------------
// Public HTTPS URL from `cloudflared tunnel --url http://localhost:8000`,
// WITHOUT a trailing slash. The board cannot reach localhost.
#define BACKEND_URL "https://example-replace-me.trycloudflare.com"
// Same value as INGEST_TOKEN in the backend's .env. Placeholder only.
#define INGEST_TOKEN "replace-with-your-ingest-token"
// Must exist in the backend's rooms table (e.g. STUR01, STUR02, SEMR01, LECH31, CLAB01).
#define ROOM_ID "STUR02"
#define DEVICE_ID "velxio-xiao-esp32s3"

// --- Timing -----------------------------------------------------------------------
#define POLL_MS 5000                 // GET /rooms/{id}/board this often
#define PRESENCE_REPORT_MS 30000     // re-send presence at least this often (< backend stale time)
#define GHOST_GRACE_SECONDS 60       // demo value; the real rule is 20 min (1200 s)
#define MIN_WATCH_SECONDS 10         // board must observe the room itself this long before releasing
#define EMPTY_RELEASE_SECONDS 60     // IN_USE -> FREE after nobody is detected this long
#define HTTP_TIMEOUT_MS 5000
#define RETRY_MS 5000                // retry a failed check-in / ghost POST after this

// --- Presence input ------------------------------------------------------------------
// 0 = second push button toggles "presence (simulated sensor)"
// 1 = potentiometer: value >= PRESENCE_THRESHOLD counts as someone there
// PIR and camera are not verified in Velxio; read_presence() is the only place to change.
#define PRESENCE_INPUT 0
#define PRESENCE_THRESHOLD 0.5f      // same as the backend's PRESENCE_THRESHOLD

// --- Pins (Seeed XIAO ESP32-S3; GPIO numbers, XIAO label in the comment) -----------
#define PIN_CHECKIN_BUTTON 2   // D1  "I'm here" button to GND (internal pull-up)
#define PIN_PRESENCE_BUTTON 3  // D2  "presence (simulated sensor)" button to GND
#define PIN_PRESENCE_POT 1     // D0/A0 potentiometer wiper (only if PRESENCE_INPUT 1)
#define PIN_NEOPIXEL 4         // D3  NeoPixel DIN
#define PIN_I2C_SDA 5          // D4  SSD1306 SDA
#define PIN_I2C_SCL 6          // D5  SSD1306 SCL
#define NEOPIXEL_COUNT 1
#define OLED_I2C_ADDRESS 0x3C
