"""download_chat_attachments (whatsapp-attachment slice): arm → click per
attachment row, with a FakeAgent recording the bridge calls. Covers both
the live-verified two-step preview flow (document-thumb → Download → Close)
and the legacy direct-icon fallback. The shell-side consumption + drain
forwarding are covered in sessions
(tests/test_drain.py::test_download_annotations_forwarded) and custody
unit tests."""

from whatsapp_importer.scan import (
    PREVIEW_CLOSE_SELECTOR,
    PREVIEW_DOWNLOAD_SELECTOR,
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
    {"attrs": {}, "text": "no data-id row"},  # skipped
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
                                      max_per_chat=5, pace=0)
    assert armed == 2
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


def test_preview_wait_timeout_skips_arm_and_closes_overlay():
    a = FakeAgent(LIVE_ROWS[:1], wait_ok=False)
    assert download_chat_attachments(a, "whatsapp", 1, "1069_Voyage", pace=0) == 0
    assert a.armed == []
    assert [t for t, _ in a.clicked] == [
        'div[data-id="3AE11D3F8AFD645EE6D6"] [data-testid="document-thumb"]',
        PREVIEW_CLOSE_SELECTOR,
    ]


def test_legacy_direct_download_fallback():
    a = FakeAgent(LEGACY_ROWS, match_selector='div[data-id]:has([data-icon="download"])')
    armed = download_chat_attachments(a, "whatsapp", 1, "Jane",
                                      max_per_chat=5, pace=0)
    assert armed == 2  # the no-data-id row is skipped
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
                                      max_per_chat=1, pace=0,
                                      selector='div[data-id]:has(.x)')
    assert armed == 1
    assert a.selector == 'div[data-id]:has(.x)'


def test_selector_drift_tries_defaults_then_gives_up_cleanly(mocker=None):
    from memogarden_sessions.bridge_agent import BridgeError

    class DeadBridge(FakeAgent):
        def query(self, session, tab, selector, limit=50, attrs=None, html=False):
            raise BridgeError("selector mismatch")

    b = DeadBridge(LEGACY_ROWS)
    assert download_chat_attachments(b, "whatsapp", 1, "Jane", pace=0) == 0
    assert b.armed == [] and b.clicked == []


def test_real_click_passthrough():
    a = FakeAgent(LIVE_ROWS[:1])
    download_chat_attachments(a, "whatsapp", 1, "Jane", pace=0, real_click=True)
    assert a.clicked[0][1] is True
    assert a.clicked[1][1] is True
    assert a.clicked[2][1] is False  # overlay close stays synthetic
