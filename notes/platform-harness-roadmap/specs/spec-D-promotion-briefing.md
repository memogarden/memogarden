# Spec D — promotion-rules BRIEFING (W11): for operator correction — NOT the rules

**Status: DRAFT SPEC — ratified from the 2026-12-27/28 discussion (27/27
rulings + 2026-12-28 clarifications); living document, update as items
ship; provenance: discussion doc v2.3 + the 8-node annotated-export chain
(artifacts a3a36b08…5cb8b94a).**

| Field | Value |
|---|---|
| Spec id | spec-D-promotion-briefing |
| Roadmap item | W11 (promotion-rules briefing → rules) — Q2 + clarification 4 |
| Proposed timing | January (roadmap W11) |
| Status | queued — awaiting operator lookover |
| Pair | `spec-D-promotion-briefing.md` + `.html` (this pair, MD+HTML lockstep) |
| What this is | The BRIEFING for operator correction. The rules doc does not exist yet and is NOT written here. |

## Goal

Prepare the ground for the promotion/derivation governance rules (gap G2 —
"promotion/derivation rules are unwritten … per-type folklore") by giving
the operator a correctable briefing:

1. recap the two-layer model the rules will govern;
2. assemble the governing vocabulary the Q2 ruling pins (RFC-017's
   provenance audit + the RFC-020 claim vocabulary);
3. present the live evidence cases — what actually promoted, on what
   trigger, with the pinned counts;
4. propose DRAFT per-type promotion rules — each tagged
   `hazzy-checkpoint: confirm with operator` per the Q2 comment;
5. state the protocol: operator corrects FIRST, then the rules doc is
   written and ratified (clarification 4 — briefing first, operator
   corrects, THEN the rules doc gets written and ratified).

Nothing in §4 is settled. Every draft rule is a proposal awaiting operator
correction.

## Ruling refs

- **Q2 ruling (ratified):** write the promotion/derivation rules down as
  governance — via RFC-017's provenance audit and the RFC-020 v0.2 claim
  vocabulary (custody / derived / created) — leaving the data/metadata
  boundary a documented convention.
- **Clarification 4 (2026-12-28):** BRIEFING FIRST (this spec), operator
  corrects, THEN the rules doc gets written and ratified. Sequence is
  load-bearing: no rules document may be authored from this spec before the
  operator's corrections land.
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
  marks it as awaiting operator confirmation or correction.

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
  occurrence (provider yield); the entity is the working, curated belief or
  container. Five types live on both layers (counts pinned 2026-12-26):
  Event (fact 10,635 / entity 21,883), Task (10,350 / 278), Note (881 /
  149 — entity side under the Q5 retirement order), Session (SessionEvent
  13,568 / entity 60), Notification (NotificationEvent 9 / entity 5).
- **The hole the briefing addresses:** WHEN a fact should be promoted into
  an entity (or not) is per-type folklore, not written schema (G2).

### 2. The governing vocabulary

- **RFC-017 — provenance audit (origin-first classification).**
  `api/provenance.py` walks provenance trees over the inheritance edges
  RFC-017 §4.1 ratifies: soil `contained_by`, soil `result_of`, fact
  `metadata.derived_from`, Artifact `data.source.document_uuid` /
  `file_uuid` pointers. Trees are connected components; parentless members
  are origins. Verdicts (RFC-017 §4.4): every scope-bearing member must
  carry the same effective scope — conflicted/incomplete origins go back to
  Triage. Undecided ≡ the Triage stamp. The rules doc can rely on this
  machinery to audit whatever promotion rules it writes (scope uniformity
  is the audit's invariant; delta completeness — post-W2 — is the
  mutation-history invariant).
- **RFC-020 — the provenance ontology and its claim vocabulary.**
  - Part I (RATIFIED 2026-12-10): relations principles — backward-looking
    SVO; kinds are operators, not nouns; `ref` vs relation; causal distance
    (containment `contained_by` strongest, `originated_from` direct action,
    `with_context` context-mediated); storage split (soil `system_relation`
    structural-provenance kinds vs core `user_relation` engagement-signal
    kinds).
  - Part II (derivation epistemics — applied live 2026-12-17,
    DRAFT-provisional): the three claim types a fact can carry — **byte
    custody** (the content-addressed store + hash-bound record exists only
    on File and Document facts), **faithful record** (bytes faithful to the
    viewed content), **subjective derivation** (agent-generated content —
    an agent's rendering is a belief ABOUT the source, not a capture of it;
    stamped explicitly; absence of the stamp claims fidelity by
    construction). Every File fact carries custody, whatever else it
    carries.
  - Part III (grant revocation — RATIFIED as direction, vocabulary reading
    PROVISIONAL): provenance roots (material as provided by the source) vs
    derived artifacts (the user's own, downstream) — deletion on grant
    revocation applies to roots, not derivations.
  - **Version note (faithful):** the Q2 ruling cites the HELD RFC-020 **v0.2**
    claim vocabulary as custody / derived / created; the WRITTEN RFC-020 on
    disk is v0.1, whose §6 table is byte custody / faithful record /
    subjective derivation. The v0.2 doc does not exist yet (see Open
    items). The briefing uses the vocabulary as the ruling pins it, with
    v0.1's table as the current written form.
- **The data/metadata boundary:** documented convention, not enforcement
  (A1, folded into the Q2 ruling) — the rules doc must keep saying so.

### 3. The live evidence cases

Six cases, each showing what promoted, on what trigger, with evidence.
Counts are the pinned 2026-12-26 inventory.

**Case 1 — Event: fact→entity via verdict identity.** The Event ENTITY is
"the belief about a concrete scheduled occurrence" (gcal); the Event FACT
is immutable memory that something HAPPENED (`schemas/event.yaml` FACT
section). The fact has three authors: (1) CONVERSION from a Task entity
(the tada ontology's resolution), (2) provider yield (the day-walk's outage
backstop), (3) `/mg add` direct authoring. The verdict rides
`metadata.status` (source vocabulary: tada `completed | cancelled |
skipped`; gcal `occurred`; gcal `did_not_occur` for the dismiss verdict).
`data.event_uuid` is the optional core_ link to the belief entity (tada
facts omit it — the Task is retired AT conversion; the native `source_id`
is the stable join). The verdict identity is the ONLY formalized promotion
rule live today: the partial unique index `json_extract(data,
'$.event_uuid') WHERE _type='Event' AND superseded_by IS NULL`.

**Case 2 — Task: fact→entity via the tada cutover.** The 2026-11-19 review
rejected 'Todo' as ontologically unclear and made Task the REQUEST-entity
(`schemas/task.yaml`): a mutable Core entity with NO terminal stamp, whose
lifecycle ends in CONVERSION, not a status flip. The old Task FACT type was
retired (`schemas/types/facts/task.schema.json`) and old task facts were
backported to Event facts. RESOLUTION contract: the provider yields the
Event fact BEFORE the `retire_entity` Tombstone; a crash between them
converges on replay; "a retired Task with no Event record is the
unrecoverable direction and must never occur." Content rule: prose never
rides the entity — Note facts (contained_by) carry content. The lopsided
10,350-facts-vs-278-entities split is the tada Core-era cutover,
mid-migration, visible in the counts.

**Case 3 — Session: SessionEvent→entity registration.** The Session entity
is a machine-bound Chromium profile custody record (`schemas/sessions.yaml`,
RFC-013): natural key `(source, session, machine)`, ENTITY_UPSERTS contract;
opaque browser state stays INSIDE the profile directory — "the PIS never
models it." SessionEvent FACTS are the drained event stream (two-layer
design, Layer 2 mirrored into Soil), contained_by the Session entity as the
session diary: control transitions (`agent_request`, `operator_grant`,
`operator_commandeer`, `agent_release`, `transition_refused`,
`dispatch_refused`, `register_tab`, `unregister_tab`), lifecycle facts
(`session_created/opened/dehydrated/rehydrated/culled`), plus live-grown
kinds — 25 kinds absorbed with ZERO schema change (the envelope-as-data
design: `event` discriminator, extra keys flow through). Downloads fold
into File metadata (`download_captured` → File facts, ruling D2 — never a
SessionEvent).

**Case 4 — Notification.** NotificationEvent facts (9) and Notification
entities (5): the fact observes the upstream notification event; the entity
is the working notification object of the notification/trigger verb family.
The verb family's writes already land EntityDelta + Action fact pairs via
`api/entity_delta.py` `record_verb_write` — the cleanest live example of
the KEY LOOP done right on a dual-layer type.

**Case 5 — the docling File→Document→Artifact chain.** File fact (byte
custody: content-addressed store, sha256, `metadata.scopes`) → Document
fact (`metadata.derived_from` = THE provenance edge; "GENERATED, never
hand-edited" engine output — its claim is engine-output custody, not truth)
→ verbatim Artifact entity (content inline; `data.source.document_uuid` /
`file_uuid` pointers) → interpreted Artifact entities (`derived_from` the
verbatim artifact; interpretation/extraction provenance in data). Scope
uniformity across the whole chain is REQUIRED (`api/provenance.py:10-17` —
conflicted trees re-queue origins to Triage). This is the richest live
promotion chain: two fact tiers, then belief-layer curation as entities.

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
an AUDIT hook (which existing machinery checks it).

- **P1 — Event.** TRIGGER: the verdict (mark-occurred / provider yield /
  direct add). STORAGE: the Event FACT carries the occurrence memory
  (verdict in `metadata.status`); the Event ENTITY is the pre-verdict
  belief, retired at conversion (tada) or retained as the scheduled-
  occurrence belief (gcal); verdict identity dedupes facts. AUDIT: the
  partial unique index; RFC-017 trees for scoped events.
  `hazzy-checkpoint: confirm with operator`
- **P2 — Task.** TRIGGER: request creation (entity, never a fact — the old
  Task FACT type is retired) and resolution (conversion). STORAGE: Task
  entity carries NO terminal stamp; resolution yields the Event fact
  BEFORE the Tombstone retirement; prose rides Note facts contained_by the
  task, never entity data. AUDIT: the conversion ordering contract
  (crash-safe on replay); delta stream for in-flight edits.
  `hazzy-checkpoint: confirm with operator`
- **P3 — Note.** TRIGGER: any content-carrier annotation. STORAGE: Note
  FACTS contained_by their parent entity — no Note entities (the type is
  retiring via W1); future annotation types extend the fact. AUDIT:
  contained_by edges enter RFC-017 trees (scope uniformity applies).
  `hazzy-checkpoint: confirm with operator`
- **P4 — Session (Terrarium, as-built).** TRIGGER: session lifecycle. 
  STORAGE: Session entity = machine-bound custody record (natural key
  `(source, session, machine)`); SessionEvent facts = the drained event
  stream, contained_by the entity; downloads fold into File facts (never
  SessionEvents). Harness sessions: AWAIT the T6/schema-rail decision
  (Spec C carries the open item; recon evidence leans toward extending the
  Session plane — stated as evidence, NOT decided). AUDIT: drain
  invariants (presence-as-queue, ack-after-commit); refusal events logged
  for audit.
  `hazzy-checkpoint: confirm with operator`
- **P5 — Notification.** TRIGGER: upstream notification event observed.
  STORAGE: NotificationEvent fact observes; Notification entity is the
  working object; entity mutations ride EntityDelta + Action pairs (the
  `record_verb_write` precedent). AUDIT: the delta stream; scope stamps at
  fact creation.
  `hazzy-checkpoint: confirm with operator`
- **P6 — Document/Artifact chain.** TRIGGER: document ingestion and
  curation. STORAGE: byte custody has exactly ONE schema home — File and
  Document facts; belief-layer curation promotes to Artifact entities
  (verbatim first, interpretations `derived_from` the verbatim); agent-
  generated derivations carry the subjectivity stamp (RFC-020 Part II —
  absence of the stamp claims fidelity by construction). AUDIT: RFC-017
  scope-uniformity walk over the whole chain; sha256 dedupe (live chain
  per sha).
  `hazzy-checkpoint: confirm with operator`
- **P7 — the general mutation rule (all entity types).** TRIGGER: every
  entity mutation, on every path. STORAGE: an EntityDelta fact (the KEY
  LOOP; provider_runtime diff shape per W2). AUDIT: hash-chain
  reconstruction; timelines show deltas, not entities.
  `hazzy-checkpoint: confirm with operator`

The rules doc (written AFTER operator correction) would consolidate the
confirmed rules, add the governing-vocabulary citations, and inherit the
RFC-017/RFC-020 machinery as its audit layer.

### 5. Briefing protocol (clarification 4)

1. Operator reads this briefing and corrects — confirm, amend, or strike
   each `hazzy-checkpoint` rule (P1–P7) and the vocabulary framing (§2).
2. Corrections are recorded (annotated copy / comments; the discussion-doc
   affordance pattern).
3. THEN the rules doc is written from the corrected briefing and ratified.
4. Roadmap W11 status moves only when the rules doc is ratified; this
   briefing itself stays advisory.

## Open items

1. **OPEN — RFC-020 v0.2 wording.** The ruling cites the held v0.2 claim
   vocabulary (custody / derived / created); the written RFC-020 is v0.1
   (byte custody / faithful record / subjective derivation). The v0.2 doc
   is unwritten; its final shape settles when RFC-020 v0.2 is drafted. The
   rules doc must pin which wording is canonical at that point.
2. **OPEN — the harness-session promotion rule.** Pending the T6
   session-schema decision (Spec C open item; recon A T6 records three
   options and states the live evidence leans (a) — evidence, not
   decision). P4 above deliberately covers only the Terrarium as-built
   case.

## Verify

- Operator lookover happens (this is the gate — a doc change awaiting
  operator correction, per the working agreements' merge gating).
- Each `hazzy-checkpoint` rule (P1–P7) ends up confirmed or corrected;
  corrections are recorded before any rules-doc authoring starts.
- The rules doc, when written, cites this briefing's corrected content and
  the RFC-017/RFC-020 machinery as its audit layer.
- No system behaviour changes from this spec alone — it is a briefing.

## Rollback-or-revert note

Not applicable — the briefing is an advisory document and makes no system
change; the only "revert" is superseding this draft with a corrected one
before the rules doc is written.
