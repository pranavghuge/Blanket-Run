"use strict";
/* Talking to the server. The page only ever identifies the user by the signed token in the
   authorization header: it never sends a role or a user id. */

const API = window.BLANKET_API || "/api";
const SESSION_KEY = "blanketRunSession";
const state = {
  principal: null, token: null, role: null, actor: null,
  tab: "open", directory: { points: [], shelters: [] }, data: null,
  live: true, pending: 0, lastSync: null,
};

// ---------------------------------------------------------------- Cedar decisions
/** "Cedar Allow policy-a,policy-b" -> {engine, decision, allowed, policies}. The policy list can be missing. */
function parseAuthz(header) {
  if (!header) return null;
  const [engine, decision, list] = header.trim().split(/\s+/);
  return { engine, decision, allowed: decision === "Allow", policies: list ? list.split(",").filter(Boolean) : [] };
}
function authzText(authz) {
  if (!authz) return "Cedar decision not visible to this page";
  const verdict = authz.allowed ? "allowed" : "denied";
  if (authz.policies.length) return `${authz.engine} ${verdict}: ${authz.policies.join(", ")}`;
  return authz.allowed ? `${authz.engine} allowed` : `${authz.engine} denied: no policy permits this`;
}

// What each policy in policies/blanket_run.cedar means, for people.
const POLICY_NOTES = {
  "forbid-privileged-actions-unless-coordinator": "Only coordinators may create places, allocate, dissolve, resolve exceptions or see proposals. This rule overrides any permit.",
  "forbid-volunteer-stock-and-request-changes": "Volunteers can never receive, quarantine or adjust stock, or create or edit requests.",
  "coordinator-platform-actions": "Coordinators may run platform-wide actions: allocate, dissolve, resolve exceptions, create points and shelters, and read exceptions, the quantities check, trace and proposals.",
  "coordinator-stock-and-requests": "Coordinators may manage stock and requests for any collection point or shelter.",
  "coordinator-bundle-operations": "Coordinators may release, pick up, hand off, deliver or view any bundle.",
  "volunteer-browse": "Volunteers may read the directory, open pickups and their own run.",
  "volunteer-view-and-claim-bundle": "Volunteers may view and claim any bundle. The database, not this rule, decides who wins a race.",
  "volunteer-release-own-claim": "A volunteer may release only the bundle they currently hold.",
  "volunteer-release-already-released": "A volunteer who held a bundle earlier may repeat a release once it is unheld, so they get a conflict instead of a denial.",
  "volunteer-pickup-own-or-former-claim": "A volunteer may confirm pickup on a bundle they hold or held. The app then answers, or reports that it was taken over.",
  "volunteer-handoff-own-claim": "A volunteer may report 'can't continue' or confirm delivery only for the bundle they hold.",
  "point-staff-browse": "Collection-point staff may read the directory, open bundles, exceptions, the quantities check and trace.",
  "point-staff-own-point": "Collection-point staff may receive and view stock only at their own point.",
  "point-staff-own-lots": "Collection-point staff may quarantine or adjust only lots at their own point.",
  "point-staff-pickup-at-own-point": "Collection-point staff may confirm pickup only for bundles at their own point.",
  "point-staff-view-bundle-at-own-point": "Collection-point staff may view only bundles at their own point.",
  "shelter-staff-browse": "Shelter staff may read the directory and open bundles.",
  "shelter-staff-own-shelter": "Shelter staff may create requests, and view requests and history, only for their own shelter.",
  "shelter-staff-own-request": "Shelter staff may edit only their own shelter's requests.",
  "shelter-staff-own-deliveries": "Shelter staff may confirm receipt only for bundles going to their own shelter.",
  "shelter-staff-view-own-bundle": "Shelter staff may view only bundles addressed to their own shelter.",
};
const DEFAULT_DENY_NOTE = "Cedar denies by default: no policy permits this sign-in to do this to this resource.";

// ---------------------------------------------------------------- activity log (shown in the Cedar log drawer)
const activity = [];
function logActivity(entry) {
  activity.unshift({ at: new Date(), ...entry });
  if (activity.length > 60) activity.pop();
  document.dispatchEvent(new CustomEvent("activity"));
}

// ---------------------------------------------------------------- raw call
async function call(action, payload, key) {
  const body = { action, payload: payload || {}, traceId: newKey().slice(0, 36) };
  if (key) body.idempotencyKey = key;
  const headers = { "content-type": "application/json" };
  if (state.token) headers.authorization = `Bearer ${state.token}`;
  const res = await fetch(API, { method: "POST", headers, body: JSON.stringify(body) });
  let parsed = {};
  try { parsed = await res.json(); } catch (err) { parsed = {}; }
  return { status: res.status, body: parsed, authz: parseAuthz(res.headers.get("x-authz")) };
}

/** Load data. Throws on any non-200 so the caller can show a retry. A 401 signs the user out. */
async function read(action, payload) {
  const result = await call(action, payload);
  if (result.status === 401) {
    signOut("Your session ended. Sign in again.");
    throw Object.assign(new Error("Signed out"), { status: 401 });
  }
  if (result.status !== 200) {
    logActivity({ action, status: result.status, authz: result.authz, note: result.body.message });
    throw Object.assign(new Error(result.body.message || "Could not load"), { status: result.status });
  }
  return result.body;
}

// ---------------------------------------------------------------- changes
const intents = new Map(); // intent name -> idempotency key, kept until the server gives a final answer

/**
 * Run one change. Shows a pending state on `button`, then reports only what the server confirmed.
 * A retry of the same intent re-sends the same idempotency key, so a lost reply can never repeat the action.
 * options: {intent, action, payload, button, success, onOk, refresh}
 * Returns {kind: ok | conflict | denied | unauth | retry | error, body, authz}.
 */
async function run(options) {
  if (!intents.has(options.intent)) intents.set(options.intent, newKey());
  const key = intents.get(options.intent);
  setBusy(options.button, true);
  state.pending += 1;
  try {
    let result;
    try {
      result = await call(options.action, options.payload, key);
    } catch (err) {
      return notConfirmed(options, null);
    }
    return conclude(options, result);
  } finally {
    setBusy(options.button, false);
    state.pending -= 1;
  }
}

function notConfirmed(options, authz) {
  logActivity({ action: options.action, status: 0, authz, note: "not confirmed" });
  notify("Not confirmed yet. Check your connection, then retry.", "error", { retry: () => run(options) });
  return { kind: "retry" };
}

function conclude(options, result) {
  const { status, body, authz } = result;
  logActivity({ action: options.action, status, authz, note: body.message });
  if (status === 401) {
    signOut("Your session ended. Sign in again.");
    return { kind: "unauth" };
  }
  if (status === 429 || status >= 500) return notConfirmed(options, authz);
  intents.delete(options.intent); // a final answer: the next attempt is a new action
  if (status >= 200 && status < 300) {
    const text = typeof options.success === "function" ? options.success(body) : options.success || "Done";
    notify(text, "success", { authz });
    if (options.onOk) options.onOk(body);
    // The user's own action is done: release focus from the card's fields so the card can show its new state.
    const card = options.button && options.button.closest("[data-key]");
    const focused = document.activeElement;
    if (card && focused && focused !== options.button && card.contains(focused) && focused.matches("input, textarea, select")) focused.blur();
    if (options.refresh !== false) refreshNow();
    return { kind: "ok", body, authz };
  }
  if (status === 403) {
    notify(body.message || "Not allowed.", "error", { authz });
    return { kind: "denied", body, authz };
  }
  if (status === 409) {
    notify(body.message || "That just changed.", "conflict", { authz });
    refreshNow(); // show what the server now holds; typed values are kept
    return { kind: "conflict", body, authz };
  }
  notify(body.message || "That did not work.", "error", { authz });
  return { kind: "error", body, authz };
}
