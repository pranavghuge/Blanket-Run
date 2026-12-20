# Blanket Run — Research and Product Specification

**Prepared:** 19 December 2026, ~18:30 IST · **Scope:** research and specification only; no application code, infrastructure or deployment config was created or changed.
**Companion file:** `docs/BLANKET_RUN_ACCEPTANCE_TESTS.md`

> **How this was produced (read first).** This run had web search and page-fetch tools but **no access to the Blanket Run repository, no subagents and no AWS account**. So: the repository could not be inspected (Section 23), nothing here has been deployed or tested, and every "must pass" statement is a proposed acceptance requirement, not a result. Source IDs like **[S4]** are listed in Section 25 with the date accessed (all 19 Dec 2026). Recommendations carry a label: **EB** = evidence-backed, **EI** = engineering inference, **HV** = hypothesis requiring validation.

## Table of contents
1. [Executive summary and product thesis](#1-executive-summary-and-product-thesis)
2. [Official Winter Hacks brief, rules, judging, deadline](#2-official-winter-hacks-brief-rules-judging-deadline)
3. [Problem definition and real-world context](#3-problem-definition-and-real-world-context)
4. [Stakeholders and jobs to be done](#4-stakeholders-and-jobs-to-be-done)
5. [End-to-end workflow](#5-end-to-end-workflow)
6. [Donation intake, collection-point stock, bundle semantics](#6-donation-intake-collection-point-stock-and-bundle-semantics)
7. [Shelter request and demand-change model](#7-shelter-request-and-demand-change-model)
8. [Matching and allocation logic](#8-matching-and-allocation-logic)
9. [Volunteer claiming, reservation, pickup, delivery](#9-volunteer-claiming-reservation-pickup-and-delivery-lifecycle)
10. [Competitor landscape and sourced comparison](#10-competitor-landscape-and-sourced-feature-comparison)
11. [User-pain evidence and limitations](#11-user-pain-evidence-and-research-limitations)
12. [Domain entities](#12-domain-entities-and-relationships)
13. [State machines and invariants](#13-state-machines-and-business-invariants)
14. [AWS architecture options and recommendation](#14-aws-architecture-options-and-selected-recommendation)
15. [DynamoDB access patterns and data model](#15-dynamodb-access-patterns-and-data-model-recommendation)
16. [Lambda reliability, idempotency, retries](#16-lambda-reliability-idempotency-and-retry-considerations)
17. [Auth, authorization, privacy, security](#17-authentication-authorization-privacy-and-security)
18. [Failure-mode and recovery analysis](#18-failure-mode-and-recovery-analysis)
19. [UX and role journeys](#19-ux-and-role-journeys)
20. [Acceptance and regression strategy](#20-acceptance-and-regression-evaluation-strategy)
21. [MVP scope: P0, P1, P2, non-goals](#21-mvp-scope-p0-p1-p2-and-non-goals)
22. [Hackathon demo narrative](#22-hackathon-demo-narrative)
23. [Risks, unresolved questions, assumptions](#23-implementation-risks-unresolved-questions-and-assumptions)
24. [Final recommendation and decision log](#24-final-recommendation-and-decision-log)
25. [Sources](#25-sources)

---

## 1. Executive summary and product thesis

**Thesis (EI).** Blanket Run is a small **ledger-backed claim-and-dispatch system**, not a charity directory and not a chatbot. It is credible only if one property holds: *every claim, allocation, pickup or request change is a single DynamoDB conditional transaction on base-table items, and the UI shows success only after that transaction commits.* Everything else (boards, maps, notifications) is presentation over that core.

### 1.1 Time reality
- Event window per the official page: Thu 17 Dec 08:00 IST to the end of Sun 20 Dec IST **[S1]**. At 18:16 IST on 19 Dec, 58h16m of the 88h window have elapsed.
- Remaining: **29h44m** to 00:00 IST on 21 Dec (my reading of "midnight Sunday"). The pages never state a clock time, so a stricter reading (00:00 at the *start* of 20 Dec) would leave 5h44m. I consider it unlikely but **confirm on the submission form's own timer now** (Section 23). Computed with code, not by hand.
- **Plan to submit by 20:00 IST on 20 Dec** (25h44m from now), leaving a 4h buffer. If the form allows re-submission or edits (not verified), submit a draft after the first end-to-end slice.

### 1.2 Product success criteria (proposed acceptance requirements; none are claimed as passed)
A successful MVP demonstrates, with real backend state changes:
1. A collection point has an inspectable stock balance for blankets and jackets.
2. A shelter can create and update a quantified request.
3. The system proposes stock that may satisfy an outstanding request.
4. A pickup bundle is created from an explicit allocation.
5. N≥2 concurrent claims on one indivisible bundle → exactly one succeeds.
6. Concurrent quantity reservations never exceed usable stock.
7. A retried/duplicated request creates no duplicate reservation or stock movement.
8. Cancellation before pickup returns stock exactly once.
9. Picked-up/in-transit stock is never silently returned to the point or reassigned.
10. A request change is a new auditable version; committed deliveries are protected; only safe stock is flagged for reconsideration.
11. Expected, reserved, collected, delivered, quarantined/missing and outstanding quantities are distinguishable.
12. A coordinator can see and resolve important exceptions.
13. The journey runs on the deployed app.

### 1.3 Research success criteria
Official rules checked against live pages (done, Section 2); every material external claim sourced and dated (Section 25); competitors classified, with "not publicly established" kept distinct from "absent" (Section 10); entities, states, invariants and access patterns proposed and challenged (Sections 12–15, 24.2); AWS choices checked against current AWS docs (Sections 14–16); recommendation fits the time left (Section 21).

### 1.4 Strongest conclusions
| # | Conclusion | Label |
|---|---|---|
| 1 | Use **Amplify Hosting for the static frontend only**, plus **Lambda + DynamoDB** you define yourself. Newer Amplify's own backend runs on PostgreSQL, not DynamoDB **[S11]**; Amplify Gen 1 reaches end of life 1 May 2027 **[S10]**. | EB |
| 2 | DynamoDB `TransactWriteItems` (≤100 actions, all-or-nothing, same account/Region, no two actions on one item) with condition expressions is the right authority for claims **[S4, S5]**. | EB |
| 3 | GSI reads are always eventually consistent and cannot be read strongly **[S6]**, so a GSI list is **discovery only**; the claim transaction re-checks the base item. | EB |
| 4 | Async Lambda retries failed events up to two more times by default and can deliver the same event twice even without errors **[S7]** → every handler that can run async must be idempotent. | EB |
| 5 | Claim stock by **moving a fixed-size bundle through states**, and keep quantity counters only on lots and requests. Cancel-before-pickup then needs *no* counter change, so "restore stock exactly once" holds by construction. | EI |
| 6 | At least seven other public `blanket-run` repos exist (Section 10.5). A conditional-write claim is table stakes. Differentiate with a **live conservation check**, **demand-change handling that protects in-transit goods**, and a **20-way concurrency proof in the video**. | EI / HV |
| 7 | No LLM anywhere in the MVP. | EI |

---

## 2. Official Winter Hacks brief, rules, judging, deadline

Sources: overview **[S1]** (stored copy retrieved 2026-12-19 06:29 UTC), rules **[S2]** (last updated 16 Dec 2026), announcement **[S3]** (published 7 Dec 2026). Checked 19 Dec 2026.

| Item | Live official position | Matches the prompt's embedded context? |
|---|---|---|
| Dates | 17–20 Dec 2026; starts Thu 17 Dec 08:00 IST; submission form closes "midnight" Sun 20 Dec IST **[S1]** | Yes (clock time of "midnight" unstated) |
| Blanket Run | One of **six suggested ideas** (Fog Mode, Shaadi Seating Solver, Clear Air Window, Andaaz Se, Blanket Run, Secret Santa Sorted); the theme is open: winter and the festive season. Idea text, hard part and Amplify/Lambda/DynamoDB suggestion match the prompt **[S1]** | Partly: it is a suggestion, not a mandatory brief |
| AWS requirement | Rules: project must use AWS and the demo video must show it; naming AWS in the write-up is not enough **[S2]**. Overview/blog: AWS **open-source tools run locally** or AWS cloud services both qualify; using either is mandatory to win a prize **[S1, S3]** | Yes, with a nuance: a deployed stack is not strictly required, but it is the safer demo |
| Judging | Idea and impact · Built on AWS · Design and usability · Execution ("one feature that runs beats five that almost do") · Demo video **[S1]** | Yes |
| Submission | Public repo + YouTube demo **under 3 min** (public or unlisted; check it opens signed out) + short write-up (problem, build, where AWS fits). One submission per team **[S2]** | Yes |
| Not in the prompt | **Judges score only what is submitted** — no live demo; a feature absent from the video does not count **[S2]**. **Repo history that does not match event dates disqualifies the team**; pre-event projects do not qualify **[S2]**. Student verification is mandatory (before or after submitting) **[S1, S2]**. List AI coding tools in the write-up **[S2]** | New information |
| Fast track | Top 10 students from top projects may be put forward to Amazon's university recruiting; limited to pre-final (2028) and final (2027) years; separate from prizes; may be changed or withdrawn **[S1, S2]** | New information |
| Credits | New AWS accounts: up to $200 in credits; more available on request **[S1]** | — |

**Implications (EB):** (a) commit from the first hour with honest history; (b) the 3-minute video *is* the product for judging; (c) show AWS on screen (console and logs), not only in text.

---

## 3. Problem definition and real-world context

**Problem (EI).** During winter drives, donations arrive in bulk at several collection points, shelters ask for different things at different times, and volunteers coordinate by chat. Two failure modes recur: two volunteers commit to the same goods (one shelter gets nothing), and goods are committed to a shelter whose need has since changed.

**What the evidence supports**
- The *claim-a-pickup* workflow is real and operated at scale: Food Rescue US lets volunteers pick rescues from a schedule, claim single ones or adopt recurring ones **[S16, S17]**; Food Rescue Hero describes donor–recipient matches posted for volunteers to claim **[S20]**. (Food, not clothing.)
- Winter-clothing supply is organised mostly around **supply-side drives**. One Warm Coat's partner guidance says coat requests and wish lists are not part of its program and that it cannot guarantee partners receive coats, because it cannot know where volunteer-run drives will occur **[S28]**. That is a documented gap between supply and stated need in that program (a statement about one US program).
- A syndicated article reports One Warm Coat partner shares (85% saw higher demand; 59% said they had too few coats), source year and sample not visible in the retrieved text **[S30]** → treat as **user-reported pain, secondary, undated**.
- In India, adjacent platforms route in-kind donations by NGO requirement and arrange pickup: Share At Door Step (select an NGO whose requirement matches, schedule pickup) **[S31]**, SevaDeep (view NGO needs, doorstep pickup, photo updates) **[S32]**, Donatekart (donors buy items an NGO lists) **[S33]**. None documents collection-point stock, claim-conflict protection or mid-route demand change in the pages I retrieved.

**Not established (HV):** India-specific winter shelter demand, how often double-claims actually happen, and whether the seasonal window is large enough to sustain use. I found no primary data on these and did not invent any.

---

## 4. Stakeholders and jobs to be done

Minimum viable role model **(EI)**: one web app, **four role views** — Operator, Shelter, Volunteer, Coordinator. Donors are *not* a role: the operator records donations on their behalf. P0 may use a demo role picker; real accounts are P1 (Section 17).

| Role | Goal | Gives | Needs to see | May do | Key decision | Failure/delay point | Device / connectivity (HV) | Privacy |
|---|---|---|---|---|---|---|---|---|
| Donor (not a user in MVP) | Unload goods quickly | Items, drop-off | Acknowledgement | — | — | Nobody on site | — | No personal data stored |
| Collection-point operator | Accurate stock | Received counts, condition, quarantines, corrections | Lot balances, bundles waiting, who is coming | Receive, quarantine, correct (with reason), confirm pickup quantity | Is this usable? | Count mismatch | Shared phone/laptop, patchy data | Org-level only |
| Shelter staff | Get what they need tonight | Quantified request, receiving hours | Their request status, incoming bundles and ETAs | Create/edit request, confirm receipt, reject items | Change need now? | Need changes mid-route | Phone | Org address visible only to assigned volunteer |
| Volunteer | Make one useful run | Claim, pickup/delivery confirmations | Open bundles with qty, from → to, time windows | Claim, cancel own, confirm pickup, mark delivery | Which bundle fits my time/vehicle? | Claim lost to someone else; shelter closed | Phone, mobile data (HV) | Sees destination detail only after claiming |
| Coordinator | Nothing gets lost | Approvals, overrides | Exceptions with next actions; conservation check | Confirm allocations, cancel/reassign, resolve discrepancies | Approve reroute/return | Too many alerts | Laptop | Actions logged with reason |

---

## 5. End-to-end workflow

**Happy path (EI)**
1. Operator records a donation → **Lot** gains `received` and `unbundled` units; unusable units go to `quarantined`.
2. Shelter posts a **Request** (category, qty, urgency, needed-by).
3. System **proposes allocations** (Section 8); coordinator confirms.
4. Confirmation runs one transaction: lot `unbundled` ↓, request `outstanding` ↓, **Bundle** created `AVAILABLE`, events written.
5. Volunteer sees the bundle in the discovery list and **claims** it → `RESERVED` with a lease.
6. At the point, the operator/volunteer confirms the **actual** quantity → `PICKED_UP`.
7. At the shelter, receipt is confirmed with delivered/rejected counts → `DELIVERED`.
8. Any mismatch opens an **exception** for the coordinator.

**Exception paths:** volunteer cancels (before/after pickup), lease expires, no-show/overdue, stock count short, damaged or wrong items, request reduced/increased, shelter closed, partial delivery, repeated/timed-out requests. Each has a defined response in Section 18.

---

## 6. Donation intake, collection-point stock and bundle semantics

### 6.1 Recorded fields (only those with an operational purpose — EI)
| Field | Why it exists |
|---|---|
| `category`: BLANKET, JACKET | Matching hard constraint |
| `sizeBand`: ADULT, CHILD (jackets only) | Wrong size is unusable |
| `grade`: A (good) / B (usable, worn) | Shelters may require A |
| `quantity`; `collectionPointId`; `receivedBy`, `receivedAt` | Stock and audit |
| Quarantine `reason`: WET, DIRTY, DAMAGED, UNSUITABLE, UNVERIFIED | Explains why units are unavailable |
Skipped: warmth rating, brand, per-item IDs, photos (P2).

### 6.2 Inventory model: lots and fixed-size bundles (EI)
- **Lot** = a counted quantity of one category/size/grade at one point.
- **Bundle** = a fixed quantity carved from one lot **for one request**. It is claimable and **indivisible**. To change its size, dissolve it (only while `AVAILABLE`) and recreate.
- One donation can feed several lots; one lot can feed many bundles.
- Individual-item tracking is rejected: the operational need is counts, not serials.

### 6.3 Quantity vocabulary
| Term | Definition | Where it lives |
|---|---|---|
| Physical on-hand | units physically at the point | derived: `unbundled + quarantined + bundled-at-point` |
| Usable | on-hand minus quarantined | derived |
| Available | `unbundled` units **plus** `AVAILABLE` bundles' qty | lot counter + bundle states |
| Reserved | qty of `RESERVED` bundles | bundle state |
| Picked-up / in-transit | `qtyPickedUp` of `PICKED_UP` bundles | bundle field |
| Delivered / rejected / missing | per-bundle `qtyDelivered`, `qtyRejected`, `qtyMissing` | bundle fields |
| Quarantined / written off | lot counters | lot |
No single `quantity` field is overloaded.

**Worked example (computed by code).** Receive 100, quarantine 8, make three bundles of 20 → `unbundled` = 32. Then: B1 `RESERVED` (20 at point), B2 `PICKED_UP` with 18 collected and 2 missing, B3 `DELIVERED` with 17 delivered and 3 rejected. Conservation: 32 + 8 + 20 + 18 + 17 + 3 + 2 = **100 = received** ✓.

### 6.4 Ledger vs overwrite
| | Overwrite a quantity | Append-only movement + counters (recommended) |
|---|---|---|
| Effort | Lowest | ~1–2 h more |
| Audit/trace | None | Full trace per bundle and lot |
| Dispute handling | "Who changed it?" unanswerable | Event has actor, time, reason |
| Failure | Silent drift | Reconcile job detects drift |
**Recommendation (EI):** keep **counters on the lot/request/bundle for atomic conditions** *and* write an immutable event in the same transaction. Counters give cheap conditional checks; events give audit and a recomputation check.

### 6.5 Corrections and verification
Operator can `ADJUST` a lot counter only with a reason; the event stores before/after. A stock count at the point can be compared with the derived on-hand; differences raise an `INVENTORY_MISMATCH` exception rather than editing silently.

---

## 7. Shelter request and demand-change model

### 7.1 Request fields
`category`, `sizeBand`, `minGrade`, `qtyRequested`, `urgency` (URGENT/HIGH/NORMAL), `neededBy`, `receivingWindow`, `status` (OPEN, FULFILLED, CLOSED). Counters: `outstanding` (= requested − committed − delivered-from-uncommitted, see below), `qtyCommitted`, `qtyDelivered`, `version`.

> **DynamoDB constraint (EI, verify):** condition expressions compare attributes to values; they are not designed for arithmetic like `committed + :q <= requested`. So **store `outstanding` explicitly** and condition on `outstanding >= :q`. An edit that changes demand by Δ updates `outstanding` by Δ in the same transaction; `outstanding` may go **negative**, which means "over-committed".

### 7.2 Versioning
Every edit conditionally updates the head item (`version = :v`) and writes an immutable `REQV` snapshot (who, when, reason). A stale editor gets a conflict, not an overwrite.

### 7.3 Demand-change policy (EI; coordinator approval wherever physical movement is affected)
| Lifecycle point | Increase | Decrease |
|---|---|---|
| Before any allocation | Update; appears in proposals | Update |
| Allocated, bundle `AVAILABLE` (no volunteer) | Update; propose new bundle | Flag over-commit; **safe to reconsider**: coordinator one-click dissolves newest `AVAILABLE` bundles (auto-apply is a P1 option) |
| `RESERVED`, not yet picked up | Update; propose new bundle | Flag; coordinator chooses: keep (record overfill), reassign to another need, or cancel and notify volunteer. Never auto-cancel a volunteer |
| `PICKED_UP` / in transit | Update; propose new bundle | **Do not return goods to point or reassign automatically.** Preserve the commitment; coordinator approves REROUTE, RETURN, or accept overfill |
| After partial delivery | Remaining `outstanding` shown | Cap to delivered; excess becomes a coordinator decision |
Over-commit is detected by a deterministic re-evaluation after any transaction touching the request (an exception with an ID derived from request + version, so duplicates collapse).

### 7.4 Partial fulfilment
Several bundles can serve one request; `outstanding` shows unmet demand; a shortfall at pickup or a rejection at delivery **adds back** to `outstanding` (inside the same transaction).

---

## 8. Matching and allocation logic

**Method (EI):** deterministic, explainable, greedy. No scoring weights, no claim of optimality, no AI.

**Hard constraints** (must hold): same `category` (and `sizeBand` for jackets); lot grade ≥ request `minGrade`; `unbundled > 0`; request `OPEN` with `outstanding > 0`; shelter within a configurable radius of the point (haversine on coarse coordinates); point and shelter windows can plausibly meet `neededBy`.
**Soft preferences** (ordering only): request urgency, earlier `neededBy`, older request first; nearer point first; bundle size ≤ a cap (e.g. 20) to keep claims realistic for one volunteer.

**Procedure:** sort requests by (urgency, neededBy, createdAt); for each, walk eligible lots by distance; carve bundles of `min(cap, outstanding, lot.unbundled)` until the need or stock is exhausted. Output = **proposals with a plain-language reason**; the coordinator confirms, and the confirmation transaction re-checks both counters.

**Synthetic example (computed by code; fictional places).** 3 points, 4 shelters, 5 lots, 4 requests (cap 20, radius 15 km):
| Request | Shelter | Need | Proposed bundles (point, qty) |
|---|---|---|---|
| R1 URGENT blankets | SH-1 | 70 | CP-B 20, CP-B 20, CP-B 15, CP-A 15 |
| R3 URGENT adult jackets | SH-3 | 25 | CP-A 20, CP-A 5 |
| R2 HIGH blankets | SH-2 | 50 | CP-A 20, CP-A 20, CP-A 10 |
| R4 NORMAL child jackets | SH-4 | 20 | CP-B 20 |
10 bundles, 165 units, no unmet demand; remaining unbundled: L1 47, L2 15, L4 10, L5 45. The code is a throwaway calculation, not project code.
*Limits:* greedy by request order can starve later requests when stock is short — that is a visible, explainable policy (urgent first), not an optimum.

---

## 9. Volunteer claiming, reservation, pickup and delivery lifecycle

| Topic | Decision | Label |
|---|---|---|
| What the list shows | category, qty, from point (name), to shelter (name/locality), needed-by; exact addresses only after claim | EI |
| Eligibility (P0) | none beyond being a volunteer; self-declared capacity is P1 | EI |
| How many claims | P0 unlimited. Food Rescue research notes recurring-adoption can thin the pool for newcomers **[S19]**, so a per-volunteer cap (e.g. 2) belongs in P1 | EB / EI |
| Task type | **Indivisible bundle**, not a quantity reservation | EI |
| Lease | claim sets `reservedUntil` (default 90 min, configurable — assumption) | HV |
| Expiry | **Lazy**: a claim may take over a bundle whose lease has expired; a sweeper is optional. Expiry is *permission to take over*, not automatic revocation: the original volunteer can still confirm pickup if nobody else has claimed | EI |
| Cancellation | Volunteer or coordinator before pickup → bundle back to `AVAILABLE`, no counter touched | EI |
| Pickup confirmation | Actual quantity entered; shortfall opens an exception | EI |
| Offline/retry | Every mutation carries an idempotency key generated client-side; a replay returns the original result | EI |
Delivery, handoff, rejection and the shelter-closed case are in Section 13 (states) and Section 18 (failures). Proof of delivery for the prototype = shelter confirms counts in-app (photo is P2). No beneficiary data is collected.

---

## 10. Competitor landscape and sourced feature comparison

### 10.1 Classification
| Product | Class | Verified status (this session) |
|---|---|---|
| Food Rescue US | Direct workflow competitor (food) | Active app; volunteers claim rescues **[S16, S17, S18]** |
| Food Rescue Hero | Direct workflow competitor (food) | Active network of regional apps **[S20, S21, S24]** |
| Trellyz Logistics Hub | Direct workflow competitor (humanitarian, general goods) — evidence is a **2022 vendor deck** | Offers/requests/tasks/mapping described **[S25, S26]** |
| The Supply Chain Project | Adjacent (aligns nonprofits with logistics providers) | Only an org profile found **[S27]**; "Marketplace" features **not publicly established** in what I retrieved |
| One Warm Coat | Mission analogue (winter coats) | Drive → partner-nonprofit model documented **[S28, S29]** |
| Share At Door Step | Adjacent donation platform (India) | Need-based NGO choice + pickup **[S31]** |
| SevaDeep | Adjacent donation platform (India) | Need view, pickup, tracked delivery **[S32]** |
| Nivara, STNShops, CauseKind, GoodDrop | Leads | **Not found** in my searches; existence and status unverified, so excluded from the grid |
| Donatekart, Goonj (extra) | Adjacent / mission analogue (India) | Need-led in-kind purchases **[S33]**; clothing redistribution **[S34]** |
| Spreadsheets, WhatsApp, calls, paper | Operational alternative | Not researched as sources; the Blanket Run brief itself names chat-group double-claims as the pain (HV) |

### 10.2 Feature grid
Legend: **D** documented · **P** partially documented · **N** not publicly established in the sources I retrieved (**not** evidence of absence) · **X** vendor explicitly says it is not offered · "n/a" not applicable to the model.

| Feature | Food Rescue US | Food Rescue Hero | Trellyz | Supply Chain Project | One Warm Coat | Share At Door Step | SevaDeep |
|---|---|---|---|---|---|---|---|
| Donation intake | P [S16b] | P [S20] | D (offers) [S25] | N | P (drive hosts collect) [S29] | D [S31] | D [S32] |
| Stock by physical collection point | n/a (direct donor→agency transfer) [S16b] | N | N | N | N | N | N |
| Condition / usable quantity | N | N | N | N | N | N | N |
| Recipient request management | P (agencies set what/when/how much) [S18] | N | D (requests) [S25] | N | **X** (wish lists/requests not part of program) [S28] | D (NGO requirements) [S31] | D (NGO needs) [S32] |
| Location-aware discovery | D [S18] | D [S24] | D [S25] | N | D (locator maps) [S29] | P [S31b] | P (city-based) [S32] |
| Supply–demand matching | P [S18] | D (donor pre-matched to nonprofit) [S20] | P [S25] | N | N (donor picks partner) [S29] | P (algorithmic, per press) [S31, S31b] | N (donor selects NGO) [S32] |
| Explicit allocation records | N | N | N | N | N | N | N |
| Volunteer pickup-task creation | D [S16] | D [S20] | P (tasks) [S25] | N | N | P [S31] | P [S32] |
| Volunteer claiming / reservation | D [S17] | D [S20, S24] | N | N | N | N | N |
| Concurrency / duplicate-claim protection | N | N (a release note mentions a UI fix for re-claiming already-claimed rescues [S21]; backend guarantees not established) | N | N | N | N | N |
| Cancellation / reassignment | P (FAQ topic exists) [S16] | P (prompt to phone dispatch when dropping within a notice period) [S22] | N | N | N | N | N |
| Pickup confirmation | N | P (guided pick-up → drop-off) [S24] | N | N | N | N | P [S32] |
| Actual-quantity reconciliation | N | P (reports pounds rescued) [S20] | N | N | N | N | N |
| Delivery confirmation | N | P [S24] | N | N | N | N | D (photos/updates) [S32] |
| Partial fulfilment | N | N | N | N | N | N | N |
| Demand change after allocation / in transit | N | N | N | N | N | N | N |
| Audit trail / operational reporting | P (impact tracking) [S18] | D (route and metrics recorded) [S20] | P (dashboards) [S25] | N | N | N | P [S32] |
| Coordinator exception handling | N | P (dispatch line) [S22] | N | N | N | N | N |

**Reading it honestly (EI):** the *claim* step is well-trodden; the rows Blanket Run cares about — stock by point, condition, explicit allocation, quantity reconciliation, partial fulfilment, mid-route demand change — are **N for every product here**. That is "not found in public material", not "they cannot do it".

### 10.3 Conclusion
| Role | Reference | What to learn | Label |
|---|---|---|---|
| Primary workflow | **Food Rescue US** (with Food Rescue Hero) | One-time claim vs recurring adoption **[S17]**; recipients control what they accept **[S18]**; a nudge to phone dispatch when dropping late **[S22]** | EB |
| Secondary logistics/inventory | **Trellyz** | Offers + requests + tasks + map in one coordination hub **[S25]**; evidence is old and vendor-authored | HV |
| Mission reference | **One Warm Coat** | Winter-coat drive → vetted partner flow, and the stated gap that requests are out of scope **[S28]** | EB |
Do not copy assets, text, code or UI from any of these.

### 10.4 Same-event entries observed (19 Dec 2026)
One search surfaced at least seven public repos with the same idea (snippets only; they may be mid-build): `AditiSinghal11/blanket-run` (Amplify Hosting + Lambda Function URL + DynamoDB conditional updates), `akshitabehls-ctrl/Winter_Hacks` (plan with "pile → bundle" intake and an optional Strands intake parser), `suma-1506/blanket-run` (three screens, conditional write), `sudhanshuxmaurya119-eng/blanket-run` (multi-item transaction and multi-stop route search), `RamamAgarwal/blanket-run` (conservation equation and reroute on need change), `Ashisranjanpradhan/blanket-run` (lease-based claims, versioned needs), `vivek0raon/blanket-run` (in-memory demo, EC2/S3) **[S35]**.
**Implication (EI/HV):** judges will likely see several conditional-write claims. Distinguishing proof points to aim for: a *visible* conservation check, mid-route demand-change handling that protects in-transit goods, idempotent replay, and a scripted 20-way race shown on screen. Whether this wins is a hypothesis. Do not borrow their code or structure — copying disqualifies **[S2]**.

---

## 11. User-pain evidence and research limitations

| Reported pain | Source / context | Sample and limits | Verdict |
|---|---|---|---|
| Region drop-down would not scroll; user could not proceed | One App Store review of Food Rescue Hero's iOS app **[S24]** | 1 review, date not visible; a UI bug, not about claims | Anecdote |
| "Doesn't work, not in my area" | One review; developer reply says the app serves the Pittsburgh region only **[S21]** | 1 review; expectation mismatch, not a defect | Anecdote |
| Aggregate 3.9/5 | Third-party aggregator listing 2 reviews **[S24b]** | n=2 | Not meaningful |
| Release note fixing a UI path that let template owners re-claim already-claimed rescues | Vendor release note **[S21]** | Vendor-reported; shows the class of bug exists in UI logic, not that data was corrupted | Documented product change |
| 85% of One Warm Coat partners saw more demand; 59% lacked coats | Syndicated article **[S30]** | Secondary; year, sample and method not visible | User-reported, unverified |
| ~1,800 volunteer feedback items per year at 412 Food Rescue | Research paper on a feedback tool **[S23]** | One organisation; content mix not stated | Shows volume only |
**Conclusion:** I found **no evidence** that Food Rescue US users are frustrated about conflicting claims, and I did not search beyond app-store snippets and press. No competitor gap is asserted. The differentiation case rests on the brief's stated hard part, not on competitor failure.

---

## 12. Domain entities and relationships

Kept deliberately small (EI). `DonationBatch` is not a separate entity: it is a `batchRef` on the receive event. `Allocation` is recorded by the bundle's `requestId/lotId/qty` plus an ALLOCATE event. `Delivery` fields live on the bundle.

| Entity | Real-world meaning | Written by | Authoritative fields | Relations | Lifecycle | Audited |
|---|---|---|---|---|---|---|
| Actor (user + role) | A person acting in a role | Admin/seed | `actorId`, `role`, `orgId` | acts on all | static in P0 | Every event stores actor |
| CollectionPoint | Place holding goods | Coordinator | name, locality, coarse coords, hours | has Lots | static | edits |
| Shelter | Receiving organisation | Coordinator | name, locality, coarse coords, receiving hours | has Requests | static | edits |
| Lot | Counted stock of one category/size/grade at a point | Operator | `received`, `unbundled`, `quarantined`, `missing`, `version` | belongs to Point; feeds Bundles | counters only move through events | every counter change |
| Bundle | Fixed-qty, claimable pickup for one request | System on coordinator confirm; volunteer/operator/shelter transitions | `qty`, `status`, `version`, `lotId`, `requestId`, `reservedBy`, `reservationId`, `reservedUntil`, `qtyPickedUp`, `qtyDelivered`, `qtyRejected`, `qtyMissing` | from Lot, to Request | Section 13 | every transition |
| Reservation | A volunteer's lease on a bundle | System | `reservationId`, `volunteerId`, `status`, `expiresAt` | belongs to Bundle | ACTIVE → RELEASED / CONSUMED | yes |
| ShelterRequest (+ Version) | Quantified need and its history | Shelter | `qtyRequested`, `outstanding`, `qtyCommitted`, `qtyDelivered`, `version`, urgency, neededBy | has Bundles | OPEN → FULFILLED / CLOSED | immutable version per edit |
| Event (movement + audit) | Immutable fact | System, in the same transaction as the change | type, entity ref, actor, time, before/after, reason | any entity | append-only | is the audit |
| IdempotencyRecord | Remembered result of one client action | System | key, requestHash, response, TTL | any mutation | expires (≥24h) | — |
| Exception | A case needing a human | System; coordinator resolves | type, severity, entity refs, suggested actions, status | any entity | OPEN → RESOLVED | resolution event |
**One-state-at-a-time guarantee:** a unit is in exactly one bucket — lot `unbundled`, lot `quarantined`/`missing`, or inside one bundle whose *status* says where it is. Units never appear in two buckets because moving between buckets is a single transaction (Section 15).

---

## 13. State machines and business invariants

### 13.1 State machines
```mermaid
stateDiagram-v2
  [*] --> AVAILABLE: allocation confirmed
  AVAILABLE --> RESERVED: claim (volunteer)
  RESERVED --> AVAILABLE: release / lease takeover
  AVAILABLE --> CANCELLED: dissolve (coordinator)
  RESERVED --> PICKED_UP: confirm pickup (actual qty)
  PICKED_UP --> DELIVERED: receipt confirmed, all accounted
  PICKED_UP --> DELIVERED_PARTIAL: receipt confirmed, units unaccounted
  PICKED_UP --> BLOCKED: shelter closed / problem
  BLOCKED --> PICKED_UP: coordinator approves reroute
  BLOCKED --> RETURNED: coordinator approves return to point
  DELIVERED_PARTIAL --> DELIVERED: coordinator resolves
```
| Machine | States | Notes |
|---|---|---|
| **Bundle** | AVAILABLE, RESERVED, PICKED_UP, DELIVERED, DELIVERED_PARTIAL, BLOCKED, RETURNED, CANCELLED | After `PICKED_UP`, **no transition returns units to `AVAILABLE` or `unbundled`**. `RETURNED` is an explicit, coordinator-approved event that adds a receive movement (EI) |
| **Reservation** | ACTIVE → RELEASED (cancel/takeover) or CONSUMED (pickup) | One ACTIVE per bundle |
| **Request** | OPEN → FULFILLED (delivered ≥ requested) or CLOSED (shelter/coordinator) | Edits never change state silently |
| **Lot** | no states; counters only | Moves via RECEIVE, QUARANTINE, ADJUST, ALLOCATE, DISSOLVE, MISSING |
| **Allocation** | implicit in Bundle `AVAILABLE`+ | Created by confirm; undone only by DISSOLVE while `AVAILABLE` |
Transition guard pattern: every transition is an `Update` with `ConditionExpression` on current `status` (and `reservationId`/`reservedBy` where relevant) and `version = version + 1`.

### 13.2 Invariants
| # | Invariant | Enforced by (backend + data store, not UI) | Tests |
|---|---|---|---|
| I1 | An indivisible bundle has ≤1 active reservation | Claim is an `Update` conditional on `status = AVAILABLE` (or expired lease); DynamoDB applies it atomically **[S5]** | E01, C01 |
| I2 | Available stock never negative | Allocation conditional on `unbundled >= :q` | E02 |
| I3 | Allocated ≤ suitable available stock | Same condition + hard constraints checked server-side | E02 |
| I4 | Committed ≤ need unless overfill is recorded | Allocation conditional on `outstanding >= :q`; overfill only through a coordinator event | C03, E10 |
| I5 | A repeated request cannot duplicate reservation/movement | IdempotencyRecord `Put` with `attribute_not_exists` **inside** the transaction; `ClientRequestToken` as a second layer **[S4]** | E03, E04, E16 |
| I6 | Cancellation releases stock exactly once | Release conditional on `status = RESERVED` and `reservationId`; no counter changes needed | E06, E07 |
| I7 | Picked-up/in-transit stock is never available at the old point | No transition out of `PICKED_UP` to `AVAILABLE`; return is explicit | E08, B04 |
| I8 | Request change can't rewrite a committed delivery | Edit touches `outstanding`/`version` only; bundles untouched; over-commit → exception | E10–E12 |
| I9 | Actual ≠ expected is recorded | `qtyPickedUp`, `qtyDelivered`, `qtyRejected`, `qtyMissing` separate from `qty` | E13, E14 |
| I10 | Every material change has actor, time, entity, reason, event | Event `Put` is a mandatory member of each transaction; `ADJUST` requires reason | C02, B05 |
| I11 | Conservation per lot: `received = unbundled + quarantined + missing + Σ bundle qty-in-any-state` and per bundle `qty = at-point + in-transit + delivered + rejected + missing` | Reconcile routine using consistent reads | B06 |

---

## 14. AWS architecture options and selected recommendation

### 14.1 Facts checked
- **Amplify:** AWS docs say the **latest Amplify** is recommended for new web apps; **Gen 1 is in maintenance with end of life 1 May 2027** **[S9, S10]**. The latest Amplify's backend runs on PostgreSQL, Better Auth and a PostgREST-compatible API; Gen 2 is a TypeScript toolkit that creates AppSync, DynamoDB, Cognito, S3 and Lambda resources; Gen 2 apps can use the new Amplify for hosting **[S11]**. Plans: Basic $0/mo, Pro $20, Pro Plus $45 **[S11]**. Amplify Hosting supports Git-based continuous deployment of SPA frameworks **[S9]**.
- **Not verified here:** Amplify Hosting's free allowance for a static site (the pricing page excerpt I retrieved gave SSR figures only) **[S12]**; Lambda Function URL and API Gateway details.

### 14.2 Options
| Option | Description | Verdict |
|---|---|---|
| **A (recommended)** | Amplify Hosting (static SPA) → Lambda (one function, router) → DynamoDB (one table). Defined with SAM/CDK or console | Matches the event's suggested stack, gives hand-written transactions, smallest moving parts (EI) |
| B | Amplify Gen 2 backend (AppSync + DynamoDB + Cognito) | Heavier; auto-generated resolvers do not express multi-item conditional transactions without custom functions (EI); more to learn in ~25 h |
| C | Latest Amplify with PostgreSQL | Valid, but departs from the suggested stack and I did not research it; "AWS must be meaningful" still met, DynamoDB story lost |
| D | Local only (SAM CLI / LocalStack) | Allowed by the rules **[S1]**, but a deployed URL is safer for a no-live-demo judging format (EI) |

### 14.3 Selected design (A)
- **Amplify Hosting does:** build and serve the static frontend from the GitHub repo. **It does not:** run business logic or hold data.
- **Lambda does:** one function exposing JSON actions (`claim`, `allocate`, `confirmPickup`, …), validating input, applying role checks, building each transaction.
- **DynamoDB does:** hold truth and enforce every concurrency rule via conditions and `TransactWriteItems` **[S4, S5]**. On-demand mode (no capacity planning).
- **CloudWatch Logs:** default Lambda logs; log one structured line per decision (`CLAIM_OK`, `CLAIM_CONFLICT`, `REPLAY`) for the demo.
- Single Region, one environment.

| Optional service | Status for MVP |
|---|---|
| Cognito (+ groups) | **Useful, P1** — real identity for the four roles |
| API Gateway | **Useful only if Cognito/JWT authorizer is added** (P1); otherwise a Lambda Function URL is simpler (unverified details) |
| S3 (handoff photos) | **Out of scope** (P2) |
| EventBridge / SNS | **Out of scope**, except an optional lease sweeper |
| CloudWatch | **Essential by default**; alarms out of scope |

### 14.4 Cost, limits, teardown
- New accounts get up to $200 in credits **[S15]**; the Free plan ends at the earlier of 6 months or credits used up **[S14]**. Always-free monthly allowances: Lambda 1M requests and 400,000 GB-seconds; DynamoDB 25 GB storage and 25 provisioned WCU/RCU **[S13]**.
- **Assumed demo load (assumption):** ~3,000 requests in total (e.g. 100 repeats of a 20-way race = 2,000, plus ~1,000 manual) = **0.3%** of the Lambda free requests; storage is KBs.
- **Not estimated in dollars:** DynamoDB on-demand and Amplify unit prices were not retrieved, and the always-free DynamoDB figure is stated in *provisioned* units, so whether on-demand usage consumes it is unverified. Credits should absorb demo usage (EI). Do not promise "free".
- **Safeguards:** create an AWS Budget alert; keep one Region; after submission, delete the stack, the Amplify app and the table, then check billing the next day (the judges only need the video and repo; if a live URL must stay up for review, say so in the write-up and set the budget alert).

---

## 15. DynamoDB access patterns and data model recommendation

### 15.1 Access patterns
| # | Pattern | Served by | Consistency |
|---|---|---|---|
| A1 | List available bundles (all, or near a locality) | GSI1 `AVAIL` partition (sparse) | Eventual — **discovery only** |
| A2 | Stock at a collection point | Base: Query `POINT#id`, `SK begins_with LOT#` | Strong |
| A3 | List open shelter requests | GSI1 `REQ_OPEN` partition | Eventual |
| A4 | A shelter's outstanding demand per category | Base: Query `SHELTER#id`, `begins_with REQ#` | Strong |
| A5 | Pickup tasks available to volunteers | = A1 | Eventual |
| A6 | A volunteer's active/past bundles | GSI3 `VOL#id` | Eventual (re-read by id for detail) |
| A7 | One bundle's authoritative state | Base `GetItem` | **Strong** |
| A8 | A shelter's request + history | Base Query `SHELTER#id`, `begins_with REQ#` / `REQV#` | Strong |
| A9 | Coordinator exception queue | GSI1 `EXC_OPEN` | Eventual |
| A10 | Trace of a bundle / lot | Base Query `BUNDLE#id` `begins_with EVT#`; `POINT#id` `begins_with MOV#` | Strong |
| A11 | Incoming bundles for a shelter | GSI2 `SHELTER#id` | Eventual |
**Why a table design now:** a small number of strongly consistent Queries on item collections (A2, A4, A8, A10) plus three sparse discovery indexes. **Single table vs several tables:** transactions work across tables in one account and Region **[S4]**, so either is feasible; I recommend **one table** only because the Bundle+Reservation+Event+Idempotency items of a transaction and the trace Queries live naturally together and there is a single IaC resource to manage (EI). If the team is more comfortable with several tables, that costs nothing in correctness. At demo scale (hundreds of items) a strongly consistent `Scan` with a filter is an acceptable fallback for the coordinator and shelter views (EI; not scalable).

### 15.2 Key schema (names illustrative)
| Item | PK | SK | Index attributes |
|---|---|---|---|
| Point | `POINT#<id>` | `META` | — |
| Lot | `POINT#<id>` | `LOT#<lotId>` | — |
| Lot movement | `POINT#<id>` | `MOV#<ts>#<uuid>` | — |
| Shelter | `SHELTER#<id>` | `META` | — |
| Request (head) | `SHELTER#<id>` | `REQ#<reqId>` | GSI1 `REQ_OPEN` / `<urgRank>#<neededBy>#<reqId>` while open |
| Request version | `SHELTER#<id>` | `REQV#<reqId>#<ver>` | — |
| Bundle | `BUNDLE#<id>` | `META` | GSI1 `AVAIL` / `<neededBy>#<id>` **only when AVAILABLE**; GSI2 `SHELTER#<id>`; GSI3 `VOL#<id>` when reserved+ |
| Reservation | `BUNDLE#<id>` | `RES#<resId>` | — |
| Event | `BUNDLE#<id>` | `EVT#<ts>#<uuid>` | — |
| Idempotency | `IDEM#<actor>#<key>` | `META` | TTL attribute |
| Exception | `EXC#<deterministicId>` | `META` | GSI1 `EXC_OPEN` / `<sev>#<ts>` while open |
Index entries are **sparse**: setting or removing the index attribute moves an item in or out of a list, so lists stay small.

### 15.3 Transactions (each one `TransactWriteItems`; no two actions on the same item **[S4]**)
| Operation | Actions (all conditional) |
|---|---|
| **Allocate** (coordinator confirms a proposal) | `Update Lot`: `unbundled -= q` if `unbundled >= q`, `version` check · `Update Request`: `outstanding -= q`, `qtyCommitted += q` if `outstanding >= q` and status OPEN · `Put Bundle` if not exists (status AVAILABLE, GSI1 attrs) · `Put Event` (ALLOCATE) · `Put Idempotency` if not exists |
| **Claim** | `Update Bundle`: set RESERVED, `reservedBy`, `reservationId`, `reservedUntil`, remove GSI1 attrs, `version+1` **if** `status = AVAILABLE` **or** (`status = RESERVED` and `reservedUntil < :now`) · `Put Reservation` · `Put Event` · `Put Idempotency` if not exists |
| **Release / cancel (before pickup)** | `Update Bundle`: back to AVAILABLE, restore GSI1 attrs, `version+1` **if** `status = RESERVED` and `reservationId = :rid` (and `reservedBy = :actor` for a volunteer) · `Update Reservation`: RELEASED if ACTIVE · `Put Event` · `Put Idempotency`. **No Lot/Request counter changes.** |
| **Dissolve** (coordinator, AVAILABLE only) | `Update Bundle`: CANCELLED **if** AVAILABLE · `Update Lot`: `unbundled += qty` · `Update Request`: `outstanding += qty`, `qtyCommitted -= qty` · `Put Event` · `Put Idempotency` |
| **Confirm pickup** | `Update Bundle`: PICKED_UP, `qtyPickedUp = actual`, `qtyMissing = qty − actual` **if** RESERVED, matching `reservationId`/actor · `Update Reservation`: CONSUMED · if short: `Update Request` `outstanding += shortfall`, `qtyCommitted -= shortfall` and `Update Lot` `missing += shortfall` · `Put Event` · `Put Idempotency` |
| **Confirm delivery** | `Update Bundle`: DELIVERED or DELIVERED_PARTIAL **if** PICKED_UP, with `qtyDelivered`, `qtyRejected` (`delivered + rejected ≤ pickedUp`) · `Update Request`: `qtyDelivered += d`; rejected units add back to `outstanding` · `Put Event` · `Put Idempotency` |
| **Edit request** | `Update Request`: new `qtyRequested`, `outstanding += Δ`, `version+1` **if** `version = :v` · `Put RequestVersion` · `Put Event` · `Put Idempotency`; then a **post-commit evaluation** (consistent read) upserts or clears an over-commit exception with a deterministic ID so duplicates collapse (EI) |
| **Receive / quarantine / adjust** | `Update Lot` counters (adjust requires reason) · `Put Movement` · `Put Idempotency` |
Transactions cannot run through indexes **[S5]**, so every condition targets base items. A transaction conflicting with an in-flight one fails with `TransactionCanceledException` **[S5]**; treat as retryable, then re-read.

### 15.4 Reading rules
1. Any decision shown as final (claim result, allocation result) comes from the transaction outcome plus a **strongly consistent** base read **[S6]**.
2. Lists from GSIs may lag **[S6]**; show "as of <time>", and a click always revalidates.
3. A conflict response returns the *current* bundle state so the UI can say who/what changed.

---

## 16. Lambda reliability, idempotency and retry considerations

| Topic | Fact / decision | Label |
|---|---|---|
| Async retries | A failed async invocation is retried twice by default (1 min then 2 min waits); throttles/system errors can be retried for up to 6 hours; **duplicate delivery can occur even without errors**, so handlers must tolerate duplicates **[S7]** | EB |
| Direct (sync) calls | For a directly invoked function, the **caller** decides retries; code may have run completely, partially or not at all **[S8]** | EB |
| Where this applies | The API path is synchronous (browser → Function URL/API). The browser or SDK may retry, so **every mutation needs an idempotency key**. Any async follow-up (e.g. exception evaluation) must be idempotent; configure max retries and a failure destination/DLQ **[S7]** | EI |
| Idempotency design | Client generates a UUID per *user action* (reused on retry). Server stores `requestHash` + response in the IdempotencyRecord **in the same transaction**; replay with the same hash returns the stored response (HTTP 200); same key with a different payload → 422 | EI |
| Second layer | Pass the key as `ClientRequestToken`; valid 10 minutes, same token with changed parameters raises `IdempotentParameterMismatch` **[S4]**. It does not replace the stored record because it expires and returns no business response | EB / EI |
| Classifying a cancelled transaction | On `TransactionCanceledException`, read the idempotency record and the bundle with strong consistency to decide: replay / conflict / retry. (An AWS support article from 2022 says cancellation reasons were exposed for Java only; whether the Python SDK exposes them today is **unverified**, hence the robust re-read) | EI / HV |
| Timeouts | Set the Lambda timeout above the DynamoDB call; if the client times out after commit, the retry with the same key returns the original result | EI |
| Throttling | Return 429/503; the client retries **with the same key** | EI |

---

## 17. Authentication, authorization, privacy and security

### 17.1 Permission matrix (backend-enforced; EI)
| Action | Operator | Shelter | Volunteer | Coordinator |
|---|---|---|---|---|
| Receive / quarantine stock | ✔ | | | ✔ |
| Adjust stock (reason required) | ✔ (own point) | | | ✔ |
| Create/edit a request | | ✔ (own shelter) | | ✔ |
| Confirm allocation / dissolve | | | | ✔ |
| Claim a bundle | | | ✔ | |
| Cancel a reservation | | | ✔ (own only) | ✔ |
| Confirm pickup | ✔ (own point) | | ✔ (own claim) | ✔ |
| Confirm delivery | | ✔ (own shelter) | ✔ (own claim, shelter must confirm in P1) | ✔ |
| Override / reroute / return | | | | ✔ (logged with reason) |

### 17.2 Identity (honest limits)
- **P0 (EI):** a **demo role picker**; the client sends an actor ID and role, and the Lambda checks them against the permission table above and writes the actor on every event. This is **not authentication**; say so in the write-up.
- **P1 (EI):** Cognito user pool with four groups; map the verified group claim to the same permission table (a JWT authorizer needs API Gateway; unverified details).
- Single organisation in P0, so cross-organisation access (failure 17) is out of scope; add `orgId` conditions if multi-org is ever needed.

### 17.3 Privacy and secrets
- Synthetic organisations and places only in the demo; **no beneficiary data**.
- Store a locality and coarse coordinates for matching; keep the exact address in a separate attribute returned only to the volunteer holding an ACTIVE reservation for that bundle.
- No secrets in the repo; the Lambda receives the table name by environment variable; give the Lambda role only the actions on the table and its indexes (exact IAM action names for transactions **unverified** — check the IAM docs) (EI).

---

## 18. Failure-mode and recovery analysis

Decisions: **retry**, **reject**, **compensate**, **hold** for review, **escalate**.

| # | Trigger | User-visible symptom | Data-integrity risk | Detection | Recovery / compensation | Decision | Coordinator? |
|---|---|---|---|---|---|---|---|
| 1 | Two volunteers claim the same bundle at once | Winner: "Reserved". Loser: "Taken just now" plus current state and similar bundles | Double reservation | Transaction cancelled / conditional check failed, logged as `CLAIM_CONFLICT` | None needed; the condition already protected the item | **Reject** loser (no blind retry) | No |
| 2 | Two coordinators allocate from the same lot concurrently | Second sees "only N left" | Over-allocation | `unbundled >= q` fails | Re-propose against fresh counters | **Reject**, then re-propose | No |
| 3 | Client times out after the server committed a claim | Spinner, then "not confirmed" | User retries as a *new* action | Same idempotency key found | Replay returns the original result | **Retry (same key)** | No |
| 4 | Same claim request retried | Same success shown | Duplicate reservation/event | IdempotencyRecord exists | Return stored response | **Replay** | No |
| 5 | Lambda event or notification processed twice | Nothing visible | Duplicate movement/exception | Deterministic IDs, idempotency record | Second run is a no-op **[S7]** | **Retry-safe** | No |
| 6 | Volunteer cancels before pickup | "Released" | Stock double-restored if counters were touched | Release conditional on `RESERVED` + `reservationId` | Bundle back to `AVAILABLE`; no counters change | **Compensate** (automatic) | No |
| 7 | Volunteer cancels after pickup | "Contact coordinator — goods are with you" | Goods wrongly shown as at the point | Transition not allowed from `PICKED_UP` | Bundle → `BLOCKED`; exception with actions: reassign carrier, reroute, return | **Hold / escalate** | **Yes** |
| 8 | Pickup overdue or no-show | Overdue flag | Bundle stuck | `reservedUntil` < now | Lazy takeover by the next claimer, or coordinator nudge | **Compensate**; **escalate** if nobody claims | Sometimes |
| 9 | Actual stock lower than the record | Count mismatch at point | Silent drift | Operator count vs derived on-hand; reconcile | `ADJUST` with reason (compensating event), or `INVENTORY_MISMATCH` exception | **Hold for review** | **Yes** |
| 10 | Items damaged or unsuitable | Units marked quarantined | Unusable goods allocated | Operator action at intake or pickup | Move units to `quarantined`; add back to request `outstanding`; re-propose | **Compensate** | If a bundle is affected |
| 11 | Shelter lowers need after allocation | Over-commit warning | Excess goods committed | `outstanding < 0` after evaluation | Dissolve newest `AVAILABLE` bundles; others per Section 7.3 | **Hold for review** (auto only for unclaimed in P1) | Yes |
| 12 | Shelter changes need while goods in transit | Change recorded, delivery unchanged | Silent reassignment | Evaluation after edit | Preserve commitment; coordinator approves reroute/return/accept overfill | **Hold / escalate** | **Yes** |
| 13 | Shelter closed or cannot receive | Volunteer marks "cannot deliver" + reason | Goods in limbo | Volunteer action | `BLOCKED`; coordinator chooses reroute or return | **Escalate** | **Yes** |
| 14 | Only part of the bundle delivered | `DELIVERED_PARTIAL` | Unaccounted units | `delivered + rejected < pickedUp` | Request `outstanding` re-opens; exception until resolved | **Hold for review** | Yes |
| 15 | Coordinator makes a wrong stock adjustment | Board numbers jump | Wrong counters | Conservation check; event history | A **compensating** adjustment event; never edit history | **Compensate** | Yes (second-person approval is P2) |
| 16 | GSI list shows a just-claimed bundle as available | Bundle appears claimable | None (list is not authoritative) | Claim fails with current state **[S6]** | Refresh list; show "as of" time | **Reject** | No |
| 17 | Wrong role / not permitted | "Not allowed" | Unauthorised write | Permission check before any write | None; log attempt | **Reject** (403) | No |
| 18 | Connectivity drops at pickup/handoff | "Not confirmed yet" | Operator believes pickup recorded | No transaction outcome received | Retry with the same key; DB state unchanged until confirm | **Retry**; **escalate** if persistent | Rarely |

---

## 19. UX and role journeys

Principle (EI): **no success state before the backend confirms the transaction**; every conflict says why, what changed, and what to do next. One responsive web app, mobile-first for the volunteer.

| Role | Main screen / hierarchy | Primary task → key action | Conflict / error copy | Must not expose |
|---|---|---|---|---|
| **Volunteer** | "Open pickups": cards with qty, item, from → to (names), needed-by; then "My run" | Claim → **Claim this bundle** | "Someone claimed this 4 s ago. Nothing changed for you. Here are 3 similar bundles." / "Not confirmed yet — retrying with the same request" | Exact addresses before claim |
| **Collection-point operator** | Lots with buckets (unbundled / quarantined / at point) and bundles waiting | Record donation → **Receive** · confirm pickup qty | "Count differs by N — record as missing?" | Other points' details |
| **Shelter** | My requests with outstanding and incoming bundles | Post/adjust need → **Save request** · confirm receipt | "Someone else edited this — reload (v7)" | Volunteer personal data |
| **Coordinator** | **Exceptions** first (actionable cards), then the board and the **conservation panel** | Resolve → one-click actions with consequences shown ("Dissolve 2 unclaimed bundles: +30 to stock") | Disabled actions explain why | — |
Shared states: *loading* (skeleton, no stale numbers presented as fresh), *empty* ("No open pickups — check back or ask your coordinator"), *success* (after commit only), *conflict* (above), *error* (retry keeps the same key). Accessibility: large tap targets, high contrast, plain language. Avoid decorative charts; show only numbers that drive a decision.

---

## 20. Acceptance and regression evaluation strategy

The full matrix (IDs, starting state, action, expected database effects, expected UI result, verification) is in **`docs/BLANKET_RUN_ACCEPTANCE_TESTS.md`**: 6 control, 19 edge and 6 boundary cases, including all 19 tests the brief requires. These are **expected behaviours, not results**.

Approach (EI):
1. A small script (to be written during implementation) calls the **deployed** API; concurrency tests fire parallel requests with distinct volunteer IDs and idempotency keys.
2. Outcomes are **counted by code** and verified against the database with strongly consistent reads (bundle `status`, `version`, `reservedBy`, event count) — never against the UI or a model's statement.
3. After the whole suite, run the **conservation check** (I11). Also inject a deliberate drift in a scratch copy and confirm it is detected.
4. Run the suite before each deploy and before recording the video; keep its output for the write-up.

---

## 21. MVP scope: P0, P1, P2 and non-goals

The brief's hard part names *both* a double-claim and a mid-route need change **[S1]**, so I **moved a minimal, versioned request edit with a visible over-commit flag, and release-before-pickup, from P1 into P0**. Both are cheap (a conditional update and a counter) and carry two of the judges' proof points. Hour figures are my estimates (EI), for one to two people with AI coding help.

### P0 — required (≈15 h)
| Item | Est. h |
|---|---|
| AWS account, repo (commit from the start), Amplify Hosting connected | 1.0 |
| DynamoDB table + minimal infra definition; seeded synthetic data (3 points, 4 shelters, ~12 bundles) | 1.5 |
| **Claim** transaction + idempotency + conflict responses | 1.5 |
| **Allocate** (proposal list + confirm transaction) | 2.0 |
| Request create + **versioned edit + over-commit flag** | 1.5 |
| **Release** before pickup | 0.5 |
| Pickup (actual qty) and delivery (delivered/rejected) transitions | 1.5 |
| Board UI + four role views (demo role picker, backend permission table) | 3.0 |
| Coordinator view: exception list + conservation panel | 1.0 |
| Test script (20-way race, replay) run against deployed API | 1.5 |

### P1 — only after P0 passes its tests (pick in this order)
1. Lease takeover and overdue flag (1 h) · 2. Dissolve / one-click safe reconsideration after a need reduction (1 h) · 3. Exception actions (reroute/return) (1.5 h) · 4. Per-volunteer claim cap (0.5 h) · 5. Cognito groups (2 h) · 6. Delivery double confirmation (1 h).

### P2 — excluded (no verified benefit in the time left)
Predictive cancellation ML; AI-based matching; route optimisation or multi-stop planning; chat; push notifications; analytics dashboards; multi-Region; microservices; photo proof; offline mode.

### Explicit non-goals
Beneficiary records; payments; a public donor portal; a generic charity directory.

### Schedule (IST; assumes ~6 h sleep; adjust to your team) — EI
| Window | Work | Checkpoint |
|---|---|---|
| Now → 22:30 (4 h) | Setup, table, seed, claim + race script | **A:** 20-way race passes on the deployed API |
| 22:30 → 02:00 (3.5 h) | Allocate, requests, minimal board | Then sleep (6 h) |
| 08:00 → 12:00 (4 h) | Pickup/delivery, role views, conservation panel | **B:** full happy path on the deployed URL |
| 12:00 → 15:00 (3 h) | Remaining P0 tests; one or two P1 items | **C: feature freeze at 15:00** |
| 15:00 → 19:00 (4 h) | Record and edit the video; write-up; README; AI-tools list; open the YouTube link signed out | |
| 19:00 → 20:00 | **Submit** | 4 h buffer to the deadline |
(Durations sum to 25.5 h, matching the 25h44m to 20:00 on 20 Dec.)

---

## 22. Hackathon demo narrative

Target **2:50** (hard cap 3:00 **[S2]**). Judges see only the video **[S2]**, so every claim must appear on screen. All data is synthetic.

| Time | On screen | What it proves |
|---|---|---|
| 0:00–0:15 | The chat-group failure: two people claim the same bundle | Idea and impact |
| 0:15–0:45 | Board: stock per point (available / reserved / in transit / delivered), shelter needs with outstanding | Criteria 1, 2, 11 |
| 0:45–1:15 | Allocation proposal with reasons → confirm → bundle appears; lot and request counters move together | Criteria 3, 4 |
| 1:15–1:50 | **Terminal: 20 parallel claims → 1 success, 19 conflicts**; phone shows the loser's message; then replay of the same key returns the same result | Criteria 5, 7 |
| 1:50–2:15 | Pickup 2 units short → exception; conservation panel still balances | Criteria 9, 11, 12 |
| 2:15–2:40 | Shelter lowers need while the bundle is in transit → recorded, delivery untouched, coordinator sees options | Criterion 10 |
| 2:40–2:50 | **AWS on screen:** Amplify URL, DynamoDB console item (status, version), CloudWatch lines `CLAIM_OK` / `CLAIM_CONFLICT` | "Built on AWS" (rules require the video to show it **[S2]**) |

---

## 23. Implementation risks, unresolved questions and assumptions

**Could not verify / not done**
- The **repository was not inspected** (no access); I do not know whether it is empty or has work in it.
- The exact **submission cut-off time** and whether the form allows edits are not stated on the pages.
- **Not verified in AWS docs:** DynamoDB condition-expression arithmetic limits (assumed), transactional write cost, whether the Python SDK exposes cancellation reasons, IAM actions for transactions, Lambda Function URL/API Gateway specifics, Amplify static-hosting free allowance, on-demand DynamoDB vs the always-free allowance.
- **Competitors not found:** Nivara, STNShops, CauseKind, GoodDrop. Supply Chain Project marketplace features not established.
- No India-specific winter shelter demand data; no interviews; no primary user research.
- No subagents were used; no tool beyond web search/fetch and a calculator script.

**Risks** (rated by my judgement)
| Risk | Why it matters | Mitigation |
|---|---|---|
| Time (high) | ~25 h of build time including sleep | P0 cut; feature freeze 15:00; submit by 20:00 |
| Crowded field (medium) | ≥7 similar public repos **[S35]** | Differentiate with conservation check, in-transit protection, scripted race |
| P0 identity is not real auth (medium) | Judges may probe | State it plainly; Cognito is P1 |
| Lambda/AWS setup friction (medium) | First deploy can eat hours | Deploy a hello-world and the claim endpoint first (checkpoint A) |
| Repo-history rule (high consequence) | Disqualification **[S2]** | Commit from the first hour; no pre-event code |
| Student verification (medium) | Mandatory **[S1]** | Do it today |
| Concurrency demo flakiness (medium) | The race is the centrepiece | Run it many times; assert counts in code; keep a recorded fallback take |

**Assumptions:** 90-minute lease; bundle cap 20; radius 15 km; single organisation; one Region; synthetic data; the team can use AI coding tools and will list them.

---

## 24. Final recommendation and decision log

**Recommendation (EI):** build Option A — Amplify Hosting + one Lambda + one DynamoDB table — with fixed-size bundles created from explicit allocations, a claim that is a single conditional transaction with an in-transaction idempotency record, counters plus immutable events, and a visible conservation check. Ship P0 by 15:00 IST on 20 Dec, record the video with a scripted 20-way race, and submit by 20:00 IST.

### 24.1 Decision log
| ID | Decision | Alternatives considered | Reason | Label |
|---|---|---|---|---|
| D1 | Bundle = indivisible, created from an allocation | Per-volunteer quantity reservations | Simplest correct claim; quantity concurrency moves to allocation | EI |
| D2 | Counters on lot/request + immutable events | Overwrite quantity; pure event sourcing | Cheap conditions + audit | EI |
| D3 | Store `outstanding`, condition on it | Arithmetic in conditions | Expressions are not meant for attribute arithmetic (verify) | EI / HV |
| D4 | One table, ≤3 sparse GSIs | Several tables | Trace queries and transactions co-locate; either works | EI |
| D5 | GSI = discovery only | Trust the list | GSIs are eventually consistent **[S6]** | EB |
| D6 | In-transaction idempotency record + `ClientRequestToken` | Token only | Token expires in 10 min and returns no business response **[S4]** | EB / EI |
| D7 | Lazy lease expiry | Scheduled sweeper | Fewer services; correctness at claim time | EI |
| D8 | After pickup, no automatic return/reassign | Auto-return on cancel | Protects in-transit goods | EI |
| D9 | Amplify Hosting only | Gen 2 backend; latest Amplify | Stack fit, control of transactions **[S10, S11]** | EB / EI |
| D10 | No LLM in MVP | Strands/LLM intake parser | No measured benefit; strict-output and evaluation cost; never let a model decide a claim. If a parser is ever added: input = free-text note, output = strict JSON, uncertain → human form, no direct DB write, deterministic validation, non-AI fallback. Unmeasured | EI |
| D11 | Demand-change edit + release pulled into P0 | Keep in P1 | Brief names the hard part **[S1]**; low cost | EI |
| D12 | Demo role picker in P0 | Cognito now | Time; honest limit stated | EI |

### 24.2 Generate → evaluate → repair → re-evaluate
**Pass 2 (skeptic) and Pass 3 (repair)**
| Challenge | Finding | Repair |
|---|---|---|
| Is the problem real and seasonal? | Workflow evidence is for food rescue; winter-coat evidence is a US program's own statements; no India demand data | Labelled HV; thesis rests on the brief's pain, not on market claims |
| Is the competitor gap evidenced? | Most grid cells are "not found" | Reported as N, not absent; no gap asserted |
| Is the architecture too big? | Initial idea had five GSIs and Cognito in P0 | Cut to ≤3 sparse GSIs, Cognito to P1, optional services out |
| Can the data model preserve stock? | Naïve conditions would need arithmetic; cancel could double-restore | `outstanding` counter; cancel touches no counters |
| Can a demand change cause unsafe reassignment? | Auto-dissolve could affect reserved/in-transit goods | Auto only for unclaimed bundles (P1); never for reserved/in-transit |
| Does the demo prove backend behaviour? | A UI-only demo would not | Terminal race + DynamoDB console + logs in the video |
| Does it fit the time? | First schedule exceeded 29 h of work | Cut P0, set freeze at 15:00, submit at 20:00 |
**Pass 4 (same criteria):** problem reality still **unproven (HV)**; competitor claims now restrained; architecture minimal; stock correctness argued by invariants, **untested**; demand-change safe by policy, **untested**; demo proves backend behaviour **if** the race script is shown; time fit **marginal but achievable** with the P0 cut. Standards were not relaxed between passes.

---

## 25. Sources

All accessed 19 Dec 2026. "Date visible" is what the retrieved page showed.

| ID | Title (publisher) | URL | Date visible | Supports |
|---|---|---|---|---|
| S1 | Winter Hacks overview (WeMakeDevs) | https://www.wemakedevs.org/aws/winter | Stored copy retrieved 2026-12-19 06:29 UTC | Dates, six ideas, Blanket Run text, judging, AWS requirement, schedule, fast track |
| S2 | Rules (WeMakeDevs) | https://www.wemakedevs.org/aws/winter/rules | Last updated 16 Dec 2026 | Submission, AWS in demo, repo-history rule, judged-on-submission, eligibility |
| S3 | Announcing Winter Hacks (WeMakeDevs) | https://www.wemakedevs.org/blogs/announcing-winter-hacks | Published 7 Dec 2026 | Open theme; AWS open-source or cloud both allowed |
| S4 | TransactWriteItems API reference (AWS) | https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_TransactWriteItems.html | Not visible | ≤100 actions, 4 MB, atomic, no two actions on one item, client token 10 min, mismatch error |
| S5 | DynamoDB Transactions: how it works (AWS) | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html | Not visible | Serializable isolation, no indexes, conflicts cancel, propagation to GSIs |
| S6 | DynamoDB read consistency (AWS) | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html | Not visible | GSI reads eventual only; strong reads on tables |
| S7 | Lambda async error handling and retries (AWS) | https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html | Not visible | Two retries, 6 h for throttles, duplicates possible, DLQ/destinations |
| S8 | Understanding retry behavior in Lambda (AWS) | https://docs.aws.amazon.com/en_tw/lambda/latest/dg/invocation-retries.md | Not visible | Direct invocation: caller decides; code may have partly run |
| S9 | Welcome to Amplify Hosting (AWS) | https://docs.aws.amazon.com/amplify/hosting/userguide/welcome.html | Not visible | Latest Amplify recommended; Git-based hosting |
| S10 | How Amplify works (AWS Amplify docs) | https://docs.amplify.aws/vue/how-amplify-works/ | Not visible | Gen 1 maintenance, EOL 1 May 2027 |
| S11 | Amplify FAQs (AWS) | https://aws.amazon.com/amplify/faqs/ | Not visible | Latest Amplify on PostgreSQL; Gen 2 creates DynamoDB etc.; plans |
| S12 | Amplify pricing (AWS) | https://aws.amazon.com/amplify/pricing/ | Mentions 15 Jul 2025 credits change | SSR free figures; credits |
| S13 | AWS Free Tier serverless (AWS) | https://aws.amazon.com/free/serverless | Not visible | Lambda and DynamoDB always-free allowances |
| S14 | AWS Free Tier FAQs (AWS) | https://aws.amazon.com/de/free/faqs/ | Not visible | $200 credits; Free plan ends at 6 months or credits used |
| S15 | Free Tier update (AWS News Blog) | https://aws.amazon.com/pt/blogs/aws/aws-free-tier-update-new-customers-can-get-started-and-explore-aws-with-up-to-200-in-credits/ | Not visible | Credits mechanics |
| S16 | Our app (Food Rescue US) | https://foodrescue.us/our-app/ | Not visible | Claimable schedule; arrive and deliver steps |
| S16b | FAQ (Food Rescue US) | https://foodrescue.us/?p=18 | Not visible | Direct-transfer model; donor registration |
| S17 | Claim or Adopt a Rescue (Food Rescue US) | https://foodrescue.us/?p=2352 | Not visible | "I'll Do It" vs "Adopt" |
| S18 | Food Rescue US (App Store listing) | https://apps.apple.com/us/app/id6761080192 | Not visible | Agencies control what they accept; licensees track impact |
| S19 | How better mobile crowdsourcing can help combat food waste (Yale SOM Insights) | https://insights.som.yale.edu/insights/how-better-mobile-crowdsourcing-can-help-combat-food-waste-and-feed-the-hungry | Not visible | Adoption can thin the pool for new volunteers |
| S20 | Last Mile Food Rescue project report (SARE) | https://projects.sare.org/project-reports/flw24-003 | Refers to 2024 goals | Rescues posted for claim; routes and metrics recorded |
| S21 | 412 Food Rescue (App Store listing) | https://apps.apple.com/app/id1165397733 | Not visible | Release note on re-claim UI fix; developer reply |
| S22 | Second Helpings Atlanta (App Store listing) | https://apps.apple.com/us/app/id6754114331 | Not visible | Dispatch-line prompt on late drops |
| S23 | RescueLens (arXiv 2511.15698) | https://arxiv.org/html/2511.15698v1 | arXiv ID 2511 | Feedback volume at 412 Food Rescue |
| S24 | Food Rescue Hero (App Store listing and reviews) | https://apps.apple.com/app/id1518660483 | Not visible | Claim a rescue; guided steps; two reviews |
| S24b | Food Rescue Hero reviews (justuseapp) | https://justuseapp.com/en/app/1518660483/food-rescue-hero/reviews | 2026-04-06 | Aggregate rating, n=2 |
| S25 | trellyz deck (Georgia Tech HHL 2022) | https://hhl2022.chhs.gatech.edu/sites/default/files/downloads/HHL2022-ShelleyTaylor_trellyz.pdf | 17 Nov 2022 | Offers/requests, tasks, mapping |
| S26 | Coordinating aid and information (MIT Solve) | https://solve.mit.edu/solutions/85818 | Not visible | Trellyz portal and app |
| S27 | The Supply Chain Project (Idealist) | https://www.idealist.org/en/nonprofit/66bb795c8f7d40fab0e678a3056c94ec-the-supply-chain-project-encinitas | Not visible | Aligns nonprofits with logistics providers |
| S28 | Nonprofit partner resources (One Warm Coat) | https://www.onewarmcoat.org/about-us/our-work/become-a-nonprofit-partner/nonprofit-partner-resources/ | Not visible | No requests/wish lists; no guarantee of coats |
| S29 | Organizer guide (One Warm Coat) | https://www.onewarmcoat.org/organizer-resources/plan/organizer-guide/ | Not visible | Drive → partner flow; locator map |
| S30 | 3 easy ways to help families stay warm (AOL, syndicated) | https://www.aol.com/3-easy-ways-help-families-170019663.html | Not visible | Partner demand and shortage shares (secondary) |
| S31 | Share At Door Step (The Better India) | https://www.thebetterindia.com/341906/where-to-donate-clothes-books-toys-anushka-jain-share-at-door-step-ngos-artificial-intelligence/ | Not visible | Doorstep collection; algorithmic matching to NGO needs |
| S31b | Got old clothes? (LocalSamosa) | https://www.localsamosa.com/business/got-old-clothes-try-these-indian-brands-and-organisations-11752149 | Not visible | Matching by location, item type, NGO needs (press description) |
| S32 | SevaDeep (own site) and NGO directory profile | https://sevadeep.vercel.app/ · https://ngobase.org/profile/24348 | Not visible | Need view, pickup, tracking, photos |
| S33 | How Donatekart drives need-based donations (YourStory) | https://yourstory.com/2018/04/donatekart-driving-need-based-donations-making-ngos-effective | 2018 | Need-led in-kind model |
| S34 | Goonj (Scroll) | https://scroll.in/article/949893/scroll_in | Not visible | Matching material to field requirements |
| S35 | Public repos observed 19 Dec 2026 | https://github.com/AditiSinghal11/blanket-run · https://github.com/akshitabehls-ctrl/Winter_Hacks · https://github.com/suma-1506/blanket-run · https://github.com/sudhanshuxmaurya119-eng/blanket-run · https://github.com/RamamAgarwal/blanket-run · https://github.com/Ashisranjanpradhan/blanket-run · https://github.com/vivek0raon/blanket-run | Not visible | Same-event entries (snippets only; not exhaustive) |
