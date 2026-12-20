# Food Rescue US teardown for Blanket Run

Prepared 2026-12-20 for the Blanket Run team (AWS Winter Hacks). All sources accessed 2026-12-20. Time of last clock check: 13:16 IST, so about 1h44m to the 15:00 IST feature freeze and about 10h44m to the unconfirmed midnight deadline (computed by code).

Labels: **EB** evidence-backed, **EI** inference, **HV** needs validation. Status: **D** documented, **P** partial, **N** not publicly established (not evidence of absence), **X** stated not offered, **n/a** outside its model. Source IDs (S-nn) are listed in Section 16. R-numbers are the success criteria in section 1.2 of BLANKET_RUN_RESEARCH.md.

## 0 Decision summary

**Ten decisions** (read the Decision column first)

| # | Decision | Adopt / Adapt / Skip | Why | R | Label |
|---|---|---|---|---|---|
| 1 | One-tap single claim on a task card | Adopt | In-use at scale: 147,239 completed rescues in 2025 (S-13); button seen in S-20 | R5 | EB |
| 2 | Cancel in-app with notice requested | Adapt | Documented (S-02). Blanket Run version: release before pickup, no counter change | R8 | EB / EI |
| 3 | Human matching by Site Director | Adapt | Documented (S-03, S-10). Blanket Run: system proposes, coordinator confirms | R3, R4 | EB / EI |
| 4 | Task card with window, from-to names, distance, vehicle cue | Adapt | Observed in S-20. Cheap; vehicle cue maps to bundle size | R4, R5 | EB / EI |
| 5 | Agency mobile view to state needs | Adapt | Reported deployed (S-13). Add quantified, versioned edits | R2, R10 | EB / EI |
| 6 | Post-rescue accuracy feedback | Adapt | Documented (S-09). Blanket Run captures actual quantity at pickup and delivery | R11 | EB / EI |
| 7 | Onboarding redesign that doubled first-week rescues | Adapt (P1, 0.5 h) | Vendor-reported measured result (S-14); no baseline given | R13 | EB / HV |
| 8 | Auto-flag of repeated problems at a donor | Adapt (defer P2) | Deployed per S-13; useful for repeat shortfalls, not needed for the demo | R12 | EB / EI |
| 9 | Recurring adopt, badges, food-safety course, POS link, AI prediction, coverage map | Skip | Food-specific or growth features; no R-number advanced in the hours left | R13 | EI |
| 10 | Any public claim about its concurrency or stock | Skip | Status N or n/a; claim only what Blanket Run proves itself | R1, R5 | EB |

**Five gaps or differentiators that survive the evidence**

1. Concurrent claim and retry handling (R5, R7): status N. Prove with the scripted 20-way race and replay.
2. Mid-route demand change that protects goods in transit (R9, R10): status N for protection, P for a human route via Site Director (S-09). Prove with the in-transit edit scene.
3. Distinguishable quantities with a live conservation check (R11): status P (aggregate reports, S-13). Prove with the conservation panel.
4. Stock by collection point (R1, R6): status n/a, a scope difference, not a weakness. Durable goods wait at points, so a ledger is needed.
5. Quantified, versioned shelter requests (R2, R10): status P (needs stated, S-04; versioning N). Prove with the version history.

**Safe to say publicly** (each is sourced in Section 12): volunteers claim one rescue or adopt a recurring one (S-06); cancel is in-app with notice requested (S-02); direct transfer, no warehouse (S-04); a Site Director matches food to agencies (S-03).

**Avoid saying:** that inventory or concurrency handling is a weakness of Food Rescue US; that its matching is only manual; that an AI tool is deployed; any undated location or state count; anything about screens behind a login.

**Five most valuable human checks** (full list in Section 14): H-01 read both Terms of Service first; H-02 view the live schedule and claim flow as a rescuer if permitted; H-03 ask a Site Director how simultaneous claims resolve; H-04 read p. 7 of the 2025 report on the AI tool; H-05 confirm the location count by counting the list on S-11.

## 1 Scope, method and access limits

Scope: Q1 to Q17 as set in the brief. Method: first-party pages (class A) first, then store listings (B), independent press and research (C), reviews (D) last. The attached file was read in full before searching.

Fetch counts: 31 page and document fetches, 5 searches, 5 browser-pane views (sign-up, log-in, app rescuer terms, the homepage dashboard image, and one guessed path described in Section 15). Ledger: 35 sources, of which 30 were fetched or viewed and 5 were seen only as search snippets.

**Access limits**

- Page text came through a summarising fetch tool, so wording is paraphrased and stat-box labels in PDFs may be mis-mapped. Sign-up, log-in and rescuer-terms pages were read directly in the browser pane.
- Not observable without an account: the rescuer schedule filters, rescue detail screen, claim confirmation, adopt agreement screen, cancel flow, My FRUS lists, donor screens, agency screens, notifications and the notification-preferences page.
- Store screenshots: S-21 shows six image slots and S-22 five, with no descriptions retrieved. Their contents are not described here (see H-06).
- Nothing was submitted, no account was created and no message was sent.

**Counts of statuses in the Section 5 inventory:** D = 44, P = 11, N = 17, X = 1, n/a = 2 (total 75 rows).

### 1.1 Requirements spine (from BLANKET_RUN_RESEARCH.md)

| ID | Requirement (paraphrased) | Source in attached file |
|---|---|---|
| R1 | Collection point has inspectable blanket and jacket stock | 1.2 |
| R2 | Shelter creates and updates a quantified request | 1.2 |
| R3 | System proposes stock for an outstanding request | 1.2 |
| R4 | Pickup bundle created from an explicit allocation | 1.2 |
| R5 | N of 2 or more concurrent claims on one bundle: exactly one succeeds | 1.2 |
| R6 | Concurrent quantity reservations never exceed usable stock | 1.2 |
| R7 | Retried or duplicate request creates no duplicate reservation or movement | 1.2 |
| R8 | Cancel before pickup returns stock exactly once | 1.2 |
| R9 | Picked-up stock is never silently returned or reassigned | 1.2 |
| R10 | Request change is a new auditable version; committed deliveries protected | 1.2 |
| R11 | Expected, reserved, collected, delivered, quarantined or missing, outstanding are distinguishable | 1.2 |
| R12 | Coordinator can see and resolve important exceptions | 1.2 |
| R13 | The journey runs on the deployed app | 1.2 |

Roles (sections 4, 6): Operator, Shelter, Volunteer, Coordinator; donors are not users. Stock is lots; a bundle is a fixed, indivisible quantity for one request. Scope (section 21): P0 about 15 h, P1 six ordered items, P2 excluded list. The Food Rescue US column of section 10.2 is handled cell by cell in Section 13.

### 1.2 Research plan as executed

| Area | Best first source | Question answered |
|---|---|---|
| Q1, Q16 | S-01, S-11, S-13 | Model, surfaces, scale with dates |
| Q2 | S-18, S-19, S-17 | Roles, fields, terms |
| Q3, Q4 | S-03, S-07, S-09 | Donor intake, agency needs |
| Q5 | S-03, S-10, S-26 | Who matches |
| Q6, Q7 | S-06, S-20 | Schedule view, claim, adopt |
| Q8, Q9, Q10 | S-02, S-04, S-09 | Cancel, execution, changes |
| Q11 | S-13, S-09 | Reporting and stock |
| Q12 to Q15 | S-21, S-22, S-16, S-17 | Support, privacy, UX, pain |
| Q17 | S-34, S-35 | Food Rescue Hero kept separate |

## 2 Product snapshot

| Fact | Value | Date on source | Source | Label |
|---|---|---|---|---|
| Organisation | Stamford, CT nonprofit; proprietary web-based app for donors, volunteers, agencies | Page modified 2026-10-28 | S-01 | EB |
| Surfaces | Web app (sign-up and log-in at app.foodrescue.us), iOS app, Android app, desktop sign-up | 2026-10-02 | S-03 | EB |
| History | Founded 2011 as Community Plates; renamed 2017 with a new app version | 2025-03-25 | S-08 | EB |
| Locations, current | 54 locations in 25 states and D.C. | 2026-12-17 | S-11, S-12 | EB |
| Locations, homepage | Same count: 54 in 25 states and D.C. | 2026-10-28 | S-01 | EB |
| Locations, 2025 report | 51 communities in 25 states and D.C. | Report for 2025, uploaded 2026-07 | S-13 | EB |
| Locations, stale or conflicting | 39 in 22 states (FAQ); 44 in 23 states (2024 report); 27 states (Play description) | 2024-07-23; 2025-08 upload; 2026-12-19 | S-04, S-14, S-22 | EB |
| Operating models | Food Rescue US-branded sites led by Site Directors, plus partner nonprofits using the app | 2026-12-17 | S-11 | EB |
| 2025 results | 35,844,515 meals; 43,013,418 lb; 147,239 completed rescues (stat-box mapping partly inferred) | Report for 2025 | S-13 | EB |
| 2024 results | 131,968 rescues; about 31.1 million meals; 3,707 agencies; 24,035 registered volunteers | Report for 2024 | S-14 | EB |
| Rescue length | About 30 minutes on average; rescues run seven days a week | 2026-10-02 | S-03 | EB |
| Pounds per meal | 1.2 lb per meal implied by the 2025 figures (EI, computed); the report states no formula | Report for 2025 | S-13 | EI |
| Rescues per day | About 403 in 2025 (147,239 / 365, EI, computed) | Report for 2025 | S-13 | EI |
| Funding scale | About 1.6 million USD operating budget | Report for 2024 | S-14 | EB |
| Software licensing | Offered to nonprofits for a fee; amount and licensee count not stated | 2025-10-06 | S-09 | EB |
| App Store | 5.0 from 8 ratings; version 1.30.1 latest; all release notes generic | No year shown | S-21 | EB |
| Google Play | 500+ downloads; updated 2026-12-19; description claims over 150,000 deliveries | 2026-12-19 | S-22 | EB |

Donor count: the 2025 fetch showed 5,027 registered donors and the 2024 report shows 5,027 donors worked with. This looks like a mis-mapped stat box, so no donor figure is used (see Section 15).

## 3 Roles and surfaces

| Role | Sign-up or entry path | Known permissions | Known screens | Blanket Run role | Label |
|---|---|---|---|---|---|
| Rescuer (volunteer) | App store or desktop sign-up; email and password or Google (S-03, S-18) | View schedule, claim one, adopt recurring, cancel, give feedback (S-02, S-06, S-09) | Claim A Rescue schedule (S-20); My FRUS and My Rescues named (S-06) | Volunteer | EB |
| Food donor | Sign up in app, then paired with a site (S-03); older FAQ says contact Site Director (S-04) | List quantity and type, set pickup window, track donation (S-09) | Not observable without an account | Not a user; Operator records on their behalf | EB |
| Restaurant donor | DonorLink, free tool linked to point of sale; Toast marketplace (S-07) | Log surplus through existing system (S-07) | Not observable | Same as donor | EB |
| Agency partner | Contact local Site Director (S-03, S-04) | State needs and delivery details; storage capability; report closures (S-04, S-09) | Agency mobile interface (S-13); screens not observable | Shelter | EB |
| Site Director, Site Co-Director | Volunteer-based leader; launch-a-site route; 90-day training (S-10) | Create schedule, match food to agencies, recruit volunteers (S-10) | Site map with coverage mode (S-13); other screens not observable | Coordinator | EB |
| Site Coordinator | Named in press only (S-28) | N | N | Coordinator (HV) | EB / HV |
| Quick Response Team | Site staff tool named in the 2024 report (S-14) | Handle last-minute rescues (S-14) | N | Coordinator (HV) | EB / HV |
| Licensee organisation | Contact for pricing (S-09) | Run own program on the software (S-09) | N | n/a (single organisation in P0) | EB |

Mapping gap: no Operator equivalent exists in a direct-transfer model, because food does not wait at a collection point (S-04). The Operator role is a scope difference, not a weakness.

**Public sign-up and log-in fields (viewed 2026-12-20, S-18, S-19)**

- Sign-up shows: email address, password (8 or more characters with a number and an uppercase letter), repeat password, a sign-up button, a Google sign-up option, a log-in link and a Contact Us link.
- Log-in shows: email, password with a visibility toggle, log-in button, Google log-in, a forgot-password link, a sign-up link and one link labelled Terms of Service and Privacy Policy that points to a rescuer-specific terms page (S-17).
- No role selector is visible on either page. How a donor or agency account is created or vetted is N.

## 4 End-to-end workflow as documented

| Step | What happens | Source | Status |
|---|---|---|---|
| 1 | Site Director finds surplus food and chooses collection days and times | S-10 | D |
| 2 | Donor lists quantity, type and pickup window in the app; restaurants may log through DonorLink | S-09, S-07, S-31 | D |
| 3 | Agency has stated needs, delivery details, storage and closures | S-04, S-09, S-13, S-31 | D |
| 4 | Site Director matches the donation to an agency; matching rules not described | S-03, S-07 | D for actor, N for rules |
| 5 | Rescue appears on the schedule with date, pickup window, donor, agency, distance, drive time, vehicle cue | S-20, S-28, S-32 | D |
| 6 | Volunteer browses the schedule; filter options not observable | S-02, S-20 | P |
| 7 | Volunteer taps the single-claim button, or adopts a recurring series after an agreement checkbox | S-06, S-20, S-28 | D |
| 8 | Claimed rescue appears under upcoming and personal lists | S-06 | D |
| 9 | Volunteer may cancel in-app; notice requested, no fixed window; replacement sought | S-02, S-04, S-33 | D for cancel, P for replacement |
| 10 | Volunteer arrives at the donor at the chosen time and follows in-app directions | S-02 | D |
| 11 | If there is too much food, volunteer takes what fits, tells the Site Director, may make a second trip | S-04 | D |
| 12 | Volunteer drives to the agency listed in the app | S-02 | D |
| 13 | App shows volunteer impact; volunteer gives feedback after the rescue | S-02, S-09 | D |
| 14 | Reports aggregate meals, pounds and food types | S-04, S-09, S-13 | D |

**Undocumented transitions (status N):** what the system does at the moment of a claim (lock, hide, notify); what happens when two volunteers tap the claim control together; who is alerted on cancel; how a cancelled rescue is re-listed; any pickup confirmation or quantity entry; any delivery confirmation or proof; what happens when an agency changes needs after a match.

## 5 Feature inventory

Decision applies to Blanket Run. Hour figures are in Section 11. Button names appear in backticks.

| ID | Feature | Role | What it does (paraphrased) | Status | Sources | R | Decision | Reason | Label |
|---|---|---|---|---|---|---|---|---|---|
| F-01 | Create account with email and password | Any | Password needs 8 or more characters, a number and an uppercase letter | D | S-18 | R13 | Skip | P0 uses a demo role picker; Cognito is P1 | EB |
| F-02 | Sign up or log in with Google | Any | Offered on both public pages | D | S-18, S-19 | R13 | Skip | Not worth P0 hours | EB |
| F-03 | Log in screen with forgot-password link | Any | Email, password, visibility toggle, log-in button | D | S-19 | R13 | Skip | Out of P0 scope | EB |
| F-04 | Contact Us link to a national contact page | Any | Present on sign-up and log-in | D | S-18, S-19 | n/a | n/a | No equivalent needed | EB |
| F-05 | Role choice or vetting at sign-up | Any | Role choice not visible on the public form; vetting route not established | N | S-18, S-04 | R13 | n/a | See H-02 | EB |
| F-06 | Rescuer terms: able to lift and drive, must use the software, risk release, confidentiality, photo use | Rescuer | Accepted by volunteering | D | S-17 | n/a | Skip | Legal text is outside the demo | EB |
| F-07 | Promotional-email preferences page named in the policy | Any | Path stated; page not observable without an account | P | S-17 | n/a | Skip | Not observable without an account | EB |
| F-08 | In-app tutorial for new rescuers; prompt to save homepage link | Rescuer | Tutorial exists; its content is not observable | P | S-02, S-04 | R13 | Adapt | Three first-run hints, P1 about 0.5 h | EI |
| F-09 | Redesigned onboarding flow that more than doubled first-week rescues | Rescuer | Vendor-reported result; no baseline or sample given | D | S-14 | R13 | Adapt | Keep first run short; effect size unverified | EB for report, HV for effect |
| F-10 | Schedule grouped by date with a count of rescues available that day | Rescuer | Banner shows the date and a count (four in the example) | D | S-20 | R5 | Adapt | Group open bundles by needed-by date | EB / EI |
| F-11 | Rescue card: pickup window, donor name and town, agency name and town | Rescuer | Seen in the screenshot, before any claim | D | S-20 | R4 | Adapt | Names and locality before claim fit Blanket Run; addresses only after claim | EB / EI |
| F-12 | Card shows distance (7 mi) and drive time (13 min) | Rescuer | Seen in the screenshot | D | S-20 | R4 | Adapt | Haversine from coarse coordinates, P1 about 0.25 h | EB / EI |
| F-13 | Card shows a vehicle-size cue (SUV with seats down) | Rescuer | Tells the volunteer the load size | D | S-20, S-04 | R4 | Adapt | Fits-in-car or fits-in-van tag from bundle quantity, P1 about 0.25 h | EB / EI |
| F-14 | Info control on the card | Rescuer | Present; its content is not observable | P | S-20 | n/a | n/a | Not observable without an account | EB |
| F-15 | Apply Filters control on the schedule | Rescuer | Present; options not observable | P | S-20 | n/a | Skip | One board, no filters in P0 | EB |
| F-16 | Notification bell with unread count | Rescuer | Present; what triggers it is not established | P | S-20 | n/a | Skip | Notifications are P2 | EB |
| F-17 | Single-claim button | Rescuer | Claims a one-time rescue | D | S-06, S-20, S-28 | R5 | Adopt | Core of the demo; Blanket Run makes it one conditional transaction | EB |
| F-18 | Adopt: preview of up to ten next rescues in a series, agreement checkbox, confirm | Rescuer | Claims a recurring series | D | S-06 | n/a | Skip | Bundles are one-off; recurring adds nothing in a drive | EI |
| F-19 | Upcoming Rescues and My Rescues lists | Rescuer | Claimed rescues appear in personal lists | D | S-06 | R5 | Adapt | A My run view is already in P0 | EB / EI |
| F-20 | What a claim does to the listing for other volunteers | Rescuer | Not stated | N | S-06, S-02, S-20 | R5 | n/a | H-02; Blanket Run proves its own behaviour | EB |
| F-21 | Limit on claims per volunteer | Rescuer | A limit is not stated on the page read | N | S-06 | R5 | Adapt | Per-volunteer cap is P1 about 0.5 h; research notes crowding of newcomers (S-27) | EB / EI |
| F-22 | Eligibility or vetting before claiming | Rescuer | Background checks and vetting not addressed in the FAQ | N | S-04 | n/a | n/a | Cannot be judged | EB |
| F-23 | Cancel a claimed rescue in-app; notice requested, no fixed window stated on the pages read | Rescuer | Cancel inside the app with as much notice as possible | D | S-02, S-04 | R8 | Adapt | Release before pickup returns the bundle with no counter change (attached file, section 15.3) | EB for the feature, EI for the adaptation |
| F-24 | Cover when a recurring volunteer is unavailable | Rescuer | Stated as support for adopters | D | S-02 | n/a | Skip | Recurring is skipped | EB |
| F-25 | Who is alerted on cancel and how a replacement is found | Site Director | Purpose stated as finding someone else; mechanism not established | P | S-02, S-33 | R8, R12 | Adapt | Coordinator exception queue with a re-listed bundle | EB / EI |
| F-26 | Directions for pickup and drop-off in the app | Rescuer | Followed on arrival | D | S-02, S-25 | R4 | Adapt | Show from-to and receiving window on a claimed bundle | EB / EI |
| F-27 | Each rescue lists addresses, quantity and particulars | Rescuer | Whether before or after claim is not established | D | S-04 | R4 | Adapt | Blanket Run reveals exact addresses only after claim | EB / EI |
| F-28 | Expected amount shown so the volunteer can judge vehicle fit | Rescuer | Stated in the FAQ | D | S-04 | R11 | Adapt | Show bundle quantity on the card | EB / EI |
| F-29 | Too much food: take what fits, tell the Site Director, extra trip welcome | Rescuer | Human procedure for partial loads | D | S-04 | R11, R12 | Adapt | Actual-quantity entry opens a shortfall exception in P0 | EB / EI |
| F-30 | Pickup confirmation action in the app | Rescuer | Not established | N | S-02, S-04, S-09 | R9 | n/a | Blanket Run proves a confirm-pickup transaction | EB |
| F-31 | Feedback after a rescue to confirm accuracy | Rescuer | Listed among rescuer features | D | S-09 | R11 | Adapt | Actual quantity at pickup and delivery in P0 | EB / EI |
| F-32 | Delivery step: agency listed, volunteer impact shown | Rescuer | Impact shown after delivery | D | S-02 | R11 | n/a | No impact metric in Blanket Run | EB |
| F-33 | Delivery confirmation by agency or volunteer | Rescuer, agency | Not established | N | S-02, S-09, S-21 | R9, R11 | n/a | Blanket Run proves a confirm-delivery transaction | EB |
| F-34 | Proof of delivery (photo or signature) | Rescuer | Not established | N | S-02, S-09 | n/a | Skip | Photo proof is P2 in the attached file | EB |
| F-35 | Digital badge for fast ID at pickup (Rescuer ID Mode) | Rescuer | Described in the 2024 report | D | S-14 | n/a | Skip | Not needed | EB |
| F-36 | Badges and milestones | Rescuer | Volunteer recognition | D | S-13, S-14, S-21 | n/a | Skip | Growth feature | EB |
| F-37 | Invite others from the app | Rescuer | Reported in the 2025 report | D | S-13 | n/a | Skip | Not needed | EB |
| F-38 | Donor lists quantity and type, sets pickup window, tracks the donation | Donor | Listed as donor features of the licensed app | D | S-09 | R1 | Adapt | Operator records the lot on the donor's behalf in P0 | EB / EI |
| F-39 | Restaurant logging through DonorLink and point of sale | Donor | Free tool on the Toast marketplace; beta per the 2025 report | P | S-07, S-13 | n/a | Skip | Food and point-of-sale specific; sources differ on beta | EB |
| F-40 | Fields DonorLink captures (type, quantity, timing) | Donor | Not stated on the page | N | S-07 | R1 | n/a | Cannot be judged | EB |
| F-41 | One-off versus recurring donor set-up | Donor | Recurring rescues exist; donor-side setting not established | P | S-06, S-27 | n/a | Skip | Not needed | EB |
| F-42 | Agency states food needs and delivery details | Agency | Stated in the FAQ and mission pages | D | S-04, S-08 | R2 | Adapt | Quantified shelter request in P0 | EB / EI |
| F-43 | Agency specifies food storage capability | Agency | Listed on the licensee page | D | S-09 | n/a | Skip | Blanket Run uses receiving windows | EB |
| F-44 | Agency mobile interface: profile, needs, incoming rescues | Agency | Reported deployed | D | S-13 | R2 | Adapt | Shelter view with incoming bundles | EB / EI |
| F-45 | Agency sets preferences for incoming donations | Agency | Store listing wording is preferences, not accept or refuse | D | S-21 | R2 | Adapt | Maps to category, size band and minimum grade | EB / EI |
| F-46 | Agency accepts, refuses or changes one specific offered donation | Agency | Not established | N | S-03, S-04, S-09 | R10 | n/a | Blanket Run proves receipt with rejected counts | EB |
| F-47 | Agency tells the Site Director of closures or schedule changes | Agency | Human route for changes | D | S-09 | R10 | Adapt | Shelter cannot-receive becomes a blocked exception, P1 | EB / EI |
| F-48 | Site Director matches donated food to an agency | Site Director | A person decides | D | S-03, S-07, S-10 | R3 | Adapt | Coordinator confirms system proposals | EB / EI |
| F-49 | Rules or algorithm used for matching | Site Director | 2017 press describes an algorithm; current pages state no rules | P | S-26, S-14, S-08 | R3 | n/a | Do not characterise their matching | EB |
| F-50 | Site Director builds and maintains the rescue schedule | Site Director | Posts rescues and signs up volunteers | D | S-10 | R4 | Adapt | Coordinator confirmation creates bundles | EB / EI |
| F-51 | Site Director picks collection days and times | Site Director | Chosen per donor | D | S-10 | n/a | Skip | Not needed | EB |
| F-52 | Site Directors choose volunteers to notify and wait a week before re-contact | Site Director | Reported by 2021 research | P | S-27 | n/a | Skip | Notifications are P2; 2021 snapshot | EB |
| F-53 | Quick Response Teams for last-minute rescues | Site staff | Named as a site staff tool | D | S-14 | R12 | Skip | Urgency ordering is enough | EB |
| F-54 | Auto-flag of recurring problems, such as a donor repeatedly showing no food | Site Director | Reported deployed | D | S-13 | R12 | Adapt | Repeat-shortfall flag, P2 about 1 h | EB / EI |
| F-55 | Coverage mode on the site map | Site Director | Shows where recruiting is needed | D | S-13 | n/a | Skip | Not needed | EB |
| F-56 | AI tool predicting when schedule changes are needed | Site Director | Reported as built; deployment status not stated | P | S-13, S-14 | n/a | Skip | 2024 report calls AI exploratory; do not claim | EB |
| F-57 | Reporting of meals, pounds, food types by community | Site Director | Reports and analytics hosted in the app | D | S-04, S-09 | R11 | Adapt | Conservation panel in P0 | EB / EI |
| F-58 | Annual totals: 147,239 completed rescues in 2025 | Public | Published in the impact report | D | S-13 | n/a | n/a | Cite only with date and source | EB |
| F-59 | Formula converting pounds to meals | Public | Not stated | N | S-13 | n/a | n/a | Do not compare meal figures | EB |
| F-60 | Audit trail of each state change | System | Not established | N | S-02, S-04, S-09, S-13 | R12 | n/a | Blanket Run writes an event per transaction | EB |
| F-61 | Behaviour when two volunteers claim the same rescue | System | Not established | N | S-02, S-04, S-06, S-20, S-21, S-22 | R5 | n/a | Prove with the scripted race | EB |
| F-62 | Retry and duplicate-request handling | System | Not established | N | S-02, S-04, S-06, S-21, S-22 | R7 | n/a | Prove with replay of the same key | EB |
| F-63 | In-app food-safety course (Learn) with videos, quizzes, badges | Rescuer | Reported launched | D | S-13 | n/a | Skip | Food-safety specific | EB |
| F-64 | Support: ask the Site Director; national phone and email | All | Escalation goes to the Site Director during a rescue | D | S-02, S-04 | R12 | Adapt | Coordinator exception queue | EB / EI |
| F-65 | Accessibility statement or features | All | Not found on the pages read | N | S-02, S-04 | n/a | n/a | Blanket Run keeps large tap targets | EB |
| F-66 | Store privacy labels | All | App Store lists contact info, identifiers, usage data; Play lists personal info, photos and three more types, no sharing | D | S-21, S-22 | n/a | Adapt | Collect no personal data in the demo | EB / EI |
| F-67 | Written policy on personal data collected | All | Website policy names IP address and email; conflicts with F-66 | D | S-16, S-17 | n/a | n/a | Conflict reported in Section 15 | EB |
| F-68 | Surfaces: web app, iOS, Android | All | Live listings and pages | D | S-01, S-21, S-22 | R13 | Adopt | Responsive web app deployed on Amplify | EB / EI |
| F-69 | Software licensing to partner nonprofits | Licensee | Fee unstated | D | S-09 | n/a | Skip | Single organisation | EB |
| F-70 | Insurance cover for volunteers | Rescuer | Terms say health, medical, disability and workers' compensation cover is not maintained | X | S-17 | n/a | n/a | Outside the hackathon scope | EB |
| F-71 | Holding stock at a collection point | System | Model is direct donor-to-agency transfer without a warehouse | n/a | S-04, S-05 | R1 | n/a | A scope difference, not a weakness | EB |
| F-72 | Reserving a quantity of stock for a request | System | Task-level claim of a whole rescue; stock not held | n/a | S-04, S-06 | R6 | n/a | A scope difference, not a weakness | EB / EI |
| F-73 | Condition or usable quantity of goods | Donor, rescuer | Type and quantity are listed; condition fields not established | N | S-09, S-04 | R11 | n/a | Blanket Run keeps a quarantine bucket | EB |
| F-74 | System-tracked partial fulfilment of an agency's need | System | Not established; human procedure in F-29 | N | S-04, S-09 | R11 | n/a | Blanket Run keeps outstanding per request | EB |
| F-75 | Demand change after match or in transit handled in the app | System | Not established; human route in F-47 | N | S-09, S-13 | R10 | n/a | Blanket Run proves in-transit protection | EB |

## 6 Mechanisms in production

Level means In-use (a class A or B source says it operates, ideally with scale) or Outcome-evidenced (a source also reports measured results). Only M-05 reaches the second level, and its result is vendor-reported.

| ID | Mechanism | Evidence it operates (source, date, scale) | Level | Problem it solves | Preconditions | Transfers to blankets? | Blanket Run action | Label |
|---|---|---|---|---|---|---|---|---|
| M-01 | Self-service claim of posted rescues | S-02 (2026-08-12), S-20, S-28 (2025-04-02); 147,239 completed rescues in 2025 (S-13) | In-use | Fills tasks without a dispatcher phoning around | A person posts matched rescues; volunteers exist | Yes | Adopt, as a conditional transaction | EB |
| M-02 | Adopt a recurring series | S-06 (undated); S-27 (2021-04-08) reports heavy adoption can crowd newcomers; no figures retrieved | In-use | Guarantees weekly pickups get done | Recurring donors | No | Skip | EB |
| M-03 | Site Director matching and schedule curation | S-03 (2026-10-02), S-10 (2026-03-18); 54 locations (S-11, 2026-12-17) | In-use | Human judgement on donor and agency fit | Trained local leader; 90-day programme | Partly | Adapt: system proposes, coordinator confirms | EB / EI |
| M-04 | In-app cancel with notice requested | S-02 (2026-08-12), S-04 (2024-07-23); no scale | In-use | Frees a task early so someone else can take it | Someone finds a replacement | Yes | Adapt: release before pickup | EB / EI |
| M-05 | Redesigned volunteer onboarding | S-14 (2025-08 upload): first-week rescues more than doubled; no baseline | Outcome-evidenced (vendor-reported) | Newcomers dropping off in week one | Steady volunteer inflow | Partly | Adapt: three first-run hints, P1 | EB / HV |
| M-06 | Auto-flag of recurring problems at a donor | S-13 (2025 report); no scale | In-use | Spots repeated empty pickups | History of recurring pickups | Partly | Adapt: repeat-shortfall flag, P2 | EB / EI |
| M-07 | Agency mobile interface for needs and incoming rescues | S-13; no scale | In-use | Keeps agency needs current | Agency staff with phones | Yes | Adapt: shelter view | EB / EI |
| M-08 | Rescue card with window, names, distance, drive time, vehicle cue | S-20 (2026-02 upload, screenshot) | In-use | Volunteers self-select feasible tasks | Geocoded places | Yes | Adapt: bundle card | EB / EI |
| M-09 | Post-rescue feedback on accuracy | S-09 (2025-10-06); no scale | In-use | Accuracy check after the fact | Volunteers respond | Yes | Adapt: actual quantity at pickup and delivery | EB / EI |
| M-10 | Aggregated impact reporting | S-13: 35,844,515 meals in 2025; conversion formula not stated | In-use | Reporting to funders and sites | Consistent weights | Partly | Adapt: conservation panel | EB / EI |
| M-11 | Direct transfer, no warehouse | S-04 (2024-07-23), S-05; 54 locations | In-use | Moves fresh food without storage | Same-day timing | No | Skip; see T-03 | EB |

## 7 Mechanisms that do not transfer

| ID | Item | Reason | Sources | Label |
|---|---|---|---|---|
| T-01 | Food-safety rules: ServSafe for Site Directors, Learn course, safe-handling language | Specific to edible food; blankets and jackets have no handling certification | S-01, S-13 | EB |
| T-02 | Perishability windows and same-day direct transfer | Donated clothing can wait at a point; time pressure is lower | S-03, S-04 | EB / EI |
| T-03 | Direct transfer with no stock held | Blanket Run holds durable goods at collection points, so R1 and R6 need a ledger | S-04, S-05 | EB |
| T-04 | Donor point-of-sale integration (DonorLink, Toast) | Clothing donors are not restaurants | S-07 | EB |
| T-05 | Food-donation tax and liability protections | Food-donation law; not clothing law | S-03, S-04 | EB |
| T-06 | Meals, pounds and CO2 impact metrics | Food units; no formula stated either | S-13 | EB |
| T-07 | Weekly recurring donors and adopt flow | Winter drives are seasonal and one-off | S-06, S-27 | EB / EI |
| T-08 | Site Director network and software licensing | Multi-site operating model; Blanket Run is single organisation in P0 | S-09, S-10 | EB |
| T-09 | Volunteer driver waiver and insurance terms | Legal text specific to the organisation | S-17 | EB |

## 8 Gap register against R1 to R13

Gap types: stated absence, not publicly established, outside its model. Status N means not publicly established in the sources checked, not evidence of absence.

| ID | R | Food Rescue US status | Gap type | Sources checked | How to verify | How Blanket Run proves its own version in the demo | Label |
|---|---|---|---|---|---|---|---|
| G-01 | R1 | n/a | Outside its model | S-04, S-05, S-08 | None needed | Stock panel per point with unbundled, bundled and quarantined buckets | EB |
| G-02 | R2 | P | Not publicly established (quantities, edit rules) | S-04, S-08, S-09, S-13, S-21 | H-03 | Create, then edit, a quantified request with version history | EB |
| G-03 | R3 | P | Not publicly established (matching rules) | S-03, S-08, S-10, S-14, S-26 | H-03 | Proposals shown with a plain-language reason | EB |
| G-04 | R4 | P | Not publicly established (quantity recorded per match) | S-04, S-10, S-20 | H-02 | Confirm an allocation; lot and request counters move together | EB / EI |
| G-05 | R5 | N | Not publicly established | S-02, S-04, S-06, S-20, S-21, S-22, S-28 | H-02, H-03 | Scripted 20-way race: one success, nineteen conflicts | EB |
| G-06 | R6 | n/a | Outside its model | S-04, S-06 | None needed | Parallel allocations never exceed unbundled stock | EB / EI |
| G-07 | R7 | N | Not publicly established | S-02, S-06, S-21, S-22 | H-03 | Replay of the same key returns the original result | EB |
| G-08 | R8 | P | Not publicly established (system effect of cancel) | S-02, S-04, S-33 | H-02 | Release before pickup returns the bundle; no counter changes | EB / EI |
| G-09 | R9 | N | Not publicly established | S-02, S-04, S-09 | H-03 | No transition from picked-up back to available; cancel opens an exception | EB |
| G-10 | R10 | P | Not publicly established (versioning, in-transit rules) | S-09, S-13 | H-03 | Shelter lowers need in transit; delivery untouched; coordinator sees options | EB |
| G-11 | R11 | P | Not publicly established (per-rescue quantity states) | S-04, S-09, S-13 | H-02 | Conservation panel balances after a short pickup | EB |
| G-12 | R12 | P | Not publicly established (exception queue screen) | S-10, S-13, S-14 | H-02 | Exceptions-first coordinator view | EB |
| G-13 | R13 | D | No gap; production app is live | S-01, S-03, S-21, S-22 | None needed | Deployed Amplify URL, DynamoDB console and logs on screen | EB |

## 9 User-pain evidence

| Source | Date | Sample size | Topic | Verdict |
|---|---|---|---|---|
| App Store reviews (S-21) | Jul 14, Jul 18, Jul 30; year not shown | 3 reviews, 8 ratings, 5.0 average | Ease of use, badges, a Site Director scheduling on the go | Anecdote; no claim or cancel topics |
| Google Play (S-22) | 2026-12-19 | 0 reviews shown; 500+ downloads | None | Not meaningful |
| G2 listing (S-30) | 2026-12-01 per fetch; 2026-06-21 per snippet | 1 rating, text not retrievable | Licensee-side product listing | Not meaningful; dates conflict |
| Yale SOM research summary (S-27) | 2021-04-08 | Tens of thousands of donations, thousands of volunteers (one paper) | Heavy adoption can leave fewer open rescues for newcomers | Pattern per researchers; figures not retrieved; 2021 |
| Modern Farmer (S-25), Fox5 (S-28) | 2024-08-05; 2025-04-02 | 2 articles | General coverage; claim button described | No pain reported on these topics |
| Double-claiming | All sources above plus 5 searches | 0 relevant items found | Two volunteers claiming one rescue | None found; not the same as absent |
| Cancellations and late drops | All sources above | 0 relevant items found | Cancels, no-shows, lateness | None found; only the policy text in S-02 |

Food Rescue Hero reviews are a separate product and are excluded here.

## 10 Data model and UX patterns

**Documented or observed entities** (kept separate from inference)

| Entity | What the sources show | Source | Blanket Run entity |
|---|---|---|---|
| Site | Location label in the app header (Fairfield County, CT in the screenshot) | S-20, S-11 | Collection point or coordinator area |
| Rescue | Date, pickup window, donor name and town, agency name and town, distance, drive time, vehicle cue, info | S-20 | Bundle (from a lot, for a request) |
| Rescue series | Recurring set; adopt previews up to ten upcoming rescues | S-06 | None; skipped |
| Account | Email and password, or Google | S-18, S-19 | Actor |
| Roles | Rescuer, donor, agency, Site Director, licensee | S-03, S-09, S-10 | Volunteer, Operator (donor side), Shelter, Coordinator |
| Donation | Quantity, type, pickup window, tracking | S-09 | Lot and receive event |
| Agency profile | Needs, delivery details, storage, closures | S-04, S-09, S-13 | Shelter and request |
| Feedback after rescue | Accuracy check | S-09 | Pickup and delivery quantities |
| Notification | Bell with count; promotional preferences | S-20, S-17 | None in P0 |
| Badges, impact metrics | Milestones; meals and pounds | S-13, S-14 | None; skipped |

**Entities inferred (EI, not documented)**

| Inferred entity | Why inferred | Blanket Run entity |
|---|---|---|
| Claim record linking a rescue to one volunteer | A personal rescue list exists (S-06) | Reservation |
| Rescue state (open, claimed, completed, cancelled) | Cancel and completed counts exist (S-02, S-13) | Bundle status |
| Match record linking a donation to an agency | Site Director matches (S-03) | Allocation on the bundle |
| Quantity fields expected versus actual | Expected amount shown (S-04); accuracy feedback (S-09) | Bundle quantity fields |
| Activity log | Not established | Event |

**Screens observed (public only):** log-in and sign-up (S-18, S-19); the Claim A Rescue schedule as a marketing image (S-20). Deck captions name Login Screen, Claimed Rescues, Unclaimed Rescues and Rescue Details but give no content (S-29). Everything else is not observable without an account.

**Visible UX patterns in S-20:** the site name and a notification bell sit in the header; a breadcrumb reads Home then Claim A Rescue; a date banner shows the count available that day; each card draws a route line from donor to agency; two stacked buttons offer single claim or adopt; the bottom bar holds Schedule with a count badge and Apply Filters. Colours seen are orange, amber and dark teal. Blanket Run can borrow the card and route-line pattern without copying assets.

## 11 Recommendations for Blanket Run

Hour figures are estimates (EI) for deltas on the attached file's plan. The repository was not inspected, so completed work is unknown. At 13:16 IST about 1h44m remained to the 15:00 feature freeze.

| Priority | Item | Decision | Est. hours | R | Label |
|---|---|---|---|---|---|
| P0 | Single-claim as one conditional transaction | Adopt | 0 extra (1.5 planned) | R5 | EB |
| P0 | Release before pickup | Adapt | 0 extra (0.5 planned) | R8 | EB / EI |
| P0 | Coordinator confirms system proposals | Adapt | 0 extra (2.0 planned) | R3, R4 | EB / EI |
| P0 | Shelter request create and versioned edit | Adapt | 0 extra (1.5 planned) | R2, R10 | EB / EI |
| P0 | Actual quantity at pickup and delivery | Adapt | 0 extra (1.5 planned) | R11 | EB / EI |
| P0 | Bundle card shows needed-by, from-to names, quantity | Adapt | 0.25 if not already on the board | R4, R5 | EB / EI |
| P1 | Vehicle-fit tag from quantity | Adapt | 0.25 | R4 | EB / EI |
| P1 | Distance from coarse coordinates | Adapt | 0.25 | R4 | EB / EI |
| P1 | Three first-run hints on the volunteer view | Adapt | 0.5 | R13 | EB / HV |
| P1 | Per-volunteer claim cap | Adapt | 0.5 (already P1 item 4) | R5 | EB / EI |
| P1 | Shelter cannot-receive as a blocked exception | Adapt | 1.5 (already P1 item 3) | R10, R12 | EB / EI |
| P2 | Repeat-shortfall flag at a collection point | Adapt, defer | 1.0 | R12 | EB / EI |
| Skip | Adopt-recurring, badges, Learn course, point-of-sale link, AI prediction, coverage map, Quick Response Teams, push notifications | Skip | 0 | R13 | EI |

**In the hours left:** confirm the P0 items above already behave as listed; add the bundle card fields if missing (0.25 h); if the P0 tests pass before 15:00, take at most 1.0 h of P1 in this order: vehicle tag, distance, first-run hints. Cut everything else. If the 20-way race is not yet passing on the deployed API, add nothing from this list.

## 12 Demo and write-up positioning

**Claims safe to make**

| Claim | Source | Note |
|---|---|---|
| Food Rescue US lets volunteers claim a single rescue or adopt a recurring one | S-06, S-02 (2026-08-12), S-20 | Cite the page date |
| Volunteers can cancel inside the app; notice is requested | S-02 (2026-08-12) | No fixed window stated |
| Its model is direct transfer from donor to agency without a warehouse | S-04 (2024-07-23) | Older page; model statement stable across S-05 |
| A local Site Director matches donated food to an agency | S-03 (2026-10-02), S-07 | Matching rules not described |
| Its 2025 impact report states 147,239 completed rescues | S-13 | Attribute to the report |
| In the public sources we checked, handling of simultaneous claims is not publicly established | S-02, S-04, S-06, S-20, S-21, S-22 | A statement about our research, not about its product |
| Blanket Run holds durable goods at collection points, so it needs a stock ledger | S-04 plus Blanket Run design | A scope difference |

**Claims to avoid**

| Claim | Reason |
|---|---|
| Calling inventory a weakness of Food Rescue US | Status n/a; direct transfer is a model difference (S-04) |
| Judging its double-claim handling either way | Status N; the sources checked do not settle it |
| Its matching is manual only | S-26 (2017) describes an algorithm and S-14 mentions matching tools |
| It uses AI in production | S-13 reads as built, S-14 calls AI exploratory; status P |
| Any undated location or state count | Sources conflict: 54, 51, 44, 39 locations; 22 to 27 states (S-01, S-13, S-14, S-04, S-22) |
| Agencies accept or refuse each donation | S-21 says preferences only; per-donation control is N |
| Any description of claim confirmation or cancel screens | Behind a login; not observable |
| Features of Food Rescue Hero attributed to Food Rescue US | Separate products (S-34, S-35) |
| Comparisons using its meals or pounds figures | Conversion formula not stated (S-13) |
| Site Directors must hold ServSafe, stated flatly | S-01 and S-13 say yes; S-10 is silent on it |

## 13 Delta for BLANKET_RUN_RESEARCH.md

### 13.1 Food Rescue US column of section 10.2, cell by cell

| Feature row | Old value | New value | Source IDs |
|---|---|---|---|
| Donation intake | P [S16b] | D (donor lists quantity, type, window); fields captured by DonorLink N | S-09, S-03, S-07 |
| Stock by physical collection point | n/a [S16b] | n/a (unchanged) | S-04, S-05 |
| Condition / usable quantity | N | N (unchanged) | S-09, S-04, S-13 |
| Recipient request management | P [S18] | D (needs, delivery details, closures stated); per-item quantities N | S-04, S-09, S-13, S-21 |
| Location-aware discovery | D [S18] | D; evidence is the card showing distance and drive time | S-20 |
| Supply-demand matching | P [S18] | D for Site Director matching; algorithmic rules P | S-03, S-10, S-26, S-14 |
| Explicit allocation records | N | P (rescue pairs donor, agency, window, expected amount) | S-20, S-04, S-10 |
| Volunteer pickup-task creation | D [S16] | D (unchanged); Site Director posts rescues | S-10, S-28 |
| Volunteer claiming / reservation | D [S17] | D (unchanged) | S-06, S-20, S-28 |
| Concurrency / duplicate-claim protection | N | N (unchanged); seven sources checked | S-02, S-04, S-06, S-20, S-21, S-22, S-28 |
| Cancellation / reassignment | P (FAQ topic exists) [S16] | P (cancel D; replacement mechanism N) | S-02, S-04, S-33 |
| Pickup confirmation | N | N (unchanged) | S-02, S-04, S-09 |
| Actual-quantity reconciliation | N | P (feedback after rescue; too-much-food procedure) | S-09, S-04 |
| Delivery confirmation | N | N (unchanged); completed rescues are counted, confirmation step not shown | S-02, S-09, S-13 |
| Partial fulfilment | N | P (human procedure); system tracking N | S-04, S-09 |
| Demand change after allocation / in transit | N | P (agency tells Site Director); in-app handling N | S-09, S-13 |
| Audit trail / operational reporting | P [S18] | P (reporting D; audit trail N) | S-04, S-09, S-13 |
| Coordinator exception handling | N | P (Site Director role, recurring-issue flag, response teams) | S-10, S-13, S-14, S-04 |

### 13.2 Corrections to S16, S16b, S17, S18

| Attached source | Correction | New source |
|---|---|---|
| S16 Our App | Page is dated 2026-08-12. Cancel in-app with notice requested is documented, not just a topic | S-02 |
| S16b FAQ (?p=18) | Stored copy. Live FAQ is dated 2024-07-23 with 39 locations, which is stale. Donor route differs from the newer page | S-05, S-04, S-03 |
| S17 Claim or Adopt | Undated page. Single claim and adopt confirmed; adopt previews up to ten rescues with an agreement checkbox | S-06, S-20 |
| S18 App Store listing | Says agencies set preferences, not that they control what they accept. 5.0 from 8 ratings; release notes generic | S-21 |
| S19 Yale SOM | Verified as about Food Rescue US; dated 2021-04-08 | S-27 |
| Section 10.3 wording | Replace recipients control what they accept with agencies set preferences and tell the Site Director of changes | S-21, S-09 |

### 13.3 New sources to add

S-02, S-03, S-04, S-06, S-09, S-10, S-13, S-14, S-17, S-18, S-19, S-20, S-22, S-26 and S-27 from Section 16, each with its date.

## 14 Human verification checklist

Start with H-01. Pick from the top; each check is doable in about 15 minutes or less. Nothing here should be done on behalf of the team without a person choosing to.

| ID | Priority | Check | Expected observation |
|---|---|---|---|
| H-01 | 1 | Read both terms pages first: https://foodrescue.us/tos/ (website) and https://app.foodrescue.us/terms-of-service/rescuer (volunteers). Decide whether signing up is acceptable | Website terms cover site use only (S-15); rescuer terms cover lifting, risk release, no insurance (S-17) |
| H-02 | 2 | If a team member chooses, sign up as a rescuer; screenshot the schedule, filters, a listing and the adopt screen. Claim nothing | Card matches S-20; filter options revealed; whether quantity and addresses appear before claiming |
| H-03 | 3 | A team member emails info@foodrescue.us asking how simultaneous claims and retried taps are handled and how agencies change quantities. Sending is their decision | A reply, if any, will not arrive before the deadline; do not wait on it |
| H-04 | 4 | Read page 7 (Tech Spotlight) of the 2025 report PDF | Wording on the AI tool says built or in use; compare with exploration language in the 2024 report |
| H-05 | 5 | Count the entries listed on https://foodrescue.us/about/our-locations/ | About 53 entries against a headline of 54; the 2025 report says 51 communities |
| H-06 | 6 | Open the App Store and Google Play listings on a phone and view the screenshots | Six and five images; note which roles and screens appear, then compare with S-20 |
| H-07 | 7 | Compare the Site Director page with the homepage on ServSafe | Homepage says certification is required; the Site Director page is silent |
| H-08 | 8 | Compare the DonorLink page with the 2025 report on release status | Page says available on the Toast marketplace; report says beta for select operators |
| H-09 | 9 | Open the hackathon submission form and read its closing time | A clock time that settles whether midnight means the end of 2026-12-20 |
| H-10 | 10 | Open the G2 listing and read the one review if shown | One rating; reviewer role and date confirm the licensee-side view |

## 15 Open questions, limitations and source conflicts

**Source conflicts (newer page wins; conflicts reported)**

| Item | Conflicting values | Resolution |
|---|---|---|
| Locations | 54 in 25 states (S-01 2026-10-28; S-11, S-12 2026-12-17); 51 communities (S-13); 44 (S-14); 39 (S-04 2024-07-23; S-08 2025-03-25) | Use 54 and 25 as current; others are older or differently counted; the list on S-11 may hold one fewer entry (H-05) |
| States | 25 plus D.C. (S-01, S-13) versus 27 states in the Play description (S-22, listing updated 2026-12-19) | Use 25; flag the Play figure |
| Site Director ServSafe | Required per S-01 (2026-10-28) and S-13; not mentioned on S-10 (2026-03-18) | S-01 is newer; state it as per the homepage |
| Donor sign-up route | App sign-up, then paired with a site (S-03 2026-10-02) versus contact the Site Director (S-04 2024-07-23, S-05) | Use S-03; flag S-04 as stale |
| DonorLink status | Available on Toast marketplace (S-07 2026-10-08) versus beta for select operators (S-13) | Report both; status P |
| Personal data collected | IP and email (S-16 2022-03-08); email only to activate (S-17); name, address, phone, identifiers (S-21); personal info, photos, three more types (S-22) | Report as unreconciled; store labels are developer-reported |
| AI tool | Built with MSU researchers (S-13) versus exploration, not deployed (S-14) | S-13 is newer; deployment still not stated; status P |
| Lifetime totals | 166 million meals (S-08 2025-03-25); 183 million (S-14); 152 million (S-25 2024-08-05) | Not used; no consistent series |
| Donor count | 5,027 appears for 2024 donors worked with (S-14) and as 2025 registered donors in the S-13 fetch | Likely mis-mapped; not used |
| G2 rating date | 2026-06-21 (search snippet) versus 2026-12-01 (fetch) | Not used beyond n=1 |
| Address | Stamford, CT (S-01) versus Norwalk, CT in the Play developer section (S-22) and 2017 press (S-26) | Minor; not used |

**Limitations**

- The fetch tool summarises pages, so wording is paraphrased. Dates are metadata dates shown on pages, not necessarily last edit of every element.
- The homepage lead that says the app guides volunteers by day, time or location was not found in the fetched homepage text and is unverified; location-awareness rests on S-20.
- The 2025 report stat boxes are unlabeled in order; only figures labelled by name are used.
- One guessed path, app.foodrescue.us/terms-of-service/donor, was opened in the browser pane. It redirected to log-in and nothing from it is used. It was not drawn from the leads, search results or fetched pages.
- The blog and news indexes (S-23, S-24) show no app-feature posts on the pages fetched; the 18 older blog pages were not read.
- Class D evidence is thin: three store reviews and one rating on G2. No evidence on double-claiming was found, which is not evidence of absence.

**Open questions:** what a claim does to the listing for other volunteers; whether a claim is atomic; what happens after a cancel and who is alerted; whether agencies can refuse a specific offered donation; whether the AI scheduling tool runs in production.

## 16 Evidence ledger

All accessed 2026-12-20. Class: A live first-party, B store listing, C independent press or research, D reviews, E other third party. S-31 to S-35 were seen only as search snippets.

| ID | URL | Title | Date shown | Class | Supports |
|---|---|---|---|---|---|
| S-01 | https://foodrescue.us/ | Home | Modified 2026-10-28 | A | Model, roles, 54 locations, ServSafe, image list |
| S-02 | https://foodrescue.us/our-app/ | Our App | Modified 2026-08-12 | A | Four steps, cancel, adopt, tutorial, store links |
| S-03 | https://foodrescue.us/rescue-food/ | Rescue Food | Modified 2026-10-02 | A | Sign-up routes, Site Director matching, agencies |
| S-04 | https://foodrescue.us/about/faqs/ | FAQs | Modified 2024-07-23 | A | Direct transfer, details per rescue, too much food, cancel |
| S-05 | https://foodrescue.us/?p=18 | FAQ stored copy | Not shown | A | Direct transfer, donor registration older wording |
| S-06 | https://foodrescue.us/?p=2352 | Claim or Adopt a Rescue | Not shown | A | Single claim versus adopt, My Rescues |
| S-07 | https://foodrescue.us/donorlink/ | DonorLink | Modified 2026-10-08 | A | Restaurant donation tool, Toast marketplace |
| S-08 | https://foodrescue.us/about/how-we-help/ | How We Help | Modified 2025-03-25 | A | History, roles, stale counts |
| S-09 | https://foodrescue.us/rescue-food/become-a-licensee/ | Become a Licensee | Modified 2025-10-06 | A | Donor, agency, rescuer features, reporting |
| S-10 | https://foodrescue.us/rescue-food/become-a-site-director/ | Become a Site Director | Modified 2026-03-18 | A | Site Director duties, tools, training |
| S-11 | https://foodrescue.us/about/our-locations/ | Our Locations | Modified 2026-12-17 | A | 54 locations, two operating models |
| S-12 | https://foodrescue.us/about/where-we-are/ | Where We Are | Modified 2026-12-17 | A | Location count, site contacts |
| S-13 | https://foodrescue.us/wp-content/uploads/2026/07/Food-Rescue-US-2025-Impact-Report_.pdf | 2025 Impact Report | Upload path 2026-07 | A | 2025 figures, technology spotlight |
| S-14 | https://foodrescue.us/wp-content/uploads/2025/08/FRUS_2024_ImpactReport_Web.pdf | 2024 Impact Report | Upload path 2025-08 | A | 2024 figures, app features, onboarding result |
| S-15 | https://foodrescue.us/tos/ | Terms of Service (website) | Modified 2024-03-29 | A | Website terms only |
| S-16 | https://foodrescue.us/privacy-policy/ | Privacy Policy (website) | Modified 2022-03-08 | A | Data collected, sharing |
| S-17 | https://app.foodrescue.us/terms-of-service/rescuer | Rescuer terms and privacy | Not shown | A | Volunteer duties, waiver, notification preferences path |
| S-18 | https://app.foodrescue.us/signup | App sign-up page | Not shown | A | Visible sign-up fields |
| S-19 | https://app.foodrescue.us/login | App log-in page | Not shown | A | Visible log-in fields, terms link |
| S-20 | https://foodrescue.us/wp-content/uploads/2026/02/app.foodrescue.us_rescuer-dashboard_scheduleiPhone-14-Pro-Max-updated-resized.jpg | Homepage dashboard image | Upload path 2026-02; example date Friday March 6 | A | Schedule card, buttons, distance, vehicle cue |
| S-21 | https://apps.apple.com/us/app/food-rescue-us/id6761080192 | App Store listing | Versions without years | B | Description, privacy labels, 8 ratings, 3 reviews |
| S-22 | https://play.google.com/store/apps/details?id=us.foodrescue.foodrescueus | Google Play listing | Updated 2026-12-19 | B | Description, data safety, 500+ downloads |
| S-23 | https://foodrescue.us/blog | Blog index | Not shown | A | Six posts on the first page, none about the app |
| S-24 | https://foodrescue.us/news/ | News | Modified 2024-07-24 | A | Press links, no app items |
| S-25 | https://modernfarmer.com/2024/08/on-the-ground-with-apps-preventing-food-waste/ | Modern Farmer feature | 2024-08-05 | C | Claim and directions described; no pain reported |
| S-26 | https://www.waste360.com/food-waste/two-companies-using-technology-reduce-food-waste | Waste360 article | 2017-02-01 | C | 2017 matching algorithm, portals |
| S-27 | https://insights.som.yale.edu/insights/how-better-mobile-crowdsourcing-can-help-combat-food-waste-and-feed-the-hungry | Yale SOM Insights | 2021-04-08 | C | Adoption versus newcomers, manual notification |
| S-28 | https://www.fox5ny.com/news/how-long-island-food-rescue-volunteers-turning-leftovers-lifesavers | Fox 5 New York | 2025-04-02 | C | Post, claim button, Site Coordinator |
| S-29 | https://mde.state.md.us/programs/land/RecyclingandOperationsprogram/Documents/21%20KateUrbank_FoodRescueUS.pdf | Site Director slide deck | Not shown | E | Screen captions only |
| S-30 | https://g2.com/products/food-rescue-us/reviews | G2 listing | 2026-12-01 per fetch | E | One rating, licensee view |
| S-31 | https://www.guidestar.org/profile/27-4486556 | GuideStar profile | Not shown | E | Mission text, snippet only |
| S-32 | https://www.idealist.org/en/nonprofit/989a8d7e4ce64413be31ae60cca3e158-food-rescue-us-inc-norwalk | Idealist profile | Not shown | E | App lists rescues and agency, snippet only |
| S-33 | https://foodrescue.us/?p=24 | Older Our App copy | Not shown | A | Cancel wording finding someone else, snippet only |
| S-34 | https://apps.apple.com/app/id1518660483 | Food Rescue Hero listing | Not shown | B | Different product, context only, snippet only |
| S-35 | https://arxiv.org/html/2511.15698v1 | RescueLens paper | arXiv 2511 | C | Different organisation, context only, snippet only |

## 17 Self-audit record

Checks C1 to C10 were run by script (`audit.py`, including the phrase scan for C3), plus a manual read of the flagged lines.

**Evaluation 1 (first full draft): 38 flags.**

- C1: 25 rows in Sections 2 and 3 had a source ID but no status or label column.
- C3: 9 phrase hits. Four were sentences telling the team what to avoid, or a page-level phrase about Food Rescue US, and were rewritten.
- Format: 3 table cells ran to 25 words or more.
- C4: 1 row listed location counts without a source and date.
- Also found: sources S-23, S-24, S-31 and S-32 were in the ledger but cited nowhere.

**Repairs:** added a Label column to Sections 2 and 3; rephrased the avoid-list rows and the Section 0 sentence so none states a deficiency of Food Rescue US; shortened three cells; added sources and dates to the location row; cited S-23 and S-24 in Section 15 and S-31 and S-32 in Section 4.

**Evaluation 2: 6 flags.** Five were C3 phrase hits and one was a long cell. One of the C3 hits was new, caused by my rewording (`absent`). I rewrote that row and shortened the cell.

**Evaluation 3 (final): 4 phrase hits in the body, all reviewed and kept; the scan also matches this record's own wording.** The four are C3 hits that are not claims of absence about Food Rescue US: the status legend, the access phrase `without an account`, a statement about Blanket Run's own allocation test, and the direct-transfer model that S-04 states itself (class A). No format or other check fails.

**Final check after the last edit:** every R1 to R13 appears in Section 8; Section 13.1 has 18 rows, each with old value, new value and source; Section 14 has 10 human checks with expected observations; no quotation marks appear in the file (C6); Food Rescue Hero appears only in the research plan, the Section 9 note, the Section 12 avoid list and the ledger (C7); screens behind a login are listed as not observable (C5); Section 0 is 30 lines and every decision carries an R-number (C8); all ledger IDs are cited and all cited IDs are defined.

**Not checked by script:** the accuracy of paraphrases against the live pages, which rests on a summarising fetch tool (Section 15). A team member should confirm H-04 to H-08 before any of those details reach the write-up.
