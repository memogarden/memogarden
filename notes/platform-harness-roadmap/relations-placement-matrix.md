# Relations placement matrix (W10) — which store owns which kinds

**Status: v1 current-state matrix (2026-12-30); rides with W3 per the
roadmap GATING (the harness schema declares relations and needs the
matrix). Documents the CURRENT placement of the registry's thirteen
relation kinds across the two relation stores — no storage change is
proposed or made; consolidation is OUT OF SCOPE (C2). The Scope column
carries spec D §2a's provisionally accepted subset (v2.2) forward from
day one as PROPOSAL input, pending the prod-test gate's formal review.**

| Field | Value |
|---|---|
| Deliverable | W10 (roadmap) — rides with W3 (slice-spec item 6 — `specs/slice-w3-harness-schema-rail.md`) |
| WHY | Q4 as clarified 2026-12-28 (C2) — the round-1 "consolidate away" reading is superseded |
| Registry (placement authority) | `schemas/relations.md` — the ledger: registry table, per-kind notes, maintenance rules |
| Scope-column input | `specs/spec-D-promotion-briefing.md` §2a (v2.1 A/B rulings; v2.2 recording proposal + prod-test gate) — a BRIEFING, not ratified implementation |

## How to read this matrix

- **Reading is `source <kind> target`** — backward-looking SVO per
  RFC-020 Part I; the registry's five properties (Family, Transitivity,
  Inheritance, Endpoint types) live in `schemas/relations.md` and are
  not duplicated here except where load-bearing.
- **"Placement" = which table holds the kind's live machinery today**
  (the ledger's storage split). Kinds are CONVENTIONS, not constraints:
  neither relation table carries a CHECK on `kind`, and no kinds table
  exists — placement is registry ruling, not schema enforcement. The
  minting layer confirms this asymmetry: `Soil.create_relation`
  (`system/soil/database.py`) accepts ANY kind string on
  `system_relation` (no whitelist; a repeat `UNIQUE(kind, source,
  target)` triple resolves idempotently to the existing row), while
  core user-relation creation (`system/core/relation.py`) validates
  kind against `USER_RELATION_KINDS = {'explicit_link'}` (RFC-002 v5).
- **The Scope column is NOT part of the current-state placement.** It
  carries spec D §2a's provisionally accepted scope-change subset (v2.2)
  as PROPOSAL input — see the Scope-column section below.

## The matrix — registry kinds 1–13

The registry currently carries thirteen kinds. Twelve place in soil
`system_relation`; `explicit_link` (row 6) is the one kind whose
machinery lives in core `user_relation`.

| # | Kind | Reading (from the ledger) | Store | Scope (spec D §2a subset — PROPOSAL) |
|---|------|---------------------------|-------|--------------------------------------|
| 1 | `supersedes` | new version supersedes old | soil.system_relation | inherits (whitelisted) |
| 2 | `result_of` | result is result of action | soil.system_relation | inherits (whitelisted) |
| 3 | `contained_by` | item is contained by container | soil.system_relation | inherits (whitelisted) |
| 4 | `replies_to` | message replies to message | soil.system_relation | inherits (whitelisted — flagged judgment call in spec D) |
| 5 | `triggers` | source triggers artifact | soil.system_relation | inherits (whitelisted) |
| 6 | `explicit_link` | source links to target | **core.user_relation** | MAY CHANGE (default-deny; moot while reserved) |
| 7 | `reconciled_by` | transaction reconciled by statement row | soil.system_relation | inherits (whitelisted) |
| 8 | `explained_by` | statement row is explained by this note (the "explained" half of linked-or-explained) | soil.system_relation | inherits (whitelisted) |
| 9 | `superseded_by` | source statement row is superseded by the target row (row-level supersession) | soil.system_relation | inherits (whitelisted) |
| 10 | `duplicate_of` | source artifact is a duplicate of the target artifact; the target is canonical | soil.system_relation | inherits (whitelisted) |
| 11 | `originated_from` | source originated from target (obtained through actions that originated directly from it) | soil.system_relation | MAY CHANGE — tighten-only (per §2a A); the subjective-derivation lane |
| 12 | `with_context` | source was obtained through activity that occurred while the target was in context | soil.system_relation | default: may change (tighten-only) — not in the D-subset review; dormant, zero edges |
| 13 | `member_of` | Agent is a member of Team | soil.system_relation | default: may change (tighten-only) — registered after the D-subset review; ledger design says inheritance inert (see below) |

The nine whitelisted kinds are spec D §2a B's "carry unchanged" subset,
provisionally accepted under the prod-test gate (v2.2). Everything not
whitelisted defaults to MAY CHANGE with tighten-only per §2a A, until a
semantics review whitelists it — new kinds (`member_of`, row 13, this
lane) enter exactly that way.

## Store notes — soil.system_relation (the default store)

Immutable structural facts, idempotent on `UNIQUE(kind, source,
target)` (ledger storage split). Holds every registry kind except
`explicit_link`. The six original kinds (`supersedes`, `result_of`,
`contained_by`, `replies_to`, `triggers`, `explicit_link`) predate the
registry — their property assignments are retro-recorded descriptions;
`reconciled_by` was the first kind DESIGNED against the registry.
Endpoint types are an open vocabulary extended by registry ruling
(`stmt_row` is the first non-item/non-entity endpoint).

**Row 13 — `member_of`, the newest placement example.** Designed on the
ledger per its own maintenance rules (spec-C §1 — Q10: Team = entity
with membership edges to Agent entities): registry row + kind-notes
section, zero storage change, no new mechanism. Minting rides the
existing `Soil.create_relation` API (the same soil system-relation API
the sessions-importer uses) when W4 lands — zero live edges exist until
then. The stored direction follows the ledger's passive-by SVO
convention (source = the member Agent, target = the Team, mirroring
`contained_by`); spec-C §1's "(Team→Agent)" parenthetical described the
roster-mint framing — a Team's mint stamps `member_of` edges from each
member Agent to the Team — not the storage direction.

## Store notes — core.user_relation (engagement-signal store, RESERVED)

- **RFC-002 v5 engagement machinery:** user relations encode
  engagement/attention signals that decay by access pattern —
  `time_horizon` advances on access by `delta * SAFETY_COEFFICIENT`
  (1.2); a relation is alive while `time_horizon >= current_day()`.
  Kinds vocabulary: `{explicit_link}` only, enforced in
  `system/core/relation.py`. Currently dormant (4 rows at the
  2026-12-26 spec-D review).
- **The reservation note (roadmap W10, verbatim):** "user_relation
  STAYS in schema, reserved for future features (e.g. user-defined
  relations); out of scope for now (C2)."
- **Consolidation is OUT OF SCOPE** — the round-1 "consolidate user_relation
  away (4 rows)" reading is superseded by C2 (2026-12-28).
- In spec D's subset table the reserved kind reads: MAY CHANGE SCOPE
  (default-deny whitelist membership; moot while reserved).

## Scope-column input (v2.2 pointer) — spec D §2a C's three-layer recording proposal

**PROPOSAL input — spec D is a promotion-rules BRIEFING (W11), not
ratified implementation.** The layers below are how scope-change
recording is proposed to work; this matrix's Scope column is the policy
layer's day-one carrier ("the matrix's scope column carries it from day
one, pending the prod-test gate's formal review" — spec D §2a B, v2.2).
Statuses: §2a A RULED (v2.1 — scope may change along non-whitelisted
edges ONLY in the tightening direction; formal review ~mid-2027); B
provisionally accepted (v2.2 — prod-test gate); C resolved into this
recording proposal (v2.2).

1. **POLICY LAYER:** the relations registry (`schemas/relations.md` /
   this matrix) declares per-kind scope semantics — the 9 whitelisted
   kinds (must inherit) vs non-whitelisted (may change, tighten-only
   per A). The single source of truth the audit consults.
2. **AUDIT LAYER:** the `provenance.py` revision reads
   `system_relation.kind` (the edge kind is already on every edge — no
   per-edge extra storage needed for standard kinds) and consults the
   policy table; a mixed-scope child across a whitelisted edge =
   conflict (→ Triage, as today); across a non-whitelisted edge =
   legitimate tighten IF annotated (3), else flagged for review.
3. **ANNOTATION LAYER:** deliberate scope changes record on the CHILD
   item: `metadata.scope_change = {from, to, via: <edge kind>, at:
   <timestamp>, reason}` — making deliberate changes visible, auditable,
   and distinguishable from accidental mixed-scope trees.

Note on rows 12–13: neither kind is in the D-subset review's table —
`with_context` (registered 2026-12-10) PREDATES that review but was
absent from its live-kinds enumeration, and `member_of` (this lane,
2026-12-30) POSTDATES it. Under B's default both enter as
may-change (tighten-only) pending semantics review. `with_context` is
dormant (zero edges, no minter); `member_of`'s ledger design already
pins inheritance INERT (entities are config — scoping stamps at mint,
never flows through the edge), which a future semantics review can
weigh when deciding whitelist membership.

## Sources

- `schemas/relations.md` — the registry + maintenance rules + storage
  split (the placement authority; readings quoted from the registry
  table)
- Roadmap W10 — `roadmap.md` (### W10 — relations-placement matrix;
  WHAT/WHY/GATING; the reservation note; C2 and Q4 in the decision
  basis)
- `specs/spec-D-promotion-briefing.md` — §2a B (the live-kinds subset
  table + prod-test gate, v2.2) and §2a C (the three-layer recording
  proposal, v2.2); A ruled v2.1
- `specs/spec-C-mach-v1.md` — §1 (member_of design — Q10 Team
  membership)
- `system/core/relation.py` — RFC-002 v5 `USER_RELATION_KINDS`
  (`{'explicit_link'}`); `RelationOperations.create` validates kind
- `system/soil/database.py` — `Soil.create_relation` (no kind whitelist
  on system_relation; idempotent on the `UNIQUE(kind, source, target)`
  triple)
