"use strict";
/* Cedar explorer: asks "what would Cedar decide for my sign-in?" for every action. Every probe carries
   deliberately invalid fields (negative or non-numeric quantities, non-string reasons), so Cedar decides first and a
   permitted request is then refused by validation with a 400. Nothing is ever changed. */

const NOT_AN_ID = "B-none";
const PROBES = [
  ["Allocate stock", "allocate", () => ({ pointId: "CP-A", lotId: "L1", shelterId: "SH-1", requestId: "R1", quantity: 0 })],
  ["Receive stock at CP-B", "receive", () => ({ pointId: "CP-B", lotId: "L-probe", category: "BLANKET", grade: "A", quantity: 0 })],
  ["Edit SH-1's request", "editRequest", () => ({ shelterId: "SH-1", requestId: "R1", version: 1, quantity: -1 })],
  ["Release this bundle", "release", (bundleId) => ({ bundleId: bundleId || NOT_AN_ID, reason: 123 })],
];
const MORE_PROBES = [
  ["Quarantine stock", "quarantine", () => ({ pointId: "CP-A", lotId: "L1", quantity: 0, reason: 123 })],
  ["Adjust stock", "adjust", () => ({ pointId: "CP-A", lotId: "L1", delta: "x", reason: 123 })],
  ["Create a request", "createRequest", () => ({ shelterId: "SH-1", requestId: "R-probe", category: "BLANKET", quantity: 0 })],
  ["Claim a bundle", "claim", () => ({ bundleId: NOT_AN_ID })],
  ["Confirm a pickup", "confirmPickup", () => ({ bundleId: NOT_AN_ID, actualQty: -1 })],
  ["Report can't continue", "cannotContinue", () => ({ bundleId: NOT_AN_ID, reason: 123 })],
  ["Confirm a receipt", "confirmDelivery", () => ({ bundleId: NOT_AN_ID, delivered: -1, rejected: -1 })],
  ["Dissolve a bundle", "dissolve", () => ({ bundleId: NOT_AN_ID, reason: 123 })],
  ["Resolve an exception", "resolveException", () => ({ exceptionId: NOT_AN_ID, note: 123 })],
];

async function probeOnce(action, payload) {
  const result = await call(action, payload, `probe-${newKey()}`);
  logActivity({ action: `try: ${action}`, status: result.status, authz: result.authz, note: result.body.message });
  return result;
}

function verdictText(result) {
  return result.status === 403
    ? `Denied by Cedar. ${result.body.message || ""} (${authzText(result.authz)})`
    : `Permitted by Cedar (${authzText(result.authz)}). The app then refused my deliberately empty request, so nothing changed.`;
}

/** One row per action: what Cedar decided and which policy said so. */
function explorerRow(label, result) {
  const authz = result.authz;
  const decision = !authz ? "No decision visible" : authz.allowed ? "Allowed" : "Denied";
  const policy = authz && authz.policies[0];
  return el("tr", {},
    el("th", { scope: "row" }, label),
    el("td", { class: authz && authz.allowed ? "ok" : "bad" }, decision),
    el("td", {}, policy ? (POLICY_NOTES[policy] || policy) : DEFAULT_DENY_NOTE));
}

function explorerTable(rows) {
  return el("div", { class: "table-wrap", role: "region", "aria-label": "Cedar decisions for every action", tabindex: "0" },
    el("table", {}, el("thead", {}, el("tr", {}, ["Action", "Cedar", "Why"].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, rows)));
}
