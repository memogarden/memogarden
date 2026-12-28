# Spec C v3.1 corrections — C5 checkpoint RESOLVED (operator rationale, 2026-12-28)

Status: pinned corrections brief for Spec C v3.1 (+ roadmap W3/W6 touch).
The C5 checkpoint from round 2 is RESOLVED by the operator's rationale,
quoted near-verbatim below — it is the governing text for the plane
boundary.

## Operator rationale (governing, near-verbatim)

MACH is a control plane for agents; the operator hands tasks over to
MACH for implementation. From the operator perspective, the key entities
are tasks, messages, toolcalls, etc. Any other operator (aside from the
owner) would likely not be interested in the MACH-specific ontology.
UI-wise these may be labelled differently to present a friendlier UI/UX
to users. Therefore the internal ontology should NOT show up in users'
memogarden — potentially adding to their confusion; it represents the
chief agent's understanding of the system. It may be recorded in
memogarden as an agent-authored document/artifact (with custom metadata)
or as a File blob. Orders and Reports MUST show up in memogarden — being
auditable communication between operator and agent, they get MemoGarden
schemas.

## Resolved boundary (replaces the C5 checkpoint + options)

- **MemoGarden schemas (persisted, user-visible):** Order messages +
  orders profile; Report messages + reports profile; Doctrine artifacts
  + doctrine profile; Team/Agent membership; Session entities + fold
  events. Orders/Reports MUST show up — auditable operator↔agent
  communication.
- **MACH-internal (NOT memogarden schemas):** the Intel/Ops/doctrinal
  situational ontology — the chief agent's (and teams') understanding of
  the system. It never appears in users' memogarden as native schema
  types.
- **Recording the internal state (when warranted):** as agent-authored
  Artifacts (custom metadata) or File blobs — CONTENT with scope, not
  SCHEMA. E.g. a situational snapshot the chief agent publishes for the
  operator's review.
- **Presentation freedom:** MACH-specific concepts may be UI-labelled
  differently for friendlier UX; the internal ontology stays internal
  regardless of labels.
- **Multi-user implication recorded:** native MACH schema types would be
  globally visible to every principal and confusing to other operators;
  keeping the ontology internal (or as scopeable content) preserves
  their memogarden view.

## CC v4 consequence (resolves the round-2 tension)

CC v4's render source = the persisted plane only: Order/Report messages,
Doctrine artifacts, Team/Agent membership, Session/fold events, plus any
situational SNAPSHOTS the chief agent publishes as agent-authored
artifacts. The full internal model stays in MACH. The earlier "one
design pass, two consumers" framing is revised: the schema DESIGN PASS
still serves both (orders/reports/doctrine shapes), but the internal
ontology is MACH-private and CC v4 renders records, not the model.

## Changes

- Spec C → v3.1: replace the C5 checkpoint block with the resolved
  boundary (rationale quoted as governing); fold the CC v4 consequence
  into the CC v4 references; status header "v3.1 (2026-12-28): C5
  checkpoint RESOLVED — internal ontology stays MACH-private (recorded
  as agent-authored artifacts/blobs when warranted); Orders/Reports get
  MemoGarden schemas (auditable communication)".
- Roadmap (MD + HTML): W3 line updated — the C5 checkpoint is resolved
  (internal ontology MACH-private; recorded-as-content when warranted);
  W6 render-source note updated (persisted plane + situational
  snapshots as artifacts). No other roadmap changes.
