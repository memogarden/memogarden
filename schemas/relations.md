# MemoGarden relations registry

The canonical registry of relation kinds: one row per kind, five properties
each (rulings 2026-12-08, transaction reconciliation spec §8). Kinds are
**conventions, not constraints** — neither relation table carries CHECK
constraints on `kind`, and no kinds table exists. Enforcement (CHECK
constraints, a kinds table) is deferred until a second consumer needs it —
naming conventions now, schema when necessary.

Two caveats to read the properties with:

- The six live kinds (`supersedes`, `result_of`, `contained_by`,
  `replies_to`, `triggers`, `explicit_link`) **predate this registry**; their
  property assignments here are retro-recorded descriptions of existing
  behavior, not designs that shaped the behavior. `reconciled_by` is the
  first kind designed against the registry.
- `stmt_row` is the **first endpoint type that is neither item nor entity**
  (row 7 below) — until it, every relation endpoint referenced a prefixed
  soil `item.uuid` or core `entity.uuid` (see schemas/README.md). Endpoint
  types are an open vocabulary, extended by registry ruling.

## Design home

The provenance-ontology design — the principles (backward-looking SVO,
kinds-are-operators, ref-vs-relation, causal distance in the provenance
family), their rationale, and the 2026-12-17 derivation-epistemics ruling —
lives in `plan/rfc_020_provenance_ontology_v0_1.md` (Part I consolidates
the ratified 2026-12-10 rulings; Part II is the provisional
derivation-epistemics ruling). This file remains the kind LEDGER: registry
table, per-kind notes, first-live-pairings, maintenance rules. Property
changes to designed kinds still require the kind's own ruling amended
first (Registry maintenance).

## Storage split

- **Core `user_relation`** holds exactly one kind: `explicit_link`. It is the
  engagement-signal table (time horizons, RFC-002 decay), currently dormant.
- **Soil `system_relation`** holds every other kind. Immutable structural
  facts, idempotent on `UNIQUE(kind, source, target)`.

## Registry

Reading is `source <kind> target`. Family is active (source acts on target)
vs passive-by (source is positioned by target — provenance). Transitivity is
whether kind-level algebra claims A→B→C ⇒ A→C (`strict`), explicitly denies
it (`none`), or leaves the join to a documented resolver
(`resolver-joinable`). Inheritance is whether the source inherits
classification decisions through the edge.

| # | Kind | Reading | Family | Transitivity | Inheritance | Endpoint types |
|---|------|---------|--------|--------------|-------------|----------------|
| 1 | `supersedes` | new version supersedes old | active | strict | inert | item → item |
| 2 | `result_of` | result is result of action | active | none | inert | item → item |
| 3 | `contained_by` | item is contained by container | passive-by | none | inherits | item → item/entity |
| 4 | `replies_to` | message replies to message | active | none | inert | item → item |
| 5 | `triggers` | source triggers artifact | active | none | inert | entity → item |
| 6 | `explicit_link` | source links to target | active | none | inert | entity/entity → entity/entity |
| 7 | `reconciled_by` | transaction reconciled by statement row | passive-by | none (resolver-joinable) | inherits | entity/stmt_row → stmt_row |
| 8 | `explained_by` | statement row is explained by this note (the "explained" half of linked-or-explained) | passive-by | none | inert | entity → stmt_row |
| 9 | `superseded_by` | source statement row is superseded by the target row (row-level supersession — e.g. the 29-Jul card-migration manifest's rows re-presented on the replacement card's statement) | passive-by | none | inert | stmt_row → stmt_row |
| 10 | `duplicate_of` | source artifact is a duplicate of the target artifact (byte-identical or content-identical document); the target is canonical | passive-by | none | inert | entity → entity |
| 11 | `originated_from` | source originated from target (obtained through actions that originated directly from it) | passive-by | none | inert | open (item/entity → item/entity) |
| 12 | `with_context` | source was obtained through activity that occurred while the target was in context | passive-by | none | inert | open (item/entity → item/entity) |
| 13 | `member_of` | Agent is a member of Team | passive-by | none | inert | entity → entity |

## Kind notes

### `supersedes`

Soil amend version chains — every amend writes the new version with a
`supersedes` edge back to the version it replaces (73k+ rows, the densest
kind). Strict: the chain is a total order per fact, and A→B→C names exactly
that order — readers resolve to the live head rather than expanding
transitive closure (the superseded-400 retry contract, system#14, walks the
chain hop by hop). Inert: an old version never inherits the new version's
classification; the live head is the only classified fact.

### `result_of`

ActionResult → Action audit edges (provider-run bookkeeping). A result is
provenance-of-execution, not derivation — the provenance tree builder uses
`result_of` for run bookkeeping (see the reconciliation spec §3). Inert.

### `contained_by`

Attachments → emails, chat scoping, any "this lives inside that" placement.
Inheritance: derived knowledge inherits its container's classification
transitively (RFC-017 §4.4) — a fragment inside a contained_by message is
scoped by the message's scopes, never independently. Transitivity stays
`none`: the inheritance is resolver behavior (walk the containment chain),
not claimed edge algebra.
- **Endpoints** — "item → item" was the registry's retro-record, but
  fact → entity edges predate the record as well: a documentation fix
  under Registry maintenance (2026-12-29, tada#7 docs rider). Live
  pairings: SessionEvent/PageVisit → core Session entity (sessions-importer
  — the session's own diary) and explain-Note → core Artifact entity
  (stmt.explain since the 2026-12-29 W1 backport, 147 edges). The stored
  address grammar follows `target_type`: item targets are `soil_`-prefixed
  on both sides; entity targets are a PLAIN `entity.uuid` (the `/mg` fact
  read returns them `core_`-prefixed — `_fact_relations_by_source`,
  api/handlers/soil.py).
  Live since 2026-12-30 (api `38759f5` restart + tada webapp `3004f75`
  deploy, bundle `index-B2ODM9Wk.js`): the third pairing — tada live-task
  Note → core Task entity through `/mg/drain` (tada#7). At
  done-conversion that edge retargets to the Event FACT, so one note's
  edge moves item → entity to item → item across its life.

### `replies_to`

Email/message threading. Inert: a reply's classification is its own;
threading shapes reading order, not scoping.

### `triggers`

Remediation requests and trigger artifacts: an entity or event caused a
trigger artifact to exist (e.g. a Message triggering a remediation request —
see `message.schema.json`'s `remediationRequestProfile`). Note the endpoint
asymmetry: entity → item, the first kind whose source is an entity. Inert.

### `explicit_link`

The only kind in core `user_relation` — the RFC-002 engagement machinery
(time horizons, decay) lives there, currently dormant. Endpoint-flexible by
design: either side may be an entity or an item (the table's `source_type` /
`target_type` accept `item | entity`). Everything else in this registry
lives in soil `system_relation`.

### `reconciled_by`

Transaction ↔ statement-row reconciliation (transaction reconciliation spec
§5, rulings 2026-12-08). Joins the passive-by provenance family alongside
`contained_by`: reconciliation is provenance/evidence, not derivation.

- **Endpoints** — `source` = core Transaction entity uuid (`source_type` =
  `entity`); `target` = the content-addressed row ref
  `stmt_row:<artifact_uuid>#^<table_fp>:<row_key>` with `target_type` =
  `stmt_row` — the registry's first non-item/non-entity endpoint type
  (statement rows are fragments embedded in artifact data, never minted
  entities). Stored in soil `system_relation`; idempotent on
  `UNIQUE(kind, source, target)`.
- **Transitivity: none (resolver-joinable).** `tx → row ref → artifact →
  tree decision` is one documented resolver join; transitivity is resolver
  behavior, not claimed relation algebra.
- **Inheritance: inherits.** Unanimous origins → the transaction inherits
  the origins' standing decision silently; conflicting origins → inheritance
  is blocked (the tx keeps its pre-link public/unscoped default) and the
  conflict surfaces once for operator designation; a pin outranks everything
  (RFC-017 §4.4). A tx's edges form a star with exactly one designated
  inheritance origin.
- **Row-centric completeness** (ruling 6): every statement row must be
  linked or explained; a statement artifact is reconciled when every row is.
  Unreconciled transactions surface nowhere — cash transactions
  legitimately have no row.
- **The relation row stays dumb.** Creation-time audit context (content
  version at reconciliation, tx entity version, match method, confidence,
  actor) lives in the attributed RFC-010 Action that created the link. No
  version stamps on the relation itself — content addressing gives finer
  survival than version pinning (a link survives any artifact edit that
  leaves the row untouched; only a change to that row dangles it, loudly).

**Row↔row transfer legs (operator ruling 2026-12-11)**

- **No Transaction entity exists for own-account transfer rails** (DBS
  standing-instruction bill-funding, card bill payments paid from the
  funding account) — the row reconciles to its COUNTERPART row on the
  sibling account's statement. First applied to the monthly DBS SI →
  UOB One Account → UOB credit-card chain (operator series request
  2026-12-11).
- **Edges are written BIDIRECTIONALLY** — each row is reconciled by the
  other (both rows need coverage under the row-centric rule; a
  one-directional edge leaves the source-side row open).
- **Inheritance: inert for stmt_row sources** (rows are fragments
  embedded in artifact data — no scope classification to inherit; only
  entity sources carry the RFC-017 §4.4 inheritance semantics).
- **Consumers:** completeness counts row-source edges' targets as
  linked; the console renders them "↔ statement row <shortref>";
  match.candidates' `linked` map stays target-side per artifact.
- **Writing:** `/mg reconcile` with the source row address in the `tx`
  field (overloaded; unreconcile symmetric) — verb-validated, audit
  Action rides the op.

### `explained_by`

Statement-row explanation (operator ruling 2026-12-09; shipped in
memogarden-api `19ab188`). A row with no transaction behind it — a bank
fee, an interest adjustment — is covered by a free-text note instead of
a transaction link: the "explained" half of the coverage rule's
linked-or-explained. The second kind designed against the registry, and
the second consumer of the `stmt_row` endpoint grammar (`reconciled_by`'s
pointer, byte for byte).

- **Endpoints** — `source` = a core Note entity uuid (`source_type` =
  `entity`); `target` = the same content-addressed row ref
  `stmt_row:<artifact_uuid>#^<table_fp>:<row_key>` `reconciled_by`
  uses (`target_type` = `stmt_row`). Stored in soil `system_relation`.
- **Creation** — `/mg stmt.explain` mints the Note (`data: {text,
  scopes}` — the artifact's scope uuids copied in) and writes the edge,
  idempotent per row: re-explaining updates the existing Note's text
  instead of minting a second note+edge pair; `/mg stmt.unexplain`
  deletes the edge but keeps the Note (delta-tracked history).
  Attribution rides the op's audit Action plus `metadata.actor` on the
  edge (reconcile's pattern).
- **Family: passive-by** — joins the provenance family alongside
  `contained_by` and `reconciled_by`: the note exists as evidence for
  the row (why no transaction exists), positioned by the row it
  explains rather than acting on it. The kind name reads target-first
  ("row explained by note"), so the note → row edge direction is the
  name's passive.
- **Transitivity: none.** Note → row is a leaf join with no defined
  resolver continuation (unlike `reconciled_by`'s row → artifact →
  tree-decision join); nothing composes through it.
- **Inheritance: inert.** The note inherits nothing through the edge —
  it carries a copy of the artifact's scopes at mint time
  (`data.scopes`), and its classification is its own.
- **Not reconciliation.** The edge never satisfies `reconciled_by`
  lookups; completeness counts explained rows as covered-but-unlinked
  — linked-or-explained extends ruling 6's coverage rule, not the
  reconciliation semantics.

### `superseded_by`

Row-level supersession (operator ruling 2026-12-09). When a statement's
rows are re-presented on a later statement — the 29-Jul card-migration
manifest's rows re-appearing on the replacement card's statement — the
superseded copies are marked rather than left as a second live set the
coverage rule would demand linking twice. The third kind designed
against the registry, and the first with a `stmt_row` SOURCE
(reconciled_by joined as the second stmt_row-source kind 2026-12-11):
both endpoints are content addresses.

- **Endpoints** — BOTH content addresses, the first such kind:
  `source` = the SUPERSEDED row's
  `stmt_row:<artifact_uuid>#^<table_fp>:<row_key>` ref (`source_type` =
  `stmt_row`); `target` = the SUPERSEDING row's ref in the same grammar
  (`target_type` = `stmt_row`). Allowed because endpoint types are
  free-text (`reconciled_by` extended the open vocabulary with the
  target side; this kind extends the source side) — no schema change.
  Stored in soil `system_relation`; idempotent on
  `UNIQUE(kind, source, target)`.
- **Creation** — a maintenance script writes the edges as direct soil
  writes (no `/mg` verb), probing the UNIQUE triple first so re-runs
  are no-ops. The registry leads the data: relations may not exist yet
  for all corpora.
- **Family: passive-by** — alongside `reconciled_by` and
  `explained_by`: the superseded row is positioned by the row that
  re-presents it, not acting on it. Unlike `explained_by`'s
  target-first passive, the kind name reads source-first ("row A is
  superseded by row B") and the edge direction matches the name
  directly.
- **Transitivity: none.** Re-presentations can chain (A superseded by
  B, B by C), but the kind claims no closure — consumers resolve
  chains hop by hop; no A→C algebra.
- **Inheritance: inert.** The superseding row inherits nothing through
  the edge — each row's coverage and classification is its own.
- **Semantics** — a superseded row is excluded from auto-linking
  (match.candidates skips it, reporting `rows_superseded_skipped`,
  descriptor `supersession: row-level`) and from the open counts;
  stmt.completeness counts it as its own state (neither linked nor
  explained nor open — complete = linked-or-explained-or-superseded).
- **Not artifact-level dedupe.** The edge is row-scoped: both
  artifacts stay live — the 29-Jul manifest remains a first-class
  statement artifact; only its re-presented rows stop counting as open
  coverage debt.
- **Provenance** — the 29-Jul card-migration manifest (card ****5724 →
  ****1907): its rows re-presented on the replacement card's
  statement; operator ruling 2026-12-09 marks the superseded copies
  instead of double-linking the same economic row.

### `duplicate_of`

Artifact-level corpus dedupe (operator ruling 2026-12-09). When two
Artifact entities hold the same document — byte-identical bytes or
content-identical content — the dedupe run marks the loser as a
duplicate of the kept winner instead of deleting it: the relation
keeps the copy LINKED so its location stays discoverable ("identical
documents must be linked so we know where they are" — operator ruling
2026-12-09). The fourth kind designed against the registry, and the
first soil `system_relation` kind with an entity on BOTH sides —
until row 10, entity/entity endpoints lived only in core
`user_relation`'s `explicit_link` (row 6). Also the first kind
retro-documented from live data rather than alongside its first run:
35 edges existed before this row did.

- **Endpoints** — `source` = the superseded/duplicate Artifact entity
  uuid (`source_type` = `entity`); `target` = the kept canonical
  Artifact entity uuid (`target_type` = `entity`). Stored in soil
  `system_relation`; idempotent on `UNIQUE(kind, source, target)`.
- **Creation** — maintenance scripts write the edges as direct soil
  writes (no `/mg` verb, so no docs/api.md surface), probing the
  UNIQUE triple first so re-runs are no-ops, rollback-logged. The
  registry follows the data here — see Provenance.
- **Family: passive-by** — alongside `contained_by`, `reconciled_by`,
  `explained_by`, `superseded_by`: the duplicate is positioned by the
  canonical artifact it duplicates (the winner is the fact that makes
  the loser redundant), not acting on it. The kind name reads
  source-first ("artifact A is a duplicate of artifact B") and the
  edge direction matches the name directly.
- **Transitivity: none.** The dedupe kept-rule resolves chains at
  write time: losers always point at the final winner, never chained.
  Verified against the live data — the ×9 e-cs-card group is 8 losers
  all pointing at the single winner; across all 35 edges, no
  `duplicate_of` source is another relation's target.
- **Inheritance: inert.** The superseded entity keeps its own scopes
  and history; the winner's classification flows nowhere through the
  edge.
- **Semantics** — the loser also carries the core entity column
  `superseded_by` pointing at the winner (35/35 in the live data);
  relation + column together mean the copy is out of circulation but
  not gone — a reader tracking down every copy of a document still
  finds where it lives. Distinct from row-level supersession
  (`superseded_by`, row 9): that kind marks re-presented rows between
  two LIVE statement artifacts; this kind collapses whole duplicate
  artifacts into one canonical survivor.
- **Provenance** — 2026-12-09 corpus dedupe maintenance runs: 35
  relations, 12 byte-identical + 23 content-identity losers → 26 kept
  winners.

### `originated_from`

Origin provenance for items obtained THROUGH a source context rather than
contained by it (operator ruling 2026-12-10: name + semantics; the fifth kind
designed against the registry, and the first registered under the
kind-as-operator principle with a generalization mandate).

- **Semantics** — answers "where did this come from?" at direct-action
  distance: the source came into existence through actions that originated
  directly from the target, but is not part of the target's content. The
  containment test (attachment-in-email) deliberately fails — a downloaded
  file is not contained by the session it was downloaded through; it
  inherits nothing from it but its scope stamp.
- **Endpoints** — open by design (the operator overload). First live
  pairing: File item → core Session entity (browser-session downloads — the
  sessions-importer writes `originated_from` where it previously wrote
  `contained_by`; 42 edges migrated in place 2026-12-10; screenshots and
  SessionEvent/PageVisit facts stay `contained_by` as the session's own
  content — the attachment-in-email test holds for a session's diary).
  First live pairings: File → PageVisit (2026-12-17 — muse.ai save-page
  bundles `originated_from` the session-history PageVisit of the share
  URL; earlier prose said "PageView" — the live `_type` is PageVisit,
  sessions_importer.importer) and File → File (agent-generated bundle
  derivations: translation chain EN → JP, fixed → EN; minted by
  scripts/mint_savepage_provenance_20261217.py). Auto-pairing since
  2026-12-29 (agent-surface slice 6): the sessions-importer mints
  File → PageVisit at import time for every fresh save_page File —
  target = the session's earliest live PageVisit whose url equals the
  file's `metadata.url` under trailing-slash normalization. Still
  anticipated:
  File → Email (obtained by following a link in an email) — and the
  contrast the hierarchy makes visible: two `duplicate_of` files can be
  `contained_by` a Message while another traces through an
  `originated_from` chain from an Email.
- **Stored** in soil `system_relation`; idempotent on
  `UNIQUE(kind, source, target)`.
- **Family: passive-by. Transitivity: none. Inheritance: inert** — scoping
  is stamped at mint (SG-7 `metadata.scopes` from the originating session's
  manifest) and never flows through the edge; the migration probe found all
  43 session Files stamped (the last 9 smoke-session files were stamped by a
  later manifest rescope) before inheritance was ruled inert; all 42 migrated
  download edges carry stamps.
- **Provenance-tree note** — the tree builder composes hierarchy from
  `contained_by` + `result_of` only; `originated_from` deliberately does
  NOT parent nodes (a Session must not appear as a downloaded File's
  container). Session-origin visibility in tree surfaces is a display
  decision, not a graph edge.

### `with_context`

Context-mediated provenance (defined alongside `originated_from`, operator
ruling 2026-12-10). **DORMANT — zero edges, no minter; the registry leads
the data** (the `superseded_by` precedent).

- **Semantics** — the source was obtained through activity that occurred
  while the target was in context: e.g. a file downloaded after a sequence
  of PageViews inspired by an email sitting open — the email shaped the
  context but no single action originating from it produced the file.
  Weaker causal distance than `originated_from`; the pairing exists so
  consumers never improvise a kind for the in-between case.
- **Endpoints** — open (item/entity → item/entity), same operator framing.
- **Family: passive-by. Transitivity: none. Inheritance: inert** (same
  reasoning as `originated_from`).

### `member_of`

Team membership (spec-C-mach-v1 §1, designed against the registry — W3
schema rail; **DORMANT — zero live edges until W4's roster mints mint
them; the registry leads the data**, the `with_context` precedent).

- **Semantics** — an Agent is a member of a Team (Q10: Team = entity with
  member Agents, not a group_id cluster). Designed in spec-C §1; the
  roster-mint convention: a Team's mint stamps `member_of` edges from
  each member Agent to the Team (one edge per member, idempotent on the
  UNIQUE triple).
- **Direction reconciliation** — spec-C §1 proposed the kind as
  "(Team→Agent)". The STORED operator direction follows the ledger's
  passive-by SVO convention: source = the member, target = the Team,
  reading "Agent is a member of Team" (mirroring `contained_by`'s
  source-is-positioned-by-target shape). The spec's parenthetical
  described the roster-mint FRAMING (the Team mint is the act that
  creates the edges), not the storage direction. Zero live edges exist
  until W4 mints them, so a later flip is free if a consumer ever
  disagrees.
- **Family: passive-by** — alongside `contained_by`, `reconciled_by`,
  `explained_by`, `superseded_by`, `duplicate_of`, `originated_from`,
  `with_context`: the member is positioned by the team it belongs to,
  not acting on it. The kind name reads source-first ("Agent is a member
  of Team") and the edge direction matches the name directly.
- **Transitivity: none** — no team-of-teams hierarchy in v1 (a Team is
  not an Agent, so A member-of B member-of C cannot even type).
- **Inheritance: inert** — entities are config (the session_entity
  rule's posture): scoping stamps ride at mint, never flow through the
  edge; a member inherits no classification from its Team.
- **Endpoints** — entity → entity: `source` = the member Agent entity
  uuid (`source_type` = `entity`); `target` = the Team entity uuid
  (`target_type` = `entity`). Core entities on both sides — the stored
  address grammar follows `target_type` (entity targets are the PLAIN
  `entity.uuid`, the `contained_by` fact→entity precedent; `/mg` reads
  return them `core_`-prefixed). Stored in soil `system_relation`;
  idempotent on `UNIQUE(kind, source, target)`.

## Registry maintenance

Adding a kind: add the registry row, a kind-notes section, and (when the
design predates the kind) a pointer to the ruling that defines it. Changing
a property of a retro-recorded kind is a documentation fix; changing a
property of a designed kind needs the kind's own ruling amended first.
