"use strict";
/* Blanket Run web app. No framework, no build step. All text goes in as text nodes (never HTML). */

const API = window.BLANKET_API || "/api";
const SESSION_KEY = "blanketRunSession";
const state = { role: null, actor: null, principal: null, token: null, tab: "open", point: null, directory: { points: [], shelters: [] } };
const pendingKeys = new Map();

// ---------------------------------------------------------------- tiny DOM helper
function el(tag, props, ...kids) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (name === "class") node.className = value;
    else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(name, value === true ? "" : value);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

const view = () => document.getElementById("view");
const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k-${Date.now()}-${Math.random().toString(16).slice(2)}`);

function toast(message, kind) {
  const box = document.getElementById("toast");
  box.textContent = message;
  box.className = `show ${kind || "success"}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { box.className = ""; }, 5000);
}

// ---------------------------------------------------------------- API
// The server decides who you are from the signed session token. The page never sends a role or actor id.
async function call(action, payload, key) {
  const body = { action, payload: payload || {}, traceId: newKey().slice(0, 36) };
  if (key) body.idempotencyKey = key;
  const headers = { "content-type": "application/json" };
  if (state.token) headers.authorization = `Bearer ${state.token}`;
  const res = await fetch(API, { method: "POST", headers, body: JSON.stringify(body) });
  const result = { status: res.status, body: await res.json(), authz: res.headers.get("x-authz") };
  if (res.status === 401 && state.token && action !== "login") {
    signOut();
    toast("Your session ended. Sign in again.", "error");
  }
  return result;
}

/** "Cedar Allow policy-name" -> "Cedar allowed: policy-name" for people. */
function authzNote(result) {
  if (!result.authz) return "";
  const [engine, decision, policies] = result.authz.split(" ");
  return ` (${engine} ${decision === "Allow" ? "allowed" : "denied"}${policies ? `: ${policies}` : ""})`;
}

/** Run one change. Success is shown only after the server confirms. A retry reuses the same key. */
async function act(name, action, payload, success) {
  if (!pendingKeys.has(name)) pendingKeys.set(name, newKey());
  let result;
  try {
    result = await call(action, payload, pendingKeys.get(name));
  } catch (err) {
    toast("Not confirmed yet. Tap again to retry the same request.", "error");
    return null;
  }
  if (result.status === 429 || result.status >= 500) {
    toast("Not confirmed yet. Tap again to retry the same request.", "error");
    return null;
  }
  pendingKeys.delete(name);
  if (result.status >= 200 && result.status < 300) {
    toast((typeof success === "function" ? success(result.body) : success || "Done") + authzNote(result), "success");
    return result.body;
  }
  toast((result.body.message || "That did not work.") + (result.status === 403 ? authzNote(result) : ""),
    result.status === 409 ? "conflict" : "error");
  return { error: result.body };
}

async function read(action, payload) {
  const result = await call(action, payload);
  if (result.status !== 200) throw new Error(result.body.message || "Could not load");
  return result.body;
}

// ---------------------------------------------------------------- formatting
const NAMES = { BLANKET: "blankets", JACKET: "jackets" };
function itemLabel(b) {
  const size = b.sizeBand && b.sizeBand !== "NA" ? `${b.sizeBand.toLowerCase()} ` : "";
  return `${b.qty} ${size}${NAMES[b.category] || b.category}`;
}
function dayLabel(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}
function timeLabel(epoch) {
  return new Date(epoch * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
function statusPill(status) {
  const kind = { DELIVERED: "ok", RESERVED: "warn", PICKED_UP: "warn", BLOCKED: "bad", DELIVERED_PARTIAL: "bad" }[status] || "";
  return el("span", { class: `pill ${kind}` }, status.replace("_", " ").toLowerCase());
}
function field(label, input) {
  return el("label", { class: "field" }, label, input);
}
function numberInput(value, min, max) {
  return el("input", { type: "number", inputmode: "numeric", min: min ?? 0, max, value });
}
function busy(button, task) {
  button.disabled = true;
  return task().finally(() => { button.disabled = false; });
}
function loading() {
  view().replaceChildren(el("div", { class: "skeleton" }), el("div", { class: "skeleton" }));
}
function empty(message) {
  return el("div", { class: "empty" }, message);
}

// ---------------------------------------------------------------- volunteer
function bundleCard(b, actions) {
  return el("article", { class: "card" },
    el("h3", {}, itemLabel(b), " ", statusPill(b.status)),
    el("div", { class: "route" },
      el("div", {}, el("small", {}, "From"), b.fromName, el("small", {}, b.fromLocality)),
      el("span", { class: "arrow", "aria-hidden": "true" }, "\u2192"),
      el("div", {}, el("small", {}, "To"), b.toName, el("small", {}, b.toLocality))),
    el("div", { class: "meta" }, `Needed by ${dayLabel(b.neededBy)}`, b.reservedUntil ? ` \u00b7 hold until ${timeLabel(b.reservedUntil)}` : ""),
    b.fromAddress ? el("div", { class: "meta" }, `Pick up: ${b.fromAddress} \u00b7 Drop off: ${b.toAddress}`) : null,
    actions ? el("div", { class: "actions" }, actions) : null);
}

async function volunteerView() {
  const tabs = el("div", { class: "tabs" },
    ["open", "run"].map((tab) => el("button", {
      class: "tab", "aria-pressed": String(state.tab === tab),
      onclick: () => { state.tab = tab; render(); },
    }, tab === "open" ? "Open pickups" : "My run")));
  if (state.tab === "run") return [tabs, await myRun()];
  const data = await read("openBundles");
  if (!data.bundles.length) return [tabs, empty("No open pickups. Check back or ask your coordinator.")];
  const groups = new Map();
  data.bundles.forEach((b) => groups.set(b.neededBy, [...(groups.get(b.neededBy) || []), b]));
  const out = [tabs, el("p", { class: "meta" }, `List as of ${new Date(data.asOf).toLocaleTimeString()}. A claim always re-checks.`)];
  for (const [day, items] of groups) {
    out.push(el("div", { class: "banner" }, `Needed by ${dayLabel(day)} \u00b7 ${items.length} open`));
    items.forEach((b) => {
      const claim = el("button", {}, "Claim this bundle");
      claim.addEventListener("click", () => busy(claim, async () => {
        const done = await act(`claim:${b.id}`, "claim", { bundleId: b.id }, (r) => `Reserved until ${timeLabel(r.reservedUntil)}`);
        if (done && !done.error) state.tab = "run";
        if (done) render();
      }));
      out.push(bundleCard(b, [claim]));
    });
  }
  return out;
}

async function myRun() {
  const data = await read("myRun");
  const active = data.bundles.filter((b) => b.status !== "CANCELLED");
  if (!active.length) return empty("Nothing claimed yet. Pick a bundle from Open pickups.");
  return active.map((b) => {
    const actions = [];
    if (b.status === "RESERVED") {
      const qty = numberInput(b.qty, 0, b.qty);
      const pickup = el("button", {}, "Confirm pickup");
      pickup.addEventListener("click", () => busy(pickup, async () => {
        const done = await act(`pickup:${b.id}`, "confirmPickup", { bundleId: b.id, actualQty: Number(qty.value) },
          (r) => (r.missing ? `${r.missing} units missing. Coordinator notified.` : "Picked up"));
        if (done) render();
      }));
      const release = el("button", { class: "secondary" }, "Release");
      release.addEventListener("click", () => busy(release, async () => {
        if (await act(`release:${b.id}`, "release", { bundleId: b.id }, "Released")) render();
      }));
      actions.push(field("Units collected", qty), pickup, release);
    }
    if (b.status === "PICKED_UP") {
      const stuck = el("button", { class: "secondary" }, "I can't continue");
      stuck.addEventListener("click", () => busy(stuck, async () => {
        const reason = window.prompt("What went wrong?");
        if (reason && await act(`blocked:${b.id}`, "cannotContinue", { bundleId: b.id, reason }, "Coordinator will decide")) render();
      }));
      actions.push(el("span", { class: "meta" }, "Goods are with you."), stuck);
    }
    return bundleCard(b, actions);
  });
}

// ---------------------------------------------------------------- operator
function lotRow(lot) {
  return el("tr", {}, el("td", {}, `${lot.lotId} (${lot.category.toLowerCase()}, grade ${lot.grade})`),
    [lot.received, lot.unbundled, lot.bundledAtPoint, lot.inTransit, lot.delivered, lot.quarantined, lot.missing]
      .map((n) => el("td", {}, n)));
}

async function operatorView() {
  const own = state.principal && state.principal.scope && state.principal.scope.pointId;
  const points = state.directory.points.filter((p) => p.id === own);  // staff see only their own collection point
  if (!points.length) return empty("No collection point is linked to this sign-in.");
  if (!state.point || !points.some((p) => p.id === state.point)) state.point = points[0].id;
  const pick = el("select", { onchange: (e) => { state.point = e.target.value; render(); } },
    points.map((p) => el("option", { value: p.id, selected: p.id === state.point }, `${p.name} (${p.locality})`)));
  const data = await read("stock", { pointId: state.point });
  const table = el("table", {},
    el("tr", {}, ["Lot", "Received", "Not bundled", "Bundled here", "In transit", "Delivered", "Quarantined", "Missing"].map((h) => el("th", {}, h))),
    data.lots.map(lotRow));
  const lotId = el("input", { value: "", placeholder: "e.g. L-100", maxlength: 64 });
  const category = el("select", {}, ["BLANKET", "JACKET"].map((c) => el("option", { value: c }, c.toLowerCase())));
  const size = el("select", {}, ["ADULT", "CHILD"].map((c) => el("option", { value: c }, c.toLowerCase())));
  const grade = el("select", {}, ["A", "B"].map((g) => el("option", { value: g }, `Grade ${g}`)));
  const qty = numberInput(10, 1);
  const receive = el("button", {}, "Receive");
  receive.addEventListener("click", () => busy(receive, async () => {
    const payload = { pointId: state.point, lotId: lotId.value.trim(), category: category.value, grade: grade.value, quantity: Number(qty.value) };
    if (category.value === "JACKET") payload.sizeBand = size.value;
    if (await act(`receive:${payload.lotId}:${payload.quantity}`, "receive", payload, "Stock recorded")) render();
  }));
  const lotSelect = el("select", {}, data.lots.map((l) => el("option", { value: l.lotId }, l.lotId)));
  const amount = numberInput(1, 1);
  const reason = el("select", {}, ["WET", "DIRTY", "DAMAGED", "UNSUITABLE", "UNVERIFIED"].map((r) => el("option", { value: r }, r.toLowerCase())));
  const quarantine = el("button", { class: "secondary" }, "Quarantine");
  quarantine.addEventListener("click", () => busy(quarantine, async () => {
    if (await act(`quarantine:${lotSelect.value}:${amount.value}`, "quarantine",
      { pointId: state.point, lotId: lotSelect.value, quantity: Number(amount.value), reason: reason.value }, "Moved to quarantine")) render();
  }));
  const waiting = data.waiting.length
    ? data.waiting.map((w) => {
      const actual = numberInput(w.qty, 0, w.qty);
      const confirm = el("button", {}, "Confirm pickup");
      confirm.addEventListener("click", () => busy(confirm, async () => {
        if (w.status === "RESERVED" && await act(`oppickup:${w.bundleId}`, "confirmPickup",
          { bundleId: w.bundleId, actualQty: Number(actual.value) }, "Pickup recorded")) render();
      }));
      return el("article", { class: "card" }, el("h3", {}, `${w.qty} to ${w.toName} `, statusPill(w.status)),
        w.status === "RESERVED" ? el("div", { class: "actions" }, field("Units collected", actual), confirm)
          : el("div", { class: "meta" }, "Waiting for a volunteer"));
    })
    : empty("No bundles waiting at this point.");
  return [el("h1", {}, "Stock at your collection point"), field("Collection point", pick), table,
    el("h2", {}, "Record a donation"),
    el("div", { class: "actions" }, field("Lot id", lotId), field("Item", category), field("Size", size), field("Grade", grade), field("Quantity", qty), receive),
    el("h2", {}, "Set aside unusable items"),
    el("div", { class: "actions" }, field("Lot", lotSelect), field("Units", amount), field("Why", reason), quarantine),
    el("h2", {}, "Bundles waiting"), waiting];
}

// ---------------------------------------------------------------- shelter
async function shelterView() {
  if (!state.actor) return empty("No shelters yet.");
  const data = await read("shelterView", { shelterId: state.actor });
  const out = [el("h1", {}, `${data.shelter.name} \u00b7 ${data.shelter.locality}`), el("h2", {}, "Your requests")];
  if (!data.requests.length) out.push(empty("No requests yet. Create one below."));
  data.requests.forEach((r) => {
    const qty = numberInput(r.qtyRequested, 0);
    const save = el("button", {}, "Save request");
    save.addEventListener("click", () => busy(save, async () => {
      const done = await act(`edit:${r.id}:${r.version}:${qty.value}`, "editRequest",
        { shelterId: state.actor, requestId: r.id, version: r.version, quantity: Number(qty.value) },
        (b) => `Saved (v${b.version})`);
      if (done) render();
    }));
    const history = el("button", { class: "secondary" }, "Version history");
    const holder = el("div", {});
    history.addEventListener("click", () => busy(history, async () => {
      const h = await read("requestHistory", { shelterId: state.actor, requestId: r.id });
      holder.replaceChildren(el("ul", {}, h.versions.map((v) => el("li", {}, `v${v.version}: ${v.qtyRequested} requested \u00b7 ${v.actor} \u00b7 ${v.at}`))));
    }));
    out.push(el("article", { class: "card" },
      el("h3", {}, `${NAMES[r.category]} \u00b7 needed by ${dayLabel(r.neededBy)} `, statusPill(r.status), ` v${r.version}`),
      el("div", { class: "meta" }, `Requested ${r.qtyRequested} \u00b7 committed ${r.qtyCommitted} \u00b7 delivered ${r.qtyDelivered} \u00b7 still needed ${Math.max(r.outstanding, 0)}`),
      el("div", { class: "actions" }, field("Quantity", qty), save, history), holder));
  });
  const newQty = numberInput(20, 1);
  const newCategory = el("select", {}, ["BLANKET", "JACKET"].map((c) => el("option", { value: c }, c.toLowerCase())));
  const newSize = el("select", {}, ["ADULT", "CHILD"].map((c) => el("option", { value: c }, c.toLowerCase())));
  const urgency = el("select", {}, ["URGENT", "HIGH", "NORMAL"].map((u) => el("option", { value: u }, u.toLowerCase())));
  const when = el("input", { type: "date", value: new Date(Date.now() + 86400000).toISOString().slice(0, 10) });
  const create = el("button", {}, "Create request");
  create.addEventListener("click", () => busy(create, async () => {
    const payload = { shelterId: state.actor, requestId: `R${Date.now().toString(36)}`, category: newCategory.value,
      quantity: Number(newQty.value), urgency: urgency.value, neededBy: when.value };
    if (newCategory.value === "JACKET") payload.sizeBand = newSize.value;
    if (await act(`create:${payload.requestId}`, "createRequest", payload, "Request saved (v1)")) render();
  }));
  out.push(el("h2", {}, "New request"),
    el("div", { class: "actions" }, field("Item", newCategory), field("Jacket size", newSize), field("Quantity", newQty), field("Urgency", urgency), field("Needed by", when), create));
  out.push(el("h2", {}, "Incoming bundles"));
  if (!data.incoming.length) out.push(empty("Nothing on the way yet."));
  data.incoming.forEach((b) => {
    const delivered = numberInput(b.qtyPickedUp ?? b.qty, 0, b.qtyPickedUp ?? b.qty);
    const rejected = numberInput(0, 0, b.qtyPickedUp ?? b.qty);
    const confirm = el("button", {}, "Confirm receipt");
    confirm.addEventListener("click", () => busy(confirm, async () => {
      if (await act(`deliver:${b.id}`, "confirmDelivery", { bundleId: b.id, delivered: Number(delivered.value), rejected: Number(rejected.value) }, "Receipt recorded")) render();
    }));
    out.push(bundleCard(b, b.status === "PICKED_UP" ? [field("Received", delivered), field("Rejected", rejected), confirm] : null));
  });
  return out;
}

// ---------------------------------------------------------------- coordinator
function exceptionCard(e) {
  const buttons = (e.options || []).filter((o) => o.action === "dissolve").map((o) => {
    const b = el("button", { class: "secondary" }, o.label);
    b.addEventListener("click", () => busy(b, async () => {
      if (await act(`dissolve:${o.bundleId}`, "dissolve", { bundleId: o.bundleId, reason: "Coordinator reconsidered after demand change" }, "Bundle dissolved. Stock returned.")) render();
    }));
    return b;
  });
  const resolve = el("button", {}, "Resolve");
  resolve.addEventListener("click", () => busy(resolve, async () => {
    const note = window.prompt("Note for the record");
    if (note && await act(`resolve:${e.id}`, "resolveException", { exceptionId: e.id, note }, "Resolved")) render();
  }));
  return el("article", { class: "card" }, el("h3", {}, e.summary, " ", el("span", { class: `pill ${e.severity === "HIGH" ? "bad" : "warn"}` }, e.severity.toLowerCase())),
    el("ul", { class: "options" }, (e.options || []).filter((o) => o.action !== "dissolve").map((o) => el("li", {}, o.label))),
    el("div", { class: "actions" }, buttons, resolve));
}

async function coordinatorView() {
  const [exc, props, cons] = await Promise.all([read("exceptions"), read("proposals"), read("conservation")]);
  const out = [el("h1", {}, "Needs your attention")];
  out.push(exc.count ? exc.exceptions.map(exceptionCard) : empty("No open exceptions."));
  out.push(el("h2", {}, "Quantities check"),
    cons.ok ? el("div", { class: "panel-ok" }, `All quantities balance (${cons.lots.length} lots, ${cons.requests.length} requests, ${cons.bundles.length} bundles).`)
      : el("div", { class: "panel-bad" }, "Mismatch: ", cons.problems.slice(0, 5).join("; ")));
  out.push(el("h2", {}, "Suggested allocations"));
  if (!props.count) out.push(empty("Nothing to allocate right now."));
  props.proposals.slice(0, 12).forEach((p) => {
    const confirm = el("button", {}, `Confirm ${p.quantity}`);
    confirm.addEventListener("click", () => busy(confirm, async () => {
      const done = await act(`alloc:${p.requestId}:${p.lotId}:${p.quantity}:${Date.now()}`, "allocate",
        { pointId: p.pointId, lotId: p.lotId, shelterId: p.shelterId, requestId: p.requestId, quantity: p.quantity }, "Bundle created");
      if (done) render();
    }));
    out.push(el("article", { class: "card" }, el("h3", {}, `${p.quantity} from ${p.pointId} to ${p.shelterId}`), el("div", { class: "meta" }, p.reason), el("div", { class: "actions" }, confirm)));
  });
  return out;
}

// ---------------------------------------------------------------- shell
const VIEWS = { VOLUNTEER: volunteerView, OPERATOR: operatorView, SHELTER: shelterView, COORDINATOR: coordinatorView };

function authProbe() {
  const note = el("p", { class: "meta", id: "probe-result" }, "Nothing sent yet.");
  const bundle = el("input", { placeholder: "bundle id", maxlength: 64, "aria-label": "Bundle id to try releasing" });
  // Every probe carries a deliberately invalid field, so even a permitted request is refused by validation
  // after Cedar has decided, and nothing is ever changed.
  const probes = [
    ["Allocate stock", "allocate", () => ({ pointId: "CP-A", lotId: "L1", shelterId: "SH-1", requestId: "R1", quantity: 0 })],
    ["Receive stock at CP-B", "receive", () => ({ pointId: "CP-B", lotId: "L-probe", category: "BLANKET", grade: "A", quantity: 0 })],
    ["Edit SH-1's request", "editRequest", () => ({ shelterId: "SH-1", requestId: "R1", version: 1, quantity: -1 })],
    ["Release this bundle", "release", () => ({ bundleId: bundle.value.trim() || "B-none", reason: 123 })],
  ];
  const buttons = probes.map(([label, action, payload]) => {
    const button = el("button", { class: "ghost", type: "button" }, label);
    button.addEventListener("click", () => busy(button, async () => {
      const result = await call(action, payload(), `probe-${newKey()}`);
      const decision = result.authz ? result.authz.split(" ")[1] : "";
      note.textContent = result.status === 403
        ? `Denied by Cedar. ${result.body.message}${authzNote(result)}`
        : result.status === 401 ? "Sign in first."
        : `Permitted by Cedar${authzNote(result)}. The app then refused my deliberately empty request, so nothing changed.`;
      note.className = `meta ${decision === "Allow" ? "ok" : "bad"}`;
    }));
    return button;
  });
  return el("section", { class: "card" }, el("h3", {}, "Try a restricted action"),
    el("div", { class: "meta" }, "Shows what the Cedar policies decide for your sign-in. These test requests never change data."),
    el("div", { class: "actions" }, buttons, bundle), note);
}

async function render() {
  loading();
  try {
    if (!state.principal) return view().replaceChildren(empty("Enter an access code above to start."));
    view().replaceChildren(...[await VIEWS[state.role]()].flat(), authProbe());
  } catch (err) {
    const retry = el("button", { onclick: render }, "Try again");
    view().replaceChildren(el("div", { class: "panel-bad" }, err.message || "Could not load."), retry);
  }
}

function showSession() {
  const signedIn = Boolean(state.principal);
  document.getElementById("login").hidden = signedIn;
  document.getElementById("whoami").hidden = !signedIn;
  document.getElementById("who").textContent = signedIn ? `${state.principal.name} (${state.principal.role.toLowerCase()})` : "";
}

function signOut() {
  sessionStorage.removeItem(SESSION_KEY);
  Object.assign(state, { principal: null, token: null, role: null, actor: null, tab: "open", point: null });
  showSession();
  render();
}

async function enter(principal, token) {
  Object.assign(state, { principal, token, role: principal.role, actor: principal.id, tab: "open", point: null });
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({ principal, token }));
  showSession();
  try {
    state.directory = await read("directory");
  } catch (err) {
    toast("Could not reach the server. Reload to try again.", "error");
  }
  render();
}

async function start() {
  document.getElementById("logout").addEventListener("click", signOut);
  document.getElementById("login").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("code");
    const login = await fetch(API, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ action: "login", code: input.value.trim() }) }).catch(() => null);
    input.value = "";
    if (!login) return toast("Could not reach the server.", "error");
    const body = await login.json();
    if (login.status !== 200) return toast(body.message || "That access code is not valid.", "error");
    await enter(body.principal, body.token);
  });
  const saved = sessionStorage.getItem(SESSION_KEY);
  if (saved) {
    try {
      const { principal, token } = JSON.parse(saved);
      return await enter(principal, token);
    } catch (err) {
      sessionStorage.removeItem(SESSION_KEY);
    }
  }
  showSession();
  render();
}

start();
