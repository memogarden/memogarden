"""Drain-watermark policy tests (undrained-first-50, operator ruling
2026-12-09; RFC-016 §7 amendments 2026-12-10 and 2026-12-16/memogarden#31).

Pins: selection semantics (preview+resolved-ts hash, recency-rank
improvement, unread-badge override), the badge parse fixture (the joined-
lines unread slice), watermark advance-on-ack with forensic row state
(importer-side single writer), the bundle ``drains`` contract, the dedup
index newest-live-wins fix, the scan()-level policy flow, and the
_wait_for_tab rehydrate self-heal.
"""

import json
import logging

import pytest

import whatsapp_importer.scan as scan_mod
from whatsapp_importer.parse import ChatEntry, parse_chat_list
from whatsapp_importer.staging import (
    WATERMARKS_FILENAME,
    StagingMessage,
    advance_watermarks,
    heuristic_key,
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


def test_select_unread_badge_overrides_equal_hash():
    # R2 (#31): an incoming unread message re-candidates the chat even
    # when the (preview, ts) hash matches the watermark — override, not
    # hash-input (our own drain clears the badge; as hash-input that flip
    # would force a second drain per message cycle)
    e_read = ChatEntry(name="A", ts="12:31", preview="alpha latest", unread=0)
    marks = {"A": {"preview_hash": preview_hash("alpha latest", "12:31"),
                   "drained_at": "t"}}
    assert [x.name for x in select_drain_targets([e_read], marks)] == []
    e_unread = ChatEntry(name="A", ts="12:31", preview="alpha latest", unread=2)
    assert [x.name for x in select_drain_targets([e_unread], marks)] == ["A"]


def test_select_changed_hash_with_zero_unread_still_candidates():
    e = ChatEntry(name="A", ts="13:00", preview="alpha latest", unread=0)
    marks = {"A": {"preview_hash": preview_hash("alpha latest", "12:31")}}
    assert [x.name for x in select_drain_targets([e], marks)] == ["A"]


def test_select_rank_improvement_recandidates():
    # R4 (#31, PRIMARY live signal): the list is recency-ranked — any new
    # message strictly improves the chat's position, so an improved rank
    # re-candidates the chat even with an equal hash
    marks = {"A": {"preview_hash": preview_hash("alpha latest", "12:31"),
                   "list_pos": 3}}
    higher = ChatEntry(name="A", ts="12:31", preview="alpha latest")
    assert [x.name for x in select_drain_targets([higher], marks)] == ["A"]  # 0 < 3


def test_select_equal_or_worse_rank_with_equal_hash_skips():
    marks = {"A": {"preview_hash": preview_hash("alpha latest", "12:31"),
                   "list_pos": 0}}
    e = ChatEntry(name="A", ts="12:31", preview="alpha latest")
    assert [x.name for x in select_drain_targets([e], marks)] == []  # 0 == 0
    # rank WORSE (a chat above was drained... or the chat sank): skip —
    # only improvement signals a new message
    marks_deep = {"A": {"preview_hash": preview_hash("alpha latest", "12:31"),
                        "list_pos": 0}}
    deeper = [ChatEntry(name="Z", preview="z"), e]  # A now at pos 1
    assert [x.name for x in select_drain_targets(deeper, marks_deep)] == ["Z"]


def test_select_without_stored_rank_equal_hash_skips():
    # bootstrap until the first drain seeds list_pos (the one-time
    # hash-format migration pass seeds it for every chat)
    e = ChatEntry(name="A", ts="12:31", preview="alpha latest")
    marks = {"A": {"preview_hash": preview_hash("alpha latest", "12:31")}}
    assert [x.name for x in select_drain_targets([e], marks)] == []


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


def test_advance_watermarks_persists_forensic_fields(tmp_path):
    # R3 (#31): the observed row state persists beside the hash — the next
    # bare-doc occurrence diagnoses from disk, not by inference. Legacy
    # drains (pre-#31) lack the fields → omitted, never null.
    advanced = advance_watermarks(tmp_path, [
        {"chat_jid": "A", "preview_hash": "ha", "ok": True, "messages": 1,
         "preview": "alpha latest", "ts_label": "12:31", "unread": 2,
         "list_pos": 0},
        {"chat_jid": "B", "preview_hash": "hb", "ok": True, "messages": 0},
    ], "2026-12-16T00:00:00")
    assert advanced == 2
    marks = load_watermarks(tmp_path)
    assert marks["A"] == {"preview_hash": "ha", "drained_at": "2026-12-16T00:00:00",
                          "preview": "alpha latest", "ts_label": "12:31",
                          "unread": 2, "list_pos": 0}
    assert marks["B"] == {"preview_hash": "hb", "drained_at": "2026-12-16T00:00:00"}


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


def test_inrun_index_dedups_across_bundles_in_one_sync(tmp_path):
    """Live 2026-12-10 hole: one sync drained TWO bundles carrying the
    same message; the db index is built at sync start, and the post-
    supersede update kept the OLD uuid — the second bundle re-inserted
    the message (2 live twins). Same hash in bundle 2 → skip; different
    hash → supersede the in-run fact."""
    m1 = _msg()                                   # bundle 1: inserts
    m2 = _msg()                                   # bundle 2: same content → skip
    m3 = _msg(body="hello world — edited")        # bundle 2: changed → supersede
    write_staging(tmp_path, [m1], "2026-12-10T01:00:00+00:00")
    write_staging(tmp_path, [m2, m3], "2026-12-10T02:00:00+00:00")
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: FakeSoil()
    facts = list(imp.sync())
    inserts = [f for f in facts if f.get("type") == "Message"]
    assert [f["data"]["body"] for f in inserts] == ["hello world",
                                                    "hello world — edited"]
    # simulate the runtime committing + calling the post-commit hook
    inserts[0]["_uuid"] = "soil_first"
    fact_obj = FakeFact("soil_first", inserts[0]["metadata"])
    imp.create_relations(fact_obj)
    assert imp._inrun_index[tuple(heuristic_key(m1))] == ("soil_first",
                                                          m1.content_hash)
    # a THIRD bundle repeating bundle 1's exact content now skips:
    # imp2 sees bundle 2 (still pending — ack-on-advance) + bundle 3; the
    # m1 twin skips against the db index while unseen m3 re-drains
    write_staging(tmp_path, [m1], "2026-12-10T03:00:00+00:00")
    imp2 = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp2._soil_factory = lambda: FakeSoil([FakeFact(
        "soil_first", {"source": "whatsapp",
                       "heuristic_key": list(heuristic_key(m1)),
                       "content_hash": m1.content_hash})])
    bodies = [f["data"]["body"] for f in imp2.sync()
              if f.get("type") == "Message"]
    assert bodies == ["hello world — edited"]  # m1's twin did NOT re-insert


def test_create_relations_without_sync_is_safe():
    """create_relations may be called on a fresh instance (runtime contract)
    — the in-run index must exist."""
    imp = WhatsappImporter({"staging_dir": "/tmp", "scope": None})
    imp.create_relations(FakeFact("soil_x", {"source": "whatsapp",
                                             "heuristic_key": ["a", "b", "c", "d"],
                                             "content_hash": "h"}))
    assert imp._inrun_index[("a", "b", "c", "d")] == ("soil_x", "h")


# ---------------------------------------------------------------- scan flow


class PolicyBridge:
    """FakeBridge for scan()-level policy tests: a 1-viewport list whose
    content text carries name/ts/preview rows (the proven chat-list
    grammar), plus a restored open-chat pane after the list.

    query() models the virtualized list: a title-specific selector
    (row-presence probe) matches only for known names; the generic
    discovery selector returns the whole roster."""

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

    def __init__(self, names=("Chat A", "Chat B", "Chat C")):
        self.names = tuple(names)
        self.clicks = 0
        self.click_results = []  # None (default ok) or explicit payloads
        self.content_calls = 0
        self.navigations = []
        self.scroll_tops = []

    def tabs(self, session):
        return {"tabs": [{"id": 1, "url": "https://web.whatsapp.com/"}]}

    def content(self, session, tab):
        self.content_calls += 1
        return {"text": self.LIST_TEXT}

    def scroll(self, session, tab, selector=None, *, top=None, by=None):
        top_now = top if top is not None else (self.scroll_tops[-1] + (by or 0)
                                               if self.scroll_tops else (by or 0))
        self.scroll_tops.append(top_now)
        return {"ok": True, "scrollTop": top_now, "scrollHeight": 400,
                "clientHeight": 600}

    def query(self, session, tab, selector, limit=100, attrs=None):
        if 'title="' in (selector or ""):
            # row-presence probe: exact name inside the selector
            name = selector.split('title="', 1)[1].split('"', 1)[0]
            if name in self.names:
                return {"matches": [{"attrs": {"title": name}}]}
            return {"matches": []}
        return {"matches": [{"attrs": {"title": n, "class": "xnpuxes"}}
                            for n in self.names]}

    def snapshot(self, session, tab):
        return {"entries": []}

    def click(self, session, tab, target, real_click=False):
        self.clicks += 1
        if self.click_results:
            return self.click_results.pop(0)
        return None

    def annotate_next_download(self, session, tab, annotations):
        # download-pass support (#32 D4 tests): arm is recorded, no shell
        self.armed = getattr(self, "armed", [])
        self.armed.append(annotations)
        return {"ok": True}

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
    # hash of the full observed row state (preview + resolved ts, #31 R1)
    assert drains[0]["preview_hash"] == preview_hash("alpha latest", "12:31")
    # forensic row state (#31 R3): observed state beside the hash
    assert drains[0]["preview"] == "alpha latest"
    assert drains[0]["ts_label"] == "12:31"
    assert drains[0]["unread"] == 0
    assert drains[0]["list_pos"] == 0  # discovery-order index
    assert drains[1]["list_pos"] == 1


def test_staged_chats_carry_row_state(tmp_path, bridge, monkeypatch):
    # watermark path stages the observed row state beside identity (#31 R3)
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda *a, **kw: ([_msg()], True))
    out = scan_mod.scan("whatsapp", tmp_path, max_chats=1)
    _, chats, _ = load_staging_bundle(out)
    assert chats[0] == {"chat_jid": "Chat A", "chat_name": "Chat A",
                        "chat_type": "direct", "preview": "alpha latest",
                        "ts": "12:31", "unread": 0}


def test_scan_zero_candidates_is_discovery_only(tmp_path, bridge, monkeypatch):
    # every chat drained with its current row state (2-arg hash, no
    # list_pos yet — equal hash + unread 0 skips) → zero clicks
    marks = {n: {"preview_hash": preview_hash(p, ts), "drained_at": "t"}
             for n, p, ts in (("Chat A", "alpha latest", "12:31"),
                              ("Chat B", "bravo latest", "11:02"),
                              ("Chat C", "charlie latest", "Yesterday"))}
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
    marks = {"Chat A": {"preview_hash": preview_hash("alpha latest", "12:31")},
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


# ------------------------------------- download-pass 0-row warning (#32 D4)

# A pane that parses one real message so the download pass actually runs
# (commit-on-ts shape: body line, then its closing ts).
_PANE_LIST_TEXT = (
    "Unread\n"
    "Archived\n"
    "Chat A\n12:31\nalpha latest\n"
    "Chat A\n"                    # pane header (the restored open chat)
    "Today\nhello body\n10:00\n"
    "Type a message\n"
)


def test_download_pass_zero_rows_warns_once_per_tick(tmp_path, bridge,
                                                     caplog):
    # D4 (#32, ruling 2026-12-16): selector death must be VISIBLE — when
    # the pass ran for ≥1 chat and the chain matched 0 rows across all of
    # them, ONE tick-level warning fires (with the scanned-chat count).
    # Per-chat zeros stay normal: most chats hold no docs.
    b = bridge
    b.LIST_TEXT = _PANE_LIST_TEXT
    b.names = ("Chat A",)
    orig_query = b.query

    def dead_download_query(session, tab, selector, limit=100, attrs=None):
        if "document-thumb" in selector or "data-icon" in selector \
                or "ownload" in selector:
            return {"matches": []}
        return orig_query(session, tab, selector, limit=limit, attrs=attrs)

    b.query = dead_download_query
    with caplog.at_level(logging.WARNING, logger="whatsapp_importer.scan"):
        scan_mod.scan("whatsapp", tmp_path, download_attachments=True)
    assert caplog.text.count("matched 0 attachment rows") == 1
    assert "across 1 scanned chats" in caplog.text


def test_download_pass_with_match_no_warning(tmp_path, bridge, caplog):
    # ≥1 row matched anywhere in the tick → no zero-row warning, even
    # though the capture itself may still miss (that's D3's warning)
    b = bridge
    b.LIST_TEXT = _PANE_LIST_TEXT
    b.names = ("Chat A",)
    orig_query = b.query

    def doc_query(session, tab, selector, limit=100, attrs=None):
        if selector == scan_mod.DOCUMENT_THUMB_SELECTOR:
            return {"matches": [{"attrs": {"data-id": "ABC"},
                                 "text": "Doc.pdf\n1 page•PDF•10 kB"}]}
        return orig_query(session, tab, selector, limit=limit, attrs=attrs)

    b.query = doc_query
    with caplog.at_level(logging.WARNING, logger="whatsapp_importer.scan"):
        scan_mod.scan("whatsapp", tmp_path, download_attachments=True,
                      dl_capture_wait=0.05)
    assert "matched 0 attachment rows" not in caplog.text
    # the pass really ran and armed from the data-id anchor
    assert b.armed[0]["wa_message_id"] == "ABC"


# --------------------------------------- row-state capture (#31 R2/R3/R4)

# A chat whose tile yields nothing but carries an unread badge: the badge
# digit line trails the preview row; the empty preview line stays empty.
_BADGE_LIST_TEXT = (
    "Unread\n"
    "Archived\n"
    "Chat A\n12:31\nalpha latest\n"
    "Chat U\n3:44\n\n2\n"          # bare-doc tile: empty preview + badge
    "Chat A\n10:00\nold pane row\n"  # pane header (the restored open chat)
    "Type a message\n"
)


def test_parse_chat_list_captures_unread_badge_lines():
    # #31 ground truth (2026-12-16 live dumps): the unread regex sliced the
    # RAW STRING with LINE indices — no live badge was ever parsed (0/397
    # rows). Joining the consumed lines (+ the trailing badge digit line)
    # parses it.
    text = ("Unread\nArchived\n"
            "Chat B\n11:02\nbravo latest\n3\n"
            "Chat U\n3:44\n\n2\n")
    entries = {e.name: e for e in parse_chat_list(text)}
    assert entries["Chat B"].unread == 3
    assert entries["Chat B"].preview == "bravo latest"
    assert entries["Chat U"].unread == 2
    assert entries["Chat U"].preview == ""  # bare-doc tile yields no text
    assert entries["Chat U"].ts == "3:44"


def test_badge_peek_clamps_impossible_values():
    # the peek reads the first UNCONSUMED line after the row — usually the
    # badge digit, but equally the NEXT ROW'S NAME when that row has no
    # badge. A purely-numeric display name ("2026") would land in the
    # previous row's badge regex; as a badge it makes that chat a
    # PERMANENT candidate via the unread override. WhatsApp renders ≥1000
    # badges as "999+" (not a digit line), so anything beyond 999 is name
    # leakage, not a badge.
    text = ("Unread\nArchived\n"
            "Chat B\n11:02\nbravo latest\n3\n"       # normal badge → 3
            "Chat M\n12:31\nleak preview\n2026\n"    # numeric NAME → 0
            "Chat X\n10:00\nx preview\n999\n")       # boundary badge → 999
    entries = {e.name: e for e in parse_chat_list(text)}
    assert entries["Chat B"].unread == 3
    assert entries["Chat M"].unread == 0
    assert entries["Chat X"].unread == 999
    assert "2026" not in entries  # numeric names are never rows (entry guard)


def test_capture_keeps_badge_without_preview():
    # a row with empty preview + nonzero unread IS captured (R2 needs the
    # badge even when the tile yields no text); empty + badge-less stays
    # absent (bootstrap behavior unchanged)
    class BadgeTextAgent:
        def content(self, session, tab):
            return {"text": _BADGE_LIST_TEXT}

    rows: dict[str, ChatEntry] = {}
    scan_mod._capture_previews(BadgeTextAgent(), "whatsapp", 1, rows)
    assert rows["Chat A"] == ChatEntry(name="Chat A", ts="12:31",
                                       preview="alpha latest", unread=0)
    assert rows["Chat U"] == ChatEntry(name="Chat U", ts="3:44",
                                       preview="", unread=2)
    assert "Type a message" not in rows


def test_discover_all_chats_carries_ts_and_unread(bridge):
    # full row state survives the viewport walk, in discovery order
    bridge.LIST_TEXT = _BADGE_LIST_TEXT
    bridge.names = ("Chat A", "Chat U")
    entries = scan_mod.discover_all_chats(bridge, "whatsapp", 1, pause=0,
                                          with_previews=True)
    by_name = {e.name: e for e in entries}
    assert by_name["Chat A"].ts == "12:31"
    assert by_name["Chat A"].preview == "alpha latest"
    assert by_name["Chat A"].unread == 0
    assert by_name["Chat U"].ts == "3:44"
    assert by_name["Chat U"].preview == ""
    assert by_name["Chat U"].unread == 2


def test_scan_badge_recandidates_despite_equal_hash(tmp_path, monkeypatch,
                                                    caplog):
    b = PolicyBridge(names=("Chat A", "Chat U"))
    b.LIST_TEXT = _BADGE_LIST_TEXT
    monkeypatch.setattr(scan_mod, "BridgeAgent", lambda: b)
    monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    marks = {"Chat A": {"preview_hash": preview_hash("alpha latest", "12:31")},
             "Chat U": {"preview_hash": preview_hash("", "3:44")}}
    (tmp_path / WATERMARKS_FILENAME).write_text(json.dumps(marks), encoding="utf-8")
    scanned = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda agent, s, t, name, ref, **kw:
                        scanned.append(name) or ([_msg(chat_jid=name)], True))
    with caplog.at_level(logging.INFO, logger="whatsapp_importer.scan"):
        out = scan_mod.scan("whatsapp", tmp_path)
    # A: equal hash + unread 0 → quiet; U: equal hash + badge → re-drained
    assert scanned == ["Chat U"]
    assert "re-candidated by unread badge" in caplog.text
    _, _, drains = load_staging_bundle(out)
    assert drains[0]["preview"] == "" and drains[0]["unread"] == 2
    assert drains[0]["ts_label"] == "3:44" and drains[0]["list_pos"] == 1


def test_scan_rank_improvement_recandidates(tmp_path, bridge, monkeypatch,
                                            caplog):
    # Chat B sits at observed pos 1; its watermark claims pos 2 — the list
    # is recency-ranked, so the improvement itself re-candidates it (R4)
    # even with a byte-equal hash (the live bare-doc shape: tiles yield
    # junk that never flips)
    marks = {
        "Chat A": {"preview_hash": preview_hash("alpha latest", "12:31"),
                   "list_pos": 0},
        "Chat B": {"preview_hash": preview_hash("bravo latest", "11:02"),
                   "list_pos": 2},
        "Chat C": {"preview_hash": preview_hash("charlie latest", "Yesterday")},
    }
    (tmp_path / WATERMARKS_FILENAME).write_text(json.dumps(marks), encoding="utf-8")
    scanned = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda agent, s, t, name, ref, **kw:
                        scanned.append(name) or ([], True))
    with caplog.at_level(logging.INFO, logger="whatsapp_importer.scan"):
        scan_mod.scan("whatsapp", tmp_path)
    assert scanned == ["Chat B"]  # A rank-equal; C rank unknown + hash equal
    assert "re-candidated by rank improvement" in caplog.text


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


# ------------------------------------------------- row mounting (12-10)


class VirtualizedBridge:
    """Scrollable list where only rows near the scroll position are
    mounted (probe 2026-12-10). row_height px per chat."""

    def __init__(self, names, row_height=72, client_h=600, scroll_h=4000):
        self.names = list(names)
        self.row_height = row_height
        self.client_h = client_h
        self.scroll_h = scroll_h
        self.scroll_top = 0
        self.scroll_calls = 0

    def scroll(self, session, tab, selector=None, *, top=None, by=None):
        self.scroll_calls += 1
        if top is not None:
            self.scroll_top = float(top)
        elif by is not None:
            self.scroll_top = min(self.scroll_top + float(by),
                                  max(0.0, self.scroll_h - self.client_h))
        return {"ok": True, "scrollTop": self.scroll_top,
                "scrollHeight": self.scroll_h, "clientHeight": self.client_h}

    def query(self, session, tab, selector, limit=100, attrs=None):
        if 'title="' in (selector or ""):
            name = selector.split('title="', 1)[1].split('"', 1)[0]
            if name not in self.names:
                return {"matches": []}
            top_of_row = self.names.index(name) * self.row_height
            if top_of_row >= self.scroll_top and \
                    top_of_row < self.scroll_top + self.client_h:
                return {"matches": [{"attrs": {"title": name}}]}
            return {"matches": []}
        # generic discovery selector: WhatsApp renders the roster spans
        return {"matches": [{"attrs": {"title": n, "class": "xnpuxes"}}
                            for n in self.names]}


def test_scroll_to_chat_walks_until_mounted(monkeypatch):
    b = VirtualizedBridge([f"Chat {i}" for i in range(20)])
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    # 'Chat 10' sits at row 10 (720px) — one 450px step brings it into
    # the mounted window [450, 1050)
    assert scan_mod.scroll_to_chat(b, "whatsapp", 1, "Chat 10") is True
    assert b.scroll_calls >= 1 and b.scroll_top >= 450


def test_scroll_to_chat_bottom_stall_returns_false(monkeypatch):
    b = VirtualizedBridge([f"Chat {i}" for i in range(5)], scroll_h=2000)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    # only 5 chats exist; 'Chat 15' never mounts → walk bottoms out
    assert scan_mod.scroll_to_chat(b, "whatsapp", 1, "Chat 15") is False


def test_scan_chat_click_noop_fast_fails(monkeypatch):
    """click {ok: False} (row not mounted) must NOT burn the 6s pane
    budget — the pane can never switch without a landed click."""

    class NoopAgent:
        def __init__(self):
            self.content_reads = 0

        def click(self, session, tab, target, real_click=False):
            return {"ok": False, "error": "no element matches selector x"}

        def content(self, session, tab):
            self.content_reads += 1
            return {"text": "whatever"}

    monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
    scan_chat = scan_mod.scan_chat
    a = NoopAgent()
    msgs, ok = scan_chat(a, "whatsapp", 1, "Deep Chat")
    assert msgs == [] and ok is False
    assert a.content_reads == 0  # fast-failed before any pane polling


def test_scan_chat_click_bridge_error_isolated(monkeypatch):
    from memogarden_sessions.bridge_agent import BridgeError

    class ErrAgent:
        def click(self, session, tab, target, real_click=False):
            raise BridgeError("socket gone")

    scan_chat = scan_mod.scan_chat
    msgs, ok = scan_chat(ErrAgent(), "whatsapp", 1, "Some Chat")
    assert msgs == [] and ok is False  # isolated, not tick-fatal


def test_scan_walk_failure_records_ok_false(tmp_path, monkeypatch):
    """A candidate whose row never mounts → drains entry ok=False, no
    scan_chat call, tick still succeeds with a bundle."""
    b = PolicyBridge()
    b.names = ("Chat A", "Chat B", "Chat C")
    # make every presence probe miss → scroll_to_chat false for all
    orig_query = b.query

    def dead_query(session, tab, selector, limit=100, attrs=None):
        if 'title="' in (selector or ""):
            return {"matches": []}
        return orig_query(session, tab, selector, limit=limit, attrs=attrs)

    b.query = dead_query
    b.scroll_tops = [0, 0, 0]  # scroll stalls at bottom (scroll_h=400)
    monkeypatch.setattr(scan_mod, "BridgeAgent", lambda: b)
    monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    called = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda *a, **kw: called.append(a[3]) or ([], True))
    out = scan_mod.scan("whatsapp", tmp_path, max_chats=2)
    assert called == []                      # never clicked
    _, _, drains = load_staging_bundle(out)
    assert len(drains) == 2 and all(d["ok"] is False for d in drains)


def test_scan_walk_scrolls_before_click(tmp_path, monkeypatch):
    b = PolicyBridge()
    monkeypatch.setattr(scan_mod, "BridgeAgent", lambda: b)
    monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    scanned = []
    monkeypatch.setattr(scan_mod, "scan_chat",
                        lambda *a, **kw: scanned.append(a[3]) or ([_msg()], True))
    scan_mod.scan("whatsapp", tmp_path, max_chats=2)
    assert scanned == ["Chat A", "Chat B"]  # walked targets were clicked
    assert b.scroll_tops[-1] == 0  # reset to top after the tick


def test_scan_walk_path_clicks_fresh_css_not_stale_refs(tmp_path, monkeypatch):
    """Live 2026-12-10: top-recency chats failed every tick because the
    tick-start snapshot ref was stale by click time. The walk path must
    pass row_ref=None (fresh CSS selector after the walk)."""
    b = PolicyBridge()
    monkeypatch.setattr(scan_mod, "BridgeAgent", lambda: b)
    monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
    monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
    seen_refs = []
    real_scan_chat = scan_mod.scan_chat

    def spy(agent, session, tab, name, ref, **kw):
        seen_refs.append(ref)
        return ([], True)

    monkeypatch.setattr(scan_mod, "scan_chat", spy)
    scan_mod.scan("whatsapp", tmp_path, max_chats=2)
    assert seen_refs == [None, None]  # never the stale snapshot ref
    assert real_scan_chat is not None  # (spy wraps the real one)


def test_norm_strips_variation_selectors():
    # live 2026-12-10: discovered title attr carries U+203C U+FE0F while
    # the rendered header drops the selector — exact match never fired
    assert scan_mod._norm("2626\u203c\ufe0f") == scan_mod._norm("2626\u203c")
    assert "2626\u203c\ufe0f" != "2626\u203c"  # raw strings really differ
    assert scan_mod._norm("Maomao Lim \u2764\ufe0f") == "Maomao Lim \u2764"


def test_scan_chat_header_match_survives_fe0f_delta(monkeypatch):
    """scan_chat must slice on normalized text: pane header renders
    '2626‼' (no FE0F) while the chat name is '2626‼️' (with FE0F)."""

    class Fe0fAgent:
        def __init__(self):
            self.clicks = 0

        def click(self, session, tab, target, real_click=False):
            self.clicks += 1
            return None

        def content(self, session, tab):
            # header WITHOUT the variation selector; name has it
            return {"text": "All\nUnread\n"
                            "2626\u203c\nToday\nNTU Physics 19 Aug lunch\n11:33\n"
                            "Type a message\n"}

    monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
    scan_chat = scan_mod.scan_chat
    agent = Fe0fAgent()
    msgs, ok = scan_chat(agent, "whatsapp", 1, "2626\u203c\ufe0f")
    assert ok is True
    assert len(msgs) == 1
    assert msgs[0].body == "NTU Physics 19 Aug lunch"
    assert msgs[0].chat_jid == "2626\u203c\ufe0f"  # identity keeps the original


def test_scan_chat_accepts_already_open_unchanged_pane(monkeypatch):
    """Live 2026-12-10: the chat open from the previous tick's session
    produces NO text change after its row is clicked — the change-gated
    wait timed out on a perfectly-good pane. Accept a settled pane that
    names the chat even without a change."""

    class StaticAgent:
        def click(self, session, tab, target, real_click=False):
            return None

        def content(self, session, tab):
            return {"text": "All\nUnread\n"          # nav chips
                            "Some Other Chat\n16:47\npreview\n"
                            "Static Chat\n"           # pane header
                            "Today\nNTU Physics 19 Aug lunch\n11:33\n"}

    monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
    scan_chat = scan_mod.scan_chat
    agent = StaticAgent()
    monkeypatch.setattr(scan_chat, "last_pane",
                        "previous pane text", raising=False)
    msgs, ok = scan_chat(agent, "whatsapp", 1, "Static Chat")
    assert ok is True
    assert len(msgs) == 1
    assert msgs[0].body == "NTU Physics 19 Aug lunch"


def test_scan_chat_fuzzy_header_for_emoji_image_names(monkeypatch):
    """Live 2026-12-10: '2626‼️' renders the emoji as an IMAGE — the pane
    header text is just '2626' and the full name NEVER appears. The
    character-skeleton fallback must slice at the header."""

    class EmojiImageAgent:
        def click(self, session, tab, target, real_click=False):
            return None

        def content(self, session, tab):
            # BOTH list row and header render the emoji as an image —
            # only the skeleton '2626' appears anywhere in the text
            return {"text": "All\nUnread\n"
                            "2626\n16:47\nlist preview row\n"
                            "2626\n"                      # header, emoji image
                            "Today\nNTU Physics 19 Aug lunch\n11:33\n"}

    monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
    scan_chat = scan_mod.scan_chat
    msgs, ok = scan_chat(EmojiImageAgent(), "whatsapp", 1, "2626\u203c\ufe0f")
    assert ok is True
    assert len(msgs) == 1
    assert msgs[0].body == "NTU Physics 19 Aug lunch"
    assert msgs[0].chat_jid == "2626\u203c\ufe0f"


def test_scan_chat_never_fuzzy_matches_short_names(monkeypatch):
    """The skeleton fallback needs ≥4 characters — short/placeholder
    names must hard-fail rather than fuzzily match junk."""

    class NoNameAgent:
        def click(self, session, tab, target, real_click=False):
            return None

        def content(self, session, tab):
            return {"text": "All\nUnread\nBob\n21:14\nhi\n"}

    monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
    scan_chat = scan_mod.scan_chat
    msgs, ok = scan_chat(NoNameAgent(), "whatsapp", 1, "Zoe")
    assert ok is False and msgs == []
