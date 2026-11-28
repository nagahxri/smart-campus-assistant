// Minimal frontend: plain JS, no build step. Talks only to /api/v1 (see docs/api-contracts.md).

const LABELS = {
  free: "Free",
  occupied: "Occupied",
  ghost_booking: "Ghost booking",
  unknown: "Unknown",
};

function el(tag, attrs = {}, text = "") {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
  if (text) node.textContent = text; // textContent, never innerHTML -> no XSS
  return node;
}

function formatTime(iso) {
  return new Date(iso).toLocaleTimeString("de-AT", {
    hour: "2-digit", minute: "2-digit", timeZone: window.APP_TIMEZONE,
  });
}

function renderRoom(status) {
  const card = el("div", { class: "room" });
  card.append(el("h3", {}, status.room.name));
  card.append(el("span", { class: `badge status-${status.occupancy}` }, LABELS[status.occupancy]));
  card.append(el("p", {}, status.reason));
  if (status.current_booking) {
    const b = status.current_booking;
    card.append(el("p", {}, `Booked: ${b.title} (${formatTime(b.start)}–${formatTime(b.end)})`));
  }
  const source = status.data_source ? `Sensor source: ${status.data_source}` : "Sensor source: none";
  card.append(el("p", { class: "source" }, source));
  card.append(el("p", { class: "book-hint" }, "Book this room →"));

  // The whole card opens the booking dialog (mouse, Enter or Space).
  card.classList.add("bookable");
  card.setAttribute("role", "button");
  card.setAttribute("tabindex", "0");
  card.setAttribute("aria-label", `Book ${status.room.name}`);
  card.addEventListener("click", () => openBooking(status.room));
  card.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openBooking(status.room);
    }
  });
  return card;
}

async function loadRooms() {
  const container = document.getElementById("rooms");
  try {
    const res = await fetch("/api/v1/rooms");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const rooms = await res.json();
    container.replaceChildren(...rooms.map(renderRoom));
  } catch (err) {
    container.replaceChildren(el("p", { class: "muted" }, `Could not load rooms: ${err.message}`));
  }
}

async function ask(event) {
  event.preventDefault();
  const box = document.getElementById("answer");
  const question = document.getElementById("question").value.trim();
  if (!question) return;
  box.hidden = false;
  box.textContent = "Thinking…";
  try {
    const res = await fetch("/api/v1/assistant/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    box.replaceChildren(el("p", {}, data.answer));
    const sources = data.data_sources.length ? data.data_sources.join(", ") : "none";
    box.append(el("p", { class: "source" }, `Answered by: ${data.assistant} · data: ${sources}`));
  } catch (err) {
    box.textContent = `Sorry, something went wrong: ${err.message}`;
  }
  loadRooms();
}

// --- Booking dialog -----------------------------------------------------------
// The user picks a date and times in the campus timezone (APP_TIMEZONE, e.g.
// Europe/Vienna), whatever timezone their laptop is in. We convert to UTC before
// sending, because the API stores and compares UTC (docs/booking.md).

const NAME_STORAGE_KEY = "campus.bookedBy";
let bookingRoom = null; // the Room currently shown in the dialog

function zonedParts(date, timeZone) {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone, hourCycle: "h23",
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  }).formatToParts(date);
  const get = (type) => Number(parts.find((p) => p.type === type).value);
  return {
    year: get("year"), month: get("month"), day: get("day"),
    hour: get("hour"), minute: get("minute"), second: get("second"),
  };
}

// How far `timeZone` is ahead of UTC at a given moment, in milliseconds.
function tzOffsetMs(utcMs, timeZone) {
  const p = zonedParts(new Date(utcMs), timeZone);
  const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
  return asUtc - Math.floor(utcMs / 1000) * 1000;
}

// "2026-11-28" + "14:30" in `timeZone` -> Date (an exact moment). Handles DST.
function zonedToDate(dateStr, timeStr, timeZone) {
  const [y, m, d] = dateStr.split("-").map(Number);
  const [h, min] = timeStr.split(":").map(Number);
  const wall = Date.UTC(y, m - 1, d, h, min);
  let utc = wall - tzOffsetMs(wall, timeZone);
  const corrected = wall - tzOffsetMs(utc, timeZone);
  if (corrected !== utc) utc = corrected;
  return new Date(utc);
}

const pad = (n) => String(n).padStart(2, "0");

function addDays(dateStr, days) {
  const [y, m, d] = dateStr.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

// Default slot: the next quarter hour in campus time, for one hour.
function defaultSlot() {
  const now = zonedParts(new Date(), window.APP_TIMEZONE);
  let date = `${now.year}-${pad(now.month)}-${pad(now.day)}`;
  let minutes = Math.ceil((now.hour * 60 + now.minute + 1) / 15) * 15;
  if (minutes + 60 > 24 * 60 - 1) { // too late today -> tomorrow morning
    date = addDays(date, 1);
    minutes = 8 * 60;
  }
  const toTime = (mins) => `${pad(Math.floor(mins / 60))}:${pad(mins % 60)}`;
  return { date, start: toTime(minutes), end: toTime(minutes + 60), today: `${now.year}-${pad(now.month)}-${pad(now.day)}` };
}

function loadSavedName() {
  try { return localStorage.getItem(NAME_STORAGE_KEY) || ""; } catch { return ""; }
}

function saveName(name) {
  try { localStorage.setItem(NAME_STORAGE_KEY, name); } catch { /* storage may be blocked */ }
}

function showBookingMessage(text, kind) {
  const box = document.getElementById("booking-message");
  box.textContent = text;
  box.className = `form-message ${kind}`;
  box.hidden = !text;
}

// FastAPI errors: {"detail": "text"} or, for 422, {"detail": [{"msg": ...}, ...]}.
async function errorText(res) {
  try {
    const data = await res.json();
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
      return data.detail.map((d) => String(d.msg).replace(/^Value error, /, "")).join("; ");
    }
  } catch { /* not JSON */ }
  return `HTTP ${res.status}`;
}

// Show the room's active bookings on the chosen day, so the user can pick a free slot.
async function loadDayBookings() {
  const list = document.getElementById("booking-day-list");
  const dateStr = document.getElementById("booking-date").value;
  if (!bookingRoom || !dateStr) {
    list.replaceChildren();
    return;
  }
  const dayStart = zonedToDate(dateStr, "00:00", window.APP_TIMEZONE);
  const dayEnd = zonedToDate(addDays(dateStr, 1), "00:00", window.APP_TIMEZONE);
  try {
    const params = new URLSearchParams({ room_id: bookingRoom.id, status: "active" });
    const res = await fetch(`/api/v1/bookings?${params}`);
    if (!res.ok) throw new Error(await errorText(res));
    const bookings = (await res.json()).filter(
      (b) => new Date(b.start) < dayEnd && new Date(b.end) > dayStart,
    );
    if (!bookings.length) {
      list.replaceChildren(el("li", { class: "muted" }, "Nothing yet – the whole day is free."));
      return;
    }
    list.replaceChildren(...bookings.map((b) => {
      const who = b.booked_by ? ` (${b.booked_by})` : "";
      return el("li", {}, `${formatTime(b.start)}–${formatTime(b.end)} · ${b.title}${who}`);
    }));
  } catch (err) {
    list.replaceChildren(el("li", { class: "muted" }, `Could not load bookings: ${err.message}`));
  }
}

function openBooking(room) {
  bookingRoom = room;
  const slot = defaultSlot();
  document.getElementById("booking-heading").textContent = `Book ${room.name}`;
  document.getElementById("booking-room-info").textContent =
    `${room.id} · ${room.building}, floor ${room.floor} · ${room.capacity} seats`;
  const dateInput = document.getElementById("booking-date");
  dateInput.value = slot.date;
  dateInput.min = slot.today;
  document.getElementById("booking-start").value = slot.start;
  document.getElementById("booking-end").value = slot.end;
  document.getElementById("booking-name").value = loadSavedName();
  document.getElementById("booking-title").value = "";
  document.getElementById("booking-submit").disabled = false;
  showBookingMessage("", "");
  loadDayBookings();
  document.getElementById("booking-dialog").showModal();
}

function closeBooking() {
  document.getElementById("booking-dialog").close();
}

async function submitBooking(event) {
  event.preventDefault();
  if (!bookingRoom) return;
  const tz = window.APP_TIMEZONE;
  const dateStr = document.getElementById("booking-date").value;
  const startStr = document.getElementById("booking-start").value;
  const endStr = document.getElementById("booking-end").value;
  const name = document.getElementById("booking-name").value.trim();
  const title = document.getElementById("booking-title").value.trim();

  if (!dateStr || !startStr || !endStr || !name) {
    showBookingMessage("Please fill in date, times and your name.", "error");
    return;
  }
  if (endStr <= startStr) {
    showBookingMessage("The end time must be after the start time.", "error");
    return;
  }
  const start = zonedToDate(dateStr, startStr, tz);
  const end = zonedToDate(dateStr, endStr, tz);
  if (end <= new Date()) {
    showBookingMessage("That time is already over – pick a slot in the future.", "error");
    return;
  }

  const body = {
    room_id: bookingRoom.id,
    booked_by: name,
    start: start.toISOString(), // ISO with "Z" = timezone-aware UTC
    end: end.toISOString(),
  };
  if (title) body.title = title;

  const submit = document.getElementById("booking-submit");
  submit.disabled = true;
  showBookingMessage("Booking…", "ok");
  try {
    const res = await fetch("/api/v1/bookings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await errorText(res));
    const booking = await res.json();
    saveName(name);
    showBookingMessage(
      `Booked! ${bookingRoom.name}, ${dateStr} ${formatTime(booking.start)}–${formatTime(booking.end)} ` +
        `(booking #${booking.id}).`,
      "ok",
    );
    loadDayBookings();
    loadRooms();
  } catch (err) {
    showBookingMessage(`Could not book: ${err.message}`, "error");
  } finally {
    submit.disabled = false;
  }
}

document.getElementById("booking-form").addEventListener("submit", submitBooking);
document.getElementById("booking-date").addEventListener("change", loadDayBookings);
document.getElementById("booking-close").addEventListener("click", closeBooking);
document.getElementById("booking-cancel").addEventListener("click", closeBooking);
document.getElementById("booking-dialog").addEventListener("click", (event) => {
  // Close on a click on the backdrop (outside the dialog box), not on its padding.
  if (event.target !== event.currentTarget) return;
  const box = event.currentTarget.getBoundingClientRect();
  const inside = event.clientX >= box.left && event.clientX <= box.right
    && event.clientY >= box.top && event.clientY <= box.bottom;
  if (!inside) closeBooking();
});

document.getElementById("ask-form").addEventListener("submit", ask);
document.getElementById("refresh").addEventListener("click", loadRooms);
loadRooms();
setInterval(loadRooms, 10000);
