// Minimal frontend: plain JS, no build step. Talks only to /api/v1 (see docs/api-contracts.md).

const LABELS = {
  free: "Free",
  occupied: "In use",
  ghost_booking: "Reserved / Not in use",
  unknown: "Unavailable",
  in_use: "In use",
  reserved_not_in_use: "Reserved / Not in use",
  unavailable: "Unavailable",
  booked: "Booked",
  not_booked: "Not booked",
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

function statusKey(status) {
  return status.room_status || status.occupancy;
}

function renderRoom(status) {
  const room = status.room;
  const key = statusKey(status);
  const card = el("div", { class: `room status-${key}` });
  card.append(el("h3", {}, room.name));
  card.append(el("span", { class: `badge status-${key}` }, LABELS[key] || key));
  if (room.room_type) card.append(el("p", {}, room.room_type));
  card.append(el("p", { class: "meta" }, `ID ${room.id} · Capacity ${room.capacity}`));
  if (status.occupancy_count !== null && status.occupancy_count !== undefined) {
    card.append(el("p", {}, `Occupancy: ${status.occupancy_count} / ${room.capacity}`));
  }
  if (status.booking_status) {
    card.append(el("p", {}, `Booking status: ${LABELS[status.booking_status] || status.booking_status}`));
  }
  if (status.current_booking) {
    const b = status.current_booking;
    card.append(el("p", {}, `Booked: ${b.title} (${formatTime(b.start)}–${formatTime(b.end)})`));
  }
  if (status.measured_at) {
    card.append(el("p", { class: "source" }, `Last updated: ${formatStamp(status.measured_at)}`));
  }
  if (status.occupancy_source) {
    card.append(el("p", { class: "source" }, `Occupancy source: ${status.occupancy_source} (sample data)`));
  }
  if (status.reason && status.reason !== "None") {
    card.append(el("p", { class: "reason" }, status.reason));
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

document.getElementById("ask-form").addEventListener("submit", ask);
document.getElementById("refresh").addEventListener("click", loadRooms);
loadRooms();
setInterval(loadRooms, 10000);
