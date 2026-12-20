"use strict";
/* Volunteer: find an open bundle, claim it, collect it, hand it over. */

const VolunteerView = {
  async load() {
    const [open, mine] = await Promise.all([read("openBundles"), read("myRun")]);
    return { open, mine };
  },

  items(data) {
    const mine = data.mine.bundles.filter((b) => b.status !== "CANCELLED");
    const open = data.open.bundles;
    const items = [headingItem("title", "Volunteer pickups", "h1"), this.tabs(open.length, mine.length)];
    return items.concat(state.tab === "run" ? this.runItems(mine) : this.openItems(data.open, open));
  },

  tabs(openCount, runCount) {
    const names = { open: `Open pickups (${openCount})`, run: `My run (${runCount})` };
    return {
      key: "tabs", sig: `${state.tab}|${openCount}|${runCount}`,
      build: () => el("div", { class: "tabs" }, ["open", "run"].map((tab) => el("button", {
        type: "button", class: "tab", "aria-pressed": String(state.tab === tab), "data-fid": `tab:${tab}`,
        onclick: () => { state.tab = tab; repaint(); refreshNow(); },
      }, names[tab]))),
    };
  },

  openItems(list, bundles) {
    if (!bundles.length) return [emptyItem("open-empty", "No open pickups. Check back or ask your coordinator.")];
    const items = [{
      key: "asof", sig: list.asOf,
      build: () => el("p", { class: "meta" }, `List as of ${new Date(list.asOf).toLocaleTimeString()}. A claim always re-checks.`),
    }];
    const days = [...new Set(bundles.map((b) => b.neededBy))];
    for (const day of days) {
      const group = bundles.filter((b) => b.neededBy === day);
      items.push({
        key: `banner:${day}`, sig: `${day}|${group.length}`,
        build: () => el("div", { class: "banner" }, `Needed by ${dayLabel(day)} \u00b7 ${group.length} open`),
      });
      group.forEach((b) => items.push({ key: `open:${b.id}`, sig: JSON.stringify(b), build: () => this.openCard(b) }));
    }
    return items;
  },

  openCard(b) {
    const claim = el("button", { type: "button", "data-fid": `claim:${b.id}` }, "Claim this bundle");
    onPress(claim, () => run({
      intent: `claim:${b.id}`, action: "claim", payload: { bundleId: b.id }, button: claim,
      success: (r) => `Reserved until ${timeLabel(r.reservedUntil)}`,
      onOk: () => { state.tab = "run"; },
    }));
    return bundleCard(b, [claim]);
  },

  runItems(mine) {
    if (!mine.length) return [emptyItem("run-empty", "Nothing claimed yet. Pick a bundle from Open pickups.")];
    return mine.map((b) => ({ key: `run:${b.id}`, sig: JSON.stringify(b), build: () => this.runCard(b) }));
  },

  runCard(b) {
    const actions = [];
    if (b.status === "RESERVED") {
      const units = numberInput(b.qty, 0, b.qty, "units");
      const pickup = el("button", { type: "button", "data-fid": `pickup:${b.id}` }, "Confirm pickup");
      onPress(pickup, () => run({
        intent: `pickup:${b.id}:${units.value}`, action: "confirmPickup",
        payload: { bundleId: b.id, actualQty: Number(units.value) }, button: pickup,
        success: (r) => (r.missing ? `${plural(r.missing, "unit", "units")} missing. Coordinator notified.` : "Picked up"),
      }));
      const release = el("button", { type: "button", class: "secondary", "data-fid": `release:${b.id}` }, "Release");
      onPress(release, () => run({
        intent: `release:${b.id}`, action: "release", payload: { bundleId: b.id }, button: release, success: "Released",
      }));
      actions.push(field("Units collected", units), pickup, release);
    }
    if (b.status === "PICKED_UP") {
      const stuck = el("button", { type: "button", class: "secondary", "data-fid": `stuck:${b.id}` }, "I can't continue");
      onPress(stuck, async () => {
        const reason = await askDialog({
          title: "I can't continue",
          description: `${itemLabel(b)} to ${b.toName}. The coordinator decides what happens next.`,
          label: "What went wrong?", confirmText: "Tell the coordinator",
        });
        if (!reason) return;
        run({
          intent: `blocked:${b.id}:${reason}`, action: "cannotContinue", payload: { bundleId: b.id, reason },
          button: stuck, success: "Coordinator will decide",
        });
      });
      actions.push(el("span", { class: "meta" }, "Goods are with you."), stuck);
    }
    return bundleCard(b, actions);
  },
};
