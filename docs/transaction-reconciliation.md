# Transaction Reconciliation

**Status:** Design ratified 2026-12-08; build pending -- not yet live.
**Spec:** [plan/transaction_reconciliation_specification_v0_1.md](../plan/transaction_reconciliation_specification_v0_1.md) (design rationale, measured ground truth, rulings).

## What it is

Transaction reconciliation binds Billy transactions (the transaction state
system of record) to extracted statement rows as provenance, under RFC-017
Section 4.7. Rows are content-addressed fragments embedded in statement
artifacts; links are dumb `reconciled_by` relations in Soil; Core `Transaction`
entities are minted at drain time.

## The flow

1. **Extract rows:** Statement artifacts carry extracted rows (`tables[]` in
   artifact data) after extraction and docling backfill.
2. **Filter by period:** For a statement, filter `Transaction` entities by its
   period (`classification.period` vs `transaction_date`).
3. **Reconcile:** Link each row to one or more transactions via
   `reconciled_by`, or explain/justify it when no transaction exists (e.g. a
   bank fee).
4. **Complete the statement:** A statement artifact is reconciled when every
   row is linked or explained.

Transactions need not all reconcile (cash transactions legitimately have no
statement row), and unreconciled transactions surface nowhere.

## Where data lives

- **Rows:** Artifact `data.tables[]`, co-versioned with artifact content.
  Identity: `(artifact_uuid, content_version, ^table_fp, row_key)`.
- **Links:** Soil `system_relation`, `kind='reconciled_by'`, `source_type='entity'`,
  `target_type='stmt_row'`, target grammar
  `stmt_row:<artifact_uuid>#^<table_fp>:<row_key>`. No version stamps on the
  relation.
- **Transactions:** Core `Transaction` entities minted at Billy drain time,
  linked back to Billy via an optional `refs.billy` external-ref field with a
  partial unique index.
- **Audit:** The attributed RFC-010 Action per reconciliation records
  creation-time context (`content_version`, tx entity version, match method,
  confidence, actor).

## Classification effects

- **Pre-reconciliation default:** Drained transactions are public/unscoped by
  default and never enter triage.
- **Unanimous origins:** Reconciled transactions inherit unanimously-agreed
  origin classification silently.
- **Conflicting origins:** Conflicting origins block inheritance (transaction
  keeps its pre-link public/unscoped default) and surface once for operator
  designation.
- **Pins:** Pins (RFC-017 Section 4.4) outrank everything.

## Current state

Measured 2026-12-08: `doc_class` v2 marks 368 statement artifacts, 155 with
transaction rows (`classification.structure.transaction_rows > 0`). Only 39 of
368 currently have live docling documents -- backfill is build-slice step 2.
Row extraction, drain-time entity minting, and the reconciliation flow are not
yet built.

Build sequence: see Section 10 of
[plan/transaction_reconciliation_specification_v0_1.md](../plan/transaction_reconciliation_specification_v0_1.md).
