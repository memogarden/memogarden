"""Discovery walk + JSONL line grammar (README §3): the uuid gate, the
munged-dir rule, sidechain lane, partial-tail windows, and the typed
per-line dispatch."""

from claude_importer import reader

from conftest import fixture_bytes


def test_discovery_munged_dirs_and_uuid_gate(tmp_path):
    root = tmp_path / "projects"
    good = root / "-home-dev-proj"
    good.mkdir(parents=True)
    main = good / "00000000-0000-4000-8000-00000000cafe.jsonl"
    main.write_bytes(fixture_bytes("main_session.jsonl"))
    # non-uuid file directly under the project dir — never a transcript
    (good / "notes.jsonl").write_text("{}\n")
    (good / "abc.jsonl").write_text("{}\n")  # too short for the uuid gate
    # sidechain tree for the same session
    subagents = good / "00000000-0000-4000-8000-00000000cafe" / "subagents"
    subagents.mkdir(parents=True)
    (subagents / "agent-abc123def456.jsonl").write_text("{}\n")
    (subagents / "agent-abc123def456.meta.json").write_text("{}")
    # uuid dir WITHOUT a main file — orphaned sidechain tree, still listed
    orphan = root / "-home-dev-proj" / "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
    (orphan / "subagents").mkdir(parents=True)
    (orphan / "subagents" / "agent-deadbeef01.jsonl").write_text("{}\n")
    # unmunged dir — never enumerated (the 20GB stray repo-copy rule)
    stray = root / "memogarden"
    stray.mkdir()
    (stray / "00000000-0000-4000-8000-00000000cafe.jsonl").write_text("{}\n")
    # non-uuid subdir — never walked
    (good / "memory").mkdir()

    refs = reader.discover(root)
    got = [(r.session_id, r.agent) for r in refs]
    assert got == [
        ("00000000-0000-4000-8000-00000000cafe", None),          # main first
        ("00000000-0000-4000-8000-00000000cafe", "agent-abc123def456"),
        ("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee", "agent-deadbeef01"),
    ]
    assert all(r.project == "-home-dev-proj" for r in refs)
    assert refs[0].path == main


def test_discovery_missing_root(tmp_path):
    assert reader.discover(tmp_path / "nope") == []


def test_natural_key_for_path(tmp_path):
    root = tmp_path / "projects"
    main = root / "-p" / "00000000-0000-4000-8000-00000000cafe.jsonl"
    side = (root / "-p" / "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee" / "subagents"
            / "agent-x1.jsonl")
    assert reader.natural_key_for_path(str(main), root) == {
        "source": "claude", "session": "00000000-0000-4000-8000-00000000cafe"}
    assert reader.natural_key_for_path(str(side), root) == {
        "source": "claude-sidechain",
        "session": "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
        "agent": "agent-x1"}
    assert reader.natural_key_for_path(str(tmp_path / "other.jsonl"), root) \
        is None


def test_read_window_stops_at_last_complete_newline(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_bytes(b'{"a":1}\n{"b":2}\n{"par')
    window, end = reader.read_window(path, 0)
    assert window == b'{"a":1}\n{"b":2}'
    assert end == 16  # just past the second newline (7+1+7+1)
    # a scan from the end offset finds nothing complete
    window2, end2 = reader.read_window(path, end)
    assert window2 == b""
    assert end2 == end


def test_read_window_no_complete_line(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_bytes(b'{"partial"')
    window, end = reader.read_window(path, 0)
    assert window == b""
    assert end == 0


def test_read_window_resumes_from_offset(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_bytes(b'{"a":1}\n{"b":2}\n')
    window, end = reader.read_window(path, 8)
    assert window == b'{"b":2}'
    assert end == 16


def test_count_newlines_before(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_bytes(b'{"a":1}\n{"b":2}\n{"c":3}\n')
    assert reader.count_newlines_before(path, 0) == 0
    assert reader.count_newlines_before(path, 8) == 1
    assert reader.count_newlines_before(path, 16) == 2
    assert reader.count_newlines_before(path, 25) == 3


def test_first_line_timestamp(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_bytes(fixture_bytes("main_session.jsonl"))
    assert reader.first_line_timestamp(path) == "2026-09-10T06:40:00.000Z"
    (tmp_path / "bad.jsonl").write_bytes(b"not json\n")
    assert reader.first_line_timestamp(tmp_path / "bad.jsonl") is None


def test_parse_line_assistant_blocks():
    lines = fixture_bytes("main_session.jsonl").decode().splitlines()
    parsed = reader.parse_line(lines[3].encode(), 3, 100)
    assert parsed.type == "assistant"
    assert parsed.seq == 3
    assert parsed.offset == 100
    assert parsed.line_uuid == "22222222-2222-4222-8222-222222222201"
    assert parsed.sender == "assistant"
    assert parsed.body == ("Checking the deploy log now.\n"
                           "Second line of the same turn.")
    assert parsed.thinking == "The deploy log likely names the failing step."
    assert parsed.kind == "text"
    assert [t["id"] for t in parsed.tool_uses] == ["callu_01", "callu_02"]
    assert parsed.tool_results == []
    assert parsed.skip_class is None


def test_parse_line_user_tool_result_only():
    lines = fixture_bytes("main_session.jsonl").decode().splitlines()
    parsed = reader.parse_line(lines[4].encode(), 4, 0)
    assert parsed.type == "user"
    assert parsed.body is None  # tool-result-only user line: no Message
    assert [t["tool_use_id"] for t in parsed.tool_results] == \
        ["callu_01", "callu_02"]


def test_parse_line_user_string_content():
    lines = fixture_bytes("main_session.jsonl").decode().splitlines()
    parsed = reader.parse_line(lines[13].encode(), 13, 0)
    assert parsed.body == "Follow up: also list affected hosts."
    assert parsed.line_uuid is None  # the synthetic-native-id case


def test_parse_line_system_subtypes():
    lines = fixture_bytes("main_session.jsonl").decode().splitlines()
    info = reader.parse_line(lines[6].encode(), 6, 0)
    assert (info.sender, info.message_type, info.kind) == \
        ("system", "system", "informational")
    assert info.body == "Hook ran successfully"
    err = reader.parse_line(lines[7].encode(), 7, 0)
    assert err.kind == "api_error"
    boundary = reader.parse_line(lines[8].encode(), 8, 0)
    assert boundary.kind == "compact_boundary"


def test_parse_line_dispositions():
    lines = fixture_bytes("main_session.jsonl").decode().splitlines()
    unminted = {1: "file-history-snapshot", 9: "attachment",
                10: "last-prompt", 0: "queue-operation"}
    for idx, ltype in unminted.items():
        parsed = reader.parse_line(lines[idx].encode(), idx, 0)
        assert parsed.skip_class == "unminted", (idx, parsed.type)
        assert parsed.type == ltype
    unknown = reader.parse_line(lines[11].encode(), 11, 0)  # ai-title
    assert unknown.skip_class == "unknown"
    future = reader.parse_line(lines[12].encode(), 12, 0)  # future-thing
    assert future.skip_class == "unknown"
    assert future.type == "future-thing"


def test_parse_line_sidechain_flag():
    lines = fixture_bytes("sidechain_agent.jsonl").decode().splitlines()
    parsed = reader.parse_line(lines[0].encode(), 0, 0)
    assert parsed.sidechain is True
    assert parsed.session_id == "00000000-0000-4000-8000-00000000cafe"


def test_parse_window_counts_and_seq_continuity():
    segments = [
        b'{"type":"queue-operation","operation":"enqueue"}',   # seq 0
        b'',                                                    # blank: seq 1
        b'not json at all',                                     # seq 2: error
        b'{"type":"ai-title","title":"t"}',                     # seq 3 unknown
        b'{"type":"user","uuid":"u","timestamp":"ts1",'
        b'"sessionId":"s","message":{"content":'
        b'[{"type":"text","text":"hi"}]}}',                     # seq 4 minted
    ]
    raw = b"\n".join(segments) + b"\n"  # windows never carry a partial tail
    lines, errors, skips = reader.parse_window(raw, 10, 0)
    assert errors == 1
    minted = [l for l in lines if l.skip_class is None]
    assert len(minted) == 1
    assert minted[0].seq == 14  # 10 (start) + line position 4
    expected_offset = sum(len(seg) + 1 for seg in segments[:4])
    assert minted[0].offset == expected_offset
    assert skips == {
        "queue-operation": 1,
        "__unknown__:ai-title": 1,
    }


def test_parse_window_slug_last_wins():
    raw = (
        b'{"type":"user","slug":"first","message":{"content":'
        b'[{"type":"text","text":"a"}]}}\n'
        b'{"type":"assistant","slug":"second","message":{"content":'
        b'[{"type":"text","text":"b"}]}}\n'
    )
    lines, _, _ = reader.parse_window(raw, 0, 0)
    assert [l.slug for l in lines] == ["first", "second"]
