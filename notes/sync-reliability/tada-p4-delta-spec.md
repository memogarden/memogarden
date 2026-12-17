# SPEC — slice C: P4 delta walks (sync-cursor on /mg) + F fold-in (fact relations)

Staged 2026-12-16 night (post A+B+D landing; see
`tada-progressive-hydration-abd.md`). Written from parent seam reads of api
`d8c03ec` / tada `20cb496` / system `d9f3577`. Build in a fresh session per
the delegation discipline (spec-stands-alone; verify line refs before
editing).

## Invariant restored

"Pull cost ∝ change, not history." Today every probe-mismatch pull walks
ALL 116 pages (~35 s post-D). With a sync-cursor, a quiet hour costs a
handful of rows.

## Server facts (verified parent-side)

- BOTH planes keep trigger-maintained monotonic change feeds:
  `core.change_log` (entity/user_relation; core.sql:126-160) and
  `soil.change_log` (item + system_relation; soil.sql:218-263) —
  `seq INTEGER PRIMARY KEY AUTOINCREMENT, tbl, uuid, kind
  (insert|update|delete), changed_at`. Unpruned (append-only).
- `/mg` query (`QueryRequest`, api/schemas/semantic.py:130-151): `filters`,
  `start_index`, `count` (le=100). No ordering param, no cursor today.
- The tada walk queries: entities `{op:'query', type}` ×2 (Task,
  Recurrence) + facts `{op:'query', target_type:'fact',
  filters:{'metadata.source':'tada'}}` — newest-first both planes.
- appkit walker: `replica.ts` `_refresh` (chunk + onChunk machinery from
  slice A), probe (`{total, newestUuid}` per query), deletion
  reconciliation at completed walks. `sessionPull` (session-lane.ts) gates
  on the probe stamp and applies progressively.

## Design

### api (memogarden-api + schema-adjacent)

1. `QueryRequest` gains optional `since_seq: int | None` (ge=0). Response
   (`QueryResult`, semantic.py:787+) gains `next_seq: int | None` — the
   change_log MAX(seq) at query time (None when since_seq was absent, so
   legacy callers see no new field semantics).
2. Handler semantics (both soil `handle_query_facts` and the entity branch
   of `handle_query` — in scope THIS time, the delta needs both planes):
   when `since_seq` is present, restrict to rows whose uuid appears in
   `change_log` with `seq > since_seq` (`uuid IN (SELECT uuid FROM
   change_log WHERE seq > ? AND tbl = ?)` — PK-range on seq, cheap for
   small gaps). The plane's own change_log (soil.change_log for facts,
   core.change_log for entities); keep ALL existing filters + visibility +
   pagination composable on top. Ordering: newest-first unchanged.
3. Deletions: rows the client holds that are now absent still need
   tombstones for DELTA pulls (a completed full walk reconciles deletions
   via absence; a delta cannot). Response gains `changed_seq` NOT needed —
   instead: `deleted: [uuid…]` = uuids with a change_log row
   `kind='delete' AND seq > since_seq` (capped to the page limit? NO —
   deletes ride the response whole, they are small; assert the cap only on
   `results`). Supersede-and-replace arrives as `kind='update'` rows (the
   new version is in `results` by uuid); a retired row arrives as
   kind='delete' (superseded_by set is an UPDATE — the row's new version
   is superseded and excluded by `superseded_by IS NULL`, so the client
   must ALSO drop result-uuids it holds that the delta answer omits…
   NO — that breaks delta semantics. RESOLUTION: a delta answer carries
   exactly `results` (rows whose uuid changed since) + `deleted`
   (kind='delete' uuids). Superseded-away rows appear as the new version
   row in `results` (uuid-stable update) — the client REPLACES by uuid,
   which is the converge. A FORGOTTEN entity (soft delete → superseded_by
   set) likewise lands as an update whose new version is invisible → the
   CLIENT cannot distinguish. This is the known soft-delete gap: pin it —
   v1 delta semantics: `results` = changed live rows, `deleted` = hard
   deletes + forgotten rows must be detected by the client comparing the
   delta's per-uuid data (a row whose new version carries superseded_by…
   the /mg response omits superseded rows entirely).
   **DECISION (make it simple): /mg query responses for delta pulls add
   `vanished: [uuid…]` = uuids with seq > since_seq whose current row is
   NOT live (superseded or deleted).** That is one extra query over the
   same change_log range and gives the client an explicit drop list —
   billy's includeDeleted semantics, factored for soft-delete. Rename
   freely during implementation; the semantic contract is: results +
   vanished + next_seq, and applying `{upsert results, drop vanished}` to
   the previous state converges to truth (given no older seq remains).
   **RATIFIED by the operator 2026-12-17 (AUQ): this design + the §5 valve
   stand as written** (vanished list derived from change_log; valve at
   >half probe total → full walk; no tombstone table, no vanished
   pagination).
4. Tests: delta correctness vs a full walk (fixture: seed, walk delta from
   0 == full answer; then mutate/amend/forget and delta from next_seq ==
   only the changes); pagination with since_seq; cross-plane (entity +
   fact); vanished for forget + hard delete + supersede; scope filtering
   still applies; legacy (no since_seq) byte-compat.

### appkit (shared home)

5. `CoreReplicaClient` gains delta refresh: `refreshDelta(sinceSeq)` (or a
   mode on `_refresh`) reusing the chunk/onChunk/timeout/retry machinery —
   per walked query: `{…baseBody, since_seq, count}` pages + accumulate
   `next_seq` + `vanished`; apply upserts through the same storage put;
   DELETE vanished replica rows (prefix-guarded like P1); summary carries
   `applied/vanished/nextSeq`. FULL walk stays the cold-start path
   (unknown/epoch-mismatched cursor, or a safety valve: if a delta's
   vanished+results exceed, say, half the probe total, fall back to a full
   walk).
6. The probe gains the change_log seq (**probe-v2 — RATIFIED by the
   operator 2026-12-17, AUQ + mid-turn correction**): the stamp becomes
   `{totals, newestUuid, maxSeq}` (per-plane `MAX(seq)` of that plane's
   change_log — one extra one-row query per probe). EVERY write (in-place
   amends included — the entity UPDATE trigger fires on data change; fact
   amends are insert+supersede) now opens a delta pull within one tick.
   The earlier "false-positive storm" objection is answered by three
   PINNED conditions:
   (a) **Empty-range fast path**: the delta handler computes the
       change_log range first; if no rows `seq > since_seq`, return
       `{results: [], vanished: [], next_seq: MAX(seq)}` WITHOUT touching
       `item`/`entity` at all (one MAX query, done).
   (b) **Cursor advances on empty deltas**: an empty delta still stamps
       `lastSeq = next_seq` (it examined every change through it) — so
       each later tick's range is only the interim writes, small and
       bounded. Existing S6 semantics: an empty apply applies nothing and
       invalidates nothing (no UI churn, no chip).
   (c) **vanished is filter-scoped**: derived within the delta's filter
       scope (tada-source uuids for the tada walk) so foreign-app uuids
       never ride the drop list.
   Known cost, accepted: importers tick every few minutes, so idle tabs
   run +1–3 short delta queries per 60 s tick per adopting app. The
   slice-B interval gates (saveData/2g/battery) bound it where it
   matters. E (SSE) remains the terminal latency fix (60 s → seconds),
   not a sensitivity fix anymore.

### tada web

7. `sessionPull`: probe match → skip (unchanged). Mismatch → if a lastSeq
   stamp exists → `refreshDelta(lastSeq)` with the SAME progressive
   apply path (chunks flow through onChunk; vanished → deletedItems/
   deletedSeries mapping like P1 + replica deletes); else full walk →
   stamp lastSeq from the full walk's `next_seq`. `walkProgress` totals
   for deltas = delta row counts (chip shows "syncing N changes" — small
   copy decision, keep 'hydrating' for full walks).

### F fold-in (notes ride-along)

8. api: `/mg` fact query response rows gain `relations:
   [{relation_type, target}]` (system_relation edges WHERE source = fact
   uuid; one batched query per page over `idx_sysrel_source`; empty list
   when none). Entities unchanged.
9. appkit `rowToRecord`: copy `row['relations']` onto the record
   (optional array on ReplicaRecord).
10. tada `snapshotsFromFacts` note linkage resolution order:
    record.relations contained_by target (importer-era, now live) →
    metadata.task_source_id matched against event facts' data.source_id
    (lane-era — today's live shape) → data.relations (legacy importer
    rows that carried it inline). Test each idiom + cross-chunk note
    arrival (the accumulated projection already handles late notes).

## Sizes / order

api (1-4) ≈ M-L; appkit (5-6) ≈ M; tada (7) ≈ S; F (8-10) ≈ S-M. One
subagent can take api+F server-side first (commit, suite, report), a
second the client side — or one agent sequentially. Do NOT skip the
delta-vs-full equivalence tests; they are the correctness keystone.

## Explicit non-goals

No SSE here (slice E). No change_log pruning. No entity-branch literal
inlining (separate follow-up). No billy adoption in this slice (it adopts
the appkit adapter after C proves out on tada).
