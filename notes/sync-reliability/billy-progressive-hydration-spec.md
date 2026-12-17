# SPEC — billy progressive hydration (port of the tada A+B pattern)

Authored 2026-12-17 (spec-writer subagent, all file:line citations
verified on billy `master` `5fb16d6` clean, memogarden-api/system at
their checked-out heads, tada `main` `20cb496`). Executor: a FRESH
implementation session. Work happens in the awt-registered worktree
`/home/kureshii/.wt/billy-hydration`, branch `feat/progressive-hydration`
(created + registered 2026-12-17; `awt list --repo
/home/kureshii/ngjunsiang/billy` shows the active claim). This spec +
the committed artifacts it cite are sufficient to execute (H1
spec-stands-alone). Binding rulings R1–R14 were issued by the parent on
2026-12-17 and are fixed; where this spec makes a choice they left
open, it is marked `provisional(2026-12-17):` and must be recorded as a
decision-of-record in the executor's report.

One sentence of shape: billy's post-flip replica hydration
(`runPullCoreReplica` → `fetchCoreReplica` → `walkType` → one
`replaceAll`) becomes a probe-gated, chunked, progressively-applied
walk (tada slices A+B shape, adapted in place), so a mobile reload or
backgrounding can never reset hydration progress and an
already-hydrated foreground no longer re-downloads ~19MB.

The case study and diagnosis of record is the 12-17 phone hang:
`~/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/memogarden-billy-budget-app.md`
(12-17 bullet), distilled in
`notes/sync-reliability/progressive-hydration-pattern.md` §1. The
current code WORKS when uninterrupted (a clean walk completed 07:06:50
in the prod logs) — this slice is structural, not a crash fix.

---

## READ FIRST

In this order; all paths absolute.

1. `/home/kureshii/memogarden/notes/sync-reliability/tada-hydration-reference-mining.md`
   — the mined tada A+B implementation: §1 walk loop pseudocode, §2
   chunking + newest-first, §3 IDB commit + watermark strategy, §4
   trigger/probe policy, §5 chip UX, §6 error handling, §9 gotchas.
   Adapt in place (R2) — tada modules are reference, never imports.
2. `/home/kureshii/memogarden/notes/sync-reliability/progressive-hydration-pattern.md`
   — the distilled pattern (P-a…P-g) this spec implements; its §3
   checklist is the review lens for each phase.
3. `/home/kureshii/memogarden/notes/sync-reliability/tada-p4-delta-spec.md`
   — the staged delta lane. OUT of scope (R11); read only §Design's
   shape so the walk seams you build here don't preclude it.
4. Billy code (the port target — read before writing anything):
   `packages/web/src/lib/write-lane-webapp.ts` (1033 ln),
   `packages/web/src/lib/offline-store.ts` (2005 ln),
   `packages/web/src/lib/offline-db.ts` (349 ln),
   `packages/web/src/App.tsx` (756 ln),
   `packages/web/src/components/Topbar.tsx`,
   `packages/web/src/components/MonthlyView.tsx` (`:478` the
   "Loading ledger…" gate), `packages/web/src/lib/replica-scheduler.ts`.
5. Tests: `packages/web/src/__tests__/write-lane.test.ts` (the
   `installRouter` fetch-mock pattern, `:241–266`), `offline.test.tsx`,
   `offline-store-fixes.test.tsx` (`MockBillyBackend`, `mockServer.ts:35`
   — note: it mocks the legacy `/cmd` backend ONLY, it has NO `/mg`
   handling, so /mg walk tests use the `installRouter` pattern),
   `replica-scheduler.test.ts`.
6. Memory file (background, read-only): the billy memory's 12-17
   bullet (log math, boot race, dead lanes).

---

## ENVIRONMENT (verified 2026-12-17)

- Billy checkout `/home/kureshii/ngjunsiang/billy`, `master` `5fb16d6`,
  clean. Worktree `/home/kureshii/.wt/billy-hydration` on
  `feat/progressive-hydration` (exists, registered). ALL builds/tests
  happen there (see Gotchas).
- Three vitest suites (root `package.json:15` runs core → adapters →
  web); web is `vitest run` (`packages/web/package.json:13`). Baseline
  counts: re-run at P0 and pin (memory says 248/248 at c664c0e-era;
  the P0 number is the binding before-number).
- Webapp build: `npm run build:webapp -w @billy/web`
  (`packages/web/package.json:10` — `tsc && vite build --mode webapp`)
  → `packages/web/dist-webapp/` with `precache-manifest.json`
  (`{revision, files}`, emitted by the `precacheManifest` plugin,
  `packages/web/vite.config.ts:72–109`) and a `// build: <sha256-12>`
  comment appended to sw.js each build (`vite.config.ts:67–70`).
- Packaging: `npm run package:app` (root `package.json:18`) →
  `scripts/package-app.mjs`; version drift between
  `packages/adapters/src/version.ts:1` (`VERSION = '0.1.0'`) and
  `memogarden.app.yaml:22` (`version: 0.1.0`) is REFUSED
  (`package-app.mjs:68–74`). `--out` selects the target dir (default
  `<repo>/build/apps`, `package-app.mjs:43`); the script refuses a
  root-anchored dist and a sw.js without the `/apps/billy/` BASE
  (`:55–62`, `:78–81`).
- Deployed prod surface: `~/.local/share/memogarden/apps/billy/`
  (`memogarden.app.yaml` + `dist-webapp/`), served at
  `mg.ngjunsiang.me/apps/billy/`. `billy.service` is DISABLED
  (post-cutover); the classic "never build in the primary checkout"
  ship-trap no longer has a live reader, but the fence STANDS (R13 —
  worktree-only builds; cheap insurance, and the primary checkout's
  `dist/` still feeds its own adapters tests).
- Update flow (deploy checklist input):
  `packages/web/src/lib/update.ts` — `checkServedBuild` polls
  `__APP_BASE__` no-store and compares hashed asset refs (`:47–59`),
  focus/visibility triggered (`:62–68`), plus SW `controllerchange`
  (`:69–77`); the banner is user-reload-only.

### The diagnosis, mapped to real symbols (all verified)

- All-or-nothing walk: `walkType`
  (`write-lane-webapp.ts:752–770`) buffers EVERY page of a type in
  memory; `fetchCoreReplica` (`:792–879`) awaits BOTH type walks
  (`:796` — Transaction first, then Recurrence, sequential) before any
  mapping; `runPullCoreReplica` (`offline-store.ts:1760–1835`) then
  does ONE `offlineDb.replaceAll` (`:1803` — clear + put ~19k rows in a
  single readwrite txn, `offline-db.ts:202–230`) and only then flips
  `dbHydrated` (`:1808`) and persists `hydrated: true` (`:1809`).
  Page transport has no timeout and no retry (`queryPage`,
  `write-lane-webapp.ts:728–750`); page size 100 (`QUERY_PAGE_SIZE`,
  `:711`), walk bound `MAX_QUERY_PAGES = 500` (`:712`).
- No progress persistence: nothing between reloads — no cursor, no
  partial marker; a killed walk leaves an empty/partial MEMORY replica
  and an unhydrated IDB.
- Boot race: `ensureReady` (`offline-store.ts:247–270`) calls
  `startWriteLaneProbing()` (`:252`) which fires the `/-/health` probe
  without awaiting it (`write-lane-webapp.ts:146–155`, `void
  refreshWriteLaneFlag()` at `:149`); the fresh-visit path then awaits
  `pullInventory()` (`:263`) whose lane decision reads
  `writeLaneActive()` (`offline-store.ts:1490`) BEFORE the probe
  settles → false → the legacy lane POSTs
  `${__BILLY_API_BASE__}cmd` = `/api/v1/billy/cmd` (`:1521`) → 404.
  The same unsettled-flag race exists for the flush lane decision
  (`offline-store.ts:1281`).
- Every-foreground re-walk: nothing records "already hydrated and
  unchanged" — every focus/visibility/online trigger
  (`App.tsx:223–232` → `syncNow`, `offline-store.ts:1844–1855`) that
  finds an empty outbox calls `pullInventory` (`:1853`) → full 192-page
  walk.
- Chip: the Topbar sync chip
  (`packages/web/src/components/Topbar.tsx:236–276`, testid
  `sync-status-chip` `:268`) knows nothing about walk progress; it has
  a 400ms hold for blip-suppression (`:34–37`, `:62–70`) and variant
  selection at `:247–263`.
- "Loading ledger…": `MonthlyView.tsx:478`
  (`{isLoading && !data && …}`) — shows while the ledger React Query
  query has no data; the query's queryFn goes through
  `localApi.txList` → `ensureReady()` (`offline-store.ts:275–277`).
  **Load-bearing subtlety**: on a fresh IDB, `ensureReady` AWAITS the
  whole `pullInventory()` (`:263`) — so no read resolves until the
  entire walk finishes. First-render semantics (R4) therefore require
  changing the fresh path of `ensureReady`, not just the walk (P1
  step 3).
- Dead lanes (verified, cosmetic, R11 non-goal but cite-ready):
  `/api/v1/billy/health` — `fetchHealth`
  (`packages/web/src/lib/api.ts:99–108`) feeds ONLY the ManagePanel
  via `healthQuery` (`App.tsx:269–274` → `:705`); `/api/v1/billy/events`
  — `EventSource(`${__BILLY_API_BASE__}events`)`
  (`packages/web/src/lib/events.ts:18`), 404 forever in the webapp
  build. Neither is touched by this slice.

---

## WORK

Seven phases. P0–P5 are code phases with per-phase test gates; P6 is
the consolidated test-matrix + report gate. Each phase ends with:
worktree commits, web suite green (`npm test -w @billy/web` at
minimum), and a report fragment. Do not start a later phase before the
earlier gate closes. R1: NO memogarden-api or memogarden-system changes
anywhere in this slice.

### P0 — Groundwork seams (behavior-preserving refactor)

Goal: make the walk injectable/testable WITHOUT changing behavior.
Suite must stay green and all existing tests must pass unchanged
except where a test's seams are deliberately widened.

1. **Transport seam** (`write-lane-webapp.ts`): lift `queryPage`
   (`:728–750`) into an injectable dependency of the walk. Minimal
   shape: export `fetchCoreReplica` with an optional options object
   `{ onEntityChunk?, queryPage?, signal? }` — production default is
   the real `queryPage`; tests pass a stub. Keep the existing export
   signature working (default args) so current callers and tests
   compile.
2. **Chunk plumbing**: introduce the chunk types in
   `write-lane-webapp.ts` (provisional naming, record what you chose):
   a chunk carries `{ type: 'Transaction' | 'Recurrence', txs:
   Transaction[], rules: Recurrence[], newAccounts: Account[],
   newCategories: Category[], pagesApplied: number, walkedRefs:
   Array<[billyUid, globalUuid]> }` and the walk's final summary
   carries `{ completed: boolean, pagesApplied, pagesTotal: number |
   null, skipped, chunkApplyErrors, withheldAny, walkedRefsTx,
   walkedRefsRule }`. In P0 the walk may still deliver ONE chunk at
   the end (identical behavior); the seams exist so P1 only changes
   loop mechanics.
3. **`ensureReady` fresh-path seam** (`offline-store.ts:247–270`):
   split "await the bootstrap pull" from "block all reads until
   hydrated". Introduce a module-level `firstChunkApplied` promise (or
   equivalent) the fresh path can await instead of the whole pull.
   In P0, wire it so behavior is IDENTICAL (it resolves when the
   pull resolves); P1 flips its resolution point to first chunk.
4. **`SyncState` extension** (`offline-store.ts:86–94`): add
   `hydrationProgress: { pagesApplied: number; pagesTotal: number |
   null } | null` (null = no walk active). Default null everywhere;
   no UI reads it yet. `resetOfflineStoreForTest` (`:1975–2005`)
   resets it.
5. **`offline-db.ts` additions** (all with the in-memory fallback
   parity the module maintains — `:131–140`, `:171–185`, `:208–217`):
   - `deleteAbsentUids(store: 'transactions' | 'recurrences',
     keepUids: Set<string>)` — read all keys (`getAllKeys()`),
     delete the absent in ONE readwrite txn (tada parity: batch
     delete is one txn, `session-idb.ts:150–157`).
   - No change to `replaceAll` (`:202–230`) — it stays for the
     legacy `/cmd` epoch-reset path (`offline-store.ts:1652`).
   Meta keys used later (define the constants in P0, write them in
   P1/P2): `hydrated` (existing), `hydration-in-progress` (new,
   boolean), `last-walk-probe` (new, JSON stamp).
6. **Test seams**: extend the `installRouter` pattern
   (`write-lane.test.ts:241–266`) into a shared helper that can serve
   paginated `/mg` query responses (page tables keyed by
   `start_index`) and record every fetch — this is the base for P6's
   chunked-walk and killed-walk tests. `MockBillyBackend`
   (`mockServer.ts:35`) is NOT extended (no /mg there — it's the
   legacy backend mock).

**P0 exit**: all three suites green, no behavior change (diff review:
only seams + types + dead-defaults), committed.

### P1 — Chunked walk + progressive IDB commit + first-render (R3, R4, R6, R7)

1. **Chunked walk** (`write-lane-webapp.ts`, rewriting the
   `walkType`/`fetchCoreReplica` internals):
   - Sequential newest-first paging, unchanged order: Transaction
     walk first, then Recurrence (parity with `:796`); one page in
     flight at a time; `count` stays exactly `QUERY_PAGE_SIZE = 100`
     (`:711` — api 400s above 100, `api/schemas/semantic.py:150`).
   - **Transaction chunk = 10 pages** (~1000 rows ≈ 1MB per IDB txn),
     plus the remainder as a final chunk if the walk ends mid-chunk.
     **Recurrence chunk = the WHOLE type-walk as ONE chunk** (its
     expected 1–3 pages; R3 calls it "its single page" — treat
     multi-page Recurrence as one chunk, recorded interpretation).
     Non-billy rows (no `data.refs.billy`) are filtered per page and
     counted into `skipped` exactly as `walkType` does today
     (`:762–768`).
   - Per chunk: map Core rows → billy rows with the existing
     closures (`coreTxRowToTx` / `coreRecurrenceRowToRule`,
     `:901–950` / `:970–1013`, resolveAccount/resolveCategory extended
     incrementally as today), teach the drain map per mapped row
     (`recordMapping`, `:857–876` behavior preserved), then hand the
     chunk to `offline-store` which puts it to IDB (`offlineDb.putRecords`,
     `offline-db.ts:165–199` — batch upsert, one txn) and ONLY THEN
     emits it onward (durable-at-emission; tada `replica.ts:219–226`,
     `:243–250`).
   - **Withholding (R7)**: before a chunk's put, load pending outbox
     uids (the legacy lane's per-page pattern,
     `offline-store.ts:1582–1590`); rows whose uid (billy uid) is
     targeted by a pending entry are NOT put and NOT mapped into the
     chunk — the optimistic row stays; set `withheldAny = true`.
     The withhold set ALSO includes uids present in `failedOps` meta
     (permanently-failed ops are locally-owned rows Core may not
     reflect; deleting or clobbering them would visibly lose user
     data) — `provisional(2026-12-17):` conservative extension of
     R7's "pending outbox ops"; record it.
   - **A throwing consumer must not kill the walk (R3)**: the chunk
     callback (memory apply + notify) runs inside try/catch in the
     walker; errors counted into `summary.chunkApplyErrors`, walk
     continues (tada `replica.ts:281–297`).
2. **Transport hardening (R8)** in `queryPage`: `AbortSignal.timeout(15_000)`
   on the fetch; bounded retries — 3 attempts, exponential 1s/2s/4s —
   TRANSIENT only: fetch rejection (TypeError — network death /
   timeout; `AbortSignal.timeout` surfaces as a rejection, treat the
   same) or HTTP 429 or ≥500. NEVER retry 4xx, `ok:false`, or 401
   (401 keeps the existing TypeError auth-death shape,
   `:738–740`). After the retry budget, rethrow the last error (the
   caller's existing catch in `runPullCoreReplica` classifies it,
   `offline-store.ts:1820–1834`). Probe queries (P2) are zero-retry.
3. **First-render semantics (R4)** — the `ensureReady` fresh path
   (`offline-store.ts:263`) changes from `await pullInventory()` to:
   kick the pull (single-flight `pullInventory()`), then await ONLY
   the first-chunk-applied signal (P0 seam); once the FIRST chunk's
   IDB put + memory apply resolve: flip `dbHydrated = true`, persist
   `offlineDb.setMetaBatch({ hydrated: true, 'hydration-in-progress':
   true })`, `setSyncState({ hydrated: true, … })`,
   `notifyReplicaChanged()`. From that moment reads render the
   partial replica ("Loading ledger…" at `MonthlyView.tsx:478`
   disappears because `data` exists) while the walk continues in the
   background. An EXISTING hydrated replica renders immediately as
   today (`:257–260` — unchanged).
   - The `syncing` status posture: today `runPullCoreReplica` sets
     `status: 'syncing'` only when `!dbHydrated` (`:1767–1769`). Keep
     that, but progress visibility rides `hydrationProgress` (P4),
     NOT the status chip — after chunk 1 status returns to idle
     while the walk continues.
   - Mid-walk death: durable chunk rows + applied memory persist; NO
     deletions, NO probe stamp; `hydration-in-progress` stays true;
     the next trigger re-walks over the durable rows (idempotent
     put-by-uid; tada: no resume cursor by design, mining §3).
4. **Deletion reconciliation (R6)** — at the END of a walk that
   COMPLETED (both type walks finished, transport never threw):
   compute, per type, the walked billy-uid set (EVERY Core row that
   carried `data.refs.billy`, whether or not it mapped cleanly —
   minus withheld uids, which are never deleted); call
   `offlineDb.deleteAbsentUids(store, keepUids)` (P0 API); remove the
   same uids from the in-memory maps; count into
   `summary.deletedTx/deletedRule` for the report. Any walk that
   died, was superseded, or had `withheldAny` ⇒ NO deletions. (The
   current code has NO reconciliation at all — full replace was the
   deletion. This replaces that semantics; killed walks previously
   also deleted nothing, so the invariant is preserved.)
5. **End-of-walk bookkeeping**: completed walk with no withholding →
   `offlineDb.setMetaBatch({ lastSyncedAt, hydrated: true })` +
   clear `hydration-in-progress` (`:1809` shape, extended). Walk
   with `withheldAny` ⇒ do NOT write the probe stamp (P2's key) —
   the pull is partial and the next trigger must re-pull (the legacy
   lane's `skippedAny` → cursor-held-back semantics,
   `offline-store.ts:1704`, adapted to stamp-withholding; cite
   `:1510–1513`, `:1593–1598` as the semantic template). Failed walk
   ⇒ keep the existing catch behavior (`:1820–1834`) minus the
   `if (!dbHydrated) throw` rethrow for the chunked path — after
   chunk 1 the replica is hydrated, so the error degrades to status
   offline/error exactly like an already-hydrated pull.
6. **Single-flight**: the existing `pullPromise` mutex
   (`:1461–1475`) stays the only walk entrypoint; a mid-walk second
   trigger re-enters the same promise (tada joiner semantics are NOT
   needed — billy has one pull lane).

**P1 exit**: web suite green including new tests: chunked walk
(mock router; assert per-chunk IDB puts AND their order — see P6
matrix), killed-walk invariant (kill on EVERY retry attempt — pin the
tada lesson, mining §8), outbox-withholding, first-chunk-render
(fresh IDB + kill after chunk 1 ⇒ reload renders partial replica).
Committed.

### P2 — Probe-before-walk + stamp (R5)

1. **Probe** (`write-lane-webapp.ts`): one one-row query per type —
   `POST /mg {op:'query', type, count: 1, start_index: 0}` —
   producing `{ total, newestUuid: results[0]?.uuid ?? null }` per
   type. Zero retries (tada `replica.ts:354–358,363`); timeout 15s
   like a page; any probe failure ⇒ fall through to the full walk
   (conservative — a failed probe must never skip).
   - Known caveat to document in code: the probe totals count ALL
     Core entities of the type, not just billy's (`data_filters`
     equality cannot express IS NOT NULL —
     `system/core/entity.py:393–407`), so another writer of
     Transaction entities would cause an extra (safe) walk. Fine at
     today's writer set.
2. **Stamp**: IDB meta key `last-walk-probe`, JSON
   `{"transaction":{"total":N,"newestUuid":…},"recurrence":{…}}` —
   build BOTH sides through one deterministic serializer (fixed key
   order; compare by `JSON.stringify` equality — tada
   `session-lane.ts:442–448`; shape-sensitivity is a documented tada
   gotcha, mining §9.4).
3. **Gate**: `runPullCoreReplica` begins: outbox/pending gate as
   today (`:1762–1765`) → probe → stamp match ⇒ return immediately
   `{ probeSkipped: true }`: no page fetches, no chip, no
   `notifyReplicaChanged`, no meta writes, `hydrationProgress`
   untouched. Mismatch or no stamp ⇒ walk; the stamp is written ONLY
   after a COMPLETED walk+apply AND `!withheldAny` (P1 step 5).
   Fresh IDB has no stamp ⇒ walks.
4. This is the rule that kills the every-foreground ~19MB re-walk —
   call it out in the report with the before/after POST /mg counts
   from the mock tests.

**P2 exit**: suite green incl. probe-skip test (stamp match ⇒ ZERO
page fetches, asserted on the fetch mock), probe-mismatch-walks,
probe-error-walks, stamp-written-only-on-completed-walk (kill mid-walk
⇒ old stamp preserved). Committed.

### P3 — Boot-race fix (R9)

1. Add `ensureWriteLaneSettled()` to `write-lane-webapp.ts`: if
   `getWriteLaneState().ready` is false, await ONE
   `refreshWriteLaneFlag()` (`:126–136` — already idempotent,
   settle-marking, and safe to race); memoize the in-flight promise so
   concurrent callers share one round-trip. (`startWriteLaneProbing`
   `:146–155` stays — it installs the visibility listener; its
   internal `void refreshWriteLaneFlag()` becomes redundant with the
   awaited one but harmless.)
2. Call it BEFORE every lane decision that reads `writeLaneActive()`:
   `runPullInventory` (`offline-store.ts:1490`) and the flush lane
   decision (`:1281`). `ensureReady` (`:247–270`) needs no change —
   both its paths funnel into the guarded decisions. Net effect: a
   fresh load's first lane decision waits one `/-/health` round-trip
   and never fires the doomed legacy `POST /api/v1/billy/cmd`.
3. Keep the failure posture: an unreachable `/-/health` settles ready
   with the previous verdict (default false = proxied lane,
   `:131–134`) — a dead platform never wedges the boot.

**P3 exit**: regression test green — unsettled flag ⇒ ZERO
legacy-lane POSTs (router records no `/api/v1/billy/cmd` call through
a fresh-load boot + pull), plus settled-flip ⇒ walk lane, probe-fail ⇒
proxied-lane behavior. Committed.

### P4 — Walk-progress chip (R10)

1. **Store**: during a walk, set `hydrationProgress` per chunk
   emission (`{ pagesApplied, pagesTotal }`; `pagesTotal` =
   ceil(probeTotalTx / 100) + ceil(probeTotalRule / 100) when the
   probe succeeded, else null — chip omits the denominator when
   null, tada parity `SyncStatusChip.tsx:22–32` counts-omitted
   behavior). Clear it in a `finally` around the walk (self-clearing,
   tada `session-lane.ts:620–626`).
2. **Chip**: adapt the Topbar sync chip block
   (`Topbar.tsx:236–276`): when `syncState.hydrationProgress` is set
   it OUTRANKS every other chip state (offline/error/auth/syncing —
   tada `SyncStatusChip.tsx:22–32` ordering parity), renders
   `hydrating {pagesApplied}/{pagesTotal} pages` (or `hydrating…`
   when total unknown) with `role="status"`, NO dismissal, NOT
   click-to-retry while active. It does NOT ride the 400ms
   syncing-hold (`:34–37` — a walk is long by construction; show it
   from the first chunk). Existing states keep their exact behavior
   when no walk is active (the 12-04 stability ruling: no layout
   churn — the chip slot is the same absolutely-positioned float;
   keep DOM stable).
3. **Triggers unchanged (R10)**: `App.tsx:223–232` wiring, `syncNow`
   (`:1844–1855`), `handleOnlineEvent` (`:1961–1967`) — untouched.

**P4 exit**: web suite green incl. chip tests (walk active ⇒
hydrating chip outranks error state; walk ends ⇒ chip gone, prior
state restored; total unknown ⇒ no denominator). Committed.

### P5 — Version bump + packaging dry run (R12, R14)

1. Version 0.1.0 → 0.1.1 in BOTH
   `packages/adapters/src/version.ts:1` and `memogarden.app.yaml:22`
   (the drift check that forces the pair:
   `scripts/package-app.mjs:68–74`).
2. In the worktree: `npm run build` (full — adapters/web tests import
   core from dist) then `npm run build:webapp -w @billy/web`, then
   the dry run: `npm run package:app -- --out /tmp/billy-hydration-pkg`
   (NOTE the `--` — bare `--out` may be consumed by npm itself, not
   forwarded to the script; parent's R14 shorthand corrected here).
   Expect the script's summary line: slug billy, version 0.1.1,
   entry.webapp dist-webapp/, file count + KiB. The scratch out dir
   is disposable; NOTHING is installed by the executor.

**P5 exit**: packaging dry run succeeds; stop there (R14). Deploy is
the parent's step (checklist below).

### P6 — Test matrix + report gate (R13)

Per-phase tests land with their phases (P1–P4 exits above); P6 is the
consolidation gate. ALL of:

1. All three vitest suites green: `npm test` at the worktree root
   (core → adapters → web, root `package.json:15`). Record
   before/after counts (P0 baseline vs final).
2. Required new tests (names provisional):
   - **chunked walk**: mock `/mg` router serving ≥3 pages;
     assert each chunk's IDB put happens BEFORE the next chunk's
     fetch (order), per-chunk put contents, and the 10-page
     Transaction chunking + whole-Recurrence chunk.
   - **killed-walk invariant**: kill the walk mid-flight on EVERY
     retry attempt (attempt 1, 2, 3 — the tada subagent defect where
     attempt 2 rode over the kill is the pinned lesson, mining
     §8/§9) — assert durable partial rows, zero deletions, no stamp,
     `hydration-in-progress` still true.
   - **probe-skip**: stamp match ⇒ zero page fetches.
   - **boot-race regression (R9)**: unsettled flag ⇒ zero
     legacy-lane POSTs.
   - **outbox-withholding**: pending entry targets a walked row ⇒
     row withheld, optimistic row intact, `withheldAny` ⇒ no stamp.
   - **first-chunk-render**: fresh IDB + kill after chunk 1 ⇒
     `hydrated: true` persisted, reload renders the partial replica
     (read path resolves without a second walk).
3. `npm run build` green (P5), packaging dry run green (P5).
4. Report per REPORT FORMAT below; stop at green (R14 — deploy is
   the parent's).

---

## DEPLOY CHECKLIST (the PARENT's step — executor does NOT deploy)

1. Worktree state: suites green, `feat/progressive-hydration` merged
   to `master` (FF with head re-check per the standing merge rules),
   pushed; primary checkout updated to the new master.
2. Build IN THE WORKTREE (or the updated primary checkout — but the
   worktree is the habit): `npm run build` + `npm run build:webapp -w
   @billy/web`, then `npm run package:app -- --out
   /tmp/billy-hydration-pkg`.
3. Stage + atomic copy: verify the package
   (`memogarden.app.yaml` version 0.1.1, `dist-webapp/index.html`
   referencing the new hashed bundle) → atomically swap into the apps
   root, moving the prev OUTSIDE the apps root (as executed 12-17: a
   `billy.prev-0.1.0` dir INSIDE the root would be registry-loaded as
   an app whose slug≠dirname — `mv
   ~/.local/share/memogarden/apps/billy
   ~/.local/share/memogarden/apps-retired/billy.prev-0.1.0 && cp -r
   /tmp/billy-hydration-pkg/billy
   ~/.local/share/memogarden/apps/billy`)
   (the platform rescans apps_dir on the ROOT's mtime — install/
   uninstall moves it, per-file edits don't (`api/apps.py:254–268`);
   no service restart needed — verified live 12-17).
4. Verify (phone or desktop browser against
   `https://mg.ngjunsiang.me/apps/billy/`):
   - `index.html` references the NEW hashed bundle (diff the
     `/apps/billy/assets/index-*.js` name against
     `billy.prev-0.1.0/dist-webapp/index.html`).
   - `precache-manifest.json` revision changed (it is
     `{revision: Date.now(), files}` per build,
     `vite.config.ts:106–109`) and lists the new assets.
   - SW update flow: an already-open tab gets the update banner on
     next focus/visibility (`update.ts:47–68`) or via
     `controllerchange` (`:69–77`); operator taps Reload.
   - Fresh boot on the phone: ledger renders after chunk 1 (no
     indefinite "Loading ledger…"); walk completes in the
     background; a second focus trigger produces NO `/mg` page
     fetches (probe skip — check the network tab or access log).
   - Prod access-log spot check: `grep 'POST /mg' access.log | grep
     'apps/billy/'` — expect the walk (≈193 requests) once, then
     ~2/trigger (probes) on subsequent focuses.
5. Keep `billy.prev-0.1.0` until the operator confirms; then delete.

## OUT OF SCOPE (R11 — explicit non-goals)

- P4 delta lane (staged: `notes/sync-reliability/tada-p4-delta-spec.md`).
- SSE/events lane (`/api/v1/billy/events` stays dead).
- Parallel paging.
- Interval trigger + saveData/2g/battery gating.
- Any memogarden-api or memogarden-system change (R1).
- Removing the `/api/v1/billy/health` + `/api/v1/billy/events` dead
  lanes (cosmetic; `healthQuery` only feeds ManagePanel —
  `App.tsx:269–274` → `:705`, `api.ts:99–108`; `events.ts:18`).
- SW background-sync registration.
- Cross-repo shared-appkit extraction (pattern note §6 future).

## FRESH-WORKTREE GOTCHAS (billy-specific, from the memory file)

- `npm ci --no-audit --no-fund` — npm 12's audit phase dies SILENTLY
  (exit 1, no error line) on fresh worktrees on this box.
- `npm run build` BEFORE running adapters/web tests — they import
  core from `dist/`; a missing build fails with
  `(0, deriveRecurrenceFromTx) is not a function`-style errors.
- NEVER build in the primary checkout `/home/kureshii/ngjunsiang/billy`
  (R13 fence; historically the live unit served `dist/` per-request —
  billy.service is disabled since the 12-16 cutover, the fence stays).
- After merging to master, the PRIMARY checkout's `dist/` must be
  rebuilt or its own adapters tests fail (tests import from dist).
- Shell discipline rules (sysinfo AGENTS.md) apply — kills by pid,
  recursive deletes with absolute literal paths, never end a compound
  command inside a directory a later step deletes.

## REPORT FORMAT

1. Phase status P0…P6 (done/blocked + one-line evidence each).
2. Commits: branch/sha/pushed, merge head.
3. Test counts before/after (per suite).
4. Decisions-of-record: every `provisional(2026-12-17)` marker
   resolved (chunk type shape; failedOps extension of the withhold
   set; Recurrence multi-page-as-one-chunk interpretation; any seam
   naming deviations).
5. The walk economics: mock-test evidence for probe-skip (0 page
   fetches) and walk request count vs the old 193.
6. Fence status: zero primary-checkout builds; R1 (no api/system
   changes) asserted.

---

## APPENDIX — facts verified (billy `master` `5fb16d6` unless noted)

Billy repo:
- `write-lane-webapp.ts`: `writeLaneActive` :109–111; `refreshWriteLaneFlag`
  :126–136; `startWriteLaneProbing` (void-fired probe) :146–155;
  `QUERY_PAGE_SIZE = 100` :711; `MAX_QUERY_PAGES = 500` :712;
  `queryPage` (no timeout/retry) :728–750; `walkType` (full buffer +
  refs.billy filter) :752–770; `fetchCoreReplica` (both walks before
  mapping; Transaction-then-Recurrence) :792–879, :796;
  `coreTxRowToTx` :901–950; `coreRecurrenceRowToRule` :970–1013;
  test hooks :1020–1033.
- `offline-store.ts`: `ensureReady` :247–270 (fresh path awaits whole
  pull :263); `dbHydrated` :173, meta load :217–220; `pullInventory`
  single-flight :1461–1475; lane decision :1490; legacy POST
  `${__BILLY_API_BASE__}cmd` :1521; `skippedAny` decl :1510–1513 +
  filterPending :1593–1598 + cursor held back :1704; completed-pull
  meta :1697–1726; `runPullCoreReplica` :1760–1835 (pending gate
  :1762–1765; preserve-overlay :1778–1801; ONE replaceAll :1803;
  dbHydrated flip :1808; meta :1809); `syncNow` :1844–1855; flush
  lane decision :1281; `resetOfflineStoreForTest` :1975–2005.
- `offline-db.ts`: DB 'billy-offline' v1 :11–12; `putRecords`
  :165–199; `replaceAll` (clear+put, one txn) :202–230;
  `setMetaBatch` :232–244; `getMeta`/`setMeta` :246–256; in-memory
  fallback :34–36, :131–140.
- `App.tsx`: triggers online/offline/focus/visibility :223–232;
  subscribeLiveEvents :215–222; `healthQuery` :269–274; ManagePanel
  consumption :699–712 (`health={healthQuery.data}` :705); replica
  invalidator :140–147; "Loading ledger…" gate lives in
  `components/MonthlyView.tsx:478`.
- `components/Topbar.tsx`: sync chip block :236–276 (testid
  `sync-status-chip` :268; variants :247–263; 400ms hold :34–37,
  :62–70).
- `lib/replica-scheduler.ts` :13–36; `lib/update.ts` :47–83;
  `lib/events.ts` :18; `lib/api.ts` cmd :66–97, fetchHealth :99–108;
  `lib/base.ts` WEBAPP_API_BASE :14.
- Packaging: `packages/adapters/src/version.ts:1` (`0.1.0`);
  `memogarden.app.yaml:22` (`0.1.0`); `scripts/package-app.mjs`
  drift check :68–74, --out :43, dist preconditions :48–62, sw BASE
  check :78–81; root `package.json` build/test/package:app :14–18;
  `packages/web/package.json` build:webapp :10; `vite.config.ts`
  precache plugin :72–109 (revision+files :106–109, build-hash
  comment :67–70).
- Tests: `__tests__/write-lane.test.ts` installRouter :241–266;
  `__tests__/mockServer.ts` `MockBillyBackend` :35 (NO /mg handling —
  verified by grep); `__tests__/setup.ts` reset :61–67 (jsdom, no
  IDB → memory fallback).
- Worktree `/home/kureshii/.wt/billy-hydration` on
  `feat/progressive-hydration` exists, awt claim active.

Platform (memogarden-api / memogarden-system):
- `system/core/entity.py`: `query_with_filters` :360; data-path
  filter binds path as param :406–407; `ORDER BY created_at DESC` :414;
  `LIMIT ? OFFSET ?` :415.
- `system/schemas/memogarden/sql/core.sql`: idx_entity_type :56,
  idx_entity_hash :57, idx_entity_previous_hash :58,
  idx_entity_updated :59; NO (type, created_at) index;
  `idx_entity_refs_billy` :71–75.
- `api/handlers/core.py`: `handle_query` :543; paging via
  `limit=request.count, offset=request.start_index` :585–589.
- `api/schemas/semantic.py`: `QueryRequest` :130–151; `start_index`
  ge=0 :149; `count` ge=1 le=100 :150.
- `api/handlers/soil.py`: `ORDER BY realized_at DESC` :500 (LIMIT
  :501).

Tada (reference, `main` `20cb496`):
- `packages/appkit/src/session/replica.ts`: in-place-amend probe
  blind spot in the probe docstring :331–334 (report of record cites
  :330–335; verified narrow), `probe` :336+.

---

*Spec ends. Executor: start at P0 in the registered worktree; when in
doubt, the parent rulings R1–R14 and the mining report outrank this
spec's mechanical details; report deviations instead of silently
adopting them. Stop at green suites + build + packaging dry run (R14)
— deploy belongs to the parent.*
