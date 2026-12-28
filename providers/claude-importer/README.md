# claude-importer — Provider Spec

Claude Code session-ingestion provider for MemoGarden: syncs the operator's
local Claude Code transcript store — `~/.claude/projects/` JSONL on this
laptop — into Soil/Core as `Message` facts (narrative turns + system lines),
`ToolCall` facts (the schema's first minter — the type exists today with
zero minters), and `ConversationLog` entities (one per session file;
sidechains as child logs), plus a byte-exact raw-archival copy of each
transcript as `File` facts in the AttachmentStore.

**Status: design, awaiting operator lookover.** Store scope and the mapping
were ruled by the operator on 2026-12-27 (§1); this spec writes the
ratified mapping out for lookover. Implementation not started.

**This is a provider spec, not an RFC.** The provider instantiates ratified
patterns — RFC-013 (registered provider + heartbeat/trigger), RFC-014
(`ENTITY_UPSERTS`), RFC-016 (`Message`/`ConversationLog` conventions,
natural-key upserts, supersede semantics), RFC-020 (`originated_from`) —
and introduces **no new fact types, no new entity types, no schema
changes**. The durable research record behind every decision below:
`notes/claude-provider-research/` — `00-rulings-and-mapping.md` (ratified
rulings + mapping bridge), `01-schema-surface-agent-report.md` (schema +
provider precedents), `02-session-formats-agent-report.md` (on-device
formats). Runbook mechanics accrue in a `HANDOVER.md` once implementation
starts (doc-layering rule, `docs/agents.md`).

---

## §1 Operator rulings (2026-12-27, via AUQ)

| Call | Decision |
|---|---|
| Store scope | **Claude Code only** — ingest `~/.claude/projects/` JSONL. The ZCode SQLite store (`~/.zcode/cli/db/db.sqlite`, 2,466 sessions) is OUT of scope for this provider |
| Raw archival | **As-is** — byte-exact copy of each session `.jsonl` into Soil (AttachmentStore-backed `File` fact), no scrubbing |
| Sequencing | **Spec first** — this README for lookover before any implementation |

Store-completeness finding carried from the same consult: `~/.claude/projects/`
is the PRIMARY native transcript store (sessions are appended locally as
they run; 54 loose session files vs 55 `history.jsonl` prompt lines) — but
not complete history: claude.ai chats are server-side, other machines'
sessions are absent, and `cleanupPeriodDays` age-purge has already eaten
everything older than the surviving window (2026-08-13 → 2026-09-10). The
as-is archival ruling is the durability lane against that purge; the
backfill scope is exactly the surviving corpus (§6).

Carried mapping decisions (trace: reports 00 + 01 + 02; expanded in
§4–§6): `data.native_id` mandatory from day one; session linkage rides
`metadata.cc_session_id`; ConversationLog `items` left empty; ToolCall
mapping with capped outputs + `fidelity='summary'`; entity retirement on
upstream deletion; per-file `(inode, size, offset)` cursors; the
uuid-filename exclusion rule; no triage scope in v1; unknown line types
skip + count.

## §2 Non-goals

- **The ZCode SQLite store** (`~/.zcode/cli/db/db.sqlite`: 2.2GB live WAL,
  2,466 sessions / 171k messages / 663k parts, opencode-lineage schema) —
  ruled out for this provider. A future ingest there would need different
  polling semantics (live WAL: poll by row id/sequence, never file offset).
- **`~/.zcode/**` rollout dumps** (`rollout/model-io-sess_*.jsonl` raw
  model I/O) — same ruling.
- **claude.ai server-side chats** and **other machines' sessions** — not on
  this device; no remote API lane in v1.
- **Satellite state** — `history.jsonl`, `todos/`, `shell-snapshots/`,
  `file-history/`, `session-env/`, `plans/`, `ide/`, `telemetry/`,
  `debug/`, `backups/` are not ingested in v1. (`history.jsonl`'s 55
  prompt lines corroborate completeness but carry no transcript content.)
- **No scrubbing** of raw transcripts (ruling; rationale in §8).
- **No writes, ever** — the provider holds no Claude Code credentials and
  only reads under `~/.claude`.

## §3 Sources & format

**Layout.** `<munged-cwd>/<sessionId>.jsonl` loose files (cwd with
`/`→`-`), plus `<sessionId>/` uuid subdirs holding
`subagents/agent-<hash>.jsonl` sidechain transcripts and
`agent-<hash>.meta.json` (`{agentType, description}`). Surviving corpus on
this laptop (2026-12-27): parade-state 49 files / 159MB, sysadmin 4 /
1.2MB, dev-shm 1 / 0.5MB, and 3 orphaned sidechain trees under
`-home-kureshii-memogarden/` whose main transcripts the age-purge already
removed. `projects/memogarden/` (unmunged) is a 20GB stray repo-copy —
NOT a session store.

**Exclusion rule (ruling).** Only files matching `^[0-9a-f-]{36}\.jsonl$`
DIRECTLY under a project dir are main transcripts; the sidechain lane is
`<uuid-dir>/subagents/agent-*.jsonl`. The uuid rule structurally excludes
the 20GB `projects/memogarden/` copy; additionally only munged-name dirs
(leading `-`) are enumerated, so that dir is never listed. Never walk it
by name.

**Line grammar.** One JSON object per line; common envelope keys:
`uuid, parentUuid, timestamp, sessionId, cwd, gitBranch, isSidechain,
slug, version, userType, entrypoint, type`. Distinct `type` values
observed on-device:

| line `type` | distinctive keys | v1 disposition |
|---|---|---|
| `assistant` | `message.content[]` = `text` / `thinking` / `tool_use` blocks; `requestId` | Message (text blocks) + ToolCall (tool_use) + `metadata.thinking` |
| `user` | `message.content[]` incl. `tool_result`; `toolUseResult` (dict-or-str receipt); `sourceToolAssistantUUID` | Message (text blocks only); `tool_result` blocks pair into ToolCalls — never a Message |
| `system` | `subtype` (`api_error` / `informational` / `compact_boundary`), `content`, `level`, `isMeta`, `logicalParentUuid`; compact adds `compactMetadata{preTokens, trigger}` | Message, `message_type="system"` |
| `attachment` | `attachment{content, isInitial, skillCount, type}` | not minted (parse counter) |
| `queue-operation` | `operation` (plain string) | not minted (parse counter) |
| `file-history-snapshot` | `snapshot.trackedFileBackups` | not minted (parse counter) |
| `last-prompt` | `lastPrompt` | not minted (parse counter) |
| `ai-title` | recent vocabulary addition | skip + count |
| unknown | vocabulary grows | skip + count |

**Tool pairing.** Assistant `tool_use{id, name, input}` blocks pair with
the following user line's `tool_result{tool_use_id, content, is_error?}`
by id (joinability verified 7/7 in sampled files);
`sourceToolAssistantUUID` hints the same join. No base64/image blocks
observed.

**Volatility.** Normal write = `fs.appendFileSync(..., {mode: 0o600})` —
append-only. Rewrite paths exist but are edge cases: title persistence
re-filters lines in place; remote-sync truncating replace; fork/resume
re-stamping to `FRESH.jsonl` (`forkedFrom`/`originalSessionId`: 0
occurrences on-device). `compact_boundary` lines are APPENDED mid-file,
not a rewrite. Timestamp inversions are small (11/1965 sampled lines) —
file order is preserved as truth. Deletion is the `cleanupPeriodDays`
age-purge (on-device evidence: the 3 orphaned sidechain trees).

## §4 Entity mapping

Central table. Exact field names per `schemas/types/facts/{message,
toolcall,file,item}.schema.json`,
`schemas/types/entities/conversationlog.schema.json`, and the rulings.
`canonical_at` = the line's `timestamp` (when it happened);
`realized_at` = mint time (runtime).

| JSONL construct | MemoGarden target | Mapping |
|---|---|---|
| session file `<uuid>.jsonl` | **ConversationLog upsert** | natural key `{"source": "claude", "session": "<sessionId>"}` flat in `data`; `items: []` (provider convention — ordering rides `metadata.cc_seq` + `canonical_at`); `parent_uuid: null`; `created_at`/`updated_at` = first/last line timestamps; `summary: null`, `collapsed: false`; upsert gated to sessions contributing ≥1 new fact per tick (no entity churn on dedup-only ticks) |
| `assistant` line, `text` blocks | **Message fact** | `data.native_id` = line `uuid`; `sender="assistant"`, `recipient=null`, `channel=<sessionId>`, `message_type="text"`, `in_reply_to=null`, `subject=null`, `fragments=[]`, `content_type="text/plain"`, `body` = text blocks joined `\n` |
| `assistant` line, `thinking` block | **`metadata.thinking`** on that Message | joined when multiple; metadata sits OUTSIDE the FTS index — thinking stays unindexed |
| `assistant` line, `tool_use` block | **ToolCall fact** | `data.native_id` = tool_use `id`; `tool` = block `name`; `operation` = block `name` (single-tier vocabulary — mirrored); `params` = block `input`; `caller="claude-code"`; `context=null` (v1); `result=null` until paired |
| paired `tool_result` (next `user` line, joined by `tool_use_id`) | **fills the ToolCall's `result`** | `result.status` = `"error"` when `is_error` else `"success"` (null when unpaired); `result.output` = content normalized to string, CAPPED head+tail (below); `result.timestamp` = carrying user line's `timestamp`; fact `fidelity='summary'` when capped, `'full'` otherwise |
| `user` line, `text` blocks | **Message fact** | same shape as the assistant Message with `sender="user"`; the `toolUseResult` receipt key is ignored |
| tool-result-only `user` line | **no Message** | its blocks feed the paired ToolCalls only |
| `system` line (`api_error` / `informational` / `compact_boundary`) | **Message fact** | `message_type="system"` (Missy renders event-lines); `sender="system"`; `body` = `content` normalized to string; `metadata.kind` = the `subtype` (unknown system subtypes mint the same way) |
| `queue-operation` / `file-history-snapshot` / `last-prompt` / `attachment` | **not minted** | parse counters, surfaced in the tick summary |
| unknown line `type` | **skip + count** | vocabulary grows (`ai-title`, `queue-operation`, `file-history-snapshot` are recent additions) |
| `subagents/agent-<hash>.jsonl` | **child ConversationLog upsert** | natural key `{"source": "claude", "session": "<sessionId>", "agent": "agent-<hash>"}` (dir name = owning session); `data.parent_uuid` = parent ConversationLog's core uuid — the schema's "branch point"; facts inside carry `metadata.cc_sidechain=true`; `agent-<hash>.meta.json` not ingested |
| orphaned sidechain (parent transcript already purged) | **child ConversationLog, `parent_uuid: null`** | the branch point is unknowable; still ingested (3 such trees on-device) |
| raw transcript bytes | **File fact** | `data`: `filename` (`<sessionId>.jsonl` / `agent-<hash>.jsonl`), `mime_type="application/x-ndjson"`, `size`, `sha256`, `content_path` (AttachmentStore shard `digest[:2]`), `title`=filename; byte-exact copy, idempotent per sha256 |
| File ↔ its ConversationLog | **`system_relation` `originated_from`** (File → ConversationLog) | first File→ConversationLog pairing (precedent: 42 File→Session edges, sessions-importer downloads); ruled mapping — the copy is the session's origin bytes, not its content |

**Unpaired handling.** A `tool_use` with no `tool_result` before EOF
(crash mid-turn) keeps `result=null`, `status=null`. An orphan
`tool_result` with no preceding `tool_use` is a pairing-failure counter
(not minted; none observed — 7/7 join).

**ToolCall output cap.** `result.output` keeps the first
`tool_output_cap_bytes` (4096) and last 4096 bytes separated by a literal
`\n…[claude-importer: elided N bytes]…\n` marker. The cap is the FTS
bloat guard (§10); full outputs survive in the raw File copy, reachable
via `originated_from`. The value is a proposal — §11d.

**Fact metadata envelope** (Message and ToolCall alike):

| metadata key | value |
|---|---|
| `provider` | `"claude-importer"` |
| `source` | `"claude_code"` |
| `cc_session_id` | line `sessionId` (Missy filter-path precedent: `metadata.wa_chat_jid`) |
| `cc_project` | munged project dir name (e.g. `-home-kureshii-61cssb-parade-state`) |
| `cc_sidechain` | `true` on facts from sidechain files (key absent otherwise) |
| `cc_seq` | zero-based line index in the file (ordering with `canonical_at`) |
| `cc_git_branch` | line `gitBranch` |
| `cc_version` | Claude Code version stamp on the line |
| `kind` | `text` / `api_error` / `informational` / `compact_boundary` (Missy chip/event vocabulary) |
| `thinking` | assistant thinking text — Message facts only, when present |
| `content_hash` | sha256 of the canonical `data` payload (supersede key, §5) |
| `scanned_at` | tick time, ISO 8601 |

No `metadata.scopes` in v1 (§9).

**Raw File metadata**: `provider`, `source`, `cc_session_id`,
`cc_project`, `cc_sidechain`, `storage_root`, `scanned_at` (File
provenance convention — metadata free-form per the file.schema.json
provenanceProfile).

## §5 IDs, dedup, supersede

- **`data.native_id` mandatory from day one** — Message ← line `uuid`;
  ToolCall ← tool_use `id` (telegram lesson; whatsapp v1's null native_id
  is a known dedup pain).
- **Dedup**: `(cc_session_id, native_id)` probed before yield — a re-yield
  is a no-op (at-least-once drains are harmless, the sessions-importer B3
  pattern).
- **Supersede**: re-scan recomputes `content_hash` (sha256 over
  `json.dumps(data, sort_keys=True)`); same key + different hash → mint a
  new fact, then BOTH `soil.mark_superseded(old, new, now)` AND
  `SystemRelation(kind="supersedes", source=new, target=old)` — the
  telegram spec's explicit correction of whatsapp's relation omission.
  Drift sources are the three rewrite paths (§3): rare but real.
- **Facts are immutable**; no fact-level retire exists (supersede only).
  Entities are mutable with a hash chain — retirement in §6.
- **Idempotent upserts**: ConversationLog by natural-key find-by-data,
  gated (§4) so dedup-only ticks mint no entity churn. Raw File facts are
  idempotent per sha256; a changed sha256 (rewrite) mints a new File fact
  superseding the previous (same both-halves rule); the old store copy
  stays (content-addressed, immutable).

## §6 Sync design

- **No daemon.** In-server registered provider on the shared heartbeat —
  `interval 3600` (proposal; local files, cheap ticks), immediate trigger
  via `POST /api/v1/providers/claude/run`. Single half: the source is
  local files on this host — no staging lane, no off-server half (unlike
  whatsapp/telegram); +0 systemd units, +0 venvs.

  ```bash
  memogarden register provider claude \
    --module claude_importer.importer --class ClaudeImporter \
    --interval 3600 \
    --config '{"projects_root": "~/.claude/projects",
               "store_root": "~/.local/share/memogarden/attachments",
               "state_path": "~/.local/share/memogarden/claude-sync-state.json",
               "tool_output_cap_bytes": 4096,
               "retire_grace_ticks": 2}'
  ```

  | config key | default |
  |---|---|
  | `projects_root` | `~/.claude/projects` |
  | `store_root` | `~/.local/share/memogarden/attachments` |
  | `state_path` | `~/.local/share/memogarden/claude-sync-state.json` |
  | `tool_output_cap_bytes` | `4096` |
  | `retire_grace_ticks` | `2` |

- **State**: `~/.local/share/memogarden/claude-sync-state.json` — the flat
  per-provider state-file convention on this host
  (`gmail-sync-state.json`, `tada-sync-state.json`,
  `billy-sync-state.json`, `rss-feed-state.json`); shape
  `{"version": 1, "files": {"<abs path>": {"inode", "size", "offset",
  "scanned_at", "absent_ticks"}}}`. Importer-written only.
- **Tick**: discovery walk of `projects_root` (munged-name dirs only, §3)
  → per file: cursor `(inode, size, offset)` match → skip; size grown →
  read from offset to the last complete newline (a partial tail is never
  parsed); **inode changed or size shrank → full re-scan** (native_id
  dedup makes it idempotent; changed lines supersede). Cursor advances
  only on a clean run (the gmail-importer rule). Per-file yield order:
  facts → gated ConversationLog upsert → raw File fact →
  `originated_from` edge (both endpoints exist by then).
- **Backfill**: the first tick ingests the surviving corpus — 54 main
  transcripts (parade-state 49 / sysadmin 4 / dev-shm 1; window
  2026-08-13 → 2026-09-10; ~160MB, parade-state dominant) plus the 3
  orphaned sidechain trees (`parent_uuid: null`). Raw archival roughly
  doubles that on disk (~160MB into the AttachmentStore) — accepted by
  the as-is ruling.
- **Batching**: drain-lane ops `create` / `amend` / `retire`
  (`api/handlers/drain.py`) — this provider yields `upsert_entity` and
  `retire_entity`; capabilities `ENTITY_UPSERTS` + `ENTITY_RETIRES`
  declared at registration; the runtime commits per yield, Core-first,
  with the Soil EntityDelta mirror.
- **Retirement**: upstream deletion is routine (`cleanupPeriodDays`
  age-purge). A tracked file absent from disk increments `absent_ticks`;
  at `retire_grace_ticks` (2) consecutive absent ticks → drain `retire`
  op for its ConversationLog (bare Tombstone entity +
  `core.entity.supersede`, payload empty, idempotent via
  `_find_retired_entity`). **Facts + the raw File fact persist** — facts
  are immutable; it WAS observed. Reappearance resets the counter (new
  inode → full re-scan). Retired sessions are not resurrected in v1 (a
  sessionId uuid collision is practically impossible). Sidechain children
  retire on their own file's absence; a retired parent leaves children's
  `parent_uuid` dangling (accepted — cleanup removes whole trees in
  practice). The grace value is a proposal — §11e.

## §7 Credentials

None. The source is local files (mode 0600, owned by the api process
user); the provider reads only — no network egress, no HACM reference, no
`provider_accounts` row (the RFC-012 lane is unused: nothing to
credential). The read-only invariant is structural (§2).

## §8 Security & privacy

- **Transcripts contain secrets in practice**: tool outputs echo
  environment dumps, tokens, file contents; prompts quote credentials.
- **The as-is archival ruling (2026-12-27) accepts this, with rationale**:
  soil.db custody already holds the operator's financial corpus (the
  first MemoGarden domain); the AttachmentStore is the same single-custody
  domain on the same disk and backup lane. No custody boundary is crossed,
  and a scrub pass would break the archival claim ("byte-exact") with a
  lossy transform for no boundary gained.
- **No scrubbing in v1.** Consequence: raw copies ride the
  default-unscoped posture alongside the rest of the operator's local
  corpus (no scope stamps in v1, §9).
- **Possible future variant (flagged, not designed)**: a scrub/allowlist
  pass writing a DERIVED redacted copy (the original never leaving the
  source dir), stamped `metadata.derivation` per the 2026-12-17 File
  provenance convention — worth designing only if transcripts ever leave
  the single-custody domain.

## §9 Scoping

**No triage scope in v1** (ruling 2026-12-27): facts mint without
`metadata.scopes`; no SG-7 provider scope policy is configured. Which lane
agent sessions belong in (triage, a dedicated agent-sessions scope,
per-project scopes) is an open question (§11b). `contained_by` scope
inheritance is moot in v1 — no containment edges are written (session
linkage rides `metadata.cc_session_id`).

## §10 Search plane impact

- **Message bodies are lexically searchable with zero provider work**:
  soil `item_fts` is a trigger-maintained FTS5 external-content index over
  ALL `item.data`; `/mg search` lexical (BM25) covers them, and Missy's
  `searchMessages` filters hits to `Message` client-side.
- **Not added to the embed whitelist in v1**: `memogarden-search`
  `build_search_index.py` embeds `TYPES = ("Email", "File", "Note",
  "Entry", "Event")` — Message is not a member today and stays out
  (§11c).
- **ToolCall output caps are the FTS bloat guard**: the surviving corpus
  is ~160MB across 54 files (parade-state 159MB/49), dominated by tool
  outputs — uncapped `result.output` would flood `item_fts` and any
  future embedding. Full outputs remain reachable through the raw File
  copy (`originated_from`).
- **Note**: File IS in the embed whitelist — raw-transcript File facts
  join the vector plane through the existing lane. Their data is
  metadata-shaped (`filename`/`sha256`/`title`), so vectors describe the
  artifact, not its contents — accepted as-is.

## §11 Open questions — RESOLVED 2026-12-28 (operator rulings)

(a) **Missy follow-ups** — three, all client-side: (i) the messages query
hardcodes `metadata.wa_chat_jid` (`missy.ts:131-134`) — a `cc_session_id`
lane (or a generalized session key) is needed before claude sessions
render; (ii) Missy queries `Message` facts only — ToolCall facts and
their capped outputs are invisible to the thread view; (iii) the
conversation list has no source filter — whatsapp chats and claude
sessions will intermix. Implementation slice in flight 2026-12-28
(`memogarden-missy` `feat/claude-sources`).

(b) **Triage scope** — RESOLVED (2026-12-28): facts stay UNSCOPED as a
standing posture — agent sessions are a first-class record source, not a
downloads-inbox item; §9 revisits only if a scope policy lands.

(c) **Embed whitelist** — RESOLVED (2026-12-28): `Message` and `ToolCall`
stay OUT; lexical FTS is the search plane for chat. Coverage + rationale
doc: `memogarden-search/docs/coverage.md` (minted 2026-12-28).

(d) **ToolCall output cap** — CONFIRMED (2026-12-28): 4096 head + 4096
tail stands as registered.

(e) **Retire grace** — CONFIRMED (2026-12-28): 2 consecutive absent ticks
stands as registered (retire = MemoGarden tombstone+supersede of the
ConversationLog entity once the transcript file is confirmed gone from
disk; minted facts and the AttachmentStore copy persist).

## §12 Implementation checklist

1. **Reader/parser + mapping** — package `claude_importer` in this
   directory (`reader.py`: discovery walk, uuid gate, JSONL line
   dispatch; `mapping.py`: the §4 tables). Fixtures: frozen JSONL samples
   pin the line-type vocabulary, envelope keys, tool_use/tool_result
   pairing, `compact_boundary`, cap behavior.
2. **Sync loop + cursors** — per-file `(inode, size, offset)` drain,
   state file, registration (capabilities + interval + config),
   advance-only-on-clean rule, tick summary counters.
3. **Raw archival lane** — AttachmentStore copy, File facts,
   `originated_from` edges, sha256 idempotency + supersedes on sha
   change.
4. **Retirement** — `absent_ticks` counters, retire ops, `ENTITY_RETIRES`
   verified end-to-end (tombstone + supersede; facts persist).
5. **Tests** — pytest under `tests/` with the provider PYTHONPATH
   convention (sessions-importer pattern):

```bash
PYTHONPATH="$PWD/providers/claude-importer:$PWD/memogarden-utils:$PWD/memogarden-system" \
  memogarden-api/.venv/bin/python -m pytest providers/claude-importer/tests/ -q
```

## §13 References

- Rulings + mapping bridge:
  `notes/claude-provider-research/00-rulings-and-mapping.md` (ratified
  2026-12-27) · schema surface: `01-schema-surface-agent-report.md` ·
  on-device formats: `02-session-formats-agent-report.md`
- Schemas: `schemas/types/facts/message.schema.json`,
  `schemas/types/facts/toolcall.schema.json`,
  `schemas/types/facts/item.schema.json`,
  `schemas/types/facts/file.schema.json`,
  `schemas/types/entities/conversationlog.schema.json`,
  `schemas/relations.md` (`originated_from`)
- Provider precedents: `providers/whatsapp-importer/README.md`
  (watermarks/dedup/supersede) · `providers/sessions-importer/README.md`
  (File fact + AttachmentStore + `originated_from`) ·
  `providers/telegram-importer/README.md` (spec form;
  supersedes-relation correction)
- Missy render contract: `memogarden-missy` (`Thread.tsx`
  KIND_TAGS/event-lines, `lib/missy.ts` query paths)

---

**Last Updated:** 2026-12-27
**Maintained by:** project contributors
