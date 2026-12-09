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
| 3 | `contained_by` | item is contained by container | passive-by | none | inherits | item → item |
| 4 | `replies_to` | message replies to message | active | none | inert | item → item |
| 5 | `triggers` | source triggers artifact | active | none | inert | entity → item |
| 6 | `explicit_link` | source links to target | active | none | inert | entity/entity → entity/entity |
| 7 | `reconciled_by` | transaction reconciled by statement row | passive-by | none (resolver-joinable) | inherits | entity → stmt_row |
| 8 | `explained_by` | statement row is explained by this note (the "explained" half of linked-or-explained) | passive-by | none | inert | entity → stmt_row |
| 9 | `superseded_by` | source statement row is superseded by the target row (row-level supersession — e.g. the 29-Jul card-migration manifest's rows re-presented on the replacement card's statement) | passive-by | none | inert | stmt_row → stmt_row |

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
against the registry, and the first with a `stmt_row` SOURCE: both
endpoints are content addresses.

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

## Registry maintenance

Adding a kind: add the registry row, a kind-notes section, and (when the
design predates the kind) a pointer to the ruling that defines it. Changing
a property of a retro-recorded kind is a documentation fix; changing a
property of a designed kind needs the kind's own ruling amended first.
