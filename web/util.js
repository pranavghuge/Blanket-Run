"use strict";
/* Helpers used by every view: DOM building, formatting, and in-place list updates.
   Server text and user text always go in as text nodes, never as HTML. */

function el(tag, props, ...kids) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (name === "class") node.className = value;
    else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(name, value === true ? "" : value);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

const reduceMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k-${Date.now()}-${Math.random().toString(16).slice(2)}`);

// ---------------------------------------------------------------- formatting
const NAMES = { BLANKET: "blankets", JACKET: "jackets" };
const pad2 = (n) => String(n).padStart(2, "0");

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}
function itemLabel(b) {
  const size = b.sizeBand && b.sizeBand !== "NA" ? `${b.sizeBand.toLowerCase()} ` : "";
  return `${b.qty} ${size}${NAMES[b.category] || String(b.category).toLowerCase()}`;
}
function dayLabel(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}
function timeLabel(epoch) {
  return new Date(epoch * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
function dateTimeLabel(iso) {
  return new Date(iso).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
/** Local calendar date n days from today as YYYY-MM-DD (not UTC, so it is right just after midnight). */
function localISODate(daysAhead) {
  const d = new Date();
  d.setDate(d.getDate() + daysAhead);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

const PILL_KIND = {
  AVAILABLE: "avail", RESERVED: "warn", PICKED_UP: "warn", DELIVERED: "ok", DELIVERED_PARTIAL: "bad",
  BLOCKED: "bad", CANCELLED: "", OPEN: "avail", FULFILLED: "ok", RESOLVED: "ok", HIGH: "bad", URGENT: "bad",
};
function statusPill(status) {
  const text = String(status).replaceAll("_", " ").toLowerCase();
  return el("span", { class: `pill ${PILL_KIND[status] ?? ""}` }, text);
}

// ---------------------------------------------------------------- small components
function field(label, input, extraClass) {
  return el("label", { class: `field ${extraClass || ""}` }, label, input);
}
function numberInput(value, min, max, keep) {
  return el("input", { type: "number", inputmode: "numeric", min: min ?? 0, max, value, "data-keep": keep });
}
function emptyItem(key, message) {
  return { key, sig: message, build: () => el("div", { class: "empty" }, message) };
}
function headingItem(key, text, tag) {
  const id = tag === "h1" ? "view-title" : undefined;
  return { key, sig: text, build: () => el(tag || "h2", { id, tabindex: id ? "-1" : undefined }, text) };
}

// ---------------------------------------------------------------- pressing a button
/** Mark a button as working. Clicks on a working button are ignored, but it keeps focus. */
function setBusy(button, on) {
  if (!button) return;
  button.dataset.busy = on ? "1" : "";
  button.setAttribute("aria-busy", on ? "true" : "false");
  button.classList.toggle("pending", on);
}
function onPress(button, handler) {
  button.addEventListener("click", () => {
    if (button.dataset.busy) return;
    handler(button);
  });
}

// ---------------------------------------------------------------- typed input survives reloads
function markDirty(event) {
  const target = event.target;
  if (target && target.dataset && target.dataset.keep) target.dataset.dirty = "1";
}
document.addEventListener("input", markDirty, true);
document.addEventListener("change", markDirty, true);

function copyDirty(from, to) {
  from.querySelectorAll("[data-keep][data-dirty='1']").forEach((input) => {
    const target = to.querySelector(`[data-keep="${input.dataset.keep}"]`);
    if (!target) return;
    target.value = input.value;
    target.dataset.dirty = "1";
    target.dispatchEvent(new Event("change", { bubbles: false }));
  });
}
function isTyping(node) {
  const active = document.activeElement;
  return Boolean(active && node.contains(active) && active.matches("input, textarea, select"));
}

// ---------------------------------------------------------------- in-place list updates
function leave(node) {
  if (reduceMotion()) return node.remove();
  node.classList.add("leaving");
  node.setAttribute("aria-hidden", "true");
  node.addEventListener("animationend", () => node.remove(), { once: true });
  setTimeout(() => node.remove(), 400);
}

/**
 * Make `parent` show `items` ([{key, sig, build}]) with the fewest changes. A node whose sig is unchanged is
 * left alone. A changed node is rebuilt, and anything the user typed into it is copied across. A node the user
 * is typing in is left untouched this round. Nodes that disappear fade out.
 */
function reconcile(parent, items, { animate = true } = {}) {
  const live = [...parent.children].filter((c) => !c.classList.contains("leaving"));
  const old = new Map();
  live.forEach((c) => (c.dataset.key ? old.set(c.dataset.key, c) : c.remove()));
  let cursor = null;
  for (const item of items) {
    let node = old.get(item.key);
    old.delete(item.key);
    if (!node) {
      node = item.build();
      node.dataset.key = item.key;
      node.dataset.sig = item.sig;
      if (animate) node.classList.add("entering");
    } else if (node.dataset.sig !== item.sig && !isTyping(node)) {
      const fresh = item.build();
      fresh.dataset.key = item.key;
      fresh.dataset.sig = item.sig;
      copyDirty(node, fresh);
      node.replaceWith(fresh);
      node = fresh;
    }
    const wanted = cursor ? cursor.nextSibling : parent.firstChild;
    if (node !== wanted) parent.insertBefore(node, wanted);
    cursor = node;
  }
  old.forEach(leave);
}

// ---------------------------------------------------------------- quantity bar: segments plus a visible legend
/** parts: [{name, value, tone}] where tone is one of done|moving|ready|wait|bad. Widths use CSSOM, which the CSP allows. */
function qtyBar(parts, label) {
  const shown = parts.filter((p) => p.value > 0);
  const total = parts.reduce((sum, p) => sum + Math.max(p.value, 0), 0);
  const summary = `${label}: ${parts.map((p) => `${p.value} ${p.name}`).join(", ")}`;
  const bar = el("div", { class: "qbar", role: "img", "aria-label": summary });
  shown.forEach((p) => {
    const seg = el("span", { class: `seg ${p.tone}` });
    seg.style.setProperty("flex-grow", String(p.value));
    bar.append(seg);
  });
  if (!total) bar.classList.add("empty");
  const legend = el("div", { class: "qlegend", "aria-hidden": "true" },
    parts.map((p) => el("span", {}, el("i", { class: `dot ${p.tone}` }), `${p.value} ${p.name}`)));
  return el("div", { class: "qwrap" }, bar, legend);
}

// ---------------------------------------------------------------- journey stepper for a bundle
const JOURNEY = ["Allocated", "Claimed", "Picked up", "Delivered"];
const JOURNEY_AT = { AVAILABLE: 0, RESERVED: 1, PICKED_UP: 2, BLOCKED: 2, DELIVERED: 3, DELIVERED_PARTIAL: 3 };
function journeyStepper(status) {
  const at = JOURNEY_AT[status];
  if (at === undefined) return null;
  return el("ol", { class: `stepper${status === "BLOCKED" ? " blocked" : ""}`, "aria-label": "Progress" },
    JOURNEY.map((name, i) => el("li", {
      class: i < at ? "done" : i === at ? "now" : "",
      "aria-current": i === at ? "step" : null,
    }, name, i === at && status === "BLOCKED" ? " (stuck)" : "")));
}
