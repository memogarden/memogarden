"""Source discovery + JSONL line grammar (README §3).

Discovery (the §3 exclusion rule): only munged-name project dirs
(leading ``-``) are enumerated; only files matching
``^[0-9a-f-]{36}\\.jsonl$`` DIRECTLY under a project dir are main
transcripts; the sidechain lane is ``<uuid-dir>/subagents/agent-*.jsonl``.
Unmunged dirs are never listed and never walked by name — the uuid rule
structurally excludes stray repo copies.

Line grammar: one JSON object per line; the §3 disposition table drives a
typed per-line parse (``ParsedLine``) that the importer pairs and mints
from. Reading helpers never parse a partial tail: a window ends at the
last complete newline.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .mapping import (
    MINTED_TYPES,
    UNMINTED_TYPES,
    conversationlog_key,
    normalize_text,
)

# README §3 exclusion rule, verbatim: only these files (directly under a
# project dir) are main transcripts.
UUID_FILENAME_RE = re.compile(r"^[0-9a-f-]{36}\.jsonl$")
# The sidechain lane's uuid subdir: the same 36-char shape, no extension
# (the directory holding subagents/agent-<hash>.jsonl).
UUID_DIRNAME_RE = re.compile(r"^[0-9a-f-]{36}$")
# Sidechain lane: <uuid-dir>/subagents/agent-<hash>.jsonl
AGENT_FILENAME_RE = re.compile(r"^agent-.+\.jsonl$")
SUBAGENTS_DIR = "subagents"


@dataclass(frozen=True)
class TranscriptRef:
    """One discovered transcript file (main or sidechain)."""

    path: Path
    project: str          # munged project dir name (e.g. -home-kureshii-x)
    session_id: str       # owning session id (main stem / sidechain dir)
    agent: str | None     # "agent-<hash>" for sidechain files, else None

    @property
    def is_sidechain(self) -> bool:
        return self.agent is not None

    @property
    def filename(self) -> str:
        return self.path.name

    def natural_key(self) -> dict:
        """The ConversationLog natural key (via mapping.conversationlog_key
        — mains source='claude', sidechains source='claude-sidechain':
        disjoint key spaces under find_by_data's subset semantics)."""
        return conversationlog_key(self.session_id, self.agent)


def discover(projects_root: Path) -> list[TranscriptRef]:
    """The discovery walk: munged dirs only, uuid-gated mains, sidechain
    lane via ``<uuid-dir>/subagents/``. Deterministic order (everything
    sorted); orphaned sidechain trees (uuid dir without its main file)
    are discovered like any other. MAIN transcripts sort before their
    project's sidechains so a child's parent_uuid probe finds the parent
    ConversationLog already upserted within the same tick. Missing root
    -> empty list."""
    root = Path(projects_root)
    if not root.is_dir():
        return []
    refs: list[TranscriptRef] = []
    for project_dir in sorted(root.iterdir()):
        if not project_dir.is_dir() or not project_dir.name.startswith("-"):
            continue  # only munged-name dirs are enumerated (§3)
        entries = sorted(project_dir.iterdir())
        for entry in entries:  # pass 1: main transcripts (loose uuid files)
            if entry.is_file() and UUID_FILENAME_RE.fullmatch(entry.name):
                refs.append(TranscriptRef(
                    path=entry, project=project_dir.name,
                    session_id=entry.stem, agent=None,
                ))
        for entry in entries:  # pass 2: sidechain trees (uuid dirs)
            if not entry.is_dir() or not UUID_DIRNAME_RE.fullmatch(entry.name):
                continue
            subagents = entry / SUBAGENTS_DIR
            if not subagents.is_dir():
                continue
            for agent_file in sorted(subagents.iterdir()):
                if (agent_file.is_file()
                        and AGENT_FILENAME_RE.fullmatch(agent_file.name)):
                    refs.append(TranscriptRef(
                        path=agent_file, project=project_dir.name,
                        session_id=entry.name, agent=agent_file.stem,
                    ))
    return refs


def natural_key_for_path(path: str, projects_root: Path) -> dict | None:
    """Recover a tracked file's natural key from its absolute path (the
    retirement lane — the state file stores paths, not keys). Routed
    through mapping.conversationlog_key so the key spaces stay disjoint
    (subset-semantics disambiguation) in exactly one place."""
    try:
        rel = Path(path).relative_to(Path(projects_root))
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) == 2 and UUID_FILENAME_RE.fullmatch(parts[1]):
        return conversationlog_key(Path(parts[1]).stem, None)
    if (len(parts) == 4 and UUID_DIRNAME_RE.fullmatch(parts[1])
            and parts[2] == SUBAGENTS_DIR
            and AGENT_FILENAME_RE.fullmatch(parts[3])):
        return conversationlog_key(parts[1], Path(parts[3]).stem)
    return None


# --------------------------------------------------------------------------
# Reading helpers — windows end at the last complete newline.
# --------------------------------------------------------------------------

def read_window(path: Path, offset: int) -> tuple[bytes, int]:
    """Read the file's bytes from ``offset`` to the last complete newline.

    Returns ``(window_bytes, end_offset)`` where end_offset points just
    past that newline (== the next scan's offset). A partial tail line is
    NEVER parsed: with no complete newline in the remainder the window is
    empty and end_offset == offset.
    """
    with path.open("rb") as f:
        f.seek(offset)
        remainder = f.read()
    cut = remainder.rfind(b"\n")
    if cut == -1:
        return b"", offset
    return remainder[:cut], offset + cut + 1


def count_newlines_before(path: Path, offset: int) -> int:
    """Newlines in bytes [0, offset) — the absolute zero-based line index
    of the window's first line (cc_seq is the index in the FILE, §4)."""
    if offset <= 0:
        return 0
    count = 0
    remaining = offset
    with path.open("rb") as f:
        while remaining > 0:
            chunk = f.read(min(1 << 20, remaining))
            if not chunk:
                break
            count += chunk.count(b"\n")
            remaining -= len(chunk)
    return count


def first_line_timestamp(path: Path) -> str | None:
    """The FILE's first line timestamp (incremental scans need it for the
    ConversationLog created_at without re-parsing the head)."""
    try:
        with path.open("rb") as f:
            first = f.readline()
    except OSError:
        return None
    try:
        rec = json.loads(first.decode("utf-8", errors="replace"))
    except ValueError:
        return None
    ts = rec.get("timestamp") if isinstance(rec, dict) else None
    return ts if isinstance(ts, str) else None


# --------------------------------------------------------------------------
# Line dispatch — the §3 disposition table, one ParsedLine per JSON line.
# --------------------------------------------------------------------------

@dataclass
class ParsedLine:
    """One parsed JSONL line, typed per the §3 disposition table.

    Minted lines (assistant/user/system) carry their §4 payloads;
    unminted/unknown lines carry a skip_class for the tick counters.
    """
    type: str
    seq: int                       # zero-based index in the FILE
    offset: int                    # absolute byte offset of the line start
    timestamp: str | None = None
    session_id: str | None = None  # line `sessionId` envelope key
    slug: str | None = None
    git_branch: str | None = None
    version: str | None = None
    line_uuid: str | None = None   # line `uuid` envelope key
    sidechain: bool = False
    # message payloads (assistant/user text blocks; system lines)
    body: str | None = None        # None = no Message minted from this line
    sender: str | None = None
    message_type: str | None = None
    kind: str | None = None        # "text" or the system subtype
    thinking: str | None = None    # assistant thinking text, joined
    # tool payloads
    tool_uses: list = field(default_factory=list)     # raw tool_use blocks
    tool_results: list = field(default_factory=list)  # raw tool_result blocks
    # disposition
    skip_class: str | None = None  # "unminted" | "unknown" | None (minted)


def parse_line(raw: bytes, seq: int, offset: int) -> ParsedLine | None:
    """Parse one raw JSONL line per the §3 table. Returns None for blank
    or malformed lines (the caller counts parse errors)."""
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    try:
        rec = json.loads(text)
    except ValueError:
        return None
    if not isinstance(rec, dict):
        return None

    line_type = rec.get("type")
    line = ParsedLine(
        type=str(line_type) if line_type is not None else "",
        seq=seq,
        offset=offset,
        timestamp=rec.get("timestamp") if isinstance(rec.get("timestamp"), str) else None,
        session_id=rec.get("sessionId") if isinstance(rec.get("sessionId"), str) else None,
        slug=rec.get("slug") if isinstance(rec.get("slug"), str) else None,
        git_branch=rec.get("gitBranch") if isinstance(rec.get("gitBranch"), str) else None,
        version=rec.get("version") if isinstance(rec.get("version"), str) else None,
        line_uuid=rec.get("uuid") if isinstance(rec.get("uuid"), str) else None,
        sidechain=bool(rec.get("isSidechain")),
    )

    if line.type == "assistant":
        blocks = _content_blocks(rec)
        texts: list[str] = []
        thinkings: list[str] = []
        for block in blocks:
            btype = block.get("type")
            if btype == "text":
                texts.append(normalize_text(block.get("text")))
            elif btype == "thinking":
                thinkings.append(normalize_text(block.get("thinking")))
            elif btype == "tool_use":
                line.tool_uses.append(block)
        line.sender = "assistant"
        line.message_type = "text"
        line.kind = "text"
        if texts:
            line.body = "\n".join(texts)
        if thinkings:
            line.thinking = "\n".join(thinkings)
        return line

    if line.type == "user":
        blocks = _content_blocks(rec)
        texts = []
        for block in blocks:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                line.tool_results.append(block)
            elif isinstance(block, dict) and block.get("type") in (None, "text"):
                texts.append(normalize_text(block.get("text")))
            elif not isinstance(block, dict):
                texts.append(normalize_text(block))
        line.sender = "user"
        line.message_type = "text"
        line.kind = "text"
        if texts:
            line.body = "\n".join(texts)
        # the toolUseResult receipt key is ignored (§4)
        return line

    if line.type == "system":
        line.sender = "system"
        line.message_type = "system"
        line.kind = rec.get("subtype") if isinstance(rec.get("subtype"), str) else None
        line.body = normalize_text(rec.get("content"))
        return line

    if line.type in UNMINTED_TYPES:
        line.skip_class = "unminted"
        return line

    # ai-title, and any type the §3 vocabulary has not caught up with yet
    line.skip_class = "unknown"
    return line


def _content_blocks(rec: dict) -> list:
    """``message.content`` in block-list form (a bare string counts as one
    text block); non-list/non-string content yields nothing."""
    message = rec.get("message")
    if not isinstance(message, dict):
        return []
    content = message.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list):
        return [b for b in content if isinstance(b, dict)]
    return []


def parse_window(
    window: bytes, start_seq: int, start_offset: int,
) -> tuple[list[ParsedLine], int, dict[str, int]]:
    """Parse a scan window into typed lines.

    Returns ``(lines, parse_errors, skip_type_counts)`` — ``lines`` holds
    every parseable line in file order (minted AND skip-class: the caller
    needs unminted timestamps for the ConversationLog updated_at);
    ``skip_type_counts`` maps skip-class line types to occurrences.
    """
    lines: list[ParsedLine] = []
    parse_errors = 0
    skip_counts: dict[str, int] = {}
    pos = start_offset
    seq = start_seq
    for raw in window.split(b"\n"):
        line_offset = pos
        pos += len(raw) + 1  # +1 consumed newline
        current_seq = seq
        seq += 1  # every physical line consumes a file line index
        parsed = parse_line(raw, current_seq, line_offset)
        if parsed is None:
            if raw.strip():
                parse_errors += 1
            continue
        if parsed.skip_class == "unminted":
            skip_counts[parsed.type] = skip_counts.get(parsed.type, 0) + 1
        elif parsed.skip_class == "unknown":
            skip_counts["__unknown__:" + (parsed.type or "?")] = \
                skip_counts.get("__unknown__:" + (parsed.type or "?"), 0) + 1
        lines.append(parsed)
    return lines, parse_errors, skip_counts


__all__ = [
    "TranscriptRef",
    "discover",
    "natural_key_for_path",
    "read_window",
    "count_newlines_before",
    "first_line_timestamp",
    "ParsedLine",
    "parse_line",
    "parse_window",
    "MINTED_TYPES",
]
