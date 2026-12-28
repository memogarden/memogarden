# Spec D v2 corrections — operator review round (2026-12-28)

Status: pinned corrections brief for Spec D's v2 rewrite (and one line in
Spec C). Three operator corrections + parent-verified schema evidence +
contradictions/ambiguities to surface in the v2 text. Every quoted schema
line is verbatim from the committed sources cited.

## Correction 1 — scope may CHANGE along derivation (revises RFC-017 §4.4 framing)

Operator: NOT ratifying "every scope-bearing member must carry the same
effective scope" as a promotion rule. Artifacts derive/originate from
documents; chains run trunk → leaves; scope/sensitivity may legitimately
change (e.g. unscoped info researched/summarized inside a project's
context then enters that project's restricted scope). Narrowed rule:
"scope may change along the chain, with subsequent items continuing with
the new scope", further narrowed to specific relation types — only
SUBJECTIVE derivation may change scope.

CONTRADICTION WITH CURRENT IMPLEMENTATION (acknowledged — this work is
necessary): `memogarden-api/api/provenance.py` as-implemented enforces
uniform scope across scope-bearing tree members ("every scope-bearing
member must carry the same effective scope — Triage included";
"Conflicted/incomplete origins go back to Triage for review"). The
narrowed rule requires the audit to become EDGE-KIND-AWARE: a mixed-scope
tree connected by a permitted (subjective-derivation) edge is LEGITIMATE;
mixed scope via non-permitted edges remains a conflict.

AMBIGUITIES the v2 must surface (OPEN — operator/design session):
- A. Direction policy: tighten-only (their example: unscoped → project-
  restricted) vs any-direction change at a permitted edge. Operator's
  words say "may change" (either); sensitivity practice usually tightens.
- B. No "subjective derivation" relation kind exists in the relations
  registry today (kinds live: result_of, originated_from, contained_by,
  replies_to, reconciled_by, originated_from, triggers, explained_by,
  duplicate_of, superseded_by, superseded_by — plus user_relation's
  explicit_link, reserved). New kind, or a scope-change-permitted flag on
  existing kinds (e.g. result_of/originated_from)? → feeds W10 relations-
  placement matrix directly.
- C. Chain mechanics: scope change applies AT a permitted edge; everything
  downstream inherits the new scope until the next permitted edge. State
  this subtree-inheritance rule explicitly.
- D. RFC-020 mapping to propose: created-claims = subjective derivation
  (scope may change); derived-claims = mechanical (scope inherits);
  custody = provenance anchor. (v0.2 is HELD — v0.1 is the written form;
  keep the version note.)
- E. Historical note for honesty: the 12-27/28 mint (8-node export chain
  + roadmap) avoided source pointers precisely to stay clean under the
  CURRENT uniformity audit; the audit revision (this correction) is what
  later unlocks pointer-rich scope-changing chains. The avoidance remains
  correct under the audit as it stands today.

## Correction 2 — Event conversion direction: FACT, not entity (fix the conflation)

Operator: "does tada convert completed tasks to event facts or event
entities?"

VERIFIED ANSWER (schemas/event.yaml, "TWO LAYERS, ONE NAME" header +
§ EVENT FACT): the conversion authors an **EVENT FACT** (`soil_` uuid,
"THE universal occurrence record — tada lane live"). Three authors:
(1) CONVERSION from a Task entity (the tada ontology's resolution),
(2) provider yield (day-walk outage backstop), (3) /mg add once #29
whitelists the type. The Event ENTITY (`core_` uuid) is a DIFFERENT lane —
the gcal mutable BELIEF ("never a fact by itself — mark-occurred is its
only fact path"; #31 converged EventOccurrence away 2026-11-19).
Spec D v1's phrasing ("The Event ENTITY is 'the belief about a concrete
scheduled occurrence' … CONVERSION from a Task entity") conflated the two
lanes — v2 states the direction per layer: **Task ENTITY (mutable
request) resolves → Event FACT (immutable resolution memory, verdict-
stamped) + Task entity tombstoned**; the Event ENTITY lane is gcal's
belief + mark-occurred.

## Correction 3 — RESOLUTION contract: yes, dismissal yields an Event fact, verdict-stamped (and that is deliberate design)

Operator: "When I remove a task (because it's no longer relevant), does it
get recorded as an Event fact? If yes, how is this event fact
distinguished from other event facts (occurred vs did not occur vs
dismissed as no longer relevant)?"

VERIFIED ANSWER (schemas/task.yaml RESOLUTION + schemas/event.yaml § EVENT
FACT METADATA): the contract covers "carried out / DECIDED-AGAINST" — both
yield an Event fact, distinguished by **`metadata.status` (the terminal
verdict, SOURCE VOCABULARY)**: tada `completed` | `cancelled` | `skipped`
(skips reserved for sources that record them); gcal `occurred` |
`did_not_occur` (RFC-014 amendment 2026-11-26, api#57 — "the recorded
non-occurrence, visible in the timeline rather than a silent gap";
optional `metadata.reason` carries the reviewer's stated reason).
"Dismissed as no longer relevant" = `cancelled` (+ reason). The
CANONICAL_AT honesty rule separates the timelines: completed → resolved_at;
cancelled/skipped/did_not_occur → the intended slot, else the decision
moment ("a recorded non-occurrence happened 'at' its missed slot or not at
all"). resolved_at carries the decision moment; day/`task_source_id`
carry tada provenance and the Note-linkage key.

The "memory that something HAPPENED" shorthand vs decided-against records
is a tension the schema ITSELF already embraces (the did_not_occur
amendment) — v2 presents Event facts as VERDICT-STAMPED RESOLUTION
records, not raw happened-records, and cites this wording.

## Correction 4 — Session entity generalization (amends Spec D + one line in Spec C)

Operator: the Session entity ("machine-bound Chromium profile custody
record") "will be expanded into a generic app session entity that any
stateful app can use. E.g. memogarden-studio will use Session as the
entity for agent sessions as well."

v2 framing: Session = the GENERIC app-session entity (natural key
source + session + machine already admits any source); Terrarium is the
FIRST instance (its downloads/page-visit folding stays as-built);
memogarden-studio's agent sessions will be Session entities too (T6
option (a) confirmed by this ruling). Spec C gets a one-line amendment at
its Session references: generic app-session entity, studio agent sessions
included. No contradiction with schemas/sessions.yaml as-built (it is
written Terrarium-specific; generalization is forward-looking design for
W3/W5).

## Also surface in v2 (parent additions)

- The scope-change correction's interaction with the 12-27/28 mint:
  pointer avoidance was correct under the CURRENT audit; record as E
  above (honesty note), not as a standing rule.
- W10 dependency: correction 1's relation-kind question (B) is a W10
  relations-matrix input — cross-reference, don't resolve here.

## v2 build notes

- Rewrite Spec D (MD + HTML lockstep) incorporating 1–4; keep the
  briefing-not-rules status, the 7 P-rules structure may be regrouped
  (scope rule now carries the narrowing; promotion cases keep pinned
  counts; hazy-checkpoints stay tagged — ADD a checkpoint for the
  direction policy (A) and the relation-kind choice (B)).
- Spec C: one-line Session-generalization amendment only.
- Both files' status headers keep DRAFT + living protocol; add
  "v2 (2026-12-28): operator review round 1 incorporated".
