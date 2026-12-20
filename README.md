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

## Run it locally (no AWS needed)

```
py -m pip install -r requirements-dev.txt
py scripts/local_server.py          # then open http://localhost:8787
py scripts/race.py --url http://127.0.0.1:8787/api
py -m pytest                        # the whole suite against an in-process DynamoDB emulator
```

## Use of AWS

| Service | Role |
|---|---|
| DynamoDB (one table, on-demand, one sparse index) | The source of truth; enforces every concurrency rule through conditions and transactions |
| Lambda (one Python function) + Function URL | The JSON API: validation, permissions, transactions |
| Amplify Hosting | Serves the static web app (manual deployment) |
| CloudWatch Logs | One structured line per decision: `CLAIM_OK`, `CLAIM_CONFLICT`, `REPLAY` |

Deploy, after `aws configure`:

```
py infra/deploy.py                  # table, IAM role, Lambda, Function URL
py scripts/seed_demo.py --url <function-url>
py infra/deploy_web.py              # publishes web/ on Amplify Hosting
```

Deployed URL: _not deployed yet._

## Tests

`py -m pytest` runs 70 tests (control, edge and boundary cases from `docs/BLANKET_RUN_ACCEPTANCE_TESTS.md`,
unit tests for matching and conservation). Outcomes are counted in code and checked with strongly consistent reads of
the stored items, never from screen text.

| Run | Result |
|---|---|
| Local, in-process DynamoDB emulator | 70 of 70 pass; 95% statement coverage of `backend/`; the 20-way race also repeated 100 times |
| Deployed AWS API (`BR_API_URL=<function-url> py -m pytest`) | _not run yet_ |

The emulator serialises each database call, so a local run proves the logic, not DynamoDB's atomicity. Only the
deployed run proves atomicity.

## Honest limits

- The role picker is not authentication. The browser tells the API who is acting, and the API checks that against the
  permission table. Cognito would replace it.
- The Function URL is public so the static site can call it. The demo holds synthetic data only.
- Several views read the whole table with a filtered, strongly consistent Scan. That is fine for hundreds of items
  and does not scale.
- Not built: reroute or return of blocked goods, per-volunteer claim limits, notifications, photo proof, vehicle-fit
  and distance on cards.

## Related work

Food Rescue US lets volunteers claim a single rescue or adopt a recurring one (its Our App page, modified
2026-08-12). In the public sources we checked, handling of simultaneous claims is not publicly established; that is
a statement about our research, not about its product. Blanket Run holds durable goods at collection points, so it
needs a stock ledger.

## AI coding tools used

Claude Code (Anthropic models, Opus 5.5 and Sonnet 5.5) wrote and reviewed most of the code. ECC (Everything Claude
Code, v2.2.3, from github.com/affaan-m/ECC) supplied the `python-reviewer` review agent used on the backend, and its
hooks were installed at the minimal profile. Every change was run against the test suite before it was committed.
