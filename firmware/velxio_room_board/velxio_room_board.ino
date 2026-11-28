// Smart Campus room board - Seeed XIAO ESP32-S3 Sense (Arduino-ESP32 core 3.x),
// running in the Velxio browser simulator. SIMULATED board, not physical hardware.
//
// The board senses, decides and responds itself:
//   FREE -> BOOKED_WAITING   a booking has started (amber, countdown on the monitor)
//   BOOKED_WAITING -> IN_USE presence detected or "I'm here" pressed (blue, POST check-in)
//   BOOKED_WAITING -> GHOST_RELEASED  grace period over, nobody seen (amber blink, POST ghost)
//   IN_USE -> FREE           booking ended, or nobody detected for EMPTY_RELEASE_SECONDS
//   GHOST_RELEASED -> FREE / BOOKED_WAITING  slot over / someone booked the room again
// No sensor input or backend unreachable: keep the last known state, never send a
// ghost decision. The backend only stores and serves data (docs/velxio-board.md).
//
// Live updates: a separate FreeRTOS task long-polls
//   GET /api/v1/rooms/{id}/board?wait=LONGPOLL_WAIT_S&version=<last version>
// and the backend answers the moment the room's status changes. loop() keeps
// reading buttons, running the state machine and drawing the ILI9341 monitor.
//
// Libraries: WiFi, HTTPClient, WiFiClientSecure, SPI (core), ArduinoJson 7.x,
// Adafruit NeoPixel, Adafruit GFX, Adafruit ILI9341.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <SPI.h>
#include <ArduinoJson.h>
#include <Adafruit_NeoPixel.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>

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
  bool valid;               // at least one successful response
  unsigned long fetchedAt;  // millis() of the last successful response
  String version;           // backend's view version (changes on every status change)
  String roomName;
  String bookingState;      // available | taken | ghosted
  String statusText;        // backend room status, e.g. "Booked, nobody here yet"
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

// No response for this long = don't trust the data (long-poll answers at least
// every LONGPOLL_WAIT_S seconds, plain polling every POLL_MS).
const unsigned long STALE_DATA_MS =
    LONGPOLL_WAIT_S > 0 ? (LONGPOLL_WAIT_S + 20) * 1000UL : 3UL * POLL_MS + 5000UL;
const unsigned long DEBOUNCE_MS = 30;
const uint16_t LONGPOLL_TIMEOUT_MS = (LONGPOLL_WAIT_S + 10) * 1000;

Adafruit_NeoPixel pixels(NEOPIXEL_COUNT, PIN_NEOPIXEL, NEO_GRB + NEO_KHZ800);
Adafruit_ILI9341 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);

// One TLS client per task: loop() POSTs while the network task holds the long-poll.
WiFiClientSecure loopSecure;
WiFiClient loopPlain;

Button checkinButton = {PIN_CHECKIN_BUTTON, false, false, 0, false};
Button presenceButton = {PIN_PRESENCE_BUTTON, false, false, 0, false};
bool simulatedPresenceOn = false;  // toggled by the presence button

// Written by the network task under boardMutex; loop() copies it into `board`.
SemaphoreHandle_t boardMutex;
BoardData sharedBoard;
volatile uint32_t sharedUpdates = 0;
volatile bool backendOk = false;

BoardData board;  // loop()'s copy
uint32_t seenUpdates = 0;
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

Presence lastReportedPresence = PRESENCE_UNKNOWN;
unsigned long lastPresenceReport = 0;
bool ingestRejectedLogged = false;

unsigned long lastWifiAttempt = 0;

// Monitor: each region is redrawn only when its text changes (no flicker).
String drawnBanner = "";
String drawnBody = "";
String drawnFooter = "";
unsigned long lastFooterCheck = 0;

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
// Presence: the ONLY place that knows which sensor is used. The Sense's onboard
// camera is the intended replacement later (not verified in Velxio, so not used yet);
// return PRESENCE_UNKNOWN whenever the sensor has no valid data.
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
int httpRequest(WiFiClientSecure& secure, WiFiClient& plain, const char* method,
                const String& path, const String& body, String& response, uint16_t timeoutMs) {
  response = "";
  if (WiFi.status() != WL_CONNECTED) return -100;
  String url = String(BACKEND_URL) + path;
  HTTPClient http;
  bool started = url.startsWith("https://") ? http.begin(secure, url) : http.begin(plain, url);
  if (!started) return -101;
  http.setTimeout(timeoutMs);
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
  return code;
}

bool parseBoard(const String& json, BoardData& out) {
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, json);
  if (err) {
    Serial.printf("[net] bad JSON from backend: %s\n", err.c_str());
    return false;
  }
  out.version = (const char*)(doc["version"] | "");
  out.roomName = (const char*)(doc["room_name"] | ROOM_ID);
  out.bookingState = (const char*)(doc["booking_state"] | "available");
  out.statusText = (const char*)(doc["status_text"] | "");
  out.checkedIn = doc["checked_in"] | false;
  out.secondsSinceStart = doc["seconds_since_start"] | -1L;

  JsonVariant cur = doc["current_booking"];
  out.hasCurrent = !cur.isNull();
  out.curId = out.hasCurrent ? (long)(cur["id"] | -1L) : -1L;
  out.curTitle = (const char*)(cur["title"] | "");
  out.curBy = (const char*)(cur["booked_by"] | "");
  out.curStart = (const char*)(cur["start_local"] | "");
  out.curEnd = (const char*)(cur["end_local"] | "");

  JsonVariant nxt = doc["next_booking"];
  out.hasNext = !nxt.isNull();
  out.nextTitle = (const char*)(nxt["title"] | "");
  out.nextStart = (const char*)(nxt["start_local"] | "");

  out.valid = true;
  out.fetchedAt = millis();
  return true;
}

// FreeRTOS task: keeps one long-poll open; the backend answers when the room changes.
void networkTask(void* unused) {
  (void)unused;
  WiFiClientSecure secure;
  secure.setInsecure();  // DEMO ONLY, see setup()
  WiFiClient plain;
  String version = "";
  const String basePath = String("/api/v1/rooms/") + ROOM_ID + "/board";

  for (;;) {
    if (WiFi.status() != WL_CONNECTED) {
      vTaskDelay(pdMS_TO_TICKS(500));
      continue;
    }
    String path = basePath;
    if (LONGPOLL_WAIT_S > 0 && version.length() > 0) {
      path += String("?wait=") + LONGPOLL_WAIT_S + "&version=" + version;
    }
    String response;
    int code = httpRequest(secure, plain, "GET", path, "", response,
                           LONGPOLL_WAIT_S > 0 ? LONGPOLL_TIMEOUT_MS : HTTP_TIMEOUT_MS);
    BoardData fresh;
    if (code == 200 && parseBoard(response, fresh)) {
      if (fresh.version != version) {
        Serial.printf("[live] room status update v%s: %s\n", fresh.version.c_str(),
                      fresh.statusText.c_str());
      }
      version = fresh.version;
      xSemaphoreTake(boardMutex, portMAX_DELAY);
      sharedBoard = fresh;
      sharedUpdates++;
      xSemaphoreGive(boardMutex);
      if (!backendOk) Serial.println("[net] backend reachable, live link open");
      backendOk = true;
      if (LONGPOLL_WAIT_S == 0) vTaskDelay(pdMS_TO_TICKS(POLL_MS));
    } else {
      if (backendOk) Serial.printf("[net] board request failed (%d); keeping last state\n", code);
      backendOk = false;
      version = "";  // ask for the full view again once the backend is back
      vTaskDelay(pdMS_TO_TICKS(RETRY_MS));
    }
  }
}

// Copy the network task's latest data into loop()'s `board` (only when it changed).
void takeBoardUpdate() {
  if (sharedUpdates == seenUpdates) return;
  xSemaphoreTake(boardMutex, portMAX_DELAY);
  board = sharedBoard;
  seenUpdates = sharedUpdates;
  xSemaphoreGive(boardMutex);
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
  int code = httpRequest(loopSecure, loopPlain, "POST", "/api/v1/sensors/readings", body,
                         response, HTTP_TIMEOUT_MS);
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
  int code = httpRequest(loopSecure, loopPlain, "POST", path, "", response, HTTP_TIMEOUT_MS);
  Serial.printf("[event] %s booking %ld -> HTTP %d\n", event, bookingId, code);
  return code;
}

// ---------------------------------------------------------------------------
// State machine (runs on the board)
// ---------------------------------------------------------------------------

long graceRemainingMs() {
  if (board.secondsSinceStart < 0) return GHOST_GRACE_SECONDS * 1000L;
  long atResponse = (GHOST_GRACE_SECONDS - board.secondsSinceStart) * 1000L;
  return atResponse - (long)(millis() - board.fetchedAt);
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
  }
  // 409: the backend disagrees (e.g. checked in elsewhere); the live update re-syncs us.
  // Network error: stay in BOOKED_WAITING and retry after RETRY_MS.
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
// Outputs: NeoPixel + ILI9341 monitor (320x240, landscape)
// ---------------------------------------------------------------------------

uint16_t bannerColor(const PresenceReading& p) {
  switch (state) {
    case ST_FREE: return ILI9341_DARKGREEN;
    case ST_BOOKED_WAITING: return tft.color565(230, 120, 0);  // amber
    case ST_IN_USE: return p.state == PRESENCE_NONE ? ILI9341_RED : ILI9341_BLUE;
    case ST_GHOST_RELEASED: return tft.color565(230, 120, 0);
  }
  return ILI9341_BLACK;
}

String bannerText(const PresenceReading& p) {
  switch (state) {
    case ST_FREE: return "FREE";
    case ST_BOOKED_WAITING: {
      long left = graceRemainingMs() / 1000;
      if (left < 0) left = 0;
      char buf[24];
      snprintf(buf, sizeof(buf), "WAITING %ld:%02ld", left / 60, left % 60);
      return String(buf);
    }
    case ST_IN_USE: return p.state == PRESENCE_NONE ? "TAKEN (empty)" : "IN USE";
    case ST_GHOST_RELEASED: return "RELEASED";
  }
  return "";
}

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

void drawBanner(const PresenceReading& p) {
  String text = bannerText(p);
  uint16_t color = bannerColor(p);
  String key = text + "|" + String(color);
  if (key == drawnBanner) return;
  drawnBanner = key;
  tft.fillRect(0, 0, 320, 56, color);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(4);
  tft.setCursor(10, 14);
  tft.print(text);
}

void drawBody() {
  String room = shorten(board.valid ? board.roomName : String(ROOM_ID), 26);
  String status = board.valid ? shorten(board.statusText, 26) : String("waiting for backend...");
  String now = board.hasCurrent ? shorten(board.curTitle, 26) : String("No current booking");
  String when = board.hasCurrent ? shorten(board.curStart + "-" + board.curEnd + "  " + board.curBy, 26)
                                 : String("");
  String next = board.hasNext ? shorten("Next " + board.nextStart + " " + board.nextTitle, 26)
                              : String("Next: -");
  String key = room + "|" + status + "|" + now + "|" + when + "|" + next;
  if (key == drawnBody) return;
  drawnBody = key;

  tft.fillRect(0, 56, 320, 148, ILI9341_BLACK);
  tft.setTextSize(2);
  tft.setTextColor(ILI9341_WHITE);
  tft.setCursor(6, 64);
  tft.print(room);

  tft.setTextSize(1);
  tft.setTextColor(ILI9341_LIGHTGREY);
  tft.setCursor(6, 90);
  tft.print("ROOM STATUS (live from backend)");
  tft.setTextSize(2);
  tft.setTextColor(ILI9341_YELLOW);
  tft.setCursor(6, 102);
  tft.print(status);

  tft.setTextColor(ILI9341_WHITE);
  tft.setCursor(6, 130);
  tft.print(now);
  tft.setCursor(6, 152);
  tft.print(when);
  tft.setTextColor(ILI9341_LIGHTGREY);
  tft.setCursor(6, 178);
  tft.print(next);
}

void drawFooter(const PresenceReading& p) {
  if (millis() - lastFooterCheck < 500) return;
  lastFooterCheck = millis();
  unsigned long age = board.valid ? (millis() - board.fetchedAt) / 1000 : 0;
  String line1 = String("Presence: ") + presenceName(p.state) + "   Checked in: " +
                 (board.checkedIn ? "yes" : "no");
  String line2 = backendOk ? String("Live link OK  v") + board.version + "  (" + age + "s)"
                           : String("Backend offline: keeping last state");
  String key = line1 + "|" + line2;
  if (key == drawnFooter) return;
  drawnFooter = key;

  tft.fillRect(0, 204, 320, 36, ILI9341_BLACK);
  tft.setTextSize(1);
  tft.setTextColor(ILI9341_WHITE);
  tft.setCursor(6, 206);
  tft.print(line1);
  tft.setTextColor(backendOk ? ILI9341_GREEN : ILI9341_RED);
  tft.setCursor(6, 218);
  tft.print(line2);
  tft.setTextColor(ILI9341_ORANGE);
  tft.setCursor(6, 230);
  tft.print("SIMULATED board (Velxio) - not hardware");
}

// ---------------------------------------------------------------------------
// Arduino entry points
// ---------------------------------------------------------------------------

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("[boot] Smart Campus room board (SIMULATED XIAO ESP32-S3 Sense, Velxio)");
  Serial.printf("[boot] room=%s grace=%ds long-poll=%ds\n", ROOM_ID, GHOST_GRACE_SECONDS,
                LONGPOLL_WAIT_S);

  pinMode(PIN_CHECKIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_PRESENCE_BUTTON, INPUT_PULLUP);
#if PRESENCE_INPUT == 1
  analogReadResolution(12);
#endif

  pixels.begin();
  pixels.setBrightness(60);
  pixels.clear();
  pixels.show();

  // Sense: keep the microSD card (same SPI bus) deselected so only the TFT talks.
  pinMode(PIN_SD_CS, OUTPUT);
  digitalWrite(PIN_SD_CS, HIGH);
  SPI.begin(PIN_TFT_SCK, PIN_TFT_MISO, PIN_TFT_MOSI, PIN_TFT_CS);
  tft.begin();
  tft.setRotation(1);  // landscape 320x240
  tft.fillScreen(ILI9341_BLACK);

  // DEMO ONLY: accept any TLS certificate (the cloudflared quick-tunnel URL changes
  // every run). This disables server authentication - never use it in production.
  loopSecure.setInsecure();

  board.valid = false;
  board.hasCurrent = false;
  board.hasNext = false;
  board.secondsSinceStart = -1;
  sharedBoard = board;

  boardMutex = xSemaphoreCreateMutex();
  ensureWifi();
  // 16 KB stack: TLS + JSON parsing need more than the default.
  xTaskCreatePinnedToCore(networkTask, "boardLink", 16384, NULL, 1, NULL, 0);
}

void loop() {
  ensureWifi();
  updateButton(checkinButton);
  updateButton(presenceButton);
  bool checkinPressed = takePress(checkinButton);
  PresenceReading p = read_presence();

  takeBoardUpdate();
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
  drawBanner(p);
  drawBody();
  drawFooter(p);
  delay(20);
}
