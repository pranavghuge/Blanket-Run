"use strict";
/* Shared interface pieces: notifications, announcements, dialogs, the Cedar chip and log, bundle cards. */

// ---------------------------------------------------------------- announcements for screen readers
function announce(message, urgent) {
  const region = document.getElementById(urgent ? "announce-alert" : "announce-status");
  region.textContent = "";
  setTimeout(() => { region.textContent = message; }, 50); // clearing first makes a repeated message speak again
}

// ---------------------------------------------------------------- toast
let toastTimer = null;
function hideToast() {
  clearTimeout(toastTimer);
  const box = document.getElementById("toast");
  box.hidden = true;
  box.replaceChildren();
}

/** kind: success | conflict | error. opts: {authz, retry}. A retry toast stays until dismissed. */
function notify(message, kind, opts = {}) {
  const box = document.getElementById("toast");
  box.className = `show ${kind}`;
  box.hidden = false;
  box.replaceChildren(...[
    el("span", { class: "toast-text" }, message),
    opts.authz !== undefined ? cedarChip(opts.authz) : null,
    opts.retry ? el("button", { type: "button", class: "toast-btn", "data-fid": "toast-retry", onclick: () => { hideToast(); opts.retry(); } }, "Retry") : null,
    el("button", { type: "button", class: "toast-btn quiet", onclick: hideToast }, "Dismiss")].filter(Boolean));
  announce(`${message}${opts.authz ? `. ${authzText(opts.authz)}` : ""}`, kind === "error");
  clearTimeout(toastTimer);
  if (!opts.retry) toastTimer = setTimeout(hideToast, kind === "success" ? 6000 : 9000);
}

// ---------------------------------------------------------------- Cedar chip: short here, full detail in the log
function cedarChip(authz) {
  if (!authz) return el("span", { class: "cedar unknown" }, "Cedar decision not visible");
  const first = authz.policies[0];
  const label = `Cedar ${authz.allowed ? "allowed" : "denied"}${first ? ` \u00b7 ${first}` : ""}`;
  return el("button", {
    type: "button", class: `cedar ${authz.allowed ? "allow" : "deny"}`, title: "Open the Cedar log for details",
    onclick: () => openDrawer(),
  }, label);
}

// ---------------------------------------------------------------- Cedar log drawer
function entryNode(entry) {
  const authz = entry.authz;
  const verdict = authz ? (authz.allowed ? "allowed" : "denied") : "no decision";
  const status = entry.status ? `HTTP ${entry.status}` : "no reply";
  const notes = authz && authz.policies.length
    ? authz.policies.map((p) => [el("dt", {}, p), el("dd", {}, POLICY_NOTES[p] || "A policy in policies/blanket_run.cedar.")])
    : [el("dd", {}, authz && !authz.allowed ? DEFAULT_DENY_NOTE : "The server did not send a Cedar decision for this request.")];
  return el("li", {}, el("details", {},
    el("summary", {}, el("time", {}, entry.at.toLocaleTimeString()), " ", el("b", {}, entry.action), " ",
      el("span", { class: `cedar-mini ${authz ? (authz.allowed ? "allow" : "deny") : "unknown"}` }, verdict), " ", el("span", { class: "meta" }, status)),
    entry.note ? el("p", { class: "meta" }, entry.note) : null,
    el("dl", {}, notes)));
}
function renderDrawer() {
  const list = document.getElementById("drawer-list");
  list.replaceChildren(...(activity.length ? activity.map(entryNode) : [el("li", { class: "meta" }, "No actions yet. Press a button and the decision appears here.")]));
  document.getElementById("cedar-count").textContent = String(activity.length);
}
function openDrawer() {
  const drawer = document.getElementById("drawer");
  drawer.hidden = false;
  document.getElementById("cedar-btn").setAttribute("aria-expanded", "true");
  renderDrawer();
  document.getElementById("drawer-close").focus();
}
function closeDrawer() {
  const drawer = document.getElementById("drawer");
  if (drawer.hidden) return;
  drawer.hidden = true;
  const button = document.getElementById("cedar-btn");
  button.setAttribute("aria-expanded", "false");
  button.focus();
}
document.addEventListener("activity", renderDrawer);
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeDrawer(); });

// ---------------------------------------------------------------- dialog (replaces window.prompt)
/** Ask for a short text. Resolves with the trimmed text, or null if cancelled. Focus returns to the opener. */
function askDialog({ title, description, label, confirmText = "Confirm", required = true, initial = "" }) {
  return new Promise((resolve) => {
    const opener = document.activeElement;
    const input = el("textarea", { id: "dialog-input", rows: "3", maxlength: "200" });
    input.value = initial;
    const error = el("p", { class: "field-error", role: "alert" });
    const form = el("form", { method: "dialog", class: "dialog-body" },
      el("h2", { id: "dialog-title" }, title),
      description ? el("p", { class: "meta" }, description) : null,
      el("label", { class: "field", for: "dialog-input" }, label, input), error,
      el("div", { class: "actions" }, el("button", { type: "submit" }, confirmText),
        el("button", { type: "button", class: "secondary", id: "dialog-cancel" }, "Cancel")));
    const dialog = el("dialog", { "aria-labelledby": "dialog-title" }, form);
    let answer = null;
    form.addEventListener("submit", (event) => {
      const text = input.value.trim();
      if (required && !text) {
        event.preventDefault();
        error.textContent = "This is needed before you continue.";
        input.focus();
        return;
      }
      answer = text;
    });
    input.addEventListener("keydown", (event) => { if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) form.requestSubmit(); });
    form.querySelector("#dialog-cancel").addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => {
      dialog.remove();
      const back = opener && opener.isConnected ? opener : document.getElementById("view-title") || document.getElementById("view");
      back.focus();
      resolve(answer);
    });
    document.body.append(dialog);
    dialog.showModal();
    input.focus();
  });
}

// ---------------------------------------------------------------- bundle card (volunteer, shelter, operator)
function bundleCard(b, actions) {
  return el("article", { class: "card" },
    el("h3", {}, itemLabel(b), " ", statusPill(b.status)),
    el("div", { class: "route" },
      el("div", {}, el("small", {}, "From"), b.fromName, el("small", {}, b.fromLocality)),
      el("span", { class: "arrow", "aria-hidden": "true" }, "\u2192"),
      el("div", {}, el("small", {}, "To"), b.toName, el("small", {}, b.toLocality))),
    el("div", { class: "meta" }, b.neededBy ? `Needed by ${dayLabel(b.neededBy)}` : "",
      b.reservedUntil ? ` \u00b7 hold until ${timeLabel(b.reservedUntil)}` : ""),
    journeyStepper(b.status),
    b.status === "RESERVED" && b.reservedUntil ? el("div", { class: "countdown", "data-until": String(b.reservedUntil), "data-bid": b.id }) : null,
    b.fromAddress ? el("div", { class: "meta" }, `Pick up: ${b.fromAddress} \u00b7 Drop off: ${b.toAddress}`) : null,
    actions && actions.length ? el("div", { class: "actions" }, actions) : null);
}

// ---------------------------------------------------------------- hold countdown: text only, updated in place once a second
const lapsedSeen = new Set();
function leftLabel(ms) {
  const secs = Math.ceil(ms / 1000);
  if (secs >= 3600) return `${Math.floor(secs / 3600)} h ${String(Math.floor((secs % 3600) / 60)).padStart(2, "0")} min left`;
  if (secs >= 60) return `${Math.ceil(secs / 60)} min left`;
  return `${secs} s left`;
}
function tickCountdowns() {
  document.querySelectorAll(".countdown").forEach((node) => {
    const left = Number(node.dataset.until) * 1000 - Date.now();
    if (left > 0) {
      const text = `Hold: ${leftLabel(left)}`;
      if (node.textContent !== text) node.textContent = text;
      node.classList.toggle("soon", left < 5 * 60 * 1000);
      node.classList.remove("lapsed");
      return;
    }
    node.classList.add("lapsed");
    node.textContent = "Hold ended. Confirm pickup now or release it; someone else may take it.";
    const seen = `${node.dataset.bid}:${node.dataset.until}`;
    if (lapsedSeen.has(seen)) return;
    lapsedSeen.add(seen);
    announce("Your hold on a bundle has ended. Confirm pickup or release it.", true);
    refreshNow();
  });
}
setInterval(tickCountdowns, 1000);
