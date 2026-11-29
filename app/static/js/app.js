// Minimal frontend: plain JS, no build step. Talks only to /api/v1 (see docs/api-contracts.md).

const LABELS = {
  free: "Free",
  occupied: "Occupied",
  ghost_booking: "Reserved / Not in use",
  unknown: "Uncertain",
  in_use: "Occupied",
  reserved_not_in_use: "Reserved / Not in use",
  unavailable: "Uncertain",
  booked: "Booked",
  not_booked: "Not booked",
  ended: "Ended",
  uncertain: "Uncertain",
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

function formatStamp(iso) {
  return new Date(iso).toLocaleString("de-AT", {
    dateStyle: "medium", timeStyle: "short", timeZone: window.APP_TIMEZONE,
  });
}

function renderRoom(status) {
  const room = status.room;
  const live = status.live_occupancy || (status.occupancy === "unknown" ? "uncertain" : status.occupancy);
  const booking = status.booking_status || "not_booked";
  const card = el("div", { class: `room occ-${live}` });
  card.append(el("h3", {}, room.name));
  card.append(el("p", { class: "meta" }, `Room ID: ${room.id}`));
  if (room.room_type) card.append(el("p", {}, room.room_type));

  const states = el("div", { class: "state-row" });
  states.append(el("span", { class: `badge booking-${booking}` }, `Booking: ${LABELS[booking] || booking}`));
  states.append(el("span", { class: `badge occ-${live}` }, `Occupancy: ${LABELS[live] || live}`));
  card.append(states);

  if (status.occupancy_count !== null && status.occupancy_count !== undefined) {
    card.append(el("p", {}, `Occupancy count: ${status.occupancy_count} / ${room.capacity} (sample)`));
  }
  const period = status.current_booking || status.ended_booking;
  if (period) {
    const label = status.ended_booking && !status.current_booking ? "Ended" : "Booked";
    card.append(el("p", {}, `${label}: ${period.title} (${formatTime(period.start)}–${formatTime(period.end)})`));
  }
  if (status.belongings_left) {
    const after = status.belongings_booking ? ` after "${status.belongings_booking.title}"` : "";
    const when = status.belongings_detected_at ? ` (detected ${formatTime(status.belongings_detected_at)})` : "";
    card.append(el("p", { class: "belongings" }, `Left belongings${after}${when}. Security should check the room.`));
  }
  if (status.reason && status.reason !== "None") {
    card.append(el("p", { class: "reason" }, status.reason));
  }
  if (status.measured_at) {
    card.append(el("p", { class: "source" }, `Last updated: ${formatStamp(status.measured_at)}`));
  }
  if (live === "uncertain") {
    card.append(el("p", { class: "source" }, "Occupancy source: no reading"));
  } else if (status.data_source === "simulated_board") {
    card.append(el("p", { class: "source" }, "Occupancy source: Simulated board (Velxio), not hardware"));
  } else if (status.data_source === "hardware") {
    card.append(el("p", { class: "source" }, "Occupancy source: hardware"));
  } else if (status.occupancy_source) {
    card.append(el("p", { class: "source" }, `Occupancy source: ${status.occupancy_source} (sample data)`));
  }
  if (room.inventory && room.inventory.length) {
    const details = el("details", { class: "equipment" });
    details.append(el("summary", {}, "Equipment"));
    const list = el("ul");
    room.inventory.forEach((item) => {
      list.append(el("li", {}, `${item.name}: ${item.quantity}`));
    });
    details.append(list);
    card.append(details);
  }
  card.append(el("p", { class: "book-hint" }, "Book this room →"));

  // The whole card opens the booking dialog (mouse, Enter or Space),
  // except the "Equipment" section, which only expands/collapses.
  const opensBooking = (event) => !event.target.closest("details");
  card.classList.add("bookable");
  card.setAttribute("role", "button");
  card.setAttribute("tabindex", "0");
  card.setAttribute("aria-label", `Book ${room.name}`);
  card.addEventListener("click", (event) => {
    if (opensBooking(event)) openBooking(room);
  });
  card.addEventListener("keydown", (event) => {
    if ((event.key === "Enter" || event.key === " ") && event.target === card) {
      event.preventDefault();
      openBooking(room);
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
// It may run past midnight (23:30 -> 00:30 the next day).
function defaultSlot() {
  const now = zonedParts(new Date(), window.APP_TIMEZONE);
  const today = `${now.year}-${pad(now.month)}-${pad(now.day)}`;
  const startMinutes = Math.ceil((now.hour * 60 + now.minute + 1) / 15) * 15;
  const endMinutes = startMinutes + 60;
  const day = 24 * 60;
  const toTime = (mins) => `${pad(Math.floor((mins % day) / 60))}:${pad(mins % 60)}`;
  return {
    today,
    startDate: addDays(today, Math.floor(startMinutes / day)),
    start: toTime(startMinutes),
    endDate: addDays(today, Math.floor(endMinutes / day)),
    end: toTime(endMinutes),
  };
}

// "28.11." in campus time.
function formatDay(iso) {
  return new Date(iso).toLocaleDateString("de-AT", {
    day: "2-digit", month: "2-digit", timeZone: window.APP_TIMEZONE,
  });
}

// "28.11. 14:00–15:00", or "28.11. 23:00 – 29.11. 01:00" across midnight.
function formatRange(startIso, endIso) {
  const startDay = formatDay(startIso);
  const endDay = formatDay(endIso);
  if (startDay === endDay) return `${startDay} ${formatTime(startIso)}–${formatTime(endIso)}`;
  return `${startDay} ${formatTime(startIso)} – ${endDay} ${formatTime(endIso)}`;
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

// Show the room's active bookings on the chosen day(s), so the user can pick a free slot.
async function loadDayBookings() {
  const list = document.getElementById("booking-day-list");
  const heading = document.getElementById("booking-day-heading");
  const firstDay = document.getElementById("booking-start-date").value;
  let lastDay = document.getElementById("booking-end-date").value || firstDay;
  if (!bookingRoom || !firstDay) {
    list.replaceChildren();
    return;
  }
  if (lastDay < firstDay) lastDay = firstDay;
  heading.textContent = lastDay === firstDay ? "Already booked that day" : "Already booked those days";
  const dayStart = zonedToDate(firstDay, "00:00", window.APP_TIMEZONE);
  const dayEnd = zonedToDate(addDays(lastDay, 1), "00:00", window.APP_TIMEZONE);
  try {
    const params = new URLSearchParams({ room_id: bookingRoom.id, status: "active" });
    const res = await fetch(`/api/v1/bookings?${params}`);
    if (!res.ok) throw new Error(await errorText(res));
    const bookings = (await res.json()).filter(
      (b) => new Date(b.start) < dayEnd && new Date(b.end) > dayStart,
    );
    if (!bookings.length) {
      const free = lastDay === firstDay ? "the whole day is free" : "those days are free";
      list.replaceChildren(el("li", { class: "muted" }, `Nothing yet – ${free}.`));
      return;
    }
    list.replaceChildren(...bookings.map((b) => {
      const who = b.booked_by ? ` (${b.booked_by})` : "";
      return el("li", {}, `${formatRange(b.start, b.end)} · ${b.title}${who}`);
    }));
  } catch (err) {
    list.replaceChildren(el("li", { class: "muted" }, `Could not load bookings: ${err.message}`));
  }
}

// `preset` (optional, from the calendar): {startDate, start, endDate, end}.
function openBooking(room, preset = null) {
  bookingRoom = room;
  const slot = { ...defaultSlot(), ...(preset || {}) };
  document.getElementById("booking-heading").textContent = `Book ${room.name}`;
  document.getElementById("booking-room-info").textContent =
    `${room.id} · ${room.building}, floor ${room.floor} · ${room.capacity} seats`;
  const startDate = document.getElementById("booking-start-date");
  const endDate = document.getElementById("booking-end-date");
  startDate.value = slot.startDate;
  startDate.min = slot.today;
  endDate.value = slot.endDate;
  endDate.min = slot.startDate;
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
  const startDateStr = document.getElementById("booking-start-date").value;
  const endDateStr = document.getElementById("booking-end-date").value;
  const startStr = document.getElementById("booking-start").value;
  const endStr = document.getElementById("booking-end").value;
  const name = document.getElementById("booking-name").value.trim();
  const title = document.getElementById("booking-title").value.trim();

  if (!startDateStr || !endDateStr || !startStr || !endStr || !name) {
    showBookingMessage("Please fill in both dates, both times and your name.", "error");
    return;
  }
  const start = zonedToDate(startDateStr, startStr, tz);
  const end = zonedToDate(endDateStr, endStr, tz);
  if (end <= start) {
    showBookingMessage(
      "The end must be after the start. Ending after midnight? Set the end date to the next day.",
      "error",
    );
    return;
  }
  const maxHours = window.MAX_BOOKING_HOURS;
  if (maxHours && end - start > maxHours * 3600 * 1000) {
    showBookingMessage(`${maxHours} hours is the maximum for one booking session.`, "error");
    return;
  }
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
      `Booked! ${bookingRoom.name}, ${formatRange(booking.start, booking.end)} ` +
        `(booking #${booking.id}).`,
      "ok",
    );
    loadDayBookings();
    loadRooms();
    if (currentView() === "calendar") loadCalendar();
  } catch (err) {
    showBookingMessage(`Could not book: ${err.message}`, "error");
  } finally {
    submit.disabled = false;
  }
}

document.getElementById("booking-form").addEventListener("submit", submitBooking);
// Changing the start date moves the end date along by the same number of days,
// so a 23:00 -> 01:00 (next day) slot stays a 2-hour slot.
let previousStartDate = "";
document.getElementById("booking-start-date").addEventListener("focus", (event) => {
  previousStartDate = event.target.value;
});
document.getElementById("booking-start-date").addEventListener("change", (event) => {
  const startDate = event.target.value;
  const endDate = document.getElementById("booking-end-date");
  if (startDate && previousStartDate && endDate.value) {
    const shift = Math.round((Date.parse(startDate) - Date.parse(previousStartDate)) / 86400000);
    endDate.value = addDays(endDate.value, shift);
  } else if (startDate && (!endDate.value || endDate.value < startDate)) {
    endDate.value = startDate;
  }
  endDate.min = startDate;
  previousStartDate = startDate;
  loadDayBookings();
});
document.getElementById("booking-end-date").addEventListener("change", loadDayBookings);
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

// --- Rooms / Calendar tabs -------------------------------------------------------
// The chosen view lives in the URL hash (#calendar), so a reload keeps it.

function currentView() {
  return window.location.hash === "#calendar" ? "calendar" : "rooms";
}

function showView(view) {
  const isCalendar = view === "calendar";
  document.getElementById("view-rooms").hidden = isCalendar;
  document.getElementById("view-calendar").hidden = !isCalendar;
  document.getElementById("tab-rooms").setAttribute("aria-selected", String(!isCalendar));
  document.getElementById("tab-calendar").setAttribute("aria-selected", String(isCalendar));
  if (isCalendar) loadCalendar();
}

function switchView(view) {
  const hash = view === "calendar" ? "#calendar" : "#rooms";
  if (window.location.hash !== hash) history.replaceState(null, "", hash);
  showView(view);
}

// --- Week calendar ------------------------------------------------------------------
// One room, 7 days from today, 00:00-24:00 in campus time. Active bookings are
// light-red blocks from their start to their end (split at midnight). Clicking a
// free spot opens the booking dialog pre-filled with that day and half hour.

const CALENDAR_DAYS = 7;
const HOUR_PX = 40; // keep in sync with --hour in style.css
const ROOM_STORAGE_KEY = "campus.calendarRoom";
let calendarRooms = []; // Room objects, in the API's order
let calendarScrolled = false; // scroll to the morning only on the first render

function todayInCampus() {
  const p = zonedParts(new Date(), window.APP_TIMEZONE);
  return `${p.year}-${pad(p.month)}-${pad(p.day)}`;
}

// Minutes since midnight (campus time) of a moment.
function campusMinutes(date) {
  const p = zonedParts(date, window.APP_TIMEZONE);
  return p.hour * 60 + p.minute;
}

function dayLabel(dateStr) {
  const noon = new Date(`${dateStr}T12:00:00Z`);
  const weekday = noon.toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" });
  const [, m, d] = dateStr.split("-");
  return { weekday, date: `${d}.${m}.` };
}

const toTime = (mins) => `${pad(Math.floor(mins / 60) % 24)}:${pad(mins % 60)}`;

function selectedCalendarRoom() {
  const id = document.getElementById("calendar-room").value;
  return calendarRooms.find((room) => room.id === id) || null;
}

async function loadCalendarRooms() {
  const select = document.getElementById("calendar-room");
  const res = await fetch("/api/v1/rooms");
  if (!res.ok) throw new Error(await errorText(res));
  calendarRooms = (await res.json()).map((status) => status.room);
  let saved = "";
  try { saved = localStorage.getItem(ROOM_STORAGE_KEY) || ""; } catch { /* blocked */ }
  const keep = select.value || saved;
  select.replaceChildren(...calendarRooms.map((room) =>
    el("option", { value: room.id }, `${room.name} (${room.id}, ${room.capacity} seats)`)));
  if (calendarRooms.some((room) => room.id === keep)) select.value = keep;
}

async function loadCalendar() {
  const box = document.getElementById("calendar");
  try {
    if (!calendarRooms.length) await loadCalendarRooms();
    const room = selectedCalendarRoom();
    if (!room) {
      box.replaceChildren(el("p", { class: "muted" }, "No rooms found."));
      return;
    }
    const firstDay = todayInCampus();
    const days = Array.from({ length: CALENDAR_DAYS }, (_, i) => addDays(firstDay, i));
    const windowStart = zonedToDate(firstDay, "00:00", window.APP_TIMEZONE);
    const windowEnd = zonedToDate(addDays(firstDay, CALENDAR_DAYS), "00:00", window.APP_TIMEZONE);

    const params = new URLSearchParams({ room_id: room.id, status: "active" });
    const res = await fetch(`/api/v1/bookings?${params}`);
    if (!res.ok) throw new Error(await errorText(res));
    const bookings = (await res.json()).filter(
      (b) => new Date(b.start) < windowEnd && new Date(b.end) > windowStart,
    );
    renderCalendar(box, room, days, bookings);
  } catch (err) {
    box.replaceChildren(el("p", { class: "muted" }, `Could not load the calendar: ${err.message}`));
  }
}

function renderCalendar(box, room, days, bookings) {
  const tz = window.APP_TIMEZONE;
  const now = new Date();
  const today = days[0];
  const grid = el("div", { class: "cal-grid" });

  // Header row: empty corner + one cell per day.
  grid.append(el("div", { class: "cal-head cal-corner" }));
  days.forEach((day) => {
    const label = dayLabel(day);
    const head = el("div", { class: day === today ? "cal-head today" : "cal-head" }, label.weekday);
    head.append(el("span", { class: "cal-date" }, day === today ? `${label.date} · today` : label.date));
    grid.append(head);
  });

  // Hour labels.
  const times = el("div", { class: "cal-times" });
  for (let h = 0; h < 24; h += 1) times.append(el("div", { class: "cal-time" }, h ? `${pad(h)}:00` : ""));
  grid.append(times);

  // One column per day with its booking blocks.
  days.forEach((day) => {
    const column = el("div", { class: "cal-day" });
    column.dataset.date = day;
    column.setAttribute("aria-label", `${dayLabel(day).weekday} ${dayLabel(day).date}`);
    const dayStart = zonedToDate(day, "00:00", tz);
    const dayEnd = zonedToDate(addDays(day, 1), "00:00", tz);

    if (day === today) {
      const nowMin = campusMinutes(now);
      const past = el("div", { class: "cal-past" });
      past.style.height = `${(nowMin / 60) * HOUR_PX}px`;
      const line = el("div", { class: "cal-now", title: `Now ${formatTime(now.toISOString())}` });
      line.style.top = `${(nowMin / 60) * HOUR_PX}px`;
      column.append(past, line);
    }

    bookings.forEach((b) => {
      const start = new Date(b.start);
      const end = new Date(b.end);
      const segStart = start > dayStart ? start : dayStart;
      const segEnd = end < dayEnd ? end : dayEnd;
      if (segStart >= segEnd) return; // not on this day
      const top = segStart <= dayStart ? 0 : campusMinutes(segStart);
      const bottom = segEnd >= dayEnd ? 24 * 60 : campusMinutes(segEnd);
      const who = b.booked_by ? ` · ${b.booked_by}` : "";
      const block = el("div", {
        class: "cal-booking",
        title: `${b.title}${who}\n${formatRange(b.start, b.end)}`,
      });
      block.style.top = `${(top / 60) * HOUR_PX}px`;
      block.style.height = `${Math.max(((bottom - top) / 60) * HOUR_PX, 16)}px`;
      block.append(el("strong", {}, `${formatTime(b.start)}–${formatTime(b.end)}`));
      block.append(el("span", {}, `${b.title}${who}`));
      block.addEventListener("click", (event) => event.stopPropagation()); // booked: no dialog
      column.append(block);
    });

    column.addEventListener("click", (event) => bookFromCalendar(event, room, day));
    grid.append(column);
  });

  box.replaceChildren(grid);
  if (!calendarScrolled) {
    box.scrollTop = 7 * HOUR_PX; // start the view at 07:00
    calendarScrolled = true;
  }
}

// Click on a free spot -> booking dialog for that half hour (1 hour long).
function bookFromCalendar(event, room, day) {
  const rect = event.currentTarget.getBoundingClientRect();
  let minutes = Math.floor(((event.clientY - rect.top) / HOUR_PX) * 2) * 30;
  minutes = Math.min(Math.max(minutes, 0), 24 * 60 - 30);
  if (day === todayInCampus()) {
    const nowMin = campusMinutes(new Date());
    if (minutes + 30 <= nowMin) return; // that half hour is already over
    minutes = Math.max(minutes, Math.ceil((nowMin + 1) / 15) * 15);
  }
  const endMinutes = minutes + 60;
  openBooking(room, {
    startDate: addDays(day, Math.floor(minutes / (24 * 60))),
    start: toTime(minutes % (24 * 60)),
    endDate: addDays(day, Math.floor(endMinutes / (24 * 60))),
    end: toTime(endMinutes % (24 * 60)),
  });
}

document.getElementById("tab-rooms").addEventListener("click", () => switchView("rooms"));
document.getElementById("tab-calendar").addEventListener("click", () => switchView("calendar"));
window.addEventListener("hashchange", () => showView(currentView()));
document.getElementById("calendar-room").addEventListener("change", (event) => {
  try { localStorage.setItem(ROOM_STORAGE_KEY, event.target.value); } catch { /* blocked */ }
  loadCalendar();
});
document.getElementById("calendar-refresh").addEventListener("click", loadCalendar);
document.getElementById("calendar-book").addEventListener("click", () => {
  const room = selectedCalendarRoom();
  if (room) openBooking(room);
});

document.getElementById("ask-form").addEventListener("submit", ask);
document.getElementById("refresh").addEventListener("click", loadRooms);
loadRooms();
showView(currentView());
setInterval(() => {
  loadRooms();
  if (currentView() === "calendar" && !document.getElementById("booking-dialog").open) loadCalendar();
}, 10000);
