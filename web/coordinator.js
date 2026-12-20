"use strict";
/* Coordinator: see what needs attention, confirm allocations, trust the numbers. */

const PROPOSALS_SHOWN = 12;
const allocationRuns = new Map(); // allocation -> times confirmed, so a repeat of the same allocation is a new action
const coordinatorUi = { showAll: false };

const CoordinatorView = {
  async load() {
    const [exceptions, proposals, conservation, directory] = await Promise.all([
      read("exceptions"), read("proposals"), read("conservation"), read("directory")]);
    state.directory = directory;
    return { exceptions, proposals, conservation };
  },

  nameOf(kind, id) {
    const found = state.directory[kind].find((x) => x.id === id);
    return found ? found.name : id;
  },

  items(data) {
    const { exceptions, proposals, conservation } = data;
    const items = [headingItem("title", "Needs your attention", "h1")];
    if (!exceptions.count) items.push(emptyItem("exceptions-empty", "No open exceptions."));
    exceptions.exceptions.forEach((e) => items.push({ key: `exception:${e.id}`, sig: JSON.stringify(e), build: () => this.exceptionCard(e) }));
    items.push(headingItem("h-check", "Quantities check"),
      { key: "check", sig: JSON.stringify([conservation.ok, conservation.lots.length, conservation.requests.length, conservation.bundles.length, conservation.problems]), build: () => this.checkPanel(conservation) },
      headingItem("h-proposals", "Suggested allocations"));
    if (!proposals.count) items.push(emptyItem("proposals-empty", "Nothing to allocate right now."));
    const shown = coordinatorUi.showAll ? proposals.proposals : proposals.proposals.slice(0, PROPOSALS_SHOWN);
    const seen = new Map();
    shown.forEach((p) => {
      const base = `${p.requestId}:${p.pointId}:${p.lotId}:${p.quantity}`;
      const ordinal = (seen.get(base) || 0) + 1; // two identical suggestions are two different cards
      seen.set(base, ordinal);
      items.push({ key: `proposal:${base}#${ordinal}`, sig: JSON.stringify(p), build: () => this.proposalCard(p, base, ordinal) });
    });
    if (proposals.count > PROPOSALS_SHOWN) {
      items.push({
        key: "show-more", sig: `${coordinatorUi.showAll}|${proposals.count}`,
        build: () => {
          const more = el("button", { type: "button", class: "secondary", "data-fid": "show-more" },
            coordinatorUi.showAll ? `Show only the first ${PROPOSALS_SHOWN}` : `Show all ${proposals.count} suggestions`);
          more.addEventListener("click", () => { coordinatorUi.showAll = !coordinatorUi.showAll; repaint(); });
          return more;
        },
      });
    }
    return items;
  },

  checkPanel(c) {
    if (c.ok) {
      return el("div", { class: "panel-ok" },
        `All quantities balance (${plural(c.lots.length, "lot", "lots")}, ${plural(c.requests.length, "request", "requests")}, ${plural(c.bundles.length, "bundle", "bundles")}).`);
    }
    return el("div", { class: "panel-bad" }, "Mismatch: ", c.problems.slice(0, 5).join("; "));
  },

  proposalCard(p, base, ordinal) {
    const confirm = el("button", { type: "button", "data-fid": `alloc:${base}#${ordinal}` }, `Confirm ${p.quantity}`);
    onPress(confirm, () => {
      const times = allocationRuns.get(base) || 0;
      run({
        // One key per card and per repeat: a retry re-sends it, a later identical allocation gets a new one.
        intent: `alloc:${base}#${ordinal}:run${times}`, action: "allocate", button: confirm, success: "Bundle created",
        payload: { pointId: p.pointId, lotId: p.lotId, shelterId: p.shelterId, requestId: p.requestId, quantity: p.quantity },
        onOk: () => allocationRuns.set(base, times + 1),
      });
    });
    const title = `${p.quantity} from ${this.nameOf("points", p.pointId)} to ${this.nameOf("shelters", p.shelterId)}`;
    return el("article", { class: "card" }, el("h3", {}, title), this.routeSketch(p), el("div", { class: "meta" }, p.reason), el("div", { class: "actions" }, confirm));
  },

  /** A small schematic of the two places and the distance between them, drawn from the directory's lat/lon. */
  routeSketch(p) {
    const from = state.directory.points.find((x) => x.id === p.pointId);
    const to = state.directory.shelters.find((x) => x.id === p.shelterId);
    if (!from || !to || [from.lat, from.lon, to.lat, to.lon].some((n) => typeof n !== "number")) return null;
    const W = 280, H = 64, PAD = 18;
    const k = Math.cos(((from.lat + to.lat) / 2) * Math.PI / 180); // keep east-west distances honest at this latitude
    const dx = (to.lon - from.lon) * k, dy = to.lat - from.lat;
    const span = Math.max(Math.abs(dx), Math.abs(dy), 1e-9);
    const scale = Math.min((W - 2 * PAD) / Math.max(Math.abs(dx), 1e-9), (H - 2 * PAD) / Math.max(Math.abs(dy), 1e-9), (W - 2 * PAD) / span);
    const cx = W / 2, cy = H / 2;
    const ax = cx - (dx * scale) / 2, ay = cy + (dy * scale) / 2, bx = cx + (dx * scale) / 2, by = cy - (dy * scale) / 2;
    const near = Math.abs(dx) < 1e-6 && Math.abs(dy) < 1e-6;
    const svg = (tag, attrs) => { const n = document.createElementNS("http://www.w3.org/2000/svg", tag); Object.entries(attrs).forEach(([a, v]) => n.setAttribute(a, String(v))); return n; };
    const km = typeof p.distanceKm === "number" ? `${p.distanceKm} km` : "distance unknown";
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "route-sketch", role: "img", "aria-label": `${from.name} to ${to.name}, ${km}. Schematic, not to a map scale.` });
    root.append(svg("line", { x1: ax, y1: ay, x2: bx, y2: by, class: "rs-line" }), svg("circle", { cx: ax, cy: ay, r: 6, class: "rs-from" }), svg("circle", { cx: near ? bx + 14 : bx, cy: by, r: 6, class: "rs-to" }));
    return el("div", { class: "route-sketch-wrap" }, root, el("span", { class: "meta" }, `${km} apart (schematic)`));
  },

  exceptionCard(e) {
    const dissolves = (e.options || []).filter((o) => o.action === "dissolve").map((o) => {
      const button = el("button", { type: "button", class: "secondary", "data-fid": `dissolve:${o.bundleId}` }, o.label);
      onPress(button, async () => {
        const reason = await askDialog({
          title: "Dissolve this bundle?", description: o.label, label: "Reason for the record",
          initial: "Coordinator reconsidered after demand change", confirmText: "Dissolve",
        });
        if (!reason) return;
        run({
          intent: `dissolve:${o.bundleId}:${reason}`, action: "dissolve", payload: { bundleId: o.bundleId, reason },
          button, success: "Bundle dissolved. Stock returned.",
        });
      });
      return button;
    });
    const resolve = el("button", { type: "button", "data-fid": `resolve:${e.id}` }, "Resolve");
    onPress(resolve, async () => {
      const note = await askDialog({ title: "Resolve this exception", description: e.summary, label: "Note for the record", confirmText: "Resolve" });
      if (!note) return;
      run({ intent: `resolve:${e.id}:${note}`, action: "resolveException", payload: { exceptionId: e.id, note }, button: resolve, success: "Resolved" });
    });
    const others = (e.options || []).filter((o) => o.action !== "dissolve");
    return el("article", { class: "card" },
      el("h3", {}, e.summary, " ", el("span", { class: `pill ${e.severity === "HIGH" ? "bad" : "warn"}` }, String(e.severity).toLowerCase())),
      others.length ? el("ul", { class: "options" }, others.map((o) => el("li", {}, o.label))) : null,
      el("div", { class: "actions" }, dissolves, resolve));
  },
};
