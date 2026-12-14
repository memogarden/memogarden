# Slice 5.1c phase C3 report — the appkit `session` adapter (CoreReplicaClient + outbox replay)

Implementing session 2026-12-15. Implements the §5.2 replica/outbox/write-lane
contract (as amended by root commit `8997bf0`, rulings 2026-12-14) + §7.3
session-drain lane + §7.2 Core-era flip, per `notes/webapp-write-lane-design.md`
§3 and the 5.1b decisions 11–15 wire shapes. All work in the registered
worktree `/home/kureshii/.wt/tada-51b` (branch `feat/session-adapter`, off tada
main `daf001c`); primaries untouched; no merges to main. The client was built
against the SPEC, not against C2's in-flight code; the one C2 contract relied
on is the recorded AMEND-op drain record addressed by `core_`-prefixed global
uuid (existence-checked, type-checked, set-merged).

## What landed

Branch `feat/session-adapter` (tada repo), pushed to origin. Commits:

1. **`50aed00` — `refactor(appkit): extract pure drain guards + topo ordering into shared modules`**
   - `packages/appkit/src/drain-guards.ts` (new): `assertNoPayloadCollision` /
     `assertNoFactPayloadCollision` moved verbatim out of `drain.ts` — the
     session module reuses the EXACT guard logic without importing
     `drain.ts` (which has a top-level `node:crypto` import that would poison
     a browser bundle).
   - `packages/appkit/src/drain-order.ts` (new): `MAX_DRAIN_BATCH_RECORDS`,
     `chunkArray`, `isCorePrefixed`, `orderRecordsTopologically` moved
     verbatim (same reason).
   - `packages/appkit/src/drain.ts`: imports from the two new modules and
     re-exports the public names — **drain.ts's public API is unchanged**;
     all existing import sites (index.ts, tests, electron) keep working.
2. **`c4bce9e` — `feat(appkit): session adapter — CoreReplicaClient + outbox replay client (§5.2)`**
   - `packages/appkit/src/session/types.ts` — replica/journal/effect/transport
     types.
   - `packages/appkit/src/session/limits.ts` — `MAX_QUERY_PAGE_RECORDS = 100`
     (the api `QueryRequest` `le=100` cap; the 5.1b E2E's 500-vs-100 bug
     class, guarded locally).
   - `packages/appkit/src/session/transport.ts` — same-origin base resolution
     (default `''` → relative paths), URL join, CSRF header assembly.
   - `packages/appkit/src/session/replica.ts` — `CoreReplicaClient`.
   - `packages/appkit/src/session/outbox.ts` — `OutboxClient` + the three
     effect builders.
   - `packages/appkit/src/session/storage-memory.ts` — `InMemorySessionStorage`
     reference backend.
   - `packages/appkit/src/session/index.ts` + root `src/index.ts` exports.
   - `packages/appkit/test/session.test.ts` — the new suite (33 tests).
3. **`3142be7` — `chore(appkit): drop the unused touched-rows accumulator from the replica re-pull`**
   — a two-line dead-code drop caught in the post-build review pass.

### CoreReplicaClient (replica half, §5.2)

- **Hydrate/refresh = one full re-pull** (`hydrate()` aliases `refresh()`):
  `POST /mg {op:"query", type}` per configured entity type, then
  `{op:"query", target_type:"fact", filters:{"metadata.source": <slug>}}` for
  the event/note journal — the same verbs the readly/artilab webapps use.
  **Paging respects the api cap**: `count` is capped at 100 and the loop
  advances by `rows.length` until `total` is consumed (tested across 250
  rows: request sequence `start_index` 0/100/200, every `count === 100`; the
  mock 400s any `count > 100`, mirroring `schemas/semantic.py le=100`).
- **Keyed on GLOBAL uuids from birth**: entity rows must carry `core_…`,
  facts `soil_…`; a row breaching the prefix contract (an internal-uuid leak)
  or with non-object `data` is SKIPPED and surfaced via
  `summary.skipped` — never invented into the key space.
- **client_ref recovery**: `data.refs.<slug>` (entities) /
  `metadata.refs.<slug>` (facts) is retained on the row as `client_ref` —
  the internal uuid needed to address later edits back to the
  refs-replay form when the record HAS a drain mapping; absent otherwise
  (importer-drained rows).
- **Refresh-on-focus/visibility v1**: injected `RefreshTrigger` observables
  (constructor option or `bindRefreshTrigger`); each emission fires a
  best-effort refresh whose failure routes to `onRefreshError` — never thrown
  into the trigger's caller. Browser wiring over
  `document.visibilitychange`/`window focus` is C4's; appkit stays headless.
- **Read model**: `get` / `byType` / `all` / `getByClientRef` /
  `lastRefreshAt` / `subscribe` (+ `notify` for outbox wiring). Refresh
  merges replace-by-uuid (Core is truth); rows the re-pull does not return —
  optimistic pending rows among them — survive (v1 has no deletes).
  Concurrent refreshes share the in-flight run. 401/403 surface as
  `PlatformHttpError` (session-dead handling is the caller's, C4).
- **Storage backend injected** (`SessionStorageAdapter`): replica rows,
  outbox journal, and a small meta k/v — the browser IndexedDB binding is
  C4's; appkit ships the logic, not the driver.

### OutboxClient (write half, §5.2 + §7.3 session lane)

- **Translated effects** (`buildCreateEffect` / `buildEditEffect` /
  `buildFactPairEffect`): each produces the exact §7.3 record shapes with
  client-minted internal uuids as the idempotency identity. Builders run the
  shared collision guards (top-level `refs`/`drain` for entities,
  `metadata.refs`/`metadata.drain` for facts); `enqueue` re-runs them
  (defense in depth). `entity-create` refuses fact types and `core_`/`soil_`
  -prefixed "internal" uuids; `entity-edit` refuses empty/`drain`-colliding
  set payloads and fact types; `fact-pair` owns `metadata.source` (= slug)
  and `metadata.day` (caller conflicts throw), computes the deterministic
  uuids `<uid>::<day>` / `<uid>::<day>::note` (5.1b decision 12), keeps the
  closed payload `{data, metadata?, canonical_at?, relations?}`, wires the
  Note's `contained_by` to the Event's internal uuid, and orders Event
  before Note in the effect itself.
- **Journal** (`OutboxJournalEntry` under the injected storage): rows keyed
  by `effect_id` in `seq` order.
  - `effect_id` is DETERMINISTIC for creates/fact-pairs
    (`<kind>:<keys.join('|')>`) — re-enqueueing the identical effect is a
    no-op overwrite; re-enqueueing an ALREADY-SETTLED (applied/rejected)
    identical effect is a loud `effect_already_settled` caller-bug error.
    Edits get a unique per-entry id (`entity-edit:<address>:<seq>`) — every
    offline edit is a distinct LWW event.
  - Full entry: `{effect_id, seq, kind, state, records, enqueued_at,
    sent_at?, settled_at?, results?, last_error?}` with
    `state ∈ pending | sent | applied | rejected`.
  - Crash discipline (§7.5 analog): PERSIST at enqueue (`pending`) → mark
    `sent` BEFORE the POST (records journaled verbatim, so a crash replays
    the identical bytes) → settle ONLY after the ack (`applied` when every
    record mapped/duplicate; `rejected` kept flagged, never replayed;
    partial/deferred stays `sent` for the next flush). Transport death
    records `last_error` on the affected entries and rethrows.
- **Replay** (`flush()`, no timers inside appkit): queued (`pending`/`sent`)
  records merged and `orderRecordsTopologically`-ordered (Event before Note,
  referenced before referencing — shared Kahn implementation), chunked
  ≤ `maxBatchSize` (default 1000 = wire cap), sent SEQUENTIALLY (a chunk
  boundary may split an Event from its Note; the earlier batch's minted refs
  mapping resolves the Note on the server), `POST /mg/drain` with
  `app_id` = slug, optional `device_label`, `content-type` +
  `X-MG-CSRF` (omitted when the provider yields nothing). Concurrent flushes
  share the in-flight run. A malformed report / non-2xx surfaces as
  `PlatformHttpError` (`csrf_failed` 403 included); entries stay queued.
- **Replica feedback**: mapped/duplicate results (duplicates INCLUDED — they
  carry `global_uuid`) feed the replica key space: create/fact rows re-key
  from the optimistic internal key to the minted global (`client_ref`
  retained), edit payloads set-merge into the target row (resolved via
  global key → `client_ref` scan), missing optimistic rows are synthesized
  from the sent record. Touched keys are reported via `onReplicaChange`
  (wire to `CoreReplicaClient.notify` in composition) and
  `optimisticApply` (default on) applies effects to the replica at enqueue
  time — the offline view. With `optimisticApply: false` the flush feedback
  still converges the replica (tested).
- **No remap table, by design**: unlike the desktop lane, relation targets
  need NO client-side rewrite — drained targets are addressed by their
  global uuids (existence-checked server-side) and pending internal targets
  resolve via the server's in-batch overlay then the persisted `refs.<slug>`
  mapping. The replica IS the mapping (global-keyed rows + `client_ref`).

## Test counts

| Suite | Recipe | Before | After |
|---|---|---|---|
| appkit | `cd /home/kureshii/.wt/tada-51b/packages/appkit && npm test` | 74 passed | **107 passed** (+33 session) |
| web | root `npm test` | 430 passed | 430 passed (untouched) |
| electron | root `npm test` | 75 passed | 75 passed (untouched) |
| core + adapters + electron-shell-template | root `npm test` | green | green (untouched) |

`tsc --noEmit` clean (appkit tsconfig); root `npm run build` green (all six
workspaces, incl. the vite webapp build).

New coverage (`packages/appkit/test/session.test.ts`): hydration fixtures in
the REAL drained shapes (entities with/without `refs.<slug>`, importer-lane
rows, Event/Note facts with `metadata.refs/drain`); contract-breach skipping;
≤100/page paging across >100 rows; app-scoped fact filters; refresh re-pull
merge semantics incl. optimistic-row survival; refresh triggers +
`onRefreshError`; subscribe/unsubscribe; 404-as-PlatformHttpError
propagation; effect builders' EXACT wire shapes + every collision guard;
enqueue journal identity (deterministic creates, unique edits, no-op
re-enqueue, settled re-enqueue rejection); optimistic applies (create row,
edit set-merge with absent keys surviving, fact rows); flush end-to-end
against the mock session lane (app_id/device_label/CSRF on the wire, exact
topo wire order, journal settlement, replica re-keying); optimisticApply-off
convergence; duplicate-results replay (§7.5 window) with zero double-mints;
rejected surfacing + never-replayed; deferred → retry convergence; batch
chunking (2/2/2); crash BEFORE the POST (recovery replays identical records);
crash AFTER the server applied (recovery gets duplicates, replica converges);
concurrent flush sharing; Event-before-Note topo; referenced-before-
referencing create; amend-by-global-uuid record shape (existence check +
same-global mapped result); clientRef-addressed amend on the refs-replay
path; unknown-global amend rejected; storage-adapter swap (InMemory vs an
IDB-shaped fake with `structuredClone`-on-write — identical outcomes);
guard re-export equivalence; CSRF omit/403 posture; `onError` listener
posture.

The mock transport is a plain `FetchLike` implementing §7.3
(mint `core_`/`soil_` globals, refs stamping from `internal_uuid`,
in-batch/persisted relation resolution, amend by global-or-internal address,
duplicate carries `global_uuid`) — no live platform touched.

## The outbox journal format

```
OutboxJournalEntry {
  effect_id:  string            # journal row key — deterministic for
                                # creates/fact-pairs ('entity-create:<uuid>',
                                # 'fact-pair:<evtKey>|<noteKey>'), unique per
                                # edit ('entity-edit:<address>:<seq>')
  seq:        number            # monotonic enqueue order (send/replay order)
  kind:       'entity-create' | 'entity-edit' | 'fact-pair'
  state:      'pending' | 'sent' | 'applied' | 'rejected'
  records:    DrainRecord[]     # verbatim wire records (crash replay re-sends exactly these)
  enqueued_at: string           # ISO
  sent_at?:    string           # marked BEFORE the POST (persist-before-send)
  settled_at?: string           # marked AFTER the ack (mark-after-ack)
  results?:    DrainResultStatus[]   # the batch's per-record results
  last_error?: string           # last transport error while queued
}
```

Storage adapter surface (the C4 IndexedDB binding implements this):
`putReplicaRecord(s)` / `getReplicaRecord` / `deleteReplicaRecord` /
`listReplicaRecords` · `putOutboxEntry` / `getOutboxEntry` /
`listOutboxEntries` (seq-ordered) · `getMeta` / `setMeta`.

## The edit-addressing choice

**The recovered internal uuid (`data.refs.<slug>`) WINS when present; the
`core_`-prefixed global uuid is the fallback** (per the C2
amend-by-global-uuid contract) for records without a ref (importer-drained
rows) or edits composed before hydration. Rationale: the refs-replay path is
the handler's existing resolution order with idempotency semantics identical
to the desktop lane; the global-uuid path is only needed when no mapping
exists. Both shapes are pinned on the wire in tests. Facts are never edited
(immutability is builder-enforced).

## Deviations / judgment calls

1. **Pure-helper extraction (drain-guards.ts / drain-order.ts)** instead of
   importing from `drain.ts`: the session module must be browser-clean (zero
   `node:` builtins) and `drain.ts` imports `node:crypto` at top level.
   Moving the guards/ordering VERBATIM and re-exporting from `drain.ts`
   keeps one source of truth ("share/reuse that guard logic") without
   changing drain.ts's API. All 74 pre-existing appkit tests pass untouched.
2. **Optimistic apply lives in the outbox** (not explicitly required):
   enqueue applies the effect to the replica (create/fact rows under their
   client-minted keys, edit set-merge) so the offline read model shows the
   write immediately — the memo §3 posture ("domain dispatchers run over the
   IDB replica"). It is switchable (`optimisticApply: false`) and the result
   feedback converges either way.
3. **Re-enqueue of a settled identical effect throws** (`effect_already_settled`)
   rather than silently resetting journal history; pending/sent re-enqueue
   overwrites (idempotent).
4. **Contract-breach replica rows are skipped + counted** (`summary.skipped`),
   not thrown: a leaked internal-uuid row must not enter the webapp's key
   space, but one bad row should not wedge hydration; the count surfaces it.
5. **`metadata.source`/`metadata.day` are builder-owned** in fact-pairs
   (caller conflicts throw): decision 2 makes `source === app_id` a server
   reject and decision 5 makes `day` the adopt key — silently overwriting a
   caller conflict would hide the bug this slice's posture guards against.
6. **No client-side remap/rewrite of relation targets** in the session lane
   (the desktop `toDrainRecord` rewrite is unnecessary here): targets are
   either already-global (existence-checked server-side) or pending internal
   uuids that resolve server-side via in-batch overlay → persisted refs
   mapping. Topo ordering plus sequential chunk sends keep resolution
   convergent.
7. **`InMemorySessionStorage` stores by reference** (fast); the IDB-shaped
   fake in tests clones on write like real IDB — the storage-swap test pins
   identical outcomes across both, catching any mutation-after-put hazard.

## State

- Branch `feat/session-adapter` pushed (`git push -u origin
  feat/session-adapter`); NOT merged to main. Worktree left registered in
  awt with a clean tree.
- Untouched per fences: `tada.service` (:7427), `~/.local/share/tada`, prod
  :7400, CF/tunnel/config state, primaries. No live platform needed — the
  wire is mocked.
- The C4 webapp wiring surfaces: `SessionStorageAdapter` (IDB binding),
  `RefreshTrigger` (focus/visibility), `fetch` + `getCsrfToken` injection,
  `outbox.onReplicaChange → replica.notify` one-liner, and
  `SessionClientOptionsBase.baseUrl` (default same-origin relative paths).
