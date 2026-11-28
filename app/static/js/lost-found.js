// Lost & Found reports. Talks only to /api/v1/lost-found. Sample data, not a live camera.

const STAFF_LABELS = {
  sent: "Sent",
  not_sent: "Not sent",
  failed: "Failed",
};

const COLLECTION_LABELS = {
  not_collected: "Not yet collected",
  collected: "Collected and brought to Lost & Found",
};

const STAFF_MARK = { sent: "✓", not_sent: "–", failed: "!" };
const COLLECTION_MARK = { not_collected: "◷", collected: "✓" };

function el(tag, attrs = {}, text = "") {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
  if (text) node.textContent = text;
  return node;
}

function dayKey(date) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: window.APP_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

function dateLabel(iso) {
  const detected = new Date(iso);
  const key = dayKey(detected);
  const today = dayKey(new Date());
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  if (key === today) return "Today";
  if (key === dayKey(yesterday)) return "Yesterday";
  return detected.toLocaleDateString("de-AT", {
    day: "numeric", month: "short", year: "numeric", timeZone: window.APP_TIMEZONE,
  });
}

function clock(iso) {
  return new Date(iso).toLocaleTimeString("de-AT", {
    hour: "2-digit", minute: "2-digit", timeZone: window.APP_TIMEZONE,
  });
}

function afterBooking(report) {
  if (!report.related_booking_end) return "";
  const minutes = Math.round(
    (new Date(report.detected_at) - new Date(report.related_booking_end)) / 60000,
  );
  if (minutes < 1) return "";
  const unit = minutes === 1 ? "minute" : "minutes";
  return ` · ${minutes} ${unit} after the booking ended`;
}

function statusLine(mark, markClass, label, value) {
  const row = el("p", { class: "follow-row" });
  row.append(el("span", { class: `mark ${markClass}`, "aria-hidden": "true" }, mark));
  row.append(el("span", {}, `${label} — ${value}`));
  return row;
}

function renderReport(report) {
  const card = el("article", { class: "lf-card" });
  card.append(el("p", { class: "lf-kicker" }, "Possible unattended item"));

  const primary = el("div", { class: "lf-primary" });
  const room = el("div");
  room.append(el("p", { class: "lf-label" }, "Room"));
  room.append(el("h3", {}, report.room_name));
  room.append(el("p", { class: "meta" }, `Room ID: ${report.room_id}`));
  const when = el("div");
  when.append(el("p", { class: "lf-label" }, "Time detected"));
  when.append(el("p", { class: "lf-time" }, clock(report.detected_at)));
  when.append(el("p", {}, `${dateLabel(report.detected_at)}${afterBooking(report)}`));
  primary.append(room, when);
  card.append(primary);

  const follow = el("div", { class: "lf-follow" });
  follow.append(el("p", { class: "lf-label" }, "Follow-up"));
  follow.append(statusLine(
    STAFF_MARK[report.staff_notification_status] || "•",
    report.staff_notification_status,
    "Staff notified",
    STAFF_LABELS[report.staff_notification_status] || report.staff_notification_status,
  ));
  follow.append(statusLine(
    COLLECTION_MARK[report.item_collection_status] || "•",
    report.item_collection_status,
    "Brought to Lost & Found",
    COLLECTION_LABELS[report.item_collection_status] || report.item_collection_status,
  ));
  card.append(follow);
  return card;
}

async function loadReports() {
  const container = document.getElementById("reports");
  try {
    const res = await fetch("/api/v1/lost-found");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const reports = await res.json();
    if (!reports.length) {
      container.replaceChildren(el("p", { class: "muted" }, "No reports right now."));
      return;
    }
    container.replaceChildren(...reports.map(renderReport));
  } catch (err) {
    container.replaceChildren(el("p", { class: "muted" }, `Could not load reports: ${err.message}`));
  }
}

loadReports();
