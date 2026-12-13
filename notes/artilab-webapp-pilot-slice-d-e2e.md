# Artilab webapp-mode pilot — Slice D report (scratch harness + E2E orchestrator + README)

Subagent report, persisted on arrival 2026-12-14. Branch `feat/webapp-mode`
(worktree `~/memogarden/.wt/artilab-webapp`, HEAD at start `d1e44c7`), one
commit `f2df263` — `test(e2e)+docs: webapp-mode scratch harness + browser
E2E orchestrator + README (webapp-mode pilot)`; exactly 6 files:
`scripts/e2e-scratch/{boot.sh,api_scratch.py,seed.py}` (new),
`scripts/e2e-webapp.mjs` (new), `README.md` (new), `.gitignore`
(+`__pycache__/`). Local commit only (artilab has no remote; not pushed).
Precedent copy-adapted in place: readly `scripts/e2e-scratch/*` +
`scripts/e2e-webapp.mjs` + README structure. memogarden-api: READ-ONLY
throughout (its .venv used only to run boot.sh's gunicorn + seed.py);
memogarden-system/utils untouched (verified: no new bytecode artifacts in
either repo after the runs).

## E2E orchestrator — 33/33 steps PASS, two consecutive full green runs

Flow: fresh scratch (`~/.cache/memogarden-artilab-e2e`) + config → platform
healthy on 17400 → admin bootstrap on 18600 (creds → scratch-creds.txt
0600) → web build + package-app into scratch/apps → seed base (1 Scope +
10 Artifacts across 4 doc_classes incl. one markdown table + 3 Document
facts: docling ×2, glm-ocr ×1; artifacts via POST /mg create with the
admin JWT on 18600, documents via the Soil create_fact lane) → hosting
headers (308 → /apps/artilab/, no-cache on html/sw/precache,
Service-Worker-Allowed /apps/artilab/, rehearsal /sw.js root-allowed,
unknown slug 404) → fresh-profile Chromium → no-session banner hosts the
login panel → SW scope exactly /apps/artilab/ → legacy root worker
installed (script <origin>/sw.js, scope /) → evicted on the next load;
single remaining registration → bad login rejected in-form → good login
clears → list renders 10 artifacts from /mg → statement filter narrows to
4 → detail via /mg get degrades WITHOUT crash (detail-degraded notice,
content marker renders, provenance strip ABSENT, Open PDF → "Source
unavailable (HTTP 404)") → documents list renders 3 live facts + docling
filter → 2 → capture a note (outbox create drains online, local uuid
remapped) → relabel (doc_class → notice, tags → [e2e, scratch]) drains →
scope edit on the note: gated chain → direct apply + "Chain unavailable —
applied to this artifact only." → CSRF negative (page-evaluate POST /mg
with the session cookie but NO X-MG-CSRF → 403
{error:{details:{code:"csrf_failed"}}}) → scratch stopped (SIGTERM by
pidfile pid) → offline reload serves the cached shell + 11-row replica →
offline capture QUEUES (chip "Offline · 1 pending", outbox 1) → SECOND
offline reload: pending survives → restart → focus pull drains + remaps →
idle → seed fresh + re-pull (13 artifacts / 4 documents, both fresh rows
present) → JWT secret rotated + restart → boot-time /mg fetch 401s →
session-expired banner + panel → re-login recovers (13-row replica
intact). Zero uncaught pageerror in both runs; teardown always ran (prod
health up at start AND end both runs; scratch root removed on green,
kept-on-failure discipline observed during bring-up).

## Notes / deviations (all harness-side; no app code changed, no assertion weakened)

- **First green took 4 attempts; every failure was a harness defect,
  diagnosed and fixed, not an app bug:**
  1. boot.sh's own prod-port guard false-positived: bare `*7400*` matches
     the scratch's own 17400 — fixed to colon-anchored patterns.
  2. Hosting checks died with "fetch failed": undici reuses pooled
     keep-alive sockets and gunicorn drops idle ones after 5s; the health
     fetch's socket went stale across the build+seed minutes and undici
     does not retry. Added `fetchNoStale` (network-level-only retry, GET
     checks; admin bootstrap additionally accepts 409 = already-created on
     retry).
  3. `idbSnapshot` returned a `Map` from page.evaluate — its methods do
     not survive the serialization — switched to a plain object.
  4. CSRF negative read `error.code`; the middleware-level rejection body
     is the app errorhandler shape `{error:{type,message,details:{code}}}`
     — read `error.details.code`.
  5. Session-rotation trigger raced TanStack's staleTime (5s): a route
     remount answered from the still-fresh cache — the access log showed
     NO /mg request at all after the restart. Replaced with a full reload
     (wipes the in-memory QueryClient → the boot-time list fetch is a real
     network call → 401 → banner), and the re-login step now navigates to
     Artifacts before its replica-count assertion (the reload lands on the
     documents route).
- **Legacy-worker eviction rehearsal route**: `api_scratch.py` serves the
  rehearsal worker at BOTH `/legacy-sw.js` (readly-parity route name) and
  `/sw.js`. The eviction gate (`isOurWorkerScript`, reviewed round
  941cae6) recognizes exactly `<origin>/sw.js` as "ours", so the E2E
  installs from `/sw.js` — the legacy artilab root worker's real
  historical script URL; a worker registered FROM `/legacy-sw.js` is a
  foreign script by design and is never evicted.
- **Scope seeding rides the sovereign JWT lane**: Scope creation is
  operator-gated via /mg, but JWT sessions carry implicit all-grants
  (SG-11, scope_access.py), so the seeded admin JWT mints the one
  `Synthetic Ops` scope the scope-edit step needs. Artifacts with scopes
  carry the PLAIN scope uuid in `data.scopes` (two-path reality).
- **Always-rebuild**: the orchestrator builds the web bundle fresh every
  run (readly skipped when present) so the E2E always exercises current
  HEAD; `--rebuild` is accepted-but-redundant for CLI parity.
- **Prod safety**: the orchestrator probes 7400 (/-/health) + 8600
  (/health) — LOCAL reads only — at start and end; a run that ends with
  prod down when it was up at start FAILS loudly. 7429 never touched (not
  even reads). A foreign listener on either scratch port aborts; scratch
  processes are only ever signaled via the pidfile pid verified against
  `api_scratch:application` in /proc cmdline. A FAILED run keeps the
  scratch root for diagnosis (observed during bring-up; cleaned manually
  before each retry).
- Console errors on the offline legs (31 per run: expected 401/net-fail
  resource loads while the origin is down) are noted, never failed; zero
  uncaught pageerror is the hard gate.

## README (new file; readly structure/tone)

Architecture (platform origin /apps/artilab/, BFF session, /mg data plane,
"until cutover" legacy note) / workspaces table (+packaging, +harness rows;
packages/server = legacy, retires at cutover) / data-plane paragraph (small
pages, actual-rows paging, live-only documents) / GATED-route inventory
table (9 rows incl. the documents live-filter control) + decision-memo
pointer / client surface table / develop (typecheck/test incl. the vitest
cwd rule, package:app, ARTILAB_DEV_API scratch-only proxy, e2e-webapp.mjs
+ refusal discipline + keep-root-on-failure) / deploy = 4-line operator
cutover outline / known limits (degraded families, live-only documents,
per-device outbox, entity-plane search ceiling, no sign-out/push).

## Verification evidence (all at HEAD `f2df263`)

- `npm run typecheck` (worktree root): **0 errors** (server + web).
- Web suite (vitest from `packages/web` per the cwd rule): **21 files,
  212/212 passed** — identical to the incoming baseline (Slice D adds no
  src).
- Server suite: **2 files, 16/16 passed** — identical to incoming.
- E2E: **run 1 = 33/33 PASS, run 2 = 33/33 PASS, back-to-back**; full logs
  at /tmp/artilab-e2e-run1.log + /tmp/artilab-e2e-run2.log.
- Fences respected: worktree-only edits; primary checkout untouched; api
  repo read-only (git status shows only pre-existing untracked operator
  files); no requests to 7429, no /mg traffic to prod; scratch bound only
  17400/18600; commits stay local.
