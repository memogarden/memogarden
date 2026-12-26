"""The drain lane: first-tick minting, cursor advance/skip/rewind,
dedup + supersede, gated upserts, raw archival + edges, retirement, and
advance-only-on-clean. The harness mimics the runtime's consumer loop
(commit per yield, create_relations hook post-commit)."""

import hashlib
import json
from pathlib import Path

import pytest

from claude_importer.mapping import CAP_MARKER, content_hash
from conftest import (
    MAIN_PROJECT,
    MAIN_SESSION,
    TAIL_SESSION,
    UNMINTED_SESSION,
    by_type,
    fixture_bytes,
    install_main_session,
    install_sidechain,
    count_live,
    live_fact,
    message_by_native,
    read_state,
    relations,
    toolcall_by_native,
)


def test_first_tick_mints_facts_upsert_file_and_edge(
        provider, drain, soil_db, fake_core, tmp_path):
    path = install_main_session(provider.projects_root)
    result = drain()

    messages = by_type(result, "Message")
    toolcalls = by_type(result, "ToolCall")
    files = by_type(result, "File")
    assert len(messages) == 7   # 4 narrative + 3 system lines
    assert len(toolcalls) == 2  # callu_01 + callu_02, both paired
    assert len(result.upserts) == 1
    assert len(files) == 1

    # §4 Message mapping, field-exact (the first user text line, seq 2)
    m = message_by_native(result, "11111111-1111-4111-8111-111111111101")
    assert m.data == {
        "native_id": "11111111-1111-4111-8111-111111111101",
        "sender": "user",
        "recipient": None,
        "channel": MAIN_SESSION,
        "message_type": "text",
        "in_reply_to": None,
        "subject": None,
        "fragments": [],
        "content_type": "text/plain",
        "body": "Please check the deploy log and summarize errors.",
    }
    assert m.canonical_at == "2026-09-10T06:40:01.000Z"
    assert m.metadata["provider"] == "claude-importer"
    assert m.metadata["source"] == "claude_code"
    assert m.metadata["cc_session_id"] == MAIN_SESSION
    assert m.metadata["cc_project"] == MAIN_PROJECT
    assert m.metadata["cc_seq"] == 2
    assert m.metadata["cc_git_branch"] == "main"
    assert m.metadata["cc_version"] == "2.1.0"
    assert m.metadata["kind"] == "text"
    assert m.metadata["content_hash"] == content_hash(m.data)
    assert "cc_sidechain" not in m.metadata
    assert "supersedes" not in m.metadata

    # thinking rides the assistant Message metadata (outside FTS)
    a1 = message_by_native(result, "22222222-2222-4222-8222-222222222201")
    assert a1.metadata["thinking"] == \
        "The deploy log likely names the failing step."
    assert a1.metadata["kind"] == "text"

    # system lines: message_type system, kind = subtype
    sys1 = message_by_native(result, "44444444-4444-4444-8444-444444444401")
    assert sys1.data["message_type"] == "system"
    assert sys1.data["sender"] == "system"
    assert sys1.data["body"] == "Hook ran successfully"
    assert sys1.metadata["kind"] == "informational"
    sys2 = message_by_native(result, "44444444-4444-4444-8444-444444444402")
    assert sys2.metadata["kind"] == "api_error"
    sys3 = message_by_native(result, "44444444-4444-4444-8444-444444444403")
    assert sys3.metadata["kind"] == "compact_boundary"

    # the uuid-less user line gets a deterministic synthetic native_id
    synthetic = [f for f in messages
                 if f.data["native_id"].startswith("nolid-")]
    assert len(synthetic) == 1
    assert synthetic[0].data["body"] == "Follow up: also list affected hosts."

    # ToolCalls: paired results, status from is_error, fidelity full
    t1 = toolcall_by_native(result, "callu_01")
    assert t1.data["tool"] == "Read"
    assert t1.data["operation"] == "Read"
    assert t1.data["params"] == {"file_path": "/var/log/deploy.log"}
    assert t1.data["caller"] == "claude-code"
    assert t1.data["context"] is None
    assert t1.data["result"]["status"] == "success"
    assert t1.data["result"]["output"] == \
        "line 1 of deploy log\nline 2 of deploy log"
    assert t1.data["result"]["timestamp"] == "2026-09-10T06:40:03.000Z"
    assert t1.fidelity == "full"
    t2 = toolcall_by_native(result, "callu_02")
    assert t2.data["result"]["status"] == "error"
    assert "kind" not in t2.metadata  # kind is Message-only vocabulary

    # ConversationLog upsert: §4 shape, timestamps from first/last lines
    up = result.upserts[0]
    assert up["key"] == {"source": "claude", "session": MAIN_SESSION}
    assert up["data"]["parent_uuid"] is None
    assert up["data"]["items"] == []
    assert up["data"]["created_at"] == "2026-09-10T06:40:00.000Z"
    assert up["data"]["updated_at"] == "2026-09-10T06:40:13.000Z"
    assert up["data"]["title"] == "deploy-log-triage"
    assert up["data"]["etag"]
    assert up["data"]["source_status"] == "active"

    # Raw archival: byte-exact File fact in the AttachmentStore
    f = files[0]
    raw = path.read_bytes()
    assert f.data["filename"] == f"{MAIN_SESSION}.jsonl"
    assert f.data["mime_type"] == "application/x-ndjson"
    assert f.data["size"] == len(raw)
    assert f.data["sha256"] == hashlib.sha256(raw).hexdigest()
    stored = tmp_path / "attachments" / f.data["content_path"]
    assert stored.read_bytes() == raw  # byte-exact
    assert f.metadata["storage_root"] == str(tmp_path / "attachments")

    # originated_from edge: File -> ConversationLog (both endpoints exist)
    edges = relations(soil_db, "originated_from")
    assert len(edges) == 1
    assert edges[0]["source"] == f.uuid
    assert edges[0]["source_type"] == "item"
    assert edges[0]["target"] == fake_core.uuid_for(up["key"])
    assert edges[0]["target_type"] == "entity"

    # counters
    s = provider.last_summary
    assert s["messages_minted"] == 7
    assert s["toolcalls_minted"] == 2
    assert s["pairing_failures"] == 1  # callu_ghost orphan
    assert s["lines_unknown"] == 2     # ai-title + future-thing
    assert s["unknown_types"] == {"ai-title": 1, "future-thing": 1}
    assert s["unminted_lines"] == 4
    assert s["unminted_types"] == {
        "queue-operation": 1, "file-history-snapshot": 1,
        "attachment": 1, "last-prompt": 1,
    }
    assert s["edges_written"] == 1
    assert s["entities_upserted"] == 1

    # cursor fully advanced
    entry = read_state(provider)["files"][str(path)]
    assert entry["offset"] == len(raw)
    assert entry["size"] == len(raw)
    assert entry["inode"] == path.stat().st_ino


def test_second_tick_unchanged_mints_nothing(provider, drain, tmp_path):
    path = install_main_session(provider.projects_root)
    drain()
    before = read_state(provider)
    result = drain()
    assert result.facts == []
    assert result.upserts == []
    assert provider.last_summary["files_unchanged"] == 1
    assert read_state(provider) == before  # state untouched


def test_dedup_only_rescan_after_state_loss_yields_nothing(
        provider, drain, tmp_path):
    install_main_session(provider.projects_root)
    drain()
    # lose the cursor state: a full re-scan must be idempotent (§6)
    provider.state_path.unlink()
    result = drain()
    assert result.facts == []
    assert result.upserts == []
    assert provider.last_summary["facts_deduped"] == 9  # 7 M + 2 T
    assert provider.last_summary["archive_current"] == 1
    assert provider.last_summary["files_rescanned"] == 1
    state = read_state(provider)
    path_str = str(provider.projects_root / MAIN_PROJECT
                   / f"{MAIN_SESSION}.jsonl")
    assert state["files"][path_str]["offset"] == \
        state["files"][path_str]["size"]


def test_append_tick_mints_only_new_lines(provider, drain, soil_db,
                                          fake_core, tmp_path):
    path = install_main_session(provider.projects_root)
    drain()
    old_size = path.stat().st_size
    appended = fixture_bytes("append_lines.jsonl")
    with path.open("ab") as f:
        f.write(appended)

    result = drain()
    messages = by_type(result, "Message")
    assert len(messages) == 1
    m = messages[0]
    assert m.data["body"] == "Appended after the fact for the incremental test."
    assert m.metadata["cc_seq"] == 15  # zero-based index in the FILE
    assert m.metadata["cc_version"] == "2.2.0"

    # the upsert updates: same entity, new updated_at, created_at preserved
    assert len(result.upserts) == 1
    up = result.upserts[0]
    assert up["data"]["created_at"] == "2026-09-10T06:40:00.000Z"
    assert up["data"]["updated_at"] == "2026-09-10T06:43:00.000Z"

    # grown sha -> a NEW File fact superseding the old copy (§5)
    files = by_type(result, "File")
    assert len(files) == 1
    new_file = files[0]
    old_file_uuid = _first_file_uuid(soil_db)
    assert new_file.metadata["supersedes"] == old_file_uuid
    old_row = live_fact(soil_db, old_file_uuid)
    assert old_row["superseded_by"] == new_file.uuid
    sup = relations(soil_db, "supersedes")
    assert (new_file.uuid, old_file_uuid) in \
        [(r["source"], r["target"]) for r in sup]
    # the new copy has its own originated_from edge
    edges = relations(soil_db, "originated_from")
    assert any(e["source"] == new_file.uuid for e in edges)

    entry = read_state(provider)["files"][str(path)]
    assert entry["offset"] == path.stat().st_size > old_size


def _first_file_uuid(soil_db):
    from system.soil import Soil
    soil = Soil(soil_db)
    with soil:
        row = soil._get_connection().execute(
            "SELECT uuid FROM item WHERE _type = 'File' "
            "ORDER BY realized_at ASC LIMIT 1").fetchone()
        return row["uuid"]


def test_rewrite_supersedes_changed_message(provider, drain, soil_db,
                                            tmp_path):
    path = install_main_session(provider.projects_root)
    drain()
    old = message_by_native(drain.last, "11111111-1111-4111-8111-111111111101")

    # rewrite the first user line in place (size shrinks -> full re-scan)
    lines = path.read_text().splitlines()
    rec = json.loads(lines[2])
    rec["message"]["content"][0]["text"] = "Shortened."
    lines[2] = json.dumps(rec)
    path.write_text("\n".join(lines) + "\n")

    result = drain()
    assert provider.last_summary["facts_superseded"] == 1
    new = message_by_native(result, "11111111-1111-4111-8111-111111111101")
    assert new.data["body"] == "Shortened."
    assert new.uuid != old.uuid
    assert new.metadata["supersedes"] == old.uuid
    old_row = live_fact(soil_db, old.uuid)
    assert old_row["superseded_by"] == new.uuid
    sup = relations(soil_db, "supersedes")
    assert (new.uuid, old.uuid) in [(r["source"], r["target"]) for r in sup]
    # unchanged lines dedup, unchanged file bytes re-archive nothing
    assert provider.last_summary["facts_deduped"] == 8  # 6 M + 2 T
    assert len(result.upserts) == 1  # minted > 0 -> gate passes


def test_unpaired_tool_use_rewinds_then_mints(provider, drain, tmp_path):
    project = provider.projects_root / MAIN_PROJECT
    project.mkdir(parents=True)
    path = project / f"{TAIL_SESSION}.jsonl"
    path.write_bytes(fixture_bytes("tail_tool_use.jsonl"))

    first = drain()
    # tick 1: the user Message mints; the trailing unpaired tool_use is a
    # boundary artifact -> rewind, no ToolCall, no archival this tick
    assert len(by_type(first, "Message")) == 1
    assert by_type(first, "ToolCall") == []
    assert by_type(first, "File") == []
    assert provider.last_summary["pairing_rewinds"] == 1
    entry = read_state(provider)["files"][str(path)]
    assert entry["offset"] < entry["size"]

    # tick 2: the file did not grow -> crash artifact -> mint result=null
    second = drain()
    calls = by_type(second, "ToolCall")
    assert len(calls) == 1
    assert calls[0].data["result"] is None  # status/output null when unpaired
    assert calls[0].fidelity == "full"
    assert provider.last_summary["pairing_rewinds"] == 0
    # the rewind re-parse produced no duplicate Message
    assert by_type(second, "Message") == []
    # cursor settles at EOF and the settled bytes archive with their edge
    entry = read_state(provider)["files"][str(path)]
    assert entry["offset"] == entry["size"] == path.stat().st_size
    assert len(by_type(second, "File")) == 1


def test_retirement_after_grace_ticks(provider, drain, fake_core, tmp_path):
    path = install_main_session(provider.projects_root)
    drain()
    key = {"source": "claude", "session": MAIN_SESSION}
    path.unlink()

    # tick 2: absent once — inside the grace, no retire
    second = drain()
    assert second.retires == []
    assert read_state(provider)["files"][str(path)]["absent_ticks"] == 1
    # facts persist (they were observed; §6)
    assert len(by_type(second, "Message")) == 0

    # tick 3: grace reached -> retire op for the ConversationLog
    third = drain()
    assert len(third.retires) == 1
    assert third.retires[0] == {"op": "retire_entity",
                                "type": "ConversationLog", "key": key}
    state = read_state(provider)
    assert str(path) not in state["files"]
    assert state["retired_sessions"] == [json.dumps(key, sort_keys=True,
                                                    separators=(",", ":"))]
    assert provider.last_summary["entities_retired"] == 1

    # tick 4: nothing left to track, no second retire
    fourth = drain()
    assert fourth.retires == []


def test_reappearance_before_grace_resets_counter(provider, drain,
                                                  tmp_path):
    path = install_main_session(provider.projects_root)
    drain()
    raw = path.read_bytes()

    path.unlink()
    drain()  # absent_ticks -> 1
    path.write_bytes(raw)  # reappears with a new inode
    drain()  # full re-scan, dedup-only; the counter resets
    assert provider.last_summary["files_rescanned"] == 1
    assert read_state(provider)["files"][str(path)]["absent_ticks"] == 0

    path.unlink()
    second_absence = drain()
    # a fresh absence counts from 1 again — still inside the grace
    assert second_absence.retires == []
    assert read_state(provider)["files"][str(path)]["absent_ticks"] == 1


def test_no_resurrection_after_retirement(provider, drain, tmp_path):
    path = install_main_session(provider.projects_root)
    drain()
    path.unlink()
    drain()  # absent 1
    drain()  # retire
    assert provider.last_summary["entities_retired"] == 1

    path.write_bytes(fixture_bytes("main_session.jsonl"))  # it comes back
    result = drain()
    assert result.facts == []
    assert result.upserts == []
    assert provider.last_summary["files_retired_skipped"] == 1


def test_sidechain_child_log_and_edge(provider, drain, soil_db, fake_core):
    install_main_session(provider.projects_root)
    install_sidechain(provider.projects_root)
    result = drain()

    assert len(result.upserts) == 2
    parent_key = {"source": "claude", "session": MAIN_SESSION}
    child_key = {"source": "claude-sidechain", "session": MAIN_SESSION,
                 "agent": "agent-abc123def456"}
    assert result.upserts[0]["key"] == parent_key
    assert result.upserts[1]["key"] == child_key
    # data.parent_uuid = the parent ConversationLog's core uuid
    assert result.upserts[1]["data"]["parent_uuid"] == \
        fake_core.uuid_for(parent_key)
    # sidechain facts carry cc_sidechain; the child File carries cc_agent
    child_messages = [f for f in by_type(result, "Message")
                      if f.data["body"].startswith("Subagent task")
                      or f.data["body"].startswith("Found two failing")]
    assert len(child_messages) == 2
    for f in child_messages:
        assert f.metadata["cc_sidechain"] is True
        assert f.metadata["cc_session_id"] == MAIN_SESSION
    main_file = next(f for f in by_type(result, "File")
                     if f.data["filename"] == f"{MAIN_SESSION}.jsonl")
    child_file = next(f for f in by_type(result, "File")
                      if f.data["filename"] == "agent-abc123def456.jsonl")
    assert child_file.metadata["cc_agent"] == "agent-abc123def456"
    # each raw copy edges to ITS OWN log
    edges = relations(soil_db, "originated_from")
    assert {(e["source"], e["target"]) for e in edges} == {
        (main_file.uuid, fake_core.uuid_for(parent_key)),
        (child_file.uuid, fake_core.uuid_for(child_key)),
    }


def test_orphaned_sidechain_parent_uuid_null(provider, drain, fake_core):
    install_sidechain(provider.projects_root)  # no main transcript at all
    result = drain()
    assert len(result.upserts) == 1
    up = result.upserts[0]
    assert up["key"]["agent"] == "agent-abc123def456"
    assert up["data"]["parent_uuid"] is None  # the branch point is gone
    assert len(by_type(result, "Message")) == 2


def test_sidechain_child_retires_independently(provider, drain, fake_core):
    install_main_session(provider.projects_root)
    side = install_sidechain(provider.projects_root)
    drain()
    side.unlink()
    drain()  # absent 1
    result = drain()  # grace reached for the CHILD only
    assert len(result.retires) == 1
    assert result.retires[0]["key"] == {
        "source": "claude-sidechain", "session": MAIN_SESSION,
        "agent": "agent-abc123def456"}
    # the retired set holds exactly the child key; the parent still tracks
    child_key = {"source": "claude-sidechain", "session": MAIN_SESSION,
                 "agent": "agent-abc123def456"}
    assert read_state(provider)["retired_sessions"] == [
        json.dumps(child_key, sort_keys=True, separators=(",", ":"))]
    assert str(provider.projects_root / MAIN_PROJECT
               / f"{MAIN_SESSION}.jsonl") in read_state(provider)["files"]


def _sidechain_variant(tag: bytes) -> bytes:
    """The sidechain fixture with per-agent line uuids — real sidechain
    events are unique per line, so two sidechains of one session never
    dedup against each other (the fixture's frozen uuids would)."""
    return (
        fixture_bytes("sidechain_agent.jsonl")
        .replace(b"77777777-7777-4777-8777-777777777701",
                 b"77777777-7777-4777-8777-7777777777" + tag)
        .replace(b"88888888-8888-4888-8888-888888888801",
                 b"88888888-8888-4888-8888-8888888888" + tag)
    )


def test_two_sidechains_parent_lookup_unambiguous(provider, drain, soil_db,
                                                  fake_core):
    """Regression (live backfill failure): core.entity.find_by_data
    matches SUBSET semantics (json_extract equality per provided field),
    so with the old shared source value the parent probe
    {source:'claude', session} also matched sidechain children — the
    second child's _upsert_log lookup raised "ambiguous natural key: 2
    ConversationLog entities match" once main + one child were already in
    Core. The source split (children = 'claude-sidechain') makes the key
    spaces disjoint; the FakeCore mirror reproduces the real lookup
    semantics so this test fails under the old key shape."""
    install_main_session(provider.projects_root)
    install_sidechain(provider.projects_root, agent="agent-aaaa111111",
                      content=_sidechain_variant(b"a1"))
    parent_key = {"source": "claude", "session": MAIN_SESSION}
    child_a = {"source": "claude-sidechain", "session": MAIN_SESSION,
               "agent": "agent-aaaa111111"}
    child_b = {"source": "claude-sidechain", "session": MAIN_SESSION,
               "agent": "agent-bbbb222222"}

    first = drain()
    assert [u["key"] for u in first.upserts] == [parent_key, child_a]
    assert first.upserts[1]["data"]["parent_uuid"] == \
        fake_core.uuid_for(parent_key)

    # tick 2: a SECOND sidechain appears — the parent probe now runs
    # against a Core already holding main + child A (the live-failure
    # sequence; under the old shared source this raised ValueError).
    # Its lines carry their own uuids (real sidechain events are unique),
    # so its facts mint fresh instead of deduping against child A.
    install_sidechain(provider.projects_root, agent="agent-bbbb222222",
                      content=_sidechain_variant(b"b2"))
    second = drain()
    assert [u["key"] for u in second.upserts] == [child_b]
    assert second.upserts[0]["data"]["parent_uuid"] == \
        fake_core.uuid_for(parent_key)
    assert second.upserts[0]["data"]["source"] == "claude-sidechain"

    # all three entities exist with the right keys, and each raw copy
    # edges to its OWN log
    for key in (parent_key, child_a, child_b):
        assert fake_core.uuid_for(key) is not None
    edges = relations(soil_db, "originated_from")
    assert len(edges) == 3
    assert {e["target"] for e in edges} == {
        fake_core.uuid_for(parent_key),
        fake_core.uuid_for(child_a),
        fake_core.uuid_for(child_b),
    }

    # tick 3 unchanged: quiet; a state-loss full re-scan (the upsert and
    # retire lookup paths against all three live entities) stays
    # unambiguous and yields nothing
    third = drain()
    assert third.facts == [] and third.upserts == []
    provider.state_path.unlink()
    fourth = drain()
    assert fourth.facts == [] and fourth.upserts == []


def test_unminted_only_session_still_archives(provider, drain, soil_db,
                                              tmp_path):
    project = provider.projects_root / MAIN_PROJECT
    project.mkdir(parents=True)
    path = project / f"{UNMINTED_SESSION}.jsonl"
    path.write_bytes(fixture_bytes("unminted_only.jsonl"))

    result = drain()
    # no mintable lines: no facts, no ConversationLog — but the as-is
    # archival ruling still preserves the bytes
    assert result.facts
    assert len(by_type(result, "File")) == 1
    assert result.upserts == []
    assert provider.last_summary["edges_unresolved"] == 1
    assert relations(soil_db, "originated_from") == []
    entry = read_state(provider)["files"][str(path)]
    assert entry["offset"] == entry["size"]

    second = drain()
    assert second.facts == []  # cursor skip; nothing churns

    # a state-loss full rescan must NOT mint an entity either: no facts
    # were ever contributed, so the crash-repair trigger (absent entity +
    # deduped facts) stays closed (§4 gate exact)
    provider.state_path.unlink()
    third = drain()
    assert third.upserts == []
    assert third.facts == []


def test_capped_toolcall_is_summary_fidelity(provider, drain, tmp_path):
    project = provider.projects_root / MAIN_PROJECT
    project.mkdir(parents=True)
    path = project / "0badcafe-0000-4000-8000-00000000beef.jsonl"
    path.write_bytes(fixture_bytes("capped_tool.jsonl"))

    result = drain()
    calls = by_type(result, "ToolCall")
    assert len(calls) == 1
    output = calls[0].data["result"]["output"]
    marker = CAP_MARKER.format(elided=3808)  # 12000 - 2*4096
    assert marker in output
    assert output.startswith("HEAD:")
    assert output.endswith(":TAIL")
    assert len(output.encode("utf-8")) == \
        4096 + len(marker.encode("utf-8")) + 4096
    assert calls[0].fidelity == "summary"
    assert provider.last_summary["caps_applied"] == 1


def test_crash_mid_tick_keeps_cursor_and_dedup_recovers(
        provider, drain, soil_db, tmp_path, fake_core):
    path = install_main_session(provider.projects_root)
    with pytest.raises(RuntimeError, match="simulated crash"):
        drain(_raise_on=5)  # dies on the 5th yield
    # four facts committed before the crash; the cursor NEVER advanced
    # (advance-only-on-clean: no state file was even written)
    state_path = Path(provider.state_path)
    assert not state_path.exists() \
        or str(path) not in json.loads(state_path.read_text())["files"]
    assert fake_core.entities == {}  # the upsert never ran

    # the next tick re-scans the whole file; dedup absorbs the committed 4
    result = drain()
    assert len(by_type(result, "Message")) == 3   # only the remainder mints
    assert len(by_type(result, "ToolCall")) == 2
    assert provider.last_summary["facts_deduped"] == 4
    assert len(result.upserts) == 1               # minted > 0 -> gate passes
    assert count_live(soil_db, "Message") == 7    # exactly, no duplicates
    assert count_live(soil_db, "ToolCall") == 2
    assert count_live(soil_db, "File") == 1
    entry = read_state(provider)["files"][str(path)]
    assert entry["offset"] == entry["size"] == path.stat().st_size


def test_crash_before_entity_upsert_self_heals(provider, drain, soil_db,
                                               fake_core):
    """Regression (live backfill failure #2): run 1 committed a
    sidechain's FACTS but died at its entity upsert (no cursor advance).
    Run 2 rescanned: every fact deduped -> minted=0 -> the old
    `if minted:` gate skipped the upsert, so the child entity stayed
    missing forever and its raw-File origin edge logged edges_unresolved.
    The absence-triggered repair (entity missing + this scan deduped
    facts) makes crash recovery self-healing."""
    install_main_session(provider.projects_root)
    install_sidechain(provider.projects_root)
    parent_key = {"source": "claude", "session": MAIN_SESSION}
    child_key = {"source": "claude-sidechain", "session": MAIN_SESSION,
                 "agent": "agent-abc123def456"}

    # yields: main = 7 M + 2 T + upsert + File (1..11); sidechain =
    # 2 M + upsert + File (12..15). Crash ON yield 14 = the runtime died
    # before the sidechain entity committed; its 2 facts and the main
    # scan are already in Soil, the cursor never advanced.
    with pytest.raises(RuntimeError, match="simulated crash"):
        drain(_raise_on=14)
    assert fake_core.uuid_for(parent_key) is not None      # main healed ok
    assert fake_core.uuid_for(child_key) is None           # child never was
    assert count_live(soil_db, "Message") == 9             # 7 main + 2 side

    # tick 2: full rescan; every fact dedups (minted=0) but the absent
    # child entity repairs itself, and its raw File archives + edges
    second = drain()
    assert [u["key"] for u in second.upserts] == [child_key]
    assert second.upserts[0]["data"]["parent_uuid"] == \
        fake_core.uuid_for(parent_key)
    assert [f._type for f in second.facts] == ["File"]  # raw copy only
    summary = provider.last_summary
    # only the sidechain rescans: the main file's scan COMPLETED before
    # the crash, so its cursor was saved (advance-only-on-clean is per
    # file) and tick 2 skips it as unchanged
    assert summary["facts_deduped"] == 2                  # the sidechain's 2 M
    assert summary["files_unchanged"] == 1
    assert summary["edges_written"] == 1
    assert summary["edges_unresolved"] == 0               # the old symptom
    edges = relations(soil_db, "originated_from")
    assert {e["target"] for e in edges} == {
        fake_core.uuid_for(parent_key), fake_core.uuid_for(child_key)}

    # tick 3: entity present + nothing minted -> no churn (gate intact)
    third = drain()
    assert third.facts == [] and third.upserts == []


def test_corrupt_state_recovers_via_rescan(provider, drain, tmp_path):
    install_main_session(provider.projects_root)
    provider.state_path.write_text("{corrupt")
    result = drain()
    assert len(by_type(result, "Message")) == 7
    assert provider.state_path.with_suffix(".corrupt").exists()


def test_missing_projects_root_is_a_clean_empty_tick(provider, drain):
    import shutil
    shutil.rmtree(provider.projects_root)
    result = drain()
    assert result.facts == []
    assert result.upserts == []
    assert result.retires == []


def test_tool_pairing_across_ticks_after_rewind(provider, drain, tmp_path):
    """The boundary case end-to-end: the result arrives BETWEEN the rewind
    tick and the next scan, and the pair resolves with no churn."""
    project = provider.projects_root / MAIN_PROJECT
    project.mkdir(parents=True)
    path = project / f"{TAIL_SESSION}.jsonl"
    path.write_bytes(fixture_bytes("tail_tool_use.jsonl"))
    drain()  # rewind tick
    with path.open("ab") as f:
        f.write(json.dumps({
            "parentUuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa01",
            "isSidechain": False, "userType": "external",
            "cwd": "/home/dev/proj", "sessionId": TAIL_SESSION,
            "uuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa02",
            "timestamp": "2026-09-10T06:42:02.000Z", "type": "user",
            "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "callu_09",
                 "content": "lint clean", "is_error": False}]},
            "gitBranch": "main", "version": "2.1.0",
        }).encode() + b"\n")

    result = drain()
    calls = by_type(result, "ToolCall")
    assert len(calls) == 1  # minted ONCE, with the result filled
    assert calls[0].data["result"]["status"] == "success"
    assert calls[0].data["result"]["output"] == "lint clean"
    assert calls[0].metadata["cc_seq"] == 1  # the tool_use line's index
    assert calls[0].data["result"]["timestamp"] == "2026-09-10T06:42:02.000Z"
    assert by_type(result, "Message") == []  # no duplicate user Message
