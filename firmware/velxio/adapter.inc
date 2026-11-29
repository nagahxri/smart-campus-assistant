static constexpr uint64_t THRESHOLD_MS = 30000;
static constexpr uint64_t MAX_GAP_MS = 1500;
static constexpr uint64_t SAMPLE_MS = 1000;

static gd_state_t detector;
static uint64_t booking = 0;
static uint64_t next_sample_ms = 0;
static bool sampling = false;

static uint64_t clock_ms() {
  return static_cast<uint64_t>(esp_timer_get_time()) / 1000;
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(50);
  gd_init(&detector, THRESHOLD_MS, MAX_GAP_MS);
  Serial.println("READY ghost-demo source=simulated threshold_ms=30000");
  Serial.println("COMMANDS: BOOK <id> | ABSENT | PRESENT | PAUSE | CLEAR");
}

void loop() {
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim();

    if (command.startsWith("BOOK ")) {
      String id = command.substring(5);
      bool valid = id.length() > 0 && id.length() <= 18;
      uint64_t key = 0;
      for (unsigned int i = 0; valid && i < id.length(); ++i) {
        char digit = id[i];
        valid = digit >= '0' && digit <= '9';
        if (valid) {
          key = key * 10 + static_cast<uint64_t>(digit - '0');
        }
      }
      if (!valid || key == 0) {
        Serial.println("ERR expected BOOK <positive booking ID>");
        return;
      }
      booking = key;
      sampling = false;
      gd_init(&detector, THRESHOLD_MS, MAX_GAP_MS);
      Serial.printf("OK booking_key=%llu\n", static_cast<unsigned long long>(booking));
    } else if (command == "ABSENT" && booking != 0) {
      sampling = true;
      next_sample_ms = clock_ms();
      Serial.println("OK simulated ABSENT sampling started");
    } else if (command == "PRESENT") {
      sampling = false;
      gd_event_t ignored{};
      gd_observe(&detector, clock_ms(), booking, GD_PRESENT, &ignored);
      Serial.println("OK PRESENT; absence window interrupted");
    } else if (command == "PAUSE") {
      sampling = false;
      Serial.println("OK paused; no new samples");
    } else if (command == "CLEAR") {
      sampling = false;
      booking = 0;
      gd_tick(&detector, clock_ms(), booking);
      Serial.println("OK booking cleared");
    } else if (command.length() != 0) {
      Serial.println("ERR use BOOK <id> | ABSENT | PRESENT | PAUSE | CLEAR");
    }
  }

  const uint64_t now = clock_ms();
  if (sampling && now >= next_sample_ms) {
    gd_event_t event{};
    if (gd_observe(&detector, now, booking, GD_ABSENT, &event)) {
      Serial.printf(
          "GHOST booking_key=%llu empty_ms=%llu source=simulated\n",
          static_cast<unsigned long long>(event.booking_key),
          static_cast<unsigned long long>(event.empty_ms));
    }
    // Generate one observation now; never backfill missed samples.
    next_sample_ms = now + SAMPLE_MS;
  }
  gd_tick(&detector, now, booking);
  delay(10);
}
