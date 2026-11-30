"""M2 importer tests — fixture staging files + a fake soil seam (no live
Soil, no DB). Pins: fact mapping, heuristic dedup, supersede marking,
chat upserts, ack-after-commit semantics."""

import json

from whatsapp_importer.importer import WhatsappImporter
from whatsapp_importer.staging import StagingMessage, write_staging


class FakeFact:
    def __init__(self, uuid, metadata, _type="Message"):
        self.uuid = uuid
        self.metadata = metadata
        self._type = _type

    @property
    def type(self):
        return self._type


class FakeSoil:
    def __init__(self, items=None):
        self.items = items or []
        self.superseded: list[tuple] = []

    def list_items(self, _type=None, limit=10000):
        return [f for f in self.items if getattr(f, "_type", None) == _type]

    def mark_superseded(self, old, new, at):
        self.superseded.append((old, new))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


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


def _imp(tmp_path, soil):
    imp = WhatsappImporter({"staging_dir": str(tmp_path), "scope": None})
    imp._soil_factory = lambda: soil
    return imp


def _consume(gen):
    return list(gen)


def test_new_messages_yield_mapped_facts(tmp_path):
    m1 = _msg()
    m2 = _msg(chat_jid="Bob", chat_name="Bob", chat_type="direct",
              sender_name="Bob", body="hi there", kind="tombstone")
    write_staging(tmp_path, [m1, m2], "2026-12-01T10:00:00+00:00")
    facts = _consume(_imp(tmp_path, FakeSoil()).sync())
    msg_facts = [f for f in facts if f.get("type") == "Message"]
    ups = [f for f in facts if f.get("op") == "upsert_entity"]
    assert len(msg_facts) == 2
    assert len(ups) == 2  # two distinct chats
    f = msg_facts[0]
    assert f["type"] == "Message"
    assert f["data"]["sender"] == "Alice"
    assert f["data"]["channel"] == "G"
    assert f["data"]["message_type"] == "text"
    assert f["data"]["body"] == "hello world"
    assert f["metadata"]["source"] == "whatsapp"
    assert f["metadata"]["kind"] == "text"
    assert "scopes" not in f["metadata"]  # no scope configured → untouched
    tomb = msg_facts[1]
    assert tomb["data"]["message_type"] == "system"
    assert tomb["metadata"]["kind"] == "tombstone"


def test_chat_upserts_yield_once_per_chat(tmp_path):
    write_staging(tmp_path, [_msg(), _msg(body="second")], "2026-12-01T10:00:00+00:00")
    facts = _consume(_imp(tmp_path, FakeSoil()).sync())
    ups = [f for f in facts if f.get("op") == "upsert_entity"]
    assert len(ups) == 1
    assert ups[0]["type"] == "ConversationLog"
    assert ups[0]["key"] == {"source": "whatsapp", "chat": "G"}
    assert ups[0]["data"]["title"] == "G"


def test_dedup_skips_unchanged(tmp_path):
    m = _msg()
    write_staging(tmp_path, [m], "2026-12-01T10:00:00+00:00")
    from whatsapp_importer.staging import heuristic_key
    existing = FakeFact("soil_old", {
        "source": "whatsapp",
        "heuristic_key": list(heuristic_key(m)),
        "content_hash": m.content_hash,
    })
    facts = _consume(_imp(tmp_path, FakeSoil([existing])).sync())
    assert facts == []


def test_changed_content_supersedes(tmp_path):
    m = _msg(body="hello world — edited")
    write_staging(tmp_path, [m], "2026-12-01T10:00:00+00:00")
    from whatsapp_importer.staging import heuristic_key
    existing = FakeFact("soil_old", {
        "source": "whatsapp",
        "heuristic_key": list(heuristic_key(m)),
        "content_hash": "deadbeef" * 8,  # same key, different content
    })
    soil = FakeSoil([existing])
    facts = _consume(_imp(tmp_path, soil).sync())
    msg_facts = [f for f in facts if f.get("type") == "Message"]
    assert len(msg_facts) == 1
    assert msg_facts[0]["metadata"]["supersedes"] == "soil_old"
    # post-commit hook marks the predecessor
    fact_obj = FakeFact("soil_new", msg_facts[0]["metadata"])
    _imp(tmp_path, soil).create_relations(fact_obj)
    assert soil.superseded == [("soil_old", "soil_new")]


def test_ack_leaves_last_file(tmp_path):
    write_staging(tmp_path, [_msg()], "2026-12-01T10:00:00+00:00")
    write_staging(tmp_path, [_msg(body="second batch")], "2026-12-01T11:00:00+00:00")
    files = sorted(tmp_path.glob("scan-*.json"))
    assert len(files) == 2
    _consume(_imp(tmp_path, FakeSoil()).sync())
    assert not files[0].exists()   # first file acked on advance
    assert files[1].exists()       # last file acks on the NEXT sync


def test_unreadable_staging_file_skipped(tmp_path):
    bad = tmp_path / "scan-bad.json"
    bad.write_text("not json{", encoding="utf-8")
    write_staging(tmp_path, [_msg()], "2026-12-01T10:00:00+00:00")
    facts = _consume(_imp(tmp_path, FakeSoil()).sync())
    assert len([f for f in facts if f.get("type") == "Message"]) == 1  # the good file drained, the bad skipped
