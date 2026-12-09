"""Drain-watermark policy tests (undrained-first-50, operator ruling
2026-12-09; RFC-016 §7 amendment 2026-12-10).

Pins: preview-hash selection semantics, watermark advance-on-ack
(importer-side single writer), the bundle ``drains`` contract, the dedup
index newest-live-wins fix, the scan()-level policy flow, and the
_wait_for_tab rehydrate self-heal.
"""

import json

import pytest

import whatsapp_importer.scan as scan_mod
from whatsapp_importer.parse import ChatEntry
from whatsapp_importer.staging import (
    WATERMARKS_FILENAME,
    StagingMessage,
    advance_watermarks,
    load_staging_bundle,
    load_watermarks,
    preview_hash,
    select_drain_targets,
    write_staging,
)
from whatsapp_importer.importer import WhatsappImporter


class FakeSoil:
    def __init__(self, items=None):
        self.items = items or []

    def list_items(self, _type=None, limit=10000):
        return [f for f in self.items if getattr(f, "_type", None) == _type]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeFact:
    def __init__(self, uuid, metadata, realized_at="2026-12-01T00:00:00",
                 superseded_by=None, _type="Message"):
        self.uuid = uuid
        self.metadata = metadata
        self.realized_at = realized_at
        self.superseded_by = superseded_by
        self._type = _type

    @property
    def type(self):
        return self._type


def _msg(**kw):
    defaults = dict(
        chat_jid="G", chat_name="G", chat_type="group", native_id=None,
        sender_jid=None, sender_name="Alice", ts="21:14", kind="text",
        body="hello world",
    )
    defaults.update(kw)
    m = StagingMessage(**defaults)
    m.compute_hash()
    return m


# ---------------------------------------------------------------- selection


def test_preview_hash_normalizes_whitespace():
    assert preview_hash("hello  world") == preview_hash("hello\nworld")
    assert preview_hash("hello world") != preview_hash("other")
    assert preview_hash("") == preview_hash(None)
    assert preview_hash("  ") == preview_hash("")


def _entries(*names):
    return [ChatEntry(name=n, preview=f"preview of {n}") for n in names]


def test_select_undrained_first_in_list_order():
    entries = _entries("A", "B", "C", "D", "E")
    marks = {"A": {"preview_hash": preview_hash("preview of A")},
             "D": {"preview_hash": preview_hash("preview of D")}}
    assert [e.name for e in select_drain_targets(entries, marks)] == ["B", "C", "E"]
    # the ruling's "first 50 chats in list order" bound
    assert [e.name for e in select_drain_targets(entries, marks, limit=2)] == ["B", "C"]


def test_select_changed_preview_recandidates():
    entries = _entries("A", "B")
    marks = {
        # same preview as observed → drained, quiet → skip
        "A": {"preview_hash": preview_hash("preview of A")},
        # stored hash no longer matches (new message) → candidate
        "B": {"preview_hash": preview_hash("stale preview")},
    }
    assert [e.name for e in select_drain_targets(entries, marks)] == ["B"]


def test_select_empty_preview_semantics():
    entries = [ChatEntry(name="Quiet", preview=""),
               ChatEntry(name="Recovered", preview="now rendering")]
    # no watermark + empty preview → candidate (bootstrap must reach it)
    assert [e.name for e in select_drain_targets(entries, {})] == ["Quiet", "Recovered"]
    # drained while empty → hash("") matches → stable, no churn
    marks_empty = {"Quiet": {"preview_hash": preview_hash("")}}
    assert [e.name for e in select_drain_targets(entries, marks_empty)] == ["Recovered"]
    # drained with a real preview, extraction now fails → conservative
    marks_real = {"Recovered": {"preview_hash": preview_hash("now rendering")}}
    entries_fail = [ChatEntry(name="Recovered", preview="")]
    assert [e.name for e in select_drain_targets(entries_fail, marks_real)] == ["Recovered"]


# ---------------------------------------------------------------- watermarks


def test_advance_watermarks_merges_ok_only(tmp_path):
    advanced = advance_watermarks(tmp_path, [
        {"chat_jid": "A", "preview_hash": "ha", "ok": True, "messages": 3},
        {"chat_jid": "B", "preview_hash": "hb", "ok": False, "messages": 0},
        {"chat_jid": "Loading…", "preview_hash": "hx", "ok": True, "messages": 0},
        {"chat_jid": "", "preview_hash": "h", "ok": True, "messages": 0},
    ], "2026-12-10T00:00:00")
    assert advanced == 1  # B failed, placeholder + empty names refused
    marks = load_watermarks(tmp_path)
    assert marks == {"A": {"preview_hash": "ha", "drained_at": "2026-12-10T00:00:00"}}


def test_advance_watermarks_no_file_when_nothing_advanced(tmp_path):
    assert advance_watermarks(tmp_path, [{"chat_jid": "B", "ok": False}], "t") == 0
    assert not (tmp_path / WATERMARKS_FILENAME).exists()
    assert load_watermarks(tmp_path) == {}  # missing file = empty marks


def test_load_watermarks_tolerates_corruption(tmp_path):
    (tmp_path / WATERMARKS_FILENAME).write_text("not json{", encoding="utf-8")
    assert load_watermarks(tmp_path) == {}


# ---------------------------------------------------------------- bundle


def test_bundle_roundtrip_with_drains(tmp_path):
    m = _msg()
    drains = [{"chat_jid": "G", "preview_hash": "h", "ok": True, "messages": 1}]
    p = write_staging(tmp_path, [m], "2026-12-10T01:00:00+00:00",
                      chats=[{"chat_jid": "G"}], drains=drains)
    msgs, chats, loaded = load_staging_bundle(p)
    assert len(msgs) == 1
    assert chats == [{"chat_jid": "G"}]
    assert loaded == drains


def test_importer_ack_advances_watermarks(tmp_path):
    d1 = [{"chat_jid": "A", "preview_hash": "ha", "ok": True, "messages": 1}]
    d2 = [{"chat_jid": "B", "preview_hash": "hb", "ok": True, "messages": 1}]
    write_staging(tmp_path, [_msg()], "2026-12-10T01:00:00+00:00", drains=d1)
    write_staging(tmp_path, [_msg(body="second")], "2026-12-10T02:00:00+00:00", drains=d2)
    files = sorted(tmp_path.glob("scan-*.json"))
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: FakeSoil()
    list(imp.sync())
    assert not files[0].exists()  # first file acked on advance
    assert files[1].exists()      # last file acks on the NEXT sync
    marks = load_watermarks(tmp_path)
    assert "A" in marks           # acked bundle's drains advanced
    assert "B" not in marks       # pending bundle's drains not yet


def test_importer_failed_drains_never_advance(tmp_path):
    d = [{"chat_jid": "A", "preview_hash": "ha", "ok": False, "messages": 0}]
    write_staging(tmp_path, [], "2026-12-10T01:00:00+00:00",
                  chats=[{"chat_jid": "A"}], drains=d)
    write_staging(tmp_path, [_msg()], "2026-12-10T02:00:00+00:00")  # forces the ack
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: FakeSoil()
    list(imp.sync())
    assert load_watermarks(tmp_path) == {}  # failed scrape → retried next tick


def test_importer_legacy_bundle_without_drains(tmp_path):
    write_staging(tmp_path, [_msg()], "2026-12-10T01:00:00+00:00")  # pre-policy file
    write_staging(tmp_path, [_msg(body="x")], "2026-12-10T02:00:00+00:00")
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: FakeSoil()
    facts = list(imp.sync())
    assert len([f for f in facts if f.get("type") == "Message"]) == 2
    assert load_watermarks(tmp_path) == {}  # no drain records → no advance


# ---------------------------------------------------------------- dedup index


def test_existing_index_skips_superseded_and_keeps_newest_live():
    imp = WhatsappImporter({"staging_dir": "/tmp", "scope": None})
    key = ["G", "Alice", "21:14", "hello world"]
    oldest = FakeFact("soil_old", {"source": "whatsapp", "heuristic_key": key,
                                   "content_hash": "h1"},
                      realized_at="2026-12-01T09:00:00")
    newest_superseded = FakeFact("soil_sup", {"source": "whatsapp", "heuristic_key": key,
                                              "content_hash": "h2"},
                                 realized_at="2026-12-01T10:00:00",
                                 superseded_by="soil_x")
    newest_live = FakeFact("soil_new", {"source": "whatsapp", "heuristic_key": key,
                                        "content_hash": "h3"},
                           realized_at="2026-12-01T11:00:00")
    # list_items order is realized_at DESC — newest first
    idx = imp._existing_index(FakeSoil([newest_live, newest_superseded, oldest]))
    assert idx[tuple(key)] == ("soil_new", "h3", "2026-12-01T11:00:00")
    # order-independence: an older fact must not overwrite a newer one
    idx = imp._existing_index(FakeSoil([oldest, newest_superseded, newest_live]))
    assert idx[tuple(key)][1] == "h3"


def test_existing_index_superseded_hash_no_longer_poisons():
    """The live 2026-12-10 bug: a stale/superseded twin shared the key with
    a different hash, the index kept it, and the same message re-inserted
    hourly. With the fix, the staged message matches the live newest hash
    and dedups away."""
    key = ["G", "Alice", "21:14", "hello world"]
    poisoned = FakeFact("soil_old", {"source": "whatsapp", "heuristic_key": key,
                                     "content_hash": "deadbeef"},
                        realized_at="2026-12-01T09:00:00", superseded_by="soil_x")
    idx_fixed = WhatsappImporter({"staging_dir": "/tmp", "scope": None}) \
        ._existing_index(FakeSoil([poisoned]))
    assert tuple(key) not in idx_fixed  # only the superseded twin existed


# ---------------------------------------------------------------- scan flow


class PolicyBridge:
    """FakeBridge for scan()-level policy tests: a 1-viewport list whose
    content text carries name/ts/preview rows (the proven chat-list
    grammar), plus a restored open-chat pane after the list."""

    LIST_TEXT = (
        "Unread\n"
        "Archived\n"
        "Chat A\n12:31\nalpha latest\n"
        "Chat B\n11:02\nbravo latest\n"
        "Chat C\nYesterday\ncharlie latest\n"
        "Chat A\n"          # pane header (the restored open chat)
        "10:00\nold pane row\n"
        "Type a message\n"
    )

    def __init__(self):
        self.clicks = 0
        self.content_calls = 0
        self.navigations = []

    def tabs(self, session):
        return {"tabs": [{"id": 1, "url": "https://web.whatsapp.com/"}]}

    def content(self, session, tab):
        self.content_calls += 1
        return {"text": self.LIST_TEXT}

    def scroll(self, session, tab, selector=None, *, top=None, by=None):
        return {"ok": True, "scrollTop": 0, "scrollHeight": 400,
                "clientHeight": 600}

    def query(self, session, tab, selector, limit=100, attrs=None):
        return {"matches": [{"attrs": {"title": n, "class": "xnpuxes"}}
                            for n in ("Chat A", "Chat B", "Chat C")]}

    def snapshot(self, session, tab):
        return {"entries": []}

    def click(self, session, tab, target, real_click=False):
        self.clicks += 1

    def navigate(self, session, tab, url):
        self.navigations.append(url)


@pytest.fixture()
def bridge(monkeypatch):
    b = PolicyBridge()
    monkeypatch.setattr(scan_mod, "BridgeAgent", lambda: b)
    monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    return b


def test_discover_previews_first_seen_and_pane_pollution(bridge):
    entries = scan_mod.discover_all_chats(bridge, "whatsapp", 1, pause=0,
                                          with_previews=True)
    by_name = {e.name: e for e in entries}
    assert set(by_name) == {"Chat A", "Chat B", "Chat C"}
    # list-row previews win over the pane-derived repetition of Chat A
    assert by_name["Chat A"].preview == "alpha latest"
    assert by_name["Chat B"].preview == "bravo latest"


def test_scan_policy_selects_candidates_and_records_drains(tmp_path, bridge,
                                                           monkeypatch):
    scanned = []

    def fake_scan_chat(agent, session, tab, name, ref, **kw):
        scanned.append(name)
        return ([_msg(chat_jid=name, body=f"body {name}")], True)

    monkeypatch.setattr(scan_mod, "scan_chat", fake_scan_chat)
    out = scan_mod.scan("whatsapp", tmp_path, max_chats=2)
    assert scanned == ["Chat A", "Chat B"]  # list order, bounded by max_chats
    msgs, chats, drains = load_staging_bundle(out)
    assert len(msgs) == 2
    assert len(chats) == 3  # ALL discovered chats still staged
    assert [(d["chat_jid"], d["ok"]) for d in drains] == [("Chat A", True),
                                                          ("Chat B", True)]
    assert drains[0]["preview_hash"] == preview_hash("alpha latest")


def test_scan_zero_candidates_is_discovery_only(tmp_path, bridge, monkeypatch):
    # every chat drained with its current preview → zero clicks
    marks = {n: {"preview_hash": preview_hash(p), "drained_at": "t"}
             for n, p in (("Chat A", "alpha latest"), ("Chat B", "bravo latest"),
                          ("Chat C", "charlie latest"))}
    (tmp_path / WATERMARKS_FILENAME).write_text(json.dumps(marks), encoding="utf-8")
    calls = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda *a, **kw: calls.append(kw.get("chat")) or ([], True))
    out = scan_mod.scan("whatsapp", tmp_path)
    assert calls == []
    msgs, chats, drains = load_staging_bundle(out)
    assert msgs == []
    assert len(chats) == 3
    assert drains == []


def test_scan_unchanged_quiet_chat_skipped_but_changed_ones_drained(
        tmp_path, bridge, monkeypatch):
    marks = {"Chat A": {"preview_hash": preview_hash("alpha latest")},
             "Chat B": {"preview_hash": preview_hash("OLD preview")}}
    (tmp_path / WATERMARKS_FILENAME).write_text(json.dumps(marks), encoding="utf-8")
    scanned = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda agent, s, t, name, ref, **kw:
                        scanned.append(name) or ([], True))
    scan_mod.scan("whatsapp", tmp_path)
    # A quiet (hash matches) → skipped; B changed + C undrained → drained
    assert scanned == ["Chat B", "Chat C"]


def test_scan_positional_slice_is_exact_legacy(tmp_path, bridge, monkeypatch):
    content_before = bridge.content_calls
    scanned = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda agent, s, t, name, ref, **kw:
                        scanned.append(name) or ([], True))
    out = scan_mod.scan("whatsapp", tmp_path, max_chats=2, positional_slice=True)
    assert scanned == ["Chat A", "Chat B"]  # first 2 names, watermarks ignored
    msgs, chats, drains = load_staging_bundle(out)
    assert drains == [] and "drains" not in json.loads(out.read_text())
    assert not (tmp_path / WATERMARKS_FILENAME).exists()
    # legacy mode never spends preview-capture content calls
    assert bridge.content_calls == content_before + 1  # dom_state only


def test_scan_chat_bypass_records_no_drains(tmp_path, bridge, monkeypatch):
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda agent, s, t, name, ref, **kw: ([_msg()], True))
    out = scan_mod.scan("whatsapp", tmp_path, chat="Chat C")
    msgs, chats, drains = load_staging_bundle(out)
    assert drains == []
    assert "drains" not in json.loads(out.read_text())
    assert not (tmp_path / WATERMARKS_FILENAME).exists()


def test_scan_failed_scrape_leaves_ok_false(tmp_path, bridge, monkeypatch):
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda agent, s, t, name, ref, **kw: ([], False))
    out = scan_mod.scan("whatsapp", tmp_path, max_chats=2)
    _, _, drains = load_staging_bundle(out)
    assert all(d["ok"] is False for d in drains)
    assert len(drains) == 2


# ---------------------------------------------------------------- tab heal


def test_wait_for_tab_self_heals_wrong_saved_tab(monkeypatch):
    class HealBridge:
        def __init__(self):
            self.navigations = []
            self.urls = ["https://en.wikipedia.org/wiki/Machine_learning"]

        def tabs(self, session):
            url = self.urls[0]
            return {"tabs": [{"id": 7, "url": url}]}

        def navigate(self, session, tab, url):
            self.navigations.append((tab, url))
            self.urls[0] = url  # next poll sees the WhatsApp tab

    b = HealBridge()
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    tab = scan_mod._wait_for_tab(b, "whatsapp", timeout=10)
    assert tab == 7
    assert b.navigations == [(7, "https://web.whatsapp.com/")]
