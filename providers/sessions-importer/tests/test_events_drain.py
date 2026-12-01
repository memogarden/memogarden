"""Event drain (register C3/C4): §12.1 events mirror as SessionEvent
facts, page_visited as PageVisit facts, download_captured filtered,
legacy duplicate-seq files exact via (session, seq, ts) probes."""

import json

from conftest import _now  # noqa: F401  (fixture helpers live there)


def _append_event(sdir, **rec):
    with (sdir / "events.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")


def test_control_event_mirrors_as_session_event(provider, make_session, drain):
    sdir = make_session("dbs")
    _append_event(sdir, ts=1.0, seq=1, event="agent_request", tab=2,
                  label="estatements", actor="agent", to="requested")

    facts = drain()
    assert len(facts) == 1
    fact = facts[0]
    assert fact._type == "SessionEvent"
    assert fact.data["event"] == "agent_request"       # discriminator
    assert fact.data["actor"] == "agent"
    assert fact.metadata["stream"] == "events"
    assert fact.metadata["session"] == "dbs"
    assert fact.metadata["provider"] == "memogarden-sessions"


def test_page_visit_mirrors_as_page_visit(provider, make_session, drain):
    sdir = make_session("uob")
    _append_event(sdir, ts=2.5, seq=2, event="page_visited",
                  url="https://pib.uob.com.sg/estatements",
                  title="UOB | eStatements", visited_at="2026-11-19T10:00:00",
                  actor="operator", session="uob", machine="laptop")

    facts = drain()
    assert len(facts) == 1
    fact = facts[0]
    assert fact._type == "PageVisit"
    assert fact.data["url"] == "https://pib.uob.com.sg/estatements"
    assert fact.data["title"] == "UOB | eStatements"
    assert fact.metadata["stream"] == "history"
    assert fact.metadata["account"] == "uob"


def test_download_captured_filtered(provider, make_session, drain):
    """D2: folded into File metadata, never its own fact."""
    sdir = make_session("dbs")
    _append_event(sdir, ts=3.0, seq=3, event="download_captured",
                  filename="statement.pdf", size=100, actor="operator")

    facts = drain()
    assert facts == []


def test_enriched_page_visit_carries_webnav_fields(provider, make_session, drain):
    """webNavigation-shape enrichment (shell 2026-12-01): in_page /
    dom_ready_ms / frame_hosts drain into PageVisit data."""
    sdir = make_session("uob")
    _append_event(sdir, ts=6.0, seq=6, event="page_visited",
                  url="https://pib.uob.com.sg/login",
                  title="UOB | Login", visited_at="2026-11-19T10:05:00",
                  actor="agent", session="uob", machine="laptop",
                  in_page=True, dom_ready_ms=412,
                  frame_hosts=["www.google.com", "fonts.gstatic.com"],
                  frame_hosts_total=2)

    facts = drain()
    assert len(facts) == 1
    fact = facts[0]
    assert fact.data["in_page"] is True
    assert fact.data["dom_ready_ms"] == 412
    assert fact.data["frame_hosts"] == ["www.google.com", "fonts.gstatic.com"]
    assert fact.data["frame_hosts_total"] == 2
    assert fact.data["actor"] == "agent"       # navigation provenance rides too


def test_legacy_page_visit_stays_minimal(provider, make_session, drain):
    """Events without the enrichment fields (pre-2026-12-01 shell) drain
    unchanged — no fabricated keys."""
    sdir = make_session("dbs")
    _append_event(sdir, ts=2.5, seq=2, event="page_visited",
                  url="https://dbs.com.sg", title="DBS",
                  visited_at="2026-11-19T10:00:00", actor="operator",
                  session="dbs", machine="laptop")

    facts = drain()
    assert len(facts) == 1
    data = facts[0].data
    assert "in_page" not in data
    assert "dom_ready_ms" not in data
    assert "frame_hosts" not in data
    assert "frame_hosts_total" not in data


def test_load_failed_mirrors_as_session_event(provider, make_session, drain):
    """Main-frame load failures (ERR_ABORTED filtered shell-side) drain as
    SessionEvent facts — failed navigations are never PageVisits."""
    sdir = make_session("dbs")
    _append_event(sdir, ts=7.0, seq=7, event="load_failed",
                  url="https://down.test/x", error_code=-102,
                  error="ERR_CONNECTION_REFUSED")

    facts = drain()
    assert len(facts) == 1
    fact = facts[0]
    assert fact._type == "SessionEvent"
    assert fact.data["event"] == "load_failed"
    assert fact.data["error_code"] == -102
    assert fact.data["url"] == "https://down.test/x"


def test_legacy_duplicate_seq_both_drain(provider, make_session, drain):
    """Pre-seq-persistence files: seq resets across daemon restarts. Both
    runs' events must drain (ts disambiguates), and the rerun drains none."""
    sdir = make_session("dbs")
    # run 1 (legacy): seq 1..2
    _append_event(sdir, ts=100.0, seq=1, event="session_created", actor="daemon")
    _append_event(sdir, ts=101.0, seq=2, event="session_opened", actor="daemon")
    # run 2 (legacy restart): seq RESET — 1 again, different ts
    _append_event(sdir, ts=200.0, seq=1, event="session_dehydrated", actor="daemon")

    facts = drain()
    assert len(facts) == 3
    events = sorted(f.data["ts"] for f in facts)
    assert events == [100.0, 101.0, 200.0]

    assert drain() == []          # rerun: all probed as drained


def test_malformed_lines_skipped(provider, make_session, drain):
    sdir = make_session("dbs")
    with (sdir / "events.jsonl").open("a") as f:
        f.write("{not json\n")
        f.write(json.dumps({"event": "agent_request"}) + "\n")  # no seq/ts
    _append_event(sdir, ts=9.0, seq=9, event="operator_grant", tab=1, actor="operator")

    facts = drain()
    assert len(facts) == 1
    assert facts[0].data["event"] == "operator_grant"


def test_mixed_drain_files_and_events(provider, make_session, drain):
    """One generator covers both: staged file drains, then the event."""
    sdir = make_session("uob")
    (sdir / "downloads").mkdir()
    (sdir / "downloads" / "a.pdf").write_bytes(b"%PDF-1.5 x")
    _append_event(sdir, ts=5.0, seq=5, event="session_created", actor="daemon")

    facts = drain()
    kinds = sorted(f._type for f in facts)
    assert kinds == ["File", "SessionEvent"]
