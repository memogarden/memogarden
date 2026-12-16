"""scan_chat attribution guards (12-05 loading-mis-scrape regression).

Seven messages were stored under a "Loading…" channel on 12-01: the
clicked row's name was the mid-switch placeholder, the conversation
header never rendered it, the old rfind-or-parse-anyway fallback parsed
the UNSLICED content (chat list included) and chat-list rows wore
message shapes — three real pane rows (hash-exact twins were ingested
correctly later) plus four list rows (timestamp + truncated preview)
with no recoverable chat.

scan_chat now (a) refuses placeholder chat names outright, and
(b) refuses to parse when the pane never names the clicked chat —
visible failure beats silent misattribution; the next tick retries.
"""

import pytest

from whatsapp_importer.scan import scan_chat


class FakeAgent:
    """Scripted bridge: click is a no-op, content pops a page queue and
    HOLDS the last page (live reads after exhaustion — the accept-gate
    polls until the text settles, so the last page must persist)."""

    def __init__(self, pages):
        self.pages = list(pages)
        self.current = ""
        self.clicks = 0

    def click(self, session, tab, target, real_click=False):
        self.clicks += 1

    def content(self, session, tab):
        if self.pages:
            self.current = self.pages.pop(0)
        return {"text": self.current}


@pytest.fixture(autouse=True)
def _reset_scan_state(monkeypatch):
    monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
    scan_chat.real_clicks = False
    scan_chat.last_pane = None
    yield
    scan_chat.last_pane = None


PANE_TEXT = (
    "All\nUnread\nGroups\n"                 # nav/filter chips
    "Some Other Chat\n16:47\n+65 8902 3698\n"   # a chat-list row (preview)
    "Doc Chat\n16:47\n161 kB\n"             # another chat-list row
    "2626 official CT chat\n"               # the pane header (last mention)
    "Today\nNTU Physics 19 Aug lunch\n11:33\n"  # commit-on-ts: body, then its closing ts
)


class TestScanChatAttributionGuard:
    def test_placeholder_name_refused_without_click(self):
        agent = FakeAgent([])
        out, ok = scan_chat(agent, "whatsapp", 1, "Loading…")
        assert out == []
        assert ok is False  # scrape failed → watermark must NOT advance
        assert agent.clicks == 0  # refused before any interaction

    def test_header_missing_skips_parse(self):
        # pane text carries a chat-list row but NEVER the clicked chat's
        # name — the old code parsed the unsliced content and the list
        # rows wore message shapes (the 12-01 mis-scrape)
        agent = FakeAgent([
            "All\nUnread\nSome Other Chat\n16:47\n+65 8902 3698\n",
        ])
        out, ok = scan_chat(agent, "whatsapp", 1, "2626 official CT chat")
        assert out == []
        assert ok is False  # retried next tick, watermark untouched
        assert agent.clicks == 1

    def test_header_present_parses_sliced_pane(self):
        agent = FakeAgent([PANE_TEXT])
        out, ok = scan_chat(agent, "whatsapp", 1, "2626 official CT chat")
        assert ok is True
        assert len(out) == 1
        assert out[0].chat_jid == "2626 official CT chat"
        assert out[0].body == "NTU Physics 19 Aug lunch"

    def test_header_missing_after_poll_keeps_polling_then_skips(self):
        # the pane changes on poll 1 (no header yet) and gains the header
        # on poll 3 — the switch wait should ride it out instead of
        # parsing the first changed (stale) text
        agent = FakeAgent([
            "All\nUnread\nSome Other Chat\n16:47\npreview\n",   # poll 1: changed, no header
            "All\nUnread\nSome Other Chat\n16:47\npreview\n",   # poll 2: unchanged → ignored
            "Some Other Chat\n16:47\npreview\n"
            "2626 official CT chat\nToday\nNTU Physics 19 Aug lunch\n11:33\n",  # poll 3: header!
        ])
        out, ok = scan_chat(agent, "whatsapp", 1, "2626 official CT chat")
        assert ok is True
        assert len(out) == 1
        assert out[0].body == "NTU Physics 19 Aug lunch"
