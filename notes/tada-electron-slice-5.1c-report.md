# Slice 5.1c report — session-drain lane, write lane, flip (all five phases)

Phases C1–C4 implemented 2026-12-14/15; phase C5 (E2E + docs) 2026-12-15.
Per-phase reports (same convention as 5.1b: deliberately NOT git-committed;
the parent commits the notes): `tada-51c-phase-c2-report.md` (the
session-auth drain lane), `tada-51c-phase-c3-report.md` (the appkit session
adapter), `tada-51c-phase-c4-report.md` (the tada write lane + desktop
post-flip + flip tooling). This file is the slice-level summary + the C5 E2E
+ the checklist addendum + the operator runbook pointer.

## ⚠ CAVEATS — read before treating anything as live

1. **NOTHING IS LIVE UNTIL THE OPERATOR DEPLOYS.** The session lane
   (`POST /mg/drain` on the platform surface + the `data.drain.lane`/`actor`
   stamps), the `[apps.<slug>]` config, and the `/-/health` apps
   advertisement go live in prod ONLY at the operator's api restart; the
   webapp write lane additionally requires the `config.toml`
   `[apps.tada] write_lane = true` line. Desktop post-flip mode requires the
   tooling-written `app_local/flip.json`. Until then prod behaves exactly
   pre-5.1c (the api payload is byte-identical un-flipped — pinned by the
   C4 test matrix).
2. **Desktop post-flip cache-refresh SKIPS foreign (cross-device) records** —
   a Core record whose `refs.tada` is not in the desktop's remap (e.g.
   phone-created via the post-flip webapp) is skipped and counted, never
   adopted (adopting would need a synthetic `app_local.raw`; the desktop
   mapping fails closed without it). Phone-created items are INVISIBLE to
   the desktop cache v1, and reminder sweeps for them are likewise a gap —
   until the §15 multi-device design lands (write-lane memo §8 ruling 3
   accepts two caches; their cross-convergence is the follow-up).
3. **Facts rendering in the companion remains a WIREFRAME**: the Event/Note
   journal projects onto snapshot days (done rails reflect completed
   history) — the 5.1b viewer-fidelity caveat is only partially addressed by
   design (R1 wireframe scope). No view rebuilds, no fact detail cards.
4. **The flip gate counts importer-era ADOPTED completions as MISSING**
   (found in C5): adopt never stamps `metadata.refs.tada`, and the gate's
   Core-fact equality is refs-keyed — a store whose journal claims an
   (uid, day) whose Core fact was adopted (not minted) shows
   `MISSING <uid>::<day>` and cannot pass `--verify` as shipped. The E2E's
   synthetic adopt day is retired from the journal (bytes preserved) before
   the gate for exactly this reason; the runbook tells the operator how to
   read such evidence (verify the fact exists in Core, then surface it —
   never hand-edit the journal to force a pass).
5. **Webapp-lane NOTES are not durable** (surfaced while building S17): the
   web lane's full-mirror Task payload has no notes field (desktop parity —
   desktop notes ride `app_local.raw`, stripped at the drain wire; the webapp
   has no `app_local`), so a note typed in the companion's detail editor is
   dropped from its own amend and the post-flush full-replace converges the
   local item to the note-less Core truth — the edit's note vanishes from
   the UI within one sync cycle and can never reach a completion fact pair
   (the note-gated Note twin then correctly does not mint). E2E S17 pins the
   honest shape (Event-only completion + the note-gate assertion); the
   Event/Note PAIR + the contained_by soil row are proven on the desktop
   feeder lane (S14). Fix needs a real design decision (a Core carrier for
   Task notes, or webapp-local durable notes) — a FOLLOW-UP, not done in
   this slice.

## Slice summary

- **C1 — spec amendments** (root `8997bf0`, 2026-12-14): client-platform
  spec §5.2/§7.2/§7.3/§13.1 as amended (write lane flag contract, session
  lane, flip ordering; rulings R1–R3 + phone-first addendum recorded in
  `notes/webapp-write-lane-design.md` §8–§9).
- **C2 — the session-drain lane** (api `feat/session-drain` `5660074`):
  lane dispatch on `g.auth_method` in `handle_drain`; the session binding
  (Referer-carrier `^/apps/<slug>/` + host match, fail-closed
  `drain_session_origin_binding`); the additive `lane: "session"|"app_key"`
  provenance stamp on every record (+ `actor` on the session lane); the
  global-uuid AMEND extension (C2's documented spec extension) with
  create-with-`core_`-prefix rejections on both lanes. 27 new tests; all 74
  pre-existing drain tests green untouched; full suite 1242 → 1269.
- **C3 — the appkit session adapter** (tada `feat/session-adapter`
  `50aed00` + `c4bce9e` + `3142be7`): pure-helper extraction (drain-guards /
  drain-order, browser-clean), `CoreReplicaClient` (full-re-pull hydration,
  ≤100 paging, global-uuid keys, `client_ref` recovery, refresh triggers),
  `OutboxClient` (translated effects with collision guards, the
  persist-before-send journal, sequential chunked replay, optimistic apply,
  duplicate-tolerant convergence), `InMemorySessionStorage`. 33 new tests;
  appkit 74 → 107.
- **C4 — the write lane + flip** (api `86e9e59`; tada `853e11a` + `4f4227e`
  + `348e17c`): `[apps.<slug>] write_lane` config + additive `/-/health`
  apps advertisement (13 tests, api 1269 → 1282);
  `OutboxClient.discardPending` (+2); the webapp write lane (flip flag,
  `session-idb.ts` IDB adapter, `session-lane.ts` composition, sync-engine
  routing + dead-code gates, reactive capture-surface gating; +26 tests);
  desktop post-flip (flip-state fail-safe read, postFlip store mode,
  `redrain.ts` amend queue, controller amend feeding + cache-refresh
  re-pull, POST-FLIP banner) + `scripts/flip-tada.mjs` (+13 tests; electron
  75 → 88).
- **C5 — E2E extension + docs (this session)**: `scripts/e2e-electron.mjs`
  gains S17/S18/S19 (below); **two shipped C4 web defects surfaced and were
  fixed** (findings 1–2 — both invisible to the 456 unit tests, both caught
  by the E2E's real-browser stories); the E2E harness's own date-staleness
  repaired (finding 3); a launch-drain race in S7 made race-proof (finding
  4); +4 web routing/auth-death regression tests (456 → 460); the operator
  runbook (`notes/tada-flip-runbook.md`, NOT committed) + this report +
  README updates.

## Exact SHAs / branches

| Repo | Branch | SHA | Note |
|---|---|---|---|
| memogarden (root) | — | `8997bf0` | C1 spec amendments (provisional 2026-12-14) |
| memogarden-api | `feat/session-drain` | `5660074` | C2 session lane; NOT merged to main |
| memogarden-api | `feat/session-drain` | `86e9e59` | C4 write_lane config + health advertisement; NOT merged to main |
| tada | `feat/session-adapter` | `50aed00` | C3 pure-helper extraction |
| tada | `feat/session-adapter` | `c4bce9e` | C3 session adapter |
| tada | `feat/session-adapter` | `3142be7` | C3 dead-code drop |
| tada | `feat/session-adapter` | `853e11a` | C4 discardPending |
| tada | `feat/session-adapter` | `4f4227e` | C4 webapp write lane |
| tada | `feat/session-adapter` | `348e17c` | C4 desktop post-flip + flip tooling |
| tada | `feat/session-adapter` | `df3c651` | C5: companion pull routing + swallowed auth death (+4 web tests) |
| tada | `feat/session-adapter` | `663191f` | C5: flip tooling stale-`sent` fix (+1 electron test) |
| tada | `feat/session-adapter` | `c577378` | C5: E2E S17–S19 + harness date/race repairs |
| tada | `feat/session-adapter` | `50e6b88` | C5: README (write lane, flip tooling, post-flip, E2E) |

memogarden-system has NO 5.1c changes (main `78c41ae` current; the C5 E2E
rides the 5.1b system worktree at `14418e2`, which is merged to system main).

## Test counts per suite (all re-run green post-C5)

| Suite | Count | Recipe |
|---|---|---|
| memogarden-system | 397 passed | `cd /home/kureshii/.wt/system-51b && ./run_tests.sh` |
| memogarden-api | 1282 passed | `cd /home/kureshii/.wt/api-51b && PYTHONPATH=/home/kureshii/.wt/system-51b ./run_tests.sh` |
| @tada/web | 460 passed (+4 C5: pullCompanion routing ×2, auth-death surfacing ×2) | `npm test -w @tada/web` |
| @memogarden/appkit | 109 passed | `packages/appkit && npm test` |
| @tada/electron | 89 passed (+1 C5: the tooling append-ack regression) | root `npm test` (chain) |
| @tada/core | 88 passed | root `npm test` |
| @tada/adapters | 82 passed | root `npm test` |
| @memogarden/electron-shell-template | 46 passed | root `npm test` |

`tsc --noEmit` clean; `npm run build` + `npm run build:webapp` green.

## E2E — S17/S18/S19 (slice 5.1c), run after the untouched S1–S16

`scripts/e2e-electron.mjs`, fresh scratch per run, scratch platform on the
worktree session+fact lanes. S1–S16 are byte-untouched from 5.1b and green
in every run (attempt 1 exposed finding 3; attempts 2–3 the shipped C4 web
defects, findings 1–2; attempt 4 a settle race; attempt 5 finding 4; attempt
6 finding 5; attempt 7 caveat 5; the final consecutive runs below).

- Run 1 log: `~/.cache/tada-e2e-51c-run1.log` — **ALL 19 STEPS PASSED in
  39.3s** (exit 0)
- Run 2 log: `~/.cache/tada-e2e-51c-run2.log` — **ALL 19 STEPS PASSED in
  38.0s** (exit 0)

Both runs at the pushed tip (`50e6b88`): per step identical (S1–S16 as
5.1b; the gate1 FAIL→gate2 PASS block in each log is S18's designed flip
evidence, not a step failure — zero `[FAIL]` step lines in either log).

Per-step results (identical across both runs; S17–S19 new):

| Step | Result | What it pins |
|---|---|---|
| S17 | PASS | **session-lane write path**: scratch config flipped (`[apps.tada] write_lane = true`) + restart → `/-/health` advertises `apps.tada.write_lane` → fresh-profile Chromium: login (BFF) → capture surfaces go LIVE (`.tl-dayadd` renders only under the advertised lane) → CREATE via the day-add quick-add (time 00:00 keeps the later done un-gated) → the outbox flush POSTs `/mg/drain` (Referer `/apps/tada/`, `op:"create"` under the client-minted uuid) → Core Task with `data.refs.tada` (client uuid), `data.source_id` mirror, **`data.drain.lane:"session"` + `actor:"e2e_admin"`** → EDIT via the detail card (title) → full-mirror amend lands refs-replay-addressed (recovered internal uuid wins), `refs.tada` untouched, lane re-stamped → COMPLETE via the detail card → the completion **Event fact** in Core at the deterministic `metadata.refs.tada = <uid>::<day>` key, `metadata.drain.lane:"session"`, `status:"completed"` — and the note-gate VERIFIED (no Note twin mints for a note-less completion; caveat 5 explains why a webapp-authored note cannot reach one) → SECOND-PASS REPLAY: the done batch's EXACT captured bytes re-POST through the session lane (the §7.5 idempotency contract at the wire; the journal-side crash windows are C3-unit-pinned) → every fact record answers `duplicate` carrying the existing soil uuid, the amend re-maps idempotently, fact count UNCHANGED → logout (BFF) → re-login persists (the written task renders; zero further drain POSTs) |
| S18 | PASS | **flip gate + desktop post-flip**: the S15 adopt day retires from the journal (bytes preserved beside it — caveat 4) → the webapp completion is MIRRORED into the desktop snapshot journal (the deterministic `<uid>::<day>` convergence: expected set == Core) → PENDING seed (fresh entity) → `verifyFlipGate` **FAILS with pending>0 evidence** → the live app's drainNow completes the drain → **PASSES: pending 0, deferred 0, cursor past the final day, Core fact set == expected (missing 0 / extra 0)** → refusal: unacked-drain fixture store (gate refuses BEFORE the gate math — pending.count null) → `executeFlip` writes `app_local/flip.json` (flipped_at, gate counters, tool_version) → second run REFUSES (ONE-WAY) → harness **session-lane** drain (C2's amend-by-global-uuid from node: BFF cookie login + CSRF + Referer binding) resets a Core title behind the desktop's back → desktop close + POST-FLIP relaunch (the boot stdout banner is best-effort only — Playwright can flush it before the harness attaches; the behavioral proof below is the assertion) → **cache-refresh re-pull at boot adopts the Core-side title** into the §6 copy — the reset can only arrive through the post-flip launch re-pull → post-flip edit: optimistic local apply + `redrain-amends.json` queue (Core UNCHANGED) → drainNow redrain → Core shows the amended title, `data.drain.lane:"app_key"` |
| S19 | PASS | **viewer-before-flip regression**: config line stripped + restart → `/-/health` OMITS `apps` entirely → fresh-profile Chromium on the same package: the 5.1b viewer timeline renders, `.tl-dayadd` count 0 (capture surfaces hidden) → detail-card done attempt is INERT (read-only toast, card stays open, no wire traffic) → focus comeback still viewer pull → **0 `POST /mg/drain` across the whole story** |

## ENV recipe (reproduce — reused verbatim from 5.1b)

```sh
# One-time (api worktree has no venv of its own):
ln -s /home/kureshii/memogarden/memogarden-api/.venv /home/kureshii/.wt/api-51b/.venv
git -C /home/kureshii/.wt/system-51b submodule update --init   # schemas submodule

# Builds (worktree):
cd /home/kureshii/.wt/tada-51b
npm install && npm run build && npm run build:webapp -w @tada/web

# Full E2E, scratch platform on the worktree session+fact lanes:
TADA_E2E_API_REPO=/home/kureshii/.wt/api-51b \
TADA_E2E_PYTHONPATH=/home/kureshii/.wt/api-51b:/home/kureshii/.wt/system-51b \
  xvfb-run -a node scripts/e2e-electron.mjs
```

The scratch lives under `~/.cache/memogarden-tada-e2e`, ports 17400/18600
only, killed by `$SCRATCH/gunicorn.pid` (captured pid, verified separately).
The flip tooling runs ONLY against the scratch fixture store
(`$SCRATCH/store` + a minimal refusal fixture) — never `--flip` against
anything real.

## C5 findings (the shipped defects and harness repairs)

1. **The companion's viewer pull was DEAD in the C4 build** (`companion.ts`):
   `webappPull()` returns the STRING `'viewer'` when the flip flag is absent,
   and the wiring did `if (await webappPull()) return` — a truthy string —
   so the 5.1b viewer pull NEVER ran: a fresh-profile companion fetched only
   `/-/health`, never hit the `/mg` 401, and never raised the login banner
   (an empty timeline with no way in). Invisible to the unit tests (they
   assert `webappPull`'s decision, not the wiring). Fixed: `=== 'lane'`;
   pinned by two `pullCompanion` routing tests (viewer falls through —
   `/mg` fires, no drain; lane short-circuits — the fact-journal refresh is
   the fingerprint). Caught by E2E S16.
2. **The lane's auth death was SWALLOWED** (`session-lane.ts`):
   `flushSessionLane`'s post-flush convergence refresh had its own
   `catch { /* keep the flushed posture */ }` — a 401 from the replica
   refresh died there, so an UNAUTHENTICATED lane sat silently inert
   (capture surfaces live — the flag is public plumbing — but no banner, no
   login path, no error). Fixed: auth death propagates from the inner catch
   to the outer 401 lane (banner + pause); non-auth refresh failures keep
   the degrade posture. Pinned by two `flushSessionLane` tests (401 →
   `authExpired: true`; 500 → degrade, `authExpired: false`). Caught by
   E2E S17's flipped-config fresh-profile story.
3. **The E2E harness was date-stale** (latent since 5.1b — both its green
   runs happened ON 2026-12-14): S10 hardcoded the sweep window at
   `2026-12-14T09:00` while adding tasks starting that same day — run on
   12-15, the rollover sweep FLOATS yesterday-started tasks (`start`
   deleted, PRD §6.2) before the reminder pass ever sees them (fired=1).
   Fixed: today-relative dates in the app zone (the sweep's `now` is
   injected, so the wall clock never matters); semantics unchanged. S14's
   fixture days now derive from the POST-settle cursor frontier (strictly
   past every existing day file by construction — S10's real-date done day
   can collide with a cursor-derived fixture day otherwise).
4. **S7's crash-resume replay was launch-racy**: the relaunch's boot drain
   and the explicit `drainNow` both target the rewound batch, so the
   explicit run's summary can legitimately be all-zero (observed once in
   five runs). The evidence now lives on disk + Core: the batch settles
   acked with a `duplicate` for the crash uid, the remap restores, Core
   holds exactly one row (polled, not assumed).
5. **Playwright `route.fetch()` + `route.abort()` HANGS the page request**
   (the first shape of the lost-response simulation): the intercepted
   request neither `finished` nor `failed` — the response is buffered by
   the route's internal fetch and the abort cuts it before fulfill, leaving
   the page's `await fetch()` stuck; worse, the outbox's shared in-flight
   flush then blocks every later replay attempt. The lost-response window
   is therefore pinned at the WIRE instead: the done batch's exact captured
   bytes re-POST through the session lane and must answer pure duplicates
   (the journal-side crash windows — before-POST and after-apply — are
   C3-unit-pinned). Recording so the next E2E doesn't rediscover this the
   hard way.
6. **The flip gate's in-flight signal counted STALE `sent` lines** (shipped
   C4 tooling gap, found by S18, fixed in C5): crash-resume acks APPEND —
   the original `sent` line is never rewritten, the ack lands as a new line
   with the same batch_id — so counting bare `sent` lines reported every
   post-crash store as permanently in-flight (the E2E store showed SIX
   "unacked" batches from S7+S15's crash exercises; a real operator store
   after ONE crash-resume would refuse forever). Fixed in
   `readDrainLogTail`: a batch is unacked only when its LATEST line is
   `sent`; pinned by a new electron tooling test (append-ack shape judged
   settled, a genuinely-late sent still refuses). Electron 88 → 89.

## Deviations / judgment calls (C5; C2–C4's are in their phase reports)

1. **S17 runs before S18's flip with the config ALREADY flipped** — §13.1's
   real cutover order is config-line → webapp lane → desktop-store flip, and
   the S18 gate's Core-fact equality REQUIRES the journal to mirror every
   session-lane fact first (S18 seeds the mirror explicitly). The parent's
   S17→S18 listing is honored as content, executed in the only order the
   gate math allows.
2. **The synthetic adopt day is retired from the journal before the gate**
   (rename, bytes preserved) — see caveat 4; a tooling gap surfaced, not
   papered over (the runbook documents the operator-facing reading).
3. **S18's Core-side reset rides the harness SESSION lane** (BFF cookie +
   CSRF + Referer from node) exercising C2's amend-by-global-uuid from
   outside the browser — the strongest form of the "Core field
   reset-then-repulled" assertion the task offered.
4. **The harness re-pins the desktop's instance registry after the S17
   restart**: the scratch instance_id rotates per boot (§8.1), so the S17
   config flip staled the desktop's pin and its next drain would fail
   closed — the E2E writes the live health id into the registry (the same
   end state S9's confirm flow produces, without the dialog round-trip).
   The POST-FLIP boot banner is likewise asserted best-effort only
   (Playwright can flush boot-time stdout before its harness attaches);
   the behavioral proof — the cache-refresh adopting the Core-side reset —
   is the assertion the step stands on.
5. **A bash wrapper around the first E2E run of the day masked a failure
   exit** (the `; echo EXIT=$?` compound swallowed node's exit 1 — the run
   LOG is the authority; the two final green runs run bare, no wrapper).
6. Fences held: scratch 17400/18600 only; kills by captured/pidfile pid in
   their own invocations, verified separately; the flip tooling touched only
   scratch fixture stores (module-import sanity fixture under the cache
   root, cleaned); primaries, `tada.service`, `~/.local/share/tada`, prod
   :7400, CF/tunnel/config.toml, memogarden.service untouched; no merges to
   main.

## Checklist updates (supersedes the 5.1b addendum's 5.1c items)

- **"Flip tooling lands in 5.1c" — DONE** (C4 `348e17c`): the cutover
  document is `notes/tada-flip-runbook.md` (operator preconditions, the
  exact `--verify`/`--flip` commands against the real store root, the
  config.toml line + service restart, the post-flip verification checklist,
  rollback reality, and the ONE-MOMENT rule).
- **Retirement ordering UNCHANGED** from the 5.1b addendum (which folds in
  write-lane memo §8–§9 rulings R1–R3): operator NOTIFICATION gate before
  any retirement step; `tada.service` retirement ADDITIONALLY gated on a
  live phone-reminder lane (its own future slice — nothing in 5.1c solves
  reminders); flip + backend/Access/tunnel retirement as ONE moment in
  fixed order (flip FIRST, importer retires at the flip, old PWA
  read-from-frozen).
- The dissolved "stale mirror sweep" decision stands (R1: the feeder IS the
  fact lane; the importer retires at the flip).

## State

- Both integration branches pushed, NOT merged to main (the parent merges
  after this report): api `feat/session-drain` (5660074 + 86e9e59), tada
  `feat/session-adapter` (50aed00 → 348e17c + the C5 commits). Worktrees
  left registered in awt with clean trees.
- The report + runbook files are NOT git-committed (slice convention).
- The scratch + logs: two green run logs at
  `~/.cache/tada-e2e-51c-run{1,2}.log`; scratch roots deleted after each
  run (the harness's own cleanup); no leftovers under the cache root beyond
  the logs.

## Deploy addendum (2026-12-15, operator-authorized)

- **Deployed to prod**: memogarden.service restarted on api `6d5bdec` — fact
  lane + session-drain + write_lane advertisement live on :7400
  (`write_lane` UNSET = viewer posture; the config line remains the
  operator's cutover-day step). Surface battery green: /-/health, /apps/tada/
  308+200, sw.js Service-Worker-Allowed, bogus-Host 403, readly/artilab 200,
  legacy :8600 healthy. `safe_mode` startup warning = pre-existing since
  11-18 (154×), unrelated.
- **Companion installed** at ~/.local/share/memogarden/apps/tada/ (packaged
  from a detached worktree at tada main — never built in the primary).
- **Desktop installed** at ~/.local/opt/tada-electron/ (full-copy install,
  self-contained build, xvfb smoke green with isolated store) +
  memogarden-tada.desktop launcher entry. First run = RFC-018 enrollment +
  EMPTY §6 store (old-store migration = checklist step 2, operator).
- **Sixth shipped defect found post-E2E**: `bin/tada-electron.sh` resolved
  ROOT one level short (bin/ sits at packages/electron/bin — three levels up
  to the repo root); every direct invocation broken; the E2E never exercises
  the wrapper. Landed tada main `0738c9e` (pushed).
- **Operator post-check rulings**: webapp + desktop verified working;
  enrollment workflow ruled CONFUSING (typed URL required even for
  localhost) — future session owns enrollment UX (candidates: loopback
  default, §11.4 bootstrap, §9 mDNS); mDNS self-test parked with operator;
  **next slice = unified notifications** (design brief committed
  `notes/unified-notifications-design-brief.md`, 4401d70 — absorbs the
  reminder-lane direction; retirement gate unchanged).
