"""File↔Message linking + attachment stubs on Message facts (whatsapp-
attachment slice, 2026-12-02).

The linking pass is raw SQL over item/system_relation (json_each probes),
so these tests use a REAL temp Soil DB — FakeSoil can't answer them.
Files drain via the sessions provider; fixtures mint their fact dicts
directly (the drain-side shape is sessions-importer's contract, covered
there)."""

import pytest
from system.soil import Soil
from system.soil.fact import Fact, generate_soil_uuid

from whatsapp_importer.importer import WhatsappImporter
from whatsapp_importer.staging import StagingMessage

NOW = "2026-12-02T15:00:00"


def _soil(tmp_path):
    soil = Soil(tmp_path / "soil.db")
    with soil:
        soil.init_schema()
    return soil


def _imp(tmp_path):
    # scope=None: skip Core scope resolution (linking tests don't stamp)
    return WhatsappImporter(config={
        "staging_dir": str(tmp_path / "staging"),
        "scope": None,
    })


def _commit(soil, fact: dict) -> str:
    uuid = generate_soil_uuid()
    with soil:
        soil.create_fact(Fact(
            uuid=uuid, _type=fact["type"], realized_at=NOW,
            canonical_at=fact.get("canonical_at", NOW),
            data=fact.get("data", {}), metadata=fact.get("metadata", {}),
            integrity_hash=None, fidelity="full"))
    return uuid


def _message_fact(chat="Jane", filename="doc.pdf", sender="Jane"):
    m = StagingMessage(
        chat_jid=chat, chat_name=chat, chat_type="direct", native_id=None,
        sender_jid=None, sender_name=sender, ts="2026-12-02 14:00",
        edited=False, kind="file", body=None, tombstone_of=None,
        quote_preview=None, attachments=[{"filename": filename, "pages": 2}],
    )
    m.compute_hash()
    # scope=None: skip Core scope resolution (linking tests don't stamp)
    return WhatsappImporter(config={
        "staging_dir": "unused", "scope": None,
    })._message_fact(m, NOW, None)


def _file_fact(chat="Jane", filename="doc.pdf"):
    return {
        "type": "File",
        "canonical_at": NOW,
        "data": {"filename": filename, "mime_type": "application/pdf",
                 "size": 10, "sha256": "f" * 64, "title": filename,
                 "content_path": "ab/cd/" + "f" * 64 + ".pdf"},
        "metadata": {
            "provider": "memogarden-sessions", "source": "browser_session",
            "stream": "downloads", "session": "whatsapp",
            "annotations": {"wa_chat_jid": chat, "filename": filename},
        },
    }


def test_message_fact_carries_attachment_stubs(tmp_path):
    fact = _message_fact(filename="doc.pdf")
    assert fact["data"]["attachments"] == [{"filename": "doc.pdf", "pages": 2}]


def test_link_file_to_unique_message(tmp_path):
    soil = _soil(tmp_path)
    imp = _imp(tmp_path)
    msg = _commit(soil, _message_fact())
    file_uuid = _commit(soil, _file_fact(chat="Jane", filename="doc.pdf"))

    with soil:
        created = imp._link_download_files(soil)

    assert created == 1
    with soil:
        rel = soil._get_connection().execute(
            """SELECT target, target_type FROM system_relation
               WHERE kind='contained_by' AND source=?""", (file_uuid,)).fetchone()
    assert rel["target"] == msg
    assert rel["target_type"] == "item"


def test_linking_is_idempotent(tmp_path):
    soil = _soil(tmp_path)
    imp = _imp(tmp_path)
    _commit(soil, _message_fact())
    _commit(soil, _file_fact())
    with soil:
        assert imp._link_download_files(soil) == 1
    with soil:
        assert imp._link_download_files(soil) == 0  # NOT EXISTS probe: rerun no-op


def test_ambiguous_filename_stays_unlinked(tmp_path):
    """The same file sent twice in one chat — filename alone can't pick a
    Message; annotations (wa_message_id once data-ids land) stay the
    precise key."""
    soil = _soil(tmp_path)
    imp = _imp(tmp_path)
    _commit(soil, _message_fact(filename="doc.pdf", sender="Jane"))
    _commit(soil, _message_fact(filename="doc.pdf", sender="Priya"))
    _commit(soil, _file_fact())
    with soil:
        assert imp._link_download_files(soil) == 0


def test_superseded_message_not_linked(tmp_path):
    """An edited message supersedes its predecessor — the File must link to
    the LIVE fact, never the tombstoned one."""
    soil = _soil(tmp_path)
    imp = _imp(tmp_path)
    stale = _commit(soil, _message_fact())
    live = _commit(soil, _message_fact())  # same heuristic shape → a "newer twin"
    with soil:  # tombstone the stale one the way create_relations does
        soil.mark_superseded(stale, live, NOW)
    file_uuid = _commit(soil, _file_fact())

    with soil:
        imp._link_download_files(soil)

    with soil:
        rel = soil._get_connection().execute(
            "SELECT target FROM system_relation WHERE source=?",
            (file_uuid,)).fetchone()
    assert rel["target"] == live


def test_unannotated_files_untouched(tmp_path):
    soil = _soil(tmp_path)
    imp = _imp(tmp_path)
    _commit(soil, _message_fact())
    plain = dict(_file_fact())
    plain["metadata"] = {k: v for k, v in plain["metadata"].items()
                         if k != "annotations"}
    file_uuid = _commit(soil, plain)
    with soil:
        assert imp._link_download_files(soil) == 0
    with soil:
        rel = soil._get_connection().execute(
            "SELECT count(*) c FROM system_relation WHERE source=?",
            (file_uuid,)).fetchone()
    assert rel["c"] == 0


def test_link_file_with_existing_session_relation(tmp_path):
    """Regression (live E2E 2026-12-02): sessions-importer always creates
    File contained_by Session (target_type='entity') first. That entity edge
    must NOT mask the File from getting its File contained_by Message
    (target_type='item') edge."""
    from system.soil.relation import SystemRelation

    soil = _soil(tmp_path)
    imp = _imp(tmp_path)
    msg = _commit(soil, _message_fact())
    file_uuid = _commit(soil, _file_fact(chat="Jane", filename="doc.pdf"))
    with soil:
        soil.create_relation(SystemRelation(
            uuid=generate_soil_uuid(), kind="contained_by",
            source=file_uuid, source_type="item",
            target="00eebe82-a0e6-414a-8c1f-fad269b67184",
            target_type="entity", created_at=NOW,
            evidence=None, metadata=None))

    with soil:
        assert imp._link_download_files(soil) == 1
    with soil:
        assert imp._link_download_files(soil) == 0  # idempotent once item edge exists
    with soil:
        rels = soil._get_connection().execute(
            """SELECT target, target_type FROM system_relation
               WHERE kind='contained_by' AND source=? ORDER BY target_type""",
            (file_uuid,)).fetchall()
    assert [(r["target_type"], r["target"]) for r in rels] == [
        ("entity", "00eebe82-a0e6-414a-8c1f-fad269b67184"),
        ("item", msg),
    ]
