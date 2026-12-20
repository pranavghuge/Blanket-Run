"""Scenario builders and consistent-read database checks for the tests."""
import uuid

from backend import common
from backend.conservation import check
from backend.audit import load_items
from tests.client import CO, operator_actor, shelter_actor


def uid(prefix):
    return f"{prefix}{uuid.uuid4().hex[:8]}"


def ok(resp, status=None):
    assert resp.status in ((status,) if status else (200, 201)), (resp.status, resp.body)
    return resp.body


class Scenario:
    """One point, one shelter, one lot and one request, all with unique ids so tests never share state."""

    def __init__(self, api, lot_qty=60, req_qty=60, category="BLANKET", size="NA", grade="A", min_grade="B"):
        self.api = api
        self.point, self.shelter = uid("P"), uid("S")
        self.lot, self.req = uid("L"), uid("R")
        self.sh = shelter_actor(self.shelter)
        self.op = operator_actor(self.point)
        ok(api.call("createPoint", CO, {"id": self.point, "name": f"Point {self.point}", "locality": "Northfield",
                                        "address": "1 Depot Road", "lat": 12.97, "lon": 77.59}))
        ok(api.call("createShelter", CO, {"id": self.shelter, "name": f"Shelter {self.shelter}",
                                          "locality": "Eastside", "address": "9 Haven Street",
                                          "lat": 12.98, "lon": 77.60, "receivingWindow": "17:00-20:00"}))
        if lot_qty:
            payload = {"pointId": self.point, "lotId": self.lot, "category": category, "grade": grade,
                       "quantity": lot_qty}
            if category == "JACKET":
                payload["sizeBand"] = size
            ok(api.call("receive", self.op, payload))
        if req_qty:
            payload = {"shelterId": self.shelter, "requestId": self.req, "category": category,
                       "quantity": req_qty, "urgency": "URGENT", "neededBy": "2026-12-21", "minGrade": min_grade}
            if category == "JACKET":
                payload["sizeBand"] = size
            ok(api.call("createRequest", self.sh, payload))

    def allocate(self, qty=20, lease=None, key=None):
        payload = {"pointId": self.point, "lotId": self.lot, "shelterId": self.shelter, "requestId": self.req,
                   "quantity": qty}
        if lease:
            payload["leaseSeconds"] = lease
        return self.api.call("allocate", CO, payload, key=key)

    def bundle(self, qty=20, lease=None):
        return ok(self.allocate(qty, lease))["bundleId"]

    def reserved(self, volunteer, qty=20, lease=None):
        bid = self.bundle(qty, lease)
        ok(self.api.call("claim", volunteer, {"bundleId": bid}))
        return bid

    def picked(self, volunteer, qty=20, actual=None):
        bid = self.reserved(volunteer, qty)
        ok(self.api.call("confirmPickup", volunteer, {"bundleId": bid, "actualQty": qty if actual is None else actual}))
        return bid

    def lot_item(self):
        return get(f"POINT#{self.point}", f"LOT#{self.lot}")

    def req_item(self):
        return get(f"SHELTER#{self.shelter}", f"REQ#{self.req}")

    def conservation(self):
        return check(load_items(self.point, self.shelter))

    def assert_conserved(self):
        report = self.conservation()
        assert report["ok"], report["problems"]


# ---- strongly consistent base reads (never the UI, never a GSI)
def get(pk, sk):
    return common.get(pk, sk)


def bundle_item(bundle_id):
    return get(f"BUNDLE#{bundle_id}", "META")


def items_of(bundle_id, prefix):
    return common.query(f"BUNDLE#{bundle_id}", prefix)


def snapshot(*bundle_ids, scenario=None):
    """Every item in the affected partitions, for before/after equality checks."""
    out = {}
    for bid in bundle_ids:
        out[f"BUNDLE#{bid}"] = common.query(f"BUNDLE#{bid}")
    if scenario:
        out["lot"] = scenario.lot_item()
        out["req"] = scenario.req_item()
        out["lots"] = common.query(f"POINT#{scenario.point}")
        out["reqs"] = common.query(f"SHELTER#{scenario.shelter}")
    return out


def strip_volatile(value):
    """Drop fields that legitimately differ between two reads of identical state."""
    return value
