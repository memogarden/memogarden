"""v1 content parser for WhatsApp Web DOM text (RFC-016 §9).

The ``content`` verb gives the page as flat text — chat list first, then
the open chat's message pane. v1 parses that stream heuristically
(research-verified row patterns); v2 (sessions#2 query verb) replaces this
with ``data-id``-keyed DOM enumeration. Every pattern here is pinned by a
fixture test; when WhatsApp's DOM changes, the fixture fails first.

Row grammar (live-verified 2026-12-16, memogarden#32 whole-page probe;
supersedes the 2026-11-30 research order which read ts lines as openers):

- date separators: "Today" / "Yesterday" / weekday / "17/11/2026" alone —
  they neither open nor close a message (the old reset-on-divider dropped
  every post-divider bubble — the #32 lost-quotation-card defect)
- message bubble: author-name line, author-phone line, optional
  ``Forwarded``/card-label lines, body-or-card lines, **timestamp line
  last** — the ts CLOSES the message (``sent_at`` = closing ts)
- document cards: filename line + ``"<N> page[s]•<TYPE>•<SIZE>"`` meta
  line; the card commits in place and post-meta lines (captions,
  follow-ups) start the NEXT row on the same ts
- own messages: ``You`` in the author slot
- attachments (legacy single line): ``"<filename>.pdf • 1 page"``
- reactions: ``"<actor> reacted  to:"`` + a quoted block
- tombstones: "This message was deleted"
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
# Commit-on-ts author block (live 2026-12-16, #32): a bubble opens with
# the author's name followed by their phone number; both are chrome and
# must not leak into the body the way the pre-#32 order bled them.
PHONE_RE = re.compile(r"^\+?\d[\d\s()-.]{4,18}\d$")
FORWARDED_RE = re.compile(r"^Forwarded$")
# E2e banner lines render inside the pane region (research capture
# 2026-11-30) — never message content.
BANNER_PREFIXES = (
    "Your personal messages are end-to-end",
    "Messages and calls are end-to-end",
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

# --- system-row vocabulary (R1, robustness slice 2026-12-17) ---
# Structured records carry an explicit system flag (probe 2026-12-17:
# msg-notification-container / subtype-* / system_message nodes); this
# phrase list is the TEXT-LAND fallback + the actor-stripped dedup
# anchor (R7). Curated from the brief + the live probe.
SYSTEM_STARTERS = (
    "created group",
    "added you to a group in the community",
    "joined from the community",
    "joined this group",
    "changed the subject",
    "changed this group's icon",
    "left",
    "Messages and calls are end-to-end encrypted",
    "Welcome to the community",
)
# Actor-prefixed system lines: "~Irene created group …" /
# "+65 9027 1699 added you to …" (the actor flips between name and
# phone forms across scans — the R7 twins).
ACTOR_SYSTEM_RE = re.compile(
    r"^(?:~\S[^\n]{0,60}|\+\d[\d\s()-.]{4,18}\d)\s+"
    r"(?:created group|added you to a group in the community"
    r"|joined from the community|joined this group|changed the subject"
    r"|changed this group's icon|left)\b"
)
# Action-link/button chrome (probe 2026-12-17): stripped from bodies
# wherever it renders as a standalone line (text land) or a CTA node
# (structured land).
CTA_LINES = ("Explore the community", "Send message history", "Learn more")
# Author-phone detection for mid-buffer author blocks (R3): STRICT
# leading-plus form (probe: author phones always carry the country
# code; body text can contain bare "(96941936)" without it).
STRICT_PHONE_RE = re.compile(r"^\+\d{1,4}[\s-]?\d{3,4}[\s-]?\d{3,4}$")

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
    # robustness slice 2026-12-17:
    native_id: str | None = None    # data-id / conv-msg id (live again — probe)
    system_ts: str | None = None    # a system row's OWN ts (R7 key component);
                                    # None for the ts-less rows (ts carries the
                                    # R2 neighborhood for sent_at instead)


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


def is_system_text(text: str) -> bool:
    """R1 text-land system detection (the structured record flag is the
    primary signal; this is the fallback): a standalone system starter,
    or an actor-prefixed one ("~Irene created group …" /
    "+65 9027 1699 added you to …"). False positives on user prose that
    opens with these phrases are accepted — the phrase list is the
    documented fallback, not the primary path (probe doc §Body pipeline)."""
    s = text.strip()
    if not s:
        return False
    for starter in SYSTEM_STARTERS:
        if s.startswith(starter):
            return True
    return bool(ACTOR_SYSTEM_RE.match(s))


def actor_stripped(body: str) -> str:
    """R7 dedup component: the body from its first system starter on —
    the actor (flip-flopping ~Name ↔ +Phone across scans) drops out, so
    the same logical system row hashes to one key regardless of actor
    form. Bodies with no starter return unchanged (collapsed)."""
    s = " ".join((body or "").split())
    cut = len(s)
    for starter in SYSTEM_STARTERS:
        pos = s.find(starter)
        if pos >= 0:
            cut = min(cut, pos)
    return s[cut:] if cut < len(s) else s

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


# Structured-path media node → message kind (probe 2026-12-17 §Node
# vocabulary; document-thumb cards ride the legacy ATTACH path shapes).
MEDIA_NODE_KINDS = {"image-thumb": "image", "document-thumb": "file"}


def rows_from_bubble_records(env: dict) -> list[ParsedRow]:
    """Map a ``collect_bubble_records`` capture envelope (v2 structured
    path) to ParsedRows — the primary parse path (R9; the legacy
    ``parse_message_pane`` stays as the fallback).

    Per record: system rows keep kind "system" + ``sender "system"`` and
    never merge into user bubbles (R1); own direction → sender "You"
    (R4); media rows mint kind + attachment stubs from the node anchor
    even without bytes (R5); emoji alts are already re-injected walk-side
    (R6). ts handling: a record's ``ts_text`` is its OWN as-shown ts
    (system rows: ``system_ts``, the R7 key component); ``ts`` carries
    the R2 neighborhood — the last-seen ts at the row's position, so a
    ts-less system row's fact renders with its neighborhood time. The
    belt-and-braces system check (a walk-classified user row whose body
    matches a system starter) covers unprobed system shapes that render
    without a ``subtype-*``/``system_message`` node.
    """
    rows: list[ParsedRow] = []
    last_ts: str | None = None  # R2 neighborhood: last-seen ts, in order
    for rec in env.get("records") or []:
        body = rec.get("body") or ""
        wa_id = rec.get("wa_id")
        rtype = rec.get("type") or "user"
        ts_text = rec.get("ts_text")

        if rtype == "system" or (rtype == "user" and is_system_text(body)):
            row = ParsedRow(
                kind="system",
                sender="system",
                # sent_at = neighborhood ts (R2); own ts rides system_ts
                ts=last_ts,
                system_ts=ts_text,
                body=" ".join(body.split()),
                native_id=wa_id,
            )
            rows.append(row)
            if ts_text:
                last_ts = ts_text
            continue

        # reaction-shaped user rows (legacy safety net; probe window had
        # none — reaction rows never render in the bottom window)
        m = REACTED_RE.match(body.splitlines()[0].strip()) if body else None
        if m:
            row = ParsedRow(kind="text", sender=None, ts=ts_text or last_ts,
                            body=body, native_id=wa_id)
            row.reactions.append({"actor": m.group(1), "emoji": None})
            rows.append(row)
            if ts_text:
                last_ts = ts_text
            continue

        if TOMBSTONE_RE.match(body.strip()):
            rows.append(ParsedRow(kind="tombstone", sender=None,
                                  ts=ts_text or last_ts,
                                  body=body.strip(), native_id=wa_id))
            if ts_text:
                last_ts = ts_text
            continue

        media = rec.get("media") or []
        kind = "text"
        stubs: list[dict] = []
        for node in media:
            kind = MEDIA_NODE_KINDS.get(node.get("node") or "", kind)
            stubs.append({"node": node.get("node"),
                          "aria_label": node.get("aria_label")})

        edited = False
        head_m = EDITED_RE.match(body) if body else None
        if head_m:
            edited = True
            body = EDITED_RE.sub("", body, count=1).strip()

        if rec.get("direction") == "out":
            sender = "You"          # R4: structured direction flag
        else:
            sender = rec.get("author") or "unknown"

        rows.append(ParsedRow(
            kind=kind,
            sender=sender,
            ts=ts_text or last_ts,
            edited=edited,
            body=body,
            attachments=stubs,
            native_id=wa_id,
        ))
        if ts_text:
            last_ts = ts_text
    return rows


def parse_message_pane(text: str) -> list[ParsedRow]:
    """Parse the open chat's message pane from page text (LEGACY
    fallback — the structured ``rows_from_bubble_records`` walk is the
    primary path since the 2026-12-17 robustness slice; R9 keeps this
    parser for empty/churn walk results and deploy skew).

    Commit-on-ts grammar (live-verified 2026-12-16, memogarden#32
    whole-page probe): each bubble streams as [author-name, author-phone,
    (Forwarded), body-or-card lines..., closing-ts], so a ts line CLOSES
    the buffered message and ``sent_at`` is that closing ts (verified on
    soil_ae551643: the accompanying text row carries its closing 11:44).
    A document card (FILENAME line directly before an ATTACH_META line)
    commits in place — lines after the meta (captions, follow-up texts)
    belong to the NEXT row, which lands on the same ts (the #32 quotation
    card and its follow-up text are two rows on one 11:44).

    Robustness slice (R1–R3, 2026-12-17): buffers now ALSO close on
    structural boundaries — an author block anywhere in the stream (R3,
    guarded by the strict leading-plus phone shape), a system line (R1,
    phrase-list detection — system rows become their own ``kind=system``
    rows, with a held actor line consumed as the actor), a day divider,
    and the e2e banner. Such ts-less commits take the NEIGHBORHOOD ts
    (last-seen ts; R2) and may carry ``ts=None`` at the window head. The
    trailing buffer after the last structural boundary (the compose box)
    is still discarded, never flushed. Text-land limits remain: media
    bubbles are invisible (R5 needs the structured path), own direction
    stays ``unknown`` (R4), emoji stay lost (R6).
    """
    lines = [ln for ln in (l.rstrip() for l in text.splitlines())]
    rows: list[ParsedRow] = []
    buf = ParsedRow()            # the bubble being accumulated (commit-on-ts)
    held: str | None = None      # author-candidate line at the buffer start
    buf_last: str | None = None  # last line taken into buf (card lookback)
    pending_quote: str | None = None
    in_quote = False
    started = False              # first divider/ts seen — pane header is over
    last_ts: str | None = None   # R2 neighborhood: last-seen ts in the stream

    def _commit(row: ParsedRow, ts: str | None) -> None:
        """Commit a buffered bubble when it carries content; ts-only or
        sender-only buffers are parse noise (F3), never messages."""
        if row.body or row.attachments or row.reactions or row.quote \
                or row.kind == "tombstone":
            row.ts = ts
            rows.append(row)

    def _flush_held() -> None:
        """A held line at commit time was the body's first line, never a
        sender (author-less consecutive bubbles carry no name)."""
        nonlocal held, buf_last
        if held is not None and not buf.body:
            buf.body = held
            buf_last = held
        held = None

    i = 0
    n = len(lines)
    while i < n:
        ln = lines[i]
        stripped = ln.strip()
        if not stripped:
            i += 1
            continue
        nxt = lines[i + 1].strip() if i + 1 < n else ""

        if DATE_RE.match(stripped):
            # divider: v1 skipped it (#32); R2 upgrades it to a structural
            # commit boundary — a ts-less buffer closes here with the
            # neighborhood ts. A held line still drops (a pane header can
            # sit right before a divider in multi-section captures).
            # Live 2026-12-17 (fixture 2): the divider also BOUNDS a quote
            # block — v1 left in_quote set, so an unclosed quote swallowed
            # every following line into quote fields.
            started = True
            held = None
            in_quote = False
            _commit(buf, last_ts)
            buf = ParsedRow()
            buf_last = None
            pending_quote = None
            i += 1
            continue

        if NOISE_RE.match(stripped):
            i += 1
            continue

        if stripped.startswith(BANNER_PREFIXES):
            # e2e banner lines are pane chrome, never body (v1 kept) —
            # but they render as their own notification row between
            # messages, so they CLOSE a ts-less buffer (R2).
            in_quote = False
            _commit(buf, last_ts)
            buf = ParsedRow()
            buf_last = None
            pending_quote = None
            i += 1
            continue

        if in_quote:
            if stripped == '"':
                in_quote = False
            else:
                buf.quote = (buf.quote + "\n" + stripped) if buf.quote else stripped
            i += 1
            continue

        if TS_RE.match(stripped):
            started = True
            last_ts = stripped
            # the ts CLOSES the buffered message (sent_at = closing ts,
            # #32); first stamp rows committed mid-bubble (cards,
            # tombstones, reactions) with this same ts
            for r in rows:
                if r.ts is None:
                    r.ts = stripped
            _flush_held()
            _commit(buf, stripped)
            buf = ParsedRow()
            buf_last = None
            pending_quote = None
            i += 1
            continue

        if not started:
            # pane-header chrome before the first divider (chat name,
            # participants, "Click here…") — never message content
            i += 1
            continue

        if stripped in CTA_LINES:
            # action-link/button chrome (probe 2026-12-17) — dropped
            i += 1
            continue

        m = SENDER_COLON_RE.match(stripped)
        if m:
            if held is not None:
                buf.sender = held  # group shape: "<name>", ":", body
                held = None
                i += 1
                continue
            if buf.sender is not None and not buf.body:
                i += 1
                continue  # author-header ":" after a consumed name+phone

        m = TOMBSTONE_RE.match(stripped)
        if m:
            # a tombstone stands alone: commit any buffered content first
            # (its ts rides the next ts line), then the tombstone row —
            # no empty row is created, so the old pop stays implicit
            _flush_held()
            _commit(buf, None)
            buf = ParsedRow(kind="tombstone", body=stripped)
            buf_last = stripped
            i += 1
            continue

        m = ATTACH_META_RE.match(stripped)
        if m:
            prev_ln = held if held is not None else buf_last
            fm = FILENAME_RE.match(prev_ln) if prev_ln else None
            if fm:
                # card complete (live two-line shape, verified 2026-12-02):
                # commit in place — its ts rides the NEXT ts line; the raw
                # card lines stay in body so the staging filter (which
                # drops body-less sender-less rows) keeps the row
                _flush_held()
                buf.kind = "file"
                stub: dict = {"filename": fm.group(1)}
                if m.group(1):
                    stub["pages"] = int(m.group(1))
                buf.attachments.append(stub)
                _commit(buf, None)
                buf = ParsedRow()
                buf_last = None
                i += 1
                continue
            # a meta line without a filename before it is plain text —
            # falls through to the body handling

        m = ATTACH_RE.match(stripped)
        if m:
            # single-line card: attach to the CURRENT buffer (#32 pin —
            # the old `current is not None` guard is what dropped
            # post-divider cards); the card line itself never enters the
            # body (v1 shape, kept)
            buf.kind = "file"
            buf.attachments.append(
                {"filename": m.group(1), "pages": int(m.group(2))})
            i += 1
            continue

        m = REACTED_RE.match(stripped)
        if m:
            # a reaction is its own bubble ("<actor> reacted  to:" + the
            # quoted original): commit what's buffered, open the reaction
            # row; the actor rides pending_quote into quote/body handling
            _flush_held()
            _commit(buf, None)
            buf = ParsedRow()
            buf_last = None
            pending_quote = m.group(1)
            in_quote = False
            i += 1
            continue

        if stripped == '"':
            # quote block opening (reply/react context)
            if pending_quote is not None or buf.quote is None:
                in_quote = True
                if buf.quote is None:
                    buf.quote = ""
            i += 1
            continue

        m = REPLY_ARROW_RE.match(stripped)
        if m and buf.quote is None:
            buf.quote = m.group(1)
            i += 1
            continue

        # F4: WhatsApp "Edited<time>" markers lead edited bodies — flag
        # the row and strip the marker so the body stays clean.
        edited_match = EDITED_RE.match(stripped)
        if edited_match:
            buf.edited = True
            stripped = EDITED_RE.sub("", stripped, count=1).strip()
            if not stripped:
                i += 1
                continue

        if buf.kind == "text" and not buf.body and not buf.attachments \
                and FORWARDED_RE.match(stripped):
            # "Forwarded" label: bubble chrome ahead of the body (#32
            # dump) — dropping it keeps an author-only header buffer
            # committing empty (the ts that closes the header opens
            # nothing)
            i += 1
            continue

        if is_system_text(stripped):
            # R1: system rows never merge into user bubbles. The held
            # line (if any) is this row's ACTOR — "~Dias Chris" precedes
            # " joined from the community. …" on the next line, and the
            # actor flips between ~Name and +Phone forms across scans.
            started = True
            in_quote = False
            if held is not None:
                actor = held
                held = None
                buf = ParsedRow(kind="system")
                buf.body = actor + "\n" + stripped
                buf_last = stripped
            elif buf.kind == "system":
                buf.body += "\n" + stripped
                buf_last = stripped
            else:
                # interrupted content commits with the neighborhood ts
                _flush_held()
                _commit(buf, last_ts)
                buf = ParsedRow(kind="system")
                buf.body = stripped
                buf_last = stripped
            i += 1
            continue

        if (started and held is None and buf.sender is None
                and pending_quote is None
                and (buf.body or buf.attachments or buf.kind != "text")
                and len(stripped) <= 60
                and (STRICT_PHONE_RE.match(nxt) or SENDER_COLON_RE.match(nxt))):
            # R2/R3: an author block ANYWHERE in the stream starts a new
            # row — the buffered content closes with the neighborhood ts
            # (the ts-less commit the pre-slice parser lacked). The
            # author line(s) are chrome (R3) and are consumed: name here,
            # phone line skipped when it follows. Guarded by the STRICT
            # leading-plus phone shape so body text like "(96941936)"
            # cannot masquerade as an author block.
            _commit(buf, last_ts)
            buf = ParsedRow()
            buf_last = None
            pending_quote = None
            in_quote = False
            buf.sender = stripped
            if nxt and STRICT_PHONE_RE.match(nxt):
                i += 1  # consume the phone line as chrome
            i += 1
            continue

        # author block (new order: name, phone, … precede the body): hold
        # the buffer's FIRST line as the sender candidate
        if held is None and buf.sender is None and not buf.body \
                and not buf.attachments and pending_quote is None \
                and buf.quote is None and buf.kind == "text":
            if stripped == "You":
                buf.sender = "You"  # own-message author marker
                i += 1
                continue
            held = stripped
            i += 1
            continue

        if held is not None and not buf.body:
            # second line of the author block: ":" confirms the sender;
            # a phone line is the author's phone (both consumed — under
            # the old order they bled into every body); anything else
            # means the held line was the body's first line — flush it
            # (v1 wart kept: that first line then rides in the body)
            if SENDER_COLON_RE.match(stripped) or PHONE_RE.match(stripped):
                buf.sender = held
                held = None
                i += 1
                continue
            if (STRICT_PHONE_RE.match(nxt) or SENDER_COLON_RE.match(nxt)) \
                    and len(stripped) <= 60:
                # R2/R3: the held line was the PREVIOUS row's body head
                # and THIS line + the next form an author block — commit
                # the held row (neighborhood ts) and open the author's
                # row with the chrome consumed
                buf.body = held
                buf_last = held
                held = None
                _commit(buf, last_ts)
                buf = ParsedRow()
                buf_last = None
                in_quote = False
                buf.sender = stripped
                if nxt and STRICT_PHONE_RE.match(nxt):
                    i += 1  # consume the phone line as chrome
                i += 1
                continue
            _flush_held()
            # fall through: this line continues the body

        # body line: attach to the buffered message
        if pending_quote is not None and not buf.body:
            # the actor name is the reaction actor, not a sender
            buf.body = stripped
            buf.reactions.append({"actor": pending_quote, "emoji": None})
            pending_quote = None
        elif buf.body:
            buf.body += "\n" + stripped
        else:
            buf.body = stripped
        buf_last = stripped
        i += 1

    # The trailing buffer (after the last structural boundary — in
    # practice the compose box) is DISCARDED: it never hit a commit
    # point. Committed rows MAY carry ts=None now (R2): a ts-less
    # structural commit at the window head, before any ts was seen, is a
    # real row whose sent_at falls back to the capture date.
    return rows
