// Smart Campus room board - Seeed XIAO ESP32-S3 (Arduino-ESP32 core 3.x),
// running in the Velxio browser simulator. SIMULATED board, not physical hardware.
//
// The board senses, decides and responds itself:
//   FREE -> BOOKED_WAITING   a booking has started (amber, countdown on the display)
//   BOOKED_WAITING -> IN_USE presence detected or "I'm here" pressed (blue, POST check-in)
//   BOOKED_WAITING -> GHOST_RELEASED  grace period over, nobody seen (amber blink, POST ghost)
//   IN_USE -> FREE           booking ended, or nobody detected for EMPTY_RELEASE_SECONDS
//   GHOST_RELEASED -> FREE / BOOKED_WAITING  slot over / someone booked the room again
// No sensor input or backend unreachable: keep the last known state, never send a
// ghost decision. The backend only stores and serves data (docs/velxio-board.md).
//
// Libraries: WiFi, HTTPClient, WiFiClientSecure (core), ArduinoJson 7.x,
// Adafruit NeoPixel, Adafruit GFX, Adafruit SSD1306.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <ArduinoJson.h>
#include <Adafruit_NeoPixel.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#if __has_include("config.h")
#include "config.h"
#else
#include "config.example.h"
#endif

// ---------------------------------------------------------------------------
// Types (all declared before any function, so Arduino's prototype generator
// never sees a function that uses a type it does not know yet).
// ---------------------------------------------------------------------------

enum RoomState { ST_FREE, ST_BOOKED_WAITING, ST_IN_USE, ST_GHOST_RELEASED };
enum Presence { PRESENCE_UNKNOWN, PRESENCE_NONE, PRESENCE_DETECTED };

struct PresenceReading {
  Presence state;
  float value;  // 0.0 .. 1.0, sent to the backend
};

struct Button {
  uint8_t pin;
  bool stable;          // debounced: true = pressed
  bool lastRaw;
  unsigned long changedAt;
  bool pressedEvent;    // set once per press, cleared when consumed
};

struct BoardData {
  bool valid;               // at least one successful poll
  unsigned long fetchedAt;  // millis() of the last successful poll
  String roomName;
  String bookingState;      // available | taken | ghosted
  bool hasCurrent;
  long curId;
  String curTitle;
  String curBy;
  String curStart;          // "HH:MM" campus time
  String curEnd;
  bool checkedIn;
  long secondsSinceStart;   // -1 = none
  bool hasNext;
  String nextTitle;
  String nextStart;
};

// ---------------------------------------------------------------------------
// Globals
// ---------------------------------------------------------------------------

const unsigned long STALE_DATA_MS = 3UL * POLL_MS + 5000UL;  // older data = don't trust
const unsigned long DEBOUNCE_MS = 30;

Adafruit_NeoPixel pixels(NEOPIXEL_COUNT, PIN_NEOPIXEL, NEO_GRB + NEO_KHZ800);
Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool displayOk = false;

WiFiClientSecure secureClient;
WiFiClient plainClient;

Button checkinButton = {PIN_CHECKIN_BUTTON, false, false, 0, false};
Button presenceButton = {PIN_PRESENCE_BUTTON, false, false, 0, false};
bool simulatedPresenceOn = false;  // toggled by the presence button

BoardData board;
RoomState state = ST_FREE;

long trackedBookingId = -1;      // booking the current state is about
long leftEarlyBookingId = -1;    // IN_USE -> FREE because empty; don't wait for it again
long ghostedBookingId = -1;
unsigned long waitingSince = 0;  // when BOOKED_WAITING started (local observation)
bool unknownPresenceSeen = false;
unsigned long lastPresenceSeen = 0;

bool checkinPending = false;
unsigned long lastCheckinTry = 0;
unsigned long lastGhostTry = 0;

unsigned long lastPoll = 0;
bool backendOk = false;
int lastHttpCode = 0;

Presence lastReportedPresence = PRESENCE_UNKNOWN;
unsigned long lastPresenceReport = 0;
bool ingestRejectedLogged = false;

unsigned long lastWifiAttempt = 0;
unsigned long lastDisplay = 0;

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

const char* stateName(RoomState s) {
  switch (s) {
    case ST_FREE: return "FREE";
    case ST_BOOKED_WAITING: return "BOOKED_WAITING";
    case ST_IN_USE: return "IN_USE";
    case ST_GHOST_RELEASED: return "GHOST_RELEASED";
  }
  return "?";
}

const char* presenceName(Presence p) {
  if (p == PRESENCE_DETECTED) return "yes";
  if (p == PRESENCE_NONE) return "no";
  return "unknown";
}

void setState(RoomState next, const char* why) {
  if (next == state) return;
  Serial.printf("[state] %s -> %s (%s)\n", stateName(state), stateName(next), why);
  state = next;
}

bool dataFresh() {
  return board.valid && (millis() - board.fetchedAt) < STALE_DATA_MS;
}

String shorten(const String& text, unsigned int maxLen) {
  if (text.length() <= maxLen) return text;
  return text.substring(0, maxLen - 1) + ".";
}

void updateButton(Button& b) {
  bool raw = digitalRead(b.pin) == LOW;  // wired to GND, internal pull-up
  unsigned long now = millis();
  if (raw != b.lastRaw) {
    b.lastRaw = raw;
    b.changedAt = now;
  }
  if (now - b.changedAt > DEBOUNCE_MS && raw != b.stable) {
    b.stable = raw;
    if (raw) b.pressedEvent = true;
  }
}

bool takePress(Button& b) {
  bool pressed = b.pressedEvent;
  b.pressedEvent = false;
  return pressed;
}

// ---------------------------------------------------------------------------
// Presence: the ONLY place that knows which sensor is used. Swap in a camera or
// PIR here later; return PRESENCE_UNKNOWN whenever the sensor has no valid data.
// ---------------------------------------------------------------------------

PresenceReading read_presence() {
  PresenceReading r;
#if PRESENCE_INPUT == 1
  int raw = analogRead(PIN_PRESENCE_POT);  // 0 .. 4095
  r.value = raw / 4095.0f;
  r.state = r.value >= PRESENCE_THRESHOLD ? PRESENCE_DETECTED : PRESENCE_NONE;
#else
  if (takePress(presenceButton)) {
    simulatedPresenceOn = !simulatedPresenceOn;
    Serial.printf("[presence] simulated sensor toggled: %s\n", simulatedPresenceOn ? "on" : "off");
  }
  r.value = simulatedPresenceOn ? 1.0f : 0.0f;
  r.state = simulatedPresenceOn ? PRESENCE_DETECTED : PRESENCE_NONE;
#endif
  return r;
}

// ---------------------------------------------------------------------------
// Networking
// ---------------------------------------------------------------------------

void ensureWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  if (lastWifiAttempt != 0 && millis() - lastWifiAttempt < 10000) return;
  lastWifiAttempt = millis();
  Serial.printf("[wifi] connecting to %s\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD, WIFI_CHANNEL);
}

// Returns the HTTP status code, or a negative number on a connection error.
int httpRequest(const char* method, const String& path, const String& body, String& response) {
  response = "";
  if (WiFi.status() != WL_CONNECTED) return -100;
  String url = String(BACKEND_URL) + path;
  HTTPClient http;
  bool started = url.startsWith("https://") ? http.begin(secureClient, url)
                                            : http.begin(plainClient, url);
  if (!started) return -101;
  http.setTimeout(HTTP_TIMEOUT_MS);
  http.addHeader("X-Ingest-Token", INGEST_TOKEN);
  int code;
  if (strcmp(method, "GET") == 0) {
    code = http.GET();
  } else {
    http.addHeader("Content-Type", "application/json");
    code = http.POST(body);
  }
  if (code > 0) response = http.getString();
  http.end();
  lastHttpCode = code;
  return code;
}

void pollBackend() {
  String response;
  int code = httpRequest("GET", String("/api/v1/rooms/") + ROOM_ID + "/board", "", response);
  if (code != 200) {
    if (backendOk) Serial.printf("[net] board poll failed (%d); keeping last state\n", code);
    backendOk = false;
    return;
  }
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, response);
  if (err) {
    Serial.printf("[net] bad JSON from backend: %s\n", err.c_str());
    backendOk = false;
    return;
  }
  board.roomName = (const char*)(doc["room_name"] | ROOM_ID);
  board.bookingState = (const char*)(doc["booking_state"] | "available");
  board.checkedIn = doc["checked_in"] | false;
  board.secondsSinceStart = doc["seconds_since_start"] | -1L;

  JsonVariant cur = doc["current_booking"];
  board.hasCurrent = !cur.isNull();
  board.curId = board.hasCurrent ? (long)(cur["id"] | -1L) : -1L;
  board.curTitle = (const char*)(cur["title"] | "");
  board.curBy = (const char*)(cur["booked_by"] | "");
  board.curStart = (const char*)(cur["start_local"] | "");
  board.curEnd = (const char*)(cur["end_local"] | "");

  JsonVariant nxt = doc["next_booking"];
  board.hasNext = !nxt.isNull();
  board.nextTitle = (const char*)(nxt["title"] | "");
  board.nextStart = (const char*)(nxt["start_local"] | "");

  board.valid = true;
  board.fetchedAt = millis();
  if (!backendOk) Serial.println("[net] backend reachable");
  backendOk = true;
}

void reportPresence(const PresenceReading& p) {
  if (p.state == PRESENCE_UNKNOWN) return;  // never report a reading we don't have
  bool changed = p.state != lastReportedPresence;
  unsigned long since = millis() - lastPresenceReport;
  bool first = lastPresenceReport == 0;
  // A change is sent within ~1 s (also caps retries while offline); otherwise a
  // heartbeat every PRESENCE_REPORT_MS keeps the backend's reading from going stale.
  bool due = first || (changed ? since >= 1000UL : since >= (unsigned long)PRESENCE_REPORT_MS);
  if (!due) return;

  String body = String("{\"room_id\":\"") + ROOM_ID +
                "\",\"sensor_type\":\"presence\",\"value\":" + String(p.value, 2) +
                ",\"device_id\":\"" + DEVICE_ID + "\"}";
  String response;
  lastPresenceReport = millis();
  int code = httpRequest("POST", "/api/v1/sensors/readings", body, response);
  if (code == 201) {
    lastReportedPresence = p.state;
  } else if (code == 409 && !ingestRejectedLogged) {
    Serial.println("[net] backend is not in SENSOR_MODE=ingest; presence not stored");
    ingestRejectedLogged = true;
  } else if (code != 201) {
    Serial.printf("[net] presence POST failed (%d)\n", code);
  }
}

// POST /bookings/{id}/check-in or /ghost. Returns the HTTP code.
int postBookingEvent(long bookingId, const char* event) {
  String response;
  String path = String("/api/v1/bookings/") + String(bookingId) + "/" + event;
  int code = httpRequest("POST", path, "", response);
  Serial.printf("[event] %s booking %ld -> HTTP %d\n", event, bookingId, code);
  return code;
}

// ---------------------------------------------------------------------------
// State machine (runs on the board)
// ---------------------------------------------------------------------------

long graceRemainingMs() {
  if (board.secondsSinceStart < 0) return GHOST_GRACE_SECONDS * 1000L;
  long atPoll = (GHOST_GRACE_SECONDS - board.secondsSinceStart) * 1000L;
  return atPoll - (long)(millis() - board.fetchedAt);
}

void startWaiting(long bookingId, const char* why) {
  trackedBookingId = bookingId;
  waitingSince = millis();
  unknownPresenceSeen = false;
  setState(ST_BOOKED_WAITING, why);
}

void enterInUse(long bookingId, const char* why, bool needsCheckin) {
  trackedBookingId = bookingId;
  lastPresenceSeen = millis();
  checkinPending = needsCheckin;
  lastCheckinTry = 0;
  setState(ST_IN_USE, why);
}

void runFree(bool fresh) {
  if (!fresh) return;  // nothing new to act on: keep the last known state
  if (board.hasCurrent && board.curId != leftEarlyBookingId) {
    if (board.checkedIn) enterInUse(board.curId, "booking already checked in", false);
    else startWaiting(board.curId, "booking started");
  } else if (!board.hasCurrent && board.bookingState == "ghosted") {
    setState(ST_GHOST_RELEASED, "backend reports a released slot");
  }
}

void runWaiting(bool fresh, const PresenceReading& p, bool checkinPressed) {
  if (fresh) {
    if (!board.hasCurrent) {
      if (board.bookingState == "ghosted") setState(ST_GHOST_RELEASED, "released elsewhere");
      else setState(ST_FREE, "booking cancelled or ended");
      return;
    }
    if (board.curId != trackedBookingId) {
      startWaiting(board.curId, "different booking started");
      return;
    }
    if (board.checkedIn) {
      enterInUse(board.curId, "checked in elsewhere", false);
      return;
    }
  }
  if (checkinPressed) {
    enterInUse(trackedBookingId, "check-in button", true);
    return;
  }
  if (p.state == PRESENCE_DETECTED) {
    enterInUse(trackedBookingId, "presence detected", true);
    return;
  }
  if (p.state == PRESENCE_UNKNOWN) unknownPresenceSeen = true;  // no data: never release

  bool graceOver = graceRemainingMs() <= 0;
  bool watchedLongEnough = millis() - waitingSince >= MIN_WATCH_SECONDS * 1000UL;
  bool safeToRelease = graceOver && watchedLongEnough && fresh && backendOk &&
                       !unknownPresenceSeen && p.state == PRESENCE_NONE;
  if (!safeToRelease) return;
  if (lastGhostTry != 0 && millis() - lastGhostTry < RETRY_MS) return;

  lastGhostTry = millis();
  int code = postBookingEvent(trackedBookingId, "ghost");
  if (code == 200) {
    ghostedBookingId = trackedBookingId;
    setState(ST_GHOST_RELEASED, "grace period over, nobody came");
  } else if (code == 409) {
    lastPoll = 0;  // backend disagrees (e.g. checked in elsewhere): re-sync now
  }
  // network error: stay in BOOKED_WAITING and retry after RETRY_MS
}

void runInUse(bool fresh, const PresenceReading& p) {
  if (fresh) {
    if (!board.hasCurrent) {
      setState(ST_FREE, "booking ended");
      return;
    }
    if (board.curId != trackedBookingId) {
      startWaiting(board.curId, "next booking started");
      return;
    }
  }
  // Unknown presence counts as "maybe someone": keep the room in use.
  if (p.state != PRESENCE_NONE) lastPresenceSeen = millis();
  if (millis() - lastPresenceSeen >= EMPTY_RELEASE_SECONDS * 1000UL) {
    leftEarlyBookingId = trackedBookingId;
    setState(ST_FREE, "nobody detected for a while");
    return;
  }
  if (checkinPending && (lastCheckinTry == 0 || millis() - lastCheckinTry >= RETRY_MS)) {
    lastCheckinTry = millis();
    int code = postBookingEvent(trackedBookingId, "check-in");
    if (code == 200 || code == 404 || code == 409) checkinPending = false;  // done or pointless
  }
}

void runReleased(bool fresh) {
  if (!fresh) return;
  if (board.hasCurrent && board.curId != ghostedBookingId) {
    startWaiting(board.curId, "room booked again");
  } else if (!board.hasCurrent && board.bookingState != "ghosted") {
    setState(ST_FREE, "released slot is over");
  }
}

// ---------------------------------------------------------------------------
// Outputs
// ---------------------------------------------------------------------------

void updateLed(const PresenceReading& p) {
  uint32_t color;
  switch (state) {
    case ST_FREE: color = pixels.Color(0, 160, 0); break;              // green
    case ST_BOOKED_WAITING: color = pixels.Color(255, 110, 0); break;  // amber
    case ST_IN_USE:
      // blue while someone is there; red = taken (checked in) but empty right now
      color = p.state == PRESENCE_NONE ? pixels.Color(180, 0, 0) : pixels.Color(0, 0, 200);
      break;
    case ST_GHOST_RELEASED:
      color = (millis() / 500) % 2 ? pixels.Color(255, 110, 0) : pixels.Color(0, 0, 0);
      break;
    default: color = 0;
  }
  pixels.setPixelColor(0, color);
  pixels.show();
}

void updateDisplay(const PresenceReading& p) {
  if (!displayOk || millis() - lastDisplay < 250) return;
  lastDisplay = millis();
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.println(shorten(board.valid ? board.roomName : String(ROOM_ID), 21));

  switch (state) {
    case ST_FREE: display.println("FREE"); break;
    case ST_BOOKED_WAITING: {
      long left = graceRemainingMs() / 1000;
      if (left < 0) left = 0;
      display.printf("WAITING  %ld:%02ld\n", left / 60, left % 60);
      break;
    }
    case ST_IN_USE: display.println(p.state == PRESENCE_NONE ? "TAKEN (empty now)" : "IN USE"); break;
    case ST_GHOST_RELEASED: display.println("RELEASED - no-show"); break;
  }

  if (board.hasCurrent) {
    display.println(shorten(board.curTitle, 21));
    display.println(shorten(board.curStart + "-" + board.curEnd + " " + board.curBy, 21));
  } else {
    display.println("No current booking");
    display.println("");
  }
  if (board.hasNext) display.println(shorten("Next " + board.nextStart + " " + board.nextTitle, 21));
  else display.println("Next: -");
  display.printf("Presence: %s\n", presenceName(p.state));
  display.println(backendOk ? "Backend OK" : "Offline: keep state");
  display.println("SIMULATED board");
  display.display();
}

// ---------------------------------------------------------------------------
// Arduino entry points
// ---------------------------------------------------------------------------

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("[boot] Smart Campus room board (SIMULATED XIAO ESP32-S3, Velxio)");
  Serial.printf("[boot] room=%s grace=%ds poll=%dms\n", ROOM_ID, GHOST_GRACE_SECONDS, POLL_MS);

  pinMode(PIN_CHECKIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_PRESENCE_BUTTON, INPUT_PULLUP);
#if PRESENCE_INPUT == 1
  analogReadResolution(12);
#endif

  pixels.begin();
  pixels.setBrightness(60);
  pixels.clear();
  pixels.show();

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  displayOk = display.begin(SSD1306_SWITCHCAPVCC, OLED_I2C_ADDRESS);
  if (!displayOk) Serial.println("[boot] no SSD1306 display found; serial log only");

  // DEMO ONLY: accept any TLS certificate (the cloudflared quick-tunnel URL changes
  // every run). This disables server authentication - never use it in production.
  secureClient.setInsecure();

  board.valid = false;
  board.hasCurrent = false;
  board.hasNext = false;
  board.secondsSinceStart = -1;
  ensureWifi();
}

void loop() {
  ensureWifi();
  updateButton(checkinButton);
  updateButton(presenceButton);
  bool checkinPressed = takePress(checkinButton);
  PresenceReading p = read_presence();

  if (lastPoll == 0 || millis() - lastPoll >= (unsigned long)POLL_MS) {
    lastPoll = millis();
    pollBackend();
  }
  // Stale or missing backend data: the run* functions keep the last known state.
  bool fresh = dataFresh();

  switch (state) {
    case ST_FREE: runFree(fresh); break;
    case ST_BOOKED_WAITING: runWaiting(fresh, p, checkinPressed); break;
    case ST_IN_USE: runInUse(fresh, p); break;
    case ST_GHOST_RELEASED: runReleased(fresh); break;
  }
  if (checkinPressed && state != ST_IN_USE) {
    Serial.printf("[button] check-in ignored in state %s\n", stateName(state));
  }

  reportPresence(p);
  updateLed(p);
  updateDisplay(p);
  delay(20);
}
