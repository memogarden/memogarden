"""whatsapp-scan: the off-server scraper half (RFC-016 §4/§7).

Deterministic — NO LLM in the loop. Per tick:

  preconditions → unpark (open, background once sessions#3 lands)
  → verify DOM state (logged-in / QR / connecting) → per-chat scrape
  → staging write (atomic) → park

Every failure is skip-and-flag with the cursor untouched (gmail-importer
rule: advance only on clean runs). The WhatsApp login lives in the
session profile — the dedicated ``whatsapp`` session is the credential
(no HACM entry; RFC-016 §5). The scraper holds zero Core credentials.

Runtime: the shared memogarden-api venv (service-minimalism — no
per-provider venv), with the sessions checkout importable for BridgeAgent.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

from memogarden_sessions.bridge_agent import BridgeAgent, BridgeError

# Structured bubble-record walk (robustness slice 2026-12-17, R9 chain +
# fallback): the sessions checkout must carry ``bubble_records`` — when
# it doesn't (deploy skew, bare test env) the legacy text parser below
# stays the only path, exactly as before this slice.
try:
    from memogarden_sessions.bubble_records import collect_bubble_records
except ImportError:  # pragma: no cover - deploy-skew guard
    collect_bubble_records = None

from .parse import (
    CHAT_FILTERS,
    CHAT_NAME_CLASS_SIG,
    ChatEntry,
    chat_rows_from_snapshot,
    parse_chat_list,
    rows_from_bubble_records,
)
from .staging import (
    StagingMessage,
    load_watermarks,
    preview_hash,
    select_drain_targets,
    write_staging,
)

logger = logging.getLogger(__name__)

# Structural "a message pane is open" signal (live 2026-12-17: the pane
# body testid exists only when a conversation is open — the list-only
# census shows no conversation-* testids; probe doc §Pane chrome).
PANE_BODY_SELECTOR = '[data-testid="conversation-panel-body"]'

SESSIONS_ROOT = Path(
    os.environ.get("MEMOGARDEN_SESSIONS_ROOT")
    or Path.home() / ".local" / "share" / "memogarden" / "sessions"
)

# DOM-state signatures (live-verified 2026-12-01 on the whatsapp session).
# The logged-in signature is the CHAT LIST itself — the compose-box
# placeholder markers ("Type a message") are NOT present in the current
# WhatsApp Web DOM (first live-login finding; the placeholder-based check
# reported "unknown" on a logged-in session).
QR_SIGNATURES = (
    "Scan the QR code",
    "Link with phone number",
    "To use WhatsApp on your computer",
    "Linked devices",
)
CONNECTING_SIGNATURES = (
    "Connecting…",
    "connecting…",
    "Phone offline",
    "Waiting for this message",
)
LOGGEDIN_SIGNATURES = (
    "Messages and calls are end-to-end encrypted",  # per-chat e2e banner
    "Unread",                                       # chat-list filter chips
    "Archived",                                     # chat-list row
)


class ScanError(Exception):
    """Skip-and-flag condition — the cursor stays untouched."""


def _norm(s: str) -> str:
    """Normalize for pane-header matching: NFC + strip emoji variation
    selectors (U+FE0F). Live 2026-12-10: the discovered title-attr name
    carries ``‼️`` (U+203C U+FE0F) while the rendered pane header drops
    the selector — exact rfind never matched and the chat failed every
    tick. Matching runs on normalized text; identity (chat_jid) keeps
    the original name."""
    return unicodedata.normalize("NFC", s).replace("\ufe0f", "")


def _fuzzy_pattern(name_n: str) -> "re.Pattern[str] | None":
    """Tolerant header matcher for emoji-as-image names (live 2026-12-10:
    '2626‼️' renders the emoji as an IMAGE, so the header text is just
    '2626' — the full name NEVER appears in the content text). The
    skeleton keeps word characters only (CJK included — they render as
    text) and allows up to 3 dropped/interleaved chars between skeleton
    characters within one line. Only used when the exact match fails;
    the pane section follows the chat list, so the LAST match is the
    open pane's header."""
    skeleton = "".join(ch for ch in name_n if re.match(r"\w", ch, re.UNICODE))
    if len(skeleton) < 4:
        return None
    return re.compile("[^\\n]{0,3}".join(re.escape(ch) for ch in skeleton))


def _pane_header_idx(text: str, name_n: str) -> int:
    """The pane header renders the chat name as its OWN line, after the
    chat list. Pane rows may ALSO carry the name — a "created group"
    system row quotes it INSIDE a longer line ('~Irene created group
    "G".', live 2026-12-17 fixture catch) — so the v1 bare rfind lands
    MID-PANE on such windows and silently drops everything above it.
    The header is the last WHOLE-LINE occurrence; -1 when no whole-line
    form exists (the caller's fuzzy skeleton fallback follows, and a
    pane that never shows the header stays a skip-and-retry)."""
    needle = "\n" + name_n + "\n"
    idx = text.rfind(needle)
    if idx >= 0:
        return idx + 1
    if text.startswith(name_n + "\n") or text == name_n:
        return 0
    idx = text.rfind("\n" + name_n)
    if idx >= 0 and idx + 1 + len(name_n) == len(text):
        return idx + 1  # header is the final line (empty pane)
    return -1


def dom_state(agent: BridgeAgent, session: str, tab: int) -> str:
    """Classify the tab: 'login' | 'connecting' | 'ready'."""
    raw = agent.content(session, tab)
    text = raw.get('text', '') if isinstance(raw, dict) else str(raw)
    if any(sig in text for sig in QR_SIGNATURES):
        return "login"
    if any(sig in text for sig in CONNECTING_SIGNATURES):
        return "connecting"
    if any(sig in text for sig in LOGGEDIN_SIGNATURES):
        return "ready"
    raise ScanError("unknown DOM state — WhatsApp DOM changed? flag for triage")


def _css_escape(value: str) -> str:
    """Escape a value for a CSS attribute selector."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


# Download-row selector chain, tried in order — first with matches wins
# (whatsapp-attachment slice; re-anchored for memogarden#32, ruling
# 2026-12-16). Each entry covers one observed DOM state:
#   1. composite rows: div[data-id] wrapping a document card
#      ([data-testid="document-thumb"] verified live 2026-12-02) —
#      clicking the thumb opens a preview overlay exposing
#      button[aria-label="Download"] + button[aria-label="Close"] (both
#      work synthetically, zero window map)
#   2. bare-hex rows: WhatsApp Web now also renders message rows with NO
#      data-id, only data-testid="conv-msg-<id>" (verified live 14:12,
#      2026-12-16 probe) — same document-thumb descendant; the wa
#      message id is recoverable from the testid itself
#   3-4. legacy inline download icons (pre-preview DOMs; last resorts,
#      unchanged shape)
# --dl-selector overrides the whole chain for DOM drift.
DOCUMENT_THUMB_SELECTOR = 'div[data-id]:has([data-testid="document-thumb"])'
CONV_MSG_THUMB_SELECTOR = \
    'div[data-testid^="conv-msg-"]:has([data-testid="document-thumb"])'
CONV_MSG_TESTID_PREFIX = "conv-msg-"
PREVIEW_DOWNLOAD_SELECTOR = 'button[aria-label="Download"]'
PREVIEW_CLOSE_SELECTOR = 'button[aria-label="Close"]'
DOWNLOAD_ROW_SELECTOR_DEFAULTS = (
    DOCUMENT_THUMB_SELECTOR,
    CONV_MSG_THUMB_SELECTOR,
    'div[data-id]:has([data-icon="download"])',
    'div[data-id]:has(span[aria-label*="ownload"])',
)


def _row_identity(row: dict) -> str | None:
    """wa_message_id from a matched download row: the row's ``data-id``
    attr when present, else the ``<id>`` embedded in the row's own
    ``data-testid="conv-msg-<id>"`` (live 2026-12-16), else None. The
    annotation key stays present with null so its shape is stable;
    nothing downstream joins on the id (File↔Message linking = chat +
    filename), so null is safe."""
    attrs = row.get("attrs") or {}
    data_id = attrs.get("data-id")
    if data_id:
        return data_id
    testid = attrs.get("data-testid") or ""
    if testid.startswith(CONV_MSG_TESTID_PREFIX):
        return testid[len(CONV_MSG_TESTID_PREFIX):] or None
    return None


def _row_anchor(row: dict, wa_id: str | None) -> str | None:
    """CSS anchor for the row itself — the prefix every click target in
    this row's download flow is built from: its data-id when the id came
    from the attr, its conv-msg testid when extracted from the testid.
    None = the row carries neither anchor and cannot be clicked."""
    attrs = row.get("attrs") or {}
    data_id = attrs.get("data-id")
    if data_id:
        return 'div[data-id="{}"]'.format(_css_escape(data_id))
    if wa_id:
        return 'div[data-testid="{}"]'.format(
            _css_escape(CONV_MSG_TESTID_PREFIX + wa_id))
    return None


def _row_filename(row: dict) -> str | None:
    """Filename-ish token from a row's text via single-line or live two-line
    attachment patterns; fall back to a truncated text head so the annotation
    stays human-traceable."""
    from .parse import extract_attachment_filename

    text = (row.get("text") or "").strip()
    fn = extract_attachment_filename(text)
    if fn:
        return fn
    return text[:80] or None


def _downloads_snapshot(session: str) -> set[str]:
    """Names currently in the session's downloads dir. A missing dir is
    just an empty snapshot — nothing captured yet, never an error."""
    try:
        return {p.name for p in (SESSIONS_ROOT / session / "downloads").iterdir()}
    except OSError:
        return set()


def _wait_for_download_capture(session: str, before: set[str],
                               timeout: float = 15.0) -> bool:
    """Poll the session's downloads dir for a NEW file (any name — WA
    serves via blob: with the card filename, re-unique suffixes like
    "(1)" possible) for up to ``timeout`` seconds. Plain mtime/new-name
    polling, no new dependencies (#32 D3, 2026-12-16)."""
    deadline = time.time() + timeout
    while True:
        if _downloads_snapshot(session) - before:
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.5)


def download_chat_attachments(agent: BridgeAgent, session: str, tab: int,
                              chat_name: str, *, max_per_chat: int = 5,
                              pace: float = 1.5, selector: str | None = None,
                              real_click: bool = False,
                              capture_wait: float = 15.0) -> int:
    """Arm `annotate_next_download` per attachment row, then click its
    download button (whatsapp-attachment slice, operator ruling 2026-12-02).

    The shell consumes the armed slot on the row's download and stamps
    download_captured.annotations → the drain folds it into File metadata →
    the importer links File contained_by Message. Arm IMMEDIATELY before
    each download click (one slot per tab). Synthetic clicks first — both
    document-thumb and the preview overlay's Download/Close buttons are
    plain click targets (only chat ROWS needed trusted dispatch, sessions#28);
    --real-click passes trusted dispatch for stubborn cases. An unclicked arm
    just TTL-expires (~90s).

    After each Download click the session's downloads dir is polled for a
    new file for up to ``capture_wait`` seconds (#32 D3, ruling
    2026-12-16: the 14:19 tick parked on an in-flight transfer and SIGTERM
    killed it — no capture event, no failed event, payload gone). A miss
    logs a warning and continues — it never blocks the tick (TimeoutStartSec
    is 90min).

    Selector/identity semantics (#32 D1): rows are matched by the
    DOWNLOAD_ROW_SELECTOR_DEFAULTS chain; wa_message_id comes from
    data-id or the row's conv-msg testid (see _row_identity). The number
    of rows the winning selector matched is published on
    ``download_chat_attachments.last_matched`` for the tick-level
    zero-row warning (#32 D4)."""
    download_chat_attachments.last_matched = 0
    last_error = None
    rows = []
    matched_sel: str | None = None
    for sel in ([selector] if selector else DOWNLOAD_ROW_SELECTOR_DEFAULTS):
        try:
            rows = agent.query(session, tab, sel, limit=max_per_chat,
                               attrs=["data-id", "data-testid"]).get("matches", [])
            if rows:
                matched_sel = sel
                break
        except BridgeError as e:
            last_error = e  # selector drifted — try the next candidate
    if not rows:
        if last_error is not None:
            logger.warning("download-row query failed (%s)", last_error)
        return 0
    download_chat_attachments.last_matched = len(rows)

    preview_mode = "document-thumb" in (matched_sel or "")
    inner_sel = (
        'span[aria-label*="ownload"]'
        if "aria-label" in (matched_sel or "")
        else '[data-icon="download"]'
    )

    armed = 0
    for row in rows:
        if armed >= max_per_chat:
            break
        wa_id = _row_identity(row)
        anchor = _row_anchor(row, wa_id)
        if anchor is None:
            continue  # no data-id and no conv-msg testid — unclickable
        annotations = {
            "wa_chat_jid": chat_name,   # v1 identity: display name
            "wa_message_id": wa_id,     # null when neither attr carries it
            "filename": _row_filename(row),
            "row_text": (row.get("text") or "")[:120] or None,
        }
        if preview_mode:
            thumb = anchor + ' [data-testid="document-thumb"]'
            agent.click(session, tab, thumb, real_click=real_click)
            if hasattr(agent, "wait_for"):
                waited = agent.wait_for(
                    session, tab, selector=PREVIEW_DOWNLOAD_SELECTOR, timeout=5)
                if isinstance(waited, dict) and not waited.get("ok", True):
                    try:
                        agent.click(session, tab, PREVIEW_CLOSE_SELECTOR,
                                    real_click=False)
                    except BridgeError:
                        pass
                    continue
            agent.annotate_next_download(session, tab, annotations)
            before = _downloads_snapshot(session)
            agent.click(session, tab, PREVIEW_DOWNLOAD_SELECTOR,
                        real_click=real_click)
            armed += 1
            if not _wait_for_download_capture(session, before,
                                              timeout=capture_wait):
                logger.warning(
                    "download for %s/%s not captured within %ss — "
                    "continuing (next tick retries the card)",
                    chat_name, wa_id or "unknown-id", capture_wait)
            if pace > 0:
                time.sleep(pace)
            try:
                agent.click(session, tab, PREVIEW_CLOSE_SELECTOR,
                            real_click=False)
            except BridgeError:
                pass
        else:
            agent.annotate_next_download(session, tab, annotations)
            before = _downloads_snapshot(session)
            target = anchor + " " + inner_sel
            agent.click(session, tab, target, real_click=real_click)
            armed += 1
            if not _wait_for_download_capture(session, before,
                                              timeout=capture_wait):
                logger.warning(
                    "download for %s/%s not captured within %ss — "
                    "continuing (next tick retries the card)",
                    chat_name, wa_id or "unknown-id", capture_wait)
            if pace > 0:
                time.sleep(pace)
    return armed


download_chat_attachments.last_matched = 0


STAGING_NOISE_PREFIXES = (
    "Your personal messages are end-to-end",
    "Messages and calls are end-to-end",
)


def staging_eligible(row) -> bool:
    """The scan_chat staging filter, extracted so tests can replay parsed
    rows through the exact same gate (#32 D2 acceptance): ts-only /
    sender-less rows are chat-list noise (F3), e2e banners and bare
    reacted-fragments are pane chrome (drain finding 12-01). Doc-card
    rows keep their raw card lines in the body (parse side), so they
    survive this filter — the #32 commit-on-ts reorder initially moved
    card lines out of body and the message vanished at exactly this
    gate."""
    if not (row.body or row.sender):
        return False  # ts-only rows are chat-list noise (F3)
    body_head = (row.body or "").strip()
    return not (body_head.startswith(STAGING_NOISE_PREFIXES)
                or body_head.startswith("reacted"))


def scan_chat(agent: BridgeAgent, session: str, tab: int, chat_name: str,
              row_ref: str | None = None, download_attachments: bool = False,
              dl_max: int = 5, dl_pace: float = 1.5,
              dl_selector: str | None = None,
              dl_real: bool = False,
              dl_capture_wait: float = 15.0) -> tuple[list[StagingMessage], bool]:
    """Click a chat row, settle, parse its message pane into staging rows.

    Returns ``(messages, ok)``: ``ok=False`` marks a scrape failure
    (placeholder name refusal, click landed on nothing, pane never
    switched, header never named the clicked chat) so the watermark
    policy retries the chat next tick instead of advancing past it.

    Clicking: the a11y-snapshot ROW ref when resolvable (live finding
    2026-12-01: clicking the name SPAN does not switch chats — the row
    handler sits on the ancestor), else the CSS title selector. A click
    that reports ``ok: False`` (row not mounted — the virtualized list
    only renders rows near the scroll position; probe 2026-12-10) fails
    the chat immediately — no 6s wait on a pane that can never switch.
    chat_jid is still the DISPLAY NAME (the real JID needs row-level attrs).
    """
    from .parse import parse_message_pane

    target = row_ref or '#pane-side span[title="{}"]'.format(_css_escape(chat_name))
    # Belt over the snapshot-row CHAT_FILTERS guard (12-01): a transient
    # "Loading…"/placeholder name can also arrive via --chat or a stale
    # manifest — never attribute to it.
    if chat_name in CHAT_FILTERS:
        logger.warning("refusing to scan placeholder chat name %r", chat_name)
        return [], False
    # real_click=False (default): synthetic clicks are pure JS — zero
    # compositor involvement, zero popups, but WhatsApp rows don't
    # activate (sessions#28) → only the already-open chat scrapes per
    # tick. --real-clicks opts into trusted pointer dispatch for full
    # multi-chat scraping; LIVE CONFLICT (12-01): trusted input on a
    # never-mapped window makes the compositor MAP it — the operator
    # sees popups per click (#27 never-map × #28 real-input). Until
    # resolved server-side, multi-chat ticks run only when the operator
    # accepts the visual interruption.
    try:
        res = agent.click(session, tab, target,
                          real_click=(row_ref is None and scan_chat.real_clicks))
    except BridgeError as e:
        logger.warning("click failed for %r: %s", chat_name, e)
        return [], False
    if isinstance(res, dict) and not res.get("ok", True):
        # row not mounted (virtualized list — scroll_to_chat should have
        # brought it in); fast-fail instead of burning the switch budget
        logger.warning("click no-op for %r: %s", chat_name,
                       res.get("error") or "not clickable")
        return [], False
    # Wait for the pane to settle on the clicked chat (live finding
    # 2026-12-01: a fixed 1s settle raced the render — later chats read
    # the previous pane and got deduped away; live 2026-12-10: the chat
    # ALREADY open from the previous tick never produces a text change,
    # so a change-gated wait timed out on a perfectly-good pane).
    # Accept when the text names the chat AND has stopped changing
    # (settled = freshly switched + rendered, or already open). Matching
    # runs on _norm() text (FE0F selectors differ between the title attr
    # and the rendered header — live 2026-12-10).
    name_n = _norm(chat_name)
    fpat = _fuzzy_pattern(name_n)  # emoji-image fallback (header shows only
    text = None                    # the name's text characters)
    raw_text = None                # un-normalized page text (FE0F intact)
    prev = None
    for _ in range(8):
        time.sleep(1)
        raw = agent.content(session, tab)
        candidate = raw.get("text", "") if isinstance(raw, dict) else str(raw)
        candidate_n = _norm(candidate)
        named = name_n in candidate_n or (fpat is not None
                                          and fpat.search(candidate_n))
        if named and candidate_n == prev:
            text = candidate_n
            raw_text = candidate
            break
        prev = candidate_n
    if text is None:
        return [], False  # pane never settled on this chat
    # Pane-open gate (live finding 2026-12-17, the degraded --chat tick):
    # the synthetic click returns ok:True but CANNOT open the pane
    # (sessions#28) — the chat list alone "names" the chat, the slice
    # lands on the LIST ROW, and neighbor chats' previews parse as
    # messages wearing the clicked chat's jid (7 junk facts minted
    # before this gate). The pane body testid is the structural
    # "a conversation is open" check; absent → nothing to scrape.
    # Skip-and-retry beats misattribution. FakeAgents/old shells without
    # the query verb keep the legacy behavior (gate passes).
    try:
        gate = agent.query(session, tab, PANE_BODY_SELECTOR, limit=1)
        if isinstance(gate, dict) and not gate.get("matches"):
            logger.warning(
                "pane never opened for %r (no %s after click) — skipping "
                "chat this tick (synthetic click? pass --real-clicks)",
                chat_name, PANE_BODY_SELECTOR)
            return [], False
    except (BridgeError, AttributeError):
        pass  # query unavailable — pre-gate behavior
    scan_chat.last_pane = text
    # Slice to the message pane: the content verb returns BOTH panes, and
    # the chat list's preview rows parse as messages (live finding: every
    # chat inherited 1069_Voyage's latest via its list preview). The pane
    # header repeats the open chat's name AFTER the list — cut there.
    # Attribution guard (12-05 loading-mis-scrape: 7 messages were stored
    # under a "Loading…" channel — the clicked row's name was the
    # mid-switch placeholder, the header never rendered it, rfind missed,
    # and the UNSLICED content (chat list included) parsed as messages:
    # three real pane rows (hash-exact twins were ingested correctly by
    # the next tick) plus four chat-list rows (timestamp + preview)
    # wearing message shapes). When the header never names the clicked
    # chat, the pane is stale/foreign/still-loading — parse nothing:
    # visible failure beats silent misattribution; the next tick retries.
    header_idx = _pane_header_idx(text, name_n)
    if header_idx < 0:
        # emoji-as-image fallback (live 2026-12-10): the header may render
        # only the name's text characters — match the character skeleton
        pat = _fuzzy_pattern(name_n)
        last = None
        if pat is not None:
            for mo in pat.finditer(text):
                last = mo
        if last is None:
            logger.warning(
                "pane never showed %r after switch — skipping chat this tick "
                "(mid-switch or loading header)", chat_name)
            return [], False
        header_idx = last.start()
        logger.info("pane header matched fuzzily for %r (emoji-image name)",
                    chat_name)
    text = text[header_idx:]
    # RAW pane slice for the structured walk (bodies must keep FE0F etc.;
    # the normalized slice stays the legacy parser's input — byte-for-byte
    # as before this slice). Anchored on the same whole-line header rule
    # with the fuzzy skeleton fallback.
    raw_pane = None
    if raw_text is not None:
        raw_idx = _pane_header_idx(raw_text, name_n)
        if raw_idx < 0:
            rpat = _fuzzy_pattern(name_n)
            rlast = None
            if rpat is not None:
                for mo in rpat.finditer(raw_text):
                    rlast = mo
            raw_idx = rlast.start() if rlast is not None else -1
        if raw_idx >= 0:
            raw_pane = raw_text[raw_idx:]

    # Structured walk first (R9 chain + fallback): per-row records carry
    # the system flag, direction, author block, media nodes and emoji
    # alts the text dump provably loses (probe 2026-12-17). Legacy
    # fallback fires on walk absence (deploy skew), bridge failure,
    # unmounted rows, or unanchorable heads (empty/churn).
    rows = None
    chat_type = None
    if collect_bubble_records is not None and raw_pane:
        try:
            env = collect_bubble_records(agent, session, tab,
                                         pane_text=raw_pane)
        except (BridgeError, AttributeError) as e:
            logger.warning("bubble-record walk failed for %r: %s — legacy "
                           "fallback", chat_name, e)
            env = None
        if env and env.get("ok") and env.get("records"):
            rows = rows_from_bubble_records(env)
            chat_type = env.get("chat_type") or None
            logger.info("structured walk: %d record(s) for %r (chat_type=%s)",
                        len(rows), chat_name, chat_type)
        elif env is not None and not env.get("ok") \
                and env.get("reason") == "no conv-msg rows mounted":
            # the pane body gate passed but zero message rows mounted
            # (empty/new chat, or the pane closed mid-tick) — legacy
            # would only parse chrome; nothing to stage
            logger.warning(
                "structured walk found no message rows for %r — skipping "
                "chat this tick", chat_name)
            return [], False
        elif env is not None:
            logger.info("structured walk empty for %r (%s) — legacy fallback",
                        chat_name, env.get("reason"))
    if rows is None:
        rows = parse_message_pane(text)
    scan_chat.last_chat_type = chat_type
    out: list[StagingMessage] = []
    for r in rows:
        if not staging_eligible(r):
            # ts-only rows are chat-list noise (F3); e2e banners / bare
            # reacted-fragments are pane chrome (drain finding 12-01)
            continue
        m = StagingMessage(
            chat_jid=chat_name,  # v1 identity: display name; v2: real JID
            chat_name=chat_name,
            # R8: the walk's header-subline probe decides group-ness;
            # legacy fallback keeps the v1 default
            chat_type=chat_type or "direct",
            # data-id is live again (probe 2026-12-17) — structured rows
            # carry it; text-land rows stay null
            native_id=r.native_id,
            sender_jid=None,
            sender_name=r.sender or "",
            ts=r.ts,
            edited=r.edited,
            kind=r.kind,
            body=r.body,
            tombstone_of=r.tombstone_of,
            quote_preview=r.quote,
            attachments=r.attachments,  # ATTACH_RE stubs (filename, pages) / structured media stubs — Message facts + File↔Message linking key on these
            system_ts=r.system_ts,  # R7: the row's OWN ts for the dedup key
        )
        m.compute_hash()
        out.append(m)
    if download_attachments and out:
        # arm + click per attachment row (whatsapp-attachment slice)
        try:
            download_chat_attachments(agent, session, tab, chat_name,
                                      max_per_chat=dl_max, pace=dl_pace,
                                      selector=dl_selector,
                                      real_click=dl_real,
                                      capture_wait=dl_capture_wait)
        except (BridgeError, TimeoutError) as e:
            logger.warning("attachment download pass failed for %s: %s",
                           chat_name, e)
    return out, True


scan_chat.real_clicks = False  # --real-clicks flips this in scan()
scan_chat.last_pane = None  # per-tick pane dedup (reset in scan())
scan_chat.last_chat_type = None  # R8: the walk's chat_type per chat (reset in scan())


def _manifest_state(session: str) -> str | None:
    m = SESSIONS_ROOT / session / "session.json"
    try:
        return json.loads(m.read_text(encoding="utf-8")).get("state")
    except (OSError, ValueError):
        return None


def ensure_open(session: str, timeout: float = 30.0) -> bool:
    """Unpark the session if parked; True when WE opened it (park after).

    Uses `terrarium open --background` (issue #3 v3): the window never
    maps, so an opportunistic tick never overlays the operator's work.
    """
    if _manifest_state(session) == "open":
        return False
    subprocess.run(
        ["terrarium", "open", session, "--background"],
        check=True, capture_output=True, timeout=30,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _manifest_state(session) == "open":
            return True
        time.sleep(0.5)
    raise ScanError(f"session '{session}' did not reach state=open within {timeout}s")


def park(session: str) -> None:
    """Park (dehydrate) the session — Variant B: ~zero RAM between ticks."""
    subprocess.run(
        ["terrarium", "close", session], check=False, capture_output=True, timeout=60
    )


SESSION_LABEL = ("WhatsApp ingestion provider (RFC-016) — login lives here; "
                 "provider-only, never cull or grab")


def _ensure_session_label(session: str) -> None:
    """Ownership marking (operator request 2026-12-09): the provider's
    session must be visibly provider-owned in ``terrarium list``/Session
    Manager and must stay ``keep`` (the WhatsApp login lives in this
    profile; it occupies 1 of 4 linked-device slots — culling would drop
    the device and grabbing it races the hourly tick). Best-effort:
    refuses while open (the shell owns the manifest), never raises."""
    manifest = SESSIONS_ROOT / session / "session.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if data.get("keep") is not True:
        logger.warning(
            "session '%s' has keep=%r — the WhatsApp login must live in a "
            "--keep session (RFC-016 §6); it must never be culled",
            session, data.get("keep"))
    if data.get("label") == SESSION_LABEL:
        return
    try:
        subprocess.run(
            ["terrarium", "label", session, SESSION_LABEL],
            check=False, capture_output=True, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        logger.warning("session label ensure failed: %s", e)


def wait_for_state(agent: BridgeAgent, session: str, tab: int, timeout: float = 90.0) -> str:
    """Poll until the DOM classifies (page load after unpark); 'unknown' on timeout.

    dom_state raises ScanError on 'unknown' (mid-load text matches no
    signature) — that is a retry condition here, not a flag (live tick
    2026-12-01: the first post-unpark classification aborted the scan).

    If the restored tab stays ``loading: true`` after unpark, kick it once
    with ``navigate("https://web.whatsapp.com/")``.
    """
    start = time.time()
    deadline = start + timeout
    kicked = False
    while time.time() < deadline:
        try:
            return dom_state(agent, session, tab)  # login / connecting / ready
        except (BridgeError, ScanError):
            pass  # page still loading / executeJS not ready yet
        if not kicked and (time.time() - start) >= 15.0:
            try:
                tabs = agent.tabs(session)
                t = next((x for x in tabs.get("tabs", []) if x.get("id") == tab), None)
                if t and t.get("loading"):
                    logger.info("tab %s still loading after 15s; kicking navigate", tab)
                    agent.navigate(session, tab, "https://web.whatsapp.com/")
                    kicked = True
            except (BridgeError, AttributeError):
                pass
        time.sleep(2)
    return "unknown"


def _wait_for_tab(agent: BridgeAgent, session: str, timeout: float = 20.0) -> int:
    """Find the WhatsApp tab after unpark (tab ids renumber across opens).

    Self-heal (2026-12-10 incident): a daemon restart left the saved tab
    set pointing at an unrelated page — no WhatsApp tab ever appeared and
    every tick skip-and-flagged for hours. When a rehydrated session has
    tabs but none is WhatsApp, re-point the first tab at web.whatsapp.com
    once and keep waiting (mirrors wait_for_state's navigate-kick)."""
    deadline = time.time() + timeout
    healed = False
    while time.time() < deadline:
        try:
            tabs = agent.tabs(session)
            tab = next(
                (t["id"] for t in tabs["tabs"] if "whatsapp" in (t.get("url") or "")), None
            )
            if tab is not None:
                return tab
            if not healed and tabs.get("tabs"):
                logger.info("no WhatsApp tab in rehydrated session — navigating one")
                agent.navigate(session, tabs["tabs"][0]["id"],
                               "https://web.whatsapp.com/")
                healed = True
        except (BridgeError, OSError):
            pass  # shell.sock not accepting yet
        time.sleep(1)
    raise ScanError("no WhatsApp tab appeared after unpark")


def discover_chats(agent: BridgeAgent, session: str, tab: int) -> list[str]:
    """Enumerate chat names structurally via the query verb (live-verified).

    Chat-name spans carry a `title` attribute and the `xnpuxes` class
    signature (build-verified 2026-12-01); preview/timestamp spans share
    the pane but not the signature. Returns display names in list order.
    Falls back to snapshot-entry parsing when the signature matches 0
    rows (WhatsApp DOM shift → the fallback's blocklist applies, and the
    parse-noise findings from 12-01 apply to it).
    """
    try:
        r = agent.query(session, tab, "#pane-side span[title]", limit=100,
                        attrs=["title", "class"])
        names: list[str] = []
        seen: set[str] = set()
        for m in r.get("matches", []):
            attrs = m.get("attrs") or {}
            title = (attrs.get("title") or "").strip()
            if not title or title in seen or title in CHAT_FILTERS:
                continue
            if CHAT_NAME_CLASS_SIG in (attrs.get("class") or ""):
                seen.add(title)
                names.append(title)
        if names:
            return names
    except BridgeError:
        pass  # fall through to the snapshot fallback
    snapshot = agent.snapshot(session, tab)
    return [row["name"] for row in chat_rows_from_snapshot(snapshot)]


def discover_all_chats(agent: BridgeAgent, session: str, tab: int, *,
                       step_ratio: float = 0.75, max_steps: int = 200,
                       pause: float = 0.25,
                       with_previews: bool = False) -> "list[ChatEntry] | list[str]":
    """Scroll the virtualized `#pane-side` chat list top→bottom to collect all
    chat names in order.

    WhatsApp Web virtualizes `#pane-side` to ~19–23 rendered rows using CSS
    transforms; pure-JS ``scroll`` (unmapped-safe in ``--background`` sessions)
    steps ``scrollTop`` down and merges ``discover_chats()`` at each viewport.
    Gracefully falls back to a single ``discover_chats()`` pass when the shell
    lacks the ``scroll`` verb (<0.1.0-25).

    ``with_previews`` (drain-watermark policy) additionally captures each
    row's observed state (preview, ts label, unread badge) at every
    viewport, via the ``content`` text + ``parse_chat_list`` — the list
    rows provably render there (12-01 finding: they leaked into pane
    parses). First-seen row state per chat wins; the open-chat pane's
    text parsed after the list can only add never-consulted junk keys
    (real list rows precede it in the text). Returns full
    ``ChatEntry(name, ts, preview, unread)`` in discovery order when
    ``with_previews`` else ``list[str]`` (legacy positional mode: zero
    extra verb calls). A failed capture degrades to empty previews —
    conservative candidates, never a crash.
    """
    scroll_fn = getattr(agent, "scroll", None)
    if scroll_fn is None:
        return _discover_previews(agent, session, tab) if with_previews \
            else discover_chats(agent, session, tab)
    try:
        res = scroll_fn(session, tab, "#pane-side", top=0)
    except BridgeError as e:
        logger.warning("scroll verb unavailable (%s); falling back to viewport discovery", e)
        return _discover_previews(agent, session, tab) if with_previews \
            else discover_chats(agent, session, tab)
    if not isinstance(res, dict) or not res.get("ok", True):
        return _discover_previews(agent, session, tab) if with_previews \
            else discover_chats(agent, session, tab)

    if pause > 0:
        time.sleep(pause)

    ordered: list[str] = []
    seen: set[str] = set()
    rows: dict[str, ChatEntry] = {}

    def _collect() -> None:
        for name in discover_chats(agent, session, tab):
            if name not in seen:
                seen.add(name)
                ordered.append(name)
        if with_previews:
            _capture_previews(agent, session, tab, rows)

    _collect()

    prev_top = float(res.get("scrollTop") or 0)
    client_h = float(res.get("clientHeight") or 600)
    scroll_h = float(res.get("scrollHeight") or 0)
    stalls = 0
    try:
        for _ in range(max_steps):
            if scroll_h and prev_top + client_h >= scroll_h - 2:
                break
            step = max(200, int((client_h or 600) * step_ratio))
            try:
                res = scroll_fn(session, tab, "#pane-side", by=step)
            except BridgeError as e:
                logger.warning("scroll step failed at scrollTop=%s: %s", prev_top, e)
                break
            if not isinstance(res, dict) or not res.get("ok", True):
                break
            if pause > 0:
                time.sleep(pause)
            _collect()
            cur_top = float(res.get("scrollTop") if res.get("scrollTop") is not None else prev_top)
            client_h = float(res.get("clientHeight") or client_h)
            scroll_h = float(res.get("scrollHeight") or scroll_h)
            if cur_top <= prev_top:
                stalls += 1
                if stalls >= 2:
                    break
            else:
                stalls = 0
            prev_top = cur_top
    finally:
        try:
            scroll_fn(session, tab, "#pane-side", top=0)
        except BridgeError:
            pass
    if with_previews:
        return [rows.get(n) or ChatEntry(name=n) for n in ordered]
    return ordered


def _capture_previews(agent: BridgeAgent, session: str, tab: int,
                      rows: dict[str, ChatEntry]) -> None:
    """Merge the current viewport's chat-list ROW STATE into ``rows``
    (first-seen wins — real list rows precede the open-chat pane in the
    content text; whole-row atomicity: preview/ts/unread are ONE observed
    state per chat, never mixed across viewports). Capture rule: preview
    non-empty OR unread badge non-zero — the badge must survive even when
    a bare-document tile yields no text (memogarden#31 R2); a chat absent
    from the map stays absent (bootstrap behavior unchanged). Live note
    (#31): tiles yield junk or nothing (group rows leak the sender line or
    the next row's name), but the ts label DOES render for time-labeled
    rows (live 13:01 tick: ``11:44`` on the tile row itself) — the
    pre-fix dumps showed none because the OLD capture plumbing discarded
    ``ChatEntry.ts``, not because the DOM lacks the line; the captured
    state is still forensic truth of what the row showed.
    BridgeError-swallowing: enrichment degradation must never fail a
    tick."""
    try:
        raw = agent.content(session, tab)
    except BridgeError as e:
        logger.warning("preview capture failed (degrading to empty): %s", e)
        return
    text = raw.get("text", "") if isinstance(raw, dict) else str(raw)
    for e in parse_chat_list(text):
        if e.name in CHAT_FILTERS or e.name in rows:
            continue
        if (e.preview or "").strip() or e.unread > 0:
            rows[e.name] = ChatEntry(name=e.name, ts=e.ts,
                                     preview=(e.preview or "").strip(),
                                     unread=e.unread)


def _discover_previews(agent: BridgeAgent, session: str, tab: int) -> list[ChatEntry]:
    """No-scroll fallback for ``with_previews``: one viewport's names +
    observed row state (the shell predates the scroll verb)."""
    names = discover_chats(agent, session, tab)
    rows: dict[str, ChatEntry] = {}
    _capture_previews(agent, session, tab, rows)
    return [rows.get(n) or ChatEntry(name=n) for n in names]


def _span_present(agent: BridgeAgent, session: str, tab: int, name: str) -> bool:
    """True when the chat's row-name span is mounted in the DOM (the
    virtualized list renders only rows near the scroll position)."""
    try:
        r = agent.query(session, tab,
                        '#pane-side span[title="{}"]'.format(_css_escape(name)),
                        limit=1)
        return bool(r.get("matches"))
    except BridgeError:
        return False


def scroll_to_chat(agent: BridgeAgent, session: str, tab: int, name: str, *,
                   step: int = 450, max_steps: int = 160,
                   pause: float = 0.15) -> bool:
    """Monotonic forward walk of the chat list until ``name``'s row is
    mounted (probe 2026-12-10: after discovery resets the list to top,
    only rows near the scroll position exist in the DOM — a click on an
    unmounted row no-ops and the pane can never switch, which is ALSO the
    real shape of the historical 55/395 coverage ceiling).

    Targets arrive in list order, so walking forward from the current
    position amortizes to ~one list pass per tick. Returns True when the
    span is present (safe to click); False when the walk hit the list
    bottom or the scroll verb failed (the caller fast-fails that chat)."""
    scroll_fn = getattr(agent, "scroll", None)
    if scroll_fn is None:
        return _span_present(agent, session, tab, name)
    if _span_present(agent, session, tab, name):
        return True
    prev_top = -1.0
    stalls = 0
    for _ in range(max_steps):
        try:
            res = scroll_fn(session, tab, "#pane-side", by=step)
        except BridgeError as e:
            logger.warning("scroll_to_chat step failed: %s", e)
            return False
        if not isinstance(res, dict) or not res.get("ok", True):
            return False
        if pause > 0:
            time.sleep(pause)
        if _span_present(agent, session, tab, name):
            return True
        top = float(res.get("scrollTop") or 0)
        if top <= prev_top:
            stalls += 1
            if stalls >= 2:
                return False  # list bottom — row never mounted
        else:
            stalls = 0
        prev_top = top
    return False


def _row_refs(agent: BridgeAgent, session: str, tab: int) -> dict[str, str]:
    """Map chat display name -> a11y snapshot row ref (first line of the
    entry name is the chat name)."""
    snapshot = agent.snapshot(session, tab)
    refs: dict[str, str] = {}
    for e in snapshot.get("entries", []):
        if e.get("tag") != "button":
            continue
        name = (e.get("name") or "").strip()
        if name and name not in CHAT_FILTERS:
            refs.setdefault(name.splitlines()[0].strip(), e["ref"])
    return refs


def scan(session: str, staging_dir: Path, max_chats: int = 50,
         real_clicks: bool = False, download_attachments: bool = False,
         dl_max: int = 5, dl_pace: float = 1.5,
         dl_selector: str | None = None, chat: str | None = None,
         discover_chats_only: bool = False,
         positional_slice: bool = False,
         dl_capture_wait: float = 15.0) -> Path:
    """One tick (RFC-016 §7): unpark → verify → scrape → staging → park.

    Chat selection (operator ruling 2026-12-09, default): per-chat drain
    watermarks — open and drain the first ``max_chats`` chats in list
    order that are UNDRAINED (no watermark), whose observed (preview,
    resolved-ts) hash changed or whose recency-rank position improved
    since the last drain (memogarden#31 R4 — the primary live signal), or
    whose unread badge is non-zero (R2 override). Chats with no updates
    since their last drain are never clicked; a fully-quiet tick stages
    discovery only. Watermarks advance importer-side at staging ack —
    never here (a drain counts only once its facts committed).

    ``--positional-slice`` reverts to the legacy policy (first
    ``max_chats`` names in list order regardless of drain state; no
    preview enrichment, no drain records). ``--chat`` bypasses selection
    entirely and never touches watermarks (manual force-drain stays
    manual).

    Parks ONLY when we opened the session — an operator-held open session
    is used as found and left open.
    """
    agent = BridgeAgent()
    we_opened = ensure_open(session)
    try:
        tab = _wait_for_tab(agent, session)
        state = wait_for_state(agent, session, tab)
        if state == "login":
            raise ScanError("QR screen — run the login flow (RFC-016 §6)")
        if state == "connecting":
            raise ScanError("phone offline / connecting — skip, retry next tick")
        if state == "unknown":
            raise ScanError("DOM never classified after unpark — flag for triage")

        if chat:
            names: list[str] = [chat]
            entries: list[ChatEntry] | None = None
            staged_chats: list[dict] | None = None
            drains: list[dict] | None = None
        else:
            entries = discover_all_chats(
                agent, session, tab, with_previews=not positional_slice)
            if not entries:
                raise ScanError("no chat names discovered — DOM changed? flag for triage")
            if positional_slice:
                names = list(entries)
                # legacy revert: exact old chat-dict shape (no forensics)
                staged_chats = [
                    {"chat_jid": n, "chat_name": n, "chat_type": "direct"}
                    for n in names
                ]
            else:
                names = [e.name for e in entries]
                # watermark path stages the observed row state too (#31 R3)
                staged_chats = [
                    {"chat_jid": e.name, "chat_name": e.name,
                     "chat_type": "direct", "preview": e.preview,
                     "ts": e.ts, "unread": e.unread}
                    for e in entries
                ]
            drains = None if positional_slice else []

        messages: list[StagingMessage] = []
        chat_types: dict[str, str] = {}  # R8: walk chat_type per scanned chat
        scanned_at = dt.datetime.now(dt.UTC).isoformat()
        # #32 D4 (ruling 2026-12-16): make selector death visible. Per-chat
        # 0-row passes are normal (most chats hold no docs) — only a
        # full-tick zero across ≥1 downloaded chat warns, once, at TICK level.
        dl_passes = 0         # chats whose download pass actually ran
        dl_rows_matched = 0   # rows the winning selector matched, summed
        if not discover_chats_only:
            # snapshot row-refs only serve the legacy positional path;
            # the walk path clicks a fresh CSS selector per target
            refs = _row_refs(agent, session, tab) if positional_slice else {}
            scan_chat.real_clicks = real_clicks
            scan_chat.last_pane = None  # per-tick pane dedup
            scan_chat.last_chat_type = None  # R8 per-chat walk result
            if collect_bubble_records is None:
                # live 2026-12-17: the PYTHONPATH skew (sessions branch
                # not merged) silently degraded every tick to the legacy
                # parser — make it visible at WARNING (INFO never shows
                # under systemd's no-logging-config default)
                logger.warning(
                    "structured walk unavailable this tick "
                    "(memogarden_sessions has no bubble_records — sessions "
                    "branch not merged or PYTHONPATH skew?): legacy text "
                    "parser only; system rows/author/emoji/chat_type "
                    "degrade")
            if chat:
                target: list = [chat]
            elif positional_slice:
                target = names[:max_chats]
            else:
                marks = load_watermarks(staging_dir)
                target = select_drain_targets(entries, marks, limit=max_chats)
                if not target:
                    logger.info("drain policy: 0 candidates of %d chats — "
                                "quiet tick, discovery only", len(names))
                # one line per candidate — the WHY is the forensic trail
                # (#31): unread-badge and rank-improvement re-candidations
                # at INFO (they fire despite an equal hash), everything
                # else at DEBUG. No other per-chat INFO noise.
                for t in target:
                    stored = marks.get(t.name) or {}
                    pos = entries.index(t)
                    hash_same = stored.get("preview_hash") == preview_hash(t.preview, t.ts)
                    stored_pos = stored.get("list_pos")
                    if hash_same and t.unread > 0:
                        logger.info("chat %r re-candidated by unread badge (%d)",
                                    t.name, t.unread)
                    elif hash_same and stored_pos is not None and pos < stored_pos:
                        logger.info("chat %r re-candidated by rank improvement "
                                    "(%d → %d)", t.name, stored_pos, pos)
                    else:
                        logger.debug("drain candidate %r: preview=%r ts=%r "
                                     "unread=%d pos=%d",
                                     t.name, t.preview, t.ts, t.unread, pos)
            for item in target:
                name = item if isinstance(item, str) else item.name
                if positional_slice:
                    # legacy revert: exact old behavior — no row walk
                    msgs, ok = scan_chat(agent, session, tab, name, refs.get(name),
                                         download_attachments=download_attachments,
                                         dl_max=dl_max, dl_pace=dl_pace,
                                         dl_selector=dl_selector, dl_real=real_clicks,
                                         dl_capture_wait=dl_capture_wait)
                elif scroll_to_chat(agent, session, tab, name):
                    # fresh CSS click — the walk guarantees the row is
                    # mounted; tick-start snapshot refs go stale as earlier
                    # clicks churn the DOM (live 2026-12-10: top-recency
                    # chats failed every tick on stale refs while the same
                    # chat clicked fine via a fresh CSS selector)
                    msgs, ok = scan_chat(agent, session, tab, name, None,
                                         download_attachments=download_attachments,
                                         dl_max=dl_max, dl_pace=dl_pace,
                                         dl_selector=dl_selector, dl_real=real_clicks,
                                         dl_capture_wait=dl_capture_wait)
                else:
                    logger.warning("row never mounted for %r — skipping chat "
                                   "this tick (list bottom or scroll failure)",
                                   name)
                    msgs, ok = [], False
                messages.extend(msgs)
                ct = getattr(scan_chat, "last_chat_type", None)
                if ct:
                    chat_types[name] = ct
                if download_attachments and msgs:
                    # the pass ran for this chat (download_chat_attachments
                    # resets last_matched at entry, so a pass that died on
                    # a click failure contributes its 0, never a stale count)
                    dl_passes += 1
                    dl_rows_matched += download_chat_attachments.last_matched
                if drains is not None and not isinstance(item, str):
                    drains.append({
                        "chat_jid": name,
                        # hash of the row state observed at SELECTION time —
                        # the state the drain decision was made on (preview
                        # + resolved ts, #31 R1)
                        "preview_hash": preview_hash(item.preview, item.ts),
                        # forensic row state (#31 R3): the next bare-doc
                        # occurrence diagnoses from disk, not by inference
                        "preview": item.preview,
                        "ts_label": item.ts,
                        "unread": item.unread,
                        "list_pos": entries.index(item),
                        "ok": ok,
                        "messages": len(msgs),
                    })
            if not positional_slice and target:
                try:
                    agent.scroll(session, tab, "#pane-side", top=0)
                except (BridgeError, AttributeError):
                    pass
            if download_attachments and dl_passes and dl_rows_matched == 0:
                logger.warning(
                    "download pass matched 0 attachment rows across %d "
                    "scanned chats — selector chain dead? (DOM drift; "
                    "--dl-selector overrides)", dl_passes)
        # R8: the staged chat entities carry the walk's chat_type (a
        # ConversationLog upserted "direct" self-corrects to "group" on
        # the first post-deploy drain of that chat)
        for c in staged_chats or []:
            ct = chat_types.get(c.get("chat_jid"))
            if ct:
                c["chat_type"] = ct
        return write_staging(staging_dir, messages, scanned_at,
                             chats=staged_chats, drains=drains)
    finally:
        if we_opened:
            park(session)
            _ensure_session_label(session)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="whatsapp-scan: one opportunistic sync tick")
    ap.add_argument("--session", default="whatsapp", help="the dedicated session name")
    ap.add_argument(
        "--staging-dir",
        default=str(Path.home() / ".local" / "share" / "memogarden" / "whatsapp-staging"),
    )
    ap.add_argument("--max-chats", type=int, default=50)
    ap.add_argument("--chat", default=None,
                    help="scan only this exact chat display name. The "
                         "pane must actually open: pass --real-clicks "
                         "too (sessions#28 — a synthetic click returns "
                         "ok:True but cannot activate a WhatsApp row; "
                         "the hourly unit runs both flags)")
    ap.add_argument("--discover-chats-only", action="store_true",
                    help="scroll the chat list to stage all chats without "
                         "scraping message panes (fast, zero-popup)")
    ap.add_argument("--positional-slice", action="store_true",
                    help="legacy revert: scrape the first --max-chats chat "
                         "names in list order regardless of drain state "
                         "(default: per-chat drain watermarks, "
                         "undrained-first-50 — RFC-016 §7 amendment "
                         "2026-12-09)")
    ap.add_argument("--real-clicks", action="store_true",
                    help="trusted pointer dispatch for multi-chat scraping — "
                         "WARNING: the window maps on screen per click "
                         "(#27×#28 conflict, sessions issue tracker)")
    ap.add_argument("--download-attachments", action="store_true",
                    help="click each attachment message's download button "
                         "(arming annotate_next_download so files land in "
                         "MemoGarden with wa_chat_jid/wa_message_id)")
    ap.add_argument("--dl-max", type=int, default=5,
                    help="max attachment downloads per chat per tick")
    ap.add_argument("--dl-pace", type=float, default=1.5,
                    help="seconds between attachment download clicks")
    ap.add_argument("--dl-selector", default=None,
                    help="override the download-row CSS selector (DOM drift)")
    args = ap.parse_args(argv)
    try:
        path = scan(args.session, Path(args.staging_dir), max_chats=args.max_chats,
                    real_clicks=args.real_clicks,
                    download_attachments=args.download_attachments,
                    dl_max=args.dl_max, dl_pace=args.dl_pace,
                    dl_selector=args.dl_selector, chat=args.chat,
                    discover_chats_only=args.discover_chats_only,
                    positional_slice=args.positional_slice)
    except ScanError as e:
        print(f"skip-and-flag: {e}", file=sys.stderr)
        return 1
    except (TimeoutError, BridgeError, OSError) as e:
        # A transient bridge timeout (socket recv past the 10s per-verb
        # budget — seen once live 2026-12-04 during a rehydrate under
        # concurrent load) must behave like every other skip-and-flag:
        # exit 1 (SuccessExitStatus on the timer unit), cursor untouched,
        # session parked by scan()'s finally. Without this the traceback
        # crashes out non-1 and systemd marks the unit failed until the
        # next tick. OSError covers the bridge socket vanishing under the
        # process (2026-12-09 daemon restart: 4 ticks of FileNotFoundError
        # tracebacks before this catch existed).
        print(f"skip-and-flag: transient bridge error: {e}", file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "staging": str(path)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
