# Spec D — promotion-rules BRIEFING (W11): for operator correction — NOT the rules

**Status: RATIFIED BRIEFING — operator ratification 2026-12-29 (operator-confirmed: review rounds = ratification; the rules-writing cycle remains W11); v2.2 (2026-12-28): subset provisionally accepted
(prod-test gate); edge-kind-aware recording proposal added; D/E ratified
(source: the pinned round-2 corrections brief
`spec-C-v3-corrections.md`, §Spec D v2.2 changes). v2.1 (2026-12-28):
checkpoints A/B ruled — tighten-only (review ~mid-2027) + PROPOSED
unchanged-scope relation subset (source: the pinned corrections brief
`spec-D-v21-corrections.md`). v2 (2026-12-28): operator review round 1
incorporated (source: `spec-D-v2-corrections.md`). Originally ratified
from the 2026-12-27/28 discussion (27/27 rulings + 2026-12-28
clarifications); living document, update as items ship; provenance:
discussion doc v2.3 + the 8-node annotated-export chain (artifacts
a3a36b08…5cb8b94a).**

| Field | Value |
|---|---|
| Spec id | spec-D-promotion-briefing |
| Version | v2.2 (2026-12-28): subset provisionally accepted (prod-test gate); edge-kind-aware recording proposal added; D/E ratified (v2.1: checkpoints A/B ruled — tighten-only (review ~mid-2027) + PROPOSED unchanged-scope relation subset; v2: operator review round 1 incorporated) |
| Roadmap item | W11 (promotion-rules briefing → rules) — Q2 + clarification 4 |
| Proposed timing | January (roadmap W11) |
| Status | queued — awaiting operator lookover (remaining checkpoints: the P-rules P1–P7; §2a A ruled (v2.1), B provisionally accepted (prod-test gate), C resolved into the recording proposal, D/E ratified — all v2.2) |
| Pair | `spec-D-promotion-briefing.md` + `.html` (this pair, MD+HTML lockstep) |
| What this is | The BRIEFING for operator correction. The rules doc does not exist yet and is NOT written here. |

## Goal

Prepare the ground for the promotion/derivation governance rules (gap G2 —
"promotion/derivation rules are unwritten … per-type folklore") by giving
the operator a correctable briefing:

1. recap the two-layer model the rules will govern;
2. assemble the governing vocabulary the Q2 ruling pins (RFC-017's
   provenance audit + the RFC-020 claim vocabulary) — as corrected by
   operator review round 1 and ruled/provisionally-accepted across
   v2.1–v2.2;
3. present the live evidence cases — what actually promoted, on what
   trigger, with the pinned counts;
4. propose DRAFT per-type promotion rules — each tagged
   `hazzy-checkpoint: confirm with operator` per the Q2 comment;
5. state the protocol: operator corrects FIRST, then the rules doc is
   written and ratified (clarification 4 — briefing first, operator
   corrects, THEN the rules doc gets written and ratified).

Nothing in §4 is settled. Every draft rule (P1–P7) is a proposal awaiting
operator correction. Round 1's four corrections are INCORPORATED as pinned
(§2, §2a, §3); of the ambiguities they opened (§2a A–E): A is RULED in
v2.1 (tighten-only, review ~mid-2027); B's subset is PROVISIONALLY
ACCEPTED in v2.2 (the prod-test gate); C is RESOLVED INTO the three-layer
edge-kind-aware recording proposal (v2.2); D is RATIFIED and E is
RECORDED (v2.2). What remains for the operator: the P-rules (P1–P7).

## Ruling refs

- **Q2 ruling (ratified):** write the promotion/derivation rules down as
  governance — via RFC-017's provenance audit and the RFC-020 v0.2 claim
  vocabulary (custody / derived / created) — leaving the data/metadata
  boundary a documented convention.
- **Clarification 4 (2026-12-28):** BRIEFING FIRST (this spec), operator
  corrects, THEN the rules doc gets written and ratified. Sequence is
  load-bearing: no rules document may be authored from this spec before the
  operator's corrections land.
- **Operator review round 1 (2026-12-28; `spec-D-v2-corrections.md`) —
  four corrections, all incorporated in this v2:**
  1. scope MAY change along the derivation chain — but only at
     SUBJECTIVE-derivation edges (revises the RFC-017 §4.4 uniform-scope
     framing; §2 + §2a);
  2. Event conversion direction = FACT: the Task ENTITY (mutable request)
     resolves → an Event FACT (immutable, verdict-stamped) + the Task
     entity tombstoned; the Event ENTITY is the separate gcal belief lane,
     mark-occurred its only fact path (fixes the v1 conflation; §3 Case 1);
  3. dismissal yields an Event FACT too — Event facts are VERDICT-STAMPED
     RESOLUTION records, deliberate design per RFC-014 amendment api#57
     (§3 Cases 1–2);
  4. Session = the GENERIC app-session entity — Terrarium the first
     instance; memogarden-studio's agent sessions will be Session entities
     too (§3 Case 3, P4).
- **Operator v2.1 ruling pass (2026-12-28; `spec-D-v21-corrections.md`) —
  two rulings on §2a's checkpoints, incorporated in this v2.1:**
  1. **Ruling A (direction policy):** **tighten only** for now — scope may
     change along non-whitelisted derivation edges ONLY in the tightening
     direction (toward more restricted); loosening is not allowed until
     the review says otherwise; re-evaluate after ~half a year of use
     (~mid-2027). The checkpoint becomes a dated review note, not an open
     question.
  2. **Ruling B (relation kind):** RESOLVED INTO A PROPOSAL — the
     per-relation semantics review proposes a **STARTING SUBSET** of
     relations that carry scope UNCHANGED (inherit always); the rest are
     ASSUMED to potentially change scope (§2a B). Related to C
     (subtree-inheritance mechanics). One new checkpoint replaces B's:
     confirm the starting subset (operator, next pass). Hazzy-checkpoint
     count 9 → 8.
- **Operator v2.2 ruling pass (2026-12-28; `spec-C-v3-corrections.md`,
  §Spec D v2.2 changes) — four rulings, incorporated in this v2.2:**
  1. **B's subset PROVISIONALLY ACCEPTED** — "accepted provisionally, to
     be tested in prod before review": the confirm-the-subset checkpoint
     is reworded into a PROD-TEST GATE (the subset ships in the
     whitelist-implementing audit revision; formal review after
     production experience). Hazzy-checkpoint count 8 → 7 (P1–P7).
  2. **C answered with the THREE-LAYER edge-kind-aware recording
     proposal** (the operator asked: do we have one?): policy layer
     (the relations registry declares per-kind scope semantics), audit
     layer (provenance.py reads the edge kind + consults the policy),
     annotation layer (child `metadata.scope_change`) — §2a C.
  3. **D ACCEPTED** (the RFC-020 created/derived mapping — ratified as
     the mapping for the v0.2 drafting).
  4. **E ACCEPTED** (the 12-27/28 mint honesty note — recorded).
- **G2 (discussion §1.4):** "promotion/derivation rules are unwritten. When
  a fact becomes an entity is implicit per type; the only formalized
  identity rule is the Event verdict dedupe" (the partial unique index on
  `json_extract(data,'$.event_uuid') WHERE _type='Event' AND
  superseded_by IS NULL`). RFC-017's provenance audit and the held RFC-020
  v0.2 claim vocabulary are the ready-made formalization vehicles.
- **Q5 + Q24 (the recon-Notes case):** the 149 Note entities minted by the
  nightly recon automation are a ruled bug — an entity used where a fact
  was intended (Note facts contained_by the parent); work order = W1
  (Spec A). The cautionary case motivating written rules.
- **hazzy-checkpoint tag:** per the Q2 comment, each draft rule in this
  briefing carries `hazzy-checkpoint: confirm with operator` — the tag
  marks it as awaiting operator confirmation or correction. Round 1 added
  two more checkpoints on the scope-change ambiguities (§2a A and B);
  v2.1 rules A (a dated review note) and resolves B into the subset
  proposal, adding ONE replacement checkpoint — the count stood at 8
  (P1–P7 + the starting-subset confirmation). V2.2: the subset is
  PROVISIONALLY ACCEPTED — the prod-test gate replaces the confirmation
  checkpoint, so the count stands at 7 (P1–P7).

## Design (briefing content)

### 1. The two-layer model — recap

The rules will govern one loop and one pattern (PRD §Facts and Entities;
discussion §1.1–§1.3):

- **Soil — facts** (`soil_` uuids): immutable; supersession-based (a new
  fact + a `supersedes` relation replaces an old one — never an edit);
  `realized_at` (when the system saw it) vs `canonical_at` (when the user
  believed it happened — "transactions are beliefs" made structural);
  `integrity_hash` per fact; fidelity ladder full → summary → stub →
  tombstone (RFC-002); data/metadata split (standard schema vs provider
  extensions).
- **Core — entities** (`core_` uuids): mutable; hash-chained
  (hash = SHA256(content + previous_hash)); versioned; `derived_from`
  provenance; `group_id` scoping; `superseded_by` reclassification (an
  entity is re-typed by superseding, not deleted).
- **The KEY LOOP:** every Entity mutation writes an EntityDelta FACT back
  into Soil — mutable state is fully audited in the immutable layer;
  timelines show deltas, not entities. (The loop's two known holes — G3 —
  are being closed by W2/Spec B.)
- **The dual-layer pattern:** the fact records the observed upstream
  occurrence (provider yield) — and, in resolution lanes, the
  verdict-stamped RESOLUTION record authored at conversion (round 1; §3
  Cases 1–2); the entity is the working, curated belief or container. Five
  types live on both layers (counts pinned 2026-12-26): Event (fact
  10,635 / entity 21,883), Task (10,350 / 278), Note (881 / 149 — entity
  side under the Q5 retirement order), Session (SessionEvent 13,568 /
  entity 60), Notification (NotificationEvent 9 / entity 5).
- **The hole the briefing addresses:** WHEN a fact should be promoted into
  an entity (or not) is per-type folklore, not written schema (G2).

### 2. The governing vocabulary

- **RFC-017 — provenance audit (origin-first classification).**
  `api/provenance.py` walks provenance trees over the inheritance edges
  RFC-017 §4.1 ratifies: soil `contained_by`, soil `result_of`, fact
  `metadata.derived_from`, Artifact `data.source.document_uuid` /
  `file_uuid` pointers. Trees are connected components; parentless members
  are origins. Undecided ≡ the Triage stamp. The rules doc can rely on
  this machinery to audit whatever promotion rules it writes (delta
  completeness — post-W2 — is the mutation-history invariant) — but the
  audit's SCOPE invariant changed in round 1:
  - **As implemented (RFC-017 §4.4):** every scope-bearing member must
    carry the same effective scope — conflicted/incomplete origins go back
    to Triage.
  - **ROUND-1 CORRECTION (2026-12-28):** the uniform-scope verdict was NOT
    ratified as a promotion rule. Narrowed rule: **scope may change along
    the chain, with subsequent items continuing with the new scope** —
    further narrowed to specific relation types: **only SUBJECTIVE
    derivation may change scope.** Chains run trunk → leaves (artifacts
    derive/originate from documents); scope/sensitivity may legitimately
    change — e.g. unscoped info researched/summarized inside a project's
    context then enters that project's restricted scope. Mechanical edges
    (containment, faithful/mechanical derivation) inherit scope unchanged.
  - **Subtree-inheritance mechanics (round-1 ambiguity C, stated
    explicitly):** a scope change applies AT a permitted edge; everything
    downstream inherits the new scope until the next permitted edge.
  - **V2.1 — THE COMBINED RULE (rulings A + B + the C mechanics,
    2026-12-28):** the PROPOSED starting subset (§2a B) is the whitelist.
    **Whitelisted edges** (the 9 carry-unchanged kinds): scope MUST carry
    unchanged — a child at a different scope across a whitelisted edge is
    an audit conflict → Triage (as today). **Non-whitelisted edges:** the
    child MAY tighten scope relative to its parent (subjective derivation:
    interpretation, summary, research product); loosening is not allowed
    until the A review (~mid-2027). **Downstream inheritance:** from each
    change point, the new scope continues until the next permitted change
    (C).
  - **The lane check (v2.1):** the `originated_from` lane matches the
    operator's own example (unscoped doc → project-restricted
    interpretation) and the lived pattern (retreat chain: source Personal
    → some interpretations NYJC/unscoped WOULD have been legitimate under
    this rule; the 12-27/28 mint's pointer-avoidance was correct only
    under the OLD uniformity audit).
  - **V2.2 — THE RECORDING PROPOSAL (three layers, §2a C):** how the
    combined rule is declared, checked, and recorded — POLICY layer (the
    relations registry / W10 matrix declares per-kind scope semantics),
    AUDIT layer (the provenance.py revision reads `system_relation.kind`
    + consults the policy table), ANNOTATION layer (deliberate changes
    record child `metadata.scope_change = {from, to, via, at, reason}`).
  - **CONTRADICTION (flagged) — why this work is necessary:**
    `memogarden-api/api/provenance.py` as-implemented enforces uniform
    scope across scope-bearing tree members ("every scope-bearing member
    must carry the same effective scope — Triage included";
    "Conflicted/incomplete origins go back to Triage for review"). The
    narrowed rule requires the audit to become EDGE-KIND-AWARE: a
    mixed-scope tree connected by a permitted (subjective-derivation) edge
    is LEGITIMATE; mixed scope via non-permitted edges remains a conflict.
    Until that revision lands, the audit as it stands would reject
    legitimate scope-changing chains — this contradiction is acknowledged
    as exactly why the promotion-rules work is necessary. V2.1 RESOLUTION
    DIRECTION: the audit revision must implement the whitelist
    (edge-kind-aware, per the PROPOSED subset §2a B) — whitelisted edges
    enforce unchanged scope (as today); non-whitelisted edges admit
    tighten-only changes. Of the questions the correction opened: A and B
    are RULED in v2.1 (§2a); v2.2 — B's subset PROVISIONALLY ACCEPTED
    (the prod-test gate), C RESOLVED INTO the three-layer recording
    proposal (§2a C), D RATIFIED, E RECORDED; the P-rules remain the open
    checkpoints.
- **RFC-020 — the provenance ontology and its claim vocabulary.**
  - Part I (RATIFIED 2026-12-10): relations principles — backward-looking
    SVO; kinds are operators, not nouns; `ref` vs relation; causal
    distance (containment `contained_by` strongest, `originated_from`
    direct action, `with_context` context-mediated); storage split (soil
    `system_relation` structural-provenance kinds vs core `user_relation`
    engagement-signal kinds).
  - Part II (derivation epistemics — applied live 2026-12-17,
    DRAFT-provisional): the three claim types a fact can carry — **byte
    custody** (the content-addressed store + hash-bound record exists only
    on File and Document facts), **faithful record** (bytes faithful to
    the viewed content), **subjective derivation** (agent-generated
    content — an agent's rendering is a belief ABOUT the source, not a
    capture of it; stamped explicitly; absence of the stamp claims
    fidelity by construction). Every File fact carries custody, whatever
    else it carries. Round 1 makes this claim type LOAD-BEARING for scope:
    subjective derivation is the only edge kind that may change scope
    (§2, §2a B — v2.1: the subjective-derivation lane is `originated_from`
    in the PROPOSED subset, tighten-only per A; the whitelisted kinds
    inherit unchanged).
  - Part III (grant revocation — RATIFIED as direction, vocabulary reading
    PROVISIONAL): provenance roots (material as provided by the source) vs
    derived artifacts (the user's own, downstream) — deletion on grant
    revocation applies to roots, not derivations.
  - **ROUND-1 MAPPING PROPOSAL (feeds the held v0.2 drafting — §2a D):**
    created-claims = subjective derivation (scope may change at such
    edges); derived-claims = mechanical (scope inherits); custody =
    provenance anchor. Proposed, not ratified.
  - **Version note (faithful):** the Q2 ruling cites the HELD RFC-020
    **v0.2** claim vocabulary as custody / derived / created; the WRITTEN
    RFC-020 on disk is v0.1, whose §6 table is byte custody / faithful
    record / subjective derivation. The v0.2 doc does not exist yet (see
    Open items). The briefing uses the vocabulary as the ruling pins it,
    with v0.1's table as the current written form.
- **The data/metadata boundary:** documented convention, not enforcement
  (A1, folded into the Q2 ruling) — the rules doc must keep saying so.

### 2a. Round-1 scope-change correction — ambiguities A–E: A ruled (v2.1); B provisionally accepted, C resolved into the recording proposal, D/E ratified (v2.2)

Correction 1 rewrites the scope rule (§2) and opened five questions (A–E).
V2.1 (2026-12-28, `spec-D-v21-corrections.md`): A is RULED (a dated review
note) and B is RESOLVED INTO A PROPOSAL (the per-relation semantics review
+ the PROPOSED starting subset below). V2.2 (2026-12-28,
`spec-C-v3-corrections.md`, §Spec D v2.2 changes): B's subset is
PROVISIONALLY ACCEPTED (the prod-test gate — accepted provisionally, to be
tested in prod before review), C is answered with the THREE-LAYER
edge-kind-aware recording proposal, D is RATIFIED, E is RECORDED. B stays
a W10 (relations-placement matrix) input — the proposal is now the
matrix's seed: new relation kinds enter as may-change by default and must
be explicitly whitelisted after a semantics review.

- **A — direction policy — RULED (v2.1, 2026-12-28): "tighten only" for
  now; re-evaluate after ~half a year of use (~mid-2027).** Scope may
  change along non-whitelisted derivation edges ONLY in the tightening
  direction (toward more restricted); loosening is not allowed until the
  review says otherwise. Dated ruling note — no longer an open checkpoint.
  (The round-1 question, for the record: tighten-only — the round-1
  example runs unscoped → project-restricted — vs any-direction change at
  a permitted edge; the operator's words said "may change" (either
  direction); sensitivity practice usually tightens.)
- **B — the relation kind — subset PROVISIONALLY ACCEPTED (v2.2,
  2026-12-28): accepted provisionally, to be tested in prod before
  review.** The v2.1 checkpoint ("confirm the starting subset") is
  superseded by a PROD-TEST GATE: the subset ships in the
  whitelist-implementing audit revision as tabled below; the formal
  review runs after production experience. The proposal itself (v2.1):
  a STARTING SUBSET of relations that carry scope UNCHANGED (inherit
  always) — the rest are ASSUMED to potentially change scope.
  Related to C (subtree-inheritance mechanics — resolved into the
  recording proposal below). (Round-1 context, for the
  record: no "subjective derivation" relation kind existed in the
  relations registry — kinds live per the round-1 brief: `result_of`,
  `originated_from`, `contained_by`, `replies_to`, `reconciled_by`,
  `triggers`, `explained_by`, `duplicate_of`, `superseded_by` — plus
  `user_relation`'s `explicit_link`, reserved; the "new kind vs flag on
  existing kinds" choice is superseded by the whitelist framing — the
  subset IS the flag.)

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

9 kinds carry unchanged; `originated_from` and `user_relation`/reserved
MAY change scope (tighten-only per A); future kinds default to may-change.

Feeds W10: the relations-placement matrix formalizes this subset as its
scope column; new relation kinds enter as may-change by default and must
be explicitly whitelisted after semantics review. V2.2: the subset is
provisionally accepted — the matrix's scope column carries it from day
one, pending the prod-test gate's formal review.

- **THE PROD-TEST GATE (v2.2) — replaces the v2.1 "confirm the starting
  subset" checkpoint.** The subset is PROVISIONALLY ACCEPTED — "accepted
  provisionally, to be tested in prod before review": it ships in the
  whitelist-implementing audit revision (the subset as tabled above: the
  9 carry-unchanged kinds incl. the flagged `replies_to` judgment call;
  `originated_from` as the may-change lane, tighten-only per A;
  `user_relation`/`explicit_link` default-deny; the may-change default
  for future kinds), and the formal review runs after production
  experience. No operator confirmation checkpoint remains on the subset
  itself. Hazzy-checkpoint count 8 → 7 (P1–P7).
- **C — subtree-inheritance mechanics — RESOLVED INTO THE RECORDING
  PROPOSAL (v2.2, 2026-12-28).** The operator asked: do we have a
  recording proposal? YES — three layers. The stated mechanics stand
  (per the correction, §2): scope change applies AT a permitted edge;
  everything downstream inherits the new scope until the next permitted
  edge; enforceable only once the audit is edge-kind-aware (the flagged
  contradiction, §2). The recording proposal:
  1. **POLICY LAYER:** the relations registry (`relations.md` / the W10
     matrix) declares per-kind scope semantics — the 9 whitelisted kinds
     (must inherit) vs non-whitelisted (may change, tighten-only per A).
     This is the single source of truth the audit consults.
  2. **AUDIT LAYER:** the `provenance.py` revision reads
     `system_relation.kind` (the edge kind is already on every edge —
     no per-edge extra storage needed for standard kinds) + consults the
     policy table; a mixed-scope child across a whitelisted edge =
     conflict (→ Triage); across a non-whitelisted edge = legitimate
     tighten IF annotated (3), else flagged for review.
  3. **ANNOTATION LAYER:** deliberate scope changes record on the CHILD
     item: `metadata.scope_change = {from, to, via: <edge kind>, at:
     <timestamp>, reason}` — making deliberate changes visible,
     auditable, and distinguishable from accidental mixed-scope trees.
- **D — RFC-020 mapping proposal — ACCEPTED/RATIFIED (v2.2).**
  created-claims = subjective derivation
  (scope may change); derived-claims = mechanical (scope inherits);
  custody = provenance anchor. The mapping rides into the RFC-020 v0.2
  drafting as the ACCEPTED mapping; RFC-020 v0.2 remains HELD — v0.1 is
  the written form (§2 version note).
- **E — the 12-27/28 mint honesty note — ACCEPTED/RECORDED (v2.2;
  historical, NOT a standing rule).** The 12-27/28 mint (the 8-node
  annotated-export chain + the
  roadmap) avoided source pointers precisely to stay clean under the
  CURRENT uniformity audit; the audit revision (this correction) is what
  later unlocks pointer-rich scope-changing chains. The avoidance remains
  correct under the audit as it stands today. Recorded as the honest
  history of the mint — no standing rule rides on it.

### 3. The live evidence cases

Six cases, each showing what promoted, on what trigger, with evidence.
Counts are the pinned 2026-12-26 inventory. Cases 1–3 carry round-1
corrections 2–4.

**Case 1 — Event: two lanes, one name; conversion direction = FACT
(round-1 correction 2).** The name covers two different lanes
(`schemas/event.yaml`, "TWO LAYERS, ONE NAME" header). The **EVENT FACT**
(`soil_` uuid) is "THE universal occurrence record — tada lane live", and
since round 1 is presented as a **VERDICT-STAMPED RESOLUTION record, not a
raw happened-record** (see Case 2). It has three authors: (1) CONVERSION
from a Task entity (the tada ontology's resolution), (2) provider yield
(the day-walk's outage backstop), (3) `/mg add` direct authoring (once #29
whitelists the type). The verdict rides `metadata.status` (source
vocabulary: tada `completed | cancelled | skipped`; gcal `occurred |
did_not_occur`). The **EVENT ENTITY** (`core_` uuid) is a DIFFERENT lane —
the gcal mutable BELIEF, "the belief about a concrete scheduled
occurrence"; "never a fact by itself — mark-occurred is its only fact
path" (#31 converged EventOccurrence away 2026-11-19). The conversion
DIRECTION, stated per layer (v1 conflated the two lanes): **Task ENTITY
(mutable request) resolves → Event FACT (immutable resolution memory,
verdict-stamped) + Task entity tombstoned**; the Event ENTITY lane is
gcal's belief + mark-occurred. `data.event_uuid` is the optional core_
link to the belief entity (tada facts omit it — the Task is retired AT
conversion; the native `source_id` is the stable join). The verdict
identity is the ONLY formalized promotion rule live today: the partial
unique index `json_extract(data, '$.event_uuid') WHERE _type='Event' AND
superseded_by IS NULL`.

**Case 2 — Task: fact→entity via the tada cutover; the RESOLUTION contract
covers decided-against too (round-1 correction 3).** The 2026-11-19 review
rejected 'Todo' as ontologically unclear and made Task the REQUEST-entity
(`schemas/task.yaml`): a mutable Core entity with NO terminal stamp, whose
lifecycle ends in CONVERSION, not a status flip. The old Task FACT type
was retired (`schemas/types/facts/task.schema.json`) and old task facts
were backported to Event facts. RESOLUTION contract: the provider yields
the Event fact BEFORE the `retire_entity` Tombstone; a crash between them
converges on replay; "a retired Task with no Event record is the
unrecoverable direction and must never occur." Round 1 confirmed the
contract's scope: it covers "carried out / DECIDED-AGAINST" — BOTH yield
an Event fact, distinguished by `metadata.status` (the terminal verdict,
SOURCE VOCABULARY). Removing a task as no-longer-relevant is recorded too:
"dismissed" = `cancelled` (+ optional `metadata.reason`, the reviewer's
stated reason). The gcal `did_not_occur` verdict (RFC-014 amendment
2026-11-26, api#57) is deliberate design: "the recorded non-occurrence,
visible in the timeline rather than a silent gap." The CANONICAL_AT
honesty rule separates the timelines: completed → resolved_at;
cancelled/skipped/did_not_occur → the intended slot, else the decision
moment ("a recorded non-occurrence happened 'at' its missed slot or not at
all"); `resolved_at` carries the decision moment, and day/`task_source_id`
carry tada provenance and the Note-linkage key. The "memory that something
HAPPENED" shorthand vs decided-against records is a tension the schema
itself already embraces (the did_not_occur amendment) — hence round 1's
framing: Event facts are VERDICT-STAMPED RESOLUTION records. Content rule:
prose never rides the entity — Note facts (contained_by) carry content.
The lopsided 10,350-facts-vs-278-entities split is the tada Core-era
cutover, mid-migration, visible in the counts.

**Case 3 — Session: SessionEvent→entity registration — now the GENERIC
app-session entity (round-1 correction 4).** The Session entity is the
generic app-session custody record: natural key `(source, session,
machine)` — a key that already admits any source — with the ENTITY_UPSERTS
contract (`schemas/sessions.yaml`, RFC-013). Terrarium is the FIRST
instance: its machine-bound Chromium profile custody character (opaque
browser state stays INSIDE the profile directory — "the PIS never models
it") is the as-built shape, and `schemas/sessions.yaml` is written
Terrarium-specific — no contradiction: the generalization is
forward-looking design for W3/W5. Memogarden-studio's agent sessions will
be Session entities too (T6 option (a), confirmed by the round-1 ruling).
SessionEvent FACTS are the drained event stream (two-layer design, Layer 2
mirrored into Soil), contained_by the Session entity as the session diary:
control transitions (`agent_request`, `operator_grant`,
`operator_commandeer`, `agent_release`, `transition_refused`,
`dispatch_refused`, `register_tab`, `unregister_tab`), lifecycle facts
(`session_created/opened/dehydrated/rehydrated/culled`), plus live-grown
kinds — 25 kinds absorbed with ZERO schema change (the envelope-as-data
design: `event` discriminator, extra keys flow through). Downloads fold
into File metadata (`download_captured` → File facts, ruling D2 — never a
SessionEvent); the Terrarium downloads/page-visit folding stays as-built.

**Case 4 — Notification.** NotificationEvent facts (9) and Notification
entities (5): the fact observes the upstream notification event; the
entity is the working notification object of the notification/trigger verb
family. The verb family's writes already land EntityDelta + Action fact
pairs via `api/entity_delta.py` `record_verb_write` — the cleanest live
example of the KEY LOOP done right on a dual-layer type.

**Case 5 — the docling File→Document→Artifact chain.** File fact (byte
custody: content-addressed store, sha256, `metadata.scopes`) → Document
fact (`metadata.derived_from` = THE provenance edge; "GENERATED, never
hand-edited" engine output — its claim is engine-output custody, not
truth) → verbatim Artifact entity (content inline;
`data.source.document_uuid` / `file_uuid` pointers) → interpreted Artifact
entities (`derived_from` the verbatim artifact; interpretation/extraction
provenance in data). Scope across the chain: under the audit AS
IMPLEMENTED, uniformity is required (`api/provenance.py:10-17` —
conflicted trees re-queue origins to Triage); under the ROUND-1
correction as RULED in v2.1, a mixed-scope tree becomes legitimate where
the connecting edge is a non-whitelisted subjective-derivation edge and
the child only TIGHTENS — the audit's edge-kind-aware revision implements
the whitelist (§2, §2a B; flagged contradiction). This is the richest
live promotion chain: two fact tiers, then belief-layer curation as
entities.

**Case 6 — the recon-Notes case (the ruled bug).** The nightly recon
automation minted 149 Note ENTITIES (text-only `{text, scopes}`, created
2026-12-09 → 2026-12-16, ALL Finances-scoped, no relations) where the
notes' design puts annotations in Note FACTS contained_by their parent —
an entity used where a fact was intended. Ruled a bug (Q5 ruling + work
order); the fix lane is W1 (Spec A). The caution: without written per-type
rules, an automation lane can drift to the wrong layer and nothing catches
it — which is exactly the governance gap Q2 rules on.

### 4. DRAFT per-type promotion rules (proposals — each awaiting correction)

Briefing scaffolding (not a decision): each rule below states a TRIGGER
(when the rule fires), a STORAGE PATH (which layer/type carries what), and
an AUDIT hook (which existing machinery checks it). The scope rule the
AUDIT hooks cite now carries the round-1 narrowing AS RULED in v2.1 — the
combined whitelist rule (§2; the PROPOSED subset, §2a B).

- **P1 — Event.** TRIGGER: the verdict — resolution/conversion (tada:
  carried out OR decided-against), mark-occurred (gcal belief lane),
  provider yield, or direct add. STORAGE: the Event FACT is the
  verdict-stamped RESOLUTION record (verdict in `metadata.status`;
  dismissal records included); the conversion direction is **Task ENTITY
  resolves → Event FACT + Task tombstoned** (round-1 correction 2); the
  Event ENTITY is the separate gcal BELIEF lane — mark-occurred is its
  only fact path; verdict identity dedupes facts. AUDIT: the partial
  unique index; RFC-017 trees for scoped events.
  `hazzy-checkpoint: confirm with operator`
- **P2 — Task.** TRIGGER: request creation (entity, never a fact — the old
  Task FACT type is retired) and resolution — carried out or
  decided-against (round-1 correction 3: dismissal = `cancelled` + reason,
  and it yields an Event fact too). STORAGE: Task entity carries NO
  terminal stamp; every resolution yields the Event fact BEFORE the
  Tombstone retirement; the canonical_at honesty rule separates the
  timelines (completed → resolved_at; decided-against → the intended slot,
  else the decision moment); prose rides Note facts contained_by the task,
  never entity data. AUDIT: the conversion ordering contract (crash-safe
  on replay); delta stream for in-flight edits.
  `hazzy-checkpoint: confirm with operator`
- **P3 — Note.** TRIGGER: any content-carrier annotation. STORAGE: Note
  FACTS contained_by their parent entity — no Note entities (the type is
  retiring via W1); future annotation types extend the fact. AUDIT:
  contained_by edges enter RFC-017 trees (whitelisted in the PROPOSED
  subset, §2a B — a mechanical edge: scope MUST carry unchanged; a child
  at a different scope is an audit conflict → Triage; the trees' verdict
  awaits its edge-kind-aware revision implementing the whitelist, §2).
  `hazzy-checkpoint: confirm with operator`
- **P4 — Session (the generic app-session entity; Terrarium first
  instance).** TRIGGER: session lifecycle. STORAGE: Session entity = the
  GENERIC app-session custody record (natural key `(source, session,
  machine)` admits any source — round-1 correction 4); Terrarium is the
  first instance, its downloads/page-visit folding stays as-built;
  SessionEvent facts = the drained event stream, contained_by the entity;
  downloads fold into File facts (never SessionEvents). Memogarden-studio's
  agent sessions will be Session entities too (T6 option (a) confirmed by
  the ruling; the schema generalization itself is forward-looking W3/W5
  work — see Open item 2). AUDIT: drain invariants (presence-as-queue,
  ack-after-commit); refusal events logged for audit.
  `hazzy-checkpoint: confirm with operator`
- **P5 — Notification.** TRIGGER: upstream notification event observed.
  STORAGE: NotificationEvent fact observes; Notification entity is the
  working object; entity mutations ride EntityDelta + Action pairs (the
  `record_verb_write` precedent). AUDIT: the delta stream; scope stamps at
  fact creation. `hazzy-checkpoint: confirm with operator`
- **P6 — Document/Artifact chain.** TRIGGER: document ingestion and
  curation. STORAGE: byte custody has exactly ONE schema home — File and
  Document facts; belief-layer curation promotes to Artifact entities
  (verbatim first, interpretations `derived_from` the verbatim);
  agent-generated derivations carry the subjectivity stamp (RFC-020 Part
  II — absence of the stamp claims fidelity by construction); a
  stamp-bearing (subjective-derivation) edge is exactly where scope MAY
  change — TIGHTEN-ONLY (round-1 correction 1 as ruled in v2.1, §2; the
  PROPOSED subset puts `originated_from` on this lane, §2a B). AUDIT:
  RFC-017 walk over the whole chain — to become EDGE-KIND-AWARE per the
  v2.1 resolution direction: implement the whitelist (mixed scope across
  a whitelisted edge = audit conflict → Triage; tightening across a
  non-whitelisted edge = legitimate; the as-implemented uniform-scope
  verdict is the flagged contradiction, §2; v2.2: the recording proposal
  adds the annotation condition — legitimate IF annotated per the
  annotation layer, §2a C); sha256 dedupe (live chain per
  sha). `hazzy-checkpoint: confirm with operator`
- **P7 — the general mutation rule (all entity types).** TRIGGER: every
  entity mutation, on every path. STORAGE: an EntityDelta fact (the KEY
  LOOP; provider_runtime diff shape per W2). AUDIT: hash-chain
  reconstruction; timelines show deltas, not entities.
  `hazzy-checkpoint: confirm with operator`

The rules doc (written AFTER operator correction) would consolidate the
confirmed rules, add the governing-vocabulary citations, and inherit the
RFC-017/RFC-020 machinery as its audit layer — including the round-1
edge-kind-aware scope rule once implemented (per the v2.1 resolution
direction: the revision implements the whitelist, §2).

### 5. Briefing protocol (clarification 4, after round 1)

1. Round 1 HAPPENED (2026-12-28): the operator reviewed the v1 briefing;
   four corrections landed and are incorporated in this v2 as pinned
   (`spec-D-v2-corrections.md`).
2. V2.1 ruling pass HAPPENED (2026-12-28): checkpoints A/B ruled
   (`spec-D-v21-corrections.md`) — A: tighten-only, review ~mid-2027;
   B: resolved into the PROPOSED unchanged-scope relation subset (§2a),
   one new checkpoint replacing B's (confirm the starting subset).
3. V2.2 ruling pass HAPPENED (2026-12-28; the round-2 corrections brief
   `spec-C-v3-corrections.md`, §Spec D v2.2 changes): B's subset
   PROVISIONALLY ACCEPTED (the prod-test gate); C answered with the
   three-layer edge-kind-aware recording proposal; D ratified;
   E recorded.
4. Remaining round: the operator reads this v2.2 and corrects — confirm,
   amend, or strike each remaining `hazzy-checkpoint` item (P1–P7) and
   the vocabulary framing (§2).
5. Corrections are recorded (annotated copy / comments; the
   discussion-doc affordance pattern).
6. THEN the rules doc is written from the corrected briefing and ratified.
7. Roadmap W11 status moves only when the rules doc is ratified; this
   briefing itself stays advisory.

## Open items

1. **OPEN — RFC-020 v0.2 wording.** The ruling cites the held v0.2 claim
   vocabulary (custody / derived / created); the written RFC-020 is v0.1
   (byte custody / faithful record / subjective derivation). The v0.2 doc
   is unwritten; its final shape settles when RFC-020 v0.2 is drafted. The
   round-1 mapping proposal (§2a D) is an input to that drafting; the
   rules doc must pin which wording is canonical at that point.
2. **OPEN — the harness-session promotion rule (UPDATED by round 1).** The
   DIRECTION is now confirmed: Session is the generic app-session entity
   and memogarden-studio's agent sessions will be Session entities
   (correction 4; T6 option (a) confirmed by the ruling). What remains
   open is the schema work: `schemas/sessions.yaml` as-built is written
   Terrarium-specific (no contradiction — the generalization is
   forward-looking design for W3/W5). P4 above covers the Terrarium
   as-built case.
3. **OPEN — the edge-kind-aware `provenance.py` revision (UPDATED by
   v2.1; v2.2 pins the implementation layers).** The flagged contradiction
   (§2) is acknowledged but not
   scheduled in this briefing; its SHAPE is now pinned by the rulings:
   implement the whitelist (edge-kind-aware, per the PROPOSED subset
   §2a B) with the tighten-only direction per A until the ~mid-2027
   review. V2.2: the recording proposal (§2a C) is the concrete
   implementation shape — policy layer (registry declares per-kind
   semantics), audit layer (provenance.py reads `system_relation.kind` +
   consults the policy), annotation layer (child `metadata.scope_change`).
   The rules doc, when written, inherits the revised audit as its
   scope invariant. No system behaviour changes from this briefing alone.

## Verify

- Round-1 corrections 1–4 are incorporated as pinned from
  `spec-D-v2-corrections.md` (this v2's delta over v1); the v2.1 rulings
  are incorporated from `spec-D-v21-corrections.md` (this v2.1's delta
  over v2); the v2.2 rulings are incorporated from
  `spec-C-v3-corrections.md` (this v2.2's delta over v2.1).
- Operator lookover happens for the remaining round (this is the gate — a
  doc change awaiting operator correction, per the working agreements'
  merge gating).
- Each `hazzy-checkpoint` item — P1–P7 — ends up confirmed or corrected;
  corrections are recorded before any rules-doc authoring starts.
  Checkpoint count: 7 (A is a dated ruling; B's subset is provisionally
  accepted — the prod-test gate replaced the confirmation checkpoint;
  C is resolved into the recording proposal; D/E ratified).
- The rules doc, when written, cites this briefing's corrected content and
  the RFC-017/RFC-020 machinery (edge-kind-aware revision included) as its
  audit layer.
- No system behaviour changes from this spec alone — it is a briefing.

## Rollback-or-revert note

Not applicable — the briefing is an advisory document and makes no system
change; the only "revert" is superseding this draft with a corrected one
before the rules doc is written (v1 was so superseded by this v2 on the
round-1 corrections; v2 was so superseded by this v2.1 on the A/B
rulings; v2.1 was so superseded by this v2.2 on the round-2 rulings).

---

*Spec D (W11) v2.2 — part of the platform & harness roadmap drafts,
notes/platform-harness-roadmap/specs/ · ratified from the thread 2
discussion (27/27 rulings + 2026-12-28 clarifications) · v2 (2026-12-28):
operator review round 1 incorporated · v2.1 (2026-12-28): checkpoints A/B
ruled — tighten-only (review ~mid-2027) + PROPOSED unchanged-scope
relation subset · v2.2 (2026-12-28): subset provisionally accepted
(prod-test gate); edge-kind-aware recording proposal added; D/E ratified
· MD+HTML lockstep; parent commits.*
