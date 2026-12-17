"""Fixture tests for the v1 content parser + staging records (RFC-016 §9/§10).

Fixtures pin the observed WhatsApp Web text patterns. The pane grammar is
commit-on-ts since the 2026-12-16 whole-page probe (memogarden#32): each
bubble streams [author-name, author-phone, (Forwarded), body-or-card
lines..., closing-ts]. When WhatsApp's DOM changes, these fail first —
that is the v1 contract.
"""

import json
from pathlib import Path

import pytest

from whatsapp_importer.parse import parse_chat_list, parse_message_pane
from whatsapp_importer.scan import staging_eligible
from whatsapp_importer.staging import StagingMessage, heuristic_key, write_staging

FIXTURES = Path(__file__).parent / "fixtures"

# Research-captured message-pane text (direct chat, business account),
# re-seated to the observed commit-on-ts order (author, body, ts).
DIRECT_PANE = """\
Your personal messages are end-to-end encrypted
+65 8906 6612
Today
Messages and calls are end-to-end encrypted. Only people in this chat can read, listen to, or share them. Learn more
Dear Jun Siang, please be advised that your drycleaning order TGH-S818 is ready for collection.
21:06
Type a message
"""

GROUP_PANE = """\
O&K Household
Yesterday
Kiah Miao
:
好的
21:45
Kiah Miao
:
好的
21:50
Friday
Khine Twe Tar Tun
:
Photo
21:30
1069_Voyage Aircon
17/11/2026
+65 9439 0031
:
Mitsubishi Aircon Specs - 506A Serangoon North 4 #13-454.pdf • 2 pages
21:04
Type a message
"""


class TestMessagePane:
    def test_direct_chat_message(self):
        rows = parse_message_pane(DIRECT_PANE)
        assert len(rows) == 1
        row = rows[0]
        assert row.ts == "21:06"
        assert "drycleaning order TGH-S818" in row.body
        assert row.kind == "text"

    def test_date_dividers_do_not_lose_messages(self):
        # pre-#32 the divider RESET the parse context and dropped every
        # bubble between it and the next ts (the lost quotation card).
        # Commit-on-ts: dividers neither open nor close anything — all
        # four bubbles across three dividers survive, ts = closing line.
        rows = parse_message_pane(GROUP_PANE)
        assert len(rows) == 4
        assert all(r.ts in ("21:45", "21:50", "21:30", "21:04") for r in rows)

    def test_group_sender_separator_is_dropped(self):
        # v1 limitation: sender attribution in groups is best-effort — flat
        # text cannot disambiguate "body continuation" from "next sender";
        # only the DOM order can. v2 (sessions#2 query verb) replaces this
        # with data-id-keyed rows. Pin what v1 gets right: bodies and
        # structure parse; senders may bleed.
        rows = parse_message_pane(GROUP_PANE)
        assert any("好的" in r.body for r in rows)
        assert any("Photo" in r.body for r in rows)

    def test_attachment_row(self):
        rows = parse_message_pane(GROUP_PANE)
        attach = [r for r in rows if r.kind == "file"]
        assert len(attach) == 1
        assert attach[0].attachments[0]["filename"].endswith(".pdf")
        assert attach[0].attachments[0]["pages"] == 2

    def test_two_line_live_attachment_row(self):
        """Regression (live DOM 2026-12-02, re-seated to the 2026-12-16
        order): real WhatsApp Web renders document cards across two lines
        with tight bullets `<filename.pdf>\\n1 page•PDF•90 kB`, and the
        card's ts line closes the bubble."""
        live_pane = (
            "1069_Voyage\n"
            "Today\n"
            "Alex Chua\n"
            "+65 9489 1299\n"
            "Forwarded\n"
            "PDF\n"
            "20261130_1069_15% Deposit + 30% Commencement.pdf\n"
            "1 page•PDF•90 kB\n"
            "11:00\n"
            "Budget.xlsx\n"
            "XLSX•45 kB\n"
            "11:01\n"
            "Type a message\n"
        )
        rows = parse_message_pane(live_pane)
        files = [r for r in rows if r.kind == "file"]
        assert len(files) == 2
        assert files[0].attachments == [
            {"filename": "20261130_1069_15% Deposit + 30% Commencement.pdf", "pages": 1}
        ]
        assert files[1].attachments == [{"filename": "Budget.xlsx"}]
        # the card commits on its meta line; the NEXT ts line stamps it
        assert files[0].ts == "11:00" and files[1].ts == "11:01"

    def test_tombstone_row(self):
        rows = parse_message_pane(
            "Today\nYou\nHello?\n21:00\nThis message was deleted\n21:01\nType a message")
        kinds = [r.kind for r in rows]
        assert kinds == ["text", "tombstone"]
        assert rows[1].body == "This message was deleted"
        assert rows[1].ts == "21:01"  # stamped by its closing ts

    def test_compose_placeholder_dropped(self):
        rows = parse_message_pane(DIRECT_PANE)
        assert all(r.body != "Type a message" for r in rows)


class TestCommitOnTsFixture:
    """memogarden#32 D2 acceptance — replay of the REDACTED
    structure-identical twin of the 2026-12-16 14:12 pane dump
    (chat name as in the repo docs; the gitignored real file stays
    development ground truth and its real strings never enter git — the
    two post-card body rows and the accompanying text are dummied per the
    fixture rule; the two document cards kept their meta lines verbatim
    with synthetic filenames)."""

    @pytest.fixture()
    def rows(self):
        text = (FIXTURES / "pane_1069_voyage_20261216_redacted.txt").read_text(
            encoding="utf-8")
        return parse_message_pane(text)

    def test_quotation_card_parses_with_pages(self, rows):
        # the #32 defect: this card sat between the "Today" divider and
        # the next ts line and was dropped entirely
        cards = [r for r in rows if r.kind == "file"
                 and r.attachments
                 and r.attachments[0]["filename"] == "Lighting Quotation Redacted.pdf"]
        assert len(cards) == 1
        assert cards[0].attachments == [
            {"filename": "Lighting Quotation Redacted.pdf", "pages": 1}]
        assert cards[0].ts == "11:44"

    def test_post_card_follow_up_is_its_own_row(self, rows):
        # the text row that followed the quotation card in the real dump
        # (lost pre-#32) — now its own text row sharing the card's ts
        follow = [r for r in rows if r.body == "Redacted message body twelve."]
        assert len(follow) == 1
        assert follow[0].kind == "text"
        assert follow[0].ts == "11:44"

    def test_known_message_ts_is_closing_ts(self, rows):
        # soil_ae551643 ground truth: the accompanying text message
        # carries its closing ts 11:44 (correct pre-#32 only by
        # coincidence of adjacent equal stamps)
        hi = [r for r in rows if r.body == "Redacted message body thirteen."]
        assert len(hi) == 1
        assert hi[0].ts == "11:44"

    def test_mid_window_card_keeps_parsing(self, rows):
        cards = [r for r in rows if r.kind == "file"
                 and r.attachments
                 and r.attachments[0]["filename"] == "Sample Datasheet Redacted.pdf"]
        assert len(cards) == 1
        assert cards[0].attachments == [
            {"filename": "Sample Datasheet Redacted.pdf"}]  # PDF•103 kB: no pages
        assert cards[0].ts == "22:04"

    def test_every_row_carries_a_ts(self, rows):
        # legacy-path invariant for THIS fixture: every row closes on a
        # ts line and the trailing compose-box region is discarded. The
        # 2026-12-17 R2 relaxation allows ts=None rows ONLY from
        # structural (author/system/divider) commits — see
        # test_structured_capture.TestLegacyFallbackPath — which this
        # fixture contains none of.
        assert rows and all(r.ts for r in rows)

    def test_card_rows_survive_the_staging_filter(self, rows):
        # staging-level acceptance (#32): the same gate scan_chat applies
        # must keep every parsed row — card rows carry their raw card
        # lines in body precisely so this filter cannot drop them
        eligible = [r for r in rows if staging_eligible(r)]
        assert len(eligible) == len(rows)
        assert any(r.kind == "file" and r.attachments
                   and r.attachments[0]["filename"] == "Lighting Quotation Redacted.pdf"
                   for r in eligible)


class TestChatList:
    def test_entries_parsed(self):
        text = "Chats\nMenu\nNew chat\nAll\nUnread\n2\nGroups\n1\nO&K Household\nYesterday\nbut it'll be a last minute\nChoir\n21:16\nLet me know if its ok\n"
        entries = parse_chat_list(text)
        names = [e.name for e in entries]
        assert "O&K Household" in names
        assert "Choir" in names

    def test_filters_skipped(self):
        text = "All\nUnread\n2\nO&K Household\nYesterday\npreview here\n"
        entries = parse_chat_list(text)
        assert all(e.name not in ("All", "Unread") for e in entries)
        assert entries[0].name == "O&K Household"


class TestStaging:
    def _msg(self, **kw):
        defaults = dict(
            chat_jid="1234@g.us", chat_name="G", chat_type="group",
            native_id=None, sender_jid=None, sender_name="Alice",
            ts="21:14", kind="text", body="hello world",
        )
        defaults.update(kw)
        m = StagingMessage(**defaults)
        m.compute_hash()
        return m

    def test_hash_covers_content(self):
        a, b = self._msg(), self._msg()
        assert a.content_hash == b.content_hash
        assert a.content_hash != self._msg(body="other").content_hash
        # reactions are part of the hash (revision detection)
        assert a.content_hash != self._msg(reactions=[{"emoji": "👍", "actors": ["A"], "count": 1}]).content_hash

    def test_heuristic_key_shape(self):
        k = heuristic_key(self._msg())
        assert k == ("1234@g.us", "Alice", "21:14", "hello world")

    def test_round_trip(self, tmp_path):
        m = self._msg(kind="tombstone", body="This message was deleted", tombstone_of="abc")
        p = write_staging(tmp_path, [m], "2026-11-30T13:00:00+00:00")
        loaded = json.loads(p.read_text(encoding="utf-8"))
        assert loaded["schema"] == "whatsapp.stage.v1"
        assert loaded["messages"][0]["tombstone_of"] == "abc"
        assert len(loaded["messages"][0]["content_hash"]) == 64

    def test_atomic_write_leaves_no_tmp(self, tmp_path):
        write_staging(tmp_path, [self._msg()], "2026-11-30T13:00:00+00:00")
        assert list(tmp_path.glob("tmp*")) == []


class TestInauguralFixes:
    """F3/F4 — the first live drain's findings (observations doc, 12-01),
    re-seated to the commit-on-ts order (#32, 2026-12-16)."""

    def test_ts_only_rows_are_skipped(self):
        # chat-list timestamps parsed as rows pre-#32. Under commit-on-ts a
        # ts with an empty buffer behind it simply commits nothing, so the
        # parser can no longer EMIT empty ts-rows; the staging filter
        # (staging_eligible) stays as the belt.
        rows = parse_message_pane(
            "NYJC CHOIR\n18:26\n09:47\n13:19\nreal body here\n14:00\nType a message")
        assert [r.body for r in rows] == ["real body here"]
        assert all(r.body and r.ts for r in rows)  # content rows only, all stamped

    def test_edited_prefix_normalized(self):
        # v1.5 limitation: only the "Edited<time>" marker strips; any
        # sender name the DOM mashed into the body line remains (the
        # sender is unknowable from flat text alone).
        rows = parse_message_pane(
            "Today\nAlice\nEdited13:47 Su Min Toh You I'll need the docs by Friday\n14:30\nType a message")
        assert len(rows) == 1
        assert rows[0].edited is True
        assert "I'll need the docs by Friday" in rows[0].body
        assert not rows[0].body.startswith("Edited")

    def test_unedited_row_untouched(self):
        # commit-on-ts wart (kept deliberately): the author line at the
        # buffer start bleeds into the body when no phone/colon follows it
        rows = parse_message_pane("Today\nAlice\nplain body, no marker\n14:30\nType a message")
        assert rows[0].edited is False
        assert rows[0].body == "Alice\nplain body, no marker"

    def test_author_phone_line_not_into_body(self):
        # the #32 reorder puts the author block first — name+phone are
        # consumed as the sender header instead of bleeding into every
        # body (the live 14:12 dump shape: "Contact One" / "+65 …")
        rows = parse_message_pane(
            "Today\nAlice\n+65 9123 4567\nplain body here\n14:30\nType a message")
        assert len(rows) == 1
        assert rows[0].sender == "Alice"
        assert rows[0].body == "plain body here"
