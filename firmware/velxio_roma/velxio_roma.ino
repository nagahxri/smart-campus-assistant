// Smart Campus room board - ESP32 DevKit V1 in the Velxio simulator.
//
// SIMULATED board: its readings are labelled "simulated_board" by the backend
// (set INGEST_SOURCE_LABEL=simulated_board in .env). Never present them as hardware.
//
// The board makes the decisions, the backend only stores and shows them:
//   * PIR motion sensor  -> is someone in the room?
//       Booking running and NO motion for GHOST_AFTER_S (20 min) since the start
//       -> POST /api/v1/bookings/{id}/ghost   (room is released as "ghosted")
//   * HC-SR04 distance   -> is something left on the desk?
//       BELONGINGS_AFTER_S (1 min) after the booking ended, nobody moving, and an
//       object closer than ITEM_DISTANCE_CM -> POST /api/v1/bookings/{id}/belongings
//       {"left":true}  (room shows "Left belongings"). Object gone -> {"left":false}.
//   * No reading (no echo / backend unreachable) -> decide nothing. Never guess.
//
// The board polls GET /api/v1/rooms/{ROOM_ID}/board every POLL_MS. The server
// sends durations (seconds since start/end), so the board needs no clock.
// No extra libraries: WiFi.h and HTTPClient.h ship with the ESP32 core.

#include <WiFi.h>
#include <HTTPClient.h>

// ---------------- CONFIG: edit in Velxio, never commit a real token ----------
const char* WIFI_SSID     = "Velxio-GUEST";
const char* WIFI_PASSWORD = "";
const char* BACKEND_URL   = "http://host.docker.internal:8000";  // no trailing slash
const char* INGEST_TOKEN  = "CHANGE_ME";  // same value as INGEST_TOKEN in the backend .env
const char* ROOM_ID       = "STUR02";
const char* DEVICE_ID     = "velxio-roma-1";

// DevKit V1: label Dn = GPIOn. Never use GPIO6-11 (wired to the flash chip).
const int PIN_PIR      = 4;   // PIR OUT      -> D4  (HIGH = motion)
const int PIN_US_TRIG  = 5;   // HC-SR04 TRIG -> D5
const int PIN_US_ECHO  = 19;  // HC-SR04 ECHO -> D19

const long GHOST_AFTER_S          = 20L * 60;  // no motion this long after start -> ghost
const long BELONGINGS_AFTER_S     = 60;        // check the desk this long after the end
const float ITEM_DISTANCE_CM      = 50.0;      // closer than this = something on the desk
const unsigned long MOTION_HOLD_MS  = 60000;   // "someone here" for this long after motion
const unsigned long POLL_MS         = 3000;    // how often to ask the backend
const unsigned long HEARTBEAT_MS    = 20000;   // resend presence (backend: stale after 120 s)
const unsigned long HTTP_TIMEOUT_MS = 4000;
// ------------------------------------------------------------------------------

struct BoardFacts {
  long currentId = -1;          // -1 = no running booking
  long secondsSinceStart = 0;
  long previousId = -1;         // -1 = no ended booking
  long secondsSincePreviousEnd = 0;
  bool previousBelongingsLeft = false;
};

volatile unsigned long lastMotionMs = 0;
volatile bool motionEver = false;

long watchedBookingId = -1;     // booking we are watching for a ghost
unsigned long watchStartMs = 0;
bool motionDuringBooking = false;
bool ghostDone = false;

int lastPresenceSent = -1;
unsigned long lastPresenceMs = 0;
unsigned long lastPollMs = 0;

void IRAM_ATTR onMotion() {
  lastMotionMs = millis();
  motionEver = true;
}

// Someone moved in the last MOTION_HOLD_MS, or the PIR output is high right now.
bool someoneHere() {
  if (digitalRead(PIN_PIR) == HIGH) return true;
  return motionEver && (millis() - lastMotionMs) < MOTION_HOLD_MS;
}

// ---------------- HTTP --------------------------------------------------------

int httpCall(const char* method, const String& path, const String& body, String* response) {
  if (WiFi.status() != WL_CONNECTED) return -100;
  HTTPClient http;
  http.setConnectTimeout(HTTP_TIMEOUT_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);
  http.begin(String(BACKEND_URL) + path);
  http.addHeader("X-Ingest-Token", INGEST_TOKEN);
  int status;
  if (strcmp(method, "GET") == 0) {
    status = http.GET();
  } else {
    http.addHeader("Content-Type", "application/json");
    status = http.POST(body);
  }
  if (response != nullptr && status > 0) *response = http.getString();
  http.end();
  return status;
}

// Reads one top-level value from flat JSON, e.g. "current_booking_id":12 -> "12".
bool jsonRaw(const String& json, const char* key, String& out) {
  String needle = String("\"") + key + "\":";
  int at = json.indexOf(needle);
  if (at < 0) return false;
  at += needle.length();
  while (at < (int)json.length() && json[at] == ' ') at++;
  int end = at;
  while (end < (int)json.length() && json[end] != ',' && json[end] != '}') end++;
  out = json.substring(at, end);
  out.trim();
  return true;
}

long jsonLong(const String& json, const char* key, long ifNull) {
  String raw;
  if (!jsonRaw(json, key, raw) || raw == "null") return ifNull;
  return raw.toInt();
}

bool jsonBool(const String& json, const char* key) {
  String raw;
  return jsonRaw(json, key, raw) && raw == "true";
}

bool fetchBoard(BoardFacts& facts) {
  String body;
  int status = httpCall("GET", String("/api/v1/rooms/") + ROOM_ID + "/board", "", &body);
  if (status != 200) {
    Serial.printf("[net] board view failed: HTTP %d\n", status);
    return false;
  }
  facts.currentId = jsonLong(body, "current_booking_id", -1);
  facts.secondsSinceStart = jsonLong(body, "seconds_since_start", 0);
  facts.previousId = jsonLong(body, "previous_booking_id", -1);
  facts.secondsSincePreviousEnd = jsonLong(body, "seconds_since_previous_end", 0);
  facts.previousBelongingsLeft = jsonBool(body, "previous_belongings_left");
  return true;
}

void sendPresence(int value) {
  char body[200];
  snprintf(body, sizeof(body),
           "{\"room_id\":\"%s\",\"sensor_type\":\"presence\",\"value\":%d.0,"
           "\"device_id\":\"%s\"}",
           ROOM_ID, value, DEVICE_ID);
  int status = httpCall("POST", "/api/v1/sensors/readings", body, nullptr);
  Serial.printf("[pir] presence=%d -> HTTP %d\n", value, status);
  if (status == 201) {
    lastPresenceSent = value;
    lastPresenceMs = millis();
  }
}

// ---------------- HC-SR04 -----------------------------------------------------

float readDistanceCm() {
  digitalWrite(PIN_US_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_US_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_US_TRIG, LOW);
  unsigned long echoUs = pulseIn(PIN_US_ECHO, HIGH, 30000);  // 30 ms = ~5 m
  if (echoUs == 0) return -1;  // no echo: no data
  return echoUs / 58.0;
}

// 1 = object on the desk, 0 = desk empty, -1 = no usable reading (decide nothing).
int itemOnDesk() {
  float values[3];
  int valid = 0;
  for (int i = 0; i < 3; i++) {
    float cm = readDistanceCm();
    if (cm > 0) values[valid++] = cm;
    delay(60);
  }
  if (valid < 2) {
    Serial.println("[sonar] no echo - belongings unknown");
    return -1;
  }
  if (valid == 3) {  // median of three
    if (values[0] > values[1]) { float t = values[0]; values[0] = values[1]; values[1] = t; }
    if (values[1] > values[2]) { float t = values[1]; values[1] = values[2]; values[2] = t; }
    if (values[0] > values[1]) { float t = values[0]; values[0] = values[1]; values[1] = t; }
  }
  float cm = values[valid == 3 ? 1 : 0];
  return cm < ITEM_DISTANCE_CM ? 1 : 0;
}

// ---------------- Rules (run only after a successful board poll) --------------

void checkGhost(const BoardFacts& facts) {
  if (facts.currentId < 0) {
    watchedBookingId = -1;
    return;
  }
  if (facts.currentId != watchedBookingId) {
    watchedBookingId = facts.currentId;
    watchStartMs = millis();
    motionDuringBooking = someoneHere();
    ghostDone = false;
    Serial.printf("[ghost] watching booking %ld (started %ld s ago)\n",
                  facts.currentId, facts.secondsSinceStart);
  }
  if (someoneHere()) motionDuringBooking = true;
  if (motionDuringBooking || ghostDone) return;

  // Only count time the board actually watched: after a reboot it waits again.
  long watchedS = (long)((millis() - watchStartMs) / 1000);
  long observedS = min(facts.secondsSinceStart, watchedS);
  if (observedS < GHOST_AFTER_S) return;

  int status = httpCall("POST", String("/api/v1/bookings/") + facts.currentId + "/ghost", "", nullptr);
  Serial.printf("[ghost] no motion for %ld s -> booking %ld ghosted: HTTP %d\n",
                observedS, facts.currentId, status);
  if (status == 200 || status == 409) ghostDone = true;  // 409: server says not running
}

void checkBelongings(const BoardFacts& facts) {
  if (facts.currentId >= 0 || facts.previousId < 0) return;  // next booking running / none
  if (facts.secondsSincePreviousEnd < BELONGINGS_AFTER_S) return;

  int item = itemOnDesk();
  if (item < 0) return;
  bool report;
  if (item == 1 && !facts.previousBelongingsLeft) {
    if (someoneHere()) return;  // person still packing up: wait until they leave
    report = true;
  } else if (item == 0 && facts.previousBelongingsLeft) {
    report = false;
  } else {
    return;  // backend already knows
  }
  String body = report ? "{\"left\":true}" : "{\"left\":false}";
  int status = httpCall("POST", String("/api/v1/bookings/") + facts.previousId + "/belongings",
                        body, nullptr);
  Serial.printf("[sonar] booking %ld belongings %s -> HTTP %d\n",
                facts.previousId, report ? "LEFT" : "cleared", status);
}

// ---------------- Arduino -----------------------------------------------------

void connectWifi() {
  Serial.print("[wifi] connecting");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print(".");
  }
  Serial.print(" ok, IP ");
  Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_US_TRIG, OUTPUT);
  pinMode(PIN_US_ECHO, INPUT);
  digitalWrite(PIN_US_TRIG, LOW);
  attachInterrupt(digitalPinToInterrupt(PIN_PIR), onMotion, RISING);
  Serial.println("Smart Campus room board (SIMULATED, Velxio)");
  connectWifi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWifi();
    return;
  }

  int presence = someoneHere() ? 1 : 0;
  if (presence != lastPresenceSent || millis() - lastPresenceMs > HEARTBEAT_MS) {
    sendPresence(presence);
  }

  if (millis() - lastPollMs >= POLL_MS) {
    lastPollMs = millis();
    BoardFacts facts;
    if (fetchBoard(facts)) {
      checkGhost(facts);
      checkBelongings(facts);
    }
  }
  delay(100);
}
