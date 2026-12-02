"""Chat -> Message scope inheritance in whatsapp-importer.

Classified WhatsApp ConversationLog scopes flow automatically to new Message
facts from that chat (including explicit ``[]`` for chats triaged as
unclassified/noise). Absent/undecided chats fall back to ``self.scope_ref``
(default ``"triage"``), and new ConversationLog upserts still use the default
scope.
"""

import contextlib
import json
import sqlite3
import sys

from whatsapp_importer.importer import WhatsappImporter
from whatsapp_importer.staging import StagingMessage, write_staging

TRIAGE = "core_scope_triage000000000000000000000000000000000000"
NYJC = "core_scope_nyjc00000000000000000000000000000000000000"
HOUSEHOLD = "core_scope_household0000000000000000000000000000000000"


class FakeSoil:
    def list_items(self, _type=None, limit=10000):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _msg(chat: str, body: str = "hello"):
    m = StagingMessage(
        chat_jid=chat, chat_name=chat, chat_type="direct",
        native_id=None, sender_jid=None, sender_name="Alice",
        ts="10:00", kind="text", body=body,
    )
    m.compute_hash()
    return m


def _importer(tmp_path, chat_scopes_map: dict):
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": "triage"})
    imp._soil_factory = lambda: FakeSoil()
    imp._resolve_scope_uuid = lambda ref: TRIAGE if ref == "triage" else None
    imp._resolve_chat_scopes = lambda chat_jid: chat_scopes_map.get(chat_jid)
    return imp


def test_classified_chat_scopes_flow_to_messages(tmp_path):
    write_staging(
        tmp_path,
        [
            _msg("NYJC CHOIR", "rehearsal"),
            _msg("1069_Voyage", "invoice"),
            _msg("Teresa Chee", "noise"),
            _msg("Brand New Chat", "hi"),
        ],
        "2026-12-02T15:00:00+00:00",
    )
    imp = _importer(tmp_path, {
        "NYJC CHOIR": [NYJC],
        "1069_Voyage": [HOUSEHOLD, NYJC],
        "Teresa Chee": [],  # explicitly cleared/noise
        # Brand New Chat absent -> returns None -> falls back to triage
    })

    yielded = list(imp.sync())
    msgs = {f["metadata"]["wa_chat_jid"]: f for f in yielded if f.get("type") == "Message"}
    ups = {f["key"]["chat"]: f for f in yielded if f.get("op") == "upsert_entity"}

    assert msgs["NYJC CHOIR"]["metadata"]["scopes"] == [NYJC]
    assert msgs["1069_Voyage"]["metadata"]["scopes"] == [HOUSEHOLD, NYJC]
    assert msgs["Teresa Chee"]["metadata"]["scopes"] == []
    assert msgs["Brand New Chat"]["metadata"]["scopes"] == [TRIAGE]

    # ConversationLog upserts still stamp the default triage scope (existing
    # entities noop in provider_runtime without clobbering their classified scopes).
    for chat_jid, up in ups.items():
        assert up["metadata"]["scopes"] == [TRIAGE], chat_jid


def test_chat_scope_cache_is_per_sync(tmp_path):
    write_staging(
        tmp_path,
        [_msg("NYJC CHOIR", "msg 1"), _msg("NYJC CHOIR", "msg 2")],
        "2026-12-02T15:01:00+00:00",
    )
    calls = []
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": "triage"})
    imp._soil_factory = lambda: FakeSoil()
    imp._resolve_scope_uuid = lambda ref: TRIAGE
    imp._resolve_chat_scopes = lambda chat: calls.append(chat) or [NYJC]

    list(imp.sync())
    assert calls == ["NYJC CHOIR"]

    # Second sync resets the per-sync cache and re-reads Core
    list(imp.sync())
    assert calls == ["NYJC CHOIR", "NYJC CHOIR"]


def test_resolve_chat_scopes_reads_core_find_by_data(monkeypatch):
    stored_rows = {
        ("ConversationLog", "whatsapp", "1069_Voyage"): {
            "uuid": "core_1",
            "data": {"source": "whatsapp", "chat": "1069_Voyage", "scopes": [HOUSEHOLD]},
        },
        ("ConversationLog", "whatsapp", "Teresa Chee"): {
            "uuid": "core_2",
            "data": json.dumps({"source": "whatsapp", "chat": "Teresa Chee", "scopes": []}),
        },
        ("ConversationLog", "whatsapp", "Undecided"): {
            "uuid": "core_3",
            "data": {"source": "whatsapp", "chat": "Undecided"},
        },
    }

    class FakeEntityOps:
        def find_by_data(self, entity_type, key):
            return stored_rows.get((entity_type, key.get("source"), key.get("chat")))

    fake_core = type("C", (), {"entity": FakeEntityOps()})()

    @contextlib.contextmanager
    def fake_get_core():
        yield fake_core

    mod = type(sys)("system.core")
    mod.get_core = fake_get_core
    monkeypatch.setitem(sys.modules, "system.core", mod)

    imp = WhatsappImporter({})
    assert imp._resolve_chat_scopes("1069_Voyage") == [HOUSEHOLD]
    assert imp._resolve_chat_scopes("Teresa Chee") == []
    assert imp._resolve_chat_scopes("Undecided") is None
    assert imp._resolve_chat_scopes("Missing") is None
