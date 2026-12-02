"""Fixture tests for the v1 content parser + staging records (RFC-016 §9/§10).

Fixtures pin the research-verified WhatsApp Web text patterns (2026-11-30).
When WhatsApp's DOM changes, these fail first — that is the v1 contract.
"""

import json

import pytest

from whatsapp_importer.parse import parse_chat_list, parse_message_pane
from whatsapp_importer.staging import StagingMessage, heuristic_key, write_staging

# Research-captured message-pane text (direct chat, business account)
DIRECT_PANE = """\
Your personal messages are end-to-end encrypted
+65 8906 6612
Today
Messages and calls are end-to-end encrypted. Only people in this chat can read, listen to, or share them. Learn more
+65 8906 6612
21:06
Dear Jun Siang, please be advised that your drycleaning order TGH-S818 is ready for collection.
Type a message
"""

GROUP_PANE = """\
O&K Household
Yesterday
Kiah Miao
21:45
:
好的
Kiah Miao
21:50
:
好的
Friday
Khine Twe Tar Tun
21:30
:
Photo
1069_Voyage Aircon
17/11/2026
+65 9439 0031
21:04
:
Mitsubishi Aircon Specs - 506A Serangoon North 4 #13-454.pdf • 2 pages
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

    def test_date_separator_resets_context(self):
        rows = parse_message_pane(GROUP_PANE)
        assert len(rows) == 4
        assert all(r.ts in ("21:45", "21:50", "21:30", "21:04") for r in rows)

    def test_group_sender_separator_is_dropped(self):
        # v1 limitation: sender attribution in groups is best-effort — flat
        # text cannot disambiguate "body continuation" from "next sender";
        # only the DOM order (ts, sender, ":", body) can. v2 (sessions#2
        # query verb) replaces this with data-id-keyed rows. Pin what v1
        # gets right: bodies and structure parse; senders may bleed.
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
        """Regression (live DOM 2026-12-02): real WhatsApp Web renders
        document cards across two lines with tight bullets:
        `<filename.pdf>\\n1 page•PDF•90 kB`."""
        live_pane = (
            "1069_Voyage\n"
            "Today\n"
            "11:00\n"
            "Alex Chua\n"
            "+65 9489 1299\n"
            "Forwarded\n"
            "PDF\n"
            "20261130_1069_15% Deposit + 30% Commencement.pdf\n"
            "1 page•PDF•90 kB\n"
            "11:01\n"
            "Budget.xlsx\n"
            "XLSX•45 kB\n"
            "Type a message\n"
        )
        rows = parse_message_pane(live_pane)
        files = [r for r in rows if r.kind == "file"]
        assert len(files) == 2
        assert files[0].attachments == [
            {"filename": "20261130_1069_15% Deposit + 30% Commencement.pdf", "pages": 1}
        ]
        assert files[1].attachments == [{"filename": "Budget.xlsx"}]

    def test_tombstone_row(self):
        rows = parse_message_pane("You\n21:00\nHello?\n21:01\nThis message was deleted\nType a message")
        kinds = [r.kind for r in rows]
        assert kinds == ["text", "tombstone"]
        assert rows[1].body == "This message was deleted"

    def test_compose_placeholder_dropped(self):
        rows = parse_message_pane(DIRECT_PANE)
        assert all(r.body != "Type a message" for r in rows)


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
    """F3/F4 — the first live drain's findings (observations doc, 12-01)."""

    def test_ts_only_rows_are_skipped(self):
        # chat-list timestamps parsed as rows: ts but no body/sender.
        # The parser keeps empty ts-rows (faithful extraction); the
        # staging layer (scan_chat's noise skip) drops them — F3 tightens
        # that skip so ts-only rows no longer count as content.
        rows = parse_message_pane("NYJC CHOIR\n18:26\n09:47\n13:19\nreal body here\nType a message")
        assert [r.body for r in rows if r.body] == ["real body here"]
        assert any(r.body == "" and r.ts for r in rows)  # parser keeps them; staging filters

    def test_edited_prefix_normalized(self):
        # v1.5 limitation: only the "Edited<time>" marker strips; any
        # sender name the DOM mashed into the body line remains (the
        # sender is unknowable from flat text alone).
        rows = parse_message_pane("Alice\n14:30\nEdited13:47 Su Min Toh You I'll need the docs by Friday\nType a message")
        assert len(rows) == 1
        assert rows[0].edited is True
        assert "I'll need the docs by Friday" in rows[0].body
        assert not rows[0].body.startswith("Edited")

    def test_unedited_row_untouched(self):
        rows = parse_message_pane("Alice\n14:30\nplain body, no marker\nType a message")
        assert rows[0].edited is False
        assert rows[0].body == "plain body, no marker"
