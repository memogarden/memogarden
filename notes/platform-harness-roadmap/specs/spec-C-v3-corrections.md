# Spec C v3 + Spec D v2.2 corrections — operator review round 2 (2026-12-28)

Status: pinned corrections brief. Six operator points; Agent-schema
evidence parent-verified live (core.db, 4 Agent rows queried 2026-12-28).

## C1 — Agent schema: the live shape IS sufficient for v1 (verified)

Operator: "memogarden already has an Agent schema. Is it sufficient?"

EVIDENCE: 4 live Agent entities, uniform shape `{label, owner,
description?}` — owner = the operator principal (b5e8aed3…). Instances:
js-xiaomi-zcode, readly, control, tada-importer-lane. No group_id, no
derived_from.

ANSWER: **Yes — sufficient for v1 as the identity anchor.** Team
membership (Q10: teams = entities with membership edges to Agent
entities) attaches to these; the per-agent harness-internal config
(model binding, tool endowment, quotas) is MACH-internal state keyed by
agent uuid (per the internal-schemas ruling, C4 below) — it does not
need memogarden fields. Extension path stays open: Agent data is an
open dict; if memogarden-side needs capability stamps later, fields add
via update_data. v2 text states the live shape + this sufficiency
finding.

## C2 — Doctrine = Artifact type + doctrine metadata profile (no own schema)

Operator ruling, with parent advice: **AGREE — Artifact + profile.**
Rationale for the record: doctrine is authored content; the Artifact
type already carries hash-chain versioning, doc_class, scopes, and an
open data dict; a doctrine metadata profile carries the
doctrine-specific fields (applicability, effective/superseded dates,
norm fields when the norms discussion lands — Q8 defers those). No own
schema for v1. Revisit trigger: only if norm ENFORCEMENT later needs
first-class queryable structure at scale (metadata json_extract +
indexes likely suffices at personal scale). Reports symmetric per C3.

## C3 — Reports = Message facts + reports metadata profile (symmetric with Orders)

Operator: Reports symmetric with Orders — "command gives orders, control
sends reports" (non-exhaustive; these two underpin the C2 comms
skeleton).

ACCEPT: Order = Message facts + orders metadata profile; Report =
Message facts + reports metadata profile — the same constrained-Message
pattern mirrored across the command↔control axis. The comms skeleton =
orders (command → control/teams) + reports (control/teams → command);
other message types exist but are not part of the skeleton. v2 states
the symmetry explicitly.

## C4 — Q13 clarified: standalone persistence includes device storage

Operator assumes "in memory" includes cached/device storage (e.g. IDB).
CONFIRMED — the intent is "works without MemoGarden persistence", not
RAM-only: teams/orders persist to whatever local storage the harness
has (IDB/local files/device caches). v2 wording: "full capability
without MemoGarden: teams and orders run locally (memory + device
storage such as IDB)".

## C5 — Intel/Ops/doctrinal ontologies are MACH-INTERNAL schemas (restructures Spec C; flags a CC v4 tension)

Operator: these are NOT memogarden schemas ("they do not necessarily map
to user reality") — they are internal schemas in MACH, modelling the
chief agent's (and its teams') understanding of the situation, and
determining how the control harness presents information to the user.

CHANGES: Spec C's design splits into TWO planes:
1. **MemoGarden-persisted plane** (the ruled pieces): Order messages +
   orders profile, Report messages + reports profile (C3), Doctrine
   artifacts + profile (C2), Team/Agent membership (Q10, Agent entities
   live), Session entities + fold events (correction 4 round 1).
2. **MACH-internal plane** (NOT memogarden schemas): Intel/Ops/doctrinal
   situational model — the chief agent's and teams' working
   understanding (live state, resource accounting, engagement geometry),
   driving harness presentation.

FLAGGED TENSION (checkpoint — needs a ruling or design decision at W3
kickoff): the CC v4 decision (control-centre-v4.md) had CC v4 rendering
Intel/Ops entities FROM memogarden ("one design pass, two consumers").
Under C5 the ontologies are internal, so CC v4's data path needs one of:
- **Option 1 (parent lean):** MACH persists the PRESENTABLE SUBSET as
  memogarden entities — the parts that map to operator reality
  (deployment records, report history, order history, host/service
  topology facts) — and CC v4 renders that persisted plane as designed.
  The live working model stays internal; the persisted subset is its
  audit/presentation shadow.
- **Option 2:** CC v4 reads from a MACH API surface directly (breaks
  the read-only-over-MemoGarden, no-private-data-path design; needs a
  MACH API + auth lane).
Present both in Spec C v3's checkpoint block; the roadmap W3 line is
reworded to the internal-vs-persisted framing with the checkpoint
noted. ROADMAP EDIT included (W3 WHAT/WHY reword + W6 note).

## C6 — Items 3 & 4 (MACH/MASH open items): what needs an immediate answer

Operator: "these may get answers as we implement the shape of the above
schemas; anything that needs an immediate answer and shouldn't be
deferred to after Items 1 & 2?"

ANSWER: **No — nothing beyond Items 1–2 (the two schema planes) needs an
immediate answer.** Disposition of the remaining opens:
- Norm-field shapes → MACH-internal schema fields, added when the norms
  discussion lands (Q8 deferral stands); schema evolution is open-dict
  friendly.
- Chief-agent chat app → UX spike; v1 interim handoff = orders as
  Message facts via /mg or CLI (already noted).
- Listeners/watches lifetime type name → designed when MACH first
  governs a long-running lane; governed lanes start outside the
  sequenced pool.
- Fold summary storage → RESOLVED round 1 (overlay convention).
The ONLY gate at Items 1–2 is the C5 checkpoint (internal-vs-persisted
boundary, which shapes what — if anything — persists).

## Spec D v2.2 changes

- **B subset: PROVISIONALLY ACCEPTED** — "accepted provisionally, to be
  tested in prod before review": reword the checkpoint from open
  question to PROD-TEST GATE (the subset ships in the whitelist-
  implementing audit revision; formal review after production
  experience).
- **C (subtree inheritance) — edge-kind-aware recording proposal** (the
  operator asked: do we have one?): YES, three layers:
  1. POLICY LAYER: the relations registry (relations.md / W10 matrix)
     declares per-kind scope semantics — the 9 whitelisted kinds (must
     inherit) vs non-whitelisted (may change, tighten-only per A). This
     is the single source of truth the audit consults.
  2. AUDIT LAYER: the provenance.py revision reads `system_relation.kind`
     (the edge kind is already on every edge — no per-edge extra storage
     needed for standard kinds) + consults the policy table; a mixed-
     scope child across a whitelisted edge = conflict (→ Triage); across
     a non-whitelisted edge = legitimate tighten IF annotated (3), else
     flagged for review.
  3. ANNOTATION LAYER: deliberate scope changes record on the CHILD
     item: `metadata.scope_change = {from, to, via: <edge kind>, at:
     <timestamp>, reason}` — making deliberate changes visible,
     auditable, and distinguishable from accidental mixed-scope trees.
  All three go into the v2.2 §C section.
- **D accepted** (RFC-020 created/derived mapping) — mark ratified.
- **E accepted** (mint honesty note) — mark recorded.

## Builder scope

- Spec C → v3 (MD + HTML lockstep): incorporate C1–C6; the two-plane
  restructure of the design section; checkpoint block for C5 with the
  two options; status header "v3 (2026-12-28): operator review round 2
  — internal/persisted plane split, Doctrine/Reports profiles, Agent
  sufficiency verified".
- Spec D → v2.2 (MD + HTML lockstep): incorporate B-provisional, C
  recording proposal, D/E accepted; status header "v2.2 (2026-12-28):
  subset provisionally accepted (prod-test gate); edge-kind-aware
  recording proposal added; D/E ratified".
- Roadmap (MD + HTML lockstep): W3 WHAT/WHY reworded per C5 (internal
  situational model vs persisted projection; C5 checkpoint noted; W6 S1/
  S2 note: render source = persisted projection pending C5 ruling). W10
  gains the recording-proposal pointer (policy/audit/annotation layers).
