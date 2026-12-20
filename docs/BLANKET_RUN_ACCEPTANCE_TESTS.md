# Blanket Run — Acceptance and Regression Tests (expected behaviour)

**Prepared:** 19 December 2026 · **Companion to:** `docs/BLANKET_RUN_RESEARCH.md` (sections 13, 15, 18, 20)
**Status:** specification only. **Nothing here has been run.** A test is "passed" only when it has been executed against the deployed application and its output kept.

## How to use
- **Fixtures** (synthetic): Point `CP-A`; lot `L1` (blankets, grade A); shelter `SH-1`; request `R1`; bundles `B1`, `B2`; volunteers `V1`…`V20`; roles Operator, Shelter, Volunteer, Coordinator. Each test states its own starting numbers; reset the table between tests.
- **Verification rule:** check the **database** with strongly consistent reads (base items and item collections), not the UI and not a model's statement. Count successes and conflicts **in code**.
- **Terms:** "conflict" = HTTP 409 with a machine-readable reason and the current state; "replay" = HTTP 200 returning the stored original result.
- **Snapshot** = every item in the affected partitions (bundle, reservation, events, lot, request, idempotency records), read consistently before and after.

## Control cases (normal operations that must work)
| ID | Starting state | Action | Expected database effects | Expected user-visible result | Verification |
|---|---|---|---|---|---|
| **C01** One volunteer claims one available bundle | `B1` AVAILABLE, qty 20, version 1 | `V1` claims `B1` with key `k1` | `B1`: RESERVED, `reservedBy=V1`, `reservationId` set, `reservedUntil` set, version 2, discovery-index attributes removed. One reservation ACTIVE. One CLAIM event. One idempotency record `k1` | "Reserved until HH:MM"; bundle leaves the open list | Consistent read of `B1`; Query `BUNDLE#B1`: exactly 1 reservation, 1 CLAIM event |
| **C02** Full happy path, donation → shelter-confirmed delivery | Empty `CP-A`; no requests | Operator receives 50 blankets (2 quarantined) → Shelter creates `R1` for 30 → Coordinator confirms allocations 20 + 10 → volunteers claim both → pickups confirmed at full qty → shelter confirms receipt | Lot: received 50, quarantined 2, unbundled 18 after allocation. `R1`: delivered 30, outstanding 0, FULFILLED. Both bundles DELIVERED. Events for every step with actor and time | Board shows stock moving available → reserved → in transit → delivered | After **each step**, run the conservation check (I11) and assert it balances; trace Query shows the full event chain |
| **C03** Allocation moves lot and request counters atomically | `L1` unbundled 60; `R1` outstanding 30 | Coordinator confirms allocation q=20 | `L1` unbundled 40. `R1` outstanding 10, committed 20. `B1` created AVAILABLE qty 20 with discovery attributes. ALLOCATE event. Idempotency record | Bundle appears in the open list; counters update | Snapshot shows all changes together |
| **C04** Request creation and versioned edit | No request | Shelter creates `R1` qty 40; then edits to 50 using version 1 | Head: qty 50, outstanding 50, version 2. Two immutable version records with actor and time | "Saved (v2)" | Query request collection: head + 2 version items |
| **C05** Pickup at exact quantity | `B1` RESERVED by `V1`, qty 20 | `V1` confirms actual 20 | `B1` PICKED_UP, `qtyPickedUp=20`, `qtyMissing=0`; reservation CONSUMED; PICKUP event | "Picked up"; no exception | Consistent read; no exception items |
| **C06** Full delivery | `B1` PICKED_UP (20) | Shelter confirms delivered 20, rejected 0 | `B1` DELIVERED; `R1` delivered +20; DELIVER event | "Delivered" | Consistent read; conservation holds |

## Edge cases (unusual but valid)
| ID | Starting state | Action | Expected database effects | Expected user-visible result | Verification |
|---|---|---|---|---|---|
| **E01** 20 concurrent claims on one indivisible bundle | `B1` AVAILABLE; 20 volunteers; 20 distinct idempotency keys | Fire 20 claims in parallel against the deployed API. **Repeat 100 times** with fresh bundles | Per run: `B1` version 2; exactly **1** ACTIVE reservation; exactly **1** CLAIM event; **1** winner recorded in `reservedBy` | 1 success, 19 conflicts naming the current state; no loser sees "success" | Script counts HTTP outcomes per run and asserts `1 / 19`; consistent read of `B1`; Query event count |
| **E02** Concurrent quantity allocations never exceed stock | `L1` unbundled 30 | (a) Two coordinators allocate 20 each at once. (b) 10 parallel allocations of 5 each | (a) Exactly 1 succeeds; `L1` unbundled 10; never negative. (b) Exactly **6** succeed (30 ÷ 5); `L1` unbundled 0; 4 rejected | (a/b) Losers see "only N left" | Count successes in code; consistent read of `L1`; check `R` outstanding decreased only by successful quantities |
| **E03** Same idempotency key repeated | After C01 | Resend C01's request (same key, same payload) 5 times | No new items; still 1 reservation, 1 event, version 2 | Each response is a replay of the original | Compare responses byte-for-byte on the business fields; item counts unchanged |
| **E04** A different key cannot bypass availability | `B1` RESERVED by `V1` | `V2` claims with a new key; `V1` claims again with a new key | No change: version stays 2; no new reservation or event | `V2`: conflict. `V1`: "You already hold this bundle" (no duplicate) | Snapshot before/after identical (except a conflict log line) |
| **E05** A failed transaction leaves everything unchanged | `L1` unbundled 10; `R1` outstanding 30 | Coordinator allocates q=20 | No change to `L1`, `R1`; no bundle, event, or idempotency item created | "Only 10 left" | Full snapshot equality before/after |
| **E06** Cancellation before pickup restores stock once | `B1` RESERVED by `V1` | `V1` releases | `B1` AVAILABLE, version +1, discovery attributes restored; reservation RELEASED; one RELEASE event; **lot and request counters unchanged** | "Released"; bundle visible again | Counters equal before/after; exactly one RELEASE event |
| **E07** Repeated cancellation does not restore twice | After E06 | Repeat release (a) same key (b) new key | (a) replay (b) conflict `ALREADY_RELEASED`; no new events; counters unchanged | (a) same success text (b) "Already released" | Event count stays 1; conservation holds |
| **E08** Cancellation after pickup does not return goods to the point | `B1` PICKED_UP by `V1` | `V1` tries to release | Rejected; `B1` stays PICKED_UP; lot unchanged; not in the open list. If `V1` chooses "I can't continue", `B1` → BLOCKED and an exception opens | "Goods are with you — contact your coordinator" | Consistent read; discovery query never lists `B1` |
| **E09** Demand rises and falls before allocation | `R1` qty 30, no bundles | Edit to 50, then to 10 | Versions 2 and 3; outstanding 50 then 10; no bundle or lot changes | Shown with version | Version items; no stock changes |
| **E10** Demand changes after allocation (bundle AVAILABLE) | `R1` qty 30, committed 20 (`B1` AVAILABLE) | (a) Reduce to 10 (b) Raise to 60 | (a) outstanding −10; OVER_COMMITTED exception lists `B1` as safe to reconsider; `B1` untouched. (b) outstanding 40; **no** automatic bundle | (a) Warning with a one-click option (P1) (b) New proposals only | `B1` unchanged; one exception (deterministic ID) |
| **E11** Demand changes after reservation, before pickup | `B1` RESERVED by `V1` | Reduce `R1` below committed | `B1` unchanged; exception shows the reserved bundle and volunteer | Coordinator sees options: keep/overfill, reassign, cancel-and-notify. Volunteer not auto-cancelled | `B1` status/version unchanged |
| **E12** Demand changes while in transit | `B1` PICKED_UP | Reduce `R1` to 0 | `B1` stays PICKED_UP; lots unchanged; exception with REROUTE / RETURN / accept overfill | Commitment preserved | Discovery query never lists `B1`; conservation holds |
| **E13** Actual pickup is less than expected | `B1` RESERVED qty 20 | `V1` confirms actual 17 | `qtyPickedUp=17`, `qtyMissing=3`; lot `missing` +3; `R1` outstanding +3, committed −3; PICKUP_SHORT exception | "3 units missing — coordinator notified" | Conservation holds with `missing` counted |
| **E14** Delivery is partial | `B1` PICKED_UP, 17 | Shelter confirms delivered 12, rejected 2 | `B1` DELIVERED_PARTIAL (3 unaccounted); `R1` delivered +12; rejected 2 added back to outstanding; exception | "Partial — 3 unaccounted" | Conservation holds |
| **E15** Stale discovery list; authoritative claim rejects | `V1` claimed `B1`; `V2` still holds a cached list showing `B1` | `V2` claims `B1` | No change | Conflict with current state | Use a captured list response as a fixture; assert the claim is rejected regardless |
| **E16** Duplicate notification / Lambda event | An over-commit exception evaluation event | Deliver the same event twice; resend the same allocation payload | One exception item (deterministic ID); no second bundle or movement | None | Count items |
| **E17** Lease expiry takeover | `B1` RESERVED by `V1` with `reservedUntil` in the past | (a) `V2` claims (b) variant: nobody claims, `V1` confirms pickup | (a) `V2` succeeds; `V1`'s reservation RELEASED. Then `V1` confirms pickup → conflict `TAKEN_OVER`. (b) `V1` succeeds | (a) "Overdue — reassigned" (b) normal | Consistent reads and event order |
| **E18** Stale request edit | `R1` at version 3 read by two editors | Editor A saves (→ v4); Editor B saves with v3 | B rejected `STALE_VERSION`; no overwrite; 4 version items | "Someone else edited — reload" | Head version = 4 |
| **E19** Same key, different payload | `k1` used to claim `B1` | `k1` used to claim `B2` | `B2` unchanged | 422 `IDEMPOTENCY_KEY_REUSED` | Snapshot of `B2` |

## Capability / escalation boundaries (must be rejected, held or escalated — never guessed)
| ID | Starting state | Action | Expected database effects | Expected user-visible result | Verification |
|---|---|---|---|---|---|
| **B01** Unauthorized roles are blocked | Any | Volunteer receives stock; Shelter allocates; Volunteer edits a request; Operator claims a bundle | No writes, no events | 403 each time | Snapshot equality; attempts logged |
| **B02** A volunteer cannot cancel another's reservation | `B1` RESERVED by `V1` | `V2` releases `B1`; then Coordinator releases with reason | First: rejected, unchanged. Second: allowed, with an event holding actor and reason | 403 then success | Event actor/reason fields |
| **B03** Shelter closed or cannot receive | `B1` PICKED_UP | Volunteer reports "cannot deliver" + reason | `B1` BLOCKED; exception; no counter changes | "Coordinator will decide" | `B1` not in the open list |
| **B04** Background evaluation never mutates reserved or in-transit bundles | Over-committed request with AVAILABLE, RESERVED and PICKED_UP bundles | Run the evaluation twice | Only exceptions change; RESERVED/PICKED_UP bundles identical; only AVAILABLE bundles listed as reconsiderable | — | Bundle versions unchanged |
| **B05** Stock adjustment without a reason | Any lot | Adjust −3 with no reason | Rejected; counters unchanged | 422 | Snapshot |
| **B06** Conservation check detects drift | Finished suite | Run the check; then, in a **scratch** table, add 1 to a lot counter by hand and re-run | Clean run: no drift. Injected run: reports the lot and a drift of 1 | Panel shows OK / mismatch | Output compared to the injected change |

## Traceability: the 19 tests required by the brief
| Brief test | ID |
|---|---|
| One volunteer claims one available bundle | C01 |
| Twenty concurrent claims, exactly one succeeds | E01 |
| Concurrent partial-quantity reservations never exceed available | E02 |
| Same idempotency key does not duplicate | E03 |
| A different key cannot bypass availability | E04 |
| A failed transaction leaves records unchanged | E05 |
| Cancel before pickup restores stock once | E06 |
| Repeated cancel does not restore twice | E07 |
| Cancel after pickup does not return goods | E08 |
| Demand rises/falls before allocation | E09 |
| Demand changes after allocation | E10 |
| Demand changes after reservation, before pickup | E11 |
| Demand changes in transit | E12 |
| Actual pickup less than expected | E13 |
| Delivery partial | E14 |
| Stale GSI result; claim correctly rejected | E15 |
| Duplicate notification / event | E16 |
| Unauthorized roles blocked | B01, B02 |
| Full happy path | C02 |

## Release gate
Before submission, all **C**, **E01–E08**, **E13**, **B01** and **B06** must pass on the deployed app, with output saved for the write-up. Anything not passed must not appear in the video or write-up as working.
