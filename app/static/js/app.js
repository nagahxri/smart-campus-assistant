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
