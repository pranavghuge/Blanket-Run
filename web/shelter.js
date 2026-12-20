"use strict";
/* Shelter staff: ask for what is needed, change it as things change, confirm what arrives. */

const histories = {}; // request id -> versions shown under its card

const ShelterView = {
  shelterId() {
    return (state.principal.scope && state.principal.scope.shelterId) || state.principal.id;
  },

  async load() {
    return read("shelterView", { shelterId: this.shelterId() });
  },

  items(data) {
    const items = [
      headingItem("title", `${data.shelter.name} \u00b7 ${data.shelter.locality}`, "h1"),
      headingItem("h-requests", "Your requests"),
    ];
    if (!data.requests.length) items.push(emptyItem("requests-empty", "No requests yet. Create one below."));
    data.requests.forEach((r) => items.push({
      key: `request:${r.id}`, sig: JSON.stringify([r, histories[r.id] || null]), build: () => this.requestCard(r),
    }));
    items.push(headingItem("h-new", "New request"), { key: "form-new", sig: "static", build: () => this.newRequestForm() },
      headingItem("h-incoming", "Incoming bundles"));
    if (!data.incoming.length) items.push(emptyItem("incoming-empty", "Nothing on the way yet."));
    data.incoming.forEach((b) => items.push({ key: `incoming:${b.id}`, sig: JSON.stringify(b), build: () => this.incomingCard(b) }));
    return items;
  },

  requestCard(r) {
    const qty = numberInput(r.qtyRequested, 0, undefined, "qty");
    const save = el("button", { type: "button", "data-fid": `save:${r.id}` }, "Save request");
    onPress(save, () => run({
      intent: `edit:${r.id}:${r.version}:${qty.value}`, action: "editRequest",
      payload: { shelterId: this.shelterId(), requestId: r.id, version: r.version, quantity: Number(qty.value) },
      button: save, success: (b) => `Saved (v${b.version})`,
    }));
    const history = el("button", { type: "button", class: "secondary", "aria-expanded": String(Boolean(histories[r.id])), "data-fid": `history:${r.id}` }, "Version history");
    onPress(history, async () => {
      if (histories[r.id]) {
        delete histories[r.id];
        return repaint();
      }
      setBusy(history, true);
      try {
        const h = await read("requestHistory", { shelterId: this.shelterId(), requestId: r.id });
        histories[r.id] = h.versions;
        repaint();
      } catch (err) {
        if (err.status !== 401) notify(err.message || "Could not load the history.", "error");
      } finally {
        setBusy(history, false);
      }
    });
    const versions = histories[r.id];
    return el("article", { class: "card" },
      el("h3", {}, `${NAMES[r.category] || r.category} \u00b7 needed by ${dayLabel(r.neededBy)} `, statusPill(r.status), ` v${r.version}`),
      el("div", { class: "meta" }, `Requested ${r.qtyRequested} \u00b7 committed ${r.qtyCommitted} \u00b7 delivered ${r.qtyDelivered} \u00b7 still needed ${Math.max(r.outstanding, 0)}`),
      qtyBar([
        { name: "delivered", value: r.qtyDelivered, tone: "done" },
        { name: "on the way", value: Math.max(r.qtyCommitted - r.qtyDelivered, 0), tone: "moving" },
        { name: "still needed", value: Math.max(r.outstanding, 0), tone: "wait" },
      ], `Request for ${r.qtyRequested}`),
      el("div", { class: "actions" }, field("Quantity", qty), save, history),
      versions ? el("ul", { class: "history" }, versions.map((v) => el("li", {},
        `v${v.version}: ${v.qtyRequested} requested \u00b7 ${v.actor} \u00b7 ${dateTimeLabel(v.at)}`, v.reason ? ` \u00b7 ${v.reason}` : ""))) : null);
  },

  newRequestForm() {
    const qty = numberInput(20, 1, undefined, "qty");
    const category = el("select", { "data-keep": "category" }, optionList(["BLANKET", "JACKET"]));
    const size = el("select", { "data-keep": "size" }, optionList(["ADULT", "CHILD"]));
    const sizeField = field("Jacket size", size);
    sizeField.hidden = true; // only jackets have a size
    category.addEventListener("change", () => { sizeField.hidden = category.value !== "JACKET"; });
    const urgency = el("select", { "data-keep": "urgency" }, optionList(["URGENT", "HIGH", "NORMAL"]));
    const when = el("input", { type: "date", value: localISODate(1), "data-keep": "when" });
    const create = el("button", { type: "button", "data-fid": "create" }, "Create request");
    let attempt = null; // one request id per attempt, so a retry repeats the same request and cannot create a second
    onPress(create, async () => {
      attempt = attempt || { requestId: `R${Date.now().toString(36)}` };
      const payload = { shelterId: this.shelterId(), requestId: attempt.requestId, category: category.value,
        quantity: Number(qty.value), urgency: urgency.value, neededBy: when.value };
      if (category.value === "JACKET") payload.sizeBand = size.value;
      const result = await run({ intent: `create:${JSON.stringify(payload)}`, action: "createRequest", payload, button: create, success: "Request saved (v1)" });
      if (result.kind !== "retry") attempt = null;
    });
    return el("div", { class: "actions" }, field("Item", category), sizeField, field("Quantity", qty),
      field("Urgency", urgency), field("Needed by", when), create);
  },

  incomingCard(b) {
    if (b.status !== "PICKED_UP") return bundleCard(b, []);
    const picked = b.qtyPickedUp ?? b.qty;
    const delivered = numberInput(picked, 0, picked, "delivered");
    const rejected = numberInput(0, 0, picked, "rejected");
    const confirm = el("button", { type: "button", "data-fid": `deliver:${b.id}` }, "Confirm receipt");
    onPress(confirm, () => run({
      intent: `deliver:${b.id}:${delivered.value}:${rejected.value}`, action: "confirmDelivery",
      payload: { bundleId: b.id, delivered: Number(delivered.value), rejected: Number(rejected.value) },
      button: confirm, success: "Receipt recorded",
    }));
    return bundleCard(b, [field("Received", delivered), field("Rejected", rejected), confirm]);
  },
};
