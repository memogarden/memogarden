# Transaction Reconciliation Workflow Specification

**Version:** 0.1
**Status:** Design ratified 2026-12-08 (workflow rulings Section 11) -- build pending
**Last Updated:** 2026-12-08
**Parent:** RFC-017 Section 4.7 (Transactions) -- a process riding ratified RFCs, not an RFC
**Implements:** the reconciliation workflow -- row identity, tx<->row links, drain-time entity minting, row-centric completeness -- under RFC-017's ratified model

---

## 1. Scope

This document specifies the **transaction reconciliation workflow**: binding
Billy transactions (the transaction state system of record) to statement
artifact rows as provenance. Reconciliation is a **process**, not a new
feature or design constraint. It introduces no new model rules -- every
governing constraint is already ratified across RFC-017 (Sections 4.1, 4.3,
4.4, 4.6, and 4.7) and RFC-010 (attributed Actions). This specification pins
the workflow and data shapes that implement those ratified rules;
implementation is a later build slice.

History note: the same-day RFC wrapper
(`plan/rfc_018_transaction_reconciliation_v0_1.md`, commit `f7b1af9`) was
retired on 2026-12-08 on the operator's ruling (`process != RFC`). The RFC-018
number remains open for the next genuine design.

## 2. Relationship to ratified RFCs

| RFC | Governing rule | What this workflow rides |
|---|---|---|
| RFC-017 Section 4.7 | Transactions are entities awaiting reconciliation; reconciliation creates the provenance link; inheritance per Section 4.4 | Drain-time Transaction entities and provenance links. Two workflow-level refinements are recorded as rulings (Section 11), not model changes: pre-reconciliation default = public/unscoped (not Triage); the star model with a designation rule |
| RFC-017 Section 4.1 | Relations stay dumb | `reconciled_by` joins the passive-by provenance family; row-ref targets keep document trees intact |
| RFC-017 Section 4.3 | Decisions and links bind to logical items, not versions | Content-addressed row identity; no version stamps on relations |
| RFC-017 Section 4.4 | `pin > origin decision > default` | The conflict designation rule and pins |
| RFC-017 Section 4.6 | Re-derivation persists the tree | A changed row dangles its links loudly rather than silently re-pointing |
| RFC-010 | Attributed Actions | Audit home for creation-time context (`content_version`, match method, actor) |
| RFC-008 | Entity hash chains, `version++` same-uuid | Tx entity stability across edits (representation reference only) |

## 3. Measured ground truth (2026-12-08)

Model decisions below are grounded in live store state measured 2026-12-08:

| Surface | Measured state (2026-12-08) |
|---|---|
| Statement artifacts | 391 live Artifact entities; 368 `doc_class='statement'`; 155 with `classification.structure.transaction_rows > 0` (2-35 rows each). `transaction_tables` distribution: `0 -> 213`, `1 -> 105`, `2 -> 49`, `3 -> 1` artifacts (multi-table documents are common -- COMBINE statements hold per-account sections). |
| Row storage today | Rows exist nowhere as structured data: `classification.structure` records counts only (`{tables, transaction_tables, transaction_rows}`). Rows live solely as lines in artifact markdown `content`. |
| Extraction source | 516 soil Document facts with `content_type='application/json'`, `format='docling_document'` (full DoclingDocument JSON via AttachmentStore `content_path`); tables carry `data.grid` (cells with row/col offset idx, `column_header` flags) and `prov` (`page_no`, `bbox`). Only 39 of 368 statement artifacts have a live linked docling document today (`data.source.document_uuid` resolving to a live Document with `content_path`) -- backfill is a build-slice item. |
| Content versioning | `content_version_of(content)` = hash of content (`api/artifact_spans.py`), the same mechanism spans use: `artifact_span_set(artifact_uuid, content_version, fragment_id, ord, abs_start, abs_end)`. |
| Fragment ids | Content-derived: `generate_fragment_id(text)` = `sha256(text)[:2]` big-endian, base36-encoded, collision-bumped via a taken-set (`memogarden-artifact-handler/handler/ids.py`). `artifact_fragment` (`artifact_uuid`, `fragment_id`, `content`, `block_hash`, `block_type`, `start_char`, `end_char`) has no version column. |
| Core entity table | `core_` prefixed uuids; `type` comment already names `'Transaction'` (unused -- no Transaction entities exist yet); version + hash chain (RFC-008 two-DB/hash-chain optimistic locking reference); `derived_from`. |
| Transaction schema | `schemas/types/entities/transaction.schema.json` exists (`amount`, `currency`, `transaction_date`, `description`, `account`, `category`, `author`, `recurrence_id`, `notes`; required: `amount`, `currency`, `transaction_date`, `account`, `author`) -- has no external-ref field. |
| Relation tables | Soil `system_relation`: `UNIQUE(kind, source, target)`; `source_type`/`target_type` are free `TEXT` (comment says `'item'|'entity'`, no `CHECK` constraint). Live kinds: `supersedes` 73,799; `result_of` 67,513; `contained_by` 43,154; `replies_to` 19,133; `triggers` 61. Core `user_relation`: `explicit_link` 3 rows. |
| Billy store | 19,735 transactions, uuid4 uids; already carries `source` + `external_id` columns (e.g. `monefy-bin:tx:<uid>` from the Monefy import); FX model (currency + home currency + rate); income/expense kinds. |
| Statement conventions | Direction often lives in column headers rather than cell signs -- e.g. SRS statement columns `"Withdrawal (-)"` / `"Deposit (+)"` with unsigned cells and comma thousands separators; statement period and institution are already extracted by doc_class v2 (`classification.institution`, `classification.period`). |
| Provenance builder | `provenance.py` builds trees from soil `contained_by`/`result_of`, fact `metadata.derived_from`, and Artifact `data.source` pointers; entities resolve at live version. `result_of` is dominated by provider-run bookkeeping. |
| Accuracy baseline | Row-level accuracy has never been measured (nothing to measure). Document-level identification was audited 2026-12-01 (374/375). |

## 4. Row identity -- content-addressed, embedded in the artifact

### 4.1 Ontological status and embedded storage

- **Rows are fragments, not entities.** They are derived knowledge per RFC-017 Section 4.4: they inherit the artifact's classification transitively and are never independently scoped, decided, or queued.
- **No new storage table.** The extracted row index is embedded in artifact data as an optional `tables[]` key beside `classification.structure`.
- **Per-table shape:** `{table_fp, ord, page, rows: [{row_key, ord, date, desc, amount, direction, currency, raw_cells}]}`.
- **Co-versioned by construction:** rows ride the same data blob as the content they were extracted from. A rows/content mismatch is unrepresentable, and old versions remain auditable through the entity version chain.

### 4.2 Content-addressed identity

Identity follows the same content-hash convention as fragment ids:

| Component | Definition |
|---|---|
| `table_fp` | Short base36 hash of the table's header-row cells (or first grid row when headerless) + column count |
| `row_key` | Short base36 hash of canonical row string `date|description-normalized|amount-2dp|direction|currency` |
| Full address | `(artifact_uuid, content_version, ^table_fp, row_key)` |

- Duplicate rows within the same table (same canonical content, e.g. two identical same-day transfers or fees) receive deterministic occurrence salts (`#1`, `#2`, ..., mirroring fragment collision bumping) so every row in a table has a strictly unique address for 1:1 row-centric reconciliation completeness, while remaining shift-resistant against inserting or editing unrelated rows.
- `ord` within a table is display and audit metadata only, never identity.

### 4.3 Why position is excluded

- Re-OCR and engine migration rewrite markdown, invalidating ordinals (the RFC-017 Section 4.6 / Section 4.3 persistence requirement).
- Content addressing survives every edit that leaves a row's canonical content intact and dangles loudly when the row itself changes.
- Chosen over minted uuids plus fuzzy re-matching, which can silently mis-relink after garble. For provenance, loud beats silent.
- Same-engine re-runs of the same PDF are deterministic, so dangles occur only at engine-shaped migration events -- rare and batch-repairable.

### 4.4 Invariants and extractor contract

- **Derived-data invariant:** a content change without recomputed rows drops the rows or flags them absent at that version ("unextracted"); links hitting an absent row surface for repair (loud state).
- **Schema change:** embedding rows in artifact data requires `artifact.schema.json` to add the optional `tables` key.
- **Query path:** match-candidate search uses `json_extract` over `<= 368` statement artifacts (trivial at this scale). A generic derived-index cache may be built from artifact data later only if performance ever demands -- not before (no premature platform optimization).
- **Pure extractor:** the row extractor is a pure function from docling JSON -> typed rows (`date`, `description`, `amount`, `direction`, `balance`, `currency`), reusing doc_class v2 per-table ledger verdicts (which tables are transaction tables) rather than re-deriving table classification.

## 5. Links -- one kind, dumb, content-addressed

### 5.1 Relation kind and target grammar

| Field | Specification |
|---|---|
| `kind` | `reconciled_by` |
| `source` / `source_type` | tx entity `core_` uuid / `'entity'` |
| `target` / `target_type` | `stmt_row:<artifact_uuid>#^<table_fp>:<row_key>` / `'stmt_row'` |
| Family | Passive-by provenance (`contained_by`, `result_of`) |

- `reconciled_by` joins the passive-by provenance family: reconciliation is provenance/evidence, not derivation. `result_of` stays pure (already dominated by provider-run bookkeeping).
- The target grammar `stmt_row:<artifact_uuid>#^<table_fp>:<row_key>` is self-describing on sight.

### 5.2 Cardinality and star topology

- **Many-to-many set of pairs** via the existing `UNIQUE(kind, source, target)` constraint on `system_relation`.
- **Expected patterns:** many txs -> one row (invoice split + discount); one tx -> rows across multiple documents (card repayment vs card statement + merchant invoice). One tx -> many rows within a single table is not expected.
- **Star refinement of RFC-017 Section 4.7:** a tx's `reconciled_by` edges form a star. RFC-017 Section 4.7's singular "an originating fact" is refined: a tx may carry multiple evidence links, with exactly one designated inheritance origin (rule in Section 7).
- **Allocation arithmetic** (row amount minus discount = sum of linked txs) stays Billy-side; MemoGarden holds links only.

### 5.3 Logical binding, audit trail, and resolution

- **No version stamps on the relation** (RFC-017 Section 4.3 logical binding; `system#11`/`#14` collapse at read). Content addressing gives finer survival than version pinning: a link survives any artifact edit that leaves the row untouched; only a change to that row dangles it.
- **Audit in the Action:** creation-time context (`content_version` at reconciliation, tx entity version, match method, confidence, actor) belongs to the attributed RFC-010 Action that created the link. The relation row stays dumb (RFC-017 Section 4.1); the Action is the audit trail.
- **Non-transitive, resolver-joinable:** `tx -> row ref -> artifact -> tree decision` is one documented resolver join. Transitivity is resolver behavior, not claimed relation algebra. Inheritance needs zero new semantics: the tx inherits its designated origin's standing decision via the RFC-017 Section 4.4 order.

## 6. Transaction entities -- drain-time minting

- **Core entities, minted at drain time:** Transactions are Core `Transaction` entities (RFC-017 Section 4.7 ratified "transactions are entities"; schema exists). Every Billy transaction becomes an entity when drained; Billy remains transaction state-truth; the Core entity is a belief snapshot with provenance (strings-only `account`/`category` per the ruled drain).
- **Default classification ruling (2026-12-08):** Transactions are assumed not to contain personal/sensitive information and do not enter triage. Drained transaction entities immediately carry public/unscoped scope until otherwise re-scoped (reconciliation inheritance or pin). This refines RFC-017 Section 4.7's "pending classification (default: Triage)": for transactions, the pre-reconciliation default is public/unscoped, and unreconciled transactions never appear in triage.
- **Schema gap:** `schemas/types/entities/transaction.schema.json` gains an optional external-ref field -- `refs: {"billy": "<uuid>"}` (mirroring Billy's own `source`/`external_id` pattern) -- plus a partial unique index on it (the `idx_event_verdict_identity` precedent) to make double-minting impossible.

## 7. Reconciliation model -- row-centric

### 7.1 Completeness and matching flow

- **Completeness burden sits on rows, not txs** (ruling 2026-12-08): every statement row must be reconciled to one or more transactions or be explained/justified (e.g. bank fee with no tx). Transactions need not all reconcile -- cash transactions legitimately have no statement row.
- **Statement completion:** a statement artifact is reconciled when every row is linked or explained.
- **Matching flow:** for a statement, filter transaction entities by period (statement period vs `transaction_date`), then reconcile. Unreconciled transactions surface nowhere (per ruling).

### 7.2 Multi-origin designation and classification states

- **Designation rule (multi-origin, ruling 2026-12-08):** if all of a tx's linked origins' standing classifications agree -> inherit silently; if they differ -> inheritance is blocked (tx keeps its pre-link public/unscoped default), and the conflict surfaces once for operator designation; a pin (RFC-017 Section 4.4, outranks everything) or explicit origin choice resolves it. This applies RFC-017 Section 4.1's "a would-be second parent is an anomaly to escalate" to tx stars.

| Transaction state | Effective classification | Queue / surfacing |
|---|---|---|
| Pre-reconciliation (unlinked) | public/unscoped | Never queued; surfaces nowhere |
| Reconciled, unanimous origins | Standing decision of origin(s) | Inherited silently |
| Reconciled, conflicting origins | Pre-link default (public/unscoped) until designated | Surfaces once for operator designation |
| Pinned (at any time) | Pin classification (RFC-017 Section 4.4) | Outranks inheritance and conflict |

## 8. Relations registry -- conventions first

- New document `schemas/relations.md` (created in the build slice) records one row per relation kind with five properties:
  - **Reading:** `source <kind> target`
  - **Family:** provenance/passive-by vs active
  - **Transitivity:** strict / none / resolver-joinable
  - **Inheritance:** inherits / inert
  - **Endpoint types:** source and target types
- Seeded with the six live kinds (`supersedes`, `result_of`, `contained_by`, `replies_to`, `triggers`, `explicit_link`) plus `reconciled_by`.
- Schema enforcement (`CHECK` constraints, kinds table) is deferred until a second consumer needs it -- naming conventions now, schema when necessary.

## 9. Match semantics -- frame only (later phase)

- **Per-institution normalization:** ruleset mined from the 368 statements (`classification.institution` and `classification.period` already extracted). Direction comes from column roles (header conventions such as `"Withdrawal (-)"` / `"Deposit (+)"`) over unsigned cells, stripping comma thousands separators and normalizing per-bank date formats to canonical ISO in `row_key` canonicalization.
- **FX:** amounts are stored as-statemented (statement currency); conversion to home currency is Billy belief-side arithmetic. MemoGarden links never re-denominate.
- **Matching vs confirmation:** auto-match candidates (amount + date window + normalized description) versus manual confirm will be decided by the accuracy audit results, not now.

## 10. Build sequence

1. **Row extractor:** pure function over docling JSON; reuse ledger detector verdicts; write `tables[]` into artifact data behind the identity scheme ratified here.
2. **Backfill:** only 39/368 statement artifacts have live docling documents; re-derive the rest (RFC-017 Section 4.6 tree persistence) from their File PDFs.
3. **Row-accuracy audit:** operator eyeballs a gold sample; agent diffs extraction vs eyeball. Reconciliation must not link to unverified rows.
4. **Transaction entity drain:** add `refs.billy` schema field + partial unique index; enable drain-time entity minting in the Billy drain.
5. **Reconciliation flow:** link verb + row-centric reconciliation flow + statement completeness state.
6. **Relations registry:** author `schemas/relations.md`.

## 11. Rulings record (2026-12-08, structured Q&A)

These rulings govern the workflow within the ratified model; the RFC wrapper was retired the same day and the rulings stand as workflow rulings.

| # | Question | Ruling |
|---|---|---|
| 1 | Row ontological status? | Fragments -- derived knowledge embedded in artifact data; no new table, no minted ids |
| 2 | Row identity? | Content-addressed (`table_fp`, `row_key`); position excluded; loud dangle over silent mis-relink |
| 3 | Link kind? | One `reconciled_by`, passive-by provenance family; `target_type` `stmt_row`; no version stamps; audit in the Action |
| 4 | Tx representation? | Core Transaction entities (RFC-017 Section 4.7 stands) |
| 5 | Mint timing? | Drain-time; txs born public/unscoped, never triage (RFC-017 Section 4.7 pending-Triage refined) |
| 6 | Reconciliation direction? | Row-centric completeness: every row linked or explained; txs may be unlinked (cash) |
| 7 | Multi-origin inheritance? | Unanimous -> silent inherit; conflict -> blocked + one-time designation; pin outranks (RFC-017 Section 4.4) |
| 8 | Unreconciled surfacing? | Nowhere (row-centric); matching = period filter then reconcile |
| 9 | Allocation arithmetic? | Billy-side; MemoGarden holds links only |
| 10 | Conventions? | Relations registry doc-first; schema enforcement deferred |

## 12. Open questions (parked)

1. **Artifact-edit backfill invariant:** the exact mechanism ensuring embedded rows are recomputed (or flagged absent) when artifact content is edited outside the extractor -- accepted design, mechanism deferred. Links dangle loudly until then by design.
2. Auto-match thresholds and confirmation UX -- after the accuracy audit.
3. Reconciliation work surface shape (console vs Billy-side) -- after rows exist and are trusted.
4. Generic derived-index hot cache -- only if row-query performance ever demands.
