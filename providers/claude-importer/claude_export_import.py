"""claude.ai account-data export -> MemoGarden Soil/Core importer.

One-shot importer for the claude.ai account data export zip
(conversations.json). **Chats only** per operator ruling 2026-12-27: the
claude_code_cloud sibling zip (account settings, no chats) is intentionally
skipped — the claude-importer provider (``claude_importer/importer.py``)
owns the CLI-transcript lane, and that zip carries no conversation bodies.

Format notes — verified against the real export (conversations-000.zip,
513 conversations / 6979 messages, 2026-12-27):

- conversations.json is a list of ``{uuid, name, summary, created_at,
  updated_at, account, chat_messages}``; ``summary`` is a plain string
  (495) or null (18).
- chat_messages is ordered oldest-first: ``{uuid, text, sender
  ("human"|"assistant"), created_at, updated_at, parent_message_uuid,
  content[], attachments, files}``.
- **tool_result blocks live in the SAME assistant message as their
  tool_use blocks** (5705/5705 — unlike the CLI JSONL, where they ride
  the following user line). Pairing: exact ``tool_use_id`` join first;
  549 of the tool pairs carry NULL ids and pair positionally (most
  recent unpaired NULL-id use in the same message — the protocol
  interleaves use/result). Orphan tool_result -> pairing_failures
  counter; unpaired tool_use -> ToolCall with result=null (0 orphans /
  11 unpaired in the real export).
- **The message ``text`` field is NOT the flattened text blocks** for
  assistant turns: it is the chat-UI display string and mixes
  thinking-derived text (2671/3488 assistant messages differ from the
  joined text blocks; all 3491 human messages match). The Message body
  is therefore the joined ``text``-type content blocks for BOTH senders
  (the CLI lane's convention); the ``text`` field is ignored.
- tool_result ``content`` is always a list; tool_use ``input`` always a
  dict; ``is_error`` always bool (220 true).
- attachments = ``{extracted_content, file_name, file_size, file_type}``;
  files = ``{file_name, file_uuid}`` — filenames are recorded into the
  Message's ``metadata.attachments``; content is NOT ingested.
- Skipped block types (counters only): token_budget (674, assistant
  turns), injected_prompt_block (167, human turns), image (23),
  document (4), anything unknown.

Mapping (mirrors the live claude-importer conventions; helpers reused
from ``claude_importer.mapping``):

- one **ConversationLog entity** per conversation: natural key
  ``{"source": "claude", "session": <conv uuid>}`` flat in data
  (``find_by_data`` subset semantics; unambiguous — CLI sidechains use
  source="claude-sidechain", and uuid spaces are disjoint), data per
  the ConversationLog schema (``parent_uuid: null``, ``items: []``,
  ``collapsed: false``, ``summary`` = the export's plain string,
  ``title`` = conv name) + conv created_at/updated_at + the runtime
  no-op convention (``etag``/``source_status``). Upsert via
  ``core.entity.find_by_data`` -> ``create``/``update_data`` (the
  provider_runtime._upsert_entity merge semantics, minus the scope
  ladder — exports mint unscoped in v1).
- **Message facts** (one per chat_message whose turn is narrative:
  every human message; assistant messages with a non-empty text-block
  body), written directly via soil as explicit Fact instances.
- **ToolCall facts** (one per tool_use block; paired result filled by
  the join above; output CAPPED head+tail 4096+4096 with the mapping
  CAP_MARKER; fidelity "summary" when capped, "full" otherwise — set
  explicitly, dict-shaped yields would hardcode "full").
- metadata envelope mirrors ``fact_metadata`` but ``source`` is
  ``claude_export`` (NOT the CLI lane's ``claude_code``) and every
  minted fact carries ``export_zip_sha256`` provenance. ``thinking``
  rides Message metadata only (outside the FTS index); NO per-message
  relations are written — conversation linkage rides
  ``metadata.cc_session_id`` + ``cc_seq`` ordering, exactly like the
  CLI lane (``items`` stays empty; no fact-to-fact edges exist in the
  ratified mapping to begin with).
- Idempotency: ``(cc_session_id, native_id)`` is probed per
  conversation before minting (the ``_probe_session`` SQL pattern,
  provider+source+session-filtered) — re-running the script is a
  no-op. Same key + changed content -> mint + supersede (BOTH halves:
  ``mark_superseded`` + the ``supersedes`` SystemRelation). The
  ConversationLog upsert is idempotent via find_by_data + etag no-op.
- The claude_code overlap note: export conversation uuids and CLI
  session ids are disjoint uuid spaces (server vs local generation);
  even so, the probe filters ``metadata.source = 'claude_export'``,
  keeping the two lanes orthogonally dedupable in the pathological
  case.

Databases resolve via RFC-004 (``MEMOGARDEN_SOIL_DB`` /
``MEMOGARDEN_CORE_DB`` / ``MEMOGARDEN_DATA_DIR``). The startup guard
requires BOTH files to exist AND be initialized — soil must carry its
``item`` table, core its ``entity`` table. Existence alone is not
enough: RFC-004's terminal fallback is cwd-relative ``./soil.db`` /
``./core.db``, and a launch from a directory holding stale empty db
files (this repo root has had them since 2026-03/04) otherwise crashes
mid-run with "no such table: item" — the 2026-12-27 live-run failure.
The live soil connection opens the guard-resolved path directly
(``Soil(soil_path)`` — one resolution point); core keeps ``get_core()``,
whose resolution (``settings.database_path``, else the same env chain)
is the exact expression the guard evaluates. Dry-run opens BOTH
databases with ``mode=ro`` SQLite connections — it probes but can never
write.

Usage::

    python claude_export_import.py --zip <conversations.zip> [--dry-run]
        [--limit N]

Stdlib + system.soil + system.core + memogarden-utils only (plus the
sibling claude_importer.mapping helpers).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import zipfile
from pathlib import Path

from claude_importer.mapping import (
    PROVIDER,
    SUPERSEDES_KEY,
    cap_output,
    content_hash,
    conversationlog_key,
    message_data,
    normalize_text,
    now_iso,
    synthetic_native_id,
)
from system.core import get_core
from system.host.environment import get_db_path
from system.soil import Soil
from system.soil.fact import Fact, current_day, generate_soil_uuid
from system.soil.relation import SystemRelation

# The export lane's metadata.source — deliberately distinct from the CLI
# lane's "claude_code" (README §4 envelope), so probes and audits can
# tell the two ingestion lanes apart at a glance.
SOURCE_EXPORT = "claude_export"

# The export represents claude.ai assistant turns acting on the
# operator's behalf — caller="agent" (the ToolCall schema's generic
# agent principal), not the CLI lane's "claude-code".
CALLER_EXPORT = "agent"

DEFAULT_TOOL_OUTPUT_CAP_BYTES = 4096

# The probe's source-path literal MUST stay byte-identical to the P5
# expression index (schemas/memogarden/sql/soil.sql
# idx_item_metadata_source: json_extract(metadata, '$."source"') WHERE
# superseded_by IS NULL) — expression indexes engage only on
# byte-identical literals; requoting silently degrades the probe to a
# type-scoped scan (fine on small dbs, slow on prod).
_SOURCE_LITERAL = '$."source"'


def _sha256_file(path: Path) -> str:
    """Streamed sha256 of the zip file — the export_zip_sha256
    provenance stamped on every minted fact."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_conversations(zip_path: Path) -> list[dict]:
    """Read conversations.json out of the export zip (read-only, no
    extraction to disk). Exactly one such member must exist."""
    with zipfile.ZipFile(zip_path) as zf:
        members = [n for n in zf.namelist()
                   if n.endswith("conversations.json")]
        if len(members) != 1:
            raise ValueError(
                f"expected exactly one conversations.json member in "
                f"{zip_path}, found {members!r}")
        with zf.open(members[0]) as fh:
            convs = json.load(fh)
    if not isinstance(convs, list):
        raise ValueError(
            f"conversations.json must be a list, got {type(convs).__name__}")
    return convs


# --------------------------------------------------------------------------
# pure mapping (no I/O) — unit-testable without databases
# --------------------------------------------------------------------------

def _text_block_body(blocks: list[dict]) -> str:
    """The Message body: text-type content blocks joined \\n.

    Deliberately NOT the message ``text`` field — see module docstring
    (the display field mixes thinking text on assistant turns).
    """
    return "\n".join(
        b.get("text", "") for b in blocks if b.get("type") == "text")


def _thinking_text(blocks: list[dict]) -> str | None:
    """Joined thinking-block text (metadata only — outside FTS), or None
    when the turn has none."""
    joined = "\n".join(
        b.get("thinking", "") for b in blocks
        if b.get("type") == "thinking")
    return joined if joined.strip() else None


def _attachment_names(msg: dict) -> list[str]:
    """Filenames from the message's attachments + files lists (deduped,
    order-preserved). Content is never ingested (chats-only ruling)."""
    names: list[str] = []
    for entry in (msg.get("attachments") or []) + (msg.get("files") or []):
        name = entry.get("file_name") if isinstance(entry, dict) else None
        if name:
            names.append(str(name))
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def map_message(msg: dict, seq: int, session_id: str) -> dict | None:
    """Map one chat_message -> Message payload, or None when the turn is
    not narrative (assistant turns without a non-empty text-block body —
    thinking/tool-only turns mint their ToolCalls but no Message).

    Human turns always mint (the operator's voice — every export human
    message carries at least one text block; a rare empty body is still
    the record of the turn).
    """
    sender_raw = msg.get("sender")
    sender = "user" if sender_raw == "human" else "assistant"
    blocks = msg.get("content") or []
    body = _text_block_body(blocks)
    if sender != "user" and not body.strip():
        return None
    native_id = msg.get("uuid") or synthetic_native_id(
        session_id, seq, sender_raw or "message", body)
    data = message_data(
        native_id=native_id, sender=sender, channel=session_id, body=body)
    return {
        "native_id": native_id,
        "canonical_at": msg.get("created_at"),
        "seq": seq,
        "data": data,
        "thinking": _thinking_text(blocks),
        "attachments": _attachment_names(msg),
    }


def _export_toolcall_data(*, native_id: str, name: str, params) -> dict:
    """ToolCall fact ``data`` — the §4 field set with the export lane's
    caller (schema required: tool, operation, params, caller)."""
    return {
        "native_id": native_id,
        "tool": name,
        "operation": name,  # single-tier vocabulary — mirrored (§4)
        "params": params if isinstance(params, dict) else {},
        "caller": CALLER_EXPORT,
        "context": None,  # v1
        "result": None,
    }


def map_toolcalls(msgs: list[dict], session_id: str,
                  cap_bytes: int) -> tuple[list[dict], int, dict]:
    """Map every tool_use block in the conversation -> ToolCall payloads,
    pairing tool_results along the way.

    Pairing (verified format): results live in the same assistant
    message; a non-null tool_use_id joins by exact id (most recent
    unpaired), a null id pairs positionally with the most recent
    unpaired null-id use in the same message (the protocol interleaves
    use/result; parallel-call batches join by id). Unpaired uses at
    conversation end mint result=null (crash-mid-turn shape); an orphan
    result increments the pairing_failures counter.

    Returns (toolcalls, pairing_failures, skip_counts): each toolcall is
    {native_id, canonical_at, seq, data, capped}; skip_counts tallies
    every non-minted block type (token_budget, injected_prompt_block,
    image, document, unknown).
    """
    skip_counts: dict[str, int] = {}
    pairing_failures = 0
    pending: list[dict] = []
    for seq, msg in enumerate(msgs):
        created = msg.get("created_at")
        for block in msg.get("content") or []:
            btype = block.get("type")
            if btype == "tool_use":
                tid = block.get("id")
                native_id = tid or synthetic_native_id(
                    session_id, seq, "tool_use", str(block.get("name")))
                pending.append({
                    "native_id": native_id,
                    "tid": tid,
                    "filled": False,
                    "capped": False,
                    "canonical_at": created,
                    "seq": seq,
                    "data": _export_toolcall_data(
                        native_id=native_id,
                        name=str(block.get("name") or "unknown"),
                        params=block.get("input"),
                    ),
                })
            elif btype == "tool_result":
                tid = block.get("tool_use_id")
                draft = None
                if tid:
                    for cand in reversed(pending):
                        if cand["tid"] == tid and not cand["filled"]:
                            draft = cand
                            break
                else:
                    for cand in reversed(pending):
                        if cand["tid"] is None and not cand["filled"]:
                            draft = cand
                            break
                if draft is None:
                    pairing_failures += 1  # orphan tool_result
                    continue
                output, capped = cap_output(
                    normalize_text(block.get("content")), cap_bytes)
                draft["data"]["result"] = {
                    "status": "error" if block.get("is_error") else "success",
                    "output": output,
                    "timestamp": created,
                }
                draft["capped"] = draft["capped"] or capped
                draft["filled"] = True
            elif btype in ("text", "thinking"):
                pass  # message lane / metadata lane
            else:
                key = btype or "unknown"
                skip_counts[key] = skip_counts.get(key, 0) + 1
    # uses with no result keep data["result"] = None
    return pending, pairing_failures, skip_counts


def map_conversation(conv: dict, cap_bytes: int) -> dict:
    """Map one export conversation: Message payloads + ToolCall payloads
    + counters. Pure — no I/O."""
    session_id = conv.get("uuid")
    msgs = conv.get("chat_messages") or []
    messages: list[dict] = []
    nonnarrative_skipped = 0
    attachments_recorded = 0
    for seq, msg in enumerate(msgs):
        mapped = map_message(msg, seq, session_id)
        if mapped is None:
            nonnarrative_skipped += 1
        else:
            messages.append(mapped)
            attachments_recorded += len(mapped["attachments"])
    toolcalls, pairing_failures, skip_counts = map_toolcalls(
        msgs, session_id, cap_bytes)
    return {
        "session_id": session_id,
        "title": conv.get("name") or session_id,
        "messages": messages,
        "toolcalls": toolcalls,
        "pairing_failures": pairing_failures,
        "nonnarrative_skipped": nonnarrative_skipped,
        "attachments_recorded": attachments_recorded,
        "skip_counts": skip_counts,
    }


def export_conversationlog_data(conv: dict) -> dict:
    """ConversationLog upsert ``data`` — the natural key flat in data,
    schema fields (parent_uuid null, items empty, collapsed false),
    export summary/title, conv timestamps, and the runtime upsert
    convention (etag over data-minus-source_status + source_status) so
    a re-run is a no-op and the stored shape matches what the runtime
    lane produces.

    Note: the export's ``summary`` is a plain string (or null) — stored
    as-is per the mapping ruling; the entity schema's object shape is
    the collapsed-decision shape, which the export lane never mints.
    """
    session_id = conv.get("uuid")
    data: dict = {
        "source": "claude",  # conversationlog_key semantics (main lane)
        "session": session_id,
        "parent_uuid": None,
        "items": [],
        "summary": conv.get("summary"),
        "collapsed": False,
        "title": conv.get("name") or session_id,
        "created_at": conv.get("created_at"),
        "updated_at": conv.get("updated_at"),
        "source_status": "active",
    }
    etag_basis = {k: v for k, v in data.items() if k != "source_status"}
    data["etag"] = hashlib.sha256(json.dumps(
        etag_basis, sort_keys=True, ensure_ascii=False,
        default=str).encode("utf-8")).hexdigest()
    return data


def export_fact_metadata(*, session_id: str, seq: int, data: dict,
                         scanned_at: str, zip_sha: str, kind: str | None,
                         thinking: str | None = None,
                         attachments: list[str] | None = None,
                         supersedes: str | None = None) -> dict:
    """The fact metadata envelope — fact_metadata's shape with the export
    lane's source + zip provenance. Keys carrying no information stay
    absent (the fact_metadata absent-value rule)."""
    meta: dict = {
        "provider": PROVIDER,
        "source": SOURCE_EXPORT,
        "cc_session_id": session_id,
        "cc_seq": seq,
        "content_hash": content_hash(data),
        "scanned_at": scanned_at,
        "export_zip_sha256": zip_sha,
    }
    if kind:
        meta["kind"] = kind
    if thinking:
        meta["thinking"] = thinking
    if attachments:
        meta["attachments"] = attachments
    if supersedes:
        meta[SUPERSEDES_KEY] = supersedes
    return meta


# --------------------------------------------------------------------------
# probes (read-only SQL, shared by dry-run and live)
# --------------------------------------------------------------------------

def _probe_session(conn: sqlite3.Connection, session_id: str) -> dict:
    """Live (native_id -> (uuid, content_hash)) index for one
    conversation's claude_export Message/ToolCall facts — the importer
    _probe_session pattern, plus the source filter that keeps the CLI
    and export lanes orthogonally dedupable."""
    rows = conn.execute(
        f"""SELECT uuid,
                   json_extract(data, '$.native_id') AS nid,
                   json_extract(metadata, '$.content_hash') AS ch
            FROM item
            WHERE _type IN ('Message', 'ToolCall')
              AND superseded_by IS NULL
              AND json_extract(metadata, '{_SOURCE_LITERAL}') = ?
              AND json_extract(metadata, '$.provider') = ?
              AND json_extract(metadata, '$.cc_session_id') = ?""",
        (SOURCE_EXPORT, PROVIDER, session_id),
    ).fetchall()
    index: dict[str, tuple] = {}
    for row in rows:
        if row["nid"] and row["nid"] not in index:
            index[row["nid"]] = (row["uuid"], row["ch"])
    return index


def _probe_entity(conn: sqlite3.Connection, session_id: str) -> bool:
    """True when a live ConversationLog exists for the natural key.

    Mirrors core.entity.find_by_data's subset semantics for the exact
    2-field key; only the dry-run path uses this raw-SQL form (its ro
    connection hosts no Core write paths). The live path calls
    core.entity.find_by_data itself.
    """
    row = conn.execute(
        """SELECT uuid FROM entity
           WHERE type = 'ConversationLog'
             AND superseded_by IS NULL
             AND json_extract(data, '$.source') = ?
             AND json_extract(data, '$.session') = ?""",
        ("claude", session_id),
    ).fetchall()
    if len(row) > 1:
        raise ValueError(
            f"ambiguous natural key: {len(row)} ConversationLog entities "
            f"match source=claude session={session_id!r}")
    return bool(row)


# --------------------------------------------------------------------------
# the importer
# --------------------------------------------------------------------------

class ExportImporter:
    """Parses the export zip, maps conversations, and writes Soil facts +
    Core ConversationLog entities on its OWN connections (commits batched
    per conversation). Dry-run swaps the write lanes for mode=ro probes.

    ``out`` receives the per-conversation lines + the TOTAL line.
    """

    def __init__(self, *, zip_path, dry_run=False, limit=None,
                 cap_bytes=DEFAULT_TOOL_OUTPUT_CAP_BYTES, out=None):
        self.zip_path = Path(zip_path)
        self.dry_run = dry_run
        self.limit = limit
        self.cap_bytes = cap_bytes
        self.out = out if out is not None else sys.stdout
        self.counters: dict = {}

    # ------------------------------------------------------------------ run

    def run(self) -> dict:
        if not self.zip_path.is_file():
            raise SystemExit(f"export zip not found: {self.zip_path}")
        soil_path, core_path = _resolve_db_paths()
        zip_sha = _sha256_file(self.zip_path)
        convs = load_conversations(self.zip_path)
        counters = self.counters = {
            "conversations_in_zip": len(convs),
            "conversations_scanned": 0,
            "messages_minted": 0,
            "messages_deduped": 0,
            "messages_superseded": 0,
            "toolcalls_minted": 0,
            "toolcalls_deduped": 0,
            "toolcalls_superseded": 0,
            "supersedes_marked": 0,
            "caps_applied": 0,
            "pairing_failures": 0,
            "nonnarrative_skipped": 0,
            "attachments_recorded": 0,
            "skipped_blocks": {},
            "entities_created": 0,
            "entities_updated": 0,
            "entities_noop": 0,
        }
        selected = convs if self.limit is None else convs[: self.limit]
        mode = "dry-run" if self.dry_run else "live"
        print(f"claude export import ({mode}): {self.zip_path} "
              f"sha256={zip_sha} conversations={len(selected)}"
              f"{' (limit)' if self.limit is not None else ''}",
              file=self.out)

        if self.dry_run:
            with _read_only(soil_path) as soil_conn, \
                    _read_only(core_path) as core_conn:
                for conv in selected:
                    self._process_dry(conv, zip_sha, soil_conn, core_conn)
        else:
            # The script's OWN soil/core connections (the provider
            # runtime's are internal; a one-shot script must not ride
            # the api process's). Core commits before Soil per
            # conversation (RFC-008 orphan-delta ordering).
            soil = Soil(soil_path)  # the guard-resolved path, pinned
            with soil, get_core() as core:
                soil_conn = soil._get_connection()
                for conv in selected:
                    self._process_live(conv, zip_sha, soil, core, soil_conn)
        _print_totals(counters, self.dry_run, out=self.out)
        return counters

    # --------------------------------------------------------- per-conversation

    def _process_dry(self, conv, zip_sha, soil_conn, core_conn) -> None:
        """Full parse + mapping + read-only probes; ZERO writes."""
        session_id = conv.get("uuid")
        mapped = map_conversation(conv, self.cap_bytes)
        probe = _probe_session(soil_conn, session_id)
        entity_exists = _probe_entity(core_conn, session_id)
        counts = self._count_mapped(mapped, probe)
        counters = self.counters
        counters["conversations_scanned"] += 1
        counters["entities_created" if not entity_exists else
                 "entities_noop"] += 1
        # the would-mint totals (live accumulates these in _mint instead)
        counters["messages_minted"] += counts["minted_msg"]
        counters["messages_deduped"] += counts["dedup_msg"]
        counters["messages_superseded"] += counts["sup_msg"]
        counters["toolcalls_minted"] += counts["minted_tool"]
        counters["toolcalls_deduped"] += counts["dedup_tool"]
        counters["toolcalls_superseded"] += counts["sup_tool"]
        self._accumulate_parse(mapped)
        print(f"[{session_id[:8] if session_id else '??'}] "
              f"{mapped['title'][:60]!r} would mint "
              f"msg={counts['minted_msg']} tool={counts['minted_tool']} "
              f"dedup msg={counts['dedup_msg']} "
              f"tool={counts['dedup_tool']} "
              f"superseded msg={counts['sup_msg']} "
              f"tool={counts['sup_tool']} caps={counts['caps']} "
              f"orphans={counts['orphans']} "
              f"entity={'exists' if entity_exists else 'new'} "
              f"skipped_blocks={mapped['skip_counts'] or '{}'}",
              file=self.out)

    def _process_live(self, conv, zip_sha, soil, core, soil_conn) -> None:
        session_id = conv.get("uuid")
        mapped = map_conversation(conv, self.cap_bytes)
        probe = _probe_session(soil_conn, session_id)
        scanned_at = now_iso()
        counts = self._count_mapped(mapped, probe)
        counters = self.counters
        counters["conversations_scanned"] += 1

        for msg in mapped["messages"]:
            self._mint(
                soil, ftype="Message", session_id=session_id,
                mapped_fact=msg, probe=probe, fidelity="full",
                zip_sha=zip_sha, scanned_at=scanned_at, counters=counters,
                minted_key="messages_minted", deduped_key="messages_deduped",
                superseded_key="messages_superseded")
        for tool in mapped["toolcalls"]:
            self._mint(
                soil, ftype="ToolCall", session_id=session_id,
                mapped_fact=tool, probe=probe,
                fidelity="summary" if tool["capped"] else "full",
                zip_sha=zip_sha, scanned_at=scanned_at, counters=counters,
                minted_key="toolcalls_minted", deduped_key="toolcalls_deduped",
                superseded_key="toolcalls_superseded")

        self._accumulate_parse(mapped)
        status = self._upsert_entity(core, conv)
        counters[f"entities_{status}"] += 1
        core._get_conn().commit()  # Core-first, then Soil (RFC-008 order)
        soil.commit()
        print(f"[{session_id[:8] if session_id else '??'}] "
              f"{mapped['title'][:60]!r} minted "
              f"msg={counts['minted_msg']} tool={counts['minted_tool']} "
              f"dedup msg={counts['dedup_msg']} "
              f"tool={counts['dedup_tool']} caps={counts['caps']} "
              f"orphans={counts['orphans']} entity={status} "
              f"skipped_blocks={mapped['skip_counts'] or '{}'}",
              file=self.out)

    def _count_mapped(self, mapped, probe) -> dict:
        """Dry-run mirror of the live mint decisions (dedup/supersede per
        the probed content hashes); also applied live so the printed
        per-conversation counts are identical in both modes (live mints
        consume the same decisions afterwards)."""
        caps = sum(1 for t in mapped["toolcalls"] if t["capped"])
        minted_msg = dedup_msg = sup_msg = 0
        for msg in mapped["messages"]:
            existing = probe.get(msg["native_id"])
            ch = content_hash(msg["data"])
            if existing is None:
                minted_msg += 1
            elif existing[1] == ch:
                dedup_msg += 1
            else:
                sup_msg += 1
        minted_tool = dedup_tool = sup_tool = 0
        for tool in mapped["toolcalls"]:
            existing = probe.get(tool["native_id"])
            ch = content_hash(tool["data"])
            if existing is None:
                minted_tool += 1
            elif existing[1] == ch:
                dedup_tool += 1
            else:
                sup_tool += 1
        return {
            "minted_msg": minted_msg, "dedup_msg": dedup_msg,
            "sup_msg": sup_msg, "minted_tool": minted_tool,
            "dedup_tool": dedup_tool, "sup_tool": sup_tool,
            "caps": caps, "orphans": mapped["pairing_failures"],
        }

    def _accumulate_parse(self, mapped: dict) -> None:
        """Parse-derived counters (identical in both modes — nothing here
        depends on writes)."""
        counters = self.counters
        counters["caps_applied"] += sum(
            1 for t in mapped["toolcalls"] if t["capped"])
        counters["pairing_failures"] += mapped["pairing_failures"]
        counters["nonnarrative_skipped"] += mapped["nonnarrative_skipped"]
        counters["attachments_recorded"] += mapped["attachments_recorded"]
        for btype, n in mapped["skip_counts"].items():
            counters["skipped_blocks"][btype] = (
                counters["skipped_blocks"].get(btype, 0) + n)

    # ------------------------------------------------------------- write lane

    def _mint(self, soil, *, ftype, session_id, mapped_fact, probe, fidelity,
              zip_sha, scanned_at, counters, minted_key, deduped_key,
              superseded_key) -> None:
        """Create one fact on the script's own soil connection (explicit
        fidelity — dict-shaped yields would hardcode "full"), with the
        dedup / supersede-both-halves semantics of the CLI lane."""
        data = mapped_fact["data"]
        existing = probe.get(mapped_fact["native_id"])
        supersedes = None
        if existing is not None:
            if existing[1] == content_hash(data):
                counters[deduped_key] += 1
                return
            supersedes = existing[0]
            counters[superseded_key] += 1
        meta = export_fact_metadata(
            session_id=session_id, seq=mapped_fact["seq"], data=data,
            scanned_at=scanned_at, zip_sha=zip_sha,
            kind="text" if ftype == "Message" else None,
            thinking=mapped_fact.get("thinking"),
            attachments=mapped_fact.get("attachments"),
            supersedes=supersedes,
        )
        fact = Fact(
            uuid=generate_soil_uuid(),
            _type=ftype,
            realized_at=now_iso(),
            canonical_at=mapped_fact["canonical_at"] or scanned_at,
            data=data,
            metadata=meta,
            integrity_hash=None,  # computed by create_fact
            fidelity=fidelity,
        )
        soil.create_fact(fact)
        counters[minted_key] += 1
        probe[mapped_fact["native_id"]] = (fact.uuid, meta["content_hash"])
        if supersedes:
            _apply_supersede(soil, supersedes, fact.uuid, counters)

    def _upsert_entity(self, core, conv) -> str:
        """ConversationLog upsert via find_by_data -> create/update_data,
        the provider_runtime._upsert_entity semantics (etag+source_status
        no-op, incoming-over-stored merge) minus the scope ladder —
        exports mint unscoped in v1."""
        key = conversationlog_key(conv.get("uuid"), None)
        data = export_conversationlog_data(conv)
        stored = core.entity.find_by_data("ConversationLog", key)
        if stored is None:
            core.entity.create(entity_type="ConversationLog", data=data)
            return "created"
        stored_data = stored.get("data") or {}
        if (stored_data.get("etag") == data.get("etag")
                and stored_data.get("source_status")
                == data.get("source_status")):
            return "noop"
        merged = dict(stored_data)
        merged.update(data)
        if merged == stored_data:
            return "noop"  # etag churned but content converged
        core.entity.update_data(stored["uuid"], merged)
        return "updated"


def _apply_supersede(soil, old_uuid: str, new_uuid: str,
                     counters: dict) -> None:
    """mark_superseded + the supersedes SystemRelation — BOTH halves, the
    telegram correction (CLI lane §5), on the script's own connection."""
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
            created_at=current_day(),  # days-since-epoch relation convention
            evidence=None,
            metadata=None,
        ))
    counters["supersedes_marked"] += 1


# --------------------------------------------------------------------------
# db resolution + connections
# --------------------------------------------------------------------------

def _resolve_db_paths() -> tuple[Path, Path]:
    """RFC-004 resolution of (soil, core) paths, refusing to run against
    a missing OR not-initialized pair.

    Existence alone is not a valid check: with no MEMOGARDEN_* env set
    the resolution chain terminates at cwd-relative ``./soil.db`` /
    ``./core.db``, and stale schema-less files by those names (this repo
    root grew them in 2026-03/04) pass an ``is_file()`` guard — then the
    first query dies with "no such table: item" (the 2026-12-27 live-run
    failure). So each db must also prove its schema: soil carries
    ``item``, core carries ``entity``. Paths are resolved to absolute so
    the returned pair is exactly what the caller opens.
    """
    from utils.config import default_settings as settings

    soil_path = get_db_path("soil").resolve()
    core_path = (Path(settings.database_path).resolve()
                 if settings.database_path else get_db_path("core").resolve())
    problems = []
    if not _has_table(soil_path, "item"):
        problems.append(
            f"  - {soil_path} (soil: file missing or has no 'item' table "
            f"— not an initialized Soil db)")
    if not _has_table(core_path, "entity"):
        problems.append(
            f"  - {core_path} (core: file missing or has no 'entity' table "
            f"— not an initialized Core db)")
    if problems:
        raise SystemExit(
            "database(s) missing or not initialized at their RFC-004 "
            "resolved paths:\n" + "\n".join(problems)
            + f"\nlaunch cwd: {Path.cwd()} — with no MEMOGARDEN_* env set "
              "the resolution falls back to cwd-relative ./{soil,core}.db, "
              "which can pick up stale empty db files. Set "
              "MEMOGARDEN_SOIL_DB / MEMOGARDEN_CORE_DB (or "
              "MEMOGARDEN_DATA_DIR) to the live MemoGarden pair; refusing "
              "to import into anything else.")
    return soil_path, core_path


def _has_table(db_path: Path, table: str) -> bool:
    """True when ``db_path`` is an existing SQLite file whose schema
    defines ``table`` (read-only metadata peek; WAL dbs read fine)."""
    if not db_path.is_file():
        return False
    conn = sqlite3.connect(
        Path(db_path).absolute().as_uri() + "?mode=ro", uri=True)
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def _read_only(db_path: Path):
    """A mode=ro sqlite connection (context manager) — the dry-run probe
    plane: it structurally cannot write."""
    conn = sqlite3.connect(Path(db_path).absolute().as_uri() + "?mode=ro",
                           uri=True)
    conn.row_factory = sqlite3.Row
    return _ClosingConnection(conn)


class _ClosingConnection:
    """sqlite3 connection wrapper presenting a context manager that always
    closes (sqlite3.Connection already commits-on-success/rollbacks-on-
    failure; a read-only connection has nothing to commit)."""

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def __enter__(self) -> sqlite3.Connection:
        return self._conn

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()


def _print_totals(counters: dict, dry_run: bool, out) -> None:
    prefix = "would " if dry_run else ""
    skipped = counters["skipped_blocks"]
    skipped_str = json.dumps(skipped, sort_keys=True) if skipped else "{}"
    print(
        f"TOTAL {prefix}conversations="
        f"{counters['conversations_scanned']}"
        f"/{counters['conversations_in_zip']} "
        f"{prefix}minted messages={counters['messages_minted']} "
        f"toolcalls={counters['toolcalls_minted']} "
        f"{prefix}deduped messages={counters['messages_deduped']} "
        f"toolcalls={counters['toolcalls_deduped']} "
        f"{prefix}superseded messages={counters['messages_superseded']} "
        f"toolcalls={counters['toolcalls_superseded']} "
        f"supersedes_marked={counters['supersedes_marked']} "
        f"caps={counters['caps_applied']} "
        f"pairing_failures={counters['pairing_failures']} "
        f"nonnarrative_skipped={counters['nonnarrative_skipped']} "
        f"attachments_recorded={counters['attachments_recorded']} "
        f"entities=created:{counters['entities_created']}"
        f"/updated:{counters['entities_updated']}"
        f"/noop:{counters['entities_noop']} "
        f"skipped_blocks={skipped_str}",
        file=out,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Import a claude.ai account-data export zip "
                    "(chats only) into MemoGarden Soil/Core.")
    parser.add_argument("--zip", required=True,
                        help="path to the export zip containing "
                             "conversations.json")
    parser.add_argument("--dry-run", action="store_true",
                        help="parse, map, and probe read-only; zero writes")
    parser.add_argument("--limit", type=int, default=None,
                        help="process only the first N conversations")
    args = parser.parse_args(argv)
    importer = ExportImporter(
        zip_path=args.zip, dry_run=args.dry_run, limit=args.limit)
    importer.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
