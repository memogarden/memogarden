# Findings Report: On-Device AI-CLI Session Stores

## 1. Claude Code: `~/.claude/projects/` (JSONL transcripts)

Layout: `<munged-cwd>/<sessionId>.jsonl` (loose files) + `<sessionId>/` subdirs holding `subagents/agent-<hash>.jsonl` and `agent-<hash>.meta.json`.

| project dir | loose .jsonl | bytes |
|---|---|---|
| `-home-kureshii-61cssb-parade-state/` | 49 | 158,983,892 (159MB) |
| `-dev-shm/` | 1 | 463,426 |
| `-home-kureshii-sysadmin/` | 4 | 1,263,672 |
| `-home-kureshii-memogarden/` | 0 | 843,780 (only 3 uuid subdirs with subagents) |
| `-home-kureshii-memogarden-{mars,mush}/`, `-olivia/` | 0 | 0.3–2MB each (stray files, no .jsonl) |
| `-home-kureshii-61cssb-*` others | 0 | <10KB |
| `memogarden/` (unmunged) | 0 | **20,156,035,020 (20GB)** — NOT a session store: a full copy of the memogarden repo (AGENTS.md, .git, app-budget/...). Anomaly; exclude from ingestion. |

Sampled file: `-home-kureshii-61cssb-parade-state/5c77a6ac-...jsonl` (52KB, 29 lines).

Distinct line `type` values and keys (union across samples):
- `assistant` (15): envelope `uuid, parentUuid, timestamp, sessionId, cwd, gitBranch, isSidechain, slug, version, userType, entrypoint, type` + `message` + `requestId` (present in larger files). `message` keys: `id, model, role, stop_reason, stop_sequence, type, usage`.
- `user` (8): same envelope + `permissionMode, promptId, sourceToolAssistantUUID, toolUseResult` (structured tool-output receipt, dict-or-str).
- `attachment` (1): envelope + `attachment{content, isInitial, skillCount, type}`.
- `queue-operation` (2): `type, sessionId, timestamp, operation` (operation is a plain string, e.g. "enqueue").
- `file-history-snapshot` (2): `type, messageId, isSnapshotUpdate, snapshot{messageId, timestamp, trackedFileBackups}` (values are path->backup-path strings).
- `last-prompt` (1): `type, sessionId, lastPrompt`.
- `system` (from sysadmin + compact samples): envelope + `subtype, content, level, isMeta, logicalParentUuid`; subtypes seen on device: `api_error` (44), `compact_boundary` (2), `informational` (1). Compact line adds `compactMetadata{preTokens, trigger}`.
- `ai-title` (3, sysadmin only).

Content blocks (exact nesting):
- assistant `message.content` = array of `{type:'text', text}`, `{type:'thinking', thinking, signature}`, `{type:'tool_use', id, name, input}`.
- Following user-role line `message.content` = array containing `{type:'tool_result', tool_use_id, content, is_error?}`.
- Joinability verified: 7 tool_use ids, 7 tool_result ids, intersection 7/7 in sampled file. Pairing hint also on user line: `sourceToolAssistantUUID`.
- No base64/image content blocks observed in samples.

Chains: `uuid`/`parentUuid` single-linked; null-parent lines counted 6 (non-chained types + first message). No forked parents (a parent with 2 children) in sample.

Sidechains: separate files, always `<sessionId>/subagents/agent-*.jsonl` with `isSidechain:true` on every line; `meta.json` = `{agentType, description}` only.

## 2. Claude Code satellite state

- `~/.claude/sessions/` — **empty dir** (legacy layout, unused).
- `~/.claude/state/` — **empty dir**.
- `~/.claude/todos/` — **empty** (0 files).
- `history.jsonl` — 55 lines, prompt history: `{display, pastedContents, project, sessionId, timestamp(ms epoch)}`.
- `shell-snapshots/` — 20 files `snapshot-bash-<epoch>-<id>.sh`.
- `file-history/` — 74 uuid dirs (per-session file-edit backups); `session-env/` — 55 uuid dirs.
- Also present: `plans/`, `ide/`, `telemetry/`, `debug/`, `backups/`, `plugins/`, `skills/`, `cache/`, `.credentials.json`, `settings.json`, `stats-cache.json`.
- **No sqlite/db files anywhere under `~/.claude`** (find confirmed; all hits were under `~/.zcode`).

## 3. ZCode store: `~/.zcode/cli/db/db.sqlite`

SQLite (WAL), **2,425,208,832 bytes** live, mtime now. 24 tables; core transcript schema (opencode-lineage, NOT Claude JSONL):
- `session(id, project_id, workspace_id, parent_id, slug, directory, path, title, version, share_url, summary_additions/deletions/files/diffs, revert, permission, time_created, time_updated, time_compacting, time_archived, task_type, title_source, title_message_id, trace_id, time_deleted, last_outcome, owner_project_path)` — **2466 sessions, 0 with time_deleted**, span 2026-09-10 → 2026-12-26, 93 project_ids / 74 directories (top: OCR_working 867, memogarden 706, HC-scans 166, sysadmin 133).
- `message(id, session_id, sequence, time_created, time_updated, data JSON)` — 171,423 rows. `data` keys: `role, agent, anchor, time, semantics` + model fields (`modelID/modelId, providerID/providerId, mode, cost, tokens, finish, path, parentID, tools, modelSelection, contextSnapshot, metadata`).
- `part(id, message_id, session_id, sequence, ..., data JSON)` — 663,514 rows. `data.type` values: `text, reasoning, tool, step-start, step-finish, timeline`. `tool` part: `{callID, tool, state{input, output, status, time, title, metadata}}` — tool call+result unified in one row (no separate tool_result row; join by `callID`).
- `session_entry(id, session_id, type, time_created, time_updated, data)` — runtime metadata only; types are all `runtime/*`: workspace_checkpoint (32,604), model_selection (2,466), execution_state, file_change_summary, bash_shell_selection, prompt_snapshot, user_input_auto_resolution, command_fact, session_features, permission_full_access.
- Supporting tables: `session_purge` (tombstones + insert/update-abort triggers = deletion mechanism), `input_history`, `todo`, `tool_usage`, `turn_usage`, `model_usage`, `permission`, `local_setting`, `session_runtime_presence`, `session_input`, `session_target`, `session_task_link`, `workflow_*`, `dwf_*`, `schema_migration`, `zcode_database_identity`.
- Sibling dirs: `rollout/` = raw model I/O dumps `model-io-sess_<id>.jsonl` (keys: `request, response, requestId, sessionId, traceId, turnId, attempt, model, querySource, durationMs, startedAt, completedAt, type`; only 3 files present — current session + 2 subagents, actively appended); `agents/`, `exec/`, `artifacts/` per-`sess_*` dirs; `image-cache/`, `pdf-cache/`, `video-cache/`, `memories/`, `log/`.
- `~/.zcode/v2/tasks-index.sqlite` — 16 tables (tasks, task_groups, automations, automation_runs, hosts, projects, project_roots, remote_project_entries, session_creation_commands, task_purge, migrations...). Automation state only, not transcripts.

## 4. Source-of-truth evidence

(a) `/opt/ZCode/resources/app.asar` (engine is here; `app.asar.unpacked/zcode.cjs` is not — 0 storage hits): `'db.sqlite'` x3, `'model-io'` x14, `'rollout'` x54, `'.jsonl'` x31 (generic), `'compact'` x1406 (mostly i18n/UI), **`'parentUuid'` x0, `'originalSessionId'` x0** → ZCode never writes Claude-style transcripts; JSONL is used only for model-io rollout dumps.

(b) `/home/kureshii/memogarden/collection-claude-code-source-code/claude-code-source-code/` — persistence module: **`src/utils/sessionStorage.ts`** (5105 lines).
- Paths: `join(projectDir, "${sessionId}.jsonl")`; agents at `agent-<agentId>.jsonl` + `.meta.json`.
- Normal write = `fs.appendFileSync(..., {mode: 0o600})` — append-only.
- Rewrite paths exist but are edge cases: title persistence (`writeFile(sessionFile, lines.join('\n'))`, filters malformed lines), remote-sync replace (`writeFile ... truncates`), and `FRESH.jsonl` sessionId re-stamping during fork/resume recovery.
- Fork (`src/commands/branch/branch.ts`): writes a NEW `<forkSessionId>.jsonl`; every entry's `sessionId` rewritten to fork id, `forkedFrom: {sessionId: originalSessionId, messageUuid}` preserved; `content-replacement` entry type exists.
- Compaction (`src/QueryEngine.ts`): emits `system`/`compact_boundary` messages **appended** into the same file (with `logicalParentUuid` bridge), no file rewrite.
- Deletion: `src/utils/cleanup.ts` — `cleanupPeriodDays`-based age purge; `deleteRemoteAgentMetadata` unlink (meta only).

## 5. Volatility assessment

(a) Compaction: 2 `compact_boundary` system lines mid-file in parade-state, with `compactMetadata{preTokens, trigger}` and `logicalParentUuid` — appended, not rewritten. (b) Branch leaves: 0 forked parentUuid nodes in sampled files. (c) Fork markers: `forkedFrom` / `originalSessionId` — **0 occurrences on device** (feature exists in code, unused here). (d) Deleted sessions: yes — `-home-kureshii-memogarden/` has 3 uuid dirs whose main `<sessionId>.jsonl` are gone while `subagents/` remain (age-based cleanup); ZCode counterpart is `session_purge` table (0 rows live though). (e) Sizes: one dominant project (parade-state 159MB/49 files); rest ≤2MB; `projects/memogarden/` 20GB is repo-copy noise, not transcripts. (f) Append-only in practice: per-file mtimes match last internal timestamps (internal UTC vs local +8h); timestamp inversions small (11/1965 lines, e.g. queue ops/attachments interleaved) — consistent with append + rare out-of-order metadata writes; source confirms appendFileSync as the main path, with rewrite only for title/remote-sync. Ingestion design: treat Claude Code files as append-only streams with occasional in-place line filtering; treat ZCode as a live WAL SQLite DB (sample read-only via `immutable=1`; WAL means tail rows change under you — poll by row id/sequence, not offset).