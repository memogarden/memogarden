# MACH-internal ontologies — v1 structure declaration (W3 step 2)

**Status: v1 STRUCTURE-ONLY declaration (2026-12-30). NOT memogarden
schemas — the C5 checkpoint is RESOLVED (spec C v3.1): the Intel/Ops/
doctrinal ontologies stay MACH-INTERNAL and add NOTHING to memogarden;
the governing boundary rationale is quoted below. Norm-field shapes are
OPEN (Q8 deferred — the fields land as MACH-internal schema fields when
the norms discussion lands, C6). Enforcement is parked (cgroups/
containers — roadmap). Living document; update as the ontology pass
matures.**

| Field | Value |
|---|---|
| Deliverable | W3 step 2 (slice-spec item 5 — `specs/slice-w3-harness-schema-rail.md`) |
| Governing spec | `specs/spec-C-mach-v1.md` §2 (the two planes; RESOLVED v3.1) |
| Boundary rationale | `specs/spec-C-v31-corrections.md` (operator, near-verbatim — quoted below) |
| Ontology content origin | CC v4 design doc (EXTERNAL, read-only): `/home/kureshii/ngjunsiang/retreat-scan-20261223/work/advice/control-centre-v4.md` §3 |
| Shapes pinned | entity vocabulary + fields-vs-render rules only; no field-level types beyond the pinned lists |

## The boundary (C5, resolved v3.1) — what plane this lives on

The Intel/Ops/doctrinal ontologies are **MACH-INTERNAL schemas — NOT
memogarden schemas** ("they do not necessarily map to user reality").
They model the chief agent's (and its teams') understanding of the
situation — live state, resource accounting, engagement geometry — and
determine how the control harness presents information to the user. The
harness lane's memogarden-persisted plane is separate and already ruled
(Team/Agent membership, orders/reports Message profiles, doctrine
Artifact profile, Session entities + fold events — spec-C §1); the
ontologies declared here are the OTHER plane.

The operator's rationale (2026-12-28, pinned brief
`specs/spec-C-v31-corrections.md`, "Operator rationale (governing,
near-verbatim)"; carried into spec-C §2's RESOLVED block) is the
GOVERNING text for this boundary:

> MACH is a control plane for agents; the operator hands tasks over to
> MACH for implementation. From the operator perspective, the key
> entities are tasks, messages, toolcalls, etc. Any other operator
> (aside from the owner) would likely not be interested in the
> MACH-specific ontology. UI-wise these may be labelled differently to
> present a friendlier UI/UX to users. Therefore the internal ontology
> should NOT show up in users' memogarden — potentially adding to their
> confusion; it represents the chief agent's understanding of the
> system. It may be recorded in memogarden as an agent-authored
> document/artifact (with custom metadata) or as a File blob. Orders
> and Reports MUST show up in memogarden — being auditable
> communication between operator and agent, they get MemoGarden
> schemas.

## Intel ontology (shared CONTENT with CC v4 §3)

Shared content with CC v4's design — the vocabulary originates in
control-centre-v4.md §3 (external path above; spec-C §2: "shared
CONTENT with CC v4's design"). The sharing is of CONTENT, not storage:
CC v4 renders from the persisted plane + published snapshots (below);
this ontology stays inside MACH.

- **Entity vocabulary:** Host, Server, Code repository, Reverse proxy,
  API, Authentication, Authorization, SDK/API Client, DNS server.
- **Status and deployment state (deployed / pending / inactive) are
  FIELDS on those entities.**
- **Edge style — solid vs dashed, dark vs light blue, ended — derives
  from those fields at render time.** The diagram is a projection of
  entity state, not a stored picture.
- SDK stays a node type. CC v4's non-goals hold (spec-C §2): no diagram
  editor, no topology auto-discovery, no S1 probes.

## Ops ontology (shared with CC v4 §3)

- **Vocabulary:** Reports, Obstacles/Blockers, Bugs, Edits/Merges,
  Builds/deployments, Code push, Agent team.
- CC v4 renders one colour per provider in its agent-team lane; the
  colour model is CC v4's rendering concern, not a field of this
  ontology.

## Doctrinal ontology (MACH-specific)

Four measures, MACH-specific (no CC v4 counterpart):

| Measure | Reading |
|---|---|
| Coordination measures | deconfliction — who may touch what, when |
| Consumption norms | token/cost budgets per team and provider |
| Triggers | auto-activation conditions (a team activates without being told) |
| Allocations | resource assignment (models, tools, quota) |

- **Norm-field shapes are OPEN (Q8 deferred).** This pass declares the
  ontology's STRUCTURE only; the consumption-norm/trigger/allocation
  field shapes settle when the operator returns to norms — landing as
  MACH-INTERNAL schema fields, not memogarden fields (C6); evolution is
  open-dict friendly.
- **Enforcement is parked:** cgroups/containers mechanics are future
  work (roadmap; Q8's visibility-first ruling stands — quota bars and
  yellow/red surfacing, no hard block).

## CC v4 consequence (v3.1) — render source

CC v4's render source = **the persisted plane + situational SNAPSHOTS
the chief agent publishes as agent-authored artifacts** — Order/Report
messages (+ profiles), Doctrine artifacts (+ profile), Team/Agent
membership, Session/fold events, plus published snapshots. **The full
internal model stays in MACH.** The earlier "one design pass, two
consumers" framing is revised accordingly: the schema DESIGN PASS still
serves both consumers (the orders/reports/doctrine shapes), but the
internal ontology is MACH-private and **CC v4 renders records, not the
model**. The v3 checkpoint's Options 1/2 (persistable presentable
subset vs MACH API lane) are both superseded — neither is needed.

## Multi-user implication + presentation freedom (v3.1)

- **Multi-user implication:** native MACH schema types would be
  globally visible to every principal and confusing to other operators;
  keeping the ontology internal (or as scopeable content) preserves
  their memogarden view.
- **Presentation freedom:** MACH-specific concepts may be UI-labelled
  differently for friendlier UX; the internal ontology stays internal
  regardless of labels.

## What this is NOT

- **No memogarden schema types are minted from this doc.** The
  memogarden tree gains nothing from it — no internal-ontology types,
  no schema-docs edits, no registry rows. This is the harness lane's
  verify point **"two planes"**: the Intel/Ops/doctrinal model adds
  NOTHING to memogarden schemas, and the ontology declaration lives
  only in `notes/`.
- Not an enforcement design (cgroups/containers — parked).
- Not a norm-field spec (Q8 — field shapes open until the norms
  discussion lands).

## Recording when warranted

The internal state, when warranted, lands in memogarden as
**agent-authored Artifacts (custom metadata) or File blobs — CONTENT
with scope, not SCHEMA** — never native schema types in users'
memogarden; e.g. a situational snapshot the chief agent publishes for
the operator's review.

## Sources

- `specs/spec-C-mach-v1.md` — §2 (the two planes; ontology content
  lists; RESOLVED v3.1 block), C5/C6 ruling refs
- `specs/spec-C-v31-corrections.md` — the governing operator rationale
  (quoted above) + the resolved boundary + the CC v4 consequence
- Roadmap W3 — `roadmap.md` (### W3 — harness schema rail + ontologies)
- CC v4 (external, read-only):
  `/home/kureshii/ngjunsiang/retreat-scan-20261223/work/advice/control-centre-v4.md` §3
  — the Intel/Ops vocabulary origin
