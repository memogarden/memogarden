"""Unit tests for Part B: full chat discovery (scroll + staging bundle + chat-only upserts)."""

import json

from memogarden_sessions.bridge_agent import BridgeError

from whatsapp_importer.importer import WhatsappImporter
from whatsapp_importer.parse import CHAT_NAME_CLASS_SIG
from whatsapp_importer.scan import discover_all_chats, discover_chats, scan
from whatsapp_importer.staging import (
    StagingMessage,
    load_staging,
    load_staging_bundle,
    write_staging,
)


class FakeSoil:
    def __init__(self, items=None):
        self.items = items or []

    def list_items(self, _type=None, limit=10000):
        return [f for f in self.items if getattr(f, "_type", None) == _type]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _match(title: str, cls: str = CHAT_NAME_CLASS_SIG) -> dict:
    return {"attrs": {"title": title, "class": cls}}


class ScrollingAgent:
    """Fake BridgeAgent simulating a virtualized #pane-side list across pages."""

    def __init__(self, pages: list[list[str]], *, client_h: int = 600,
                 scroll_h: int = 1600, stall_at: float | None = None):
        self.pages = pages
        self.client_h = client_h
        self.scroll_h = scroll_h
        self.stall_at = stall_at
        self.scroll_top = 0.0
        self.scroll_calls: list[dict] = []

    def scroll(self, session, tab, selector=None, *, top=None, by=None):
        self.scroll_calls.append({"selector": selector, "top": top, "by": by})
        if top is not None:
            self.scroll_top = float(top)
        elif by is not None:
            nxt = min(self.scroll_top + float(by), max(0.0, self.scroll_h - self.client_h))
            if self.stall_at is not None:
                nxt = min(nxt, self.stall_at)
            self.scroll_top = nxt
        return {
            "ok": True,
            "scrollTop": self.scroll_top,
            "scrollHeight": self.scroll_h,
            "clientHeight": self.client_h,
        }

    def query(self, session, tab, selector, limit=100, attrs=None):
        step = max(200, int(self.client_h * 0.75))
        idx = min(int(self.scroll_top // step), len(self.pages) - 1)
        return {"matches": [_match(t) for t in self.pages[idx]]}

    def snapshot(self, session, tab):
        return {"entries": []}


def test_staging_bundle_roundtrip_and_compat(tmp_path):
    m = StagingMessage(
        chat_jid="Alice", chat_name="Alice", chat_type="direct",
        native_id=None, sender_jid=None, sender_name="Alice",
        ts="10:00", kind="text", body="hi",
    )
    m.compute_hash()
    chats = [
        {"chat_jid": "Alice", "chat_name": "Alice", "chat_type": "direct"},
        {"chat_jid": "Bob", "chat_name": "Bob", "chat_type": "direct"},
    ]
    p = write_staging(tmp_path, [m], "2026-12-02T10:00:00+00:00", chats=chats)
    msgs, loaded_chats, drains = load_staging_bundle(p)
    assert len(msgs) == 1
    assert loaded_chats == chats
    assert drains == []  # no drain records in a plain bundle
    # Backward compatibility: load_staging returns messages list
    assert len(load_staging(p)) == 1

    # Older staging file without "chats"/"drains" keys loads cleanly
    p_old = write_staging(tmp_path, [m], "2026-12-02T09:00:00+00:00")
    raw = json.loads(p_old.read_text(encoding="utf-8"))
    assert "chats" not in raw
    msgs2, chats2, drains2 = load_staging_bundle(p_old)
    assert len(msgs2) == 1
    assert chats2 == []
    assert drains2 == []


def test_discover_chats_skips_chat_filters():
    class Agent:
        def query(self, session, tab, selector, limit=100, attrs=None):
            return {
                "matches": [
                    _match("Loading…"),
                    _match("Unread"),
                    _match("Alice"),
                    _match("Preview text", cls="other-class"),
                    _match("Bob"),
                    _match("Alice"),  # duplicate
                ]
            }

    assert discover_chats(Agent(), "whatsapp", 1) == ["Alice", "Bob"]


def test_discover_all_chats_multi_page_dedupe_and_reset():
    # client_h=600 -> step=450; scroll_h=1600 -> stops at scrollTop=1000 (1000+600>=1598)
    pages = [
        ["Chat 1", "Chat 2", "Loading…"],
        ["Chat 2", "Chat 3", "Chat 4"],  # overlaps Chat 2
        ["Chat 4", "Chat 5"],            # overlaps Chat 4
    ]
    agent = ScrollingAgent(pages, client_h=600, scroll_h=1600)
    names = discover_all_chats(agent, "whatsapp", 1, pause=0)
    assert names == ["Chat 1", "Chat 2", "Chat 3", "Chat 4", "Chat 5"]
    # Started at top=0, stepped with by=450, and reset to top=0 at end
    assert agent.scroll_calls[0] == {"selector": "#pane-side", "top": 0, "by": None}
    assert agent.scroll_calls[-1] == {"selector": "#pane-side", "top": 0, "by": None}
    assert any(c["by"] == 450 for c in agent.scroll_calls)


def test_discover_all_chats_stops_on_double_stall():
    pages = [["Chat 1", "Chat 2"], ["Chat 2", "Chat 3"]]
    # Stalls at scrollTop=450 even though scroll_h=5000 never reached
    agent = ScrollingAgent(pages, client_h=600, scroll_h=5000, stall_at=450.0)
    names = discover_all_chats(agent, "whatsapp", 1, pause=0, max_steps=50)
    assert names == ["Chat 1", "Chat 2", "Chat 3"]
    # Initial top=0 + 1 advancing step + 2 stall steps + final top=0 = 5 calls
    assert len(agent.scroll_calls) == 5


def test_discover_all_chats_falls_back_on_bridge_error_or_missing_scroll():
    class OldShellAgent:
        def scroll(self, session, tab, selector=None, *, top=None, by=None):
            raise BridgeError("unknown verb: scroll")

        def query(self, session, tab, selector, limit=100, attrs=None):
            return {"matches": [_match("Viewport A"), _match("Viewport B")]}

    assert discover_all_chats(OldShellAgent(), "whatsapp", 1, pause=0) == [
        "Viewport A",
        "Viewport B",
    ]

    class NoScrollAttrAgent:
        def query(self, session, tab, selector, limit=100, attrs=None):
            return {"matches": [_match("Only Viewport")]}

    assert discover_all_chats(NoScrollAttrAgent(), "whatsapp", 1, pause=0) == [
        "Only Viewport"
    ]


def test_importer_sync_chat_only_upserts_and_filter_exclusion(tmp_path):
    chats = [
        {"chat_jid": "Alpha", "chat_name": "Alpha", "chat_type": "direct"},
        {"chat_jid": "Loading…", "chat_name": "Loading…", "chat_type": "direct"},
        {"chat_jid": "Unread", "chat_name": "Unread", "chat_type": "direct"},
        {"chat_jid": "", "chat_name": "", "chat_type": "direct"},
        {"chat_jid": "Beta", "chat_name": "Beta", "chat_type": "direct"},
    ]
    write_staging(tmp_path, [], "2026-12-02T12:00:00+00:00", chats=chats)

    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: FakeSoil()
    facts = list(imp.sync())

    assert all(f.get("op") == "upsert_entity" for f in facts)
    assert [f["key"]["chat"] for f in facts] == ["Alpha", "Beta"]
    assert all(f["type"] == "ConversationLog" for f in facts)


def test_importer_sync_merges_staged_chats_and_messages_without_duplicates(tmp_path):
    m = StagingMessage(
        chat_jid="GroupA", chat_name="GroupA", chat_type="group",
        native_id=None, sender_jid=None, sender_name="Alice",
        ts="12:00", kind="text", body="hello",
    )
    m.compute_hash()
    chats = [
        {"chat_jid": "GroupA", "chat_name": "GroupA", "chat_type": "direct"},
        {"chat_jid": "QuietChat", "chat_name": "QuietChat", "chat_type": "direct"},
    ]
    write_staging(tmp_path, [m], "2026-12-02T12:05:00+00:00", chats=chats)

    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: FakeSoil()
    facts = list(imp.sync())

    ups = [f for f in facts if f.get("op") == "upsert_entity"]
    assert [u["key"]["chat"] for u in ups] == ["GroupA", "QuietChat"]
    assert ups[0]["data"]["chat_type"] == "group"


def test_scan_discover_chats_only_skips_message_scraping(tmp_path, monkeypatch):
    import whatsapp_importer.scan as scan_mod

    called = {"scan_chat": 0, "snapshot": 0}

    class FakeBridge:
        def tabs(self, session):
            return {"tabs": [{"id": 1, "url": "https://web.whatsapp.com/"}]}

        def content(self, session, tab):
            return {"text": "Unread\nArchived\nChat A"}

        def scroll(self, session, tab, selector=None, *, top=None, by=None):
            return {"ok": True, "scrollTop": 0, "scrollHeight": 400, "clientHeight": 600}

        def query(self, session, tab, selector, limit=100, attrs=None):
            return {"matches": [_match("Chat A"), _match("Chat B")]}

        def snapshot(self, session, tab):
            called["snapshot"] += 1
            return {"entries": []}

    monkeypatch.setattr(scan_mod, "BridgeAgent", FakeBridge)
    monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
    monkeypatch.setattr(
        scan_mod,
        "scan_chat",
        lambda *a, **kw: (called.__setitem__("scan_chat", called["scan_chat"] + 1)
                          or ([], True)),
    )

    out_path = scan("whatsapp", tmp_path, discover_chats_only=True)
    msgs, staged_chats, _drains = load_staging_bundle(out_path)
    assert msgs == []
    # watermark path stages the observed row state (#31): this bridge's
    # content text yields no preview/ts/badge for either chat → empty state
    assert staged_chats == [
        {"chat_jid": "Chat A", "chat_name": "Chat A", "chat_type": "direct",
         "preview": "", "ts": None, "unread": 0},
        {"chat_jid": "Chat B", "chat_name": "Chat B", "chat_type": "direct",
         "preview": "", "ts": None, "unread": 0},
    ]
    assert called["scan_chat"] == 0
    assert called["snapshot"] == 0
