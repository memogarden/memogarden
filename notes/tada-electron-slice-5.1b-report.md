# Slice 5.1b report — tada fact-drain + companion webapp (all four phases)

Implementing sessions 2026-12-14. Phase reports (committed, detailed):
`tada-electron-51b-phase1-report.md` (platform fact-drain lane),
`tada-51b-phase2-report.md` (appkit fact records + snapshot feeder),
`tada-51b-phase3-report.md` (companion viewer webapp). This file is the
slice-level summary + the phase-4 E2E + the cutover-checklist addendum. It is
deliberately NOT git-committed.

## Slice summary

- **Phase 1 — platform fact-drain lane** (api `feat/drain-facts`, system
  `feat/fact-drain-lookup`): `/mg/drain` gains a per-record fact lane
  (`Event`/`Note` creates only; entities unchanged). Facts resolve per
  record: own-lane ref replay (`Soil.find_fact_by_ref`) → cross-lane ADOPT
  (`Soil.find_fact_by_source`, keyed on the payload's importer identity with
  a `metadata.day` narrow) → mint via the importer persistence path with
  `metadata.refs.<app_id>` + `metadata.drain` provenance and the fail-closed
  triage scope stamp. 24 system tests + 30 api drain tests + 1 nested
  metadata-filter test.
- **Phase 2 — appkit fact records + tada snapshot feeder**: the appkit
  DrainClient gains a fact-source hook (records merge BEFORE the Kahn
  ordering so every Note's `contained_by` resolves in-batch), deterministic
  internal uuids (`<uid>::<day>`, `<uid>::<day>::note`), importer-shaped
  payloads straight out of `translate.py` semantics, remap keys admitting
  composite uuids, and a write-after-ack cursor
  (`app_local/drain-facts-cursor.json`) that makes kill-9 rebuilds
  duplicate-safe. Tada's Electron main wires `SnapshotFactFeeder` into every
  existing drain trigger (no trigger code changed). 13 appkit + 20 electron
  tests.
- **Phase 3 — companion viewer webapp**: `packages/web` builds twice —
  `dist/` (root-anchored, Electron runtime, byte-compat) and `dist-webapp/`
  (`/apps/tada/`-anchored via a single `APP_BASE` source that anchors the
  vite base, the path-scoped companion service worker, and the webapp
  manifest). BFF cookie login (`/auth/session` + CSRF double-submit),
  read-only `/mg` entity lane with degrade-not-fabricate adapter, replica
  IndexedDB as the offline cache, `scripts/package-app.mjs` packaging +
  `memogarden.app.yaml` `webapp` mode. 64 new web tests (366 → 430).
- **Phase 4 — E2E extension (this session)**: `scripts/e2e-electron.mjs`
  gains S14 (fact-drain), S15 (cross-lane adopt + kill-9 replay), S16
  (companion hosting + headless login story); `boot.sh` gains an optional
  `TADA_E2E_PYTHONPATH` pass-through so the scratch platform runs the
  worktree api+system lane; full suite green twice consecutively (logs
  below). Two shipped-code defects surfaced and were fixed (see Findings 1–2
  — both phase-3 artifacts that unit tests could not catch); the rest is
  harness work.

## Exact SHAs / branches

| Repo | Branch | SHA | Note |
|---|---|---|---|
| memogarden-api | `feat/drain-facts` | `e2bdd2d` | fact lane + nested query_facts paths; NOT merged to main |
| memogarden-system | `feat/fact-drain-lookup` | `14418e2` | `find_fact_by_ref` / `find_fact_by_source`; schemas submodule pinned `efa8184`; NOT merged to main |
| tada | `feat/companion-fact-drain` | tip `84e40a1` — phase 4 (`d7f892c` companion fixes + `84e40a1` E2E) on top of the integration merge `eed76ef` (`669e30f` appkit + `616b710` electron feeder + `a4e167d`/`7e5d7eb` webapp/package) | pushed to origin; NEVER merged to main by this session |

Worktrees: `/home/kureshii/.wt/api-51b`, `/home/kureshii/.wt/system-51b`,
`/home/kureshii/.wt/tada-51b` (all registered in awt). Primaries,
`tada.service` (:7427), `~/.local/share/tada`, prod :7400, CF/tunnel/config
untouched throughout.

## Test counts per suite

| Suite | Count | Recipe |
|---|---|---|
| memogarden-system | 397 passed | `cd /home/kureshii/.wt/system-51b && ./run_tests.sh` |
| memogarden-api | 1242 passed | `cd /home/kureshii/.wt/api-51b && PYTHONPATH=/home/kureshii/.wt/system-51b ./run_tests.sh` |
| @tada/web | 430 passed | `npm run test -w @tada/web` |
| @memogarden/appkit | 74 passed | `npm run test -w @memogarden/appkit` |
| @tada/electron | 75 passed | `npm run test -w @tada/electron` |
| @tada/core | 88 passed | root `npm test` |
| @tada/adapters | 82 passed | root `npm test` |
| @memogarden/electron-shell-template | 46 passed | root `npm test` |

(phase-1/2/3 numbers; phase 4 changed no unit tests — it extended the E2E
harness only.)

## Phase-4 harness changes

1. **`scripts/e2e-scratch/boot.sh`** — optional `TADA_E2E_PYTHONPATH`
   pass-through: when set, `PYTHONPATH=<value>` is added verbatim to the
   `env -i` scrub line (assembled via `set --`, so UNSET ⇒ the exec argv is
   byte-identical to before). `TADA_E2E_API_REPO` already existed. The api
   worktree's `.venv` is a symlink to the primary venv
   (`ln -s /home/kureshii/memogarden/memogarden-api/.venv
   /home/kureshii/.wt/api-51b/.venv`) — shebangs resolve to the primary
   python for deps while `--chdir` + PYTHONPATH bring the WORKTREE api/system
   code in (PYTHONPATH precedes the site-packages `.pth` entries; verified:
   worktree modules export `find_fact_by_ref` / `DRAINABLE_FACT_TYPES`, the
   primary modules do not).
2. **`scripts/e2e-electron.mjs`** — S14/S15/S16 (below), plus the migrated
   legacy-snapshot seed now carries `timeZone` (finding 4) and S16
   parse-checks the packaged worker (finding 1).
3. **`packages/web/public/webapp/sw.js`** — one doc comment contained
   `*/` inside the block comment (`tada-shell-*/tada-runtime-*`), which
   terminated the comment early and made the whole worker fail SCRIPT
   EVALUATION at registration — the companion never got a service worker.
   Fixed (reworded); `node --check` added to S16 as the regression guard.
4. **`packages/web/src/lib/mg.ts`** — `PAGE_COUNT` 500 → 100 (finding 2):
   the api caps `count` at `le=100`; the oversized page 400'd every pull and
   the companion could never populate its timeline.

## E2E — ×2 consecutive green

Full `scripts/e2e-electron.mjs` (S1–S16), fresh scratch per run, scratch
platform running the WORKTREE lane (`API_REPO` + `PYTHONPATH` recipe below).

- Run 1 log: `~/.cache/tada-e2e-51b-run1.log` — **ALL 16 STEPS PASSED in
  21.4s** (exit 0)
- Run 2 log: `~/.cache/tada-e2e-51b-run2.log` — **ALL 16 STEPS PASSED in
  21.8s** (exit 0)

Per-step results (identical across both runs; S1–S13 are the untouched
slice-D steps, S14–S16 are new):

| Step | Result | What it pins |
|---|---|---|
| S1 | PASS | electron_major gate refuses out-of-range, exit 2 |
| S2 | PASS | legacy-store migration 13 files, verifier 0 mismatches, idempotent re-run 0 |
| S3 | PASS | `app://tada` origin, secure context, 0 TCP listeners, PSS ~357 MiB |
| S4 | PASS | offline authoring + opId replay |
| S5 | PASS | RFC-018 enrollment, kwallet keyring, ciphertext-only vault |
| S6 | PASS | entity drain (9 Tasks + 1 Recurrence), remap + Core refs verified — the migrated snapshot's Event fact rides this drain on the worktree lane |
| S7 | PASS | kill -9 mid-drain crash-resume (entities) |
| S8 | PASS | §7.2 drained read-only offline, online edit + cache refresh |
| S9 | PASS | instance_id mismatch fail-closed → confirm → drain |
| S10 | PASS | notification sweep (task + virtual occurrence) + retract |
| S11 | PASS | in-app TickTick sync, zero /reload |
| S12 | PASS | destroy()-not-hide window lifecycle, exit 0 |
| S13 | PASS | 0 pageerrors / console.errors / legacy requests across launches |
| S14 | PASS | **fact-drain**: 2 fixture day files (4 entries day A Asia/Singapore — done+notes, cancelled-without-notes, no-notes done, recurring uid; 1 entry day B America/New_York, recurring uid's second day) → drain mints exactly 6 facts (5 Events + 1 Note); every fact verified in Core via the 18600 lane: `metadata.source:"tada"`, `metadata.day`, `metadata.refs.tada` (= the deterministic `<uid>::<day>` key — **worktree-lane-only proof**), `metadata.drain` provenance block, scope stamp, `data.source_id` = RAW uid, `metadata.resolved_at`, and translate-rule `canonical_at` (completed → resolved_at; cancelled-with-start → start_at); remap carries the 6 `soil_`-prefixed composite keys; acked drain_log results all `via:"mint"`; cursor advanced to the terminal past-the-end form; `contained_by` Note→Event verified as a soil ROW (read-only sqlite on `$SCRATCH/data/soil.db`) with both soil uuids |
| S15 | PASS | **adopt + replay**: an importer-shaped Event pre-seeded via `POST /mg add` (JWT/admin) for the same (uid, day) → the app's drain ADOPTS it: summary duplicates=1/drained=0, acked result `via:"adopt"` carrying the PRE-EXISTING `soil_` uuid, remap re-derives the same uuid, Core holds EXACTLY one row for (uid, day) and it carries no `refs.tada` (adopt never stamps the immutable importer fact); then kill -9 mid-fact-drain (S7 technique: rewind to sent-not-acked via batch_id from the `sent` entry, SIGKILL, relaunch) → replay duplicate-safe (replayedBatches=1), same uuid re-derived, no duplicate row, cursor converged past the adopt day |
| S16 | PASS | **companion hosting + login**: packaged worker parse-checks; `/apps/tada/` 200 app-anchored shell; bare path 308 → trailing slash; `sw.js` served with `Service-Worker-Allowed: /apps/tada/` and the companion `BASE` identity; first asset 200; unknown slug 404; hostile-Host 403. Headless Chromium story: fresh profile → auth banner + LoginPanel → SW installed with scope `http://localhost:17400/apps/tada/` controlling the page → login (scratch operator creds, BFF password lane) → banner clears → timeline renders the drained entities (`Migrated floating task` afloat + `Notify E2E task` today) → logout via the BFF lane (`DELETE /auth/session` + CSRF double-submit) → focus-pull re-raises the banner → re-login survives a full reload; 0 pageerrors |

## ENV recipe (reproduce)

```sh
# One-time (api worktree has no venv of its own):
ln -s /home/kureshii/memogarden/memogarden-api/.venv /home/kureshii/.wt/api-51b/.venv
git -C /home/kureshii/.wt/system-51b submodule update --init   # schemas @ efa8184

# Builds (worktree):
cd /home/kureshii/.wt/tada-51b
npm install                       # workspaces, lockfile-pinned
npm run build                     # electron main + web dist/
npm run build:webapp -w @tada/web # dist-webapp/ (companion)

# Full E2E, scratch platform on the worktree fact lane:
TADA_E2E_API_REPO=/home/kureshii/.wt/api-51b \
TADA_E2E_PYTHONPATH=/home/kureshii/.wt/api-51b:/home/kureshii/.wt/system-51b \
  node scripts/e2e-electron.mjs
# (or `npm run e2e:electron` under xvfb-run with the same env)
```

The scratch lives under `~/.cache/memogarden-tada-e2e`, ports 17400/18600
only, killed by `$SCRATCH/gunicorn.pid` — never by process name.

## ⚠ Fidelity caveat (companion viewer v1) — READ BEFORE DAILY-DRIVING

The companion webapp is an **entities-only v1 viewer**. Completion history
lives in Core as Event/Note FACTS, which the viewer does not render yet:

- **Past-day done rails are EMPTY** (never fabricated from missing data).
- **Desktop-completed tasks render OPEN** (Core's drained Task wire data
  carries no `completedAt` — it rides `app_local.raw`, stripped at the drain
  wire).

The old PWA (`tada.ngjunsiang.me`, Phase W) remains the capture + reminder
surface during the overlap; the desktop Electron app shows the true done
state locally. Fact hydration lands with **5.1c's CoreReplicaClient (C3)** —
do not treat the companion's rails as the completion record until then.

## Checklist addendum — cutover gates after slice 5.1b

Supersedes the gate stack in `notes/tada-electron-cutover-checklist.md`
where they differ; that file's operator mechanics (pre-flight, records,
rollback) remain valid. The ordering rules below fold in the webapp
write-lane memo §8–§9 rulings (R1–R3 + phone-first addendum).

1. **Companion shipped (this slice) + operator NOTIFICATION gate (R2)** —
   the agent must notify the operator BEFORE any retirement step executes.
   Slice 5.1c (write lane + session-drain amendment + flip tooling) is still
   required before the flip; its absence gates everything below.
2. **`tada.service` retirement is ADDITIONALLY gated on a live
   phone-reminder replacement lane** (write-lane memo §8 ruling 4 — its own
   future design+build slice: platform VAPID web-push + subscription
   entities + a systemd-user-timer sweep over Core due items). Until that
   lane is LIVE and verified on the phone, the old backend + old PWA stay
   live and the writer era continues (no §13.1 gate is violated — the
   migration simply waits). Billy is unaffected (no reminders).
3. **Flip + `tada.service` retirement are ONE cutover moment, in FIXED
   order** (write-lane memo §9 ordering consequence):
   a. reminder lane live and verified on the phone;
   b. new PWA installed on the operator's devices during the overlap window
      (apex `ngjunsiang.me/apps/tada/` per R3 — operator stands the ingress
      line + platform hostname; no Access app needed, the BFF login is the
      gate). Package artifact: `npm run build:webapp -w @tada/web && node
      scripts/package-app.mjs` → `build/apps/tada/` (manifest `modes:
      [electron, webapp]`, `entry.webapp: dist-webapp/`) — install by
      copying that directory into the platform apps root (or pointing
      `[platform] apps_dir` at it) and reloading the api;
   c. FLIP (5.1c tooling, operator-executed, full-drain gate green first:
      pending == 0, deferred == 0, snapshot facts complete): webapp write
      lane ON, §6 demoted to desktop cache, old backend store FROZEN,
      importer retires at the flip, old PWA goes read-from-frozen;
   d. backend + Access + tunnel retirement (old checklist steps 4–5).

**Dissolved decision — "stale mirror sweep"**: the earlier checklist's
pre-flip mirror-sweep step (slice-5.1 checklist step 3) is DISSOLVED by
ruling R1: the app's snapshot fact feeder drains snapshot facts with
importer-identity ADOPT, so there is no double-lane divergence to sweep —
the importer retires at the flip and the feeder is the fact lane. (The
billy-side zombie sweep is slice 5.2's checklist, unaffected.)

**Flip tooling**: lands in 5.1c (C4) — the cutover runbook points there, not
to this slice.

## Findings / deviations (phase 4)

1. **The companion service worker shipped UNPARSEABLE** (phase-3 artifact):
   a doc comment inside `packages/web/public/webapp/sw.js` contained the
   sequence `*/` (`tada-shell-*/tada-runtime-*`), ending the block comment
   early; `navigator.serviceWorker.register` failed with "ServiceWorker
   script evaluation failed" and the app silently ran online-only (the
   register lane never throws — by design). Undetected by the 430 web tests
   because they assert on the worker's SOURCE, never evaluate it. Fixed with
   a one-line reword + S16 now runs `node --check` on the PACKAGED worker.
2. **The companion pull shipped with an oversized `/mg` page** (phase-3
   artifact): `mg.ts` paginated with `PAGE_COUNT = 500`, but the api's
   QueryRequest caps `count` at `ge=1, le=100`
   (`api/schemas/semantic.py:150`) — every pull 400'd, so the login flow
   worked but the replica never populated and the timeline stayed empty.
   Undetected by the mg-adapter tests (mocked wire). Fixed: `PAGE_COUNT =
   100`; 430 web tests still green; surfaced by S16's end-to-end login →
   render assertion.
3. **The IPC drain surface is the UI projection**: `appkit:drain` returns
   `summaryForUi(summary)` (pinned renderer-bridge shape, phase-2), which
   omits the SDK summary's additive `factsDrained`/`factsDuplicates`. S14/S15
   therefore assert fact counts on (a) the fact-aware `drained`/`duplicates`
   tallies of the IPC summary and (b) the persisted per-record results in the
   acked `drain_log.ndjson` entries (status/via/global_uuid — the strongest
   form: S14 requires six `via:"mint"` results, S15 requires the
   `via:"adopt"` duplicate carrying the importer uuid).
4. **The migrated snapshot seed needed `timeZone`**: migration relocates
   `app_local/snapshots/*.json` byte-identical, and the seeded legacy
   snapshot lacked the (now schema-required) `timeZone` — with the feeder
   live, S6's drain would have failed closed
   (`fact_feeder_invalid_snapshot`). The legacy seed fixture now carries
   `Asia/Singapore` (byte-identical relocation preserved, verifier green).
5. **Cursor frontier edge (documented, worked with, not changed)**: a
   snapshot day file dated EXACTLY at the cursor's `last_day` (with the
   terminal empty boundary) is skipped as "fully drained prior state" — so
   S15's adopt day is seeded at `last_day + 1`. Crash-window rewinds target
   the pre-S14 frontier for the same reason. Shipped feeder semantics
   unchanged.
6. **Fixture days are computed from the live cursor frontier** (`dayAfter`
   chains), making S14/S15 date-independent of the real calendar (S10's done
   op writes a real-date snapshot day; the fixtures always land strictly
   beyond it). Expected UTC strings are computed with the same luxon lane as
   the feeder, so they cannot drift.
7. **E2E iterations to green**: attempt 1 exposed finding 3 (asserted
   `factsDrained` on the IPC shape); attempt 2 exposed a harness bug in the
   S15 rewind (searched `acked` entries for `records`; acked entries carry
   `results` — fixed to S7's exact technique: batch_id from the `sent`
   entry); attempt 3 exposed finding 1 (the worker parse failure — root
   cause in the shipped worker, fixed); attempt 4 exposed finding 2 (the
   400-ing page size — root cause in the shipped mg.ts, fixed); attempts 5–6
   are the two consecutive green runs recorded above.
8. **S16 logout** goes through the BFF lane itself (`DELETE /auth/session`
   with the CSRF double-submit header from the page) — the companion UI has
   no logout control by design; the focus-pull then re-raises the auth
   banner, and the re-login survives a full reload (cookie persistence
   sanity).
9. Fences respected: scratch 17400/18600 only; kills only by pidfile pid or
   captured pid (each kill its own invocation, verified separately); no
   systemd/CF/tunnel/config touches; no merges to main; the two phase-1/2
   worktrees were only READ (venv symlink + submodule init per the pinned
   recipe).

## State

- `feat/companion-fact-drain` pushed with the phase-4 commit(s) on top of
  `eed76ef`; working tree clean. Parent merges after reviewing this report.
- The report file itself is NOT committed (per slice convention; parent
  commits the notes).
- Untouched per fences: `~/ngjunsiang/tada`, `tada.service`, `~/.local/share/tada`,
  prod platform (:7400), CF/tunnel/config state.
