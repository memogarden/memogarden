# Claude provider — operator rulings + mapping bridge (2026-12-27)

Design consult for a Claude session provider. Research evidence: `01-schema-surface-agent-report.md`
(MemoGarden schema + provider precedents) and `02-session-formats-agent-report.md` (on-device
store formats). These three files are the durable record of the consult; the spec
(`providers/claude-importer/README.md`) is built on them.

## Operator rulings (2026-12-27, via AUQ)

1. **Store scope: Claude Code only** — ingest `~/.claude/projects/` JSONL. The ZCode SQLite
   store (`~/.zcode/cli/db/db.sqlite`, 2,466 sessions) is OUT of scope for this provider.
2. **Raw archival: as-is** — byte-exact copy of each session `.jsonl` into Soil
   (AttachmentStore-backed File fact), no scrubbing.
3. **Next step: provider spec first** — README for lookover before any implementation.

## Store completeness note (operator question, answered 12-27)

`~/.claude/projects/` is the PRIMARY native transcript store, not a cache: sessions run on this
laptop are appended locally as they happen. Corroborated: 54 loose session files vs 55 prompt
lines in `history.jsonl`. It is NOT complete history: claude.ai web/app chats are server-side
(not here), other machines' sessions are not here, and age-purge exists
(`cleanupPeriodDays`, `cleanup.ts` in the source archive) — on-device evidence: 3 orphaned
`subagents/` dirs in `-home-kureshii-memogarden/` whose main `.jsonl` was removed. Surviving
window on-device: 2026-08-13 → 2026-09-10 (parade-state 49 files, sysadmin 4, dev-shm 1);
older sessions than that are already gone. The as-is archival ruling is therefore the
durability lane, and the backfill scope is exactly the surviving window (54 files).

## Mapping decisions (parent synthesis — trace: reports 01 + 02)

- One ConversationLog entity per session file; natural key `{"source": "claude",
  "session": <sessionId>}` flat in `data` (whatsapp-importer convention).
- Sidechains: one ConversationLog per `subagents/agent-*.jsonl`;
  `data.parent_uuid` → parent session's ConversationLog (field exists: "branch point");
  `metadata.cc_sidechain = true`.
- Message facts: narrative turns + system lines (`api_error`, `informational`,
  `compact_boundary` → `message_type='system'`, Missy renders as event-lines).
  NOT minted (parse counters only): `queue-operation`, `file-history-snapshot`,
  `last-prompt`, `attachment`. Thinking blocks → `metadata.thinking` on the assistant
  Message (metadata is outside the FTS index).
- ToolCall facts (schema exists, zero minters today — `schemas/types/facts/toolcall.schema.json`):
  one per `tool_use` block, joined to the paired `tool_result` by id (verified joinable 7/7);
  `native_id` = tool_use id; `caller='claude-code'` (already in the schema enum);
  `result.output` capped head+tail (FTS bloat guard), fact `fidelity='summary'` when capped;
  `result.status` from `is_error` (success/error, null when unpaired).
- `data.native_id` mandatory from day one (line `uuid`; telegram lesson — whatsapp v1's
  null native_id is a known dedup pain). Session linkage rides
  `metadata.cc_session_id` (Missy filter-path precedent: `wa_chat_jid`).
  ConversationLog `items` left EMPTY (provider convention; ordering via `metadata.seq`
  = line index + `realized_at`).
- Raw transcript: File fact (`filename`, `sha256`, `size`, `content_path` via AttachmentStore;
  sessions-importer shape) + `system_relation originated_from` File → ConversationLog
  (precedent: 42 download edges File→Session).
- Retirement: upstream file deletion → retire the ConversationLog entity (drain `retire` op);
  facts + raw artifact persist (facts immutable; supersede on content-hash change for
  re-scanned lines).
- Cursor: per-file (inode, size, offset); inode change or size shrink → full re-scan
  (append-only main path verified in source; rewrites only for title persistence /
  remote-sync / fork re-stamping). `compact_boundary` is appended mid-file, not a rewrite.
- Exclusion rule: only `^[0-9a-f-]{36}\.jsonl$` files directly under a project dir are
  transcripts. `~/.claude/projects/memogarden/` is a 20GB stray repo-copy — the uuid-file
  rule excludes it; never walk that dir by name.
- Scoping: NO triage scope for v1 (open question for operator).
- Unknown line types: skip + count (vocabulary grows: `ai-title`, `queue-operation`,
  `file-history-snapshot` are recent additions).
