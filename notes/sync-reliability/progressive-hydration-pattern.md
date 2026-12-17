# Progressive hydration — the cross-app pattern (offline replicas on the platform webapps)

Recorded 2026-12-17. Operator directive: "port progressive hydration to
billy AND note this pattern to be applied to the other apps when
porting." Landed so far: **tada** (slices A+B+D, 2026-12-16, tada `main`
`20cb496`), **billy** (this slice, spec
`notes/sync-reliability/billy-progressive-hydration-spec.md`). The next
candidates when they grow server-backed offline replicas: readly,
artilab, missy.

Reference mining of record:
`notes/sync-reliability/tada-hydration-reference-mining.md` (tada file/line
refs below cite that report's verified lines). Billy refs were verified on
billy `master` `5fb16d6` (clean, 2026-12-17).

---

## 1. The problem pattern

A platform webapp with an offline replica (IndexedDB + outbox) hydrates
that replica from `/mg` queries post-flip. The naive shape — which billy
shipped and tada also had before slices A+B — is **all-or-nothing**:

1. Walk every page of every entity type into memory
   (`walkType` loops `/mg` pages until `total`,
   `billy packages/web/src/lib/write-lane-webapp.ts:752–770`; page size
   100 at `write-lane-webapp.ts:711`).
2. Only then replace the whole replica in ONE IndexedDB transaction
   (`offlineDb.replaceAll`,
   `billy packages/web/src/lib/offline-db.ts:202–230`, called from
   `runPullCoreReplica`, `billy packages/web/src/lib/offline-store.ts:1803`).
3. Persist no progress, no cursor — every reload or backgrounding
   restarts from zero.

**Case study — billy, 2026-12-17** (diagnosis of record:
`~/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/memogarden-billy-budget-app.md`,
12-17 bullet): the phone hung at "Loading ledger…" because hydration =
~192 pages × 100 rows (~19MB, all 19,129 Core Transactions) before a
single ~19k-put IDB transaction. Prod access-log evidence: ~1,735
`POST /mg` over two days in interrupted bursts; operator reloads at
06:57:48/06:58:02/06:59:00 each killed an in-flight walk and reset
progress to zero; a clean uninterrupted walk DID complete 07:06:50
(exactly 193 requests) — the code works when uninterrupted. Avg server
page time 0.24s: the server was never the problem. UI made it worse: no
progress indicator during hydration → it looks frozen → the operator
refreshes → progress resets. Plus a boot race: `ensureReady` fires
`startWriteLaneProbing()` without awaiting it
(`offline-store.ts:252`; the probe is `void`-fired inside
`write-lane-webapp.ts:146–155`) while `runPullInventory` reads
`writeLaneActive()` immediately (`offline-store.ts:1490`) → every fresh
load fired one doomed legacy `POST /api/v1/billy/cmd` → 404, observed at
exactly the reload timestamps.

The fix is structural, not a crash fix: make hydration progressive, skip
it when nothing changed, and never destroy progress on interruption.

## 2. The pattern distilled

Seven rules. Each cites the tada reference implementation and the billy
port target.

**P-a. Probe-before-walk skip.** Before walking, run ONE one-row query
per entity type — `{total, newestUuid}` — and compare against a stamp
stored in IDB meta. Match ⇒ no walk, no chip, no invalidation. Stamp is
written ONLY after a completed walk+apply, so a killed walk leaves the
old stamp and the next trigger re-walks (converges).
Tada: `replica.ts:337–352` (probe), `session-lane.ts:440` (`PROBE_META_KEY`),
`session-lane.ts:442–448` (JSON-equality compare, deterministic key
order), `session-lane.ts:478–481` (skip). Billy: `walkCoreReplica` probe
+ meta `'last-walk-probe'` (spec P2). This kills the every-foreground
re-walk — billy re-downloaded ~19MB on EVERY focus-triggered sync before
the fix.

**P-b. Sequential newest-first paging.** Ordering is 100% server-side
(`ORDER BY created_at DESC`, `system/core/entity.py:414` for entities;
`ORDER BY realized_at DESC`, `api/handlers/soil.py:500` for facts —
`QueryRequest` has no ordering param, `api/schemas/semantic.py:130–151`).
The client walks pages SEQUENTIALLY, start_index 0→total, one page in
flight at a time (tada `replica.ts:382–404`; billy `walkType`
`write-lane-webapp.ts:752–770` already does this). Newest-first + chunk 1
means the data the user is looking at (billy's ledger is month-scoped;
tada's is recent days) arrives in the first chunks — rendering can start
before the deep backfill finishes. Parallel fetch is explicitly OUT of
the pattern (see §6).

**P-c. Per-chunk IDB commit, durable-at-emission.** A chunk = a bounded
group of pages (tada: one entity chunk per type after its put,
`replica.ts:219–226`; one fact chunk per 10 pages ≈ 1000 rows,
`replica.ts:235–270`). Each chunk is written to IndexedDB in its own
readwrite transaction, and ONLY after that put resolves is the chunk
emitted to the consumer (`emitChunk`, `replica.ts:286`) — every emitted
record is already durable. A throwing consumer is caught, counted into
`summary.chunkApplyErrors`, and the walk continues (`replica.ts:281–297`).
Billy: chunk = 10 pages for Transaction (~1000 rows ≈ 1MB per IDB txn),
the whole Recurrence walk as one chunk (spec P1).

**P-d. First render after chunk 1; partial replicas survive death.**
Existing hydrated replica ⇒ render immediately, walk refreshes in the
background. Fresh IDB ⇒ after the FIRST chunk applies the replica is
renderable; persist a hydration-in-progress marker so a killed first
walk still leaves a usable partial replica on reload (all-or-nothing
code leaves NOTHING — that was the hang). Tada: applied days persist on
screen with no stamp, next tick re-walks (`replica.ts:161–164`,
`session-lane.ts:620–626`). There is deliberately NO resume-from-offset
cursor — resume = re-walk over already-durable rows, which is idempotent
put-by-key (`replica.ts:82,274`; mining §3). Billy: spec P1
(hydration-in-progress meta + first-chunk dbHydrated flip; killed first
walk today leaves nothing — `runPullCoreReplica` only flips `dbHydrated`
after the FULL walk, `offline-store.ts:1808`).

**P-e. Deletions and stamps only on a COMPLETED walk.** Deletion
reconciliation (replica rows whose uuid is absent from the walked set)
runs only inside a completed walk (`deleteAbsentReplicaRows`,
`replica.ts:299–326`); a killed walk deletes nothing. Never delete rows
withheld for pending outbox ops — and when any row was withheld, do NOT
write the probe stamp (the pull was partial). Tada: stamp write at
`session-lane.ts:618` after completed apply only. Billy parity: the
legacy /cmd lane's `skippedAny` bookkeeping
(`offline-store.ts:1510–1513` decl, `:1593–1598` filterPending,
`:1704` cursor held back) is the semantic template; the core lane gets
the same posture (spec P1).

**P-f. Progress chip.** While a walk is active, a chip outranks every
other sync-state chip and shows applied/total, self-clearing in
`finally`, no dismissal (tada `SyncStatusChip.tsx:22–32`, `App.tsx:280`,
`session-lane.ts:620–626`; total from the probe, `session-lane.ts:482`).
Billy: adapt the Topbar sync chip
(`packages/web/src/components/Topbar.tsx:236–276`,
`data-testid="sync-status-chip"` at `:268`) (spec P4).
**Copy ruling (operator, 2026-12-17):** user-facing chip copy is
DE-JARGONIZED — `syncing … (40/193)`, never "hydrating 40/193 pages"
(jargon scares casual users; recorded in the sysinfo
visual-interaction-guide §4 with the Settings-gated debug-surface
direction). Ports ship plain copy from day one; the tada chip
(`hydrating 211 days · 1000/11393`) is pre-ruling and should get the
same treatment at the next touch. Technical detail (pages, entity
types, phase names) belongs in a Settings-gated debug surface, not the
chip.

**P-g. Transport: timeout + bounded transient-only retry; page cap 100.**
Every page fetch: `AbortSignal.timeout(15s)` + up to 3 retries
(exponential 1s/2s/4s) on TRANSIENT failures only — transport death
(status 0 / fetch TypeError), 429, ≥500; never 4xx / `ok:false` / 401
(tada `postQueryPage` `replica.ts:411–441`, `isTransientPageFailure`
`:555–559`). Probe queries are zero-retry (`replica.ts:354–358,363`).
Page `count` stays exactly 100 — the api 400s anything above
(`MAX_QUERY_PAGE_RECORDS`, appkit `limits.ts`; `count: ge=1, le=100`,
`api/schemas/semantic.py:150`). Billy: `queryPage`
(`write-lane-webapp.ts:728–750`) has no timeout and no retry today
(spec P1 adds P-g).

## 3. Port checklist for the NEXT app

When readly, artilab, or missy grows a server-backed offline replica
(tada = landed 12-16; billy = this slice), survey then port:

**Survey (read first):**
1. Where hydration happens today: the pull entrypoint, the walk loop,
   and whether the IDB write is one big replace (the smell) — in billy
   these were `runPullCoreReplica` / `walkType` / `replaceAll`.
2. What the replica rows key on (global uuids from birth vs client uids
   + a ref map — billy maps Core rows to billy-shaped rows via
   `data.refs.billy`, `write-lane-webapp.ts:752–770,857–876`).
3. The boot path: what gates lane decisions on app-specific probes, and
   whether any probe is fired without being awaited (the billy boot
   race, §1).
4. Triggers: focus/visibility/online wiring (billy
   `packages/web/src/App.tsx:223–232`) — the pattern leaves them
   unchanged; it only changes what a trigger costs (probe ≈ 2 one-row
   queries instead of a full walk).
5. The chip surface to adapt (billy: the Topbar sync chip).

**Copy (mechanics):** P-a…P-g above, in that order of importance. The
ordering that worked twice: (1) chunked walk + per-chunk IDB commit +
first-render-after-chunk-1, (2) probe+stamp, (3) boot-race fix, (4)
chip, (5) transport hardening — then tests. Adapt in place; do not
import the other app's modules (billy keeps its own
offline-store/write-lane/offline-db structure — recorded ruling R2 of
the billy slice). A shared appkit-style extraction is a future family
direction, not a port prerequisite (§6).

**Always test (the three invariants — each had a real bug once):**
1. **Killed-walk invariant**: kill the walk mid-flight on EVERY retry
   attempt (a tada subagent once let retry attempt 2 ride over the kill
   and the test passed for the wrong reason); assert partial rows are
   durable, nothing was deleted, no stamp was written, and the next
   trigger re-walks.
2. **Probe-skip**: stamp match ⇒ zero page fetches (assert on the fetch
   mock, not on state).
3. **First-chunk-render**: fresh IDB + kill after chunk 1 ⇒ reload
   renders the partial replica (the killed-first-walk-leaves-nothing
   regression was billy's actual prod hang).

Plus per-app: outbox-withholding (withheld rows win, no stamp written),
and the boot-race regression (unsettled flag ⇒ zero legacy-lane POSTs)
if the app has a dual-lane gate.

## 4. When you need more: the delta lane

The pattern's probe is change-DETECTION, not change-EXTRACTION: any
mismatch costs a full walk. Two known blind spots, both fixed by the
staged sync-cursor delta (read
`notes/sync-reliability/tada-p4-delta-spec.md` before designing one):

1. **In-place amend invisibility**: a pure in-place amend (uuid stable,
   total unchanged) is invisible to the `{total, newestUuid}` probe —
   tada `appkit/src/session/replica.ts:331–334` (verified in the probe
   docstring; the report of record cites `replica.ts:330–335`) and
   `session-lane.ts:462–464`. Today's mitigation: the flush path's own
   writes move the probe (updatedAt etag rides the data).
2. **Cost proportionality**: "pull cost ∝ change, not history". The
   delta shape is `since_seq` on QueryRequest + `next_seq`/`vanished` on
   the response, riding the server's append-only change feeds
   (`core.change_log` / `soil.change_log`), applied as
   `{upsert results, drop vanished}`; cursor stamp `{probe, lastSeq}`
   advances only after a COMPLETED apply (same rule as P-e).

Defer until the progressive pattern is landed and measurably
insufficient — that was tada's call (post slice-D pages at ~0.3s made
the full 116-page walk fit the foreground window; mining §8), and is
billy's starting posture too (0.24s pages, §5).

## 5. Server-side facts every port relies on

- **Entity queries are newest-first, server-side**:
  `ORDER BY created_at DESC LIMIT ? OFFSET ?` in
  `system/core/entity.py` `query_with_filters` (`:414–415`; method at
  `:360`). The api handler maps `/mg` paging onto it directly:
  `handle_query` calls `query_with_filters(limit=request.count,
  offset=request.start_index)` (`api/handlers/core.py:585–589`; handler
  at `:543`). No ordering parameter exists on `QueryRequest`
  (`api/schemas/semantic.py:130–151`) — clients trust page order.
- **Fact queries likewise**: `ORDER BY realized_at DESC LIMIT ? OFFSET ?`
  (`api/handlers/soil.py:500–501`).
- **Count cap 100**: `count: int = Field(default=20, ge=1, le=100)`
  (`api/schemas/semantic.py:150`) — a larger page 400s the whole pull.
  `start_index: ge=0` (`:149`).
- **No (type, created_at) index on entity** — core.sql has only
  `idx_entity_type` (`:56`), `idx_entity_hash` (`:57`),
  `idx_entity_previous_hash` (`:58`), `idx_entity_updated` on
  `updated_at` (`:59`)
  (`system/schemas/memogarden/sql/core.sql`). Entity pages measured
  0.03–0.05s in tada's slice D and billy's entity pages averaged 0.24s
  from the 12-17 prod log at ~19k rows — fine at current scale;
  documented follow-up (add the expression index + inline the data-path
  literal the way soil got its slice-D fix, mining §7) if any app's
  entity walk grows past the foreground window.
- **Data-path filters on entity bind the path as a parameter**
  (`json_extract(data, ?) = ?`, `entity.py:406`) and therefore cannot
  engage expression indexes — same class of issue the soil side
  inlined its way out of (mining §7). Irrelevant to equality-only
  paging walks; relevant only if a port adds data-path filtering.
- **Per-app ref idempotency exists per app**: e.g. billy's unique
  partial expression index `idx_entity_refs_billy` on
  `json_extract(data, '$.refs.billy')` WHERE type='Transaction' AND
  live (`core.sql:71–75`). A port should know which ref key (and
  therefore which rows) are its own — the client walk filters on it
  (billy: `write-lane-webapp.ts:762–768`).

## 6. Future directions

- **Shared appkit package.** tada's `packages/appkit/src/session/replica.ts`
  (`CoreReplicaClient`) is already the app-agnostic walker; each port
  re-implements its seams (this is fine at N=2). If a third app adopts
  the pattern, extract appkit to a shared package/route so ports become
  configuration (entity types, fact filters, ref key, projection) — the
  client-platform spec's P14 shape.
  **Ruling (operator, 2026-12-17):** R2 stands — billy's delta + retire
  port is IN-PLACE (`billy-delta-retire-spec.md`, this directory); the
  shared-appkit consolidation is deferred to a deliberate later
  refactor, not triggered by app count alone. The tada sync
  investigation's convergence recommendation remains the design target
  when that refactor is called.
- **Parallel paging.** Explicitly OUT of the pattern (P-b): sequential
  is the correctness posture (stable chunk boundaries against a shifting
  offset window; the server has no snapshot isolation). If deep
  backfill ever dominates, parallelize TAIL chunks only (chunk 1 must
  stay the front of the newest-first stream), behind the same
  durable-at-emission contract.
- **SW background sync** (tada slices registered `periodicsync`/`sync`
  wake-only, no credentials/IDB in the worker — mining §4) and the
  interval trigger + saveData/2g/battery gating (tada companion
  gating) are per-app add-ons, not part of the core pattern.
- **The delta lane** (§4) when probe-detected-change stops being rare
  enough for full walks.

---

*Related: `tada-progressive-hydration-abd.md` (the landed tada report),
`tada-hydration-reference-mining.md` (the mining report of record),
`tada-p4-delta-spec.md` (staged delta), `billy-progressive-hydration-spec.md`
(the billy port spec, this directory).*
