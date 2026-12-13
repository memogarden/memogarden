# Statement ingestion — decision register v2 (root#14)

**Status:** REVISED DRAFT 2026-11-26 (evening) — supersedes the morning
draft of the same day. The morning draft predated the layout-engine
experiment and the live ingestion trial; its D2/D4/D5 are replaced by
operator decisions taken 2026-11-26 (recorded below with their evidence).
Style follows `rfc_013_ingestion_decision_register.md`: question, options,
recommendation; silence in a review pass adopts the recommendation.

## Where we start from (as of 2026-11-26 evening)

- **The ingestion stage is LIVE.** `memogarden-docling` worker + the
  `~/Documents` watch (trial): 375 PDFs/118 MB ingested as Triage-scoped
  `File` facts (renamed from `Attachment` 2026-11-30, see Addendum B1), converted to Core `Artifact` entities (markdown,
  provenance-linked). Ops record:
  `~/sysinfo/incidents/2026-11-26-memogarden-docling-documents-ingest.md`.
- **Engine decided by experiment**: Docling 2.153.0 over
  PP-DocLayoutV3/PP-StructureV3 (8.15 vs 39.40 s/page; born-digital row
  integrity 0% vs 17% damaged; scans comparable) —
  `~/sysinfo/incidents/2026-11-26-doclayout-engine-comparison.md`.
- **The larger corpus still waits**: 4,904 PDFs (2.1 GB) already stored as
  `File` facts from gmail + sessions; none extracted yet. The trial
  covers `~/Documents` only; the AttachmentStore backfill pass is one
  slice away (same extractor logic, heartbeat-scheduled).
- **Prerequisites all shipped**: RFC-011 labels/policies, SG-9 (fact-level;
  entity-side = `data.scopes`), FTS5 lexical plane (insert trigger),
  chunked semantic index, one-heartbeat runtime, socket-activated
  model-layer services (embed precedent, now docling too).
- Prior statement-pipeline analysis: the 2026-11-09 assessment + user's
  6-point scope model; scope-first sequencing completed before any
  extraction work (the operator's own sequencing, honored).

## Scope of this register

Still **only the first leg**: document text → correctly scoped, searchable
structured artifacts. The statement schema, candidate transactions, and
reconciliation get their own register, designed against real extracted
documents. Trial exit criteria (operator): a credible replacement for
direct file-manager access — listing, searching, accessing ingested
documents.

## Decisions

### D1 — First slice is text, not transactions — KEPT, overtaken by events

Text first remains right, and is no longer hypothetical: ingestion is live.
Transaction extraction is explicitly a later stage (see D10's routing).

### D2 — Extraction engine — **REPLACED: Docling**

The morning draft recommended poppler `pdftotext`; the operator redirected
(tables and scans need layout-aware extraction → structured JSON/markdown),
the comparison experiment ran, and the verdict is:

**Docling 2.153.0 for both document classes**, as a content-agnostic
socket-activated worker (`memogarden-docling/`), one swappable module on
the MemoGarden side. Rejected: PP-DocLayoutV3/PP-StructureV3 (4.8× slower;
born-digital row drift hits exactly the structures the pipeline exists
for; second heavyweight stack); plain pdftotext (no tables/structure;
still useful as the text-layer probe under Docling's pipeline). GLM-OCR
(local, ollama-served) remains the **fallback table recognizer for
scans**, gated on the varied-selection output review (D6) — not yet
compared on real scanned statements.

### D3 — Local only — KEPT, EXTENDED to the classification tiers

Extraction runs on the host (no content leaves the machine) — now with an
operator restriction that closes the future loophole: **categorisation and
classification must also run locally or on trusted remotes only**, because
content sensitivity is unknown at those stages. Trusted remote = an
explicit allowlist (MemoGarden API loopback; operator-owned inference
hosts per-host decision). Public cloud AI APIs are forbidden pre-scope.
Escalation paths if rules plateau are local models only (bge/kNN sidecar,
ollama-served GLM).

### D4 — Where it runs — **REPLACED: worker + watch, proven by trial**

Not a provider yielding ExtractedText facts (see D5), and not the morning
draft's shape. What exists:

- `memogarden-docling/` worker: content-agnostic unix-socket daemon
  (uv-pinned python 3.12, docling 2.153.0), systemd socket-activated, idle
  self-exit, own memory caps — model-layer inference never runs inside
  `memogarden.service`.
- `providers/docling-extractor/ingest_documents.py` (root): the
  MemoGarden-aware seam. Trial form: a `~/Documents` watcher (minutely
  timer, flock, sha256-idempotent, `ingested/` mirror, self-healing
  fact→artifact recovery).
- **Pending slice**: the same extractor logic as a budgeted heartbeat
  pass over the 4,904-pdf AttachmentStore corpus (facts already exist
  there; only the Artifact leg runs — the worker converts the store copy,
  so no source-file access is needed).

The register's earlier `scope_policy = {"default": null}` question is
superseded by D13's trial rule (Triage now; revisit at the
categorisation slice).

### D5 — Derived shape — **REPLACED: Core `Artifact` entity**

The morning draft's `ExtractedText` fact type is **rejected** (operator):
the source of information is an **attribute of the entity**, not its
type. What shipped in the trial:

- One **`Artifact` entity per document** (schema
  `schemas/types/entities/artifact.schema.json` — pre-existing, first
  real instantiation): `label` (filename), `content` (markdown,
  capped at 400k chars with an `extraction.truncated` flag),
  `content_type` (`text/markdown`; this pre-existing required field IS
  the mimetype field — it describes the artifact's own content, while the
  source PDF's mime lives on the `File` fact).
- Provenance: `data.source = {attachment_uuid, sha256, origin_path}` —
  mirrors SG-9's marker convention. Reverse lookups query
  `json_extract(data,'$.source.attachment_uuid')`. The
  `entity.derived_from` column (entity→entity) is reserved for the
  transaction-extraction stage (Transaction `derived_from` its statement
  Artifact).
- Scope: `data.scopes` (entities carry scope labels in data — same
  convention as facts' `metadata.scopes`). Trial value: Triage
  everywhere (see D13).
- Idempotency key: the source `sha256` (skip if a live Artifact with the
  same source sha256 exists). The type stays off the `add` verb's
  whitelist — only the extractor creates these.
- `extractedtext.schema.json` is NOT needed; no new fact schema in this
  leg.

### D6 — Pilot — **REFRAMED: the varied-selection output review**

Not a timing pilot anymore (the trial measures timing continuously). The
review the operator set: run the existing trial outputs over a **varied
selection** — banks not yet sampled (OCBC, DBS), telco, insurance,
government, receipts, **the known scanned statements** (OCBC PRS, Home
Loan — found during corpus assembly), course-material controls — and
judge structure/table quality against reference renders. Its decision:
**whether GLM-OCR gets inserted anywhere** (and for which document
classes). Also reports the born-digital/scanned split of the 4,904-doc
corpus, which sizes the AttachmentStore backfill.

### D7 — OCR — DECISION RULE now attached

Scanned documents are handled by Docling's internal OCR today
(`status: no_text` only if it yields nothing). GLM-OCR insertion is
decided by D6's review — likely per-document fallback on quality
signals, not a blanket pipeline stage. `tesseract` TSV stays the
coordinates-of-last-resort.

### D8 — Relabel cascade — IMPLEMENTED 2026-11-30 (branch, pre-merge)

When a source is relabelled, its derived Artifact must follow (the
console's family cascade covers `contained_by`, not `derived_from`/
source-linkage children). Options unchanged; recommendation (a) extend
the cascade stands. Note it now applies to **entity** relabels
(`data.scopes`) rather than fact amends.

Shipped as `memogarden-api` branch `feat/document-chain-rescope`
(730ac79 + chain-granular follow-up): `GET /api/v1/chains/<uuid>`
resolves the File → Document(s) → Artifact(s) chain from any member
(JWT, §4.5-gated, read-only — writes stay on /mg); the console shows
the chain and applies the decision to it on relabel/make-public (item
inspector + triage lists, single and bulk). **Chain-granular policy
(operator confirmation 2026-11-30): a triage re-scope applies to the
ENTIRE live chain — the chain is one logical document; members already
in the destination are no-ops; per-item overrides happen out-of-band
(/mg amend/edit on one uuid), never through triage** — and the cascade
migrates `artifact.source.document_uuid` to amended Document uuids
(the reference migration a bare amend omits). Prevention half in the
root repo: the docling extractor now inherits the source File's
current labels for Document/Artifact creation (SG-9, Triage fallback;
`file_scopes_or_triage`) — the 2026-11-30 58-chain Triage dump
(already-Finances Files whose derived planes were stamped Triage) was
fixed data-side by `scripts/rescope_finances_chains_20261130.py` and
cannot recur on re-ingest.

### D9 — Search integration — KEPT (the trial-exit slice)

`Artifact` entities join the semantic index's type list and the console's
type filter; the lexical plane needs nothing new for the markdown
content. This is part of the **trial exit criteria**: the listing/
search/access interface that replaces direct file-manager access.

### D10 — NEW: Categorisation before classification

Two granularities, one rules-first mechanism, at the extractor seam:

- **Categorisation** (routing): `financial / non-financial / unknown`,
  envelope-first (sender domain + subject + filename — available before
  conversion), refined by content. Gates **transaction extraction
  eligibility**, review priority, extraction ordering — NOT conversion or
  Artifact creation (everything stays searchable; course material
  included).
- **Classification** (identification): `doc_class` + institution + period
  from envelope + page-1 structure/keywords; evidence recorded per
  decision (today's sorting = tomorrow's audit trail).

Both emit `{value, confidence, evidence[]}`; below threshold →
`unknown`/`unclassified` (the positive-noise class — the 2026-11-21
operator reframe applied to document type). No LLM in v1; no new model
training unless rules plateau (and any escalation obeys D3's
local/trusted restriction). Stored as Artifact `data.category` /
`data.doc_class` (+ institution/period).

### D11 — NEW: Uncertain artifacts go to Triage

`unknown`-category or unclassified Artifacts get **Triage** scope and
join the triage queue (the review selection — same flow as every other
untrusted item). Classified Artifacts **inherit their source's scope**
(SG-9-style via `data.scopes` from the source File's labels).
Invariant: **a derived Artifact is never more visible than its source,
and never less reviewed than an unclassified item.** Trial phase: all
Artifacts are Triage (nothing is classified yet).

### D12 — NEW: Pre-scope stages run locally or on trusted remotes only

Extraction, categorisation, and classification process content whose
sensitivity labels do not exist yet — the only protection is where the
computation runs. Allowlist per D3; public cloud AI APIs forbidden.
Costs nothing today (the whole stack is already local); constrains
tomorrow's shortcuts.

### D13 — Note absorbed into D10/D11

(The morning draft's D4 `scope_policy` sub-question and D13-draft
triage question are superseded by the D11 trial rule + the
categorisation-slice revisit.)

## Sequencing

1. **LIVE (trial)**: ingestion of `~/Documents` (worker + watch) —
   backfill running.
2. **Varied-selection output review** (D6) → GLM-OCR insertion decision.
3. **Categorisation/classification slice** (D10/D11 rules + evidence).
4. **Artifact indexing + listing/search/access interface** (D9) →
   **trial exits**.
5. **AttachmentStore backfill pass** (4,904 PDFs, budgeted heartbeat
   pass over existing facts).
6. **Next register**: statement schema (institution, account, period,
   document class) → candidate transactions → reconciliation
   (Transaction entities; reconciliation outcome on the transaction —
   required metadata open, operator discussion pending).

## Docs landed with the trial

`docs/repositories.md` (memogarden-docling + extractor) ·
`docs/configuration.md` (env knobs) · `AGENTS.md` (sibling list) ·
`memogarden-docling/README.md` (protocol/ops) ·
`~/sysinfo/systemd/user/` units + manifest ·
`~/sysinfo/incidents/2026-11-26-memogarden-docling-documents-ingest.md`.
The morning draft's `extractedtext.schema.json` is not needed.

---

**Status:** REVISED DRAFT 2026-11-26 evening — awaiting operator
ratification (silence adopts recommendations; object per decision).
Supersedes the morning draft recorded in the git history of this file.

**END OF REGISTER**


---

## Addendum — 2026-11-29 (post-trial rulings; supersede D5/D10 details and add the remediation loop)

Ratified by operator ruling during the access-interface and stage-2
engagements (silent-adopt applies as before). Shipped same-day unless noted.

### A1 — Ontology split: Document (generated) vs Artifact (created)
The chain is now **File fact → Document fact → Artifact** (file tier renamed from `Attachment` 2026-11-30, Addendum B1):
- **Document** (new fact type, `document.schema.json`): the ENGINE's
  structured output for one ingested file — generated, supersedable,
  never hand-edited. Bytes in the content-addressed store (sha-bound
  store-ref; keeps multi-MB payloads out of item.data + FTS); fact =
  hash-bound record. Generic fields on data (content_type mimetype,
  format = payload schema id, pages, sha256/content_path/size);
  docling-specific detail in metadata (engine, engine_version,
  derived_from = SG-9 marker, scopes inherited Triage).
- **Artifact** = CREATED work derived from the *current* Document
  (`data.source.document_uuid` is the derivation link; file provenance
  kept). Humans draft/edit artifacts; engines mint Documents. When a
  Document is superseded, artifacts referencing it surface staleness in
  the UI (reuses the fact's superseded_by column — no new ontology).

### A2 — doc_class enum v2 (replaces D10's class list)
`statement` (tabled transaction rows) · `overview` (account state at a
point in time) · `bill` (bills+invoices = official payment requests;
`receipt` reserved) · `notice` · `policy` · `document` (generic
publications) · `unknown` (fallback) · `mixed` (edge value: overview-
dominant with embedded transaction tables → **Triage**).
**Filenames are NEVER a categorisation signal** (opaque names, innocent
misnaming). The financial/non-financial routing field is DEFERRED — an
agent at stage 3 decides extractability per document; tags may replace a
single category field.

### A3 — Stage-2 bootstrap: agent-in-the-loop (revises "no LLM in v1")
Agent (GLM 5.3 Flash channel — D12 trusted-remote ruling) categorises a
stratified sample content-only → operator confirms enum + labels → rules
distilled (rules-v1, content-only, evidence-carrying) → applied corpus-
wide (dry → wet). Classification (sensitivity) rides the existing triage
+ eval pipeline until bge+kNN5 confidence exists for documents. Rules
shipped: mixed 184 · statement 142 · overview 36 · bill 8 · policy 2 ·
notice 1 · document 1 · unknown 1 (wet-applied 2026-11-27).

### A4 — Remediation loop (Message + relations + dispatcher)
The remediation request is REIFIED as a `Message` fact (JSON mimetype,
its own type — not a Note extension), routed on the **`triage` lane**
(first minted lane; hierarchical-dot namespace TENTATIVE pending design
review), related to its originator artifact via **`triggers`** (first
prod user) and to its outcome via **`result_of`** (existing, 58,863
rows). Dispatcher = **timer tail** (accepted: checkpointed incremental
change_log sweep, budgeted, no daemon) routing
`remediation.request.v1` to the GLM-OCR handler (D7 executed: docling
scan-table detection is knob-exhausted — heron/egret/scale variants all
tables=0 on the HDB-loan scan). Remediation is automated (program/LLM),
never human-edited; mixed docs → Triage "to begin".

### A5 — Access interface = trial exit (shipped)
/api/v1/artifacts list/search/detail/file (+ staleness, doc_class
filters) · /console/documents · entity_fts lexical plane · D9 closed.

**Sequencing now:** operator labels on the 184 mixed + triage review →
D6 varied-selection output review (v1 vs v2 documents side by side) →
AttachmentStore backfill pass → stage-3 register (statement schema →
candidate transactions → reconciliation).

**END OF ADDENDUM**


---

## Addendum — 2026-11-30 (Attachment → File rename; schema two-layer SOP)

Ratified by operator ruling during the triage-model engagement ("Let's
rename Attachment to File here to prevent future confusion… payoff is
semantic, not behavioral; run the backfill and hold off on further schema
changes until that is done"). Shipped same-day.

### B1 — Fact-type rename: `Attachment` → `File`
The soil fact type `_type='Attachment'` is now `File`. Rationale: the name
implied contained-by-another-item, but containment is the `contained_by`
**relation's** job; the fact is the FILE-TIER record — bytes in the
content-addressed store plus metadata — whatever the source (email part,
browser download, folder watch). All 44,754 rows (12,824 live / 31,930
superseded) retyped in one transaction, including superseded history
(supersedes-chain consistency). Pre-approved enabling facts: `compute_hash`
covers `data` only (no hash impact); no CHECK constraint on `_type`; no
`item_fts` UPDATE trigger (lexical index untouched; `data` unchanged);
`item_change_update` fires per row → 44,754 change_log rows, skipped by the
search catch-up via the `index_state.json` watermark; `search_meta.json`
type strings patched in place — chunk text is `data`-derived so vectors and
the embed hash cache stay valid (NO re-embed). `?type=Attachment` remains
accepted forever as an alias (the `?type=` gate silently drops unknown
values, which would otherwise degrade to "all types"). `AttachmentStore`
(class), `MEMOGARDEN_ATTACHMENT_STORE` (env), and the `attachments/` store
dir are storage names — NOT the fact type; unchanged. `File` is not added
to `BASELINE_ITEM_TYPES` (semantic add verb) — same posture as before.
Full sweep inventory: api (735 tests), system (345), search (17), gmail
(111) / rss (68) / sessions (35, incl. the terrarium `items parity` JS
contract — memogarden-sessions `shell/src/items.cjs` emits the type string)
providers, docling, artilab (comments), triage-model, schemas comments,
docs, AGENTS/CLAUDE.

### B2 — Metadata + containment conventions (recorded for consistency)
- The FILE FACT's metadata is the home for acquisition provenance —
  including future transport-level details (inline-vs-attachment
  disposition, Content-ID) if ever fetched. The `contained_by` relation row
  stays BARE (structural edge; `system_relation.evidence/metadata JSON`
  columns exist but stay unused until a consumer needs them).
- Email facts carry only the summary pair
  `attachment_count`/`attachment_filenames` — never per-part detail; gmail
  part ids live on the File fact (`gmail_message_id`, `gmail_attachment_id`).
- Containment representation (unchanged, now documented): `contained_by`
  system_relation = the edge (gmail provider.py ~:527); `metadata.email_uuid`
  = the denormalized pointer used for coverage scans and relation planning;
  relations pin capture-time versions (system#11) and resolve forward via
  supersedes; folder files (docling watch) have NO contained_by — lineage
  = Document → Artifact derivation.
- Codified in `schemas/types/facts/file.schema.json` → `provenanceProfile`.

### B3 — Backfill metrics (migration of 2026-11-30, 09:13–09:17 +08:00)
| step | result |
|---|---|
| pre-checkpoint | `wal_checkpoint(TRUNCATE)` clean (0\|0\|0) |
| backup | 4.29GB file copy in 9.2s (`soil.db.backup-pre-file-rename-20261130`) |
| **UPDATE** | **44,754 rows in 1.23s** (single `BEGIN IMMEDIATE` transaction) |
| change_log | 16,903 → 61,657 (**+44,754**, one `item_change_update` per row, same txn) |
| item_fts | 277,617 rows — unchanged (no UPDATE trigger; `data` untouched) |
| integrity spot-check | 200/200 sampled rows re-hash to stored `integrity_hash` |
| search_meta patch | 12,824 live entries Attachment→File; watermark 16,781 → 61,657 (= max seq; catch-up skips the spike, vectors/embed-cache untouched) |
| downtime | ≈3.5 min (stop → backup → UPDATE → verify → patch → restart 4.1s) |
| first-attempt note | initial run aborted on a parse error (`change_log.op` — the column is `kind`); SQLite auto-rolled the open transaction back; state verified byte-identical pre-migration, then re-ran clean |
| post checks | triage regen 12s warm over pool 6,825 (100% coverage); semantic `type=File` serves via daemon; `/documents/<doc-uuid>/file` 200 application/pdf; docling cycle ran 0-dup against renamed rows |

Full tracking record: sysinfo incident
`2026-11-30-attachment-file-rename.md` (🟢 at completion).

### B4 — Two-layer schema SOP
Documented in `schemas/README.md`: every entity & fact type MUST exist in
BOTH layers — `schemas/sql/*.sql` (storage seed a fresh install initializes
from; executescript'd at boot) and `schemas/types/{facts,entities}/*.schema.json`
(descriptive shape contract; not runtime-enforced). A type missing from
either layer is a bug; `file.schema.json` closed the oldest gap. Stale DDL
comments in `soil.sql` corrected in the same slice.

**END OF ADDENDUM**

> **Pass-2 addendum (2026-11-30, manual reference review — operator-directed):**
> every remaining `attachment` reference was reviewed by hand. Fact-references
> renamed: the inspector response key `attachments` → `files` (+console JS),
> document/artifact error copy ("no source file"), the remediation protocol
> body key **`attachment_uuid` → `file_uuid`** (message.schema.json profile +
> api/docling/artilab surfaces; data migrated: 434 Artifact entities'
> `data.source.file_uuid` in core.db — entity hashes cover registry fields
> only, so no chain re-sign; 1 live Message body re-signed via its data-only
> hash; fresh backups `core.db.backup-pre-file-uuid-key-20261130`), rss fact
> builders (`*_file_fact`), artilab UI copy. KEPT as non-fact references:
> `AttachmentStore` class / `MEMOGARDEN_ATTACHMENT_STORE` / `attachments/`
> store dir (storage names), gmail & MIME attachment vocabulary (the email
> part concept), Email's `attachment_count`/`attachment_filenames` summary
> pair, historical register/RFC prose. api `d0cf500` (735 tests) · docling
> 28 · rss 68 · sessions 35+3 · artilab typecheck.

## Addendum — 2026-12-07 (doc_class v2; issue memogarden#25)

### C1 — doc_class composition tags (amends A2) — RATIFIED 2026-12-13

`mixed` is retired as a stored class value; a consolidated/multi-section
document is a **composition, not a type**. Planes stay separated: scopes
carry the intent/data policy for the **task** (context), while doc_class
and the classification tags are metadata of the **item** — a doc-level
`category` was a plane-confusion and is RETIRED (it was 391/391
"unknown"; the scope dimension remains the triage model's + `data.scopes`
inheritance).

- **`statement` is redefined** from A2's "(tabled transaction rows)" to
  "**issued as the account's statement product**" (product family).
  Title/product markers (`consolidated statement`, `credit card(s)
  statement`, `statement of account`) move from the overview rule list
  to the statement family. A statement month with no movements (empty
  transaction sections — DBS Nov-2026 SRS/CPFIS shells) remains
  `statement`, tagged rows: 0. Month-to-month composition must never
  flip a document's class.
- **Classification object gains the D10 triad it always promised**:
  `classification.structure` = `{tables, transaction_tables,
  transaction_rows}` (extractability gate for stage 3 — the #14 agent
  reads the TAG, not the class), `classification.institution` +
  `classification.period` (YYYY-MM), all content-only, evidence-carrying,
  `None`/`unknown` when not derivable. Filenames stay banned (A2).
- **Species ladder** (doc_class v2): bill (≥2 bill markers, no ledgers,
  no statement-family marker) → policy → notice → statement (ledger
  structural OR family marker) → overview → document → unknown.
  Structural ledger detection reuses content_checks' operator-tested
  `iter_tables`/`_is_transaction_table` (with its internal column-role
  map).
- **Evidence**: the DBS Nov-2026 pair trace (issue #25) — rules-v1
  scored real consolidated statements `mixed/low` via a 2-vs-1 keyword
  count; mixed was 185/391 live (47%). v2 dry-run over all 391 live
  artifacts: 185 mixed→statement, 37 overview→statement (every
  "overview" doc in the corpus carries a statement-product title; the
  class legitimately empties here), 3 bill→statement (Cashline
  marker-noise months), 0 statement regressions; institution identified
  383/391 (310 DBS POSB / 69 UOB / rest), period 300/391.
- **Consumers re-pointed** (api branch, same cycle): console queue
  default filter `mixed` (value ceases to exist) → review-pending;
  projection carries structure/institution/period; additive filters.
  D11 visibility semantics untouched — scope stamps flow from the
  source File, never doc_class.
- **Migration**: `backfill_doc_class.py --reclassify` (dry → diff →
  wet), idempotent on `classification.method == "rules-v2"`,
  PRESERVES `classification.review` human verdicts (content unchanged
  → prior review valid). `category` key removed corpus-wide.

**RATIFIED by operator ruling, 2026-12-13 Sunday reconciliation** (automation
run). Embedded judgment calls affirmed: statement = product-family semantics
(a month with no movements is still a statement); `category` retirement
(task-plane intent lives in scopes; item-plane type in doc_class +
classification tags); rules-v2-only for type classification (kNN rejected
for type, retained for scope). Evidence at ratification: 391/391 migrated
2026-12-08 with 0 statement regressions; 5 days in production without
regression. This register entry is settled — future doc_class changes take
a NEW entry.
