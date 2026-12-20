"use strict";
/* Blanket Run web app shell: sign-in, the refresh loop, and the "try a restricted action" panel.
   No framework, no build step. The role views live in volunteer.js, operator.js, shelter.js and coordinator.js. */

const VIEWS = { VOLUNTEER: VolunteerView, OPERATOR: OperatorView, SHELTER: ShelterView, COORDINATOR: CoordinatorView };
const ROLE_NAMES = { VOLUNTEER: "Volunteer", OPERATOR: "Collection point", SHELTER: "Shelter", COORDINATOR: "Coordinator" };
const LIVE_REFRESH_MS = 15000;

const view = () => document.getElementById("view");
let firstPaint = true;
let refreshSeq = 0;

// ---------------------------------------------------------------- painting
function currentItems() {
  return [...VIEWS[state.role].items(state.data), { key: "probe", sig: "probe", build: buildProbe }];
}

/** Update the page in place, keep focus on the same control, and fall back to the page title if it vanished. */
function paint(items) {
  const active = document.activeElement;
  const fid = active && active.dataset ? active.dataset.fid : null;
  reconcile(view(), items, { animate: !firstPaint });
  firstPaint = false;
  if (fid && (!active.isConnected || active === document.body)) {
    const same = view().querySelector(`[data-fid="${CSS.escape(fid)}"]`);
    const title = document.getElementById("view-title");
    (same || title || view()).focus({ preventScroll: true });
  }
}

function repaint() {
  if (state.principal && state.data) paint(currentItems());
}

function showLoadError(err) {
  const box = document.getElementById("load-error");
  box.hidden = false;
  const retry = el("button", { type: "button", class: "secondary", onclick: () => refresh() }, "Try again");
  box.replaceChildren(el("span", {}, `${err.message || "Could not load."} `), retry);
}
function hideLoadError() {
  document.getElementById("load-error").hidden = true;
}
function updateStamp() {
  document.getElementById("stamp").textContent = state.lastSync ? `Updated ${state.lastSync.toLocaleTimeString()}` : "";
}

async function refresh() {
  if (!state.principal) return;
  const seq = ++refreshSeq; // a newer request makes an older reply obsolete
  try {
    const data = await VIEWS[state.role].load();
    if (seq !== refreshSeq || !state.principal) return;
    state.data = data;
    state.lastSync = new Date();
    hideLoadError();
    repaint();
    updateStamp();
  } catch (err) {
    if (seq === refreshSeq && err.status !== 401) showLoadError(err);
  }
}
function refreshNow() {
  return refresh();
}

document.addEventListener("visibilitychange", () => {
  const busy = state.pending || document.querySelector("dialog[open]");
  if (!document.hidden && state.principal && state.live && !busy) refresh(); // catch up as soon as the tab is back
});

setInterval(() => {
  const busy = state.pending || document.querySelector("dialog[open]");
  if (state.principal && state.live && !document.hidden && !busy) refresh();
}, LIVE_REFRESH_MS);

// ---------------------------------------------------------------- session
function showSession() {
  const signedIn = Boolean(state.principal);
  document.getElementById("login").hidden = signedIn;
  document.getElementById("whoami").hidden = !signedIn;
  document.getElementById("tools").hidden = !signedIn;
  const roleName = signedIn ? ROLE_NAMES[state.principal.role] || state.principal.role : "";
  document.getElementById("who").textContent = signedIn
    ? (state.principal.name === roleName ? roleName : `${state.principal.name} (${roleName})`) : "";
  document.title = signedIn ? `${ROLE_NAMES[state.principal.role]}: ${state.principal.name} \u00b7 Blanket Run` : "Blanket Run";
}

function signedOutView() {
  view().replaceChildren(el("div", { class: "empty" }, "Enter an access code above to start."));
}

function signOut(message) {
  sessionStorage.removeItem(SESSION_KEY);
  Object.assign(state, { principal: null, token: null, role: null, actor: null, tab: "open", data: null, lastSync: null });
  refreshSeq += 1;
  activity.length = 0;
  closeDrawer();
  hideLoadError();
  showSession();
  firstPaint = true;
  signedOutView();
  if (message) notify(message, "error");
  document.getElementById("code").focus();
}

async function enter(principal, token) {
  Object.assign(state, { principal, token, role: principal.role, actor: principal.id, tab: "open", data: null });
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({ principal, token }));
  showSession();
  firstPaint = true;
  view().replaceChildren(el("div", { class: "skeleton" }), el("div", { class: "skeleton" }));
  try {
    state.directory = await read("directory");
  } catch (err) {
    if (err.status === 401) return;
    notify("Could not reach the server. Reload to try again.", "error");
  }
  await refresh();
  const title = document.getElementById("view-title");
  if (title) title.focus({ preventScroll: true });
}

async function signIn(event) {
  event.preventDefault();
  const input = document.getElementById("code");
  const button = document.getElementById("login-btn");
  if (button.dataset.busy) return;
  setBusy(button, true);
  try {
    const res = await fetch(API, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ action: "login", code: input.value.trim() }) });
    const body = await res.json().catch(() => ({}));
    input.value = "";
    if (res.status !== 200) return notify(body.message || "That access code is not valid.", "error");
    await enter(body.principal, body.token);
  } catch (err) {
    notify("Could not reach the server.", "error");
  } finally {
    setBusy(button, false);
  }
}

// ---------------------------------------------------------------- try a restricted action
function buildProbe() {
  const note = el("p", { class: "meta", id: "probe-result" }, "Nothing sent yet.");
  const bundle = el("input", { placeholder: "bundle id", maxlength: "64", "aria-label": "Bundle id to try releasing" });
  const matrix = el("div", { id: "probe-matrix" });
  const buttons = PROBES.map(([label, action, payload]) => {
    const button = el("button", { type: "button", class: "ghost" }, label);
    onPress(button, async () => {
      setBusy(button, true);
      try {
        const result = await probeOnce(action, payload(bundle.value.trim()));
        if (result.status === 401) return signOut("Your session ended. Sign in again.");
        note.textContent = verdictText(result);
        note.className = `meta ${result.authz && result.authz.allowed ? "ok" : "bad"}`;
        announce(note.textContent, false);
      } catch (err) {
        note.textContent = "Not confirmed yet. Check your connection and try again.";
        note.className = "meta bad";
      } finally {
        setBusy(button, false);
      }
    });
    return button;
  });
  const every = el("button", { type: "button", class: "secondary" }, "Check every action");
  onPress(every, async () => {
    setBusy(every, true);
    const rows = [];
    try {
      for (const [label, action, payload] of [...PROBES, ...MORE_PROBES]) {
        const result = await probeOnce(action, payload(bundle.value.trim()));
        if (result.status === 401) return signOut("Your session ended. Sign in again.");
        rows.push(explorerRow(label, result));
      }
      matrix.replaceChildren(explorerTable(rows));
      announce(`Checked ${rows.length} actions. Nothing was changed.`, false);
    } catch (err) {
      note.textContent = "Not confirmed yet. Check your connection and try again.";
      note.className = "meta bad";
    } finally {
      setBusy(every, false);
    }
  });
  return el("section", { class: "card" }, el("h2", {}, "Try a restricted action"),
    el("div", { class: "meta" }, "Shows what the Cedar policies decide for your sign-in. These test requests never change data."),
    el("div", { class: "actions" }, buttons, bundle, every), note, matrix);
}

// ---------------------------------------------------------------- start
function start() {
  document.getElementById("login").addEventListener("submit", signIn);
  document.getElementById("logout").addEventListener("click", () => signOut());
  document.getElementById("cedar-btn").addEventListener("click", () => (document.getElementById("drawer").hidden ? openDrawer() : closeDrawer()));
  document.getElementById("drawer-close").addEventListener("click", closeDrawer);
  const refreshButton = document.getElementById("refresh-btn");
  onPress(refreshButton, async () => {
    setBusy(refreshButton, true);
    await refresh();
    setBusy(refreshButton, false);
  });
  const live = document.getElementById("live-btn");
  live.addEventListener("click", () => {
    state.live = !state.live;
    live.setAttribute("aria-pressed", String(state.live));
    live.textContent = state.live ? "Live: on" : "Live: off";
  });
  renderDrawer();
  const saved = sessionStorage.getItem(SESSION_KEY);
  if (saved) {
    try {
      const { principal, token } = JSON.parse(saved);
      if (principal && token) return void enter(principal, token);
    } catch (err) {
      sessionStorage.removeItem(SESSION_KEY);
    }
  }
  showSession();
  signedOutView();
}

start();
