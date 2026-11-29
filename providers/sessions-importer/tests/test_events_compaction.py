"""events.jsonl compaction (register B7): once every parseable line is
drained and the session is NOT open, the log truncates to zero — killing
the O(all-history) probe per run. Seq continues from the manifest across
truncation, so the (session, seq, ts) probe stays exact for post-compact
lines; torn lines never became facts and don't block."""

import json

from sessions_importer.importer import SessionsImporter


def _visit(sdir, seq=1, ts=1.0):
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps({
            "ts": ts, "seq": seq, "event": "page_visited",
            "url": "https://example/", "title": "Example",
        }) + "\n")


def _set_state(sdir, state):
    p = sdir / "session.json"
    m = json.loads(p.read_text())
    m["state"] = state
    p.write_text(json.dumps(m))


def test_dehydrated_session_compacts_after_full_drain(provider, make_session, drain):
    sdir = make_session("compact-me")
    _visit(sdir, seq=1, ts=1.0)
    _visit(sdir, seq=2, ts=2.0)
    _set_state(sdir, "dehydrated")

    facts = drain()

    assert len(facts) == 2
    assert sdir.joinpath("events.jsonl").read_text() == "", "fully drained → truncated"

    # post-compaction lines with CONTINUING seq drain normally (the shell's
    # seq persists across truncation — the probe never reuses)
    _visit(sdir, seq=3, ts=3.0)
    facts2 = drain()
    assert len(facts2) == 1
    assert facts2[0].data["seq"] == 3


def test_open_session_never_compacts(provider, make_session, drain):
    sdir = make_session("live")
    _visit(sdir)
    _set_state(sdir, "open")

    drain()

    content = sdir.joinpath("events.jsonl").read_text()
    assert '"seq": 1' in content or '"seq":1' in content, "open session keeps its log"


def test_malformed_lines_do_not_block_compaction(provider, make_session, drain):
    sdir = make_session("torn")
    _visit(sdir)
    with (sdir / "events.jsonl").open("a") as f:
        f.write('{"ts": 2.0, "seq": 2, "event": "page_v\n')  # torn write
    _set_state(sdir, "dehydrated")

    facts = drain()

    assert len(facts) == 1, "the parseable line drained"
    assert sdir.joinpath("events.jsonl").read_text() == "", "torn line lost without blocking"


def test_compact_events_guards_size_and_state(provider, make_session):
    """Direct guard test: appended-since-read and open-state both veto."""
    sdir = make_session("guards")
    _visit(sdir)
    log = sdir / "events.jsonl"
    provider2 = SessionsImporter(config={})

    # size mismatch (appended since our read) → veto
    provider2._compact_events(log, {"name": "guards"}, log.stat().st_size + 1)
    assert log.read_text() != ""

    # fresh manifest says open → veto
    _set_state(sdir, "open")
    provider2._compact_events(log, {"name": "guards"}, log.stat().st_size)
    assert log.read_text() != ""

    # dehydrated + size match → compacts
    _set_state(sdir, "dehydrated")
    provider2._compact_events(log, {"name": "guards"}, log.stat().st_size)
    assert log.read_text() == ""


def test_run_interrupted_mid_file_leaves_log_intact(provider, make_session, monkeypatch):
    """An OSError mid-read aborts the file's read (logged) → size_after_read
    stays unset → no compaction even though earlier lines drained."""
    sdir = make_session("midcrash")
    _visit(sdir, seq=1, ts=1.0)
    _visit(sdir, seq=2, ts=2.0)
    _set_state(sdir, "dehydrated")

    real_probe = provider._event_drained
    state = {"seen": 0}

    def flaky_probe(soil, session, seq, ts):
        state["seen"] += 1
        if state["seen"] == 2:
            raise OSError("disk hiccup")
        return real_probe(soil, session, seq, ts)

    monkeypatch.setattr(provider, "_event_drained", flaky_probe)
    list(provider.sync())  # the OSError aborts this file's read, not the run

    assert state["seen"] == 2, "read aborted at the second line"
    assert sdir.joinpath("events.jsonl").read_text() != "", "interrupted run keeps the log"


def test_downloaded_by_falls_back_to_actor(provider, make_session, drain):
    """The daemon (custody.cjs) emits actor= on download_captured; the drain
    read only downloaded_by= and stamped every Attachment 'unknown' — both
    field generations now drain correctly (slice-1 renderer's flagged bug,
    fixed at the drain side 2026-11-30)."""
    sdir = make_session("provenance")
    with (sdir / "events.jsonl").open("w") as f:
        f.write(json.dumps({"ts": 1.0, "seq": 1, "event": "download_captured",
                            "filename": "statement.pdf", "actor": "operator",
                            "url": "https://example/s.pdf"}) + "\n")
    (sdir / "downloads").mkdir(exist_ok=True)
    (sdir / "downloads" / "statement.pdf").write_bytes(b"%PDF-1.5 fake")

    facts = drain()

    att = next(f for f in facts if f._type == "Attachment")
    assert att.metadata["downloaded_by"] == "operator"
