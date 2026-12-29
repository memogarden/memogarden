# Spec A — recon-Note fix lane (W1): the Q5 work order

**Status: LANDED — fix deployed 2026-12-28 (merge `562bc6c`), gate +
backport applied 2026-12-29 (147 facts minted / 149 entities retired /
2 orphans superseded); see "Landed" below. RATIFIED SPEC — operator
ratification 2026-12-28 (reviewed); ratified from the 2026-12-27/28
discussion (27/27 rulings + 2026-12-28 clarifications); living
document, update as items ship; provenance: discussion doc v2.3 + the
8-node annotated-export chain (artifacts a3a36b08…5cb8b94a).**

| Field | Value |
|---|---|
| Spec id | spec-A-recon-note-fix |
| Roadmap item | W1 (recon-Note fix lane) — bug fix, operator-ordered |
| Proposed timing | Immediate — first lane (Q5 work order, 2026-12-27) |
| Status | LANDED 2026-12-28 → 12-29 (fix deployed; gate fired; backport applied) |
| Pair | `spec-A-recon-note-fix.md` + `.html` (this pair, MD+HTML lockstep) |

## Goal

Execute the Q5 work order: the nightly reconciliation automation's
annotations are wrong per the Q5 ruling — the recon loop minted Note
ENTITIES where the notes' design puts content-carrier annotations in Note
FACTS contained_by their parent. The lane:

1. **Fix** the automation to mint Note FACTS (soil `create_fact`,
   `_type="Note"`) with a `contained_by` system_relation to the reconciled
   transaction — NOT core entities.
2. **Verify** one nightly run observed end-to-end, plus fact counts.
3. **Backport** the 149 existing Note entities to Note facts.
4. **Retire** all Note entities and the Note entity schema row.
5. **Refresh** the discussion doc §1.3 / diagram D2 counts (cross-repo
   pointer edit; BUILDER-R's roadmap carries the living-protocol refresh).

**Premises CORRECTED 2026-12-28** (live verification; recorded as a
dated correction, not a silent rewrite — overrides the 12-27
investigation reading quoted in Ruling refs below; the Goal wording
above predates the corrections and is kept for the design journey):
the 149 Note entities are ALL stmt.explain outputs; 147 of 149 carry
`explained_by` edges whose targets encode artifact + row (the 12-27
"NONE carry any relation" reading was WRONG); the 2 orphans are the
Lazada pair (their edges were deleted by stmt.unexplain on
2026-12-11). Only 3/147 explained rows are also reconciled, so
parenting notes to "the reconciled transaction" was unexecutable —
the operator ruling is ARTIFACT PARENTING uniform (`contained_by` →
the statement Artifact). "Note entity schema row" never existed (Note
was never in BASELINE_ENTITY_TYPES; the old verb handler bypassed the
schema).

## Ruling refs

- **Q5 ruling (2026-12-27, round 2, recorded inline in the discussion doc):**
  "Yes to both: Note = facts contained_by parent; document the two tombstones
  side by side."
- **Q5 work order (2026-12-27):** "The nightly recon automation minting Note
  ENTITIES is wrong per this ruling — treat as a bug. Fix the automation to
  create Note FACTS (contained_by the reconciled transaction), verify a
  nightly run, then backport the 149 existing Note entities to facts, retire
  all Note entities and the Note entity schema. Status: fix lane queued
  (fresh session); recon automation = the 'Daily reconciliation run'
  automation (owner session, prompt-driven against `~/memogarden`)."
- **Q24 ruling (round 2):** "Migrate — superseded by the stronger Q5 work
  order above."
- **Q5 agent investigation (2026-12-27, recorded inline):** the 149 live Note
  entities are reconciliation-loop annotations: text-only `{text, scopes}`
  payloads, created 2026-12-09 → 2026-12-16 (the nightly recon loop's F1–F5
  period), ALL Finances-scoped, and NONE carry any relation — free-floating
  explanatory notes about reconciliations (e.g. "Lazada refund 145.36 …
  offsets the 2026-10-16 order … per operator"). The recon automation minted
  them; the operator never minted them by hand.
- **CORRECTION (2026-12-28, live verification — supersedes the relation
  reading of the Q5 investigation above; dated correction, not a silent
  rewrite):** 147 of the 149 entities DO carry relations — `explained_by`
  edges whose targets encode artifact + row (statement + statement-row
  address); the 2 orphans are the Lazada pair (edges deleted by
  stmt.unexplain 2026-12-11). Only 3/147 explained rows are also
  reconciled → "contained_by the reconciled transaction" was
  unexecutable; operator ruling 2026-12-28 = ARTIFACT PARENTING uniform.
  "Note entity schema row" never existed (Note was never in
  BASELINE_ENTITY_TYPES).
- **A2 (discussion §1.5):** "Note" carries three roles — fact type, entity
  type, base type extended by Email and Message (`schemas/email.yaml`). The
  Q5 ruling settles the content-carrier role: Note FACTS contained_by their
  parent; future annotation types extend there.
- **Counts (pinned live-DB inventory, 2026-12-26):** Note fact 881 · Note
  entity 149 · Transaction entity 19,157 · `reconciled_by` edges 2,007 ·
  `contained_by` edges 52,397. Counts refresh post-backport (living
  protocol).
- **Supersession chain (faithful record):** Q24's ruling ("Migrate —
  superseded by the stronger Q5 work order above") folded the migrate-or-keep
  question into the Q5 work order; the lane is therefore a bug fix, not a
  refactor choice.

## Design

### 1. The fix (automation)

The "Daily reconciliation run" automation is prompt-driven from its owner
session against `~/memogarden` (per the work order status line). The fix
changes how the loop records reconciliation annotations:

- **Storage:** soil facts via `soil.create_fact` (computes `integrity_hash`
  on write — INGEST-RECIPE.md verified-imports pattern), `_type="Note"`,
  `fidelity="full"`. Grounded in the PRD Note fact fields
  (`plan/memogarden_prd_v0_11_0.md` §Facts and Entities → Note: "General-purpose
  text fact with optional title and summary. Key fields: `description`,
  `summary`, `title`") — the recon notes' text maps to `data.description`
  (title/summary stay empty unless the run has them).
- **Timestamps:** `realized_at` = the run's write moment (system time);
  `canonical_at` = the note's authoring moment (same, for fresh annotations —
  the run authors the note as it reconciles).
- **Relation:** a `contained_by` system_relation from the Note fact to the
  reconciled Transaction entity — the notes' design edge for content-carrier
  annotations (schema-explainer §4, Note row: "prose rides Note facts
  contained_by their parent"; live precedent: 52,397 contained_by edges).
  NOT a core entity, and no entity is created for the annotation.
  (CORRECTED 2026-12-28, operator ruling: the `contained_by` edge targets
  the statement ARTIFACT — artifact-parent uniform — not the reconciled
  Transaction; see Premises + Landed.)
- **Scopes:** fact `metadata.scopes` as a JSON array of plain scope uuids
  (INGEST-RECIPE §Scope pattern). The note joins the transaction's provenance
  tree, and scope uniformity across a provenance chain is REQUIRED
  (`api/provenance.py:10-17` — conflicted trees are marked incomplete and
  re-queue origins to Triage), so the note's scope stamp must match the
  transaction tree's effective scope (for fresh annotations: inherit the
  transaction's scopes at mint time).
- **Mechanics of the fix:** the automation is prompt-driven, so the fix is a
  prompt/procedure change in the automation's definition (and, if the run
  invokes helper scripts, the helper's write path). Mint-once hygiene applies
  (INGEST-RECIPE gotchas): never reuse an existing fact uuid; keep write
  transactions short; no parallel chains for the same annotation.

### 2. Verify the fix (one nightly run observed)

Observe one full nightly run end-to-end before any backport:

- every annotation the run produces appears as a `soil_` Note FACT with a
  `contained_by` edge to the reconciled Transaction;
- zero new Note ENTITIES minted (the entity-type count for Note must not
  grow);
- the new facts carry `integrity_hash` (computed by `create_fact`) and the
  transaction tree's scope.

### 3. Backport (149 entities → facts)

One-shot migration script (INGEST-RECIPE hygiene: read-only pre-checks,
short write transactions, mint-once, verify after):

- For each of the 149 live Note entities: mint a Note FACT with
  `data.description` = the entity's text payload; `realized_at` = migration
  run time; `canonical_at` = the entity's `created_at` (proposal — preserves
  the note's authoring moment in user-believed time, consistent with the
  two-timestamp semantics).
- Attach the `contained_by` edge to the resolved transaction. **Resolution is
  the lane's first design decision — see Open item 1. It is NOT solved by
  this spec and must be designed and agreed before the backport runs.**
  (RESOLVED 2026-12-28: live verification showed 147/149 entities carry
  `explained_by` edges whose targets encode artifact + row — resolution
  came free from the edges; operator ruled ARTIFACT PARENTING uniform:
  `contained_by` → the statement Artifact; the 2 orphans superseded
  WITHOUT minting. See Landed.)
- Scope stamp per Open item 2 (recommendation: Finances, inherited from the
  transactions).
- Retire each source entity after its fact is verified: supersession against
  a fresh Tombstone — the system's standard soft-delete mechanism (the
  `/mg forget` mechanism; `provider_runtime._retire_entity` and task.yaml
  RESOLUTION both use it), which keeps the audit trail and leaves the
  superseded rows queryable via `superseded_by`. (Proposal — the work order
  says "retire"; supersession is the established mechanism and matches the
  Q5 ruling's second half: document the two tombstone mechanisms side by
  side. A hard DELETE is NOT proposed — facts are immutable and entities
  soft-delete by supersession.)

### 4. Retire the type

- After the backport verifies: zero live Note entity rows (`superseded_by`
  set on all 149). The retirement is annotated in the discussion doc's
  §1.3/D2/§1.7 notes (which already carry the retirement-order annotation as
  of v2.3).
- Remove the Note entity schema row (entity type whitelist/schema registry)
  so no lane can mint Note entities going forward. (RESOLVED as a no-op
  2026-12-28: the Note entity schema row never existed — Note was never in
  BASELINE_ENTITY_TYPES; the old verb handler bypassed the schema. Nothing
  to remove.)
- Guard window: watch the following nightly runs — no new Note entities may
  appear (the automation fix from step 1 is what makes this hold).
  (SUPERSEDED 2026-12-29: the nightly recon automation was RETIRED —
  `automation-77826895` deleted, recon runs on-demand from now on; the
  guard window is superseded by that retirement. See Landed.)

### 5. Doc refresh (cross-repo pointer)

- Discussion doc §1.3 text, diagram D2, and §1.7 table refresh with
  post-migration counts (Note fact 881 + backported count; entity side
  retired), per the annotations already in v2.3 ("counts as of 2026-12-26;
  refresh post-backport"). BUILDER-R's roadmap living protocol carries the
  refresh duty; this lane hands it the verified counts.

## Open items

1. **OPEN — transaction resolution for the 149 relation-less entities (the
   lane's first design decision).** The entities carry NO relations, so
   "which transaction each note annotates" is not stored anywhere. Candidate
   resolution inputs, per the pinned evidence:
   - the notes' short-id text references (`lgs:`/`t7b:` style) embedded in
     the note text (the Q5 investigation found the notes are free-floating
     explanatory notes about reconciliations, e.g. "Lazada refund 145.36 …
     offsets the 2026-10-16 order … per operator");
   - `reconciled_by` edges (2,007 live) as the candidate transaction set per
     note's subject matter;
   - `created_at` proximity (entities created 2026-12-09 → 2026-12-16, the
     nightly loop's F1–F5 period) as a tiebreaker.
   Weigh these at a design session; the backport must not run until the
   resolution rule is agreed and spot-checked against a sample of notes.
   Do not pretend this is solved — a wrong edge mints a wrong provenance
   tree (and RFC-017's audit would then propagate the error).
   **RESOLVED 2026-12-28:** the premise above ("carry NO relations",
   "relation-less") was the WRONG 12-27 reading, kept for the record —
   live verification showed 147/149 entities carry `explained_by` edges
   whose targets encode artifact + row, so resolution came free from the
   edges; the operator ruling is ARTIFACT PARENTING uniform
   (`contained_by` → the statement Artifact); the 2 orphans (Lazada pair)
   superseded WITHOUT minting. See Landed.
2. **OPEN — scope-stamp choice for the backported facts.**
   Recommendation: **Finances** (inherited from the transactions the notes
   annotate). The pinned investigation found all 149 entities ALL
   Finances-scoped, so Finances is the continuity-preserving choice; the
   design session confirms. **RESOLVED 2026-12-28→29:** the backport
   carried each entity's scopes onto the fact's `metadata.scopes`
   (spot-reads confirm scopes carried). See Landed.

## Verify

- **Fix gate:** one nightly run observed end-to-end (step 2 above) — Note
  facts + contained_by edges present; zero new Note entities. (EXECUTED
  2026-12-29: the fired run was a STEP-0 no-op — vacuous on new-annotation
  observation; the structural pre-checks 149/147/2 served as the gate.
  See Landed.)
- **Backport gate:** 149/149 entities retired (`superseded_by` set); 149 Note
  facts minted; spot-read a sample (short-id text reference present in
  `description`; scope stamp matches the transaction's tree; contained_by
  edge points at the resolved transaction). Verify queries run read-only at
  migration time — this spec runs NO DB access itself; all counts cited are
  the pinned 2026-12-26 inventory until the lane's own verify step refreshes
  them. (EXECUTED 2026-12-29, ALL PASS — with the ruling-b amendment: 147
  facts minted, not 149 — the 2 orphans superseded WITHOUT minting; retired
  149; failures 0. See Landed.)
- **Integrity gate:** `integrity_hash` present on every new fact; an RFC-017
  scope-uniformity walk over the affected trees reports no new
  conflicted/incomplete origins.
- **Retirement gate:** `SELECT count(*) FROM entity WHERE type='Note' AND
  superseded_by IS NULL` → 0 (run by the lane at migration time); Note
  schema row removed from the entity-type registry; the automation's next
  runs mint no Note entities. (EXECUTED 2026-12-29: 0 live Note entities —
  149 EntityDelta retirement facts; the schema-row step resolved as a no-op
  (row never existed); the automation itself was retired 2026-12-29, so
  "next runs" no longer exist. See Landed.)
- **Doc gate:** discussion doc §1.3/D2/§1.7 refreshed with the post-migration
  counts; roadmap W1 status → landed. (EXECUTED 2026-12-29: discussion doc
  §1.3/D2/§1.7 refreshed + Q5 correction note recorded; roadmap W1 →
  LANDED.)

## Landed — completion record (2026-12-28 → 12-29)

- **Fix deployed 2026-12-28:** api `feat/recon-note-facts` ff-merged
  `562bc6c` and pushed; `memogarden.service` restarted ~19:05; api suite
  1565 green. `handle_stmt_explain` now mints a soil Note FACT
  (`data.description`, `metadata.scopes`, source `stmt-explain`) +
  `explained_by` + `contained_by` (→ the statement Artifact) in ONE soil
  txn; zero core entities. Re-explain semantics per ruling (c) below;
  `stmt.unexplain` unchanged.
- **Premises corrected 2026-12-28** (dated correction — overrides the
  12-27 investigation reading): the 149 Note entities are ALL stmt.explain
  outputs; 147 of 149 carry `explained_by` edges whose targets encode
  artifact + row (the 12-27 "no relations" reading was WRONG); the 2
  orphans are the Lazada pair (edges deleted by `stmt.unexplain`
  2026-12-11). Only 3/147 explained rows are also reconciled, so parenting
  notes to "the reconciled transaction" was unexecutable — the operator
  ruling is ARTIFACT PARENTING uniform (`contained_by` → the statement
  Artifact). "Note entity schema row" never existed.
- **4 operator AUQ rulings 2026-12-28 (binding):** (a) artifact-parent
  uniform for the backport; (b) the 2 Lazada orphans superseded WITHOUT
  minting (content disproved); (c) re-explain semantics = same text →
  no-op, changed text → supersede old fact + mint new + retarget the
  single edge; (d) deploy 12-28 with that night's run as the live gate.
- **Gate executed 2026-12-29 (vacuous on new-annotation observation;
  structural pre-checks served):** the scheduled 05:00 nightly run was
  MISSED (machine asleep, `computer_asleep_or_app_not_running`); the
  operator ordered a manual fire + retirement of the automation. The
  manual fire rode the scheduler itself (day-pinned one-shot cron bump),
  dispatched 07:47 +08, succeeded 07:49 as a STEP-0 NO-OP (no pending
  statements → zero new annotations) — the gate was therefore VACUOUS on
  new-annotation observation and the structural pre-checks (149/147/2)
  served as the gate. `automation-77826895` (the nightly recon automation)
  was then DELETED — the operator retired the nightly schedule (recurring
  missed runs on a sleeping machine); recon runs are on-demand from now
  on. The planned "guard window" (a subsequent nightly run minting zero
  Note entities) is SUPERSEDED by that retirement.
- **Backport applied 2026-12-29 ~08:00** (`scripts/backport_recon_note_facts.py
  --apply`; dry-by-default, journal + resume): totals minted=147
  retargeted=147 retired=149 orphans-retired=2 failures=0. In-script
  post-verify ALL PASS: 149/149 Note entities superseded; 147 live
  backport facts (`metadata.source` = `stmt-explain-backport`); ZERO
  entity-sourced `explained_by` edges remain; 147 `contained_by`
  fact→artifact edges; 3 spot-reads PASS (description preserved, scopes
  carried, edge target = original row address). Independent checks: 149
  EntityDelta retirement facts; journal 296 lines (=147+149); 0 live
  (non-superseded) Note entities.
- **Post-backport state:** no live Note ENTITIES exist; explanations live
  as soil Note facts parented to their statement Artifacts. The verb's
  positive live observation (an actual new annotation minting a fact)
  awaits the next real explain (none pending 2026-12-29).

## Rollback-or-revert note

- The backport is additive and soft: facts are immutable and the source
  entities survive as superseded rows, so reverting = stop using the new
  facts and un-supersede nothing (un-supersession is not a supported
  operation — treat any post-verify problem as a new corrective lane, never
  a delete).
- The schema-row removal is the only destructive step — do it LAST, after the
  retirement gate passes.
- The automation prompt change is reversible by restoring the previous
  prompt; keep the diff small so the restore is trivial.
