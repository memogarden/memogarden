# REPORT — tada companion minimal-reliable-sync P1+P2+P3 (built)

Worktree `/home/kureshii/.wt/tada/companion-facts`, branch
`fix/minimal-reliable-sync` (off main `3900104`), two commits:
- `95c4d45` fix(appkit): the replica walk gains per-page resilience, deletion reconciliation, and a freshness probe
- `692421a` fix(web): companion pulls propagate deletions and gate the walk behind a freshness probe

`git status --short` clean after commits. NOT done (per mandate): no
push/merge/deploy/restart; live companion install, tada.service, and the
terrarium tab untouched; every build/test ran in the WORKTREE only (the
live checkout was never built, installed into, or tested). awt claim kept
active — the worktree holds unpushed, review-pending work.

## Verification

`npm ci` in the worktree, then root `npm run build` exit 0 (all six
packages) and root `npm test` — every suite green:

| package | baseline 3900104 | now |
|---|---|---|
| web | 475 | **479** (35 files, +4 new) |
| appkit | 114 | **120** (+6 new) |
| core | 90 | 90 |
| adapters | 82 | 82 |
| electron | 104 | 104 |
| electron-shell-template | 46 | 46 |

## Seams changed (file:line, worktree-relative)

**appkit (shared home; billy adopts by upgrade):**
- `packages/appkit/src/session/replica.ts`
  - :62-77 constructor options `pageTimeoutMs`/`pageRetryAttempts`/`pageRetryBaseMs`/`factPersistPages`
  - :188-258 `_refresh` — fact walk rebuilt around chunk persistence; per-walk absent-row reconciliation
  - :268-287 `deleteAbsentReplicaRows` — the P1 reconciliation primitive
  - :298-335 `probe()` + `probeQuery` — P3 one-row freshness probes
  - :343-367 `queryPages` — optional `onPage` callback + resilient page transport
  - :372-405 `postQueryPage` — per-page `AbortSignal.timeout` + bounded transient retries
  - :516-521 `isTransientPageFailure` — status 0 / 429 / ≥5xx only
- `packages/appkit/src/http.ts` :163-176 `postEnvelope` optional `{signal}` rides the fetch
- `packages/appkit/src/session/types.ts` :65-78 summary gains `deletedEntities`/`deletedFacts`; :80-91 `ReplicaProbeState`/`ReplicaProbe`; :128-134 adapter gains `deleteReplicaRecords`
- `packages/appkit/src/session/storage-memory.ts` :35 batch delete
- `packages/appkit/src/session/index.ts` :55-56 probe type exports

**tada web:**
- `packages/web/src/lib/session-lane.ts` :433-448 `SessionPullOutcome.probeSkipped` + `PROBE_META_KEY` + `probeStampEquals`; :465-531 `sessionPull` — probe gate, deleted-set mapping, completed-walk stamping
- `packages/web/src/lib/session-idb.ts` :147-158 `deleteReplicaRecords` (one IDB transaction per walk)
- `packages/web/src/lib/companion.ts` :136-163 `COMPANION_PULL_INTERVAL_MS = 60_000` + interval in `wireCompanionTriggers`, cleared by the returned cleanup

## P1 — absent-set algorithm as implemented

Runs inside appkit `_refresh`, after each walk's put, so deletion is
COMPLETE before any `replica.all()` projection:

1. The walk's answer uuid set is collected from the raw `/mg` rows
   (entities per walked type; facts across the whole journal via `onPage`).
2. `deleteAbsentReplicaRows(kind, type, walkedUuids, summary)`: scan
   `listReplicaRecords()`, candidates = rows where `kind` matches AND the
   uuid has the kind's global prefix (`core_`/`soil_`) AND (entities) the
   row type is the walked type AND the uuid is NOT in the walked set.
   Client-minted optimistic pending rows fail the prefix test and are
   structurally never candidates (offline creates survive, unchanged v1
   guarantee).
3. One batch `deleteReplicaRecords(uuids)` per walk (a first post-fix walk
   can retire thousands of leaked rows in a single IndexedDB transaction).
4. The deleted records ride home in `summary.deletedEntities` /
   `summary.deletedFacts`.
5. tada `sessionPull` maps `deletedEntities` → `deletedItems`/`deletedSeries`
   by `row.data.source_id` (Recurrence → deletedSeries, else deletedItems)
   and passes them into `applySyncPull` (which honors both arrays). Under
   `full:true` the replace would drop them anyway — the explicit arrays are
   the contract + belt-and-braces.
6. Deletion only ever runs on a COMPLETED walk (it sits after `queryPages`
   resolves); a killed walk deletes nothing and stamps nothing.

## P2 — chunk/persistence parameters

- Per-page `AbortSignal.timeout(15_000)` (matches the viewer lane's
  `mg.ts` MG_TIMEOUT_MS), fresh signal per attempt.
- Retries: default 3 retries (4 attempts), exponential backoff
  `pageRetryBaseMs * 2^(n-1)` → 1s/2s/4s. Transient classes only:
  transport death (status 0 — timeout aborts land here via fetchJson),
  429, ≥500. NEVER: 4xx validation, 200 `ok:false` envelopes, 401.
- Chunk persistence: fact walk only (entity walks are 1-2 pages at
  personal scale; per-type end-put covers them). `factPersistPages = 10`
  (≈1000 facts per IndexedDB transaction) — rows map into a buffer via
  `onPage`, flushed after every 10th page, remainder flushed at walk end.
  `summary.facts` counts at flush time. A kill at page k loses at most the
  last incomplete chunk; only a COMPLETED walk sets the last-refresh stamp
  and notifies.
- Probe queries: same timeout, ZERO retries (deliberate — the probe is the
  cheap liveness check whose next tick self-heals; the walk retries because
  a discarded 4-minute walk is the failure P2 exists to prevent).

## P3 — probe design

- `CoreReplicaClient.probe()`: one `count:1, start_index:0` query per
  entity type + one for the fact query (with the same `factFilters`),
  returning `{total, newestUuid}` per query (readly offline.ts:287-297
  shape). Deterministic key order (entityTypes order, facts last) so a
  `JSON.stringify` equality is a stable stamp compare.
- tada `sessionPull`: probe FIRST; stamp lives in the session IDB meta
  (`'last-walk-probe'`). Stamp match → return `{probeSkipped: true}` — no
  refresh, no apply, no `invalidateReadQueries`, no UI churn. Mismatch →
  walk → apply → THEN stamp (a failed apply or killed walk leaves the old
  stamp so the next trigger walks again; readly's completed-walk rule).
  Probe failure throws → `flushSessionLane`'s existing catch keeps the
  flushed posture; idle ticks simply retry next interval.
- `wireCompanionTriggers`: `setInterval` 60s → `pullCompanion()`
  (single-flight, offline-aware, lane-routed — an unchanged lane tick costs
  exactly 3 one-row queries; the viewer fallback pull stays a 2-page walk).
  Cleanup clears the interval.
- Known, documented gap (inherited from the readly pattern the spec
  mandated): a pure in-place entity amend moves neither `total` nor
  `newestUuid` — invisible to the probe until the next probe-moving change
  (whose walk converges it from Core truth before any apply projects it).
  P4's sync-cursor is the real fix; everything the lane authors itself
  moves the probe (creates/fact completions), and post-flush convergence of
  the UI is local-first regardless.

## Regression tests (per invariant, real-seam shapes)

- **Deletion propagation** — `packages/web/test/session-pull-deletion.test.ts`
  ("a completed post-forget walk retires the zz series…"): mock /mg carrying
  importer-shaped facts + a zz Recurrence through probe → REAL walker →
  `sessionPull` → `applySyncPull` → `queryLocal('list', {day})`. Walk 1
  renders the zz occurrence + done entry; walk 2 (post-forget answer) must
  drop the projected occurrence from `day.occurrences`, the entry from
  `day.done`, the series/items from the UI store via real
  `deletedItems`/`deletedSeries`, and the `core_zz`/`soil_zz` rows from the
  appkit replica — while the survivor rows persist (no over-deletion).
- **Durable progress** — `packages/appkit/test/replica-resilience.test.ts`
  ("a fact walk killed mid-journal…"): pageSize 2, `factPersistPages: 1`,
  transport killed at the 3rd fact page → pages 1-2's rows ARE in storage,
  no last-refresh stamp; the next completed walk (answer omits a persisted
  row) converges the replica AND retires the absent row
  (`summary.deletedFacts` pins it).
- **Cheap freshness** — web file, two tests: unchanged Core → second
  `sessionPull` is exactly 3 one-row probes (`probeSkipped: true`, memory
  untouched); a changed Core walks again. Plus: a killed walk (walk pages
  killed on every attempt — proving the composed lane rides the full retry
  budget, 3 probes + 4 walk-page attempts) rejects WITHOUT stamping, and
  the next pull walks again.
- **Viewer path untouched** — no viewer-path code changed; all pre-existing
  web suites green (475 → 479 with only additive tests; the one touched
  existing test is the write-lane mock-answer queue fix below).

## Deviations (reported, not adopted)

1. `probe()` lives on the appkit `CoreReplicaClient` (the spec marked P3
   "[tada; appkit-able]") — the caller-side gating, stamping, and timer are
   exactly where the spec put them (tada `sessionPull` / `companion.ts`).
2. `SessionStorageAdapter` gained a REQUIRED `deleteReplicaRecords` (all
   three in-repo implementers updated). Additive interface change beyond
   the spec letter; per-row `deleteReplicaRecord` loops would stall the
   first post-fix walk on thousands of leaked rows.
3. `postEnvelope` gained an optional trailing `{signal}` (additive; all
   existing callers unchanged).
4. `SessionPullOutcome` gained `probeSkipped` so callers/tests can observe
   the skip.
5. Probe = no-retry (walk = 3 retries). Spec set the walk retry policy but
   not the probe's; the asymmetric choice is argued in code comments.
6. Existing test `packages/web/test/write-lane.test.ts` ("a successful
   flush converges the replica from Core") needed its queued mock answers
   re-queued 4× — a sessionPull now consumes 3 probe answers before the
   walk pages, and that wire serves answers FIFO. Semantics unchanged.
7. The timer test fakes ONLY `setInterval`/`clearInterval`
   (`vi.useFakeTimers({toFake: […])`): fake-indexeddb schedules IDB
   transactions on `setImmediate`, which full fake timers freeze (found
   live — `pullCompanion` hung under full fake timers).
8. **Generation-corruption incident (per the binding discipline, reported
   in full):** one anchored Edit to `replica.ts` wrote an INVERTED
   `refMapOf` guard (`typeof value === 'object'` instead of `!==`) — the
   file on disk differed from the edited text the tool acknowledged. A
   pre-existing appkit test caught it (`client_ref` vanished repo-wide);
   root-caused via byte inspection, fixed with a sed byte-replace, and the
   FULL git diff of every modified file was then reviewed hunk-by-hunk
   before committing. All other hunks verified clean.

## Suite counts (detail)

core 90/90 · adapters 82/82 · appkit 120/120 (6 new) ·
electron-shell-template 46/46 · electron 104/104 · web 479/479 (4 new) ·
root build exit 0. New test files:
`packages/appkit/test/replica-resilience.test.ts` (6 tests),
`packages/web/test/session-pull-deletion.test.ts` (4 tests).

---

# ADDENDUM — scope extension: drain amend adopt-on-native-uid (the series-edit blocker)

Operator-reported live defect, fixed in a separate API work. Worktree
`/home/kureshii/.wt/memogarden-api/tada-adopt`, branch
`fix/drain-native-uid-adopt` (created from api main `ee11a34`, awt
registered), one commit:
- `f2f038f` fix(drain): entity amends adopt importer-era records by their native source uid

`git status --short` clean; NOT pushed/merged/deployed. Session crash
mid-task: resumed per protocol by re-reviewing the full uncommitted diff
before committing (both hunks verified intact, suite green before the
commit).

## Verification

Full api suite `./run_tests.sh --format=md --tb=no -q`:
**1422 passed** (baseline 1417 + 5 new), duration 187 s, exit 0.
`tests/test_drain_session.py`: 32/32 (27 baseline + 5 new).

## Root cause (as diagnosed)

The tada importer's entity upserts (translate_entities.py
task_upsert/recurrence_upsert) key on `{source: 'tada', source_id:
native_uid}` and write `metadata: {source, etag}`; the provider runtime's
`_upsert_entity` stores data+metadata FLAT into the single
`entity.data` column. So importer-era entities carry
`data.source_id` + `data.source` and NO `data.refs.<app_id>` — meaning
`find_by_ref('tada', native_uid)` misses and an amend addressed by the
native uid died at drain.py's "amend for unknown internal uuid (no prior
drained create)" reject. The client falls back to native-uid addressing
exactly when the appkit replica lacks the row (session-lane.ts:264-278:
byRef miss → byType source_id match miss → `clientRef = uid`), e.g. a
cold/partial replica after the phone's partial site-data clear.

## Seams changed (file:line, api worktree-relative)

- `api/handlers/drain.py`
  - :873-901 `_find_adoptable_entity` — the type-filtered source-id
    adopt lookup: `core.entity.find_by_data(rtype, {source_id: internal_uuid,
    source: app_id})` (memogarden-system system/core/entity.py:558 —
    natural-key equality over data, type in the SQL, `ValueError` on >1
    live match = the never-mint-on-ambiguity rule), mapping the fact
    lane's `find_fact_by_source` discipline (drain.py:449/:567).
  - :1062-1092 the resolution hook — when overlay AND `find_by_ref` both
    miss on an AMEND: adopt lookup; ambiguity → per-record rejected; hit
    → `existing = adopted["uuid"]` + recorded into `entity_overlay`
    (same-batch relation targets and re-amends resolve, mirroring the
    fact lane's "mints AND adopts are recorded").
  - The SHARED amend-apply then handles the rest unchanged
    (:1152-1182): get_by_id → protective type check → set-merge → the
    existing refs re-assertion (:1162-1165) `merged["refs"] =
    {..., app_id: internal_uuid}` — which IS the backfill — → drain
    block → `update_data` → mapped with the global uuid.
- `tests/test_drain_session.py` :792-983 `_seed_importer_entity` +
  `_source_id_count` helpers and `TestSessionLaneNativeUidAdopt` (5
  tests, real Flask + real DBs, house no-mocks rule).

## The refs backfill (why amend is the one correct place)

The ref-keyed amend has always re-asserted `data.refs.<app_id> =
internal_uuid` (drain.py:1162-1165 — the mapping must persist for
idempotent replay). The adopt routes the native-uid amend into that same
branch, so the first successful amend creates the
native-uid → global-uuid mapping the importer era never wrote; every
later amend resolves through `find_by_ref` like any drained record
(idempotent, no re-adopt). The global-uuid amend path still writes NO
refs (a global uuid is not an app-local key — its existing comment
stands).

## Semantics pinned by the 5 tests

1. **Adopt + stamp + merge**: a Recurrence amend by native uid maps to
   the pre-existing global uuid; payload set-merges (`title`/`rrule`
   win, importer keys survive), the session-lane drain block lands, and
   `data.refs` becomes exactly `{tada: native_uid}`.
2. **Idempotent second amend**: resolves via refs, mapped to the same
   entity, no duplicate mint (`_source_id_count == 1`), stamp stable.
3. **Ambiguity → rejected**: two live entities on one
   (type, source, source_id) key → per-record rejected with
   "ambiguous", neither entity touched.
4. **Type-filtered**: a Task's native uid amended as Recurrence →
   rejected (the lookup's type filter finds nothing — the
   find_fact_by_source item_type discipline), unstamped, unapplied.
5. **No-candidate unchanged**: unknown uid AND a foreign-source entity
   (`data.source = 'other-app'`) both reject with the byte-identical
   "no prior drained create" reason (the natural key includes
   `data.source = app_id` — another app's record is not adoptable
   through tada's drain).

Deliberate non-changes: CREATE with an unknown native uid still mints
(unchanged contract — the appkit lane sends native-uid amends, never
native-uid creates for importer-era records); the global-uuid amend path
and the fact lane untouched.

## Recommendation: tada hydration global-uid mapping — NOT needed

Asked to decide: should the tada hydration also map series to global
uuids client-side? **No — the server-side fallback is sufficient**, on
code evidence:

- The client ALREADY sends global-uuid amends for hydrated series.
  `session-lane.ts` `pushEntityEffect` (:264-278) resolves
  `byRef → else byType(type).find(r => r.data['source_id'] === uid) →
  targetGlobalUuid` — that second rung is type-symmetric and fires for
  Recurrence exactly as for Task whenever the appkit replica holds the
  row. Task-vs-series asymmetry in the wild was replica state, not code.
- The native-uid fallback fires only when the replica lacks the row —
  and in that state the client knows NO global uuid; no hydration-time
  mapping can exist. Only the server can resolve (and now does).
- The fix self-heals: the adopt-amend stamps `data.refs.tada` server-side,
  the next replica refresh projects the mapping, and the client's
  `getByClientRef` rung takes over permanently (also upgrading same-batch
  relation resolution through the overlay).
- A client-side virtual mapping (client_ref := data.source_id for
  refs-less rows) would duplicate rung 2 and only mask replica/UI desyncs.

No tada-worktree change was made for this extension; its two unpushed
commits (`95c4d45`, `692421a`) stand as reported above. awt claims active
on both worktrees (tada companion-facts, api tada-adopt).
