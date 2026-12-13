# Readly webapp-mode pilot — Slice D report (E2E orchestrator + README)

Subagent report, persisted on arrival 2026-12-13. Branch `feat/webapp-mode`,
commit `dfd0a7b` — `test(e2e)+docs: webapp-mode browser E2E orchestrator
replaces e2e-offline; README for webapp mode`; exactly 3 files:
`scripts/e2e-webapp.mjs` (new), `scripts/e2e-offline.mjs` (git rm),
`README.md` (rewritten).

## E2E orchestrator — 26/26 steps PASS, two consecutive full green runs

Flow: fresh scratch + config → platform healthy → admin bootstrap on 18600 →
build + package-app into scratch/apps → seed base (134 facts) → fresh-profile
Chromium → auth banner + login panel (no session) → SW activates with scope
`/apps/readly/` asserted → bad login errors inside the pause → good login
clears → first pull fills replica (4 feeds / 130 entries) → open marks read
(badge 130→129, IDB read:true, outbox EMPTY) → alpha-001 (oldest, page 2,
via "Load older") marked read too → seed fresh+twin + focus pull → 130→132,
twin "(re-created)" INHERITS read:true, gamma-901 unread → server stopped by
pidfile → offline reload serves cached shell + full replica → offline open
from replica → offline mark-unread commits locally → survives a second
offline reload → restart same scratch root → focus pull → idle → JWT secret
rotated + restart → pull 401 → auth-expired + panel → re-login → idle.
Zero uncaught pageerror; teardown always ran (scratch root removed; no leaked
listeners).

## Notes / deviations (parent-accepted)

- Step 7 additionally opens alpha-001 via "Load older" — additive, gives the
  twin-heritance step its precondition (alpha-001 must be read first).
- First run failed at step 6 with entries=100: the script's own wait predicate
  resolved mid-walk (between page 1 and 2); fixed to await the completed state
  (feeds===4 && entries===130). No app defect; no assertion weakened.
- The pre-flight stop of the parent's manual scratch gunicorn (pidfile-matched
  `api_scratch:application`) was the designed path; a foreign listener aborts.

## README (A1 satisfied)

Architecture (platform origin + "until cutover" legacy note) / workspaces
(+packaging, +harness rows; server = legacy) / read state (IDB authoritative
per-device, state.json retires with :7428, §13.2 flag present, identity-chain
inheritance kept) / why-the-browser-pulls-directly (probe-guarded walk,
high-water, idle = two 1-row queries) / client surface table / develop
(package:app, READLY_DEV_API scratch-only proxy, e2e-webapp.mjs) / deploy =
4-line operator cutover outline / known limits (per-device read state,
mark-all scope, revision Notes, keyboard nav, push).
