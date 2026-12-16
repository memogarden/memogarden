-- MemoGarden Soil Database Schema
-- Schema Version: 20261124
-- Description: Base Soil tables + change feed (system#12 search-sync slice)
--
-- DESIGN:
-- - item: Polymorphic timeline with JSON data field
-- - system_relation: Immutable structural facts
-- - change_log: Trigger-maintained write feed (monotonic seq per DB)
-- - Type-specific shape contracts in /schemas/types/{facts,entities}/*.schema.json
--   (two-layer SOP: storage seed here, contract there — see schemas/README.md)

-- ============================================================================
-- SCHEMA METADATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS _schema_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

INSERT OR IGNORE INTO _schema_metadata VALUES
    ('version', '20261124', datetime('now')),
    ('base_schema', 'memogarden-soil-base', datetime('now')),
    ('description', 'Soil base tables only; type schemas in JSON', datetime('now')),
    ('epoch_date', '2020-01-01', datetime('now'));

-- ============================================================================
-- ITEM TABLE (Polymorphic timeline with JSON data)
-- ============================================================================

CREATE TABLE IF NOT EXISTS item (
    uuid TEXT PRIMARY KEY,              -- soil_ prefix
    _type TEXT NOT NULL,                -- 'Note', 'Message', 'Email', 'File' (ex-Attachment), etc.
    realized_at TEXT NOT NULL,          -- ISO 8601 (system time)
    canonical_at TEXT NOT NULL,         -- ISO 8601 (user time)
    integrity_hash TEXT,                -- SHA256 of content
    fidelity TEXT NOT NULL DEFAULT 'full',
    superseded_by TEXT,
    superseded_at TEXT,
    
    -- Type-specific data (shape contract: /schemas/types/facts/{_type}.schema.json —
    -- descriptive, not runtime-enforced; see schemas/README.md)
    data JSON NOT NULL,
    
    -- Provider-specific metadata (not validated)
    metadata JSON
);

CREATE INDEX IF NOT EXISTS idx_item_type ON item(_type);
CREATE INDEX IF NOT EXISTS idx_item_realized ON item(realized_at);
CREATE INDEX IF NOT EXISTS idx_item_canonical ON item(canonical_at);
CREATE INDEX IF NOT EXISTS idx_item_fidelity ON item(fidelity);

-- ============================================================================
-- ITEM METADATA EXPRESSION INDEXES (P5, 2026-12-16)
-- ============================================================================
-- P5 fact-query cost: /mg fact queries filter on metadata paths — the tada
-- companion walk's `filters: {"metadata.source": "tada"}` and the P4
-- stopgap's metadata.day narrow. The api inlines the VALIDATED path
-- literal ('$."source"') into the SQL (api/handlers/soil.py path_literal;
-- values stay bound params) because expression indexes match ONLY
-- byte-identical literals — the previous bound-path form could never
-- engage an index and scanned every item row (2-2.9 s/page on prod).
-- Byte-exactness is load-bearing: do not requote or respace the literals.
-- Partial (liveness-scoped) on purpose: the fact query always carries
-- `superseded_by IS NULL` (soil.py), the verbatim term partial-index
-- matching requires. Indexes are accepted optimizations — consumers stay
-- correct without them; see docs/database-indexes.md.
CREATE INDEX IF NOT EXISTS idx_item_metadata_source
    ON item(json_extract(metadata, '$."source"'))
    WHERE superseded_by IS NULL;
CREATE INDEX IF NOT EXISTS idx_item_metadata_day
    ON item(json_extract(metadata, '$."day"'))
    WHERE superseded_by IS NULL;

-- ============================================================================
-- EVENT VERDICT IDENTITY (system#5, 2026-11-27)
-- ============================================================================
-- One Event verdict fact (mark-occurred / dismiss) per live event entity.
-- Integrity-carrying, not performance: mark-occurred's _MARK_LOCK +
-- in-transaction re-probe (api/v1/events.py) is per-process; this index
-- makes one-verdict-per-event hold across processes — a raced
-- double-insert fails here with IntegrityError instead of silently
-- duplicating the verdict. Facts carry data.event_uuid only on the review
-- path (tada completions omit it), so the IS NOT NULL guard keeps tada's
-- 10k+ rows out of the index entirely. Applies to existing DBs via the
-- executescript-at-boot mechanism (init_system -> Soil.init_schema) —
-- the api#95 item_fts precedent; no core migration involved.
-- Indexes are accepted optimizations, not canonical schema — the unique
-- ones enforce integrity; see docs/database-indexes.md.
CREATE UNIQUE INDEX IF NOT EXISTS idx_event_verdict_identity
ON item(json_extract(data, '$.event_uuid'))
WHERE _type = 'Event' AND superseded_by IS NULL
  AND json_extract(data, '$.event_uuid') IS NOT NULL;

-- ============================================================================
-- ITEM FULL-TEXT INDEX (derived, rebuildable — api#95 Phase 1)
-- ============================================================================

-- External-content FTS5 over item.data: zero text duplication — the index
-- stores only the inverted term index and reads `data` back from `item`
-- (content_rowid = item.rowid) when snippets or the 'rebuild' command need
-- the original text. Default unicode61 tokenizer: whole-word latin matching
-- with BM25 ranking. CJK runs are NOT tokenized by unicode61, so CJK recall
-- stays on the LIKE paths (parity with pre-FTS behavior).
--
-- Maintenance is trigger-maintained, never application-managed. `data`
-- itself is append-only (verified 2026-11-25: the only UPDATE item paths
-- touch lifecycle columns), so content never re-indexes in place. One
-- genuine lifecycle hazard needs the AD trigger below: hard DELETEs
-- happen (gcal occurrence churn inserted-then-deleted 811 items on
-- 2026-11-24 alone), and a deleted rowid that SQLite later reuses makes
-- ghost tokens resolve to a DIFFERENT item's content — real corruption,
-- not just index bloat. item_fts_ad issues the FTS5 'delete' command
-- with OLD.data (the exact indexed text — a mismatched 'delete' corrupts
-- the index, so the command must fire exactly once per row: SAFE because
-- every row in a triggered DB was necessarily insert-indexed by
-- item_fts_ai or the boundary backfill, and 'delete' therefore always
-- matches). Consequences, both deliberate:
--   * a supersede flip does NOT remove tokens — an AU 'delete' would
--     double-fire with the later row DELETE and corrupt; superseded
--     versions' tokens stay until a rebuild (live_only keeps results
--     correct), so rebuild_item_fts() remains the periodic de-bloat.
--   * exactly-once matters: no second 'delete' path may exist for a
--     rowid. Change_log's own item triggers coexist (they don't touch
--     item_fts).
--
-- Legacy rows (inserted before this DDL first executed) are backfilled
-- incrementally by Soil.backfill_item_fts(), keyed off the
-- item_fts_created_maxrowid boundary recorded below. The boundary is the
-- max(item.rowid) at the moment the trigger was created; everything above
-- it is guaranteed trigger-indexed, so backfill batches can never
-- double-index a row (a duplicate external-content insert corrupts the
-- index).
--
-- Caveat: anything that removes or renumbers item rowids desyncs an
-- external-content index — VACUUM (may renumber rowids of tables without
-- an INTEGER PRIMARY KEY) and bulk DELETE FROM item (the index has no AD
-- trigger; the test harness cleans up with a rebuild for exactly this
-- reason). No maintenance path does either today (RFC-007 `maintain
-- --vacuum` is unbuilt); if one ever ships, rebuild afterwards:
--   Soil(...).rebuild_item_fts()  (atomic, lock-heavy at prod corpus size)
--
-- The section below is wrapped in a single transaction: the boundary stamp
-- must be atomic with trigger creation or a concurrent insert (documented:
-- account runs collide with restarts) could be trigger-indexed AND
-- backfilled — a duplicate external-content insert corrupts the index
-- (phantom-term false positives, wrong bm25 ranks). executescript honors
-- in-script transaction control; IF NOT EXISTS / INSERT OR IGNORE keep the
-- replay idempotent.

BEGIN IMMEDIATE;

CREATE VIRTUAL TABLE IF NOT EXISTS item_fts USING fts5(
    data,
    content='item',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS item_fts_ai AFTER INSERT ON item BEGIN
    INSERT INTO item_fts(rowid, data) VALUES (NEW.rowid, NEW.data);
END;

-- Lifecycle sync (2026-11-25): the 'delete' command needs the exact
-- indexed text, hence OLD.data — and exactly-once semantics, which is
-- why there is deliberately NO AU trigger pair (a supersede 'delete'
-- followed by the row's eventual DELETE would double-fire and corrupt).
CREATE TRIGGER IF NOT EXISTS item_fts_ad AFTER DELETE ON item BEGIN
    INSERT INTO item_fts(item_fts, rowid, data)
    VALUES ('delete', OLD.rowid, OLD.data);
END;

INSERT OR IGNORE INTO _schema_metadata VALUES
    ('item_fts_lifecycle',
     'DELETE sync via FTS5 delete command (2026-11-25): prevents '
     || 'rowid-reuse ghost tokens; superseded versions stay until a '
     || 'rebuild (live_only compensates)',
     datetime('now'));

-- Record the legacy/pre-trigger rowid boundary once (INSERT OR IGNORE keeps
-- the original value on every subsequent server start).
INSERT OR IGNORE INTO _schema_metadata VALUES
    ('item_fts_created_maxrowid', (SELECT COALESCE(MAX(rowid), 0) FROM item),
     datetime('now')),
    ('item_fts_index',
     'external-content over item.data; api#95 Phase 1; legacy rows backfilled '
     || 'via backfill_item_fts()', datetime('now'));

COMMIT;

-- ============================================================================
-- SYSTEM RELATION TABLE (Immutable structural facts)
-- ============================================================================

CREATE TABLE IF NOT EXISTS system_relation (
    uuid TEXT PRIMARY KEY,              -- soil_ prefix
    kind TEXT NOT NULL,                 -- 'triggers', 'cites', 'replies_to', etc.
    source TEXT NOT NULL,
    source_type TEXT NOT NULL,          -- 'item' | 'entity'
    target TEXT NOT NULL,
    target_type TEXT NOT NULL,
    created_at INTEGER NOT NULL,        -- Days since epoch
    evidence JSON,
    metadata JSON,
    
    UNIQUE(kind, source, target)
);

CREATE INDEX IF NOT EXISTS idx_sysrel_source ON system_relation(source);
CREATE INDEX IF NOT EXISTS idx_sysrel_target ON system_relation(target);
CREATE INDEX IF NOT EXISTS idx_sysrel_kind ON system_relation(kind);

-- ============================================================================
-- CHANGE FEED (memogarden-system#12 slice — search-sync high-water mark)
-- ============================================================================
-- Trigger-maintained feed of every write to the content tables, in the same
-- transaction as the write it records (rollback removes the feed rows too —
-- the feed never reports a change that did not commit). Served to derived
-- consumers (FTS5 lexical index, embed-daemon vector catch-up, offline index
-- rebuilds) as the monotonic "what changed since seq N" sweep.
--
-- Why triggers, not call-site instrumentation: writers reach these tables
-- through many paths — Soil methods, raw conn.execute repairs
-- (system/core/__init__.py §migrate_private_scope_rename), migration SQL,
-- provider runtimes, CLI passes — and any instrumented-method list silently
-- misses the next raw-SQL writer. The DB fires on all of them.
--
-- seq is INTEGER PRIMARY KEY AUTOINCREMENT: monotonic per database, never
-- reused (SQLite guarantees max(seq) grows); WAL single-writer serializes
-- concurrent feed appends. Consumers checkpoint their high-water seq.
--
-- Boundary: content tables only (item, system_relation). Infra tables the
-- api owns directly (providers, provider_runs, ...) are outside the feed —
-- search and derived views never consume them.
--
-- Pruning: append-only by design; prune from the head once every consumer
-- has checkpointed past it (no consumer checkpoints exist yet — leave whole).

CREATE TABLE IF NOT EXISTS change_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    tbl TEXT NOT NULL,                  -- 'item' | 'system_relation'
    uuid TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- 'insert' | 'update' | 'delete'
    changed_at TEXT NOT NULL            -- UTC ISO 8601 (trigger time)
);

-- AFTER UPDATE with a content guard: identical-value rewrites (idempotent
-- repair loops re-writing the same text) do not pollute the feed. Recursive
-- triggers are OFF by default, so trigger bodies that UPDATE the row
-- (entity_update_timestamp in core.sql) do not double-fire here.
CREATE TRIGGER IF NOT EXISTS item_change_insert
AFTER INSERT ON item
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('item', NEW.uuid, 'insert', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS item_change_update
AFTER UPDATE ON item
    WHEN NEW._type IS NOT OLD._type
      OR NEW.realized_at IS NOT OLD.realized_at
      OR NEW.canonical_at IS NOT OLD.canonical_at
      OR NEW.integrity_hash IS NOT OLD.integrity_hash
      OR NEW.fidelity IS NOT OLD.fidelity
      OR NEW.superseded_by IS NOT OLD.superseded_by
      OR NEW.superseded_at IS NOT OLD.superseded_at
      OR NEW.data IS NOT OLD.data
      OR NEW.metadata IS NOT OLD.metadata
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('item', NEW.uuid, 'update', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS item_change_delete
AFTER DELETE ON item
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('item', OLD.uuid, 'delete', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS sysrel_change_insert
AFTER INSERT ON system_relation
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('system_relation', NEW.uuid, 'insert', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS sysrel_change_update
AFTER UPDATE ON system_relation
    WHEN NEW.kind IS NOT OLD.kind
      OR NEW.source IS NOT OLD.source
      OR NEW.target IS NOT OLD.target
      OR NEW.source_type IS NOT OLD.source_type
      OR NEW.target_type IS NOT OLD.target_type
      OR NEW.created_at IS NOT OLD.created_at
      OR NEW.evidence IS NOT OLD.evidence
      OR NEW.metadata IS NOT OLD.metadata
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('system_relation', NEW.uuid, 'update', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS sysrel_change_delete
AFTER DELETE ON system_relation
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('system_relation', OLD.uuid, 'delete', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

-- ============================================================================
-- COMMON QUERIES
-- ============================================================================

-- Q1: Get items by type
-- SELECT * FROM item WHERE _type = 'Email' ORDER BY canonical_at DESC;

-- Q2: Get timeline in date range
-- SELECT * FROM item 
-- WHERE canonical_at BETWEEN '2025-01-01' AND '2025-01-31'
-- ORDER BY canonical_at;

-- Q3: Find relations involving an item
-- SELECT * FROM system_relation WHERE source = ? OR target = ?;
