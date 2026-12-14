# Slice 5.1b phase 2 report — appkit fact records + tada snapshot feeder

Implementing session 2026-12-14. Implements design decisions 11–15
(`notes/tada-electron-51b-design-decisions.md`) against the phase-1 landed
wire contract (api `e2bdd2d` / system `14418e2`), per ruling R1. All work
in the registered worktree `/home/kureshii/.wt/tada-51b` (branch
`feat/companion-fact-drain`, off tada main `2f3bb53`); primaries,
`tada.service`, and `~/.local/share/tada` untouched. E2E (decision 19) not
started — that is phase 4; unit tests mock the wire.

## What landed (pushed `origin/feat/companion-fact-drain`)

Commit **`669e30f`** — "feat(appkit): fact-record drain lane":

- `packages/appkit/src/types.ts`: `DRAINABLE_FACT_TYPES` + `isFactRecordType`
  (the api router mirror), `FactDrainRecord` (closed payload shape doc),
  `DrainResultStatus.via?` (additive observability), `DrainSummary`
  additive optional `factsDrained` / `factsDuplicates` (existing fields
  untouched).
- `packages/appkit/src/drain.ts`:
  - `DrainFactSource` hook interface — `collect()` + optional
    `onBatchAcked(results)`; `DrainClientOptions.factSource`.
  - `_drainNow`: fact records collected AFTER the entity pending set, merged
    BEFORE `orderRecordsTopologically` (decision 11) — a Note's
    `contained_by` target is its Event's internal uuid from the same
    collection, so the existing Kahn pass orders Event first. Fact uuids
    join `knownInternal` BEFORE `toDrainRecord` runs (otherwise the
    same-batch keep misclassifies as orphan — caught by tests, see
    surprises below). Facts are deliberately NOT skipped when already in
    remap: the source owns its cursor and may lag the remap (crash between
    ack-log and cursor write); skipping would wedge the cursor forever,
    while re-sending is idempotent server-side and its ack is what advances
    the cursor. Non-fact / non-create records from a fact source fail the
    run (`AppkitError 'invalid_fact_record'`) — loud contract violation.
  - `toDrainRecord` fact branch: closed payload passes verbatim (no
    `app_local` strip; unknown payload keys stay a server-side reject),
    `assertNoFactPayloadCollision` guards `metadata.drain` /
    `metadata.refs.<app_id>` client-side (decision 15 bug-guard); relation
    rewrite unchanged and value-agnostic (remap values may be `soil_`-
    or `core_`-prefixed; orphan targets omitted).
  - `sendBatch`: fsync'd `sent` → POST → remap FIRST → fsync'd `acked` →
    summary tally (fact-aware via the batch's fact-uuid set) →
    `factSource.onBatchAcked(results)` — the write-after-ack point
    (decision 14).
  - `reconcileRemapLoss` now re-derives BOTH lanes (decision 13): entities
    (`data.refs.<app_id>`) AND facts via `POST /mg op:"query"
    target_type:"fact" filters {"metadata.source": appId}` reading
    `metadata.refs.<app_id>` (values `soil_`-prefixed; importer facts lack
    the refs key so they never false-hit). Same fail-closed contract:
    `RemapReconciliationError` only when the log AND both lookups derive
    nothing; a partial derivation proceeds because the missing lane
    re-drains as server-side duplicates (refs replay).
- `packages/appkit/src/store.ts`: `recordRemap` keys validated by a new
  `validateRemapKey` — admits the composite deterministic fact uuids
  (`<uid>::<day>`, `<uid>::<day>::note`; the old `validateSegment` charset
  rejects colons) while refusing control chars, >512-char keys, and the
  §6.2 `core_` prefix. Keys never become path segments, so path-strictness
  is not required of them.
- `packages/appkit/src/index.ts`: new exports.
- `packages/appkit/test/drain-facts.test.ts` (new, 13 tests).

Commit **`616b710`** — "feat(electron): tada snapshot fact feeder":

- `packages/electron/src/fact-feeder.ts` (new): `SnapshotFactFeeder`
  implements `DrainFactSource` over `app_local/snapshots/<YYYY-MM-DD>.json`.
  - Translation mirrors `providers/tada-importer/tada_importer/
    translate.py` exactly (decision 12): Event `data {source_id: raw uid,
    title, kind, start_at?, ends_at? (EXCLUSIVE start+duration), tags?}`,
    `metadata {source: appId (= "tada"), day, status (done→completed /
    cancelled→cancelled), resolved_at}`, `canonical_at` = resolved_at when
    completed else (start_at else resolved_at); Note only for non-blank
    notes (raw untrimmed text carried, trim-gated) with
    `metadata.task_source_id` + `relations [{relation_type:
    "contained_by", target: <Event internal uuid>}]`. Unknown outcomes
    yield no records (translate.py semantics; the zod schema only admits
    done/cancelled anyway). UTC math rides the same luxon lane as
    `mapping.ts naiveToUtcIso`, post-formatted to the Python-`isoformat`
    shape (`+00:00`) against the SNAPSHOT FILE's `timeZone`.
  - Deterministic uuids `<uid>::<day>` / `<uid>::<day>::note`;
    `parseFactInternalUuid` round-trips (tada uids are UUID-shaped, so
    `::` is unambiguous).
  - `collect()`: days ascending (day files listAppLocalFiles sorted),
    entries sorted by uid, Event before Note — deterministic rebuilds.
    A schema-invalid snapshot file throws
    (`'fact_feeder_invalid_snapshot'`) — fail closed on corrupt app-local
    state.
  - Cursor `app_local/drain-facts-cursor.json` `{last_day, boundary}`
    (decision 14): `advance()` walks candidate days from acked results
    (mapped/duplicate only; deferred/rejected hold the frontier), holds at
    the first partial day with the covered uids as its boundary, treats an
    empty-boundary `last_day` as its recorded fully-drained prior state,
    and points PAST the final day when every candidate is covered so
    `collect()` reaches a terminal no-op instead of re-emitting the final
    day as duplicates forever. Cursor writes happen ONLY inside
    `onBatchAcked` (after the drain_log `acked` entry is fsynced) and only
    when the computed cursor differs — kill-before-ack leaves the cursor
    untouched and the deterministic rebuild re-emits identical records the
    server dedupes via refs replay / cross-lane adopt.
- `packages/electron/src/main.ts`: feeder constructed and wired as
  `factSource` on the DrainClient; the §7.4 core adapter now passes
  `type`/`filters` through to `CoreClient.query` so the facts
  re-derivation query reaches `POST /mg target_type:"fact"`. Drain
  triggers themselves unchanged (see wiring below).
- `packages/electron/src/index.ts`: feeder exports (its own
  `naiveToUtcIso` intentionally not re-exported — `mapping.js` owns that
  export name).
- `packages/electron/test/fact-feeder.test.ts` (new, 20 tests).

## Test counts (before → after)

| Suite | Recipe | Before | After |
|---|---|---|---|
| @memogarden/appkit | `npm run test -w @memogarden/appkit` | 61 | **74** (+13) |
| @tada/electron | `npm run test -w @tada/electron` | 55 | **75** (+20) |
| @tada/web | `npm run test -w @tada/web` | 366 | **366** (untouched baseline, as expected — phase 3 landed on a different branch/worktree) |
| @tada/core | root `npm test` | 88 | 88 (untouched) |
| @tada/adapters | root `npm test` | 82 | 82 (untouched) |
| @memogarden/electron-shell-template | root `npm test` | 46 | 46 (untouched) |

`tsc --noEmit -p tsconfig.json` clean on all six packages; `npm run build`
green (this branch has the single build output — the phase-3 `dist-webapp`
dual build is not present here, as expected). Note: the worktree had no
`node_modules`; a fresh `npm install` (workspaces, lockfile-pinned) was run
inside the worktree only — esbuild postinstall scripts remain blocked by
the install-scripts policy and nothing needed them.

## Drain-trigger wiring found (feeder rides ALL of them unchanged)

All triggers converge on `DrainClient.drainNow()`; the feeder hooks INSIDE
the client, so no trigger code changed:

- `packages/electron/src/controller.ts:225-231` — `start()`: launch trigger
  `drainNowNonBlocking()` + `drainClient.startPeriodic(intervalMs)`.
- `controller.ts:239-244` — `drainNowNonBlocking()` → `drainClient.drainNow()`.
- `controller.ts:378-390` — `handleDrain()` ← `ipcMain.handle('appkit:drain')`
  (the renderer PlatformPanel's drain-now is renderer→IPC into this).
- `controller.ts:690` — `handleSyncTickTick()` fires `drainNowNonBlocking()`
  when enrolled.
- `main.ts:360` — `controller.start()` invoked at boot;
  `will-quit`/`window-all-closed` → `controller.stop()`.
- DrainClient callbacks (`onDrainComplete`/`onDrainError`) land in
  `controller.recordDrainOutcome/Failure` → full `AppkitStatus` push on
  `'drain-status'`; `DrainSummaryUi`/`AppkitStatus` left untouched (the
  pinned renderer bridge keeps its exact shape — facts counts are additive
  on the SDK summary only).

## Contract surprises / findings

1. **`recordRemap` rejected composite fact uuids.** `validateSegment`'s
   charset has no colons, so persisting the ack mapping for
   `<uid>::<day>` threw. Fixed with the dedicated remap-key rule (keys are
   JSON keys, never path segments). No decision change needed — decision
   12 pins the uuid form, the store just had to admit it.
2. **In-batch keep ordering.** The first cut added fact uuids to
   `knownInternal` AFTER building the wire records, so a Note collected
   before its Event lost its `contained_by` relation to the orphan
   omitter. Fixed by joining fact uuids into `knownInternal` before
   `toDrainRecord` runs; the Kahn ordering then resolves the edge in-batch
   (pinned by tests on both sides).
3. **Cursor frontier needed two refinements beyond the decision text** to
   actually converge: (a) `last_day` with an EMPTY boundary is the recorded
   "fully drained" prior state and must be passable without fresh acks,
   else the frontier wedges at the last cross-run day; (b) when every
   candidate day is covered the cursor points one day PAST the final
   snapshot day (`dayAfter`), so `collect()` terminates instead of
   re-emitting the final day as duplicates on every future run. Both stay
   inside the pinned invariant ("days < last_day fully drained; days >
   last_day not drained") — the past-the-end day simply has no snapshot
   file yet, and a future file for it resumes normally.
4. **Luxon formats UTC as `Z`, translate.py as `+00:00`.** Post-format
   normalized so drained `canonical_at`/`resolved_at`/`start_at`/`ends_at`
   are byte-compatible with the importer lane.
5. **Adopt/duplicate contract verified:** phase-1's decision 6 holds —
   duplicate results carry `global_uuid` (the feeder tests assert an
   adopt-style duplicate with a `soil_` global advancing the cursor). No
   contract break; the STOP condition in the task spec never triggered.
6. **Phase-1 api worktree is the facts-query reference of record**
   (`/home/kureshii/.wt/api-51b`, `e2bdd2d`): `handle_query_facts` route is
   `POST /mg op:"query" target_type:"fact"` with dotted
   `metadata.<field>` filters (nested paths incl. dashes per its nested-
   path finding). The appkit queries `filters {"metadata.source":
   appId}` and reads `metadata.refs.<app_id>` off
   `results[].uuid`/`metadata` (uuid `soil_`-prefixed server-side).
   SG-10 scope filtering can shorten pages before LIMIT (phase-1 note) —
   the paginated scan has the same known posture as the entity scan.

## Deviations / judgment calls vs decisions 11–15

1. **`factsDrained`/`factsDuplicates` typed optional but always
   initialized** in `_drainNow` (0 defaults). The "additive counts, keep
   existing fields untouched" wording is satisfied; consumers can read
   them unconditionally on new summaries while old serialized summaries
   stay shape-compatible.
2. **Non-fact records from a fact source fail the run loudly**
   (`'invalid_fact_record'`) rather than being skipped: the hook contract
   says Event/Note creates only, and silent dropping of a mis-shaped
   record would hide an app bug from the summary.
3. **Terminal cursor extension (dayAfter)** — judgment call, documented in
   surprise 3(b); without it the final day re-drains as duplicates on
   every periodic run forever.
4. **UTC math via luxon/ICU instead of a hand-rolled ZoneInfo port** —
   consistency with `mapping.ts` and the existing dependency; formats are
   normalized to match translate.py byte-for-byte. Known divergence
   (documented, irrelevant for Asia/Singapore which has no DST): a
   spring-forward GAP wall time resolves to the post-transition offset
   where Python `ZoneInfo` fold=0 uses the pre-transition offset;
   ambiguous fall-back times resolve to the first occurrence, matching
   fold=0.
5. **`metadata.source` parameterized by `appId`** (equals `"tada"` for
   this app) rather than hardcoded — keeps the feeder honest if the app_id
   ever differs, and satisfies the phase-1 server rule
   `metadata.source === app_id`.
6. **Client fact collision guard covers metadata namespaces only**
   (decision 15's scope); a fact payload with unknown TOP-LEVEL keys is
   passed through and rejected per-record by the server's closed-shape
   validation — the client does not duplicate that check.
7. **Fact payloads skip `stripAppLocal`** (closed shape, no `app_local`
   namespace exists on facts) — payload passes verbatim, decision-12
   fidelity.

## State

- Branch `feat/companion-fact-drain` pushed (`669e30f`, `616b710`); no
  merges to main, no pushes to main.
- Worktree registered in awt (`tada-51b`, heartbeat refreshed), clean
  `git status`.
- Untouched per fences: `~/ngjunsiang/tada` (primary), `tada.service`
  (:7427), `~/.local/share/tada`, CF/tunnel/config state. All tests ran
  against tmp-dir stores and a localhost mock server.
- Scope-consistency note (decision 9, phase-1): unchanged by this phase —
  the feeder produces importer-shaped payloads, so drained facts get the
  same triage-default scope outcome as importer facts.
- E2E ×2 (decision 19) remains phase 4.
