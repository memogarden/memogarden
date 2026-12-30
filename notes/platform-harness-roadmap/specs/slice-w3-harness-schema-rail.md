# Slice spec — W3 harness schema rail (persisted plane + ontologies + W10 matrix)

| Field | Value |
|---|---|
| Slice id | slice-w3-harness-schema-rail |
| Governing spec | `spec-C-mach-v1.md` v3.1 (RATIFIED 2026-12-29) — §1 (persisted-plane declarations), §2 (two planes), §5 (fold storage convention), Verify, Rollback |
| Roadmap item | W3 — harness schema rail + ontologies (MACH/MASH steps 1–2); **W10 relations-placement matrix rides with this lane** |
| Date | 2026-12-30 |
| Status | executing |
| Repo | root (`~/memogarden`) — worktree `/home/kureshii/.wt/w3-harness-schema`, branch `feat/w3-harness-schema-rail` |
| Pair rule | The governing spec + roadmap are MD+HTML pairs (lockstep, one commit); this slice spec is MD-only (the `slice-api114` precedent — slice specs have no HTML twin) |

## Scope

Declare the harness's MEMOGARDEN-PERSISTED schemas per spec-C §1 (two-plane
ruling C5/v3.1: the Intel/Ops/doctrinal ontology STAYS MACH-internal and adds
nothing to memogarden), plus the W10 matrix and the MACH-internal ontology
structure declaration. **No code changes** — schemas are documentation
grammar; entity/fact data is schemaless JSON (the recurrence.yaml lesson);
`system_relation` minting accepts any kind string (`system/core/relation.py`
validates only `user_relation` kinds — `{explicit_link}` — and user_relation
is RESERVED/out-of-scope per W10/C2).

## Deliverable set (files)

### New files

1. `schemas/types/entities/team.schema.json` — NEW Team entity contract.
   - Exemplar style: `agent.schema.json` / `notification.schema.json` —
     `allOf: [{$ref: entity.schema.json}, {properties: {_type: const "Team",
     data: {...}}}]`, draft-07, `$id https://schemas.memogarden.net/entities/team.schema.json`.
   - data: `label` (required), `status` (enum `active|debriefed|retired` —
     spec §1 proposal; lifecycle: activated for a task, debriefed at task end
     Q12, retired = soft-superseded via `entity.superseded_by`, not a delete),
     `task_reference` (the team's task — W4 binds it via ActivateTeam(wd, brief)).
   - Description carries the rulings: Q10 (Team = entity with member Agents),
     C1 (membership attaches to live Agent entities — identity anchors), Q12
     (task-scoped lifetime), the retirement path, and the no-op governance
     note (entity data is an open dict; additionalProperties stays open).
2. `schemas/types/entities/session.schema.json` — NEW Session entity contract.
   - Exemplar style as Team. Closes the two-layer SOP gap (Session is live
     since RFC-013 2026-11-19 but had no JSON contract).
   - data = the RFC-013 config block (sessions.yaml §SESSION CONFIG): `label`,
     `purpose`, `password_manager` (enum `1password|bitwarden|none`), `extra_extensions`,
     `links`, `desired_state` (enum `idle|rehydrated`).
   - Framing (correction 4 + T6 option (a)): Session is the GENERIC app-session
     entity for any stateful app; browser sessions are the first instance; the
     harness's agent sessions are Session entities too. LAYER-1 manifest fields
     (name/machine/state/pid/… — sessions.yaml) are daemon custody, NOT Core
     data; Core data = config block only; session entities stay null-scoped
     (session_entity rule — entities are config, not content).
3. `schemas/types/facts/sessionevent.schema.json` — NEW SessionEvent fact contract.
   - Exemplar style: `file.schema.json` / `document.schema.json` (newest-style
     facts contract — flat properties = the data payload, `_type` const,
     prose descriptions carrying load-bearing rulings).
   - data envelope (live importer shape, `sessions_importer/importer.py::_event_fact`):
     `event` (discriminator — open vocabulary: the RFC-013 §12.1 control/lifecycle
     events + the W3 `fold` kind), `ts`, `seq`, `actor`, plus open extras (the
     importer passes the whole event record through — the contract is
     deliberately OPEN, deviating from the closed `additionalProperties: false`
     newest-style on purpose; say why in the contract).
   - The `fold` kind — the §5 overlay convention, field for field: `start_ref`,
     `end_ref` (span boundaries — native message/event ids where the source
     provides them, ordinals otherwise), `start_snippet`, `end_snippet`
     (boundary content snippets captured at fold time — T4 drift verification),
     `span_count` (sanity), `span_sha256` (hash of covered span content at fold
     time — drift detection; facts immutable, harness streams revisable; the
     hash protects the overlay mapping), `summary` (inline text — thinnest-viable;
     optional content_path spill later, no schema change), `triggered_by`
     (enum `operator|agent|system`, system reserved for future auto-compaction),
     `summary_model` (optional), `absorbs` (optional — refs of earlier fold
     facts subsumed by a re-fold; older overlapping folds superseded in view
     only; the context assembler applies the NEWEST covering fold per span).
   - metadata: provider/source/stream=session/stream `events`/session/machine/
     actor/drained_at (importer convention) — documentation-only.
   - Overlay rules in prose: originals untouched (facts immutable, soil
     philosophy); summary renders as system-role `Summary: <text>` at
     context-assembly/UI time, never in storage; agent retrieval path =
     querying the session's event stream over start_ref..end_ref (contained_by
     the Session entity); New Chat(start) composes (fold entire old session up
     to the split point, mirror the summary into the new session's initial
     context); ConversationLog fold ops remain the chat-log lane (different
     plane — recon A discipline finding).
   - PageVisit stays OUT of this contract (separate live type, not in W3's
     ruled list — its own SOP gap, not this lane's).
4. `schemas/harness.yaml` — NEW top-level domain doc (README layout bullet:
   "Top-level `*.yaml` — per-domain data-model documentation including provider
   metadata conventions and relation diagrams").
   - Domain overview: the harness persisted plane (Team/Agent/membership,
     Order/Report Message facts + profiles, Doctrine artifacts + profile,
     Session entities + fold events).
   - The two-plane note: the Intel/Ops/doctrinal ontology is MACH-INTERNAL —
     never memogarden schema types; recorded when warranted as agent-authored
     Artifacts (custom metadata) or File blobs (content with scope, not
     schema); pointer to `notes/platform-harness-roadmap/mach-internal-ontologies-v1.md`.
   - Profile conventions: orders/reports ride fact `metadata` (Q25 storage
     split: profile fields ride metadata, data stays Message-shaped);
     doctrine rides Artifact `data.doctrine` (entities have no metadata
     column — entity table: `data JSON NOT NULL` only).
   - Standalone floor (Q13 + C4): teams/orders run locally (memory + device
     storage — IDB/local files/device caches) when MemoGarden is unreachable;
     local shapes keep the same conventions the memogarden schemas document;
     persistence catches up on reconnect (offline-first).
   - Relation diagram: Team/Agent `member_of` placement.
   - Verify-probe pointer (the scratch-rig probe recipe lives in the slice
     spec's Verify section — the probe is evidence, not schema).
5. `notes/platform-harness-roadmap/mach-internal-ontologies-v1.md` — the
   MACH-internal ontology STRUCTURE declaration (W3 step 2).
   - Status header: v1 structure-only declaration (2026-12-30); NOT memogarden
     schemas (C5 resolved v3.1 — governing rationale quoted from
     `spec-C-v31-corrections.md`); norm-field shapes OPEN (Q8 deferred — the
     fields land as MACH-internal schema fields when the norms discussion
     lands, C6); enforcement parked (cgroups/containers).
   - Intel ontology (shared CONTENT with CC v4 §3, control-centre-v4.md):
     Host, Server, Code repository, Reverse proxy, API, Authentication,
     Authorization, SDK/API Client, DNS server — status and deployment state
     are FIELDS on those entities; edge style (solid vs dashed, dark vs light
     blue, ended) derives from them at render time (the diagram is a projection
     of entity state, not a stored picture).
   - Ops ontology (shared): Reports, Obstacles/Blockers, Bugs, Edits/Merges,
     Builds/deployments, Code push, Agent team (one colour per provider in
     CC v4's rendering).
   - Doctrinal ontology (MACH-specific): coordination measures = deconfliction
     (who may touch what, when); consumption norms = token/cost budgets per
     team and provider; triggers = auto-activation conditions; allocations =
     resource assignment (models, tools, quota). Norm-field shapes OPEN.
   - CC v4 consequence (v3.1): render source = the persisted plane + situational
     SNAPSHOTS the chief agent publishes as agent-authored artifacts; the
     internal model stays in MACH (records, not the model).
   - Multi-user implication + presentation freedom (v3.1).
6. `notes/platform-harness-roadmap/relations-placement-matrix.md` — the W10
   matrix (rides with W3 per roadmap GATING).
   - The CURRENT state: soil.system_relation owns kinds 1–13 (supersedes,
     result_of, contained_by, `replies_to`, triggers, explicit_link,
     reconciled_by, explained_by, superseded_by, duplicate_of, originated_from,
     with_context, `member_of` — row 13, the newest placement example: designed
     on the ledger, minted via `Soil.create_relation`, zero storage change);
   - core.user_relation: engagement-signal store (RFC-002 v5, decay),
     `explicit_link` only, RESERVED for future features (e.g. user-defined
     relations) — out of scope for now (C2); consolidation OUT OF SCOPE.
   - Scope-column input (v2.2 pointer): spec D §2a C's three-layer edge-kind-aware
     recording proposal — policy layer (the matrix/registry declares per-kind
     scope semantics: the 9 whitelisted kinds inherit, non-whitelisted
     may-change tighten-only), audit layer (the provenance.py revision reads
     `system_relation.kind` + consults the policy), annotation layer (deliberate
     changes record child `metadata.scope_change` {from, to, via, at, reason}).
   - Land in `notes/platform-harness-roadmap/` (roadmap W10: "doc, lands in
     this directory or docs/") — keep harness docs together.

### Edits to existing files

7. `schemas/types/facts/message.schema.json` — add `ordersProfile` and
   `reportsProfile` documentation-profile properties (the
   `remediationRequestProfile` pattern — documentation-only, not data).
   - **ordersProfile** (Q25: Message facts + orders metadata profile — NOT a
     separate `_type`; OVERTURNS the own-_type recommendation; data stays
     Message-shaped): profile fields ride fact `metadata.orders` (namespaced
     sub-object), REQUIRED four fields per the military-orders ruling (Q9):
     `task_reference` (the task/order the message tasks — references the team's
     task), `resource_constraints` (models, tools, quota/budget limits), 
     `coordination` (deconfliction — who may touch what, when — and signals), 
     `validity` (the order's validity window/conditions). Body carries the
     human-readable order text (military-orders-inspired format); threading via
     `in_reply_to` comes free; sender = issuing side (command → control/teams),
     recipient = receiving team/chief agent.
   - **reportsProfile** (C3 symmetric — "command gives orders, control sends
     reports"; the v2 ActionResult alternative superseded): profile fields ride
     fact `metadata.reports`, four fields mirroring the orders four (the field
     list confirms at the design session): `task_reference` (the task/order the
     report is against), `status` (state of execution — open vocab, v1 pins
     no enum), `obstacles` (blockers encountered — Ops-ontology trace),
     `results` (what was produced/learned). Reports persist as substrate facts
     (Q11 persistence-as-facts).
   - Types: open (`string | object`) for the three non-reference fields — v1
     pins presence + semantics, not closed types; update_data-style evolution
     is open-dict friendly.
8. `schemas/types/entities/artifact.schema.json` — add `doctrineProfile`
   documentation-profile property.
   - Doctrine = Artifact type + doctrine metadata profile (C2 AGREE — no own
     schema for v1); doctrine is authored content; the Artifact type carries
     hash-chain versioning, doc_class, scopes, open data dict.
   - Profile rides Artifact `data.doctrine` (entities have no metadata column):
     `applicability` (what/who the doctrine governs), `effective` /
     `superseded` dates (ISO); norm fields DEFERRED (Q8 — land when the norms
     discussion does); **mirror-by-reference (Q14)**: doctrine records reference
     sysinfo paths (e.g. `PROTOCOLS.md` sections) rather than migrating
     protocol text — sysinfo stays canonical.
   - Revisit trigger (C2): only if norm ENFORCEMENT later needs first-class
     queryable structure at scale (metadata json_extract + indexes likely
     suffices at personal scale).
9. `schemas/types/entities/agent.schema.json` — description note only (no shape
   change): C1 verified sufficient (live shape `{label, owner, description?}` —
   4 rows, 2026-12-28, owner = operator principal b5e8aed3…); identity anchor
   for Team membership (`member_of`); per-agent harness-internal config (model
   binding, tool endowment, quotas) is MACH-internal state keyed by agent uuid
   — needs no memogarden fields; extension stays open (Agent data is an open
   dict — fields add via update_data if memogarden-side capability stamps are
   ever needed).
10. `schemas/relations.md` — row 13 + kind-notes section:
    - Registry row: `| 13 | `member_of` | Agent is a member of Team | passive-by | none | inert | entity → entity |`
    - Kind-notes `### member_of` section: Semantics (Agent is a member of Team —
      Q10; designed in spec-C §1; the roster-mint convention: a Team's mint
      stamps member_of edges from each member Agent to the Team); **direction
      reconciliation**: spec-C §1 proposed "(Team→Agent)" — the STORED operator
      direction follows the ledger's passive-by SVO convention (source = the
      member, mirroring `contained_by`); the spec's parenthetical described the
      roster-mint framing, not the storage direction; zero live edges exist
      until W4 mints them, so a later flip is free. Family: passive-by;
      Transitivity: none (no team-of-teams hierarchy in v1); Inheritance: inert
      (entities are config — scoping stamps at mint, never flows through the
      edge); Endpoints: entity → entity (Core entities, prefixed uuids).
11. `schemas/README.md` — no change (layout bullet already covers top-level
    YAML; the two-layer SOP is already stated).

## Parent-only steps (not subagent work)

- Roadmap status flips (W3 + W10 → landed) + spec-C status header update —
  MD+HTML lockstep, one commit.
- Commit structure: (1) schema rail commit (schemas/), (2) harness design docs
  commit (notes/ matrix + ontologies), (3) status flips commit.
- Verify + suites (below).

## Verify (spec-C Verify, W3-relevant points)

- **Schema (live probe):** a harness-shaped agent writes Team entities +
  membership edges + orders Message facts carrying the four required profile
  fields + report Message facts under the reports profile. Scratch rig: fresh
  `MEMOGARDEN_DATA_DIR` → `init_db()` → `get_core()` context; mint Agents →
  Team (status active + task_reference) → member_of edges (Agent→Team, via
  the soil system_relation API the sessions-importer uses) → orders Message
  (metadata.orders = four fields, data Message-shaped) → reports Message
  (metadata.reports) → doctrine Artifact (data.doctrine) → fold SessionEvent
  (data.event='fold' + §5 fields) contained_by a Session entity → read back,
  assert each contract point; zero prod writes (the machine is the prod host —
  MEMOGARDEN_DATA_DIR isolates).
- **Docs agreement:** the memogarden schema docs and the standalone local
  shapes agree (Q13/C4) — harness.yaml states the local-shape parity
  explicitly.
- **Two planes:** the Intel/Ops/doctrinal model adds NOTHING to memogarden
  schemas — the memogarden tree gains no internal-ontology types; the
  ontology declaration lives only in notes/.
- Roadmap W3/W10 status → landed (MASH UI stays with W5).

## Rollback-or-revert

- The schema add is additive (new type/edge kind/profiles documented in the
  schema docs); revert = stop minting and retire created entities via
  supersession; fact persistence is never deleted. Schema docs are ordinary
  repo files — a shape correction after landing is a normal schema-docs commit.
- No SQL DDL, no migrations, no EXPECTED bump (no core-side change), no
  system-repo code change; the only cross-repo protocol step is the schemas
  subtree push + system submodule pin bump (SOP ship step — keeps the mirror
  current; the JSON contracts are documentation-only, no runtime reads).
