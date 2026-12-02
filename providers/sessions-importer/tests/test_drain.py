"""Drain behavior: staged file -> File fact -> staged file deleted.
Register items exercised: D1 (gmail parity), D2 (provenance folded),
D3 (session,sha256 dedup), B3 (replay-safe), B6 (partials untouched),
F2 (zero local retention)."""

import json
import os
import time

PDF = b"%PDF-1.5 fake statement"


def _stage(sdir, name, data):
    d = sdir / "downloads"
    d.mkdir(exist_ok=True)
    (d / name).write_bytes(data)


def _capture_event(sdir, **fields):
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps({"ts": 1.0, "seq": 1,
                            "event": "download_captured", **fields}) + "\n")


def test_drain_creates_fact_deletes_file(provider, make_session, drain):
    sdir = make_session("uob", machine="laptop")
    _capture_event(sdir, filename="statement.pdf",
                   url="https://pib.uob.com.sg/estatements/nov.pdf",
                   captured_at="2026-11-15T22:10:00",
                   downloaded_by="operator", content_type="application/pdf")
    _stage(sdir, "statement.pdf", PDF)

    facts = drain()

    assert len(facts) == 1
    fact = facts[0]
    assert fact.data["filename"] == "statement.pdf"
    assert fact.data["mime_type"] == "application/pdf"
    assert fact.data["size"] == len(PDF)
    assert fact.data["sha256"]
    assert fact.metadata["session"] == "uob"
    assert fact.metadata["account"] == "uob"
    assert fact.metadata["machine"] == "laptop"
    assert fact.metadata["stream"] == "downloads"
    assert fact.metadata["source"] == "browser_session"
    assert fact.metadata["url"].startswith("https://pib.uob.com.sg")
    assert fact.metadata["downloaded_by"] == "operator"
    assert fact.metadata["captured_at"] == "2026-11-15T22:10:00"

    # cache semantics: staged file gone, bytes live in the store
    assert not (sdir / "downloads" / "statement.pdf").exists()
    stored = provider.store_root / fact.data["content_path"]
    assert stored.read_bytes() == PDF


def test_replay_is_idempotent(provider, make_session, drain):
    """B2/B3: a fact committed but its staged file still present (crash
    window) must not duplicate on the next run."""
    sdir = make_session("dbs")
    _stage(sdir, "stmt.pdf", PDF)
    facts1 = drain()
    assert len(facts1) == 1
    assert not (sdir / "downloads" / "stmt.pdf").exists()

    # simulate the crash window: file reappears (redownload) with same bytes
    _stage(sdir, "stmt.pdf", PDF)
    facts2 = drain()
    assert facts2 == []
    assert not (sdir / "downloads" / "stmt.pdf").exists()


def test_partial_files_untouched(provider, make_session, drain):
    sdir = make_session("dbs")
    _stage(sdir, "big.pdf.crdownload", b"half")
    assert drain() == []
    assert (sdir / "downloads" / "big.pdf.crdownload").exists()


def test_screenshots_drain(provider, make_session, drain):
    sdir = make_session("proj")
    shot = sdir / "screenshots"
    shot.mkdir()
    (shot / "shot-120000.png").write_bytes(b"\x89PNG fake")

    facts = drain()
    assert len(facts) == 1
    assert facts[0].metadata["stream"] == "screenshots"
    assert not (shot / "shot-120000.png").exists()


def test_provenance_fallback_mtime(provider, make_session, drain):
    """Pre-C1 files (no download_captured event — e.g. the UOB PDF)
    drain with captured_at from the file and downloaded_by unknown."""
    sdir = make_session("uob")
    _stage(sdir, "old.pdf", PDF)
    old = time.time() - 86400
    os.utime(sdir / "downloads" / "old.pdf", (old, old))

    facts = drain()
    assert facts[0].metadata["captured_at"] is not None
    assert facts[0].metadata["url"] is None
    assert facts[0].metadata["downloaded_by"] == "unknown"


def test_unreadable_manifest_skipped(provider, sessions_root, drain):
    bad = sessions_root / "broken"
    bad.mkdir()
    (bad / "session.json").write_text("{not json")
    assert drain() == []


def test_empty_downloads_dir_pruned(provider, make_session, drain):
    """F2: zero local retention — the staged dir disappears with its file."""
    sdir = make_session("dbs")
    _stage(sdir, "stmt.pdf", PDF)
    drain()
    assert not (sdir / "downloads").exists()


def test_download_captured_provenance_forwarded(provider, make_session, drain):
    """2026-12-02 custody parity: richer download_captured fields ride into
    File metadata (actor attribution, blob:-safe origin, page context)."""
    sdir = make_session("uob", machine="laptop")
    _capture_event(sdir, filename="statement.pdf",
                   url="blob:https://web.whatsapp.com/9f2c",
                   captured_at="2026-12-02T10:00:00",
                   actor="agent",
                   mime="application/pdf",
                   url_chain=["https://pib.uob.com.sg/a", "https://cdn.uob.com.sg/b"],
                   etag='"abc123"',
                   initiator_origin="https://web.whatsapp.com",
                   page_url="https://web.whatsapp.com/#/chat/6591234567",
                   page_title="WhatsApp",
                   tab=3)
    _stage(sdir, "statement.pdf", PDF)

    facts = drain()

    assert len(facts) == 1
    m = facts[0].metadata
    assert m["url"] == "blob:https://web.whatsapp.com/9f2c"
    assert m["downloaded_by"] == "agent"  # actor fallback (custody field)
    assert m["mime"] == "application/pdf"
    assert m["url_chain"] == ["https://pib.uob.com.sg/a", "https://cdn.uob.com.sg/b"]
    assert m["etag"] == '"abc123"'
    assert m["initiator_origin"] == "https://web.whatsapp.com"
    assert m["page_url"] == "https://web.whatsapp.com/#/chat/6591234567"
    assert m["page_title"] == "WhatsApp"
    assert m["tab"] == 3


def test_legacy_events_drain_without_new_fields(provider, make_session, drain):
    """Legacy download_captured (daemon-era fields only) drains exactly as
    before — no null-stamped new keys."""
    sdir = make_session("dbs")
    _capture_event(sdir, filename="legacy.pdf",
                   url="https://example.com/legacy.pdf",
                   captured_at="2026-11-18T09:00:00",
                   downloaded_by="operator")
    _stage(sdir, "legacy.pdf", PDF)

    facts = drain()

    assert len(facts) == 1
    m = facts[0].metadata
    for absent in ("url_chain", "mime", "etag", "initiator_origin",
                   "page_url", "page_title", "tab"):
        assert absent not in m, f"legacy drain must not stamp {absent}"


def test_backfill_does_not_lock_later_yields(provider, make_session, drain):
    """2026-12-02 live find (download smoke): a relation backfill INSERT
    upgrades the importer's deferred transaction to the write lock, which
    stays held until the sync() context exits — across every later yield.
    The runtime commits each yielded fact on its OWN connection, so a run
    that backfilled one session and then yielded another session's fact
    failed with `database is locked` (deterministic; it never fired before
    only because backfills had been no-ops for weeks). Backfills are now
    deferred until after the last yield. This test reproduces the old
    shape: legacy session `aaa` (facts without relations, entity
    resolvable) sorts before `zzz` (a staged download)."""
    import json as _json

    from system.soil import Soil
    from system.soil.fact import Fact, generate_soil_uuid

    make_session("aaa")
    legacy = {
        "type": "SessionEvent",
        "canonical_at": "2026-11-20T09:00:00+00:00",
        "data": {"event": "session_opened", "seq": 1},
        "metadata": {
            "provider": "memogarden-sessions",
            "session": "aaa",
            "stream": "events",
        },
    }
    # drain() gives the runtime-side connection; write the legacy fact the
    # way a pre-entity-slice run would have (no relation yet).
    soil = provider._soil_factory()
    with soil:
        soil.create_fact(Fact(
            uuid=generate_soil_uuid(), _type=legacy["type"],
            realized_at=legacy["canonical_at"],
            canonical_at=legacy["canonical_at"], data=legacy["data"],
            metadata=legacy["metadata"], integrity_hash=None,
            fidelity="full"))

    sdir = make_session("zzz")
    d = sdir / "downloads"
    d.mkdir()
    (d / "late.pdf").write_bytes(PDF)

    facts = drain()  # pre-fix: `database is locked` on late.pdf's insert

    assert [f.metadata["session"] for f in facts] == ["zzz"]
    # the deferred backfill committed: the legacy fact gained its relation
    entity_uuid = f"core_session_aaa-box"
    with provider._soil_factory() as probe:
        rel = probe._get_connection().execute(
            """SELECT count(*) FROM system_relation
               WHERE kind='contained_by' AND target=?""",
            (entity_uuid,)).fetchone()[0]
    assert rel == 1


def test_download_annotations_forwarded(provider, make_session, drain):
    """whatsapp-attachment slice: the pre-arm `annotations` object armed by
    the scraper (wa_chat_jid/wa_message_id/…) rides download_captured →
    File metadata as a nested object, so Message↔File linking can key on
    it. Legacy events without annotations drain untouched."""
    sdir = make_session("wa")
    _capture_event(sdir, filename="doc.pdf",
                   url="blob:https://web.whatsapp.com/abc",
                   captured_at="2026-12-02T15:00:00",
                   actor="agent",
                   annotations={"wa_chat_jid": "4915112345678@c.us",
                                "wa_message_id": "false_4915112345678@c.us_ABC",
                                "filename": "doc.pdf"})
    _stage(sdir, "doc.pdf", PDF)

    facts = drain()

    assert len(facts) == 1
    ann = facts[0].metadata.get("annotations")
    assert ann == {"wa_chat_jid": "4915112345678@c.us",
                   "wa_message_id": "false_4915112345678@c.us_ABC",
                   "filename": "doc.pdf"}


def test_download_annotations_absent_on_legacy(provider, make_session, drain):
    sdir = make_session("dbs")
    _capture_event(sdir, filename="legacy.pdf", url="https://x/l.pdf")
    _stage(sdir, "legacy.pdf", PDF)
    facts = drain()
    assert len(facts) == 1
    assert "annotations" not in facts[0].metadata
