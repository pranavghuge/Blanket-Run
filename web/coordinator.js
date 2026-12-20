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
    return el("article", { class: "card" }, el("h3", {}, title), el("div", { class: "meta" }, p.reason), el("div", { class: "actions" }, confirm));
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
