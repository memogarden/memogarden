# tada hydration reference mining (for porting the A+B pattern to billy)

Mined 2026-12-17 from tada `main @ 20cb496` (clean; slice A `470a7fd`, slice B `20cb496`), api `d8c03ec`, system pin `d9f3577`. Report of record: `notes/sync-reliability/tada-progressive-hydration-abd.md`.

## 1. Client architecture

**Shared walker (appkit, app-agnostic — the thing billy should adopt):** `/home/kureshii/ngjunsiang/tada/packages/appkit/src/session/replica.ts`
- `CoreReplicaClient` (replica.ts:84) — constructor opts: `entityTypes`, `factFilters` (default `{'metadata.source': appId}`, :119), `pageSize` (default 100, capped at api limit, :120), `pageTimeoutMs` 15_000 (:122), `pageRetryAttempts` 3 / `pageRetryBaseMs` 1_000 (:123–124), `factPersistPages` default 10 (:125), `refreshTriggers` (:126).
- `refresh({onChunk})` (:176) — single-flight via `inFlight`; joiners ride bare with their `onChunk` dropped (:172–174).
- `_refresh` (:199) — the walk; `emitChunk` (:286); `queryPages` (:382) sequential pagination; `postQueryPage` (:411) timeout+retry transport; `probe` (:337) / `probeQuery` (:359) one-row freshness probes; `deleteAbsentReplicaRows` (:307).
- `ReplicaChunk` union `{kind:'entity',type,records} | {kind:'fact',records}` — `appkit/src/session/types.ts:92–94`.
- `MAX_QUERY_PAGE_RECORDS = 100` — `appkit/src/session/limits.ts` (comment: a larger `count` 400s the pull; api cap `le=100` at `memogarden-api/api/schemas/semantic.py:150`).

**App wiring (web):** `/home/kureshii/ngjunsiang/tada/packages/web/src/lib/session-lane.ts`
- Lane composition `sessionLane()` (:58): `IdbSessionStorage` + `CoreReplicaClient{appId:'tada', entityTypes:['Task','Recurrence']}` (:65–72) + `OutboxClient`.
- `sessionPull()` (:476) — probe gate (:478–481), progressive apply callbacks `applyEntityChunk` (:492) / `applyFactChunk` (:522), end-of-walk full apply (:601), probe stamp write (:618), `finally` clears chip (:620–626).
- `snapshotsFromFacts` (:374) — fact→snapshot-day projection; `PROBE_META_KEY='last-walk-probe'` (:440); `probeStampEquals` JSON compare (:445).

**Store/progress:** `web/src/lib/sync-store.ts` — `WalkProgress {phase, factsApplied, factsTotal, daysHydrated}` (:56–65), rides the external snapshot cache (:191–200), `setWalkProgress` emits a fresh object per chunk so `useSyncExternalStore` re-renders (:205–208).

**Triggers:** `web/src/lib/companion.ts` — `pullCompanion({reason})` (:132), `wireCompanionTriggers()` (:243): online/visibilitychange/focus → reason 'focus' (:244–247), 60 s interval (:191, reason 'interval'), SW messages (:249–262), `registerBackgroundSync` (:207). `sync-engine.ts:609` routes webapp mode to `wireCompanionTriggers`; boot pulls at `App.tsx:188,374`.

**Service worker (wake-only):** `web/public/webapp/sw.js:175–182` — `periodicsync` tag 'tada-pull' + `sync` tag 'tada-flush' → `signalClients` postMessages `{tada:'pull'|'flush'}` to all window clients (:185–191). The worker holds no credentials and no IDB (sw.js:158–164).

**Walk loop pseudocode:**

```
sessionPull():                                   # session-lane.ts:476
  probe = replica.probe()                        # 3 one-row /mg queries
  if probe == IDB meta 'last-walk-probe': return # skip — already hydrated
  setWalkProgress({phase:'entities'})
  try:
    replica.refresh({onChunk: chunk =>           # replica.ts:199 _refresh
      for type in ['Task','Recurrence']:         # per type, sequential
        rows = paginate({op:'query',type}, 100/page until total)
        putReplicaRecords(rows)                  # 1 IDB txn per type
        emit chunk{kind:'entity',type,rows}
        deleteAbsent(prefix 'core_', walkedUuids) # completed-walk only
      for each fact page (realized_at DESC):     # soil.py ORDER BY
        buffer += rows; walkedUuids += uuids
        if pages_in_chunk == 10: put(buffer); emit chunk{kind:'fact'}; buffer=[]
      put(remainder); emit final fact chunk
      deleteAbsent(prefix 'soil_'); setMeta('last-refresh-at')
    })                                           # onChunk in session-lane:
    apply chunks: entity → project+applySyncPull(full:false)
                  fact   → accumulatedFacts += records; re-project days;
                           apply only days whose entries-JSON signature changed
    full apply from replica.all() + deletions    # session-lane.ts:601
    setMeta('last-walk-probe', probe)            # ONLY after completed apply
  finally: setWalkProgress(null)                 # chip clears; days persist
```

## 2. Chunking + newest-first mechanics

- **Ordering is 100% server-side; no api change was needed** (abd report:43–47). Facts: `ORDER BY realized_at DESC` (`memogarden-api/api/handlers/soil.py:501`); entities: `ORDER BY created_at DESC` (`memogarden-system/system/core/entity.py:414`). `QueryRequest` has no ordering param (`api/schemas/semantic.py:130–151`).
- **Client-side "newest-first"** = trust the page order + fetch **sequentially**: `queryPages` for-loops `start_index` 0→total, one page in flight at a time (replica.ts:388–404). Chunk 1 therefore holds the newest 1000 facts. Importer-era facts carry `realized_at` = import date, so today + lane-era days land in the first chunks and deep backfill trails (abd report:44–47).
- **Chunk sizes**: entity chunk = one per type after its storage put (replica.ts:219–226); fact chunk = every `factPersistPages` = 10 pages ≈ 1000 facts, plus the remainder at walk end (replica.ts:240–270, comment :235–239).
- **Day straddling**: a day's facts can straddle chunk boundaries, so each fact chunk re-projects the ACCUMULATED fact rows (`accumulatedFacts`, session-lane.ts:489, :522–524) and applies only days whose entries-JSON signature changed (:527–532). Whole-day replace semantics stay monotone; signatures commit only AFTER the apply resolves (:559–562).

## 3. IDB commit + watermark strategy

- **DB layout** (`web/src/lib/session-idb.ts:24–36`): one db `tada-session` v1, three stores — `replica` (keyPath `uuid`; ReplicaRecord rows, global `core_`/`soil_` uuids from birth), `outbox` (keyPath `effect_id`), `meta` (k/v). `putReplicaRecords` = ONE readwrite transaction per call (:125–132); batch delete likewise one txn (:150–157).
- **Commit granularity = per-chunk transactions**: one txn per entity-type put; one txn per 10-page fact flush. Every emitted record is already durable at emission (replica.ts:221–223, :243–250).
- **Watermark/cursor: none today** — two meta stamps instead: `last-refresh-at` (replica.ts:82, written :274 after a completed walk) and the probe stamp `last-walk-probe` (session-lane.ts:440, written :618 only after the completed walk+apply). Killed/failed walk ⇒ old stamp kept ⇒ next trigger re-walks and converges (session-lane.ts:616–618 comment). There is no resume-from-offset; resume = re-walk over already-durable rows (idempotent put-by-uuid).
- **Deletion reconciliation** runs only inside a completed walk (replica.ts:299–326): absent global-prefix rows are deleted from the replica and reported in `summary.deletedEntities/deletedFacts` (:324–325), which session-lane maps to UI `deletedItems/deletedSeries` (:593–600).

## 4. Trigger / re-walk policy

- **Avoid re-walk when hydrated**: probe-before-walk (P3). `probe()` issues 3 one-row queries `{total, newestUuid}` (replica.ts:337–352) — catches additions and supersede-and-replace. Stamp compare is `JSON.stringify` equality over a deterministic shape (session-lane.ts:442–448). Match ⇒ `{probeSkipped:true}` — no walk, no apply, no invalidation (:479–481). Live-verified: reload after convergence = instant render, no chip (abd report:91).
- **Triggers** (companion.ts:243–266): boot (`App.tsx:188,374`), focus/visibility/online comeback (:244–247), 60 s interval (:191/:248), SW background-sync wakes (:249–262), plus sign-in/manual.
- **Gating asymmetry (slice B)**: ONLY the unsupervised 'interval' tick is gated — `saveData` / effectiveType '2g'/'slow-2g' / battery <0.2 discharging ⇒ silent zero-fetch skip; absent APIs never gate; every explicit/boot/focus/background reason pulls ungated (companion.ts:82–117, gate applied :142).
- **Background sync**: periodic 'tada-pull' registered only in standalone (installed-PWA) context, `minInterval` 12 h (:196, :213–219); one-off 'tada-flush' wherever `registration.sync` exists (:221–228); all best-effort never-throw.
- **Known blind spot**: a pure in-place amend (uuid stable, total unchanged) is invisible to the probe (replica.ts:330–335; session-lane.ts:462–464) — P4's sync-cursor is the fix; meanwhile the flush path's own writes move the probe.

## 5. Progress chip UX

- `web/src/components/SyncStatusChip.tsx:22–32`: while `walkProgress` is set it **outranks every other chip state** and renders `hydrating {daysHydrated} days · {factsApplied}/{factsTotal}` (counts omitted when factsTotal unknown) as a neutral `Chip` with `role="status"`, in the topbar (`App.tsx:280`). **No dismissal** — it clears itself via `finally` (session-lane.ts:620–626); the applied days stay visible beneath it. `factsTotal` comes from the probe (:482). The write-lane rationale comment is at SyncStatusChip.tsx:17–21.

## 6. Error handling

- **Per page**: `AbortSignal.timeout(15_000)` (replica.ts:428) + bounded retries (3 retries, exponential 1s/2s/4s, :439–441) on transient only — status 0 (transport death/timeout), 429, ≥500; never 4xx / `ok:false` / 401 (`isTransientPageFailure` :555–559). The probe uses **zero retries** deliberately (:354–358, :363).
- **Consumer failure**: a throwing `onChunk` is caught, counted into `summary.chunkApplyErrors`, and the walk continues — chunks are already durable (replica.ts:281–297).
- **Mid-walk death**: durable chunk rows + applied days persist on screen; NO deletions, NO stamp; the next tick re-walks and converges (replica.ts:161–164; session-lane.ts:620–626). Suite-pinned killed-walk invariant, 1100-fact fixture, kill at page 11 on every retry attempt (abd report:92).
- **Pull-level**: sessionPull failure in `flushSessionLane` keeps the flushed posture unless 401/MgAuthError, which raises the auth-expired banner (session-lane.ts:669–675, :690–699). `pullCompanion` failures classify offline/error/auth-expired and never blank cached views (companion.ts:158–173).
- **IDB hazard**: an interrupted upgrade can leave the db at current version with zero stores; detected and rebuilt once, bounded (session-idb.ts:44–81).

## 7. Server-side index facts (slice D / P5) + entity-path answer

- **Root cause** (abd report:65–69): the api built `json_extract(metadata, ?)` with the PATH as a bound parameter; SQLite never matches expression indexes to params — prod plan was `SCAN item USING INDEX idx_item_realized` over 392k rows per page (2.0–2.9 s/page).
- **Fix** (`memogarden-api/api/handlers/soil.py`): validate the field charset `[A-Za-z_][A-Za-z0-9_.-]*` (:472, bare `metadata` rejected :475–480), then inline the path as a literal — `path_literal = "$." + ".".join('"%s"' % seg ...)` (:487–489) — emitting `json_extract({column}, '{path_literal}') = ?` (:490). Injection-safe (quotes excluded from the charset, each segment double-quoted); VALUES stay bound.
- **Indexes added** (`memogarden-system/system/schemas/memogarden/sql/soil.sql:70–75`, mirrored `schemas/sql/soil.sql:70–74`):
  - `idx_item_metadata_source ON item(json_extract(metadata, '$."source"')) WHERE superseded_by IS NULL`
  - `idx_item_metadata_day ON item(json_extract(metadata, '$."day"')) WHERE superseded_by IS NULL`
  - Partial on purpose: the fact query always carries the verbatim `superseded_by IS NULL` term (soil.sql:59–67). **Byte-exactness is load-bearing** — do not requote/respace (soil.sql:66–67).
- **Effect**: page time flat ~0.3 s at offsets 2000/6000/11000; full walk 4.3 min → ~35 s (abd report:89).
- **Entity path used by billy** (`system/core/entity.py query_with_filters` :360–427): still binds the data path as a param (:404–405) and runs `SELECT * FROM entity … ORDER BY created_at DESC LIMIT ? OFFSET ?` (:409–414). **There is NO index on entity(type, created_at) and no index on created_at at all** — core.sql has only `idx_entity_type ON entity(type)` (:56), `idx_entity_hash` (:57), `idx_entity_previous_hash` (:58), `idx_entity_updated ON entity(updated_at)` (:59). Deliberately left alone: entity pages cost 0.03–0.05 s (abd report:74–75) and entity-branch literal inlining is an explicit P4 non-goal (tada-p4-delta-spec.md:133–134). Item table, for contrast, has `idx_item_type`, `idx_item_realized`, `idx_item_canonical` (soil.sql:50–52).
- **Billy-specific bonus**: a unique partial expression index already exists for billy — `idx_entity_refs_billy ON entity(json_extract(data, '$.refs.billy')) WHERE type = 'Transaction' AND superseded_by IS NULL AND json_extract(data, '$.refs.billy') IS NOT NULL` (core.sql:71–75), integrity-carrying (one live Core Transaction per Billy txn).

## 8. Reports-of-record rationale (incl. why P4 delta deferred)

Directory `/home/kureshii/memogarden/notes/sync-reliability/`: `tada-sync-investigation.md` (P1–P7 ground truth), `tada-sync-p123.md` (P1–P3 built), `tada-zz-cleanup.md`, `tada-rails-report.md`, `p4-report.md`, `tada-progressive-hydration-abd.md` (A+B+D landed), `tada-p4-delta-spec.md` (staged C).
- Landed state: tada `20cb496`, bundle `index-9ephevVa.js` swapped into `~/.local/share/memogarden/apps/tada/dist-webapp` (old dist removed post-verification); api `d8c03ec` restarted; schemas `b005074` → system pin `d9f3577` (abd report:11–22).
- **Why P4 (delta walks) was deferred**: with slice D's flat ~0.3 s pages the full 116-page walk costs ~35 s of queries — inside the phone's foreground window — and A's progressive apply means even a killed attempt leaves every already-fetched day on screen, so the phone converges without P4 (abd report:99–106). P4 stays staged as the cost-proportionality fix ("pull cost ∝ change, not history"; also closes the zz-era in-place-amend probe blind spot) — abd report:124–129; delta spec:9–13.
- **P4 spec shape** (tada-p4-delta-spec.md): `since_seq` on QueryRequest + `next_seq`/`vanished` on the response; semantic contract = `{upsert results, drop vanished}` converges (:70–77); `refreshDelta(sinceSeq)` reusing the chunk/onChunk machinery (:85–94); cursor stamp `{probe, lastSeq}` in session IDB meta advancing only after a COMPLETED apply (:95–97); delta chip copy "syncing N changes" (:107); F fold-in = `relations` ride-along on fact rows (:109–122). Server change feeds already exist: `core.change_log` (core.sql:126–160) and `soil.change_log` (soil.sql:218–263), append-only unpruned (:17–21). Non-goals: no SSE, no change_log pruning, no entity-branch inlining, no billy adoption in that slice (:131–135).
- **Gen-integrity SOP**: the first slice-D dispatch prompt corrupted mid-generation; the agent was stopped before touching anything (worktree verified clean), the spec was re-written to a FILE, read back, and re-dispatched via a short prompt; parent generation kept minimal afterward (file-based specs + verified writes) (abd report:110–115). The delta spec itself follows the discipline: "Build in a fresh session per the delegation discipline (spec-stands-alone; verify line refs before editing)" (delta spec:4–7). Subagent self-caught defects: day-signature committed before its apply (reordered); killed-walk test kill ridden over by attempt 2 (now kills every attempt) (abd report:116–118).
- Regression tests: appkit `test/replica-chunks.test.ts` (3), web `test/session-pull-progressive.test.tsx` (5), web `test/companion-triggers.test.ts` (8), api `TestFactQueryPlannerIndexes` (3) (abd report:94–97; all files verified present).

## 9. Gotchas / warnings

1. **Page cap**: `count` > 100 400s the entire pull (limits.ts; semantic.py:150) — never send a bigger page.
2. **Byte-exact literals**: the inlined JSON path must match the index DDL byte-for-byte; `'$."source"'` ≠ `'$.source'` (soil.sql:66–67; abd report:76–78 — `find_fact_by_source_key` still has the unquoted form as a follow-up).
3. **Joiners get no chunks**: a second `refresh()` caller on an in-flight walk rides bare, `onChunk` dropped (replica.ts:172–174) — a mid-walk tab must rely on the end-of-walk apply.
4. **Stamp compare is shape-sensitive**: `probeStampEquals` is `JSON.stringify` equality; both sides must be built in the same deterministic key order (session-lane.ts:442–448).
5. **Deletions/stamps only on completed walks** — a killed walk deletes nothing (replica.ts:161–164); conversely applied days persist with no stamp, so the next tick re-walks the whole thing (no resume cursor until P4).
6. **Viewer pull must carry snapshots through**: the pre-flip viewer full-replace with `snapshots: []` wiped pulled done rails (AFLOAT 67 defect) — companion.ts:53–70.
7. **Entity path is unindexed for (type, created_at)**: fine at current scale (0.03–0.05 s/page) but billy should not assume it scales; also its data-path filters still use the bound-param form that cannot engage expression indexes (entity.py:404–405, :412).
8. **SW is wake-only** — no credentials, no IDB in the worker; payloads unknown to the page are ignored (sw.js:158–191; companion.ts:249–262).
9. **IDB zero-store db hazard** after interrupted upgrades on mobile — the rebuild path (session-idb.ts:44–81) is load-bearing; port it.
10. **Gated interval skips the probe too** and sets no status — silent by design; a later good tick catches up (companion.ts:96–99, :139–142).
