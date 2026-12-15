-- MemoGarden Core Database Schema
-- Schema Version: 20261211
-- Description: Base Core tables + change feed (system#12 search-sync slice) + artifact spans (Project Studio §15; span_set keyed per position — same fragment may occur repeatedly) + transaction refs.billy external-ref identity (partial unique) + provider transport (push providers: remote nodes ingest over HTTP, no server-side class) + enrollments (RFC-018: durable pending app-enrollment store, inert until operator approval)
--
-- DESIGN:
-- - entity: Global registry with JSON data field
--   - Entity types: Artifact, Calendar, ContextFrame, ConversationLog, Label, Notification, Scope, Transaction, Trigger, User, View, ViewMerge
-- - user_relation: Engagement signals with a time horizon
-- - change_log: Trigger-maintained write feed (monotonic seq per DB)
-- - context_frame: Attention tracking (LRU containers)
-- - Type-specific schemas in /schemas/types/entities/*.schema.json

-- ============================================================================
-- SCHEMA METADATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS _schema_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

INSERT OR IGNORE INTO _schema_metadata VALUES
    ('version', '20261211', datetime('now')),
    ('base_schema', 'memogarden-core-base', datetime('now')),
    ('description', 'Core base tables only; type schemas in JSON', datetime('now')),
    ('epoch_date', '2020-01-01', datetime('now'));

-- ============================================================================
-- ENTITY TABLE (Global registry with hash chain)
-- ============================================================================

CREATE TABLE IF NOT EXISTS entity (
    uuid TEXT PRIMARY KEY,            -- core_ prefix
    type TEXT NOT NULL,               -- 'Artifact', 'Transaction', 'Label', etc.
    hash TEXT NOT NULL,               -- SHA256(data + previous_hash)
    previous_hash TEXT,               -- Previous state hash (NULL for initial)
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,         -- ISO 8601
    updated_at TEXT NOT NULL,         -- ISO 8601

    -- Lifecycle metadata
    group_id TEXT,
    superseded_by TEXT,
    superseded_at TEXT,
    derived_from TEXT,

    -- Type-specific data (validated by /schemas/types/entities/{type}.schema.json)
    data JSON NOT NULL,

    FOREIGN KEY (group_id) REFERENCES entity(uuid),
    FOREIGN KEY (superseded_by) REFERENCES entity(uuid),
    FOREIGN KEY (derived_from) REFERENCES entity(uuid)
);

CREATE INDEX IF NOT EXISTS idx_entity_type ON entity(type);
CREATE INDEX IF NOT EXISTS idx_entity_hash ON entity(hash);
CREATE INDEX IF NOT EXISTS idx_entity_previous_hash ON entity(previous_hash);
CREATE INDEX IF NOT EXISTS idx_entity_updated ON entity(updated_at);

-- Integrity-carrying (not performance): one live Core Transaction per
-- Billy transaction — `refs.billy` is the Billy transactions.uid a belief
-- snapshot drains from, so a raced double-mint fails here with
-- IntegrityError instead of silently duplicating the snapshot (the
-- idx_event_verdict_identity precedent). Scoped to live Transactions
-- (`type = 'Transaction' AND superseded_by IS NULL`) so superseded
-- snapshots do not block replacement and non-Transaction rows
-- short-circuit before `json_extract(data, ...)`. Entities without a
-- billy ref stay out of the index entirely (`IS NOT NULL` guard). See
-- docs/database-indexes.md.
CREATE UNIQUE INDEX IF NOT EXISTS idx_entity_refs_billy
ON entity(json_extract(data, '$.refs.billy'))
WHERE type = 'Transaction'
  AND superseded_by IS NULL
  AND json_extract(data, '$.refs.billy') IS NOT NULL;

-- ============================================================================
-- USER RELATION TABLE (Engagement signals with time horizon)
-- ============================================================================

CREATE TABLE IF NOT EXISTS user_relation (
    uuid TEXT PRIMARY KEY,            -- core_ prefix (becomes soil_ on fossilization)
    kind TEXT NOT NULL,               -- 'explicit_link', etc.
    source TEXT NOT NULL,
    source_type TEXT NOT NULL,        -- 'item' | 'entity'
    target TEXT NOT NULL,
    target_type TEXT NOT NULL,
    
    -- Time horizon mechanism (RFC-002)
    time_horizon INTEGER NOT NULL,    -- Days since epoch
    last_access_at INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    
    evidence JSON,
    metadata JSON,
    
    UNIQUE(kind, source, target)
);

CREATE INDEX IF NOT EXISTS idx_userrel_source ON user_relation(source);
CREATE INDEX IF NOT EXISTS idx_userrel_target ON user_relation(target);
CREATE INDEX IF NOT EXISTS idx_userrel_horizon ON user_relation(time_horizon);

-- ============================================================================
-- CHANGE FEED (memogarden-system#12 slice — search-sync high-water mark)
-- ============================================================================
-- Same design as the soil.sql feed (see that file for the full rationale):
-- trigger-maintained, transactionally consistent, monotonic per database.
-- Core covers the content tables Core owns: entity, user_relation. Infra
-- tables (providers, api_keys, users, ...) stay outside the feed.
--
-- Boundary note: soil.db and core.db each run their own feed; a consumer
-- tracks two checkpoints (one per database) — there is no single global seq
-- across the two files, and that is deliberate (no ATTACH coupling between
-- the layers).
--
-- Double-fire note (entity only): an UPDATE whose writer did NOT set
-- updated_at makes entity_update_timestamp's guarded stomp a second
-- statement, which fires entity_change_update again — two feed rows for one
-- logical write. Sanctioned writers (update_hash / update_data / supersede)
-- set updated_at, so the stomp never adds an extra row — but update_data
-- still feeds twice (data UPDATE + update_hash re-chain: one row per
-- statement). Consumers re-hydrate current row state, so extra rows are
-- harmless; a missed change would not be.

CREATE TABLE IF NOT EXISTS change_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    tbl TEXT NOT NULL,                  -- 'entity' | 'user_relation'
    uuid TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- 'insert' | 'update' | 'delete'
    changed_at TEXT NOT NULL            -- UTC ISO 8601 (trigger time)
);

CREATE TRIGGER IF NOT EXISTS entity_change_insert
AFTER INSERT ON entity
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('entity', NEW.uuid, 'insert', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS entity_change_update
AFTER UPDATE ON entity
    WHEN NEW.type IS NOT OLD.type
      OR NEW.hash IS NOT OLD.hash
      OR NEW.previous_hash IS NOT OLD.previous_hash
      OR NEW.version IS NOT OLD.version
      OR NEW.created_at IS NOT OLD.created_at
      OR NEW.updated_at IS NOT OLD.updated_at
      OR NEW.group_id IS NOT OLD.group_id
      OR NEW.superseded_by IS NOT OLD.superseded_by
      OR NEW.superseded_at IS NOT OLD.superseded_at
      OR NEW.derived_from IS NOT OLD.derived_from
      OR NEW.data IS NOT OLD.data
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('entity', NEW.uuid, 'update', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS entity_change_delete
AFTER DELETE ON entity
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('entity', OLD.uuid, 'delete', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS userrel_change_insert
AFTER INSERT ON user_relation
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('user_relation', NEW.uuid, 'insert', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS userrel_change_update
AFTER UPDATE ON user_relation
    WHEN NEW.kind IS NOT OLD.kind
      OR NEW.source IS NOT OLD.source
      OR NEW.target IS NOT OLD.target
      OR NEW.source_type IS NOT OLD.source_type
      OR NEW.target_type IS NOT OLD.target_type
      OR NEW.time_horizon IS NOT OLD.time_horizon
      OR NEW.last_access_at IS NOT OLD.last_access_at
      OR NEW.created_at IS NOT OLD.created_at
      OR NEW.evidence IS NOT OLD.evidence
      OR NEW.metadata IS NOT OLD.metadata
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('user_relation', NEW.uuid, 'update', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

CREATE TRIGGER IF NOT EXISTS userrel_change_delete
AFTER DELETE ON user_relation
BEGIN
    INSERT INTO change_log (tbl, uuid, kind, changed_at)
    VALUES ('user_relation', OLD.uuid, 'delete', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
END;

-- ============================================================================
-- CONTEXT FRAME TABLE (Attention tracking)
-- ============================================================================

CREATE TABLE IF NOT EXISTS context_frame (
    uuid TEXT PRIMARY KEY,            -- core_ prefix
    project_uuid TEXT,
    participant TEXT NOT NULL,
    containers JSON NOT NULL,         -- Array of container UUIDs (LRU ordered)
    created_at TEXT NOT NULL,
    parent_frame_uuid TEXT,

    -- RFC-003 v5 / RFC-011: exclusive activation (INV-11a) — the single
    -- active scope; NULL = unscoped operation (global space)
    active_scope TEXT,

    FOREIGN KEY (parent_frame_uuid) REFERENCES context_frame(uuid)
);

CREATE INDEX IF NOT EXISTS idx_context_frame_participant ON context_frame(participant);
CREATE INDEX IF NOT EXISTS idx_context_frame_project ON context_frame(project_uuid);
CREATE INDEX IF NOT EXISTS idx_context_frame_active_scope ON context_frame(active_scope);

-- ============================================================================
-- AUTHENTICATION TABLES
-- ============================================================================

-- Users table for authentication (RFC-004)
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (id) REFERENCES entity(uuid) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);

-- API keys table for token-based authentication (RFC-004)
-- agent_entity_id (RFC-010): nullable link to the Agent entity this key
-- is attributed to. Unbound keys attribute to the owning username.
-- grants (RFC-011 §4.3): operator-issued scope entry permissions,
-- [{scope_uuid, granted_at, expires_at|null}]; [] = unscoped-only.
-- capabilities (E3, RFC-013 ingestion register): restricted key classes —
-- non-empty list = key may ONLY call endpoints covered by those
-- capabilities; [] = unrestricted (all legacy keys unrestricted).
CREATE TABLE IF NOT EXISTS api_keys (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,                         -- what the key is for, where it lives (api#105)

    key_hash TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    agent_entity_id TEXT REFERENCES entity(uuid),
    grants JSON NOT NULL DEFAULT '[]',
    capabilities JSON NOT NULL DEFAULT '[]',
    expires_at TEXT,
    created_at TEXT NOT NULL,
    last_seen TEXT,
    revoked_at TEXT,
    FOREIGN KEY (id) REFERENCES entity(uuid) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_api_keys_user_id ON api_keys(user_id);
CREATE INDEX IF NOT EXISTS idx_api_keys_active ON api_keys(revoked_at) WHERE revoked_at IS NULL;

-- Provider registry (RFC-004 §12.2): server-side registry of data providers
-- executing in-process in the server. Infrastructure table alongside
-- api_keys — deliberately OUTSIDE the entity/delta machinery (deployment
-- config, not user state). Provider credentials stay in HACM; the config
-- JSON holds references only, never secrets.
CREATE TABLE IF NOT EXISTS providers (
    name TEXT PRIMARY KEY,                    -- slug ^[a-z][a-z0-9_-]{0,63}$
    module TEXT NOT NULL,                     -- importable Python module ('' for push providers)
    class TEXT NOT NULL,                      -- Provider Protocol class ('' for push providers)
    transport TEXT NOT NULL DEFAULT 'local',  -- 'local' = in-server module (RFC-004);
                                              -- 'push' = remote provider node that
                                              -- ingests over HTTP (events/files),
                                              -- never runs server-side sync
    interval INTEGER NOT NULL DEFAULT 3600 CHECK (interval >= 60),
    enabled INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    config TEXT NOT NULL DEFAULT '{}',        -- JSON; provider-opaque
    capabilities TEXT NOT NULL DEFAULT '[]',  -- JSON; derived at registration
    scope_policy TEXT,                        -- JSON; RFC-011 §4.8 operator
                                              -- policy: {rules: [{match, scope}],
                                              -- default: uuid|alias|null}.
                                              -- NULL = ratified default
                                              -- (catch-all → triage)
    registered_at TEXT NOT NULL,
    last_run_id TEXT,                         -- links into provider_runs
    last_run_at TEXT,
    last_status TEXT,                         -- 'success' | 'failed'
    next_due_at TEXT                          -- NULL = due now
);
CREATE INDEX IF NOT EXISTS idx_providers_due ON providers(enabled, next_due_at);

-- Provider run history; account_id (RFC-012 §4.4): '' = provider-level run
-- (account-less providers and all pre-RFC-012 rows), otherwise the
-- provider_accounts.id the run executed. The '' sentinel (not NULL) is
-- deliberate: NULLs are distinct in SQLite unique indexes.
-- The partial unique index enforces single-flight — one running run per
-- (provider, account) — across all server workers: the INSERT that claims
-- a run fails if another run is still marked 'running'.
CREATE TABLE IF NOT EXISTS provider_runs (
    id TEXT PRIMARY KEY,
    provider_name TEXT NOT NULL,
    account_id TEXT NOT NULL DEFAULT '',      -- RFC-012: '' = provider-level
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'success', 'failed')),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    triggered_by TEXT,                        -- 'heartbeat' | 'manual' | 'external-app'
    triggered_by_key TEXT,                    -- api_keys.name of the authenticating key (RFC-012 tagging)
    external_app_id TEXT,                     -- verbatim app-supplied id (X-External-App-Id header; the
                                              -- app self-describes — we don't presume its automations)
    detail TEXT                               -- JSON: counts or error
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_provider_runs_single_flight
    ON provider_runs(provider_name, account_id) WHERE status = 'running';
CREATE INDEX IF NOT EXISTS idx_provider_runs_provider
    ON provider_runs(provider_name, started_at DESC);

-- Provider accounts (RFC-012): one row per (provider, upstream identity).
-- An account binds the provider to a verified subject (email/username) and
-- a credential REFERENCE — tokens stay in HACM, never in this table.
-- Accounts are not principals: they hold no grants and gate nothing
-- (RFC-012 §3); they are the subject of attribution and labeling.
CREATE TABLE IF NOT EXISTS provider_accounts (
    id TEXT PRIMARY KEY,                      -- uuid
    provider_name TEXT NOT NULL,              -- registry name this account feeds
    platform TEXT NOT NULL,                   -- 'google' | 'github' | ...
    subject TEXT NOT NULL,                    -- verified upstream identity (email/username)
    label TEXT,                               -- operator nickname (CLI display)
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'needs_reauth', 'revoked', 'disabled')),
    credential_ref TEXT NOT NULL,             -- HACM credential id ({platform}:{subject})
    config TEXT NOT NULL DEFAULT '{}',        -- JSON; per-account config (overrides provider config)
    scope_policy TEXT,                        -- JSON {rules, default}; RFC-011 §4.8 policy scoped to this
                                              -- account; NULL = inherit provider scope_policy
    capabilities TEXT NOT NULL DEFAULT '[]',  -- JSON; capability grants on this identity
    error TEXT,                               -- last failure summary (CLI display)
    interval INTEGER,                         -- NULL = inherit provider interval
    next_due_at TEXT,                         -- per-account due time (NULL = due now)
    last_run_id TEXT,                         -- links into provider_runs
    last_run_at TEXT,
    last_status TEXT,
    last_verified_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (provider_name, subject)
);
CREATE INDEX IF NOT EXISTS idx_provider_accounts_due
    ON provider_accounts(provider_name, status, next_due_at);

-- Pending app-enrollment requests (RFC-018); rows are inert until operator
-- approval. Infrastructure table alongside provider_runs — deliberately
-- OUTSIDE the entity/delta machinery: an unauthenticated app can only add
-- review-queue rows (bounded, expiring), never mint or escalate; approval
-- (the trust act) mints provider row + key separately.
CREATE TABLE IF NOT EXISTS enrollments (
    id TEXT PRIMARY KEY,                      -- plain uuid (infra table, provider_runs precedent)
    provider_name TEXT NOT NULL,              -- requested slug ^[a-z][a-z0-9_-]{0,63}$
    display_name TEXT,                        -- human device/app label from the request
    device_fingerprint TEXT,                  -- app-supplied, informational
    status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','expired','claimed')),
    requested JSON NOT NULL,                  -- {capabilities:[], provider_capabilities:[], scope_grants:[]}
    approved JSON,                            -- the minted set (null until decided)
    decided_at TEXT,
    decided_by TEXT,                          -- operator user id
    expires_at TEXT NOT NULL,                 -- pending TTL
    claim_token_hash TEXT,                    -- hash of the completion token (single-show key delivery)
    claim_expires_at TEXT,                    -- approved-but-unclaimed TTL
    api_key_id TEXT,                          -- minted key link (set at approval)
    source_ip TEXT,                           -- intake forensics
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_enrollments_status ON enrollments(status, created_at);

-- ============================================================================
-- ARTIFACT SPANS (Project Studio spec §15.4, v0.4.5): fragment spans are
-- CANONICAL cross-app state — Project Studio, ArtiLab, viewers, and agent
-- editors must all reference the same fragment set (single-resolver rule,
-- §15.5). The Artifact ENTITY schema stays untouched (the dependency runs
-- one way: spans reference artifacts, never the reverse). Chunking is
-- computed by the dedicated Artifact Handler (memogarden-artifact-handler,
-- socket worker — no Core access) and persisted by the thin bridge in
-- memogarden-api; deltas carry span_ops diffs, never full sets (v0.4.5).
-- ============================================================================

-- One row per fragment span, CONTENT-ADDRESSED and version-independent: a
-- fragment's block-relative address cannot change without its block
-- changing — and a changed block re-chunks its spans anyway. Insert-only.
CREATE TABLE IF NOT EXISTS artifact_fragment (
    artifact_uuid TEXT NOT NULL,
    fragment_id   TEXT NOT NULL,               -- §6.2 content-hash id (^abc)
    content       TEXT NOT NULL,               -- exact span text
    block_hash    TEXT NOT NULL,               -- content-addressed leaf block
    block_type    TEXT NOT NULL,               -- heading|paragraph|list_item|table|image|standalone_link|code_fence|blockquote|html
    start_char    INTEGER NOT NULL,            -- relative to block text
    end_char      INTEGER NOT NULL,            -- exclusive
    PRIMARY KEY (artifact_uuid, fragment_id)
);

-- Per-version membership (tiny): which fragments belong to which content
-- version, in document order, with version-scoped absolute offsets (abs
-- offsets shift when upstream content changes — they are version-scoped
-- data, not fragment identity).
CREATE TABLE IF NOT EXISTS artifact_span_set (
    artifact_uuid   TEXT NOT NULL,
    content_version TEXT NOT NULL,
    fragment_id     TEXT NOT NULL,
    ord             INTEGER NOT NULL,
    abs_start       INTEGER NOT NULL,
    abs_end         INTEGER NOT NULL,
    PRIMARY KEY (artifact_uuid, content_version, fragment_id, ord)
);

-- Commit-path status: 'pending' when the producer was unreachable at commit
-- time (§15.6 step 4 — the artifact's belief lands first, spans catch up via
-- the change_log sweep); 'ok' once the set lands. One row per version.
CREATE TABLE IF NOT EXISTS artifact_span_status (
    artifact_uuid   TEXT NOT NULL,
    content_version TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('pending', 'ok', 'failed')),
    updated_at      TEXT NOT NULL,
    PRIMARY KEY (artifact_uuid, content_version)
);

-- ============================================================================
-- TRIGGERS
-- ============================================================================

-- Auto-touch updated_at ONLY when the writer did not set it. The
-- unguarded version desynchronized the hash chain: sanctioned edits
-- (update_hash / update_data / supersede) set updated_at = isodatetime.now()
-- and chain that exact value into the entity hash, but the old trigger
-- stomped the column to datetime('now') afterwards, so the stored hash
-- no longer matched the stored fields (RFC-008 v1.3, memogarden-system#6).
CREATE TRIGGER IF NOT EXISTS entity_update_timestamp
AFTER UPDATE ON entity
    FOR EACH ROW
    WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE entity SET updated_at = datetime('now')
    WHERE uuid = NEW.uuid;
END;

-- ============================================================================
-- COMMON QUERIES
-- ============================================================================

-- Q1: Get entity with current state
-- SELECT * FROM entity WHERE uuid = ?;

-- Q2: Get all active user relations for an entity
-- SELECT * FROM user_relation 
-- WHERE (source = ? OR target = ?)
-- AND time_horizon >= (julianday('now') - julianday('2020-01-01'));

-- Q3: Get participant's current focus
-- SELECT json_extract(containers, '$[0]') as current_focus
-- FROM context_frame
-- WHERE participant = ?;