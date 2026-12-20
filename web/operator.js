"use strict";
/* Collection-point staff: record donations, set aside unusable items, hand goods to volunteers. */

const LOT_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
const QUARANTINE_REASONS = ["WET", "DIRTY", "DAMAGED", "UNSUITABLE", "UNVERIFIED"];
const optionList = (values, label) => values.map((v) => el("option", { value: v }, label ? label(v) : v.toLowerCase()));

const OperatorView = {
  async load() {
    const pointId = state.principal.scope && state.principal.scope.pointId;
    if (!pointId) return { pointId: null };
    return { pointId, stock: await read("stock", { pointId }) };
  },

  items(data) {
    if (!data.pointId) return [emptyItem("no-point", "No collection point is linked to this sign-in.")];
    const { point, lots, waiting } = data.stock;
    const items = [
      headingItem("title", "Stock at your collection point", "h1"),
      { key: "point", sig: JSON.stringify(point), build: () => el("p", { class: "meta" }, `${point.name} \u00b7 ${point.locality}`) },
      lots.length
        ? { key: "lots", sig: JSON.stringify(lots), build: () => this.lotTable(lots) }
        : emptyItem("lots-empty", "No stock recorded yet. Record a donation below."),
      headingItem("h-receive", "Record a donation"),
      { key: "form-receive", sig: "static", build: () => this.receiveForm(data.pointId) },
      headingItem("h-quarantine", "Set aside unusable items"),
      lots.length
        ? { key: "form-quarantine", sig: lots.map((l) => l.lotId).join("|"), build: () => this.quarantineForm(data.pointId, lots) }
        : emptyItem("quarantine-empty", "Nothing to set aside yet."),
      headingItem("h-waiting", "Bundles waiting"),
    ];
    if (!waiting.length) items.push(emptyItem("waiting-empty", "No bundles waiting at this point."));
    waiting.forEach((w) => items.push({ key: `waiting:${w.bundleId}`, sig: JSON.stringify(w), build: () => this.waitingCard(w) }));
    return items;
  },

  lotTable(lots) {
    const heads = ["Lot", "Received", "Not bundled", "Bundled here", "In transit", "Delivered", "Quarantined", "Missing"];
    const rows = lots.map((lot) => el("tr", {},
      el("td", {}, `${lot.lotId} (${String(lot.category).toLowerCase()}, grade ${lot.grade})`,
        qtyBar([
          { name: "not bundled", value: lot.unbundled, tone: "ready" }, { name: "bundled here", value: lot.bundledAtPoint, tone: "wait" },
          { name: "in transit", value: lot.inTransit, tone: "moving" }, { name: "delivered", value: lot.delivered, tone: "done" },
          { name: "quarantined", value: lot.quarantined, tone: "bad" }, { name: "missing", value: lot.missing, tone: "bad" },
        ], `Lot ${lot.lotId}, ${lot.received} received`)),
      [lot.received, lot.unbundled, lot.bundledAtPoint, lot.inTransit, lot.delivered, lot.quarantined, lot.missing].map((n) => el("td", {}, n))));
    return el("div", { class: "table-wrap", role: "region", "aria-label": "Stock by lot", tabindex: "0" },
      el("table", {}, el("thead", {}, el("tr", {}, heads.map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, rows)));
  },

  receiveForm(pointId) {
    const lotId = el("input", { maxlength: "64", placeholder: "e.g. L-100", autocomplete: "off", "data-keep": "lot" });
    const category = el("select", { "data-keep": "category" }, optionList(["BLANKET", "JACKET"]));
    const size = el("select", { "data-keep": "size" }, optionList(["ADULT", "CHILD"]));
    const sizeField = field("Jacket size", size);
    sizeField.hidden = true; // only jackets have a size
    category.addEventListener("change", () => { sizeField.hidden = category.value !== "JACKET"; });
    const grade = el("select", { "data-keep": "grade" }, optionList(["A", "B"], (g) => `Grade ${g}`));
    const qty = numberInput(10, 1, undefined, "qty");
    const error = el("p", { class: "field-error", role: "alert" });
    const receive = el("button", { type: "button", "data-fid": "receive" }, "Receive");
    onPress(receive, async () => {
      error.textContent = "";
      if (!LOT_ID_PATTERN.test(lotId.value.trim())) {
        error.textContent = "Give the lot an id of 1 to 64 letters, digits, '-' or '_'.";
        return lotId.focus();
      }
      const payload = { pointId, lotId: lotId.value.trim(), category: category.value, grade: grade.value, quantity: Number(qty.value) };
      if (category.value === "JACKET") payload.sizeBand = size.value;
      run({
        intent: `receive:${JSON.stringify(payload)}`, action: "receive", payload, button: receive, success: "Stock recorded",
        onOk: () => { lotId.value = ""; delete lotId.dataset.dirty; },
      });
    });
    return el("div", {}, el("div", { class: "actions" }, field("Lot id", lotId), field("Item", category), sizeField,
      field("Grade", grade), field("Quantity", qty), receive), error);
  },

  quarantineForm(pointId, lots) {
    const lot = el("select", { "data-keep": "qlot" }, lots.map((l) => el("option", { value: l.lotId }, l.lotId)));
    const amount = numberInput(1, 1, undefined, "qamount");
    const why = el("select", { "data-keep": "qwhy" }, optionList(QUARANTINE_REASONS));
    const hint = el("span", { class: "meta" });
    const showHint = () => {
      const chosen = lots.find((l) => l.lotId === lot.value);
      hint.textContent = chosen ? `${plural(chosen.unbundled, "unit", "units")} not bundled in ${chosen.lotId}` : "";
    };
    lot.addEventListener("change", showHint);
    showHint();
    const quarantine = el("button", { type: "button", class: "secondary", "data-fid": "quarantine" }, "Quarantine");
    onPress(quarantine, () => {
      const payload = { pointId, lotId: lot.value, quantity: Number(amount.value), reason: why.value };
      run({ intent: `quarantine:${JSON.stringify(payload)}`, action: "quarantine", payload, button: quarantine, success: "Moved to quarantine" });
    });
    return el("div", {}, el("div", { class: "actions" }, field("Lot", lot), field("Units", amount), field("Why", why), quarantine), hint);
  },

  waitingCard(w) {
    const head = el("h3", {}, `${w.qty} to ${w.toName} `, statusPill(w.status));
    if (w.status !== "RESERVED") return el("article", { class: "card" }, head, el("div", { class: "meta" }, "Waiting for a volunteer"));
    const units = numberInput(w.qty, 0, w.qty, "units");
    const confirm = el("button", { type: "button", "data-fid": `oppickup:${w.bundleId}` }, "Confirm pickup");
    onPress(confirm, () => run({
      intent: `oppickup:${w.bundleId}:${units.value}`, action: "confirmPickup",
      payload: { bundleId: w.bundleId, actualQty: Number(units.value) }, button: confirm, success: "Pickup recorded",
    }));
    return el("article", { class: "card" }, head, el("div", { class: "actions" }, field("Units collected", units), confirm));
  },
};
