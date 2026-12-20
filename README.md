# Blanket Run

Helps a volunteer group turn a pile of donated blankets and jackets into useful deliveries. It shows what each
collection point holds, what nearby shelters have asked for, and which pickups volunteers have claimed. The hard
part is keeping stock accurate when two volunteers claim the same bundle, or a shelter's need changes mid-route.

Built for the AWS Winter Hacks hackathon. All data is synthetic: fictional places, no real people.

## What it proves

| Claim | How it is shown |
|---|---|
| Twenty volunteers claim one bundle at once: exactly one wins | `scripts/race.py` fires 20 parallel claims and counts 1 success and 19 conflicts in code, then reads the stored state |
| A retried or duplicated request creates nothing new | The same idempotency key returns the original result; the database still holds one reservation and one claim event |
| Stock never goes negative or is promised twice | Allocation is one conditional transaction on the lot and the request counters |
| Cancelling before pickup returns the bundle exactly once, and picked-up goods never silently return | Release touches no counter; nothing moves out of "picked up" except by a coordinator decision |
| A shelter changing its need mid-route does not disturb goods in transit | The edit is a new numbered version; committed bundles are untouched; only unclaimed bundles are flagged as safe to reconsider |
| Quantities are distinguishable and always add up | Stock per collection point is split into not bundled, bundled, in transit, delivered, quarantined and missing, with a live conservation check |

## How it works

Each action (claim, allocate, release, pickup, delivery, request edit) is one DynamoDB `TransactWriteItems` call
with conditions on the stored items. The idempotency record is written inside the same transaction. A bundle is a
fixed, indivisible quantity cut from one lot for one request, so claiming it moves it between states and changes
no quantity. Quantity counters live only on lots and requests, next to an immutable event for every change.
Lists read from a sparse index are for discovery only: a claim always re-checks the stored item.

There is no AI in the product. Matching is a deterministic greedy rule with a plain-language reason on each proposal.

## Run it locally (no AWS account needed)

Nothing here touches AWS or costs anything. All commands use the project virtual environment.

```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python scripts/make_demo_identities.py   # once: writes .demo/ (gitignored) and prints the access codes
.venv\Scripts\python scripts/local_server.py           # then open http://localhost:8787 and sign in with a code
$env:BR_AUTH_SECRET = (Get-Content .demo/secret)         # PowerShell; lets the race script sign its demo volunteers
.venv\Scripts\python scripts/race.py --url http://127.0.0.1:8787/api
```

## Authorization with Cedar

Every request is authorized by [Cedar](https://www.cedarpolicy.com/) (the AWS open-source policy language and
engine, on the Winter Hacks tool list) before any business logic or database write runs.

1. **Who is calling** comes from a signed session token issued by the `login` action (`backend/identity.py`). The
   `actor` or `role` in a request body is ignored. The principal's role and its collection point or shelter come from
   server-side configuration.
2. **What is being acted on** is read from the stored record (`backend/authz.py`): the bundle's holder, collection
   point and shelter, the lot's point, the request's shelter. The browser only names the id.
3. **Cedar decides** (`policies/blanket_run.cedar`, validated against `policies/blanket_run.cedarschema`). Anything
   that is not an explicit Allow is a 403. A policy error, a schema violation or an engine failure also denies.
4. The existing database conditions and transactions still run after Cedar allows, so a race is settled there.

| Role | Permitted (policy file has the detail) |
|---|---|
| Coordinator | Allocate, dissolve, resolve exceptions, create points and shelters, read everything, release or hand off any bundle. Cannot claim. |
| Volunteer | Browse and claim bundles; release, pick up, hand off and deliver **their own** claim. Never stock, requests or allocation. |
| Collection point | Receive, quarantine, adjust and view stock of **its own** point; confirm pickup at its own point. |
| Shelter | Create, edit and view **its own** requests; confirm deliveries to **its own** shelter. |

The web app shows each decision (for example "Cedar denied: ...") and has a "Try a restricted action" panel whose
requests deliberately carry an invalid field, so they never change data even when Cedar allows them.

### What the sign-in is, and is not

It is a hackathon demonstration identity: each demo account has a random access code, stored only as a keyed hash in
the gitignored `.demo/` folder, exchanged for a signed session that expires after three hours. Five wrong codes lock
a source out for a minute. A code typed in a browser is visible to that browser and its network tools. It is **not
production authentication**: there are no user accounts, no password reset, no TLS here and no revocation. Cedar
authorizes; it does not establish identity. Real deployments would put Cognito or another identity provider in front.

## Tests

`.venv\Scripts\python -m pytest` (on a small machine, run the files in two or three groups; one process grows to
several GB). Outcomes are counted in code and checked with strongly consistent reads of the stored items.

| Layer | What it verifies | Result (20 Dec 2026, this machine) |
|---|---|---|
| Original suite, Moto | Business rules, idempotency, conflict, conservation (the 70 tests from the first build) | 70 of 70 pass |
| Cedar policies and identity (unit, real Cedar engine) | Schema validation, default deny, never more permissive than the old role table, session signing, expiry, tampering, login limits | 247 pass |
| Cedar through the request path, Moto | Allow and deny for all four roles, ownership from stored records, forged body role/ownership ignored, fail-closed on engine failure, login end to end | 21 pass |
| Database contract, Moto | The exact DynamoDB operations the backend uses | 7 pass |
| Same integration tests on a local ExtendDB endpoint | The 59 original integration tests, the 21 Cedar request-path tests, the 20-way race and the 7 contract tests | 87 pass (not repeated: the 11 unit tests that never touch a database) |
| Backend statement coverage (Moto run) | | 95% |

One assertion changed in the original suite: a volunteer who never claimed a bundle and tries to confirm its pickup
now gets 403 from Cedar instead of 409 from the business rule. This is stricter, not looser. The old tests also sent
the actor in the request body; the test client now signs a session for the test actor instead.

### Moto and ExtendDB

- **Moto** (third-party AWS mock library, Apache-2.0) is the default database for tests. Its calls are serialised by a
  lock, so it proves our logic, not DynamoDB's atomicity.
- **ExtendDB** is an independent open-source project managed by AWS (Apache-2.0). It is **not Amazon DynamoDB** and is
  not named on the event's tool list. Its dev mode runs natively on Windows, binds to 127.0.0.1, and uses SQLite, which
  allows one writer at a time, so `TransactionConflict` cannot occur there. Passing on it shows API compatibility for
  the operations tested. It does **not** show how managed DynamoDB behaves under contention.

```
npm install --prefix .tools --ignore-scripts @extenddb/dev@1.3.0
.tools\node_modules\.bin\extenddb start --memory --port 18080    # loopback only; leave it running
$env:BR_ENDPOINT = "http://127.0.0.1:18080"                         # the tests then use a throwaway table, blanket-run-it
.venv\Scripts\python -m pytest tests/test_claim.py tests/test_authz_api.py tests/test_db_contract.py
```

Stop it with Ctrl-C. Never run the tests against the seeded demo data.

## Not deployed

Nothing is deployed to AWS. `infra/` holds scripts for a later deployment (DynamoDB, Lambda with a Function URL,
Amplify Hosting) that have only been exercised against an emulator, and there is no deployed URL and no result from a
deployed run. A deployment would also need its own `BR_AUTH_SECRET` and accounts file, and the Function URL CORS
settings would have to allow the `Authorization` header.

## Honest limits

- The sign-in is demo gating, not authentication (see above).
- Collection-point staff can still read the platform-wide `trace`, `conservation` and `exceptions` views (addresses are
  masked in `trace`), sessions cannot be revoked before they expire, and the failed-login limit is per source address.
  An independent security review of the new code found nothing critical or high; its other findings were fixed or are listed here.
- Cedar's decisions are only as good as the stored records and the policies; the policies were tested, not formally
  verified.
- No real AWS evidence: local runs and a local ExtendDB prove logic and API compatibility, not managed DynamoDB's
  transaction isolation, throttling or IAM.
- The web app was checked for JavaScript syntax and exercised over HTTP against the running server; it has not been
  inspected visually in a browser in this session.
- Several views read the whole table with a filtered, strongly consistent Scan. That is fine for hundreds of items
  and does not scale.
- Not built: reroute or return of blocked goods, per-volunteer claim limits, notifications, photo proof, vehicle-fit
  and distance on cards.

## Third-party components

| Component | Role | Licence | Status |
|---|---|---|---|
| Cedar policy language and engine | Authorization decisions | Apache-2.0 | AWS open-source project, named on the Winter Hacks list |
| `cedarpy` 4.12.2 (k9securityio) | Python binding to the Cedar engine | Apache-2.0 (per its repository) | Community project, **not officially supported by AWS or the Cedar team** |
| Moto 5.2.7 | In-process AWS mock for tests | Apache-2.0 | Third party |
| ExtendDB (`@extenddb/dev` 1.3.0) | Optional local DynamoDB-compatible endpoint for tests | Apache-2.0 | Independent project managed by AWS; not Amazon DynamoDB; not named on the event's list |
| boto3, pytest, pytest-cov, httpx | Client library and test tooling | Apache-2.0 / MIT | Third party |

## Related work

Food Rescue US lets volunteers claim a single rescue or adopt a recurring one (its Our App page, modified
2026-08-12). In the public sources we checked, handling of simultaneous claims is not publicly established; that is
a statement about our research, not about its product. Blanket Run holds durable goods at collection points, so it
needs a stock ledger.

## AI coding tools used

Claude Code (Anthropic models; Opus 5.5 and Sonnet 5.5 in the first build, Sonnet 5.5 for the Cedar work) wrote and reviewed most of the code. ECC (Everything Claude
Code, v2.2.3, from github.com/affaan-m/ECC) supplied the `python-reviewer` review agent used on the backend, and its
hooks were installed at the minimal profile. Every change was run against the test suite before it was committed.
