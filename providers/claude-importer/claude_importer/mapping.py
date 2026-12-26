"""§4 mapping tables: JSONL constructs -> MemoGarden fact/entity payloads.

Pure functions only — no I/O, no system imports. Exact field names per
``schemas/types/facts/{message,toolcall,file}.schema.json``,
``schemas/types/entities/conversationlog.schema.json``, and the
claude-importer README §4/§5 (the authoritative spec).

Dispositions carried here (README §3): only ``assistant`` / ``user`` /
``system`` lines mint facts; ``attachment`` / ``queue-operation`` /
``file-history-snapshot`` / ``last-prompt`` are parse counters; ``ai-title``
and unknown types skip + count.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

PROVIDER = "claude-importer"
SOURCE = "claude_code"
CALLER = "claude-code"
TRANSCRIPT_MIME = "application/x-ndjson"

# Line types that mint facts (README §3 dispositions).
MINTED_TYPES = ("assistant", "user", "system")
# Line types parsed but never minted — parse counters only.
UNMINTED_TYPES = ("attachment", "queue-operation", "file-history-snapshot",
                  "last-prompt")

# Supersede marker inside fact metadata (whatsapp convention; the telegram
# correction: the supersedes SystemRelation is ALSO written — done by the
# importer's create_relations hook after the runtime commits the fact).
SUPERSEDES_KEY = "supersedes"

# Cap marker (README §4 "ToolCall output cap"): the literal separator
# between the kept head and tail of an oversized tool output.
CAP_MARKER = "\n…[claude-importer: elided {elided} bytes]…\n"


def now_iso() -> str:
    """Tick time, ISO 8601 UTC."""
    return datetime.now(timezone.utc).isoformat()


def content_hash(data: dict) -> str:
    """sha256 over the canonical ``data`` payload (README §5 supersede key)."""
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_text(value) -> str:
    """Normalize a JSONL content value to a plain string.

    str -> itself; list -> text-ish blocks joined with newlines (non-text
    blocks json-encoded); dict/other -> json-encoded / str(); None -> "".
    Used for Message bodies (system lines) and tool_result contents.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for block in value:
            if isinstance(block, dict):
                if block.get("type") in (None, "text") and "text" in block:
                    parts.append(str(block.get("text", "")))
                else:
                    parts.append(json.dumps(block, ensure_ascii=False,
                                            default=str))
            else:
                parts.append(str(block))
        return "\n".join(parts)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def cap_output(text: str, cap_bytes: int) -> tuple[str, bool]:
    """Cap a tool output head+tail (README §4): keep the first ``cap_bytes``
    and last ``cap_bytes`` bytes separated by the literal elision marker.

    Returns ``(output, capped)``. Strings at or under ``2 * cap_bytes``
    pass through uncapped. The byte budget counts UTF-8 bytes; a slice
    boundary landing inside a multibyte char degrades to a replacement
    char (cosmetic only).
    """
    if cap_bytes <= 0:
        return text, False
    encoded = text.encode("utf-8")
    if len(encoded) <= 2 * cap_bytes:
        return text, False
    elided = len(encoded) - 2 * cap_bytes
    head = encoded[:cap_bytes].decode("utf-8", errors="replace")
    tail = encoded[-cap_bytes:].decode("utf-8", errors="replace")
    marker = CAP_MARKER.format(elided=elided)
    return head + marker + tail, True


def synthetic_native_id(session_id: str, seq: int, line_type: str,
                        body: str) -> str:
    """Deterministic fallback native_id for a minted line that carries no
    ``uuid`` envelope key (data.native_id is mandatory from day one, §5).

    Stable across append-only re-scans (inputs are the session id, the
    zero-based line index, the type, and a body prefix); content drift on
    rewritten files surfaces through content_hash supersede as usual.
    """
    basis = f"{session_id}|{seq}|{line_type}|{body[:256]}"
    return "nolid-" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]


def fact_metadata(
    *,
    session_id: str,
    project: str,
    seq: int,
    data: dict,
    scanned_at: str,
    git_branch: str | None = None,
    version: str | None = None,
    sidechain: bool = False,
    agent: str | None = None,
    kind: str | None = None,
    thinking: str | None = None,
    supersedes: str | None = None,
) -> dict:
    """The §4 fact metadata envelope (Message and ToolCall alike).

    Absent source values omit their keys (the ``cc_sidechain`` rule
    generalizes: keys are present only when they carry information).
    ``kind`` and ``thinking`` are Message-only; ``agent`` is File-only
    (the sidechain File -> child-log edge join key); ``supersedes`` is
    set only when this fact replaces an earlier one.
    """
    meta: dict = {
        "provider": PROVIDER,
        "source": SOURCE,
        "cc_session_id": session_id,
        "cc_project": project,
        "cc_seq": seq,
        "content_hash": content_hash(data),
        "scanned_at": scanned_at,
    }
    if git_branch:
        meta["cc_git_branch"] = git_branch
    if version:
        meta["cc_version"] = version
    if sidechain:
        meta["cc_sidechain"] = True
    if agent:
        meta["cc_agent"] = agent
    if kind:
        meta["kind"] = kind
    if thinking:
        meta["thinking"] = thinking
    if supersedes:
        meta[SUPERSEDES_KEY] = supersedes
    return meta


def message_data(
    *,
    native_id: str,
    sender: str,
    channel: str,
    body: str,
    message_type: str = "text",
) -> dict:
    """Message fact ``data`` — exact §4 field set."""
    return {
        "native_id": native_id,
        "sender": sender,
        "recipient": None,
        "channel": channel,
        "message_type": message_type,
        "in_reply_to": None,
        "subject": None,
        "fragments": [],
        "content_type": "text/plain",
        "body": body,
    }


def toolcall_data(*, native_id: str, name: str, params) -> dict:
    """ToolCall fact ``data`` — exact §4 field set, result null until the
    paired ``tool_result`` fills it."""
    return {
        "native_id": native_id,
        "tool": name,
        "operation": name,  # single-tier vocabulary — mirrored (§4)
        "params": params if isinstance(params, dict) else {},
        "caller": CALLER,
        "context": None,  # v1
        "result": None,
    }


def fill_tool_result(
    data: dict,
    *,
    result_block: dict,
    timestamp: str | None,
    cap_bytes: int,
) -> bool:
    """Fill a ToolCall's ``result`` from its paired ``tool_result`` block
    (README §4). Returns True when the output was capped (the fact's
    fidelity drops to 'summary').

    ``result.status`` is "error" when ``is_error`` else "success";
    ``result.output`` is the content normalized to a string, head+tail
    capped; ``result.timestamp`` is the carrying user line's timestamp.
    """
    content = normalize_text(result_block.get("content"))
    output, capped = cap_output(content, cap_bytes)
    status = "error" if result_block.get("is_error") else "success"
    data["result"] = {
        "status": status,
        "output": output,
        "timestamp": timestamp,
    }
    return capped


def file_data(*, filename: str, size: int, sha256: str, content_path: str) -> dict:
    """Raw-transcript File fact ``data`` — exact §4 field set."""
    return {
        "filename": filename,
        "mime_type": TRANSCRIPT_MIME,
        "size": size,
        "sha256": sha256,
        "content_path": content_path,
        "title": filename,
    }


def file_metadata(
    *,
    session_id: str,
    project: str,
    scanned_at: str,
    storage_root: str,
    sidechain: bool = False,
    agent: str | None = None,
    supersedes: str | None = None,
) -> dict:
    """Raw File metadata — the §4 provenance list (provider, source,
    cc_session_id, cc_project, cc_sidechain, storage_root, scanned_at;
    ``cc_agent`` joins the sidechain edge; ``supersedes`` rides a
    sha-changing rewrite)."""
    meta = {
        "provider": PROVIDER,
        "source": SOURCE,
        "cc_session_id": session_id,
        "cc_project": project,
        "storage_root": storage_root,
        "scanned_at": scanned_at,
    }
    if sidechain:
        meta["cc_sidechain"] = True
    if agent:
        meta["cc_agent"] = agent
    if supersedes:
        meta[SUPERSEDES_KEY] = supersedes
    return meta


def conversationlog_source(agent: str | None) -> str:
    """The ENTITY natural-key source for a ConversationLog: "claude" for
    main transcripts, "claude-sidechain" for sidechain children.

    WHY the split: core.entity.find_by_data matches SUBSET semantics
    (json_extract equality per provided field), so a 2-component main key
    {source: 'claude', session: X} would also match every sidechain child
    of that session — any session with >= 2 sidechains made the parent
    lookup (and a later main upsert/retire) raise
    "ambiguous natural key". Disjoint source values make every lookup
    unambiguous: a main key can only ever match mains, a child key only
    its one child. This is the ENTITY key plane ONLY — fact metadata
    stays metadata.source="claude_code" (README §4 envelope, untouched).
    """
    return "claude-sidechain" if agent else "claude"


def conversationlog_key(session_id: str, agent: str | None = None) -> dict:
    """The natural key (README §4, amended: disjoint under subset
    semantics): {"source": "claude", "session"} for main transcripts;
    {"source": "claude-sidechain", "session", "agent"} for sidechain
    children. All ConversationLog key construction MUST flow through
    here — the upsert payload, the parent-uuid probe, retire ops, the
    discovery-side key recovery, and the File-edge join all consume the
    same function so the key spaces cannot drift apart."""
    return {
        "source": conversationlog_source(agent),
        "session": session_id,
        **({"agent": agent} if agent else {}),
    }


def conversationlog_data(
    *,
    session_id: str,
    agent: str | None,
    project: str,
    parent_uuid: str | None,
    created_at: str | None,
    updated_at: str | None,
    title: str | None,
) -> dict:
    """ConversationLog upsert ``data`` (README §4): natural key flat in
    data (runtime find_by_data convention), ``items`` left empty (ordering
    rides metadata.cc_seq + canonical_at), parent_uuid null for roots (or
    the unknowable branch point for orphaned sidechains), created/updated
    = first/last line timestamps, summary null, collapsed false.

    ``etag`` + ``source_status`` feed the runtime's upsert no-op rule
    (provider_runtime._upsert_entity): an unchanged session is a runtime
    noop even if a yield slips through the provider-side gate.
    """
    data: dict = {
        # the key's source value MUST live in the stored data too —
        # find_by_data matches data fields, and a payload/source drift
        # would make every subsequent key lookup miss (duplicate entities)
        "source": conversationlog_source(agent),
        "session": session_id,
        "parent_uuid": parent_uuid,
        "items": [],
        "summary": None,
        "collapsed": False,
        "title": title or session_id,
        "cc_project": project,
        "created_at": created_at,
        "updated_at": updated_at,
        "source_status": "active",
    }
    if agent:
        data["agent"] = agent
    etag_basis = {k: v for k, v in data.items() if k != "source_status"}
    data["etag"] = hashlib.sha256(
        json.dumps(etag_basis, sort_keys=True, ensure_ascii=False,
                   default=str).encode("utf-8")
    ).hexdigest()
    return data


def conversationlog_upsert(
    *,
    session_id: str,
    agent: str | None,
    project: str,
    parent_uuid: str | None,
    created_at: str | None,
    updated_at: str | None,
    title: str | None,
) -> dict:
    """The gated ConversationLog upsert yield (op shape per RFC-014 §3)."""
    data = conversationlog_data(
        session_id=session_id, agent=agent, project=project,
        parent_uuid=parent_uuid, created_at=created_at,
        updated_at=updated_at, title=title,
    )
    return {
        "op": "upsert_entity",
        "type": "ConversationLog",
        "key": conversationlog_key(session_id, agent),
        "data": data,
        "metadata": {
            "provider": PROVIDER,
            "stream": "session_entity",
        },
    }


def retire_op(session_id: str, agent: str | None = None) -> dict:
    """The retirement drain op (README §6): bare key, empty payload — the
    runtime tombstones + supersedes; facts and the raw File persist."""
    return {
        "op": "retire_entity",
        "type": "ConversationLog",
        "key": conversationlog_key(session_id, agent),
    }
