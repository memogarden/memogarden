"""download_chat_attachments (whatsapp-attachment slice, re-anchored for
memogarden#32): arm → click per attachment row, with a FakeAgent recording
the bridge calls. Covers the selector CHAIN (composite data-id rows first,
conv-msg-testid fallback second, legacy inline icons last — #32 D1 ruling
2026-12-16), identity extraction (data-id attr / conv-msg testid / null),
the capture-wait before the tick may park (#32 D3), and both the
live-verified two-step preview flow (document-thumb → Download → Close)
and the legacy direct-icon fallback. The shell-side consumption + drain
forwarding are covered in sessions
(tests/test_drain.py::test_download_annotations_forwarded) and custody
unit tests; the tick-level zero-row warning rides scan() and is covered in
test_drain_policy.py."""

import logging

import pytest

import whatsapp_importer.scan as scan_mod
from whatsapp_importer.scan import (
    CONV_MSG_THUMB_SELECTOR,
    DOCUMENT_THUMB_SELECTOR,
    PREVIEW_CLOSE_SELECTOR,
    PREVIEW_DOWNLOAD_SELECTOR,
    _row_identity,
    download_chat_attachments,
)


class FakeAgent:
    """Records annotate/click/query/wait_for calls; returns canned query rows."""

    def __init__(self, matches, *, wait_ok=True, match_selector=None):
        self.matches = matches
        self.wait_ok = wait_ok
        self.match_selector = match_selector
        self.armed = []
        self.clicked = []
        self.events = []

    def query(self, session, tab, selector, limit=50, attrs=None, html=False):
        self.selector = selector
        self.limit = limit
        if self.match_selector is not None and selector != self.match_selector:
            return {"matches": [], "count": 0}
        return {"matches": self.matches, "count": len(self.matches)}

    def wait_for(self, session, tab, **kw):
        self.events.append(("wait_for", kw.get("selector")))
        return {"ok": self.wait_ok}

    def annotate_next_download(self, session, tab, annotations):
        self.armed.append(annotations)
        self.events.append(("arm", annotations["wa_message_id"]))
        return {"ok": True, "tab": tab}

    def click(self, session, tab, target, real_click=False):
        self.clicked.append((target, real_click))
        self.events.append(("click", target))
        return {"ok": True}


LIVE_ROWS = [
    {"attrs": {"data-id": "3AE11D3F8AFD645EE6D6"},
     "text": "Alex Chua\nForwarded\nPDF\n20261130_1069_15% Deposit + 30% Commencement.pdf\n1 page•PDF•90 kB\n11:00"},
    {"attrs": {"data-id": "3EB040E4DB63258B5B58AC"},
     "text": "PDF\nID-appliance-reference-sheet.pdf\n3 pages•PDF•190 kB"},
    {"attrs": {}, "text": "no anchor row"},  # skipped: no data-id, no testid
]

# 2026-12-16 live DOM: rows may carry NO data-id — only
# data-testid="conv-msg-<id>" (#32 D1 fallback; id from the testid)
CONV_ROWS = [
    {"attrs": {"data-testid": "conv-msg-3AE11D3F8AFD645EE6D6"},
     "text": "Contact One\nForwarded\nPDF\nLighting Quotation Redacted.pdf\n1 page•PDF•86 kB\n11:44"},
    {"attrs": {}, "text": "no anchor row"},  # skipped
]

LEGACY_ROWS = [
    {"attrs": {"data-id": "false_4915@m.us_AAA"},
     "text": "Invoice Q4.pdf • 2 pages • 14:02"},
    {"attrs": {"data-id": "false_4915@m.us_BBB"},
     "text": "photo.jpg • 15:03"},
    {"attrs": {}, "text": "no data-id row"},  # skipped
]


def test_live_preview_flow_opens_thumb_arms_downloads_and_closes():
    a = FakeAgent(LIVE_ROWS)
    armed = download_chat_attachments(a, "whatsapp", 1, "1069_Voyage",
                                      max_per_chat=5, pace=0, capture_wait=0)
    assert armed == 2
    assert a.selector == DOCUMENT_THUMB_SELECTOR  # chain entry 1 wins
    assert a.armed[0] == {
        "wa_chat_jid": "1069_Voyage",
        "wa_message_id": "3AE11D3F8AFD645EE6D6",
        "filename": "20261130_1069_15% Deposit + 30% Commencement.pdf",
        "row_text": LIVE_ROWS[0]["text"][:120],
    }
    assert a.armed[1]["filename"] == "ID-appliance-reference-sheet.pdf"
    # Sequence per row: click thumb → wait Download → arm → click Download → click Close
    assert a.events[:5] == [
        ("click", 'div[data-id="3AE11D3F8AFD645EE6D6"] [data-testid="document-thumb"]'),
        ("wait_for", PREVIEW_DOWNLOAD_SELECTOR),
        ("arm", "3AE11D3F8AFD645EE6D6"),
        ("click", PREVIEW_DOWNLOAD_SELECTOR),
        ("click", PREVIEW_CLOSE_SELECTOR),
    ]


def test_conv_msg_fallback_engages_when_primary_misses():
    # #32 D1: the 2026-12-16 DOM renders bare-hex rows with NO data-id —
    # the chain walks past the primary (0 matches) to the conv-msg
    # selector; identity comes from the testid, the thumb target from the
    # row's own testid anchor
    a = FakeAgent(CONV_ROWS, match_selector=CONV_MSG_THUMB_SELECTOR)
    armed = download_chat_attachments(a, "whatsapp", 1, "1069_Voyage",
                                      max_per_chat=5, pace=0, capture_wait=0)
    assert armed == 1
    assert a.selector == CONV_MSG_THUMB_SELECTOR
    assert a.armed[0]["wa_message_id"] == "3AE11D3F8AFD645EE6D6"
    assert a.events[0] == (
        "click",
        'div[data-testid="conv-msg-3AE11D3F8AFD645EE6D6"] '
        '[data-testid="document-thumb"]')
    assert a.events[3] == ("click", PREVIEW_DOWNLOAD_SELECTOR)


def test_chain_order_primary_wins_when_it_matches():
    # both selectors would match → the chain stops at entry 1
    class BothMatch(FakeAgent):
        def query(self, session, tab, selector, limit=50, attrs=None, html=False):
            self.selector = selector
            return {"matches": LIVE_ROWS, "count": len(LIVE_ROWS)}

    a = BothMatch([])
    download_chat_attachments(a, "whatsapp", 1, "C", pace=0, capture_wait=0)
    assert a.selector == DOCUMENT_THUMB_SELECTOR
    assert a.clicked[0][0].startswith('div[data-id="3AE11D3F8AFD645EE6D6"]')


def test_row_identity_extraction():
    # data-id attr wins; else the conv-msg testid; else null (key-shape
    # stability — nothing downstream joins on the id)
    assert _row_identity({"attrs": {"data-id": "XYZ"}}) == "XYZ"
    assert _row_identity({"attrs": {"data-testid": "conv-msg-ABC123"}}) == "ABC123"
    assert _row_identity({"attrs": {}}) is None
    assert _row_identity({"attrs": {"data-testid": "conv-msg-"}}) is None
    assert _row_identity({"attrs": {"data-testid": "unrelated"}}) is None
    assert _row_identity({}) is None


def test_row_without_any_anchor_is_skipped():
    a = FakeAgent([{"attrs": {"data-testid": "unrelated"}, "text": "PDF\nx.pdf\nPDF•1 kB"}])
    assert download_chat_attachments(a, "whatsapp", 1, "C", pace=0,
                                     capture_wait=0) == 0
    assert a.armed == [] and a.clicked == []
    # the selector DID match a row — D4's counter sees it (visibility of
    # partial damage is separate from arming)
    assert download_chat_attachments.last_matched == 1


def test_preview_wait_timeout_skips_arm_and_closes_overlay():
    a = FakeAgent(LIVE_ROWS[:1], wait_ok=False)
    assert download_chat_attachments(a, "whatsapp", 1, "1069_Voyage", pace=0,
                                     capture_wait=0) == 0
    assert a.armed == []
    assert [t for t, _ in a.clicked] == [
        'div[data-id="3AE11D3F8AFD645EE6D6"] [data-testid="document-thumb"]',
        PREVIEW_CLOSE_SELECTOR,
    ]


def test_legacy_direct_download_fallback():
    a = FakeAgent(LEGACY_ROWS, match_selector='div[data-id]:has([data-icon="download"])')
    armed = download_chat_attachments(a, "whatsapp", 1, "Jane",
                                      max_per_chat=5, pace=0, capture_wait=0)
    assert armed == 2  # the no-anchor row is skipped
    assert a.armed[0] == {"wa_chat_jid": "Jane",
                          "wa_message_id": "false_4915@m.us_AAA",
                          "filename": "Invoice Q4.pdf",   # ATTACH_RE parsed
                          "row_text": "Invoice Q4.pdf • 2 pages • 14:02"}
    assert a.armed[1]["filename"] == "photo.jpg • 15:03"  # text-head fallback
    assert a.clicked[0][0] == 'div[data-id="false_4915@m.us_AAA"] [data-icon="download"]'
    assert a.armed[1]["wa_message_id"] == "false_4915@m.us_BBB"


def test_max_per_chat_caps_and_selector_passthrough():
    a = FakeAgent(LEGACY_ROWS)
    armed = download_chat_attachments(a, "whatsapp", 1, "Jane",
                                      max_per_chat=1, pace=0, capture_wait=0,
                                      selector='div[data-id]:has(.x)')
    assert armed == 1
    assert a.selector == 'div[data-id]:has(.x)'


def test_selector_drift_tries_defaults_then_gives_up_cleanly(mocker=None):
    from memogarden_sessions.bridge_agent import BridgeError

    class DeadBridge(FakeAgent):
        def query(self, session, tab, selector, limit=50, attrs=None, html=False):
            raise BridgeError("selector mismatch")

    b = DeadBridge(LEGACY_ROWS)
    assert download_chat_attachments(b, "whatsapp", 1, "Jane", pace=0,
                                     capture_wait=0) == 0
    assert b.armed == [] and b.clicked == []
    assert download_chat_attachments.last_matched == 0


def test_real_click_passthrough():
    a = FakeAgent(LIVE_ROWS[:1])
    download_chat_attachments(a, "whatsapp", 1, "Jane", pace=0, capture_wait=0,
                              real_click=True)
    assert a.clicked[0][1] is True
    assert a.clicked[1][1] is True
    assert a.clicked[2][1] is False  # overlay close stays synthetic


# ------------------------------------------------- capture-wait (#32 D3)


@pytest.fixture()
def sessions_root(tmp_path, monkeypatch):
    """Point SESSIONS_ROOT at tmp; the whatsapp session's downloads dir
    starts absent (the live shape between parks)."""
    root = tmp_path / "sessions"
    monkeypatch.setattr(scan_mod, "SESSIONS_ROOT", root)
    return root


def test_capture_wait_proceeds_when_file_appears(sessions_root):
    # the fake click completes the transfer: the file lands in the
    # session's downloads dir the way WA's blob: save would
    dl_dir = sessions_root / "whatsapp" / "downloads"

    class CapturingAgent(FakeAgent):
        def click(self, session, tab, target, real_click=False):
            super().click(session, tab, target, real_click=real_click)
            if target == PREVIEW_DOWNLOAD_SELECTOR:
                dl_dir.mkdir(parents=True, exist_ok=True)
                (dl_dir / "Lighting Quotation Redacted.pdf").write_bytes(b"%PDF-")

    a = CapturingAgent(LIVE_ROWS[:1])
    armed = download_chat_attachments(a, "whatsapp", 1, "C", pace=0,
                                      capture_wait=5.0)
    assert armed == 1  # captured → proceed (no warning path)


def test_capture_wait_warns_and_continues_when_never_appears(
        sessions_root, caplog, monkeypatch):
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)  # spin, don't wait
    a = FakeAgent(LIVE_ROWS[:1])
    with caplog.at_level(logging.WARNING, logger="whatsapp_importer.scan"):
        armed = download_chat_attachments(a, "whatsapp", 1, "C", pace=0,
                                          capture_wait=0.05)
    assert armed == 1  # armed + clicked; the miss never blocks the tick
    assert "not captured within 0.05s" in caplog.text


def test_capture_wait_missing_dir_same_as_missing_file(
        tmp_path, monkeypatch, caplog):
    # SESSIONS_ROOT points at tmp; no downloads dir is ever created —
    # the snapshot reads it as empty and the wait miss takes the same
    # warn-and-continue path
    monkeypatch.setattr(scan_mod, "SESSIONS_ROOT", tmp_path)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    a = FakeAgent(LEGACY_ROWS[:1],
                  match_selector='div[data-id]:has([data-icon="download"])')
    with caplog.at_level(logging.WARNING, logger="whatsapp_importer.scan"):
        armed = download_chat_attachments(a, "whatsapp", 1, "C", pace=0,
                                          capture_wait=0.05)
    assert armed == 1
    assert "not captured within 0.05s" in caplog.text


def test_capture_wait_satisfied_by_any_new_name(sessions_root):
    # WA may re-unique suffixes — ANY new file in the dir satisfies the
    # wait, not just the card filename
    dl_dir = sessions_root / "whatsapp" / "downloads"

    class RenamingAgent(FakeAgent):
        def click(self, session, tab, target, real_click=False):
            super().click(session, tab, target, real_click=real_click)
            if target == PREVIEW_DOWNLOAD_SELECTOR:
                dl_dir.mkdir(parents=True, exist_ok=True)
                (dl_dir / "Lighting Quotation Redacted (1).pdf").write_bytes(b"x")

    a = RenamingAgent(LIVE_ROWS[:1])
    assert download_chat_attachments(a, "whatsapp", 1, "C", pace=0,
                                     capture_wait=5.0) == 1
