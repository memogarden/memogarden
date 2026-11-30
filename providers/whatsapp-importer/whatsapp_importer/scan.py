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
import sys
from pathlib import Path

from memogarden_sessions.bridge_agent import BridgeAgent

from .parse import parse_chat_list
from .staging import StagingMessage, write_staging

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


def dom_state(agent: BridgeAgent, session: str, tab: int) -> str:
    """Classify the tab: 'login' | 'connecting' | 'ready'."""
    text = agent.content(session, tab)
    if any(sig in text for sig in QR_SIGNATURES):
        return "login"
    if any(sig in text for sig in CONNECTING_SIGNATURES):
        return "connecting"
    if any(sig in text for sig in LOGGEDIN_SIGNATURES):
        return "ready"
    raise ScanError("unknown DOM state — WhatsApp DOM changed? flag for triage")


def scan_chat(agent: BridgeAgent, session: str, tab: int, chat_entry) -> list[StagingMessage]:
    """Click a chat, settle, parse its message pane into staging rows.

    v1: content-parsing with (chat, sender, ts, body-prefix) heuristic keys.
    v2 (sessions#2): the query verb enumerates [data-id] rows — drop-in.
    """
    from .parse import parse_message_pane

    agent.click(session, tab, chat_entry.ref)  # click is a dispatch verb
    content = agent.content(session, tab)
    rows = parse_message_pane(content)
    out: list[StagingMessage] = []
    for r in rows:
        m = StagingMessage(
            chat_jid=chat_entry.chat_jid,
            chat_name=chat_entry.name,
            chat_type=chat_entry.chat_type,
            native_id=None,  # v1: data-id unreachable until sessions#2
            sender_jid=None,
            sender_name=r.sender or "",
            ts=r.ts,
            kind=r.kind,
            body=r.body,
            tombstone_of=r.tombstone_of,
            quote_preview=r.quote,
        )
        m.compute_hash()
        out.append(m)
    return out


def scan(session: str, staging_dir: Path, max_chats: int = 50) -> Path:
    """One tick (RFC-016 §7): unpark → verify → scrape → staging → park."""
    agent = BridgeAgent()
    tabs = agent.tabs(session)
    tab = next((t["id"] for t in tabs["tabs"] if "whatsapp" in (t.get("url") or "")), None)
    if tab is None:
        raise ScanError("no WhatsApp tab in session — rehydrate first")

    state = dom_state(agent, session, tab)
    if state == "login":
        raise ScanError("QR screen — run the login flow (RFC-016 §6)")
    if state == "connecting":
        raise ScanError("phone offline / connecting — skip, retry next tick")

    snapshot = agent.snapshot(session, tab)
    chats = parse_chat_list("\n".join(snapshot.get("text", "").splitlines()))
    if not chats:
        raise ScanError("no chat entries parsed — DOM changed? flag for triage")

    messages: list[StagingMessage] = []
    scanned_at = dt.datetime.now(dt.UTC).isoformat()
    for entry in chats[:max_chats]:
        messages.extend(scan_chat(agent, session, tab, entry))
    return write_staging(staging_dir, messages, scanned_at)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="whatsapp-scan: one opportunistic sync tick")
    ap.add_argument("--session", default="whatsapp", help="the dedicated session name")
    ap.add_argument(
        "--staging-dir",
        default=str(Path.home() / ".local" / "share" / "memogarden" / "whatsapp-staging"),
    )
    ap.add_argument("--max-chats", type=int, default=50)
    args = ap.parse_args(argv)
    try:
        path = scan(args.session, Path(args.staging_dir), max_chats=args.max_chats)
    except ScanError as e:
        print(f"skip-and-flag: {e}", file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "staging": str(path)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
