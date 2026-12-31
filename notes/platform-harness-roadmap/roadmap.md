# Platform & harness roadmap — Soil/Core platform, MACH, MASH, Control Centre v4

**RATIFIED ROADMAP** — ratified from the 2026-12-27/28 discussion (27/27
rulings + 2026-12-28 clarifications); living document, update as items
ship; provenance: discussion doc v2.3 + the 8-node annotated-export chain
(artifacts a3a36b08…5cb8b94a).

- MD (this file) = the agents' copy: plain, greppable. The HTML twin
  (`roadmap.html`) is the operator's copy. Both carry identical content;
  every change lands as ONE commit touching both (the parent session
  commits; builders do not run git).
- Discussion doc of record (rulings):
  `/home/kureshii/ngjunsiang/retreat-scan-20261223/work/advice/thread2-discussion.html`
  (v2.3 = 27/27 recorded rulings; the 2026-12-28 clarifications revise
  two readings — see C1/C2 below).

## How to read this roadmap

- **Living protocol.** Items move queued → in-flight → landed as they
  ship; each update is one commit covering MD + HTML in lockstep.
  Counts pinned "live 2026-12-26" (e.g. Note entity rows = 149) refresh
  from the owning lane's verify step, not from re-querying here.
- **Work items** carry: WHAT / WHY (ruling refs) / GATING / PROPOSED
  MONTH / SPEC POINTER / STATUS.
- **Months** align to the retreat execution plan (Dec–May,
  `work/artifacts/execution-plan.md`). It is now late December 2026 —
  December slots that never started are proposed for January.
- **Faithfulness rule.** Rulings are recorded as ruled, including
  reversals and descopes (Q13, Q15/Q26, Q25, and the 2026-12-28
  user_relation descope). No new design decisions are invented here;
  open choices are listed "OPEN — operator/design session".
- **Draft specs** live beside this file under `specs/` (authored by the
  same ratification lane; each carries the same status header and the
  same MD+HTML lockstep rule).

## Decision basis

One line per ruling; round noted; reversals flagged. Full text (comment
boxes included) lives in the discussion doc's answer manifest and the
minted chain's final export (5cb8b94a, the 27/27 canonical record).

| Q | Ruling (one line) | Lands in |
|---|---|---|
| Q1 | Add all four identity/place types (Person, Persona, Place, Project), **Project first** (most complete design); field-level design deferred (round 1) | W7 |
| Q2 | Write promotion/derivation rules as governance via RFC-017's provenance audit + the held RFC-020 v0.2 claim vocabulary (custody / derived / created); comment: "clarify promotion rules with me first — this part is hazy" → sequencing fixed by C4 (round 1) | W11 |
| Q3 | Fix `handle_edit` to emit EntityDelta so every mutation path audits; comment: refactor for consistency, prevent future drift (round 1) | W2 |
| Q4 | Write the relations-placement matrix; round-1 choice was "consolidate user_relation away (4 rows)" — **DESCOPED 2026-12-28** by C2: user_relation stays, reserved (round 1 + C2) | W10 |
| Q5 | Yes to both: **Note = facts contained_by parent**; document the two tombstone mechanisms side by side; the nightly recon automation minting Note ENTITIES is a bug — work order: fix → verify a nightly run → backport the 149 entities → retire Note entity type + schema (round 2) | W1 — **LANDED** — work order executed 2026-12-28→29 (see W1) |
| Q6 | Keep one "session" name, disambiguated by qualifier, until T3/T6 land; Terrarium sessions are Session entities with metadata; SessionEvent facts are Session-related events; future harness sessions intend to use/extend the Session entity schema (round 1 + comment) | W3/W4 design context |
| Q7 | `wd` = working directory; `brief` = briefing (fact) (round 1, fields) | W3/W4 |
| Q8 | Visibility-first — CC v4 quota bars + yellow/red surfacing; no hard block; doctrinal norm FIELDS settle in a future discussion; enforcement expected later (via cgroups, containers, etc.) (round 1 + comment) | W3 (ontology), W6 S3; enforcement parked |
| Q9 | Order = Message under certain schema constraints — basically the agent prompt under stricter requirements, military-orders-inspired format carrying task info, resource constraints, and coordination signals/measures (round 1, comment; storage shape settled by Q25) | W3/W4 |
| Q10 | Team = entity with membership edges to Agent entities (four live) (round 1) | W4 |
| Q11 | SendMessage queues when the target is busy/offline; reports persist as substrate facts (round 1) | W4 |
| Q12 | Task-scoped, strictly — listeners/watches get a different lifetime type (round 1) | W4 |
| Q13 | **Full-capability standalone** (in-memory teams/orders) — OVERTURNS the recommended "deliberately minimal" (round 1) | W4 |
| Q14 | Doctrine mirrors sysinfo by reference — sysinfo stays canonical (round 1) | W3/W4 |
| Q15 | **No** to the original MASH reading — operator reframe: MACH not only coordinates task handoff/delegation to agent teams but also **sequences tasks** to avoid exhausting on-device resources; MACH is task-focused; the operator does not manage agent sessions but hands tasks to the chief agent to coordinate its implementation (round 1, comment; D3 redraw ordered) | W4/W5 |
| Q16 | Seed the query-syntax design from the live semantic/search plane (round 1) | W8 |
| Q17 | Studio = MASH's studio UI; the apps-list entry resolves to it; Memogarden Studio will use MASH for sessions; project-studio is its old name, unused since "Projects" was repurposed (round 1 + comment; rename formalized by C1) | W5 |
| Q18 | Threads = generic relation-chain lens; tada v2's Projects tab stays task-specific (round 1) | W7 design context; thread ③ queue |
| Q19 | Document-plane boundary ruled now, on the notes' own boundaries: readly reads/annotates, formit fills, artilab edits, docling ingests (round 1) | W12 guardrail (thread ③ queue) |
| Q20 | Round 1: undecided ("remind me what memogarden#26 was"); round 2 comment RESOLVED: the Viewer feature is UI-side — custom fact/entity TYPE VIEWERS (Files render differently from Person, Event, ConversationLog) — NOT the #26 analyzer registry; separate concerns | W9 |
| Q21 | Mint as an unscoped Artifact derived_from the source artifacts, after annotations (thread ③/④ precedent) (round 1) | Landed as the annotated-export chain (originated_from edges; RFC-017 walk deliberately avoided) |
| Q22 | Run the T3+T6 recon batch now (cheap, gates the harness schema) (round 1) | **LANDED** — recon reports 2026-12-27 (see provenance links below) |
| Q23 | Living document — update in place as rulings land; exports carry state at export time (round 1) | Living protocol (this roadmap + the discussion doc) |
| Q24 | Migrate recon Note entities to Note facts (round 2) — superseded by the stronger Q5 work order | W1 — **SUPERSEDED** by Q5; the work order **LANDED** 2026-12-29 |
| Q25 | Plain Message facts + an orders metadata profile — **NOT** a separate `_type` extending Message (round 2; OVERTURNS the own-`_type` recommendation) | W3/W4 |
| Q26 | Different split — the operator hands tasks to the chief agent through an as-yet-unplanned chat app (may end up as a MACH sidebar); MASH is the agent harness used in Memogarden Studio, a different app (round 2) | W4/W5; chat app parked |
| Q27 | Chief agent **persistent across tasks** (continuity of coordination); team sessions remain task-scoped (round 3) | W4 |

2026-12-28 clarifications (these REVISE earlier readings):

| # | Clarification | Lands in |
|---|---|---|
| C1 | mg-project-studio: **RENAME app + repo** (RFC-009 artifact-collab purpose stays; new name picked at rename time); per Q17 the renamed Studio uses MASH for sessions | W5 |
| C2 | user_relation: **STAYS in schema, reserved for future features (e.g. user-defined relations); out of scope for now** — supersedes the round-1 "consolidate away" reading; Q4's remaining substance = the relations-placement matrix documenting current state incl. the reservation note | W10 |
| C3 | Packaging: this is a NEW living platform roadmap — **not** an extension of thread ③'s app-upgrade queue; cross-reference it, don't duplicate; living protocol = MD+HTML lockstep, one commit per update, update as items ship | this roadmap |
| C4 | Promotion rules: **BRIEFING FIRST** (spec D), operator corrects, THEN the rules doc gets written and ratified | W11 |

Provenance links:

- Discussion doc (rulings): retreat repo
  `/home/kureshii/ngjunsiang/retreat-scan-20261223/work/advice/thread2-discussion.html`.
- Minted annotated-export chain (8 Artifacts, one `originated_from` edge
  each; r3 = the 27/27 canonical record; unscoped per the operator
  ruling 2026-12-26):
  a3a36b08-5501-45c1-9312-71dc2a264963 (r1 export 1)
  → d74aaebb-7d5a-4978-b8de-6756616e85a5 (r1 2)
  → f4672ae9-3c8c-4580-bbdf-63b717b57f6f (r1 3)
  → 18dc84b6-98d6-4bc8-99e6-6ec798cfccb9 (r1 4)
  → d2a431f6-9aa0-4497-a903-cc8c22a81dc7 (r1 5)
  → 72dbbc10-1336-43d7-ab4b-19615f423be9 (r1 6)
  → c0c6960a-4b26-4741-8c18-8e5050241f45 (r2)
  → 5cb8b94a-0cac-47a1-979f-92813fc160bb (r3, 27/27).
  The first export additionally carries `originated_from` edges to the
  three source Artifacts: b0a7d939 (MemoGarden core design),
  653c591e (Control Centre dashboard), 42a7a065 (Agent harnesses).
- Companion advice docs (retreat repo `work/advice/`):
  `schema-explainer.md`, `control-centre-v4.md`, `harness-triage.md`,
  recon reports `recon-t3-t6-sessions.md` (T3/T6, Subagent A) and
  `recon-t1-t2-t4-zcode.md` (T1/T2/T4, Subagent B) — both landed
  2026-12-27 per Q22.

## Sequenced work items

### W1 — recon-Note fix lane

- **WHAT:** Fix the nightly recon automation (the "Daily reconciliation
  run" automation) to mint Note FACTS (`soil create_fact`,
  `_type="Note"`) with system_relation edges — NOT core entities.
  Verify a run observed + fact counts. Backport the 149 Note entities
  (live 2026-12-26) to Note facts. Retire all Note entities + the Note
  entity schema row. Refresh the discussion doc's §1.3/D2 counts after
  the backport. PREMISES CORRECTED 2026-12-28 (live verification; the
  12-27 "no relations" reading was WRONG): 147 of the 149 entities
  carried `explained_by` edges whose targets encode artifact + row (2
  orphans = the Lazada pair, edges deleted by stmt.unexplain 12-11), so
  no short-id-text resolution was needed; only 3/147 explained rows are
  also reconciled, making "contained_by the reconciled transaction"
  unexecutable — operator ruling: ARTIFACT PARENTING uniform
  (`contained_by` → the statement Artifact). The Note entity schema row
  never existed (Note was never in BASELINE_ENTITY_TYPES). Scope stamp:
  carried from each entity onto the fact's `metadata.scopes` (all
  Finances-scoped).
- **WHY:** Q5 ruling + work order (2026-12-27, operator-ordered bug
  fix); Q24 (migrate) superseded by the Q5 work order. 4 operator AUQ
  rulings 2026-12-28 (binding): (a) artifact-parent uniform for the
  backport; (b) the 2 Lazada orphans superseded WITHOUT minting;
  (c) re-explain = same text → no-op, changed text → supersede old
  fact + mint new + retarget the single edge; (d) deploy 12-28 with
  that night's run as the live gate.
- **GATING:** none — first lane.
- **PROPOSED MONTH:** immediate (first lane).
- **SPEC POINTER:** `specs/spec-A-recon-note-fix.md`
- **STATUS:** LANDED 2026-12-28 → 12-29 — deploy `562bc6c` ff-merged
  + pushed, `memogarden.service` restarted ~19:05, api suite 1565
  green (`stmt.explain` now mints a soil Note FACT + `explained_by` +
  `contained_by` → statement Artifact in one soil txn, zero core
  entities). Gate 12-29: the 05:00 nightly run was MISSED (machine
  asleep); operator ordered a manual fire + retirement of the
  automation — the manual fire rode the scheduler (day-pinned one-shot
  cron bump), dispatched 07:47 +08, succeeded 07:49 as a STEP-0 NO-OP
  (no pending statements → zero new annotations), so the gate was
  VACUOUS on new-annotation observation and the structural pre-checks
  (149/147/2) served; `automation-77826895` then DELETED — the nightly
  recon automation is retired (recurring missed runs on a sleeping
  machine), recon runs on-demand from now on; the planned guard window
  is superseded by that retirement. Backport applied 12-29 ~08:00
  (`scripts/backport_recon_note_facts.py --apply`): minted=147
  retargeted=147 retired=149 orphans-retired=2 failures=0; post-verify
  ALL PASS (149/149 Note entities superseded; 147 live
  `stmt-explain-backport` facts; 0 entity-sourced `explained_by` edges;
  147 `contained_by` fact→artifact edges; 3 spot-reads PASS;
  independent checks: 149 EntityDelta retirement facts, journal 296
  lines, 0 live Note entities). Discussion doc §1.3/D2/§1.7 counts
  refreshed + Q5 correction note recorded 12-29.

### W2 — delta-integrity lane (landed + deployed 12-30)

- **WHAT:** Make agent-side entity edits (`handle_edit`) emit
  EntityDelta facts (mirror the provider-path diff shape; restores the
  PRD's promise that all entity mutations audit). Fix the
  `conversation.fold()` live defect: it UPDATEs the entity row directly
  without updating hash/version and writes no EntityDelta (recon found
  the bare UPDATE at `memogarden-system/system/core/conversation.py:129`
  — G3-class defect). Tests for both. Note the RFC-017 interaction:
  deltas make provenance trees complete.
- **WHY:** Q3 ruling + comment (consistent entity-edit paths, prevent
  future drift); recon-t3-t6-sessions.md §2.1 defect finding.
- **GATING:** none; proposed alongside W1 for repo proximity (both
  touch memogarden-system).
- **PROPOSED MONTH:** Jan.
- **SPEC POINTER:** `specs/spec-B-delta-integrity.md`
- **STATUS:** landed 12-30 (api `4fc818b` / system `69aaddf`; merges api
  `2ad7002` / system `6515263`; suites 1680 api + 404 system
  parent-rerun; live check on scratch file-backed DBs: edit/no-op/fold
  deltas + hash transitions verified; **no-op edits now skip the primary
  write** so the delta stream reconstructs the chain — cascades still
  run (idempotent re-backfill, D8); **deployed to prod 12-30**
  (op-authorized restart; post-restart live auth check 200/200);
  follow-up: cascade sibling/member edits
  still write no EntityDelta)

### Slice — api#114 bcrypt pre-hash (landed + deployed 12-30)

- **WHAT:** Close bcrypt's 72-byte truncation window (api#114):
  `hash_password` pre-hashes with the sha256 **hexdigest** before
  bcrypt; `verify_password` dual-verifies (pre-hash first, legacy
  direct fallback). Schema-compatible; nothing at rest invalidated.
- **WHY:** api#114 (the last 37 secret chars of the 109-char
  embedded-id key format were hash-invisible; tamper demonstration).
- **GATING:** auth-path change → full verify gate (worktree + fresh
  subagent authoring with deletion bans; parent review; both suites;
  scratch live check with planted legacy-vintage hash).
- **PROPOSED MONTH:** Dec (pulled forward from the issue's "when
  convenient").
- **SPEC POINTER:** `specs/slice-api114-bcrypt-prehash.md`
- **STATUS:** landed 12-30 (api merge `3a48508`; branch
  `fix/api114-bcrypt-prehash` `11f9842`+`4151076`; suites 1695 api
  (+15 new tests) + 404 system; scratch live check ALL PROBES PASS —
  new mint verifies hexdigest-only at rest, planted legacy hash
  verifies via fallback; finding of record: legacy-vintage rows keep
  the beyond-window residual (bytes 73+ are not in a legacy hash)
  until rotation re-mints; **deployed to prod 12-30** (op-authorized
  restart bundling W2; post-restart live auth check 200 legacy loopback
  / 200 platform loopback / 200 public front; issue CLOSED)

### W3 — harness schema rail + ontologies (MACH/MASH steps 1–2)

- **WHAT:** Declare the harness schemas in TWO PLANES (C5 — operator
  review round 2, 2026-12-28). The **MemoGarden-persisted plane** —
  Agent identity (live shape `{label, owner, description?}` verified
  sufficient, C1), Team/Agent membership (Q10), Order/Report Message
  facts + the orders/reports metadata profiles (Q25/C3), Doctrine
  artifacts + the doctrine metadata profile (C2), Session entities +
  fold events — is added DIRECTLY to memogarden via the normal
  schema-modification workflow (schema registration does not exist in
  the API today; the protocol design is roadmap W13). The **Intel/Ops/
  doctrinal ontologies are MACH-INTERNAL schemas** — the chief agent's
  (and its teams') situational model, NOT memogarden schemas ("they do
  not necessarily map to user reality"). **C5 RESOLVED (v3.1, operator
  rationale 2026-12-28): the internal ontology STAYS MACH-PRIVATE** —
  it never appears in users' memogarden as native schema types; when
  warranted it is recorded as agent-authored Artifacts (custom
  metadata) or File blobs — content with scope, not schema. CC v4's
  render source = the persisted plane + any situational SNAPSHOTS the
  chief agent publishes as artifacts (records, not the model). The
  round-2 options (persistable presentable subset vs MACH API lane)
  are both superseded — neither is needed.
  Doctrinal ontology: norm FIELDS settle later (Q8 — as MACH-internal
  fields, C6); enforcement is future (cgroups/containers — parked).
  Orders schema = Message facts + an orders metadata profile (Q25;
  Q9's required content: task reference, resource constraints,
  coordination measures/signals, validity — military-orders-inspired
  format). Q7 fields: `wd` = working directory; `brief` = briefing
  (fact). Doctrine mirrors sysinfo by reference (Q14).
- **WHY:** harness-triage.md steps 1–2; execution-plan Dec slot
  "agent control harness-ontology" (never started → Jan); Q6/Q7/Q8/Q9/
  Q14/Q25 rulings; operator review round 2 (2026-12-28): C1–C6 — the
  two-plane internal/persisted split (C5), Agent-schema sufficiency
  verified (C1), Doctrine/Reports profiles (C2/C3), standalone includes
  device storage (C4); T3/T6 recon landed (Q22) so the schema gate is
  open.
- **GATING:** T3/T6 recon (done 2026-12-27); W10's matrix rides with
  this lane.
- **PROPOSED MONTH:** Jan (execution-plan slot).
- **SPEC POINTER:** `specs/spec-C-mach-v1.md` (slice spec:
  `specs/slice-w3-harness-schema-rail.md`)
- **STATUS:** LANDED 2026-12-30 — schema rail + ontologies on
  `feat/w3-harness-schema-rail`: team/session/sessionevent contracts
  NEW (Session closes the two-layer SOP gap), orders/reports profiles +
  doctrineProfile (documentation-profile pattern), `member_of` ledger
  row 13, harness.yaml domain doc, W10 matrix + MACH-internal
  ontologies v1 (structure-only, Q8 norm fields open) alongside. No
  SQL, no code, no migrations — additive declarations only; live probe
  10/10 PASS on the scratch rig (~/ngjunsiang/w3-schema-livecheck-20261230/).

### W4 — MACH v1

- **WHAT:** ActivateTeam(wd, brief, …) / Debrief verbs. Teams = entities
  with membership edges to Agent entities (Q10). **Introspection first**
  — context length + breakdown (gates CC v4 S3; T3's `db.sqlite` usage
  ledgers — `turn_usage` / `model_usage` / `tool_usage` — are the data
  source). SendMessage with a message queue when busy/offline +
  SendReport persisted as substrate facts (Q11). Chief-agent model: the
  operator hands tasks to the persistent chief agent (Q27); MACH
  sequences tasks to respect on-device resource constraints (Q15
  reframe). Task-scoped team sessions + a distinct lifetime type for
  listeners/watches (Q12 — type name OPEN). **Full-capability
  standalone**: in-memory teams/orders when unregistered (Q13 —
  overturns the recommended "deliberately minimal"; registration is the
  enhancement, not the floor). Orders = Message facts + orders metadata
  profile (Q9/Q25).
- **WHY:** Q10/Q11/Q12/Q13/Q15/Q25/Q26/Q27; harness-triage.md step 3;
  execution-plan Jan slot "agent control harness".
- **GATING:** W3 (schema + registration rail).
- **PROPOSED MONTH:** Jan.
- **SPEC POINTER:** `specs/spec-C-mach-v1.md`
- **STATUS:** HELD (op directive 2026-12-31) — sequenced AFTER
  memogarden-android (the satellite lane); spec stays READY
  (`specs/spec-C-mach-v1.md` §3); op go returns when android lands.

### W5 — Memogarden Studio (rename + MASH)

- **WHAT:** RENAME the mg-project-studio app + repo (new name picked by
  the operator at rename time; RFC-009 artifact-collab purpose stays —
  C1). The renamed Studio uses MASH for sessions (Q17/Q26). MASH v1
  verbs: Fold(start, end, summary), Rename, New Chat(start), SendMessage
  with reply_to; auto-expire stale reads. Fold = MemoGarden-native
  DELIBERATE compaction and the remedy for CC v4's red status; MASH
  ships only basic coding tools (experiments/implementation/recon stay
  with the control harness). MASH prompt patch per recon T2: the system
  prompt has no Studio-invisibility warning (it asserts terminal
  streaming — statement 1 in recon-t1-t2-t4) and today's SendMessage is
  agent-to-agent, so the patch must make SendMessage-to-user the named
  channel; patch surfaces exist (Custom System Prompt, Output Style,
  hooks, Desktop Context injection) without a runtime fork. Fold anchor
  contract PROPOSAL per recon T4: line-span + boundary snippets +
  verification, no char offsets (summary storage shape OPEN — see spec
  C's open list). Wireframe direction: Explorer/Studio v1 columns
  (Timeline / Viewer / Editor / Annotations). Studio artifact-routing
  policy: architecture → Map; frontend/design → Sketch/Wireframe/
  Component; spec/RFC → Artifact.
- **WHY:** Q15/Q17/Q26; C1 (rename); harness-triage.md step 4 + the
  Explorer/Studio v1 wireframe; recon T1/T2/T4 findings.
- **GATING:** W3 (schema rail — "do not build MASH UI before Steps 1–2
  and the T3/T6 investigations land"; T3/T6 landed).
- **PROPOSED MONTH:** Jan (studio harness; execution-plan Jan slots
  "agent studio harness", "Claude model config[?] for MASH"), Feb (UI).
- **SPEC POINTER:** `specs/spec-C-mach-v1.md` (MASH half)
- **STATUS:** queued

### W6 — Control Centre v4

- **WHAT:** Three-zone topology dashboard as a new tab in the existing
  operator console (read-only render over MemoGarden entities; agent-
  first: no private data path; offline stale-marker posture). S1 =
  Intel schema + hand-seed today's topology + static SVG render (edge
  style derived from entity state). S2 = Ops overlay (Reports/Blockers/
  Bugs/Edits/Builds fed by existing signals: devcd deploy webhooks,
  recon journals, sysinfo incident index; green/black colouring first).
  S3 = live agent lane (context-length lines, quota bars, yellow/red,
  Phases checklist) GATED on W4 introspection. Per
  `work/advice/control-centre-v4.md`; non-goals hold: no diagram
  editor, no topology auto-discovery, no S1 live probes, SDK stays a
  node type. Four unresolved page marks go back to the operator (shaded
  bar, second server box, second memogarden-sdk, the four Phases rows).
- **WHY:** CC v4 decision doc; the schema design pass serves both
  (orders/reports/doctrine shapes) — the Intel/Ops situational ontology
  itself is MACH-internal (C5 resolved).
- **GATING:** S1/S2 ride the W3 ontology pass — render source = the
  memogarden-persisted plane + situational snapshots the chief agent
  publishes as artifacts (C5 RESOLVED v3.1: the internal ontology
  stays MACH-private — records, not the model); S3 gated on W4
  introspection.
- **PROPOSED MONTH:** S1 Jan, S2 Feb, S3 with W4.
- **SPEC POINTER:** `work/advice/control-centre-v4.md` (retreat repo) —
  no dedicated draft spec in this lane.
- **STATUS:** queued

### W7 — memogarden-projects + identity/place plane

- **WHAT:** Project first — most complete design (Q1). Person/Persona/
  Place design pass deferred; Earth's geo rides the future Android
  Location lane. Project = new Core entity riding existing container
  semantics (`contained_by`, 52,397 live edges 2026-12-26); closing is
  explicit, dormant-not-closed per the notes.
- **WHY:** Q1 ruling; execution-plan Jan slot "memogarden-projects".
- **GATING:** none for the design pass. Implementation cross-references
  thread ③'s Projects slices (v2-queue #5–#7: Project entity + tab on
  the tada side; task→project association; multi-`follows_from`) —
  cross-reference, don't duplicate (C3). Q18 boundary: Threads = the
  generic relation-chain lens; the Projects tab stays task-specific.
- **PROPOSED MONTH:** Jan (design pass, execution-plan slot);
  implementation with tada v2 (thread ③ queue).
- **SPEC POINTER:** none dedicated — design pass against
  `plan/memogarden_prd_v0_11_0.md` and the notes' memogarden-projects
  design (Artifact b0a7d939, §memogarden-projects).
- **STATUS:** queued

### W8 — query-syntax design kickoff

- **WHAT:** Design kickoff for the query syntax (one of the three
  defining pillars, yet undesigned). Seeded from the live semantic/
  search plane (Q16): memogarden-search's `search` verb
  semantic/hybrid strategies are the substrate candidate.
- **WHY:** Q16 ruling; tension T-a.
- **GATING:** none — design only.
- **PROPOSED MONTH:** Feb.
- **SPEC POINTER:** none dedicated — design kickoff.
- **STATUS:** queued

### W9 — Viewer custom type viewers

- **WHAT:** UI-side per-type rendering in the Viewer: Files render
  differently from Person, Event, ConversationLog, etc. (Q20 as
  reframed round 2). NOT the memogarden#26 analyzer registry — separate
  concerns; #26's trigger and registry design stay their own lane.
- **WHY:** Q20 round-2 comment resolution (operator).
- **GATING:** with Viewer app work (no Viewer app build scheduled yet).
- **PROPOSED MONTH:** backlog.
- **SPEC POINTER:** none dedicated.
- **STATUS:** queued (backlog)

### W10 — relations-placement matrix

- **WHAT:** Write the relations-placement matrix documenting the
  CURRENT state: which store owns which edge kinds — soil.system_relation
  kinds (result_of, supersedes, contained_by, replies_to, reconciled_by,
  originated_from, triggers, explained_by, duplicate_of, superseded_by)
  vs core.user_relation — with the reservation note: user_relation
  STAYS in schema, reserved for future features (e.g. user-defined
  relations); out of scope for now (C2). Consolidation is OUT OF SCOPE.
  Scope-column input (v2.2 pointer): spec D §2a C's three-layer
  edge-kind-aware recording proposal — policy layer (this matrix /
  relations registry declares per-kind scope semantics: the 9
  whitelisted kinds inherit, non-whitelisted may-change tighten-only),
  audit layer (the provenance.py revision reads `system_relation.kind` +
  consults the policy), annotation layer (deliberate changes record
  child `metadata.scope_change` {from, to, via, at, reason}).
- **WHY:** Q4 as clarified 2026-12-28 (C2) — the round-1 "consolidate
  away" reading is superseded.
- **GATING:** rides with W3 (the harness schema declares relations and
  needs the matrix).
- **PROPOSED MONTH:** with W3 (Jan).
- **SPEC POINTER:** none dedicated — the matrix itself is the
  deliverable (doc, lands in this directory or docs/).
- **STATUS:** LANDED 2026-12-30 (rides W3) — the matrix is
  `notes/platform-harness-roadmap/relations-placement-matrix.md`.

### W11 — promotion-rules briefing → rules

- **WHAT:** Spec D is the BRIEFING: the two-layer model recap; the
  governing vocabulary (RFC-017 provenance audit + RFC-020 v0.2
  custody/derived/created claims); the live evidence cases — Event
  (fact→entity via verdict identity), Task (fact→entity via tada
  cutover), Session (SessionEvent→entity registration), Notification,
  docling File→Document→Artifact chain, and the recon-Notes case
  (entity used where a fact was intended — the ruled bug) — then DRAFT
  per-type promotion rules as proposals. The operator corrects the
  briefing FIRST; the rules doc is written and ratified only after.
- **WHY:** Q2 ruling + its comment ("clarify with me first"); C4
  (briefing-first sequencing).
- **GATING:** operator review of the briefing (the gate IS the
  sequencing).
- **PROPOSED MONTH:** Jan.
- **SPEC POINTER:** `specs/spec-D-promotion-briefing.md`
- **STATUS:** queued

### W12 — app-upgrade items (cross-reference)

- **WHAT:** readly v2 (newsletters, ebooks, PDF annotation), formit
  (PDF form fill), terrarium v2 (PWA install/uninstall, move tab to
  session, Android native viewer), tada v2 leftovers (Projects tab,
  schedule fields, event reviews), ZCode-related items. All live in
  thread ③'s living queue — cross-reference, no duplication (C3).
- **WHY:** Q19's document-plane boundary is the standing guardrail for
  that queue (readly reads/annotates, formit fills, artilab edits,
  docling ingests); Q18 keeps Threads vs Projects-tab separated there.
- **GATING:** owned by the thread ③ queue and its own recon reports.
- **PROPOSED MONTH:** per that queue's bands (Now–Dec, Jan, backlog).
- **SPEC POINTER:** `notes/app-upgrade-roadmap-v2/v2-queue.md` (+ the
  HTML twin — the operator's copy).
- **STATUS:** cross-reference — owned by thread ③'s living queue

### W13 — schema-registration protocol design

- **WHAT:** Design a protocol for third-party/self-declaring schema
  registration — what the harness notes' keystone line wanted ("declare
  its own Core schema; register schema with MemoGarden"). Today the API
  rejects it: custom schema registration is not implemented
  (`memogarden-api/api/handlers/core.py:215` +
  `api/handlers/soil.py:218` — verbatim "Custom schema registration not
  yet implemented."); app registration (client_app + agent mint)
  exists, schema registration does not. Prior art: the sessions-provider
  manifest-UPDATE precedent (schemas/sessions.yaml deploy note,
  2026-11-19 — registration has NO update path for derived capabilities,
  so a capability change needed a direct manifest UPDATE). Design
  questions for the discussion: what a schema declaration carries
  (entity types, edge kinds, fact profiles), who may register, how
  updates/versions work, and how registered schemas surface in schema
  docs vs runtime validation.
- **WHY:** the harness lane wanted self-declaring registration (the
  keystone line; spec C v2 step 1 records the corrected reading); any
  future external app wanting schema registration hits the same gap.
  Operator review 2026-12-28: discussion/roadmap list item, no build
  commitment.
- **GATING:** none.
- **PROPOSED MONTH:** design + discussion item, no commitment.
- **SPEC POINTER:** none dedicated — discussion/roadmap list item
  (cross-refs: `memogarden-api/api/handlers/core.py:215`,
  `api/handlers/soil.py:218`, `schemas/sessions.yaml` deploy note, spec
  C v2 step 1).
- **STATUS:** queued (discussion list)

### W14 — ZCode sessions provider (transitory import lane)

- **WHAT:** a ZCode sessions provider following the Claude-provider
  pattern (CLI-provider + export-importer): periodically import
  `~/.zcode/cli/db.sqlite` sessions — session/message/part → Session
  entity + event/usage facts per recon T3's mapping. Periodic import
  during the transitory phase; after the transition MACH/MASH is the
  primary surface and the ZCode + Claude providers remain only as
  gap-fillers (operator ruling 2026-12-28). Which parts of db.sqlite
  import and the exact fact shapes are this provider lane's own design
  work.
- **WHY:** operator review resolution (spec C v2: the ZCode→MemoGarden
  mirror-lane open item resolved via this provider); transitory-phase
  continuity of session history into memogarden; T3's mapping is
  already done.
- **GATING:** none (T3 recon done 2026-12-27).
- **PROPOSED MONTH:** transitory phase (before/as MACH lands).
- **SPEC POINTER:** none dedicated — provider lane design; cross-ref
  the Claude-provider playbook (sysinfo `61e629c`) +
  `recon-t3-t6-sessions.md` §1 (retreat repo `work/advice/`).
- **STATUS:** queued

## Explicitly parked

- **Chief-agent chat app design spike** (W4 adjunct): the as-yet-
  unplanned app the operator hands tasks through (Q26); may become a
  MACH sidebar — dashed in diagram D3. Design spike only, no build
  commitment.
- **Identity/place field-level design** (W7 adjunct): Person/Persona/
  Place fields + Earth geo (Android Location lane as the future source)
  — deferred by Q1 to a dedicated pass.
- **Norm enforcement mechanics** (Q8 comment): cgroups/containers and
  any hard-limit machinery — future; visibility-first (CC v4) is the
  ruled posture until then; doctrinal norm FIELDS also settle later
  (Q8).
- **NFT/social items** (thread ⑤ parked): out of this roadmap's
  scope; recorded in the retreat's social-layer triage.

## Living protocol

- This roadmap updates as items ship: statuses move queued → in-flight
  → landed; months adjust when reality diverges; the decision-basis
  table gains rows only if the operator adds rulings (new rounds get
  new Q-numbers in the discussion doc, which stays the rulings doc of
  record).
- MD + HTML in lockstep: every update is ONE commit touching both
  files (parent commits; builders do not run git).
- Counts pinned "live 2026-12-26" (Note entities 149, Note facts 881,
  contained_by 52,397, user_relation 4 explicit_link, and the rest of
  the discussion doc's pinned inventory) refresh from the owning lane's
  verify step — e.g. W1's verify refreshes §1.3/D2 counts — never by
  re-querying from this document.
- Reversals stay recorded: Q13 (full-capability standalone over the
  recommended minimal), Q15/Q26 (the MASH reading reversed), Q25
  (own-`_type` recommendation overridden), C2 (user_relation
  consolidation descoped). The decision-basis table is append-only in
  spirit: existing rows are corrected only via new rulings/clarifications.
- Minting: the discussion doc's exports are already minted unscoped
  (the 8-node chain, Q21/Q23); this roadmap and the draft specs mint as
  unscoped Artifacts after operator lookover (per the ratify spec) —
  the parent session owns that step.
