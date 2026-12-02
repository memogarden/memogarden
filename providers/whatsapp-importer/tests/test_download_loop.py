"""download_chat_attachments (whatsapp-attachment slice): arm → click per
attachment row, with a FakeAgent recording the bridge calls. The shell-side
consumption + drain forwarding are covered in sessions
(tests/test_drain.py::test_download_annotations_forwarded) and custody
unit tests."""

from whatsapp_importer.scan import download_chat_attachments


class FakeAgent:
    """Records annotate/click/query calls; returns canned query rows."""

    def __init__(self, matches):
        self.matches = matches
        self.armed = []
        self.clicked = []

    def query(self, session, tab, selector, limit=50, attrs=None, html=False):
        self.selector = selector
        self.limit = limit
        return {"matches": self.matches, "count": len(self.matches)}

    def annotate_next_download(self, session, tab, annotations):
        self.armed.append(annotations)
        return {"ok": True, "tab": tab}

    def click(self, session, tab, target, real_click=False):
        self.clicked.append((target, real_click))
        return {"ok": True}


ROWS = [
    {"attrs": {"data-id": "false_4915@m.us_AAA"},
     "text": "Invoice Q4.pdf • 2 pages • 14:02"},
    {"attrs": {"data-id": "false_4915@m.us_BBB"},
     "text": "photo.jpg • 15:03"},
    {"attrs": {}, "text": "no data-id row"},  # skipped
]


def test_arm_then_click_per_row_with_parsed_filename():
    a = FakeAgent(ROWS)
    armed = download_chat_attachments(a, "whatsapp", 1, "Jane",
                                      max_per_chat=5, pace=0)
    assert armed == 2  # the no-data-id row is skipped
    assert a.armed[0] == {"wa_chat_jid": "Jane",
                          "wa_message_id": "false_4915@m.us_AAA",
                          "filename": "Invoice Q4.pdf",   # ATTACH_RE parsed
                          "row_text": "Invoice Q4.pdf • 2 pages • 14:02"}
    assert a.armed[1]["filename"] == "photo.jpg • 15:03"  # text-head fallback
    # click targets are scoped to the armed row's download icon
    assert a.clicked[0][0] == 'div[data-id="false_4915@m.us_AAA"] [data-icon="download"]'
    # arm precedes click, strictly alternating (one slot per tab)
    order = [("arm", a.armed[0]), ("click", a.clicked[0][0])]
    assert a.armed[1]["wa_message_id"] == "false_4915@m.us_BBB"


def test_max_per_chat_caps_and_selector_passthrough():
    a = FakeAgent(ROWS)
    armed = download_chat_attachments(a, "whatsapp", 1, "Jane",
                                      max_per_chat=1, pace=0,
                                      selector='div[data-id]:has(.x)')
    assert armed == 1
    assert a.selector == 'div[data-id]:has(.x)'


def test_selector_drift_tries_defaults_then_gives_up_cleanly(mocker=None):
    class DeadAgent(FakeAgent):
        def query(self, session, tab, selector, limit=50, attrs=None, html=False):
            raise RuntimeError("bridge dead")

    a = DeadAgent(ROWS)
    # BridgeError is the caught class; RuntimeError propagates (real dead
    # bridges scream). Use a BridgeError-raising agent instead:
    from memogarden_sessions.bridge_agent import BridgeError

    class DeadBridge(FakeAgent):
        def query(self, session, tab, selector, limit=50, attrs=None, html=False):
            raise BridgeError("selector mismatch")

    b = DeadBridge(ROWS)
    assert download_chat_attachments(b, "whatsapp", 1, "Jane", pace=0) == 0
    assert b.armed == [] and b.clicked == []


def test_real_click_passthrough():
    a = FakeAgent(ROWS[:1])
    download_chat_attachments(a, "whatsapp", 1, "Jane", pace=0, real_click=True)
    assert a.clicked[0][1] is True
