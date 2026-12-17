# SPEC — fix slice: lane completion translation (retire effect + series end stamp + freeze lift)

Staged 2026-12-17 morning. Ratified by operator AUQ (repair-now ✓, lift the
TickTick freeze ✓, build after C lands ✓). Diagnosis is LIVE-CONFIRMED —
see `repair-20261217/repair-log.md` (same dir; the data repair is DONE, so
this slice is prevention-only, no data migration needed).
**BUILD TRIGGERED 2026-12-17 ~13:15 — the operator re-hit it live on the
phone** ("Set up Christmas tree" done at 13:04 → resurrected in AFLOAT;
repaired via /mg forget, routine now). C has LANDED (tada `f28ae11` →
`90d4c06`): the line refs below are from the PRE-C tree and are STALE for
session-lane.ts (the delta flow wrapped around them) — locate by FUNCTION
name (`translateMutation`, `taskPayload`, `recurrencePayload` in
session-lane.ts; `entityToTemplate`/`entityToItem` in mg.ts, which now
also carry the kind gate). mg.ts's source_status mapping spot is the
projection-side seam this slice adds.

## The defect (one line per gap)

Completions and series-ends made in the companion never reach Core in
Core's own grammar, so every convergence walk resurrects them:

1. **Done/cancelled items**: tada marks completion with `completedAt`
   (core/commands/items.ts handleDone — status stays `confirmed`); Core's
   Task grammar ends by CONVERSION — "retire the entity, the fact carries
   the memory; a Task never records that anything happened"
   (schemas/types/entities/task.schema.json description, verbatim). The
   lane's `done` translation (session-lane.ts `translateMutation` →
   `pushEntityEffect` → `taskPayload`) drains an AMEND instead: payload
   carries `status: item.status ?? 'confirmed'` (i.e. open) and never any
   completion marker → Core entities stay live-open → resurrected by every
   walk. Live-confirmed 2026-12-17 (entities amended at completion time,
   refs.tada backfilled by the adopt path, status confirmed).
2. **Series end**: Recurrence ends by STAMPING — `source_status: 'ended'`
   (recurrence.schema.json description: "a Recurrence DOES carry it; its
   lifecycle ends by stamping, unlike Task, which ends by conversion").
   `recurrencePayload` omits status entirely → an end never drains. Plus
   @tada/core `handleCancel` hard-REJECTS cancelling series whose item
   source is 'ticktick' (mg.ts maps `metadata.tada_source === 'ticktick'`
   → item.source) — a pre-flip rule whose master (the TickTick lane)
   died at the flip.
3. **Cancelled plain items** (not series): `handleCancel` sets
   `status: 'cancelled'` on the Item and the lane drains it via
   taskPayload — but the Task schema enum admits only confirmed|tentative
   ("no completed/cancelled here: those are conversions"). Same retire
   treatment as done: cancelled occurrence/item → retire + the cancelled
   fact pair (the fact pair already drains today).

## Ratified design

### A. Drain vocabulary gains `retire` (api + appkit + lane)

- **api** (`api/handlers/drain.py`): new effect record kind `retire` —
  resolves its target exactly like an amend (refs → replicaUuid → global
  uuid → native-uid ADOPT with the ambiguity-reject rule), then performs
  the FORGET mechanics on the resolved entity: create Tombstone +
  `core.entity.supersede(entity_id, tombstone_id)` (handle_forget's exact
  writes, core.py:541-542). Idempotent replay: retiring an already-
  superseded row = no-op success. Scopes gates mirror forget's. Tests:
  retire by refs / by global uuid / by native-uid adopt; idempotent
  replay; scoped-entity authority; retire + fact-pair in one batch
  (topo-order: retire after the fact pair lands, or order-independent —
  argue in code).
- **appkit**: `buildRetireEffect(appId, {type, clientRef?, targetGlobalUuid?,
  replicaUuid?})` mirroring buildEditEffect's addressing triple.
- **tada lane** (`translateMutation`):
  - op `done` → RETIRE effect for result.item.uid (+ the existing fact
    pair). No entity amend.
  - op `cancel` (plain item) → RETIRE effect + the existing cancelled
    fact pair. No amend.
  - op `cancel` on a TEMPLATE → amend with `source_status: 'ended'` (see
    B), no retire (templates end by stamping).
- **Projection**: ZERO changes — superseded rows drop from
  include_superseded=False queries; P1 deletion reconciliation removes
  them from replicas; AFLOAT loses the float; the day view renders from
  facts. mg.ts's documented completedAt drop stays (grammar-faithful).

### B. Series end drains the stamp (lane only)

`recurrencePayload` gains `source_status: template.status === 'cancelled'
? 'ended' : undefined` (undefined = key omitted — never write
source_status on a live template). Projection side: `entityToItem`
maps `data.source_status === 'ended'` → `status: 'cancelled'` (one line;
runs for both Task and Recurrence rows — harmless for Tasks, which never
carry it). Note the REPAIR already stamped both live series
(cancelled + ended), so the projection reads them today; this change
makes the LANE's future ends drain canonically.

### C. Lift the TickTick freeze (operator-ratified)

@tada/core `handleCancel` (items.ts:175-179) and `handleEdit` +
`adoptable` carry `item.source === 'ticktick'` master-freeze guards.
Ruling: TickTick-origin rows are tada-mastered in the Core era (TickTick
sync is dormant — Electron app not running since the flip). Remove the
freeze from handleCancel (series end) — the narrow guard the operator
hit. handleEdit/adoptable freezes: lift too? DECISION: lift ALL THREE
uniformly (one semantic: TickTick-origin rows are tada-mastered now;
argue in the commit; keep `item.source` provenance untouched — it is
metadata, not a gate). Electron shares @tada/core — the dormant
Electron TickTick lane would also lose the freeze; acceptable under the
ruling (document in the commit message).

### D. Follow-up (tracked, not this slice): create-side adoption

Lane CREATEs mint even when an importer-era entity holds the same native
uid → duplicate twins (the laundry-detergent pair, retired in the
repair). Mirror the amend-side adopt: drain CREATE resolution falls back
to `_find_adoptable_entity` (type-filtered source-id lookup) and adopts
instead of minting. Needs care: creates carry client-minted uids — the
adopt must re-key the client row to the adopted global (the outbox
feedback path already re-keys on mint; extend it to adopt). Track as the
fix slice's follow-up commit or its own slice — builder's judgment, flag
in the report.

## Test requirements

- api drain: retire tests per A (real Flask + real DBs, house no-mocks).
- appkit: retire effect builds + outbox replays a retired effect
  idempotently.
- lane: done → retire+fact (NO amend), cancel item → retire+fact, series
  cancel → source_status amend; the walk after a done converges the float
  GONE (the resurrection regression, pinned end-to-end: real walker →
  sessionPull → AFLOAT projection excludes the done float).
- core: series-end on a ticktick-marked template now succeeds.
- Suites: api 1446+ / appkit 123+ / web 492+ baselines.

## Sequencing

AFTER slice C's client side lands (session-lane.ts + mg.ts are shared
files; C worktree `~/.wt/tada/p4-delta` is mid-flight). Build in a fresh
worktree off the post-C main. api side (A) is independent of C-client and
may start anytime in the api repo — but bundling keeps one review.
