# Spec D v2.1 corrections — checkpoints A and B ruled (2026-12-28)

Status: pinned corrections brief. Two operator rulings on Spec D v2's
hazzy-checkpoints, plus the parent's per-relation proposal that B asked
for (marked PROPOSED — operator reviews on the next pass).

## Ruling A — direction policy (RESOLVED with review date)

"Tighten only" for now; evaluate after half a year of use (~mid-2027).
Scope may change along non-whitelisted derivation edges ONLY in the
tightening direction (toward more restricted). Loosening is not allowed
until the review says otherwise. The checkpoint becomes a dated review
note, not an open question.

## Ruling B — relation-kind (RESOLVED into a PROPOSAL)

Review the semantics of each relation; propose a STARTING SUBSET of
relations that carry scope UNCHANGED (inherit always) — the rest are
ASSUMED to potentially change scope. Related to C (subtree-inheritance
mechanics).

## Parent's per-relation semantics review → PROPOSED starting subset

Live kinds reviewed (soil.system_relation, counts live 2026-12-26):

| Relation | Rows | Semantics | Proposed |
|---|---|---|---|
| result_of | 122,181 | Action → ActionResult provenance; deterministic output of a tool invocation | **carry unchanged** |
| supersedes | 73,839 | fact correction/replacement — the successor IS the same information, corrected | **carry unchanged** |
| contained_by | 52,397 | containment (attachment in email, note in task, resource in project) — the item is PART of its container | **carry unchanged** |
| replies_to | 19,138 | email/thread replies — the conversation is one sensitivity unit; authoring a less-sensitive reply inside a sensitive thread would leak context | **carry unchanged** (judgment call — flagged) |
| reconciled_by | 2,007 | reconciliation-loop bookkeeping (annotation ↔ reconciliation) | **carry unchanged** |
| triggers | 171 | automation trigger → action linkage | **carry unchanged** |
| explained_by | 147 | explanation links (recon-lane) | **carry unchanged** |
| duplicate_of | 86 | dedupe — same bytes/content | **carry unchanged** |
| superseded_by | 42 | reverse-direction supersession (entity soft-reclass) | **carry unchanged** |
| originated_from | 266 | origin provenance (downloads from session; interpretations/summaries from sources) — THE subjective-derivation lane: an interpretation can legitimately carry a different (tightened) scope | **MAY CHANGE SCOPE** (tighten-only per A) |
| user_relation / explicit_link (core, reserved) | 4 | reserved for future user-defined relations — semantics unspecified | **MAY CHANGE SCOPE** (default-deny whitelist membership; moot while reserved) |
| (future kinds) | — | default per B: anything not whitelisted is assumed to potentially change scope | **MAY CHANGE SCOPE** |

Synthesis of the combined rule (A + B + C mechanics):
- Whitelisted edges: scope MUST carry unchanged; a child at a different
  scope across a whitelisted edge = audit conflict → Triage (as today).
- Non-whitelisted edges: the child MAY tighten scope relative to its
  parent (subjective derivation: interpretation, summary, research
  product); loosening is not allowed until the A review (~mid-2027).
- Downstream inheritance: from each change point, the new scope continues
  until the next permitted change (C).
- The originated_from lane matches the operator's own example (unscoped
  doc → project-restricted interpretation) and the lived pattern (retreat
  chain: source Personal → some interpretations NYJC/unscoped WOULD have
  been legitimate under this rule; the 12-27/28 mint's pointer-avoidance
  was correct only under the OLD uniformity audit).

Feeds W10: the relations-placement matrix formalizes this subset as its
scope column; new relation kinds enter as may-change by default and must
be explicitly whitelisted after semantics review.

## v2.1 build notes

- §2a checkpoint A → RULING (tighten-only; review ~mid-2027); checkpoint
  B → RESOLVED INTO THE PROPOSED SUBSET (table above), with ONE new
  checkpoint: "confirm the starting subset (operator, next pass)".
- §2 vocabulary + P-rules: integrate the combined rule (whitelist = must
  inherit; non-whitelist = may tighten; downstream inheritance; audit
  conflict definition updated accordingly). The provenance.py
  contradiction block stays (the audit revision must implement the
  whitelist).
- hazzy-checkpoint count: 9 → 8 (A resolved-with-date; B collapsed into
  the subset-confirmation checkpoint). Keep all other checkpoints.
- Status header: add "v2.1 (2026-12-28): checkpoints A/B ruled —
  tighten-only (review ~mid-2027) + proposed unchanged-scope relation
  subset (10 kinds unchanged; originated_from + user-defined may
  change)".
- MD + HTML lockstep as before.
