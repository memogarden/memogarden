"""ClaudeImporter — the Provider Protocol implementation (README §6).

Registered shape: ``--module claude_importer.importer --class
ClaudeImporter`` with capabilities ``ENTITY_UPSERTS`` + ``ENTITY_RETIRES``
(derived at registration from these class flags). No daemon: one sync on
the shared heartbeat (or ``POST /api/v1/providers/claude/run``); the
source is local files on this host — no credentials, no network (§7).

Sync design (README §6):
- per-file ``(inode, size, offset)`` cursors in the flat state file;
  ``(inode, size, offset)`` match (offset == size, inode unchanged) ->
  skip; size grown -> read from the stored offset to the last complete
  newline; inode changed or size shrank -> full re-scan (native_id dedup
  makes it idempotent; changed lines supersede). The cursor advances only
  on a clean run: the state file is saved after each file's scan
  completes, so a crash mid-tick leaves that file's cursor untouched.
- dedup: ``(cc_session_id, native_id)`` probed before yield — re-yields
  are no-ops (at-least-once drains are harmless; the sessions-importer
  B3 pattern). Same key + different content_hash -> mint a new fact and
  supersede (mark_superseded + a ``supersedes`` SystemRelation, done in
  the create_relations hook once the runtime committed the new fact —
  the telegram correction of whatsapp's relation omission).
- per-file yield order: facts -> gated ConversationLog upsert -> raw
  File fact -> the ``originated_from`` edge (written in the hook after
  the File fact commits; both endpoints exist by then). The upsert gate
  fires when the scan minted >= 1 new fact (no entity churn on
  dedup-only ticks) OR when the entity is absent while this scan
  deduped already-committed facts — crash recovery: a tick that died
  between its fact commits and the upsert yield left the facts in Soil
  with no entity and no cursor advance; the rescan heals the entity.
- tool pairing: assistant ``tool_use`` blocks pair with the following
  user line's ``tool_result`` by id. A tool_use still unpaired at window
  end may be a boundary artifact (its result not yet appended): when the
  file grew this tick the cursor REWINDS to the first unpaired line so
  the pair resolves next tick instead of minting a null-result ToolCall
  and superseding it a tick later. A file that stopped growing has its
  unpaired tool_uses minted with ``result=null`` (the crash-mid-turn
  shape — §4 unpaired handling).
- retirement: a tracked file absent from disk accrues ``absent_ticks``;
  at ``retire_grace_ticks`` consecutive absent ticks the drain yields a
  ``retire_entity`` op for its ConversationLog (facts + the raw File
  persist — facts are immutable). Reappearance before the grace resets
  the counter; after retirement the session is never resurrected (§6).

All provider-side WRITE lanes (supersedes marks, supersedes relations,
originated_from edges) run inside ``create_relations`` on the provider's
OWN soil connection — the sync loop's connection only ever reads (the
b99de98 deadlock rule: an INSERT on the shared connection would hold the
write lock across later yields).
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from system.soil import get_soil
from system.soil.fact import Fact, generate_soil_uuid
from system.soil.relation import SystemRelation
from utils.attachments import AttachmentStore

from . import reader
from .mapping import (
    PROVIDER,
    SUPERSEDES_KEY,
    content_hash,
    conversationlog_key,
    conversationlog_upsert,
    fact_metadata,
    file_data,
    file_metadata,
    fill_tool_result,
    message_data,
    now_iso,
    retire_op,
    synthetic_native_id,
    toolcall_data,
)
from .state import SyncStateStore

logger = logging.getLogger(__name__)

# A rewind never walks back more than this many bytes of tail (guard
# against pathological files whose entire body sits behind an unpaired
# tool_use — those mint unpaired instead of re-parsing whole files
# forever).
REWIND_MAX_BYTES = 262144

# Relation-timestamp convention shared with the sessions/gmail importers:
# SystemRelation.created_at counts days since this epoch.
_RELATION_EPOCH = datetime(2020, 1, 1, tzinfo=timezone.utc)


def _days_since_epoch() -> int:
    return (datetime.now(timezone.utc) - _RELATION_EPOCH).days


def _new_counters() -> dict:
    return {
        "files_scanned": 0,
        "files_unchanged": 0,
        "files_resumed": 0,
        "files_rescanned": 0,
        "files_retired_skipped": 0,
        "files_archived": 0,
        "archive_current": 0,
        "archive_deduped_foreign": 0,
        "lines_parsed": 0,
        "parse_errors": 0,
        "lines_unknown": 0,
        "unknown_types": {},
        "unminted_lines": 0,
        "unminted_types": {},
        "messages_minted": 0,
        "toolcalls_minted": 0,
        "facts_deduped": 0,
        "facts_superseded": 0,
        "pairing_failures": 0,
        "pairing_rewinds": 0,
        "caps_applied": 0,
        "entities_upserted": 0,
        "entities_retired": 0,
        "edges_written": 0,
        "edges_unresolved": 0,
        "supersedes_marked": 0,
    }


class ClaudeImporter:
    """Provider contract: ``cls(config)`` + ``sync(since)`` yielding fact
    dicts / Soil Facts / entity ops (the provider_runtime yield protocol).

    ENTITY_UPSERTS: ConversationLog entities (one per session file,
    sidechains as children) — RFC-014.
    ENTITY_RETIRES: upstream deletion (cleanupPeriodDays age-purge)
    retires the ConversationLog — the retirement is a belief that ended;
    its facts already landed and persist.

    Config keys (registry config):
    - projects_root:         ~/.claude/projects
    - store_root:            ~/.local/share/memogarden/attachments
    - state_path:            ~/.local/share/memogarden/claude-sync-state.json
    - tool_output_cap_bytes: 4096 (the FTS bloat guard, §10)
    - retire_grace_ticks:    2
    """

    ENTITY_UPSERTS = True
    ENTITY_RETIRES = True

    def __init__(self, config: dict):
        config = config or {}
        self.projects_root = Path(
            config.get("projects_root") or "~/.claude/projects"
        ).expanduser()
        self.store_root = Path(
            config.get("store_root")
            or "~/.local/share/memogarden/attachments"
        ).expanduser()
        self.state_path = Path(
            config.get("state_path")
            or "~/.local/share/memogarden/claude-sync-state.json"
        ).expanduser()
        self.tool_output_cap_bytes = int(config.get("tool_output_cap_bytes", 4096))
        self.retire_grace_ticks = int(config.get("retire_grace_ticks", 2))
        self._soil_factory = get_soil  # tests swap this seam
        # per-sync state (reset in sync)
        self._probe_cache: dict[str, dict] = {}
        self._inrun: dict[tuple, tuple] = {}
        self._counters: dict = {}
        self.last_summary: dict = {}

    # ------------------------------------------------------------------ sync

    def sync(self, since=None):
        """Yield facts / entity ops for every transcript under
        projects_root. ``since`` is ignored: the per-file cursor state is
        the cursor (local append-only files, not a queryable stream)."""
        self._probe_cache = {}
        self._inrun = {}
        counters = self._counters = _new_counters()
        state_store = SyncStateStore(self.state_path)
        state = state_store.load()
        store = AttachmentStore(self.store_root)
        scanned_at = now_iso()
        soil = self._soil_factory()

        with soil:  # read-only on this connection — writes ride the hook
            present: set[str] = set()
            for ref in reader.discover(self.projects_root):
                path_str = str(ref.path)
                key = ref.natural_key()
                if state_store.is_retired(state, key):
                    counters["files_retired_skipped"] += 1
                    continue
                present.add(path_str)
                entry = state["files"].get(path_str)
                if entry is not None and entry["absent_ticks"]:
                    entry["absent_ticks"] = 0  # reappearance resets (§6)
                if not ref.path.is_file():
                    # raced away between discovery and stat — it counts as
                    # present this tick (no absence increment); next tick
                    # decides absent vs retired as usual.
                    logger.debug("claude-importer: %s vanished mid-tick", path_str)
                    continue
                st = ref.path.stat()
                if (entry is not None and entry["inode"] == st.st_ino
                        and entry["offset"] == st.st_size):
                    counters["files_unchanged"] += 1
                    state_store.save(state)
                    continue
                full_rescan = (
                    entry is None or entry["inode"] != st.st_ino
                    or entry["size"] > st.st_size
                )
                start_offset = 0 if full_rescan else entry["offset"]
                grew = (
                    entry is None or entry["inode"] != st.st_ino
                    or entry["size"] != st.st_size
                )
                counters["files_rescanned" if full_rescan else "files_resumed"] += 1
                yield from self._scan_file(
                    ref=ref, st=st, start_offset=start_offset, grew=grew,
                    state=state, state_store=state_store, store=store,
                    soil=soil, counters=counters, scanned_at=scanned_at,
                )
                state_store.save(state)  # advance-only-on-clean (per file)

            # Retirement pass: tracked files absent from this tick's walk.
            for path_str, entry in sorted(state["files"].items()):
                if path_str in present:
                    continue
                entry["absent_ticks"] = entry.get("absent_ticks", 0) + 1
                key = reader.natural_key_for_path(path_str, self.projects_root)
                if (entry["absent_ticks"] >= self.retire_grace_ticks
                        and key is not None
                        and not state_store.is_retired(state, key)):
                    yield retire_op(key["session"], key.get("agent"))
                    state_store.mark_retired(state, key, path_str)
                    counters["entities_retired"] += 1
                state_store.save(state)

        state_store.save(state)
        self.last_summary = counters
        self._counters = {}
        logger.info("claude-importer tick: %s",
                    json.dumps(counters, sort_keys=True, default=str))

    # ------------------------------------------------------------- file scan

    def _scan_file(self, *, ref, st, start_offset, grew, state, state_store,
                   store, soil, counters, scanned_at):
        """Scan one transcript file from start_offset; yield its facts, the
        gated ConversationLog upsert, and (when not rewound) the raw File
        fact. Updates the file's cursor entry — forward to ``advanced``
        on a full pass, back to the first unpaired tool_use line on a
        rewind tick."""
        counters["files_scanned"] += 1
        path_str = str(ref.path)
        window, window_end = reader.read_window(ref.path, start_offset)
        if not window:
            state["files"][path_str] = {
                "inode": st.st_ino, "size": st.st_size,
                "offset": window_end, "scanned_at": scanned_at,
                "absent_ticks": 0,
            }
            return

        start_seq = reader.count_newlines_before(ref.path, start_offset)
        lines, parse_errors, skip_counts = reader.parse_window(
            window, start_seq, start_offset)
        counters["lines_parsed"] += len(lines)
        counters["parse_errors"] += parse_errors
        for line_type, n in skip_counts.items():
            if line_type.startswith("__unknown__:"):
                counters["lines_unknown"] += n
                utype = line_type.split(":", 1)[1]
                counters["unknown_types"][utype] = (
                    counters["unknown_types"].get(utype, 0) + n)
            else:
                counters["unminted_lines"] += n
                counters["unminted_types"][line_type] = (
                    counters["unminted_types"].get(line_type, 0) + n)

        slug = None
        pending: dict[str, dict] = {}  # tool_use id -> draft
        minted = 0
        deduped_before = counters["facts_deduped"]  # per-scan baseline

        for line in lines:
            if line.slug:
                slug = line.slug
            for result_block in line.tool_results:
                tool_id = result_block.get("tool_use_id")
                draft = pending.get(tool_id) if tool_id else None
                if draft is None:
                    counters["pairing_failures"] += 1  # orphan tool_result
                    continue
                capped = fill_tool_result(
                    draft["data"], result_block=result_block,
                    timestamp=line.timestamp,
                    cap_bytes=self.tool_output_cap_bytes,
                )
                draft["capped"] = draft["capped"] or capped
                draft["paired"] = True
                if capped:
                    counters["caps_applied"] += 1
            if line.body is not None:
                for fact_dict in self._mint_message(ref, line, soil,
                                                    counters, scanned_at):
                    yield fact_dict
                    minted += 1
            for tool_use in line.tool_uses:
                tool_id = tool_use.get("id") or synthetic_native_id(
                    ref.session_id, line.seq, "tool_use",
                    str(tool_use.get("name")),
                )
                pending[tool_id] = {
                    "data": toolcall_data(
                        native_id=tool_id,
                        name=str(tool_use.get("name") or "unknown"),
                        params=tool_use.get("input"),
                    ),
                    "line": line,
                    "paired": False,
                    "capped": False,
                }

        # Paired ToolCalls mint regardless; unpaired ones decide the rewind.
        unpaired = [d for d in pending.values() if not d["paired"]]
        rewind_target = None
        if unpaired and grew:
            first_unpaired = min(d["line"].offset for d in unpaired)
            if window_end - first_unpaired <= REWIND_MAX_BYTES:
                rewind_target = first_unpaired

        for draft in pending.values():
            if not draft["paired"]:
                continue
            for yielded in self._mint_toolcall(ref, draft, soil, counters,
                                               scanned_at):
                yield yielded
                minted += 1
        if rewind_target is None:
            for draft in pending.values():
                if draft["paired"]:
                    continue
                for yielded in self._mint_toolcall(ref, draft, soil, counters,
                                                   scanned_at):
                    yield yielded
                    minted += 1

        # Gated ConversationLog upsert — two triggers, both cheap:
        # (1) the scan minted >= 1 new fact (the §4 no-churn gate);
        # (2) CRASH RECOVERY: the entity is absent while this scan
        #     DEDUPED facts — run 1 committed the file's facts but died
        #     before its upsert yield (the cursor never advanced), so
        #     this rescan dedups everything (minted lands 0) and without
        #     trigger (2) the entity would stay missing forever, its
        #     raw-File origin edge permanently unresolved. An absent
        #     entity with NO deduped facts (unminted-only files) still
        #     gets none — the §4 gate stays exact.
        # The probe runs per SCANNED file only (unchanged-skipped files
        # never reach it), so quiet ticks stay cheap.
        scan_deduped = counters["facts_deduped"] - deduped_before
        entity_uuid = self._find_entity_uuid(
            "ConversationLog", conversationlog_key(ref.session_id, ref.agent))
        if minted or (entity_uuid is None and scan_deduped):
            yield from self._upsert_log(ref, lines, start_offset, slug,
                                        counters)

        # Raw archival (as-is ruling, §1): byte-exact copy, idempotent per
        # sha256; skipped on rewind ticks (the next scan archives the
        # settled bytes — no per-tick File churn on growing sessions).
        if rewind_target is None:
            yield from self._archive(ref, soil, store, counters, scanned_at)
            advanced = window_end
        else:
            counters["pairing_rewinds"] += 1
            advanced = rewind_target

        state["files"][path_str] = {
            "inode": st.st_ino,
            "size": st.st_size,
            "offset": advanced,
            "scanned_at": scanned_at,
            "absent_ticks": 0,
        }

    # ------------------------------------------------------------- fact mint

    def _mint_message(self, ref, line, soil, counters, scanned_at):
        """Yield 0..1 Message fact dicts for a minted line (user text,
        assistant text blocks, system lines)."""
        session_id = line.session_id or ref.session_id
        native_id = line.line_uuid or synthetic_native_id(
            session_id, line.seq, line.type, line.body)
        data = message_data(
            native_id=native_id,
            sender=line.sender,
            channel=session_id,
            body=line.body,
            message_type=line.message_type,
        )
        existing = self._existing_fact(soil, session_id, native_id)
        supersedes = None
        if existing is not None:
            if existing[1] == content_hash(data):
                counters["facts_deduped"] += 1
                return
            supersedes = existing[0]
            counters["facts_superseded"] += 1
        meta = fact_metadata(
            session_id=session_id, project=ref.project, seq=line.seq,
            data=data, scanned_at=scanned_at, git_branch=line.git_branch,
            version=line.version, sidechain=ref.is_sidechain,
            kind=line.kind, thinking=line.thinking, supersedes=supersedes,
        )
        counters["messages_minted"] += 1
        yield {
            "type": "Message",
            "canonical_at": line.timestamp or scanned_at,
            "data": data,
            "metadata": meta,
        }

    def _mint_toolcall(self, ref, draft, soil, counters, scanned_at):
        """Yield 0..1 ToolCall facts for a paired/unpaired tool_use draft.

        Yielded as Soil Fact instances: dict yields hardcode
        fidelity="full" in the runtime (_to_fact), and a capped ToolCall
        must land as fidelity="summary" (README §4)."""
        line = draft["line"]
        session_id = line.session_id or ref.session_id
        data = draft["data"]
        existing = self._existing_fact(soil, session_id, data["native_id"])
        supersedes = None
        if existing is not None:
            if existing[1] == content_hash(data):
                counters["facts_deduped"] += 1
                return
            supersedes = existing[0]
            counters["facts_superseded"] += 1
        meta = fact_metadata(
            session_id=session_id, project=ref.project, seq=line.seq,
            data=data, scanned_at=scanned_at, git_branch=line.git_branch,
            version=line.version, sidechain=ref.is_sidechain,
            supersedes=supersedes,
        )
        counters["toolcalls_minted"] += 1
        yield Fact(
            uuid=generate_soil_uuid(),
            _type="ToolCall",
            realized_at=now_iso(),
            canonical_at=line.timestamp or scanned_at,
            data=data,
            metadata=meta,
            integrity_hash=None,  # computed by create_fact
            fidelity="summary" if draft["capped"] else "full",
        )

    # ------------------------------------------------- entity + archival

    def _upsert_log(self, ref, lines, start_offset, slug, counters):
        """The gated ConversationLog upsert. Sidechain children carry
        data.parent_uuid = the parent ConversationLog's core uuid (null
        when the parent is gone — the orphaned-sidechain rule, §4)."""
        created_at = None
        if lines:
            created_at = lines[0].timestamp
            if start_offset > 0:
                created_at = (reader.first_line_timestamp(ref.path)
                              or created_at)
        updated_at = lines[-1].timestamp if lines else None
        parent_uuid = None
        if ref.is_sidechain:
            # Orphaned sidechain (parent transcript purged): the branch
            # point is unknowable — parent_uuid stays null (§4).
            parent_uuid = self._find_entity_uuid(
                "ConversationLog", conversationlog_key(ref.session_id, None))
        yield conversationlog_upsert(
            session_id=ref.session_id, agent=ref.agent, project=ref.project,
            parent_uuid=parent_uuid, created_at=created_at,
            updated_at=updated_at, title=slug,
        )
        counters["entities_upserted"] += 1

    def _archive(self, ref, soil, store, counters, scanned_at):
        """Byte-exact raw transcript copy -> File fact (idempotent per
        sha256; a changed sha mints a new fact superseding the previous —
        the supersedes work happens in the hook post-commit)."""
        data_bytes = ref.path.read_bytes()
        digest = hashlib.sha256(data_bytes).hexdigest()
        existing = self._existing_file(soil, ref)
        supersedes = None
        if existing is not None:
            if existing[1] == digest:
                counters["archive_current"] += 1
                return
            supersedes = existing[0]
        rel_path, store_digest = store.write(data_bytes, ref.filename)
        yield {
            "type": "File",
            "canonical_at": scanned_at,
            "data": file_data(
                filename=ref.filename, size=len(data_bytes),
                sha256=store_digest, content_path=rel_path,
            ),
            "metadata": file_metadata(
                session_id=ref.session_id, project=ref.project,
                scanned_at=scanned_at, storage_root=str(self.store_root),
                sidechain=ref.is_sidechain, agent=ref.agent,
                supersedes=supersedes,
            ),
        }
        counters["files_archived"] += 1

    # ------------------------------------------------------------ dedup probes

    @staticmethod
    def _probe_session(soil, session_id: str) -> dict:
        """Live (native_id -> (uuid, content_hash)) index for one session's
        Message/ToolCall facts. Typed + provider/session-filtered so the
        scan rides the item type index instead of reading every row."""
        rows = soil._get_connection().execute(
            """SELECT uuid,
                      json_extract(data, '$.native_id') AS nid,
                      json_extract(metadata, '$.content_hash') AS ch
               FROM item
               WHERE _type IN ('Message', 'ToolCall')
                 AND superseded_by IS NULL
                 AND json_extract(metadata, '$.provider') = ?
                 AND json_extract(metadata, '$.cc_session_id') = ?""",
            (PROVIDER, session_id),
        ).fetchall()
        index: dict[str, tuple] = {}
        for row in rows:
            if row["nid"] and row["nid"] not in index:
                index[row["nid"]] = (row["uuid"], row["ch"])
        return index

    def _existing_fact(self, soil, session_id: str, native_id: str):
        """The (uuid, content_hash) of the live fact for (cc_session_id,
        native_id), or None. In-run yields resolve first (the per-session
        probe cache predates this run's mints)."""
        inrun = self._inrun.get((session_id, native_id))
        if inrun is not None:
            return inrun
        index = self._probe_cache.get(session_id)
        if index is None:
            index = self._probe_session(soil, session_id)
            self._probe_cache[session_id] = index
        return index.get(native_id)

    @staticmethod
    def _existing_file(soil, ref) -> tuple | None:
        """The live raw-archive File fact for this transcript — identity is
        (cc_session_id, filename); a different sha256 means the file was
        rewritten and the new copy supersedes the old (§5)."""
        row = soil._get_connection().execute(
            """SELECT uuid, json_extract(data, '$.sha256') AS sha
               FROM item
               WHERE _type = 'File'
                 AND superseded_by IS NULL
                 AND json_extract(metadata, '$.provider') = ?
                 AND json_extract(metadata, '$.cc_session_id') = ?
                 AND json_extract(data, '$.filename') = ?
               LIMIT 1""",
            (PROVIDER, ref.session_id, ref.filename),
        ).fetchone()
        return (row["uuid"], row["sha"]) if row else None

    # ------------------------------------------------------------ hook lanes

    def create_relations(self, fact):
        """Runtime post-commit hook (called for every committed fact).
        Side-effect lane only — returns [] always; every relation this
        provider needs is written HERE on the provider's own soil
        connection, never on the sync loop's read connection."""
        try:
            ftype = getattr(fact, "_type", None)
            data = getattr(fact, "data", None) or {}
            meta = getattr(fact, "metadata", None) or {}
            if meta.get("provider") != PROVIDER:
                return []
            supersedes = meta.get(SUPERSEDES_KEY)
            if ftype in ("Message", "ToolCall"):
                native_id = data.get("native_id")
                session_id = meta.get("cc_session_id")
                if native_id and session_id:
                    self._inrun[(session_id, native_id)] = (
                        fact.uuid, meta.get("content_hash"))
                if supersedes and getattr(fact, "uuid", None):
                    self._apply_supersede(supersedes, fact.uuid)
                return []
            if ftype == "File":
                # a sha-changing rewrite supersedes the previous copy
                if supersedes and getattr(fact, "uuid", None):
                    self._apply_supersede(supersedes, fact.uuid)
                self._apply_origin_edge(fact, meta)
            return []
        except Exception as e:  # noqa: BLE001 — never fail the run post-commit
            logger.warning("claude-importer hook failed: %s", e)
            return []

    def _apply_supersede(self, old_uuid: str, new_uuid: str) -> None:
        """mark_superseded(old, new) + the supersedes relation (new -> old,
        item -> item) — BOTH halves, the telegram correction (§5)."""
        with self._soil_factory() as soil:
            soil.mark_superseded(old_uuid, new_uuid, now_iso())
            conn = soil._get_connection()
            held = conn.execute(
                "SELECT 1 FROM system_relation WHERE kind = 'supersedes' "
                "AND source = ? AND target = ? LIMIT 1",
                (new_uuid, old_uuid),
            ).fetchone()
            if held is None:
                soil.create_relation(SystemRelation(
                    uuid=generate_soil_uuid(),
                    kind="supersedes",
                    source=new_uuid,
                    source_type="item",
                    target=old_uuid,
                    target_type="item",
                    created_at=_days_since_epoch(),
                    evidence=None,
                    metadata=None,
                ))
        if self._counters:
            self._counters["supersedes_marked"] += 1
        logger.info("claude-importer: %s superseded by %s", old_uuid, new_uuid)

    def _apply_origin_edge(self, fact, meta: dict) -> None:
        """The originated_from edge: File -> its ConversationLog (item ->
        entity), the §4 first-pairing lane."""
        session_id = meta.get("cc_session_id")
        if not session_id or not getattr(fact, "uuid", None):
            return
        counters = self._counters
        with self._soil_factory() as soil:
            # The runtime's within-scope sha dedup can hand a yield back a
            # FOREIGN session's File uuid — never edge from that.
            row = soil._get_connection().execute(
                "SELECT json_extract(metadata, '$.cc_session_id') AS sid "
                "FROM item WHERE uuid = ?",
                (fact.uuid,),
            ).fetchone()
            if row is None or row["sid"] != session_id:
                if counters:
                    counters["archive_deduped_foreign"] += 1
                return
            key = conversationlog_key(session_id, meta.get("cc_agent"))
            entity_uuid = self._find_entity_uuid("ConversationLog", key)
            if entity_uuid is None:
                if counters:
                    counters["edges_unresolved"] += 1
                logger.warning(
                    "claude-importer: originated_from edge unresolved for "
                    "session %s (no ConversationLog entity); facts remain "
                    "linked via metadata.cc_session_id", session_id)
                return
            conn = soil._get_connection()
            held = conn.execute(
                "SELECT 1 FROM system_relation WHERE kind = 'originated_from' "
                "AND source = ? AND target = ? LIMIT 1",
                (fact.uuid, entity_uuid),
            ).fetchone()
            if held is None:
                soil.create_relation(SystemRelation(
                    uuid=generate_soil_uuid(),
                    kind="originated_from",
                    source=fact.uuid,
                    source_type="item",
                    target=entity_uuid,
                    target_type="entity",
                    created_at=_days_since_epoch(),
                    evidence=None,
                    metadata=None,
                ))
            if counters:
                counters["edges_written"] += 1

    def _find_entity_uuid(self, entity_type: str, key: dict) -> str | None:
        """Natural-key entity lookup — own Core connection (the runtime's
        is internal, RFC-014 §3.2). Tests stub this seam."""
        from system.core import get_core

        with get_core() as core:
            stored = core.entity.find_by_data(entity_type, key)
        return stored["uuid"] if stored else None
