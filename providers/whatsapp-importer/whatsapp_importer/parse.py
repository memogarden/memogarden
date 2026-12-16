"""v1 content parser for WhatsApp Web DOM text (RFC-016 §9).

The ``content`` verb gives the page as flat text — chat list first, then
the open chat's message pane. v1 parses that stream heuristically
(research-verified row patterns); v2 (sessions#2 query verb) replaces this
with ``data-id``-keyed DOM enumeration. Every pattern here is pinned by a
fixture test; when WhatsApp's DOM changes, the fixture fails first.

Row grammar (research-verified, 2026-11-30):

- date separators: "Today" / "Yesterday" / weekday / "17/11/2026" alone
- timestamp lines: ``21:14`` alone — one per message, precedes its body
- sender block: a name line, optionally ``"~M"``-style initials +
  ``": "`` separator (groups; phone-number senders are just names)
- own messages: ``You`` in the sender slot
- attachments: ``"<filename>.pdf • 1 page"`` lines
- reactions: ``"<actor> reacted  to:"`` + a quoted block
- tombstones: "This message was deleted"
- system rows: group renames / membership changes
- reply rows: a quoted block (the original snippet) above the reply body
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

TS_RE = re.compile(r"^\d{1,2}:\d{2}(?:\s?(?:am|pm))?$", re.IGNORECASE)
NOISE_RE = re.compile(r"^Type a message$")
DATE_RE = re.compile(
    r"^(?:Today|Yesterday|Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday"
    r"|\d{1,2}/\d{1,2}/\d{2,4})$"
)
ATTACH_RE = re.compile(r"^(.+?\.\w{2,5})\s•\s(\d+)\s+page")
# Live WhatsApp Web DOM (verified 2026-12-02) splits document cards across two
# lines: the filename on one line, then "<N> page[s]•<TYPE>•<SIZE>" (or
# "<TYPE>•<SIZE>" for unpaged docs) on the next line, with no spaces around "•".
FILENAME_RE = re.compile(r"^([^/\n]+?\.\w{2,5})$")
ATTACH_META_RE = re.compile(
    r"^(?:(\d+)\s+pages?\s*•\s*)?([A-Z0-9]{2,8})\s*•\s*([\d.]+\s*[kMG]?B)$",
    re.IGNORECASE,
)


def extract_attachment_filename(text: str) -> str | None:
    """Extract an attachment filename from either single-line (`doc.pdf • 2 pages`)
    or live two-line (`doc.pdf\\n1 page•PDF•90 kB`) WhatsApp DOM text."""
    m = ATTACH_RE.search(text)
    if m:
        return m.group(1)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for prev, cur in zip(lines, lines[1:]):
        if ATTACH_META_RE.match(cur):
            fm = FILENAME_RE.match(prev)
            if fm:
                return fm.group(1)
    return None
TOMBSTONE_RE = re.compile(r"^This message was deleted\.?$")
QUOTE_RE = re.compile(r"^\"$")
REACTED_RE = re.compile(r"^(.+?)\s+reacted\s+to:\s*$")
SENDER_COLON_RE = re.compile(r"^:\s*$")
REPLY_ARROW_RE = re.compile(r"^\"(.+)\"$")
EDITED_RE = re.compile(r"^Edited\d{1,2}:\d{2}\s*")

KINDS = ("text", "image", "file", "audio", "sticker", "location", "system", "tombstone")


@dataclass
class ParsedRow:
    kind: str = "text"
    sender: str | None = None
    ts: str | None = None           # as shown in the DOM, unparsed
    edited: bool = False            # WhatsApp "Edited<time>" marker seen
    body: str = ""
    quote: str | None = None        # quoted original snippet (reply/react context)
    reactions: list[dict] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)
    tombstone_of: str | None = None  # native id of the deleted message (v2)


@dataclass
class ChatEntry:
    """A chat-list row: name, timestamp, preview, unread count."""

    name: str
    ts: str | None = None
    preview: str = ""
    unread: int = 0


# --- timestamp-label canonicalization (drain-watermark component, #31 R1) ---
# Separate from the row-grammar regexes above: these parse the LABEL forms,
# not the rows. TS/DATE_RE above pin the grammar; these extract the parts.
_TS_PARTS_RE = re.compile(r"^(\d{1,2}):(\d{2})(?:\s?(am|pm))?$", re.IGNORECASE)
_DMY_PARTS_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$")
_WEEKDAY_NUMS = {
    "Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
    "Friday": 4, "Saturday": 5, "Sunday": 6,
}


def resolve_ts_label(label: str | None, today: dt.date | None = None) -> str | None:
    """Canonicalize a chat-list row timestamp label to ``YYYY-MM-DDTHH:MM``.

    ``today`` defaults to ``date.today()`` — the LOCAL date, deliberately:
    WhatsApp renders the row labels in the browser's local zone, and only
    cross-tick STABILITY of the resolved value matters here (drain
    watermark), not UTC correctness.

    The five DOM label forms: ``12:31``/``12:31 pm`` → today at that wall
    time (24h-normalized: pm adds 12 unless the hour is 12; 12 am → 00);
    ``Today``/``Yesterday`` → 00:00 of today / today-1; a bare weekday →
    its most recent occurrence STRICTLY BEFORE today (``Monday`` on a
    Monday = 7 days ago) at 00:00; ``dd/mm/yyyy`` (2- or 4-digit year;
    2-digit → 2000+yy) → that date at 00:00. Anything else (incl.
    ``None``, unparsable dates) → ``None``. stdlib-only on purpose: these
    are DOM label strings, not storage timestamps — do NOT route them
    through utils.isodatetime.
    """
    if today is None:
        today = dt.date.today()
    if label is None:
        return None
    label = label.strip()
    m = _TS_PARTS_RE.match(label)
    if m:
        hh, mm, ampm = int(m.group(1)), int(m.group(2)), (m.group(3) or "").lower()
        if ampm == "pm" and hh != 12:
            hh += 12
        elif ampm == "am" and hh == 12:
            hh = 0
        if hh > 23:  # e.g. "13:31 pm" — impossible wall time → unparsable
            return None
        return f"{today.isoformat()}T{hh:02d}:{mm:02d}"
    if label == "Today":
        return f"{today.isoformat()}T00:00"
    if label == "Yesterday":
        return f"{(today - dt.timedelta(days=1)).isoformat()}T00:00"
    if label in _WEEKDAY_NUMS:
        days_back = (today.weekday() - _WEEKDAY_NUMS[label]) % 7
        if days_back == 0:
            days_back = 7  # strictly before today — never the same day
        return f"{(today - dt.timedelta(days=days_back)).isoformat()}T00:00"
    m = _DMY_PARTS_RE.match(label)
    if m:
        dd, mo, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if yy < 100:
            yy = 2000 + yy
        try:
            return f"{dt.date(yy, mo, dd).isoformat()}T00:00"
        except ValueError:
            return None
    return None


# Nav/filter vocabulary — lines that are never chat rows (hoisted for
# scan.py's snapshot-entry filter, which shares the same exclusion set).
# Live-verified 2026-12-01: WhatsApp chat-NAME spans (in #pane-side)
# carry this class-token; preview/timestamp spans do not. Re-verify per
# DOM shift — fixture failure here means the signature moved.
CHAT_NAME_CLASS_SIG = "xnpuxes"

CHAT_FILTERS = frozenset({
    "All", "Unread", "Groups", "Favourites", "More lists", "Archived",
    "Chats", "Calls", "Status", "Channels", "Communities", "Meta AI",
    "Media", "You", "Menu", "New chat",
    # dialog/button vocabulary that leaked into the first live capture
    # (2026-12-01 tick: "Close"/"Continue" clicked, message pane unchanged)
    "Close", "Continue", "OK", "Cancel", "Done", "Next", "Back", "Save",
    # transient mid-load chat-name (12-01 real-clicks tick: 16 rows
    # attributed to a "Loading…" placeholder during pane switches)
    "Loading…", "Loading",
})


def chat_rows_from_snapshot(snapshot: dict) -> list[dict]:
    """Chat-list rows from a bridge snapshot (entries carry click refs).

    v1 click path: rows are snapshot entries (button-ish, name not in the
    nav/filter vocabulary, not the search input). parse_chat_list remains
    for text-only fixtures.
    """
    rows = []
    for e in snapshot.get("entries", []):
        if e.get("tag") not in ("button", "div"):
            continue
        name = (e.get("name") or "").strip()
        if not name or name in CHAT_FILTERS or "Search" in name:
            continue
        rows.append(e)
    return rows


def parse_chat_list(text: str) -> list[ChatEntry]:
    """Parse the chat-list pane from page text.

    The list rows follow the nav/filter chips; each entry is a name line,
    a timestamp line, and a preview line. Heuristic: a known-filter-line
    vocabulary is skipped; consecutive non-empty lines form entries.
    """
    filters = CHAT_FILTERS
    entries: list[ChatEntry] = []
    lines = [ln.strip() for ln in text.splitlines()]
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln or ln in filters or TS_RE.match(ln) or ln.isdigit():
            i += 1
            continue
        # entry start: a name line not followed by another name — collect
        # up to 3 lines (name, ts, preview)
        name = ln
        ts = None
        preview_parts: list[str] = []
        j = i + 1
        while j < len(lines) and len(preview_parts) < 1:
            nxt = lines[j]
            if nxt in filters:
                break
            if ts is None and (TS_RE.match(nxt) or DATE_RE.match(nxt)):
                ts = nxt  # chat-list timestamps may be relative ("Yesterday")
            else:
                preview_parts.append(nxt)
            j += 1
        preview = " ".join(preview_parts)
        unread = 0
        # slice the JOINED LINES (i, j are line indices) — the raw-string
        # slice text[i:j+1] indexed characters and never saw a badge (#31:
        # unread parsed 0/397 live rows). j+1 peeks the badge digit line,
        # which trails the row and is not consumed as preview.
        m = re.search(r"\n(\d+)\s*$", "\n".join(lines[i : j + 1]))
        if m:
            unread = int(m.group(1))
            if unread > 999:
                # WhatsApp renders ≥1000 badges as "999+" (not a digit
                # line) — a bigger digit line is the next row's numeric
                # NAME leaking through the peek; as a badge it would make
                # the chat a PERMANENT candidate via the unread override.
                unread = 0
        entries.append(ChatEntry(name=name, ts=ts, preview=preview, unread=unread))
        i = j
    return entries


def parse_message_pane(text: str) -> list[ParsedRow]:
    """Parse the open chat's message pane from page text.

    Rows are delimited by timestamp lines (one per message, preceding its
    body). Between timestamps, special rows (reactions, tombstones,
    attachments, system) are matched by pattern and attached to the
    current or previous message per WhatsApp's DOM order.
    """
    lines = [ln for ln in (l.rstrip() for l in text.splitlines())]
    rows: list[ParsedRow] = []
    current: ParsedRow | None = None
    pending_quote: str | None = None
    pending_sender: str | None = None
    in_quote = False

    for idx, ln in enumerate(lines):
        stripped = ln.strip()
        if not stripped:
            continue

        if DATE_RE.match(stripped):
            current = None  # date separator resets the message context
            pending_quote = None
            pending_sender = None
            in_quote = False
            continue

        if NOISE_RE.match(stripped):
            continue

        if in_quote:
            if stripped == '"':
                in_quote = False
            elif current is not None and current.quote is None:
                current.quote = (current.quote + "\n" + stripped) if current.quote else stripped
            continue

        if TS_RE.match(stripped):
            # the previous row's held line was its body, never a sender
            if current is not None and pending_sender is not None and not current.body:
                current.body = pending_sender
            current = ParsedRow(ts=stripped)
            rows.append(current)
            pending_quote = None
            pending_sender = None
            continue

        m = SENDER_COLON_RE.match(stripped)
        if m and current is not None and current.sender is None and pending_sender:
            current.sender = pending_sender
            pending_sender = None
            continue

        m = TOMBSTONE_RE.match(stripped)
        if m:
            # a tombstone stands alone; drop the empty row its ts opened
            if current is not None and not current.body and not current.attachments and not current.reactions:
                rows.pop()
            rows.append(ParsedRow(kind="tombstone", body=stripped))
            current = rows[-1]
            continue

        m = ATTACH_RE.match(stripped)
        if m:
            if current is not None:
                current.kind = "file"
                current.attachments.append({"filename": m.group(1), "pages": int(m.group(2))})
            continue

        m = ATTACH_META_RE.match(stripped)
        if m and current is not None:
            prev_ln = next(
                (lines[k].strip() for k in range(idx - 1, -1, -1) if lines[k].strip()),
                None,
            )
            fm = FILENAME_RE.match(prev_ln) if prev_ln else None
            if fm:
                current.kind = "file"
                stub: dict = {"filename": fm.group(1)}
                if m.group(1):
                    stub["pages"] = int(m.group(1))
                current.attachments.append(stub)
                if pending_sender == prev_ln:
                    pending_sender = None
                continue

        m = REACTED_RE.match(stripped)
        if m:
            actor = m.group(1)
            current = ParsedRow(kind="text")
            rows.append(current)
            pending_quote = actor
            in_quote = False
            continue

        if stripped == '"':
            # quote block opening (reply/react context) or a one-line quote
            if pending_quote is not None or (current is not None and current.quote is None):
                in_quote = True
                if current is not None and current.quote is None:
                    current.quote = ""
            continue

        m = REPLY_ARROW_RE.match(stripped)
        if m and current is not None and current.quote is None:
            current.quote = m.group(1)
            continue

        # F4: WhatsApp "Edited<time>" markers lead edited bodies — flag
        # the row and strip the marker so the body stays clean.
        edited_match = EDITED_RE.match(stripped)
        if edited_match and current is not None:
            current.edited = True
            stripped = EDITED_RE.sub("", stripped, count=1).strip()
            if not stripped:
                continue

        # sender attribution: hold the line after a ts as the candidate
        # sender (DOM order: ts, sender, ":", body); ONE line only — the
        # second held line is the body beginning (direct chats have no ":")
        if current is not None and current.sender is None and not current.body and pending_quote is None:
            if pending_sender is None:
                pending_sender = stripped
                continue
            # a second held line = the body beginning; fall through

        # body line: attach to the current message if one is open
        if current is not None:
            # a line immediately before a ts is the NEXT message's sender —
            # hold it for that row instead of appending here
            nxt = next((lines[k].strip() for k in range(idx + 1, len(lines)) if lines[k].strip()), None)
            if nxt is not None and TS_RE.match(nxt) and current.sender is not None:
                pending_sender = stripped
                continue
            if pending_quote is not None and current.quote is None:
                # the actor name is the reaction actor, not a sender
                current.body = stripped
                current.reactions.append({"actor": pending_quote, "emoji": None})
                pending_quote = None
            elif current.body:
                current.body += "\n" + stripped
            else:
                current.body = stripped
        # text before the first timestamp: chat header noise — dropped

    # the last row's held line was its body, never a sender (no ":" or
    # following ts came)
    if current is not None and pending_sender is not None and not current.body:
        current.body = pending_sender

    return rows
