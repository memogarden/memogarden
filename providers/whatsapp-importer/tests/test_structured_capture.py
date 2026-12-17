"""Structured bubble-record capture tests (robustness slice 2026-12-17,
brief notes/wa-robustness-brief.md, R1–R9).

Pins, per the verification gates:
- structured path (primary): the REDACTED structure-identical twin of
  the 2026-12-17 "Luca - Gentleness 2027" live probe replays the real
  ``collect_bubble_records`` walk (no live session — canned query
  responses from the probe dumps) end-to-end into the 7-row expected
  fact set (ground truth modulo chrome-strip; the banner row stages
  nothing — STAGING_NOISE_PREFIXES drops it).
- legacy path (R9 fallback): the same pane text through
  ``parse_message_pane`` — system rows separated, author blocks
  consumed anywhere (R3), ts-less commits carry the neighborhood ts
  (R2), CTA chrome stripped, media row still invisible (accepted
  text-land limit), own sender stays unknown (R4 limit).
- R7 system dedup: the actor flip-flop twins (~Name vs +Phone) share
  one heuristic key; the importer supersedes the stale twin.
- chat_type (R8): the walk's header-subline verdict flows onto the
  staged messages and the staged chat entities.
- fallback proof (gate 4): a walk that returns ok/empty yields exactly
  the legacy parser's output.

The fixture file is redacted per the repo rule (structure-identical
twin; the real transcript stays development ground truth, gitignored).
"""

import json
from pathlib import Path

import pytest

from whatsapp_importer.parse import (
    actor_stripped,
    parse_message_pane,
    rows_from_bubble_records,
)
from whatsapp_importer.scan import scan_chat, staging_eligible
from whatsapp_importer.staging import (StagingMessage, heuristic_key,
                                        write_staging)

FIXTURES = Path(__file__).parent / "fixtures"
LUCA = json.loads(
    (FIXTURES / "luca_bubble_records_20261217_redacted.json").read_text(
        encoding="utf-8"))

CHAT = LUCA["chat_name"]


class FakeWalkAgent:
    """Serves the fixture's canned query responses to the real walk:
    row-list selector → row matches; per-row :is() selector → that
    row's structural descendants; subtitle selector → the header."""

    def __init__(self, fixture):
        self.fx = fixture
        self.queries = 0

    def query(self, session, tab, selector, limit=50, attrs=None,
              html=False):
        self.queries += 1
        if selector.startswith('div[data-testid^="conv-msg-"]'):
            return {"matches": self.fx["row_matches"]}
        if selector == '[data-testid="chat-subtitle"]':
            return {"matches": [{"tag": "span",
                                 "text": self.fx["subtitle_text"],
                                 "attrs": {"data-testid": "chat-subtitle"}}]}
        if "conversation-panel-body" in selector:
            # the pane-open gate: these fixtures run with a live pane
            return {"matches": [{"tag": "div"}]}
        if 'conv-msg-' in selector and ":is(" in selector:
            # div[data-testid="conv-msg-<id>"] :is(...)
            wid = selector.split("conv-msg-", 1)[1].split('"')[0]
            return {"matches": self.fx["struct_matches"].get(wid, [])}
        raise AssertionError(f"unexpected selector: {selector}")

    def content(self, session, tab):  # the walk receives pane_text, no fetch
        raise AssertionError("walk must not need content when pane_text given")


@pytest.fixture(scope="module")
def envelope():
    # needs the sessions checkout WITH bubble_records on PYTHONPATH
    # (the runtime recipe; skips under deploy skew)
    pytest.importorskip("memogarden_sessions.bubble_records")
    from memogarden_sessions.bubble_records import collect_bubble_records

    agent = FakeWalkAgent(LUCA)
    env = collect_bubble_records(agent, "whatsapp", 1,
                                 pane_text=LUCA["pane_text"])
    return env


class TestWalkEnvelope:
    def test_walk_ok_and_chat_type_group(self, envelope):
        assert envelope["ok"] is True
        assert envelope["chat_type"] == "group"  # R8: subtitle present

    def test_eight_rows_mounted(self, envelope):
        assert len(envelope["records"]) == 8

    def test_system_flags(self, envelope):
        types = [(r["wa_id"], r["type"], r["subtype"]) for r in
                 envelope["records"]]
        assert types[0][1] == "system"  # created group (fixture-synth)
        assert types[1][1] == "system" and types[1][2] == "system_message"
        assert types[2][1:] == ("system", "sub_group_participant_add_rich")
        assert types[4][1:] == ("system", "linked_group_join")
        assert [t[1] for t in types[5:]] == ["user", "user", "user"]

    def test_system_rows_are_ts_less_at_the_dom(self, envelope):
        # probe: system rows carry NO msg-meta node (records 0,1,2,4)
        assert [envelope["records"][i]["ts_text"]
                for i in (0, 1, 2, 4)] == [None, None, None, None]
        assert envelope["records"][3]["ts_text"] == "15:38"

    def test_direction_and_author(self, envelope):
        text15, join, image, own = envelope["records"][3:7]
        assert (text15["direction"], text15["author"],
                text15["author_phone"]) == ("in", "Contact One",
                                            "+65 9000 0001")
        assert join["direction"] is None  # system rows carry no direction
        assert own["direction"] == "out" and own["author"] is None
        assert image["direction"] == "in"
        assert image["media"] == [{"node": "image-thumb",
                                   "aria_label": "Open picture"}]

    def test_emoji_recovered_from_img_alt(self, envelope):
        # R6: the own row's 🙏 was a double-space hole in the text dump
        own = envelope["records"][6]
        assert own["emoji"] == ["\U0001F64F"]
        assert "\U0001F64F" in own["body"]
        assert "Yes, still correct \U0001F64F No updates" == own["body"]
        # the 15:38 row carries its alt but the hole is at a render
        # position innerText does not preserve — the alt rides the
        # record, the body cannot take it (documented R6 limit)
        assert envelope["records"][3]["emoji"] == ["\U0001F60A"]

    def test_bodies_chrome_stripped(self, envelope):
        card = envelope["records"][2]
        assert card["body"] == ("~Contact One added you to a group in the "
                                "community: Redacted Subgroup 2027")
        assert "As a member" not in card["body"]
        assert "Explore the community" not in card["body"]
        join = envelope["records"][4]
        assert join["body"] == "~Contact Two joined from the community."
        assert "Send message history" not in join["body"]
        banner = envelope["records"][1]
        assert banner["body"].endswith("share them.")
        assert "Learn more" not in banner["body"]

    def test_long_body_survives_past_the_300_char_query_cap(self, envelope):
        body = envelope["records"][3]["body"]
        assert len(body) > 300  # the query verb caps row text at 300
        assert body.endswith("Teacher Redacted One")
        assert body.startswith("Dear Parents,")
        assert "Teacher Redacted Three" in body  # mid-body lines intact

    def test_ts_and_full_ts(self, envelope):
        text15 = envelope["records"][3]
        assert text15["ts_text"] == "15:38"
        assert text15["sent_at_full"] == "[15:38, 16/12/2026] +65 9000 0001: "
        assert envelope["records"][6]["sent_at_full"] == \
            "[16:30, 16/12/2026] JS Redacted: "
        assert envelope["records"][5]["sent_at_full"] is None  # image row


class TestStructuredPath:
    """The structured records → parser mapper → staging rows = the
    7-row ground-truth set (banner stages nothing)."""

    @pytest.fixture()
    def staged(self, envelope):
        rows = rows_from_bubble_records(envelope)
        out = []
        for r in rows:
            if not staging_eligible(r):
                continue
            m = StagingMessage(
                chat_jid=CHAT, chat_name=CHAT, chat_type="group",
                native_id=r.native_id, sender_jid=None,
                sender_name=r.sender or "", ts=r.ts, edited=r.edited,
                kind=r.kind, body=r.body, quote_preview=r.quote,
                attachments=r.attachments, system_ts=r.system_ts,
            )
            m.compute_hash()
            out.append(m)
        return out

    def test_seven_row_expected_set(self, staged):
        assert len(staged) == 7  # 8 records − the staging-dropped banner

    def test_system_rows_never_merge(self, staged):
        systems = [m for m in staged if m.kind == "system"]
        assert len(systems) == 3  # created-group, card, join
        assert all(m.sender_name == "system" for m in systems)

    def test_created_group_row(self, staged):
        first = staged[0]
        assert first.kind == "system"
        assert first.body == ('~Contact One created group '
                              '"Redacted Community Group 2027".')

    def test_card_row_chrome_stripped_ts_less(self, staged):
        card = staged[1]
        assert card.body == ("~Contact One added you to a group in the "
                             "community: Redacted Subgroup 2027")
        assert card.ts is None and card.system_ts is None  # R2: else-null

    def test_join_row_neighborhood_ts(self, staged):
        join = [m for m in staged if "joined from the community" in m.body][0]
        assert join.ts == "15:38"  # R2: neighborhood last-seen ts
        assert join.system_ts is None  # its OWN ts (R7 key) stays None

    def test_image_row_mints_with_stub(self, staged):
        # R5: the row the text dump never saw — structure over silence
        image = [m for m in staged if m.kind == "image"]
        assert len(image) == 1
        assert image[0].ts == "16:26"
        assert image[0].sender_name == "Contact One"
        assert image[0].attachments == [{"node": "image-thumb",
                                         "aria_label": "Open picture"}]
        assert image[0].native_id is not None

    def test_own_row_is_you(self, staged):
        # R4: structured direction flag → sender "You"; emoji recovered
        own = [m for m in staged if m.sender_name == "You"]
        assert len(own) == 1
        assert own[0].body == "Yes, still correct \U0001F64F No updates"
        assert own[0].ts == "16:30"

    def test_last_text_row_clean(self, staged):
        last = staged[-1]
        assert (last.kind, last.sender_name, last.ts) == \
            ("text", "Contact One", "16:31")
        assert last.body == "Redacted message body nine."

    def test_native_ids_flow(self, staged):
        assert all(m.native_id for m in staged)  # data-id is live again


class TestSystemDedupTwins:
    """R7: the actor flip-flop twins collapse onto one key."""

    def _join(self, actor_form):
        body = (f"{actor_form}\n joined from the community. "
                "Send message history")
        m = StagingMessage(
            chat_jid=CHAT, chat_name=CHAT, chat_type="group", native_id="X1",
            sender_jid=None, sender_name="system", ts="15:38", kind="system",
            body=body, system_ts=None)
        m.compute_hash()
        return m

    def test_actor_forms_share_one_key(self):
        name_form = self._join("~Dias Chris")
        phone_form = self._join("+65 9654 7668")
        assert heuristic_key(name_form) == heuristic_key(phone_form)
        assert name_form.content_hash != phone_form.content_hash

    def test_actor_stripped_cuts_to_the_starter(self):
        assert actor_stripped("~Irene created group \"G\".") == \
            'created group "G".'
        assert actor_stripped(
            "+65 9027 1699 added you to a group in the community: X") == \
            "added you to a group in the community: X"

    def test_dated_system_rows_key_on_their_own_ts(self):
        m1 = self._join("~A")
        m1.system_ts = "09:00"
        m2 = self._join("~A")
        m2.system_ts = "11:00"
        assert heuristic_key(m1) != heuristic_key(m2)

    def test_importer_supersedes_the_stale_twin(self, tmp_path):
        # the corpus twins (soil_1f3addcc / soil_7185ad68): two facts for
        # one logical row; the R7 key makes the next capture supersede
        from whatsapp_importer.importer import WhatsappImporter

        from test_importer import FakeFact, FakeSoil

        stale = FakeFact("uuid-stale", {
            "source": "whatsapp", "heuristic_key": list(
                heuristic_key(self._join("+65 9654 7668"))),
            "content_hash": self._join("+65 9654 7668").content_hash,
        })
        imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
        soil = FakeSoil([stale])
        imp._soil_factory = lambda: soil
        write_staging(tmp_path, [self._join("~Dias Chris")], "t")
        facts = list(imp.sync())
        messages = [f for f in facts if f.get("type") == "Message"]
        assert len(messages) == 1
        assert messages[0]["metadata"]["supersedes"] == "uuid-stale"


class TestLegacyFallbackPath:
    """R9: the same pane text through the legacy parser — fixed
    behavior, pinned."""

    @pytest.fixture(scope="class")
    def rows(self):
        return parse_message_pane(LUCA["pane_text"])

    def test_system_rows_separated(self, rows):
        kinds = [r.kind for r in rows]
        # banner is chrome (dropped); card + join become system rows;
        # the image row stays invisible (accepted text-land limit)
        assert kinds == ["system", "text", "system", "text", "text"]

    def test_card_row_chrome_stripped_and_ts_less(self, rows):
        card = rows[0]
        assert card.kind == "system"
        assert "added you to a group in the community" in card.body
        assert "Redacted Subgroup 2027" in card.body
        assert "Explore the community" not in card.body
        # v1 back-stamp semantic: a mid-bubble commit takes the NEXT ts
        # line; the STRUCTURED path keeps R2's neighborhood None instead
        assert card.ts == "15:38"

    def test_author_block_consumed_anywhere(self, rows):
        # R3: the name+phone pair after the card commits as sender chrome
        text15 = rows[1]
        assert text15.sender == "Contact One"
        assert text15.body.startswith("Dear Parents,")
        assert "+65 9000 0001" not in text15.body

    def test_join_row_takes_neighborhood_ts(self, rows):
        join = rows[2]
        assert join.kind == "system"
        assert join.ts == "15:38"  # R2 ts-less commit, neighborhood ts
        assert "Send message history" in join.body  # inline CTA stays in
        # text land (standalone lines only) — pinned fallback fidelity

    def test_image_row_still_invisible(self, rows):
        assert all(r.kind != "image" for r in rows)  # R5 needs structure

    def test_own_row_stays_unknown_sender(self, rows):
        own = [r for r in rows if "Yes, still correct" in r.body]
        assert len(own) == 1
        assert own[0].sender is None  # scan emits "" → "unknown" (R4 limit)
        assert own[0].ts == "16:30"

    def test_ts_less_commit_by_author_block(self):
        # R2/R3 focused: content, then an author block with NO ts between
        # → the buffer commits with the neighborhood ts
        pane = ("Today\nfirst message\n14:00\nsecond message\nContact One\n"
                "+65 9000 0001\nthird body\n16:00\nType a message")
        rows = parse_message_pane(pane)
        assert [(r.body.splitlines()[0], r.ts, r.sender) for r in rows] == [
            ("first message", "14:00", None),
            ("second message", "14:00", None),   # R2 ts-less commit
            ("third body", "16:00", "Contact One"),  # author block consumed
        ]

    def test_strict_phone_guard_keeps_body_phones(self):
        # a bare (96941936) in body text is NOT an author block
        pane = ("Today\nCentre Leader Mrs X (90001936)\nmore text\n"
                "Contact One\n+65 9000 0001\nhello\n21:00\nType a message")
        rows = parse_message_pane(pane)
        bodies = [r.body for r in rows]
        assert any("Centre Leader Mrs X (90001936)" in b for b in bodies)

    def test_welcome_and_divider_commits(self):
        # a group author block bounds the system row; text land merges an
        # OWN message that follows a system row directly (no author line)
        # — the structured path handles that shape (R9 fallback limit)
        pane = ("Today\nWelcome to the community!\nContact One\n"
                "+65 9000 0001\nhello there\n09:00\nType a message")
        rows = parse_message_pane(pane)
        assert [r.kind for r in rows] == ["system", "text"]
        assert rows[0].body == "Welcome to the community!"
        # v1 back-stamp: the commit took the first ts line after it; the
        # STRUCTURED path keeps R2's neighborhood/None semantics instead
        assert rows[0].ts == "09:00"
        assert rows[1].sender == "Contact One"
        assert rows[1].ts == "09:00"


class TestScanChatWiring:
    """scan_chat uses the walk when it yields records and falls back
    cleanly (R9); chat_type rides the staged rows."""

    PAGE = LUCA["pane_text"]

    class SettleAgent(FakeWalkAgent):
        """Adds content/click so scan_chat's settle loop accepts."""

        def __init__(self, fixture, page):
            super().__init__(fixture)
            self.page = page
            self.clicks = 0

        def click(self, session, tab, target, real_click=False):
            self.clicks += 1
            return {"ok": True}

        def content(self, session, tab):
            # list rows + header + pane (header is the LAST name mention)
            return {"text": "Chat List\n16:47\npreview\n" + CHAT + "\n"
                    + self.page}

    @pytest.fixture(autouse=True)
    def _reset(self, monkeypatch):
        monkeypatch.setattr("whatsapp_importer.scan.time.sleep", lambda s: None)
        scan_chat.real_clicks = False
        scan_chat.last_pane = None
        scan_chat.last_chat_type = None
        yield
        scan_chat.last_pane = None
        scan_chat.last_chat_type = None

    def test_structured_path_flows_through_scan_chat(self, monkeypatch):
        pytest.importorskip("memogarden_sessions.bubble_records")
        agent = self.SettleAgent(LUCA, self.PAGE)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert ok is True
        assert len(out) == 7  # 8 records − banner (staging noise)
        assert all(m.chat_type == "group" for m in out)  # R8
        assert scan_chat.last_chat_type == "group"
        assert all(m.native_id for m in out)
        own = [m for m in out if m.sender_name == "You"]
        assert len(own) == 1
        assert own[0].body == "Yes, still correct \U0001F64F No updates"
        systems = [m for m in out if m.kind == "system"]
        assert len(systems) == 3
        assert all(m.sender_name == "system" for m in systems)

    def test_walk_absent_falls_back_to_legacy(self, monkeypatch):
        # deploy skew: the sessions checkout lacks bubble_records
        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            None)
        agent = self.SettleAgent(LUCA, self.PAGE)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert ok is True
        expected = parse_message_pane(
            self.PAGE)  # the normalized slice == PAGE (no FE0F in fixture)
        eligible = [r for r in expected if staging_eligible(r)]
        assert len(out) == len(eligible)
        assert [m.kind for m in out] == [r.kind for r in eligible]
        assert [m.body for m in out] == [r.body for r in eligible]
        assert all(m.chat_type == "direct" for m in out)  # v1 default
        assert all(m.native_id is None for m in out)

    def test_walk_empty_falls_back_to_legacy_gate4(self, monkeypatch):
        # gate 4: a walk that returns ok with zero records (churn) MUST
        # yield exactly the legacy parser's output
        def empty_walk(agent, session, tab, pane_text=None, **kw):
            return {"ok": True, "reason": None, "chat_type": None,
                    "header_subtitle": None, "records": []}

        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            empty_walk)
        agent = self.SettleAgent(LUCA, self.PAGE)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert ok is True
        legacy = [r for r in parse_message_pane(self.PAGE)
                  if staging_eligible(r)]
        assert len(out) == len(legacy)
        assert [(m.kind, m.body, m.ts, m.sender_name) for m in out] == \
            [(r.kind, r.body, r.ts, r.sender or "") for r in legacy]

    def test_walk_bridge_error_falls_back(self, monkeypatch):
        from memogarden_sessions.bridge_agent import BridgeError

        def boom(agent, session, tab, pane_text=None, **kw):
            raise BridgeError("socket gone")

        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            boom)
        agent = self.SettleAgent(LUCA, self.PAGE)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert ok is True
        assert len(out) == 5  # legacy path output (no system dedup loss)
        assert [m.kind for m in out] == ["system", "text", "system",
                                         "text", "text"]

    def test_no_agent_query_support_falls_back(self, monkeypatch):
        # old FakeAgents (and old shells) have no query verb — the walk
        # must degrade to the legacy parser, not crash the tick
        pytest.importorskip("memogarden_sessions.bubble_records")
        class NoQueryAgent:
            def __init__(self, page):
                self.page = page
                self.clicks = 0

            def click(self, session, tab, target, real_click=False):
                self.clicks += 1
                return {"ok": True}

            def content(self, session, tab):
                return {"text": CHAT + "\n" + self.page}

        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            __import__(
                                "memogarden_sessions.bubble_records",
                                fromlist=["collect_bubble_records"]
                            ).collect_bubble_records)
        out, ok = scan_chat(NoQueryAgent(self.PAGE), "whatsapp", 1, CHAT)
        assert ok is True
        assert [m.kind for m in out] == ["system", "text", "system",
                                         "text", "text"]


class TestChatTypeStagedChats:
    """R8 at the scan() level: the walk verdict lands on the staged chat
    entities (a ConversationLog upserted 'direct' self-corrects on the
    first post-deploy drain)."""

    def test_staged_chats_carry_walk_chat_type(self, tmp_path, monkeypatch):
        import whatsapp_importer.scan as scan_mod
        from whatsapp_importer.staging import load_staging_bundle

        from test_drain_policy import PolicyBridge

        bridge = PolicyBridge()

        def fake_scan_chat(agent, session, tab, name, ref, **kw):
            scan_mod.scan_chat.last_chat_type = (
                "group" if name == "Chat A" else None)
            m = StagingMessage(
                chat_jid=name, chat_name=name,
                chat_type="group" if name == "Chat A" else "direct",
                native_id=None, sender_jid=None, sender_name="A", ts="10:00",
                kind="text", body=f"body {name}")
            m.compute_hash()
            return ([m], True)

        monkeypatch.setattr(scan_mod, "BridgeAgent", lambda: bridge)
        monkeypatch.setattr(scan_mod, "ensure_open", lambda session: False)
        monkeypatch.setattr(scan_mod.time, "sleep", lambda s: None)
        monkeypatch.setattr(scan_mod, "scan_chat", fake_scan_chat)
        out = scan_mod.scan("whatsapp", tmp_path, max_chats=2)
        _, chats, _ = load_staging_bundle(out)
        by_name = {c["chat_jid"]: c for c in chats}
        assert by_name["Chat A"]["chat_type"] == "group"   # walk verdict
        assert by_name["Chat B"]["chat_type"] == "direct"  # v1 default
        assert by_name["Chat C"]["chat_type"] == "direct"  # never scanned


LISTTAIL = json.loads(
    (FIXTURES / "listtail_window_20261217_redacted.json").read_text(
        encoding="utf-8"))


class TestListTailWindow:
    """Live 2026-12-17 09:55Z degradation (fixture 2): the --chat tick
    ran WITHOUT --real-clicks, the synthetic click could not open the
    pane (sessions#28), and the chat LIST tail parsed as 7 junk
    messages wearing the clicked chat's jid (bundle scan-…095547:
    native_id/system_ts null, chat_type direct, senders empty — the
    walk module was ALSO absent on the tick's PYTHONPATH). Pins the
    pane-open gate: this window stages NOTHING, in every mode."""

    def _agent(self, pane_open):
        class GateAgent:
            """Serves the list-tail text; the pane-body gate matches
            only when the pane is open (it is not, here)."""

            def __init__(self):
                self.clicks = 0

            def click(self, session, tab, target, real_click=False):
                self.clicks += 1
                return {"ok": True}

            def content(self, session, tab):
                return {"text": "Chat List\n16:47\npreview\n" + CHAT
                        + "\n" + LISTTAIL["list_tail"]}

            def query(self, session, tab, selector, limit=50, attrs=None,
                      html=False):
                if selector == "whatsapp_importer.scan.PANE_BODY_SELECTOR":
                    raise AssertionError("selector passed verbatim")
                if "conversation-panel-body" in selector:
                    return {"matches": [{"tag": "div"}]} if pane_open                         else {"matches": []}
                if selector.startswith('div[data-testid^="conv-msg-"]'):
                    return {"matches": []}
                raise AssertionError(f"unexpected selector {selector!r}")

        return GateAgent()

    @pytest.fixture(autouse=True)
    def _reset(self, monkeypatch):
        monkeypatch.setattr("whatsapp_importer.scan.time.sleep",
                            lambda s: None)
        scan_chat.real_clicks = False
        scan_chat.last_pane = None
        scan_chat.last_chat_type = None
        yield
        scan_chat.last_pane = None
        scan_chat.last_chat_type = None

    def test_pane_gate_skips_list_tail_window(self):
        # walk present, pane closed: skip-and-retry, zero staged rows
        agent = self._agent(pane_open=False)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert (out, ok) == ([], False)
        assert agent.clicks == 1

    def test_pane_gate_independent_of_walk(self, monkeypatch):
        # the gate is a plain BridgeAgent.query — it fires even when the
        # walk module is absent (the live tick's exact skew)
        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            None)
        agent = self._agent(pane_open=False)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert (out, ok) == ([], False)

    def test_pane_open_parses_legacy_when_walk_absent(self, monkeypatch):
        # belt: with the pane OPEN the gate passes and the legacy parser
        # runs exactly as before the slice
        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            None)
        agent = self._agent(pane_open=True)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert ok is True
        assert out  # the list-tail text still parses (fallback fidelity)

    def test_walk_zero_rows_skips_even_with_pane_open(self, monkeypatch):
        # belt: pane body present but zero message rows mounted (empty
        # chat or pane closed mid-walk) → skip, never parse chrome
        def zero_rows(agent, session, tab, pane_text=None, **kw):
            return {"ok": False, "reason": "no conv-msg rows mounted",
                    "chat_type": None, "header_subtitle": None,
                    "records": []}

        monkeypatch.setattr("whatsapp_importer.scan.collect_bubble_records",
                            zero_rows)

        class OpenPaneAgent(self._agent(pane_open=True).__class__):
            pass

        agent = self._agent(pane_open=True)
        out, ok = scan_chat(agent, "whatsapp", 1, CHAT)
        assert (out, ok) == ([], False)

    def test_legacy_junk_characterization(self):
        # WHY the gate exists: the same list-tail text through the
        # legacy parser produces exactly the bundle's junk shapes —
        # empty senders, neighbor authors inside bodies, a system row
        # from a neighbor chat's preview. Pinned as characterization
        # (the gate keeps it out of staging; this documents what a
        # gate regression would mint).
        rows = parse_message_pane(LISTTAIL["list_tail"])
        assert rows, "junk shapes must still parse (fallback fidelity)"
        assert all(r.sender is None for r in rows)
        bodies = [r.body for r in rows]
        shapes = LISTTAIL["junk_shapes"]
        assert shapes["system_welcome"] in bodies
        assert shapes["file_author_bleed"] in bodies
        assert shapes["tombstone_author_bleed"] in bodies
        assert shapes["text_author_bleed"] in bodies
        kinds = {r.kind for r in rows}
        assert "system" in kinds and "file" in kinds \
            and "tombstone" in kinds
