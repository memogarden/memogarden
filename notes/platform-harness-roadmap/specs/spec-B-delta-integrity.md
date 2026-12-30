# Spec B — delta-integrity lane (W2): handle_edit EntityDelta + conversation.fold() defect

**Status: LANDED 12-30 (api `4fc818b` / system `69aaddf`, merges api
`2ad7002` / system `6515263`; suites 1680 + 404 parent-rerun; live check
on scratch file-backed DBs; PROD DEPLOY PENDING operator-authorized
restart). RATIFIED SPEC — operator ratification 2026-12-28 (at a glance);
ratified from the 2026-12-27/28 discussion (27/27 rulings + 2026-12-28
clarifications); living document, update as items ship; provenance:
discussion doc v2.3 + the 8-node annotated-export chain (artifacts
a3a36b08…5cb8b94a).**

| Field | Value |
|---|---|
| Spec id | spec-B-delta-integrity |
| Roadmap item | W2 (delta-integrity lane) — Q3 ruling + recon finding |
| Proposed timing | January, alongside W1's repo proximity (roadmap W2) |
| Status | landed 12-30 |
| Pair | `spec-B-delta-integrity.md` + `.html` (this pair, MD+HTML lockstep) |
| Pair | `spec-B-delta-integrity.md` + `.html` (this pair, MD+HTML lockstep) |

## Goal

Close the two audit-integrity holes so every entity mutation audits as the
PRD promises (the KEY LOOP: every Entity mutation writes an EntityDelta fact
back into Soil):

1. **handle_edit emits EntityDelta** — agent-side entity edits via the
   Semantic API currently write no EntityDelta fact while provider-path
   edits do (gap G3); restore the PRD promise.
2. **conversation.fold() stops bypassing the hash chain** — the live fold
   operation writes a bare UPDATE with no hash/version refresh and no
   EntityDelta (recon finding, G3-class live defect).
3. **Tests for both**, and the RFC-017 audit interaction noted (deltas make
   trees complete).

## Ruling refs

- **Q3 ruling (round 1, ratified; discussion §1.4 G3):** fix handle_edit to
  emit EntityDelta. The gap as stated in the discussion doc: "Agent-side
  entity edits (handle_edit) write no EntityDelta fact, while provider-path
  edits do. This contradicts the PRD's promise that all Entity mutations
  create EntityDelta facts."
- **PRD (`plan/memogarden_prd_v0_11_0.md` §Facts and Entities → Entity):**
  "All Entity mutations create `EntityDelta` Facts in Soil"; hash chain
  properties — "Enables full history reconstruction", "Tamper detection";
  EntityDelta — "EntityDeltas appear in timeline; Entities do not"; the
  PRD's own `update_entity` example ends with
  `create_entity_delta(uuid, new_hash, current.hash, new_data)`.
- **Recon A finding (recon-t3-t6-sessions.md §2.1):** `fold()` (lines
  62–139) "writes `UPDATE entity SET data=?, updated_at=?` directly (lines
  128–133) — it does not update `hash`/`version` and writes no EntityDelta
  fact, i.e. the same edit-delta hole the discussion doc names as G3, plus
  a stale hash in the entity chain."
- **Recon B schema implication (recon-t1-t2-t4-zcode.md, item 2):** "whatever
  is chosen, `conversation.fold()`'s hash/EntityDelta bypass … is a live
  defect to fix independently" — the fold fix does NOT wait on (and does not
  pre-empt) the T6 session-schema decision.
- **Roadmap W2:** ratifies the fix ("handle_edit emits EntityDelta — mirror
  provider_runtime diff shape; PRD promise restored"); proposed January,
  alongside W1's repo proximity. The canonical round-1 ruling text lives in
  the annotated-export chain (artifacts a3a36b08…5cb8b94a).

## Design

### 1. handle_edit → EntityDelta

- **Current path (cited):** `api/handlers/core.py` `handle_edit` (line 292)
  → `core.entity.update_data` (`memogarden-system/system/core/entity.py`,
  line 281) → `update_hash` — so the hash chain IS maintained on this path
  (data updated, `hash`/`previous_hash`/`version` refreshed), but NO
  EntityDelta fact is written. The omission is recorded in code:
  `api/entity_delta.py` module docstring — "the delta shape is the
  provider_runtime upsert machinery's generic field-diff (ops.changed =
  {field: {from, to}}) — verbs mirror it (the 12-12 precedent; handle_edit
  writes NO delta)".
- **The shape to mirror (provider_runtime upsert machinery,
  `api/provider_runtime.py`, delta write at ~740–780):**
  - `changed = {field: {"from": stored, "to": value}}` computed over the
    merged field set (only fields whose value changed);
  - empty `changed` → no-op, no delta (the "noop" early return);
  - EntityDelta fact data: `entity_uuid` (core_-prefixed, per the
    entitydelta schema), `entity_id` (plain — the RFC-008 orphan checker
    reads `data.entity_id`), `entity_type`, `commit` (new hash), `parent`
    (previous hash), `ops: {"changed": changed}`;
  - metadata carries the lane stamp the recursion guards read
    (`metadata.source`; `metadata.lane` names the lane — entity_delta.py,
    memo §7 step 5).
- **Fix:** after the data write + hash refresh in handle_edit, emit the
  EntityDelta with the shape above. Proposal: reuse/extend
  `entity_delta.record_verb_write` (the shared EntityDelta + Action fact
  writer the notification/trigger verb family already uses) rather than a
  third writer; its contract — called only when something changed — matches
  the no-op early-return rule.
- **set/unset mapping:** `set` fields appear as `{from: old|None, to: new}`;
  `unset` fields as `{from: old, to: None}` (to = null) — same
  representation the provider diff uses.
- **Transaction discipline (the load-bearing constraint):** the EntityDelta
  is STATE AUDIT, not attribution. handle_edit's `with_audit` Action facts
  deliberately ride a separate immediate-commit context ("the audit trail is
  best-effort and never rides the caller's state transaction" — handlers/core.py).
  The EntityDelta must NOT be best-effort: it must land in the SAME
  `write_txn` as the entity write, including when a bulk caller passes its
  session (handle_edit's `core=` parameter — "one session, one commit"). The
  provider path tolerates a lost delta only because upserts replay
  (provider_runtime comment: "commits can lose an EntityDelta (recovered on
  the next upsert) but must never orphan one"); the API lane has no replay,
  so same-transaction is the only safe discipline.
- **Attribution stays as-is:** the RFC-010 Action fact pair (actor/operation)
  continues via with_audit; the delta adds the state-audit half the KEY LOOP
  requires.

### 2. conversation.fold() fix

- **Defect (cited):** `memogarden-system/system/core/conversation.py`,
  `fold()` lines 62–139; the write at lines 128–133 is
  `UPDATE entity SET data = ?, updated_at = ? WHERE uuid = ?` — no
  `hash`/`previous_hash`/`version` update (stale hash in the entity chain)
  and no EntityDelta fact. G3-class: the mutation is invisible to the delta
  stream, and "timelines show deltas, not entities" (PRD) — folded
  ConversationLogs currently vanish from mutation history.
- **Fix:** route the fold write through the same machinery as (1):
  compute `changed` (`summary: {from, to}`, `collapsed: {from, to}` — from
  values read from the pre-fold data), refresh hash/version
  (`update_data` → `update_hash`, or the explicit hash/version UPDATE the
  update_hash method performs), then emit the EntityDelta (commit/parent
  hashes + `ops.changed`) inside the same transaction. Keep the `FoldResult`
  contract (`log_uuid`, `summary`, `collapsed`) and the RFC-005 semantics
  (branch stays appendable; summary object with content/author/timestamp/
  optional fragment_ids) unchanged.
- **Independence:** this fix lands regardless of the T6 session-schema
  outcome (recon B implication 2); the Fold storage-shape question for MASH
  (ConversationLog fold ops vs a new shape) remains open in Spec C and is
  NOT decided here.

### 3. Tests

- **handle_edit:** exactly one EntityDelta per state-changing edit; `commit`
  == the entity's new hash, `parent` == the previous hash; `ops.changed`
  matches the set/unset fields exactly (including `to: null` for unsets);
  no delta on a no-op edit; no delta on governance denials
  (IDENTITY_ENTITY_TYPES guard; Scope operator-governance gate) — denied
  edits change nothing and must write nothing; bulk caller (passed session):
  delta commits with the caller's transaction, not before it.
- **fold():** hash chain verified after fold (new hash, previous_hash
  linkage, version bump); EntityDelta present with matching commit/parent;
  `FoldResult` unchanged; `ResourceNotFound` and empty-summary
  (`ValueError`) paths unchanged and delta-free.
- **Chain integrity:** recompute the hash chain for an entity that was
  edited then folded (the PRD's tamper-detection property) — reconstruction
  from the EntityDelta stream in Soil must match the entity's version
  history.

### 4. RFC-017 audit interaction

- The provenance walk (`api/provenance.py`) collapses relation endpoints to
  live versions and audits scope uniformity over the classification
  universe; mutation history, however, is reconstructable only from the
  EntityDelta stream. With G3 closed, entity mutations (edits and folds)
  become fully audited in the immutable layer — the delta stream is
  complete, and downstream timelines/audits see every mutation. No RFC-017
  mechanism change is required by this spec; the note is recorded so the
  rules-doc lane (Spec D/W11) can rely on delta completeness.

## Open items

None at design level — the ratification pins both fixes and the delta shape
(provider_runtime diff). Two implementation-naming choices are left to the
implementer and are NOT open design decisions: (a) the `metadata.source` /
`metadata.lane` stamp values for the handle_edit lane (recursion guards read
`metadata.source`; follow the entity_delta.py memo §7 step 5 convention);
(b) whether fold's delta goes through `record_verb_write` or a direct
writer with the identical shape.

## Verify

- `./memogarden-api/run_tests.sh` and `./memogarden-system/run_tests.sh`
  green, including the new tests (§3).
- Live check (post-deploy, read-only): one Semantic API edit → exactly one
  EntityDelta fact in soil with `commit`/`parent` matching the entity's
  hash transition and `ops.changed` matching the edited fields; one
  `conversation.fold` → entity hash/version refreshed + EntityDelta present.
- Chain audit on a sample: recomputed chains pass (no stale-hash entities on
  the affected types).
- Doc echo: the `api/entity_delta.py` docstring's "handle_edit writes NO
  delta" note is updated when the fix lands (the code comment is the record
  the next reader trusts).
- Roadmap W2 status → landed.

## Rollback-or-revert note

- Emitted deltas are additive immutable facts; reverting the emission code
  stops future deltas but never deletes existing ones (the fossilization
  ladder, not deletion, is the only content-removal mechanism).
- The fold fix restores intended behaviour; reverting it would re-open the
  defect — acceptable only as a temporary emergency revert, flagged in the
  roadmap (status note) if ever done.
- No data migration is involved; hash chains are never rewritten by this
  lane.
