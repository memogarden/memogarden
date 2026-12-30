# Spec C — harness schema rail + MACH v1 (W3+W4), with the MASH/T2/T4 items

**Status: RATIFIED SPEC — operator ratification 2026-12-29 (operator-confirmed: review rounds = ratification); ratified from the 2026-12-27/28 discussion (27/27
rulings + 2026-12-28 clarifications); v2 (2026-12-28): operator review
incorporated (registration reality, introspection source, mirror-lane
resolution); v2.1 (2026-12-28): Open item 4 resolved — Fold storage
convention pinned (overlay model; refs + snippets + span hash;
triggered_by operator|agent|system); v3 (2026-12-28): operator review
round 2 — internal/persisted plane split, Doctrine/Reports profiles,
Agent sufficiency verified; v3.1 (2026-12-28): C5 checkpoint RESOLVED —
internal ontology stays MACH-private (recorded as agent-authored
artifacts/blobs when warranted); Orders/Reports get MemoGarden schemas
(auditable communication); living document, update as items ship;
W3 LANDED 2026-12-30 (feat/w3-harness-schema-rail — the §1
persisted-plane schemas declared in memogarden + §5 fold contract +
W10 matrix and the MACH-internal ontologies v1 declared as design
docs; live probe 10/10 PASS; W4/MACH v1 stays queued);
provenance:
discussion doc v2.3 + the 8-node annotated-export chain (artifacts
a3a36b08…5cb8b94a).**

| Field | Value |
|---|---|
| Spec id | spec-C-mach-v1 |
| Roadmap items | W3 (harness schema rail + ontologies) + W4 (MACH v1); carries the MASH harness half of W5 (T2 prompt patch + T4 Fold anchor contract) |
| Proposed timing | January (execution-plan slot for W3; W4 January) — MASH studio UI stays with W5 (Feb) |
| Status | W3 LANDED 2026-12-30 (schema rail + ontologies); W4 (MACH v1) queued |
| Pair | `spec-C-mach-v1.md` + `.html` (this pair, MD+HTML lockstep) |

## Goal

Make agent harnesses first-class MemoGarden citizens, in the triage's three
steps plus the MASH items this spec carries:

1. **Step 1 — the persisted-plane schemas, added directly to
   memogarden:** for this epic the harness's MEMOGARDEN-PERSISTED
   schemas (Agent identity — C1-verified; Team/Agent membership;
   Order/Report messages + the orders/reports profiles; Doctrine
   artifacts + the doctrine profile; Session + fold events) are added
   DIRECTLY to memogarden via the normal schema-modification workflow —
   the harness is a first-class memogarden citizen from birth, not a
   self-declaring external (schema registration does not exist in the
   API today; the protocol design is roadmap W13); standalone keeps
   local shapes (Q13; v3 C4: memory + device storage).
2. **Step 2 — ontologies (v3: the MACH-internal plane; v3.1: the
   boundary is RESOLVED):** the Intel + Ops + doctrinal ontologies are
   MACH-INTERNAL schemas (C5 — the situational model driving harness
   presentation, NOT memogarden schemas); CC v4's render source = the
   persisted plane + any situational SNAPSHOTS the chief agent
   publishes as artifacts — the internal model stays in MACH (§2,
   RESOLVED block).
3. **Step 3 — MACH v1:** ActivateTeam/Debrief task lifecycle, introspection
   first (gates CC v4 S3), SendMessage queue + SendReport persistence,
   chief-agent model, task sequencing, lifetime rules, full-capability
   standalone.
4. **MASH items:** the Studio harness with the T2 prompt patch (mandatory)
   and the T4 Fold anchor contract (PROPOSAL status).

## Ruling refs

- **Keystone (notes, page 10 — MACH closing lines):** "Needs to declare its
  own Core schema; register schema with MemoGarden during registration" ·
  "Designed as a harness that can integrate with Memogarden, or run
  standalone." v2 note (operator review 2026-12-28): schema registration
  does NOT exist today — the API rejects it (`memogarden-api/api/handlers/core.py:215`,
  `api/handlers/soil.py:218`, both verbatim "Custom schema registration
  not yet implemented."); for this epic the schemas go directly into
  memogarden and the registration-protocol want is carried by roadmap
  W13. Standalone = local shapes (Q13; v3 C4: memory + device storage
  such as IDB), not "the unregistered case".
- **Q25 (round 2, recorded inline) — the storage-shape reversal:** an Order
  is "Plain Message facts + an orders metadata profile (NOT a separate
  `_type`)" — this OVERRIDES the discussion's own-_type recommendation
  ("Own `_type` extending Message … like Email extends Note"); the reversal
  is part of the faithful record.
- **Operator's military-orders-format ruling (per the ratify spec):** an
  Order is basically the agent prompt under stricter requirements — a
  military-orders-inspired format carrying task info, resource constraints
  and coordination measures/signals; required profile fields: task
  reference, resource constraints, coordination measures/signals, validity.
- **Q10:** Team = entity with membership edges to Agent entities (four live
  Agent rows today). v3 (C1): the live Agent shape `{label, owner,
  description?}` is verified sufficient for v1 (4 rows, 2026-12-28) —
  membership attaches to these identity anchors.
- **Q11:** SendMessage/SendReport — delivery queues when the target is
  mid-task or offline; reports persist as substrate facts.
- **Q12:** "Session ends when task finishes" holds strictly — task-scoped
  team sessions; long-running listeners/watches get a DIFFERENT lifetime
  type.
- **Q13:** full-capability standalone — teams and orders run in memory when
  MemoGarden is absent (no dependency on the substrate for coordination).
  v3 (C4, operator clarification): "in memory" INCLUDES device storage
  (IDB, local files, device caches) — the intent is "works without
  MemoGarden persistence", not RAM-only.
- **Q14:** doctrine mirrors sysinfo by reference — sysinfo stays canonical;
  protocols are NOT migrated into MemoGarden entities.
- **Q8:** doctrinal norm-field shapes are NOT settled now (deferred); norm
  ENFORCEMENT is future work via cgroups/containers (roadmap "explicitly
  parked"). v3 (C6): the fields land as MACH-INTERNAL schema fields when
  the norms discussion does.
- **Q26 (round 2, recorded inline):** different split — the operator hands
  tasks to the chief agent through an as-yet-unplanned chat app (may end up
  as a MACH sidebar); MASH is the agent harness used in Memogarden Studio, a
  different app.
- **Q27 (round 3, recorded inline):** the chief agent is PERSISTENT across
  tasks (continuity of coordination); team sessions remain task-scoped.
- **Q22 (round 1):** the T3+T6 recon batch was sanctioned; both recon
  reports (2026-12-27) are this spec's evidence base — T3 as research
  input on what is tracked/calculable (v2: not a read target), recon B
  for the MASH items.
- **CC v4 (control-centre-v4.md §3–§4):** the Intel/Ops ontologies are the
  SAME ontologies MACH's Control block needs — one design pass, two
  consumers; CC S3 (live agent lane) is GATED on MACH introspection.
  v3 (C5): the ontologies are MACH-INTERNAL schemas, so the
  shared-design reading's RENDER PATH was the flagged tension. v3.1
  (RESOLVED): CC v4's render source = the persisted plane + any
  situational SNAPSHOTS the chief agent publishes as artifacts; the
  internal model stays in MACH. The "one design pass, two consumers"
  framing is revised: the schema DESIGN PASS still serves both (the
  orders/reports/doctrine shapes), but the internal ontology is
  MACH-private and CC v4 renders records, not the model (§2 RESOLVED
  block).
- **T2 finding (recon B):** ZCode's system prompt has NO statement that the
  user cannot read the session stream — statement 1 asserts the opposite
  (terminal-native default) — and the existing SendMessage tool is
  agent-to-agent, not user-directed. A MASH deployment must patch/augment
  the prompt.
- **T4 proposal (recon B §4.4):** the Fold anchor contract — line-span +
  boundary snippets + verification, no fragile ids, no character offsets —
  is a PROPOSAL feeding the Fold API design, not a decided shape.
- **Offline-first stance (AGENTS.md core philosophy; triage §1):** the
  schema bridge must degrade gracefully offline — standalone operation is
  the floor, MemoGarden persistence the enhancement; no dead ends.
- **Operator review round 2 (2026-12-28; pinned brief
  `spec-C-v3-corrections.md`) — six points C1–C6, incorporated in this
  v3:**
- **C1 — Agent-schema sufficiency (VERIFIED):** the live shape
  `{label, owner, description?}` (4 Agent rows, owner = the operator
  principal b5e8aed3…; instances js-xiaomi-zcode, readly, control,
  tada-importer-lane; no group_id, no derived_from) IS sufficient for
  v1 as the identity anchor; Team membership (Q10) attaches to these;
  the per-agent harness-internal config (model binding, tool endowment,
  quotas) is MACH-internal state keyed by agent uuid — it needs no
  memogarden fields; extension stays open (Agent data is an open dict;
  fields add via update_data if memogarden-side capability stamps are
  ever needed).
- **C2 — Doctrine = Artifact type + doctrine metadata profile** (AGREE —
  no own schema for v1): doctrine is authored content; the Artifact type
  already carries hash-chain versioning, doc_class, scopes, and an open
  data dict; the profile carries the doctrine-specific fields
  (applicability, effective/superseded dates, norm fields when the
  norms discussion lands — Q8 defers those). Revisit trigger: only if
  norm ENFORCEMENT later needs first-class queryable structure at scale
  (metadata json_extract + indexes likely suffices at personal scale).
- **C3 — Reports = Message facts + reports metadata profile**, symmetric
  with Orders ("command gives orders, control sends reports" —
  non-exhaustive; these two underpin the comms skeleton: orders
  command → control/teams, reports control/teams → command; other
  message types exist but are not part of the skeleton).
- **C4 — Q13 clarified:** standalone persistence includes DEVICE STORAGE
  (e.g. IDB) — the intent is "works without MemoGarden persistence",
  not RAM-only; teams/orders persist to whatever local storage the
  harness has (IDB/local files/device caches).
- **C5 — THE TWO-PLANE RULING (restructures this spec):** Intel/Ops/
  doctrinal ontologies are MACH-INTERNAL schemas — NOT memogarden
  schemas ("they do not necessarily map to user reality") — modelling
  the chief agent's (and its teams') understanding of the situation and
  determining how the control harness presents information to the user;
  the design splits into the MemoGarden-persisted plane (Order/Report
  messages + profiles, Doctrine artifacts + profile, Team/Agent
  membership, Session + fold events) and the MACH-internal plane (the
  Intel/Ops/doctrinal situational model); the CC v4 render path is the
  flagged CHECKPOINT (§2, Options 1/2). v3.1: that checkpoint is
  RESOLVED by operator rationale (§2's RESOLVED block) — the Options
  are superseded.
- **C6 — open-items disposition:** nothing beyond the two schema planes
  needs an immediate answer; each remaining open's deferral point is
  stated (Open items); the ONLY gate at Items 1–2 is the C5 checkpoint
  (v3.1: RESOLVED — §2).

## Design

### 1. Harness Core schema — added directly to memogarden (step 1)

**Declaration draft — the harness's memogarden-persisted schemas (v3: the
PERSISTED plane of the two-plane split, §2), field level where ruled, OPEN
where not.** Schemas are documentation grammar; entity data is
schemaless JSON (the recurrence.yaml lesson), so declarations are additive
data conventions over the existing stores, not new tables.

- **Agent** (entity type — exists live, 4 rows; v3 C1: the live shape is
  VERIFIED sufficient for v1). The live shape, queried 2026-12-28:
  uniform `{label, owner, description?}` across all 4 rows — owner = the
  operator principal (b5e8aed3…); instances: js-xiaomi-zcode, readly,
  control, tada-importer-lane; no group_id, no derived_from. The
  finding: **sufficient for v1 as the IDENTITY ANCHOR** — Team
  membership (Q10) attaches to these entities, and the per-agent
  harness-internal config (model binding, tool endowment, quotas — the
  "unit config, loadout") is MACH-internal state keyed by agent uuid
  (per the C5 internal-plane ruling); it does not need memogarden
  fields. Extension path stays open: Agent data is an open dict — if
  memogarden-side capability stamps are needed later, fields add via
  update_data.
- **Team** (NEW entity type — Q10). An entity with membership edges to
  Agent entities. Proposed fields: label, status (active/debriefed/retired
  — proposal), plus the team's task reference. The membership edge is new
  relation vocabulary: proposed kind `member_of` (Team→Agent), registered in
  the relations ledger (`schemas/relations.md` maintenance rules — kinds are
  operators, backward-looking SVO per RFC-020 Part I; the exact kind name is
  a ledger decision, not a new mechanism).
- **Order** (NOT a new type — Q25). Message facts (`_type="Message"`) plus
  an **orders metadata profile**. Message facts natively carry
  `{native_id, sender, recipient, channel, message_type, in_reply_to,
  subject, fragments, content_type, body, sent_at, edited, quote_preview,
  attachments}` (live shape, recon A §1.5 item 4) — threading
  (`in_reply_to`) comes free. The orders profile is REQUIRED to carry, per
  the operator's military-orders-format ruling:
  1. **task reference** — the task/order the message tasks (references the
     team's task);
  2. **resource constraints** — models, tools, quota/budget limits;
  3. **coordination measures/signals** — deconfliction (who may touch what,
     when) and signals;
  4. **validity** — the order's validity window/conditions.
  Profile fields ride fact `metadata` (the orders profile) with data
  remaining Message-shaped — the Q25 ruling's storage split.
- **Doctrine** (v3 C2 ruling: Artifact type + doctrine metadata profile —
  NO own schema for v1). Doctrine is authored content: the Artifact type
  already carries hash-chain versioning, doc_class, scopes, and an open
  data dict; a doctrine metadata profile carries the doctrine-specific
  fields (applicability, effective/superseded dates; norm fields land
  when the norms discussion does — Q8 defers those). Mirror-by-reference
  holds (Q14): doctrine records reference sysinfo paths (e.g.
  `PROTOCOLS.md` sections) rather than migrating protocol text; sysinfo
  stays canonical. Revisit trigger: only if norm ENFORCEMENT later needs
  first-class queryable structure at scale (metadata json_extract +
  indexes likely suffices at personal scale).
- **Report** (SendReport persistence — Q11; shape RULED v3, C3). Reports
  = Message facts (`_type="Message"`) + a **reports metadata profile** —
  symmetric with Orders, the same constrained-Message pattern mirrored
  across the command↔control axis ("command gives orders, control sends
  reports" — non-exhaustive; these two underpin the comms skeleton:
  orders command → control/teams, reports control/teams → command;
  other message types exist but are not part of the skeleton). The v2
  ActionResult alternative is superseded by this ruling. The Q11 ruling
  pins persistence-as-facts; the reports profile's own field list
  confirms at the design session (mirroring the orders profile's four).

**Added directly to memogarden for this epic (v2 — operator review).**
Schema registration does NOT exist in the API today: app registration
(client app + agent mint; RFC-018 enrollment) exists, but custom schema
registration is rejected at both sites — `memogarden-api/api/handlers/core.py:215`
and `api/handlers/soil.py:218`, verbatim "Custom schema registration not
yet implemented." So for this epic the harness's persisted-plane schemas
(the Team entity type, the `member_of` edge kind, the orders/reports
fact profiles, the doctrine artifact profile) are added DIRECTLY to
memogarden via the normal schema-modification workflow
(schema docs + relations-ledger update; the memogarden-schema skill) —
the harness is a first-class memogarden citizen from birth, not a
self-declaring external. The keystone line's registration want is real
but unimplemented: designing that protocol is the NEW roadmap item W13
(schema-registration protocol design — discussion/roadmap list), for
which the manifest-UPDATE precedent (schemas/sessions.yaml deploy note,
2026-11-19: registration has NO update path for derived capabilities —
needed a direct manifest UPDATE) is prior art. Per the round-1 operator
correction (2026-12-28): the Session entity is the GENERIC app-session
entity for any stateful app — Terrarium is the first instance;
memogarden-studio's agent sessions will be Session entities too (T6
option (a) confirmed). v3 (C5): the direct add covers the PERSISTED
plane only — the Intel/Ops/doctrinal ontologies are MACH-internal (§2)
and add nothing to memogarden.

**Standalone floor (Q13 + offline-first; v3 C4 reword).** Full capability
without MemoGarden: teams and orders run locally — memory + DEVICE
STORAGE such as IDB (the operator's round-2 clarification: "in memory"
includes cached/device storage; the intent is "works without MemoGarden
persistence", not RAM-only). Teams/orders persist to whatever local
storage the harness has (IDB, local files, device caches) — the local
shapes keep the same conventions the memogarden schemas document. When
the substrate is unreachable, coordination continues and persistence
catches up on reconnect (offline-first stance: queue locally, sync
later; loopback fallback posture). v2 note stands: there is no
registration step to switch on — when integrated, the schemas are simply
already in memogarden.

### 2. The two planes + the ontologies (step 2; v3 — operator review round 2, C5; v3.1 — boundary RESOLVED)

**The C5 ruling: the Intel/Ops/doctrinal ontologies are MACH-INTERNAL
schemas — NOT memogarden schemas** ("they do not necessarily map to user
reality"). They are internal schemas in MACH, modelling the chief agent's
(and its teams') understanding of the situation, and determining how the
control harness presents information to the user. Spec C's design
therefore splits into TWO planes:

1. **MemoGarden-persisted plane (user-visible)** (the ruled pieces —
   declared in §1): Order messages + the orders profile (Q25), Report
   messages + the reports profile (C3), Doctrine artifacts + the
   doctrine profile (C2), Team/Agent membership (Q10 — Agent entities
   live, C1-verified), and Session entities + fold events (round-1
   correction 4). Orders/Reports MUST show up — auditable
   operator↔agent communication, hence MemoGarden schemas.
2. **MACH-internal plane** (NOT memogarden schemas): the Intel/Ops/
   doctrinal situational ontology — the chief agent's (and teams')
   understanding of the system (live state, resource accounting,
   engagement geometry), driving harness presentation. It NEVER appears
   in users' memogarden as native schema types.

**Recording note (v3.1):** the internal state, when warranted, lands in
memogarden as agent-authored Artifacts (custom metadata) or File blobs —
CONTENT with scope, not SCHEMA (never native schema types in users'
memogarden) — e.g. a situational snapshot the chief agent publishes for
the operator's review.

**Multi-user implication (v3.1):** native MACH schema types would be
globally visible to every principal and confusing to other operators;
keeping the ontology internal (or as scopeable content) preserves their
memogarden view. **Presentation freedom:** MACH-specific concepts may be
UI-labelled differently for friendlier UX; the internal ontology stays
internal regardless of labels.

The ontology content below is Plane-2 material — kept from v2, now under
the internal-plane framing:

- **Intel ontology** (shared CONTENT with CC v4's design; control-centre-v4.md §3): Host,
  Server, Code repository, Reverse proxy, API, Authentication,
  Authorization, SDK/API Client, DNS server.
- **Ops ontology** (shared): Reports, Obstacles/Blockers, Bugs,
  Edits/Merges, Builds/deployments, Code push, Agent team (one colour per
  provider in CC v4's rendering).
- **Status and deployment state are fields** on those entities; edge style —
  solid vs dashed, dark vs light blue, ended — derives from them at render
  time (the diagram is a projection of entity state, not a stored picture;
  render source per the RESOLVED plane boundary below, v3.1).
  CC v4's non-goals hold: no diagram editor, no topology auto-discovery, no
  S1 probes, SDK stays a node type.
- **Doctrinal ontology** (MACH-specific): coordination measures =
  deconfliction (who may touch what, when); consumption norms = token/cost
  budgets per team and provider; triggers = auto-activation conditions (a
  team activates without being told); allocations = resource assignment
  (models, tools, quota). **Norm-field shapes are OPEN (Q8 deferred)** —
  the December/January ontology pass declares the ontology's STRUCTURE and
  the orders profile; consumption-norm fields settle when the operator
  returns to norms (v3: as MACH-internal schema fields — C6; open-dict
  friendly evolution). Enforcement mechanics (cgroups/containers) stay
  parked.

**RESOLVED (v3.1) — the plane boundary (operator rationale).** The C5
checkpoint (v3 — the flagged CC v4 tension: persisted presentable
subset vs MACH API, Options 1/2) is RESOLVED by the operator's
rationale (2026-12-28, pinned brief `spec-C-v31-corrections.md`),
quoted near-verbatim as the GOVERNING text:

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

Consequence (the checkpoint's Options 1/2 are both superseded — neither
a presentable-subset persistence lane nor a MACH API lane): the
internal ontology stays MACH-private (the §2 lists); when warranted it
is recorded in memogarden as agent-authored Artifacts (custom metadata)
or File blobs — CONTENT with scope, not SCHEMA; the memogarden-schema
plane is Orders/Reports/Doctrine/membership/sessions (§2); CC v4
renders the persisted plane + published situational snapshots —
records, not the model.

### 3. MACH v1 (step 3)

Feature order per triage step 3: **introspection first**, then **SendMessage
with message queue + SendReport**, then unit config/loadout.

- **Introspection (FIRST — gates CC v4 S3).** Expose context length +
  context breakdown per agent session. Data source (v2 — operator
  review): the MODEL PROVIDER's API responses (usage payloads — token
  classes, context accounting), extracted per provider adapter (Z.ai/
  GLM, Anthropic, OpenAI, custom — matching the MACH model-config
  feature list). MACH is provider-agnostic and machine-portable: NO
  dependency on `~/.zcode/cli/db/db.sqlite`, NO assumption ZCode is
  installed or used — consistent with Q13 full-capability standalone and
  the per-provider colour/legend model in CC v4. Research input (recon A
  T3, repositioned v2 — what is tracked/calculable, NOT a read target):
  ZCode's own usage ledgers — `turn_usage` (per `(session, turn_id)`:
  six token classes incl. cache creation/read tokens,
  `computed_total_tokens`, `context_exceeded`, TTFT, model request/retry
  and tool call/error counts), `model_usage` (per model request:
  provider/model/variant, agent, finish_reason, token classes, retries),
  `tool_usage` (per tool call: tool_name, approval_status, timing,
  output/stdout/stderr bytes, `truncated`) — the field list informs what
  MACH should extract/carry from provider responses (CC v4's S3
  breakdown: context-length lines, per-provider quota bars, yellow/red
  statuses).
- **ActivateTeam(wd, brief, …) / Debrief.** The task lifecycle verbs:
  spawn a team with a working directory + briefing; after-action review on
  close. Parameter semantics (what exactly `wd` and `brief` bind to) were
  ruled in round 1 — the canonical record is the annotated-export chain;
  read the exact binding from that record at design time rather than
  re-deriving it here.
- **SendMessage queue + SendReport.** Delivery queues when the target is
  mid-task or offline (Q11); reports persist as substrate facts (Q11).
  SendMessage exists agent-to-agent in ZCode today; queueing and SendReport
  are new.
- **Chief-agent model (Q26/Q27).** The operator does not manage agent
  sessions — they hand tasks to the persistent chief agent, which
  coordinates implementation and sequences tasks to respect on-device
  resource constraints. MACH serves the CHIEF AGENT's coordination; the
  command surface is a conversation with the chief agent (chat app
  unplanned, dashed in D3 — see Open items). The chief agent is a
  long-lived component (Q27); agent-team sessions it sequences stay
  task-scoped (Q12).
- **Task sequencing constraints.** The chief agent sequences task-scoped
  team sessions to respect resource constraints (the operator's Q26
  reframing: "coordinates implementation and sequences tasks to respect
  on-device resource constraints") — sequencing consumes the introspection
  plane (context load, quota state) and the doctrinal allocations when
  norm fields settle.
- **Lifetime rules (Q12).** "Session ends when task finishes" (the notes'
  margin annotation, kept verbatim) is the team-session contract, enforced
  at Debrief. Long-running listeners/watches are a DISTINCT lifetime type
  (ruled); its name is open (Open items).
- **Unit config / loadout** (last in the feature order): per-team model +
  tool endowment — v3 (C1): MACH-INTERNAL state keyed by agent uuid (the
  Agent entity is the identity anchor; the loadout needs no memogarden
  fields).

### 4. MASH items (the Studio harness — W5's harness half)

- **MASH = the agent harness used in Memogarden Studio** (Q26): read,
  fold, thread, rename; light work only — "basic coding tools; leave
  experiments, implementation, recon work to control harness" (the notes'
  division of labour, kept verbatim). Fold is MemoGarden-native
  DELIBERATE compaction (ZCode already auto-summarises long context; MASH
  makes it explicit and invokable), and folding is the designed remedy for
  CC v4's red status. MASH verbs: Fold(start, end, summary) · auto-expire
  stale reads · New Chat(start) · Rename · SendMessage(reply_to). MASH is
  a lens surface — to sessions what missy is to chat logs and artilab to
  artifacts.
- **T2 prompt patch (mandatory for any MASH deployment).** The T2 finding:
  no statement anywhere in the assembled system prompt tells an agent the
  user cannot read the session stream; statement 1 ("Text you output
  outside of tool use is displayed to the user…") asserts a terminal-native
  default; the existing SendMessage tool is agent-to-agent ("use SendMessage
  with to: '<agentId>'"). The patch must make SendMessage-to-user the
  channel and prose-not-reliably-seen explicit. Patch surfaces with product
  precedent (no runtime fork): the `Custom System Prompt` injectionTarget
  section, Output Styles, hooks, and the Desktop Context injection. The
  patch lands in MASH (triage T2: "the prompt patch lands in MASH").
- **T4 Fold anchor contract (PROPOSAL — recorded, not decided).** The
  contract from recon B §4.4:

  ```
  Fold(target, start_line, end_line, summary)
    target     : absolute path + content hash captured at Fold time
                 (or, for session-stream content: message_id/part_id +
                 sequence, mirroring ZCode's boundaryId/summaryMessageId)
    start_line : 1-based, inclusive
    end_line   : 1-based, inclusive
    summary    : the fold's replacement text
    [derived]  : first_line_text, last_line_text  <- boundary snippets
                 (captured at Fold time from the target's current content)
    [derived]  : reopen pointer = (target, start_line, end_line)
                 analogous to <persisted-output>'s persistedPath
  ```

  Rules, each traced to observed evidence (recon B §4.4): never character
  offsets (no ZCode surface emits or consumes them); 1-based line numbers
  are the primary span (every read/search tool emits them); pin content
  identity at Fold time (path + hash); boundary snippets verify the anchor
  on unfold (mismatch = "anchor drifted", surfaced not silent); ambiguity
  guard (widen the span rather than trust a bare line number); for
  session-stream targets anchor at record ids, not lines; every fold
  summary carries its reopen pointer. STATUS: proposal — feeds the Fold API
  design in W5's studio work; where the summary STORES is now pinned (v2.1)
  — see the Fold storage convention subsection below.
- **Build gate (triage):** "Do not build MASH UI before Steps 1–2 and the
  T3/T6 investigations land." T3/T6 landed 2026-12-27 (both recon reports);
  the remaining gate is this spec's steps 1–2.

### 5. Fold storage convention (Open item 4 — RESOLVED 2026-12-28)

Operator ruling 2026-12-28, pinned in the convention brief
(`spec-C-open4-fold-convention.md`); v2.1 carries it as the Fold design
input for W5, completing the T4 anchor proposal above. Verbatim intent:
UI-wise the summary is clearly marked as a separate section; the original
messages/toolcalls are KEPT but not inserted into agent context; the
agent sees `Summary: <contents>`; summaries are treated as system
messages while metadata accurately tracks WHO triggered (operator |
agent; system if a future mechanism provides it) and the MESSAGE SPAN
covered; metadata exposes enough for the agent to RETRIEVE the original
span for investigation.

**The overlay model — originals untouched.** A fold is a SessionEvent
fact (kind `fold`), an OVERLAY on the session stream: original
events/messages are never deleted or reordered — facts stay immutable
(soil philosophy). The fold FACT is the record; the "system message"
treatment happens at CONTEXT-ASSEMBLY and UI render time, not in
storage:

- **Context assembler:** covered span refs are EXCLUDED from agent
  context; a single synthetic system-role message is rendered in their
  place: `Summary: <summary text>`.
- **UI:** the summary renders as a clearly-marked separate section with
  expand-to-original (the originals are one query away).

**Fact shape** (SessionEvent, kind `fold`):

| Field | Shape |
|---|---|
| `kind` | `"fold"` |
| `start_ref`, `end_ref` | span boundaries in the session stream — NATIVE message/event ids where the source provides them, ordinal positions otherwise (native preferred; default chosen by parent) |
| `start_snippet`, `end_snippet` | boundary content snippets captured at fold time (drift verification per the T4 anchor contract) |
| `span_count` | number of covered events (sanity check) |
| `span_sha256` | hash of the covered span content at fold time (drift detection — facts are immutable, but harness-side streams can be revised; the overlay mapping is what the hash protects) |
| `summary` | the summary TEXT, inline (thinnest-viable; the fact IS the summary record — no separate artifact; if summaries ever grow large, an optional content_path spill can be added later without schema change) |
| `triggered_by` | `operator` \| `agent` \| `system` — system RESERVED for a future auto-compaction mechanism (e.g. mirrored ZCode auto-summarisation would record triggered_by=system so the timeline shows it); MASH v1 makes folds deliberate, so mostly operator/agent |
| `summary_model` | optional — the model that authored the summary |
| `absorbs` | optional — refs of earlier fold facts subsumed by a RE-FOLD (see Re-folds) |
| standard provenance | contained_by the Session entity; metadata source/session/machine + actor fields |

**Agent retrieval path:** the fold fact exposes start_ref/end_ref +
span_count; the agent investigates by querying the session's event
stream over that ref range (contained_by the Session entity). The
summary block rendered to the agent also carries the refs (sufficient
metadata per the requirement). Humans: UI expand = the same query.

**Re-folds:** a new fold may cover a span that includes an earlier
summary's span (re-summarise as context ages). The earlier fold fact
STAYS (immutable history); the new fold lists absorbed folds in
`absorbs`; the context assembler applies the NEWEST covering fold per
span (older overlapping folds are superseded in view only).

**New Chat(start=`<frag>`)** composes with the same machinery: new
Session entity; the old session gains a fold covering everything up to
the split point ("new session = fold entire session" margin note); the
summary is mirrored into the new session's initial context.

**Plane note:** ConversationLog's existing fold/summary ops remain the
CHAT-LOG lane (different plane, per recon A's discipline finding) — no
conflict; the convention above is for session streams (Session entity +
SessionEvent facts), per T6 option (a).

**Generalization:** applies to ANY stateful app's session stream
(correction 4): refs are that app's stream identifiers; the convention
is app-agnostic by construction.

**Resolution note:** supersedes the earlier OPEN framing
(ConversationLog fold ops vs a new fold-record shape): the fold-record
shape wins — fold as an immutable SessionEvent overlay; Spec B's defect
fix remains independent of this convention.

## Open items

**Disposition (v3, C6 — the operator asked: anything that needs an
immediate answer beyond Items 1–2?): NO — nothing beyond the two schema
planes needs an immediate answer.** Each remaining open's deferral point
is stated below; fold summary storage is already RESOLVED (round 1, the
overlay convention). The Items 1–2 gate — the C5 checkpoint (the
internal-vs-persisted boundary, which shapes what — if anything —
persists) — is RESOLVED (v3.1, §2): the boundary is pinned, no gate
remains on the schema add.

1. **OPEN — norm-field shapes (Q8 deferred).** The doctrinal ontology's
   consumption-norm/trigger/allocation field shapes are not settled; the
   ontology pass declares structure only. Enforcement mechanics
   (cgroups/containers) are future and parked. v3 disposition:
   norm-field shapes are MACH-INTERNAL schema fields (C5), added when
   the norms discussion lands (the Q8 deferral stands); schema evolution
   is open-dict friendly — no immediate answer needed.
2. **OPEN — chief-agent chat app.** The operator hands tasks to the chief
   agent through an as-yet-unplanned chat app (Q26, dashed in D3); design
   spike — may become a MACH sidebar. v3 disposition: a UX spike; the v1
   interim handoff = orders as Message facts via /mg or CLI (already
   noted) — no immediate answer needed.
3. **OPEN — listeners/watches lifetime type name.** Q12 rules a distinct
   lifetime type for long-running listeners/watches; the type's name and
   declaration shape are unsettled. v3 disposition: designed when MACH
   first governs a long-running lane; governed lanes start outside the
   sequenced pool — no immediate answer needed.

### Resolved in review (2026-12-28)

- **RESOLVED — the ZCode→MemoGarden mirror lane (was Open 5).** Operator
  resolution: a ZCode sessions provider (the Claude-provider pattern:
  CLI-provider + export-importer) periodically imports ZCode sessions
  into memogarden during the transitory phase; post-transition MACH/MASH
  is the primary surface and the ZCode + Claude providers remain only as
  gap-fillers. The two-ledgers observation stands (recon A): the
  Action/ActionResult ledger records Core-side operations (recent
  Actions are Core API verbs, actor_type=agent), while harness tool
  calls live in ZCode's own store (`part type=tool`, `tool_usage`) —
  design details (which parts of db.sqlite import, fact shapes) are that
  provider lane's own work: roadmap W14 (queued). Cross-refs: the
  Claude-provider playbook (sysinfo `61e629c`, CLAUDE-EXPORT-INGEST.md);
  the T3 recon's schema findings (session/message/part → Session entity
  + event/usage facts mapping).
- **RESOLVED — Fold storage convention (was Open 4; 2026-12-28).** Fold
  storage convention pinned — see the Fold storage convention subsection
  (§5 above); kind `fold` SessionEvent + overlay model (originals
  untouched; the synthetic system-role summary renders at
  context-assembly/UI time).

## Verify

- **Schema:** the harness's persisted-plane schemas are added directly to
  memogarden (normal schema-modification workflow — schema docs +
  relations-ledger update; no API-side registration exists to run); a
  harness agent writes Team entities + membership edges + orders Message
  facts carrying the four required profile fields (task reference,
  resource constraints, coordination measures/signals, validity) +
  report Message facts under the reports profile (C3); the memogarden
  schema docs and the standalone local shapes (memory + device storage —
  C4) agree.
- **Introspection:** a live agent session reports context length +
  breakdown matching the provider's own usage payload (spot-check the
  adapter's extraction against raw provider API responses for each
  configured provider — Z.ai/GLM, Anthropic, OpenAI, custom) — CC v4
  S3's gate opens.
- **Lifecycle:** a task-scoped team session ends at Debrief (session ends
  when task finishes); a listener started under the distinct lifetime type
  persists past its task's end.
- **Standalone:** with MemoGarden unreachable, ActivateTeam/Debrief/
  SendMessage/queue operate locally — memory + device storage such as
  IDB (Q13 as clarified by C4); orders/doctrine/report persistence
  resumes on reconnect (offline-first).
- **Two planes (v3, C5; boundary RESOLVED v3.1):** the Intel/Ops/
  doctrinal situational model runs as MACH-internal state (no
  memogarden writes for it — recorded, when warranted, only as
  agent-authored Artifacts/File blobs); CC v4 S1/S2 render from the
  persisted plane + published situational snapshots.
- **Chief-agent model:** the chief agent persists across tasks (Q27) and
  sequences team sessions within resource constraints (Q26).
- **T2 patch:** a MASH-patched session's prompt names SendMessage-to-user
  as the channel (inspectable via the prompt-snapshot record,
  `runtime/prompt_snapshot`); agent behaviour follows the channel (a probe
  message reaches the operator, not just the stream).
- **T4 contract:** a proposed-shape fold round-trips (fold → verify boundary
  snippets → unfold via reopen pointer) on a test target; char offsets
  appear nowhere in the contract.
- Roadmap W3/W4 status → landed (MASH UI stays with W5).

## Rollback-or-revert note

- The schema add is additive (new type/edge kinds/profiles documented in
  the memogarden schema docs); revert = stop minting and retire created
  entities via supersession; fact persistence is never deleted. Schema
  docs are ordinary repo files — a shape correction after landing is a
  normal schema-docs commit (no registration rail to unwind; the rail's
  no-update-path constraint moves to W13's design as prior art).
- The T2 prompt patch is a prompt/config change (Custom System Prompt /
  Output Style / hooks surfaces) — reversible by restoring the previous
  prompt configuration.
- Introspection reads only the provider adapters' captured usage
  payloads (no ZCode-store reads, no writes under `~/.zcode/` — it holds
  live operator sessions); reverting the exposure removes only the CC S3
  feed.
