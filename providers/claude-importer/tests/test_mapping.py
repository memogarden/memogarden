"""§4 mapping tables — exact field names, cap behavior, supersede keys."""

import hashlib
import json

from claude_importer.mapping import (
    CALLER,
    CAP_MARKER,
    PROVIDER,
    SOURCE,
    cap_output,
    content_hash,
    conversationlog_key,
    conversationlog_source,
    conversationlog_upsert,
    fact_metadata,
    file_data,
    file_metadata,
    fill_tool_result,
    message_data,
    normalize_text,
    retire_op,
    synthetic_native_id,
    toolcall_data,
)


def test_message_data_exact_fields():
    data = message_data(native_id="u1", sender="user", channel="sess",
                        body="hello")
    assert data == {
        "native_id": "u1",
        "sender": "user",
        "recipient": None,
        "channel": "sess",
        "message_type": "text",
        "in_reply_to": None,
        "subject": None,
        "fragments": [],
        "content_type": "text/plain",
        "body": "hello",
    }


def test_toolcall_data_exact_fields():
    data = toolcall_data(native_id="callu_01", name="Read",
                         params={"file_path": "/x"})
    assert data == {
        "native_id": "callu_01",
        "tool": "Read",
        "operation": "Read",  # single-tier vocabulary — mirrored
        "params": {"file_path": "/x"},
        "caller": CALLER,
        "context": None,
        "result": None,
    }


def test_toolcall_params_non_dict_becomes_empty():
    data = toolcall_data(native_id="t", name="Bash", params="not a dict")
    assert data["params"] == {}


def test_fill_tool_result_status_and_cap():
    data = toolcall_data(native_id="t", name="Bash", params={})
    capped = fill_tool_result(
        data,
        result_block={"tool_use_id": "t", "content": "boom",
                      "is_error": True},
        timestamp="2026-09-10T00:00:00.000Z",
        cap_bytes=4096,
    )
    assert capped is False
    assert data["result"] == {
        "status": "error",
        "output": "boom",
        "timestamp": "2026-09-10T00:00:00.000Z",
    }


def test_fill_tool_result_success_when_no_is_error():
    data = toolcall_data(native_id="t", name="Bash", params={})
    fill_tool_result(data, result_block={"tool_use_id": "t", "content": "ok"},
                     timestamp=None, cap_bytes=4096)
    assert data["result"]["status"] == "success"


def test_cap_output_short_passes_through():
    out, capped = cap_output("short", 4096)
    assert out == "short"
    assert capped is False


def test_cap_output_exact_budget_uncapped():
    text = "y" * 8192  # exactly 2 * cap
    out, capped = cap_output(text, 4096)
    assert out == text
    assert capped is False


def test_cap_output_head_tail_marker():
    text = "HEAD:" + "x" * 11990 + ":TAIL"  # 12000 bytes, all ASCII
    out, capped = cap_output(text, 4096)
    assert capped is True
    marker = CAP_MARKER.format(elided=12000 - 8192)
    assert marker == "\n…[claude-importer: elided 3808 bytes]…\n"
    assert out == "HEAD:" + "x" * 4091 + marker + "x" * 4091 + ":TAIL"
    assert len(out.encode("utf-8")) == 4096 + len(marker.encode("utf-8")) + 4096


def test_normalize_text_variants():
    assert normalize_text("plain") == "plain"
    assert normalize_text(None) == ""
    assert normalize_text(["a", "b"]) == "a\nb"
    assert normalize_text([{"type": "text", "text": "t1"},
                           {"type": "image", "url": "u"}]) == \
        "t1\n" + json.dumps({"type": "image", "url": "u"})
    assert normalize_text({"k": 1}) == json.dumps({"k": 1})
    assert normalize_text(42) == "42"


def test_content_hash_is_canonical_sha256():
    d = {"b": 1, "a": 2}
    expected = hashlib.sha256(
        json.dumps(d, sort_keys=True, ensure_ascii=False,
                   default=str).encode("utf-8")).hexdigest()
    assert content_hash(d) == expected
    assert content_hash({"a": 2, "b": 1}) == expected  # order-insensitive


def test_synthetic_native_id_deterministic_and_seq_sensitive():
    a = synthetic_native_id("s", 7, "user", "body")
    assert a == synthetic_native_id("s", 7, "user", "body")
    assert a != synthetic_native_id("s", 8, "user", "body")
    assert a.startswith("nolid-")


def test_fact_metadata_envelope():
    data = {"x": 1}
    meta = fact_metadata(
        session_id="sess", project="-home-dev-proj", seq=3, data=data,
        scanned_at="2026-09-10T00:00:00Z", git_branch="main",
        version="2.1.0", sidechain=True, kind="api_error",
        thinking="thought", supersedes="old-uuid",
    )
    assert meta["provider"] == PROVIDER
    assert meta["source"] == SOURCE
    assert meta["cc_session_id"] == "sess"
    assert meta["cc_project"] == "-home-dev-proj"
    assert meta["cc_seq"] == 3
    assert meta["cc_git_branch"] == "main"
    assert meta["cc_version"] == "2.1.0"
    assert meta["cc_sidechain"] is True
    assert meta["kind"] == "api_error"
    assert meta["thinking"] == "thought"
    assert meta["supersedes"] == "old-uuid"
    assert meta["content_hash"] == content_hash(data)
    assert meta["scanned_at"] == "2026-09-10T00:00:00Z"


def test_fact_metadata_omits_absent_keys():
    meta = fact_metadata(session_id="s", project="p", seq=0,
                         data={}, scanned_at="t")
    for absent in ("cc_git_branch", "cc_version", "cc_sidechain", "cc_agent",
                   "kind", "thinking", "supersedes"):
        assert absent not in meta


def test_file_fact_shapes():
    data = file_data(filename="s.jsonl", size=10, sha256="ab" * 32,
                     content_path="ab/cd/x")
    assert data == {
        "filename": "s.jsonl",
        "mime_type": "application/x-ndjson",
        "size": 10,
        "sha256": "ab" * 32,
        "content_path": "ab/cd/x",
        "title": "s.jsonl",
    }
    meta = file_metadata(session_id="s", project="p",
                         scanned_at="t", storage_root="/store",
                         sidechain=True, agent="agent-x", supersedes="old")
    assert meta == {
        "provider": PROVIDER,
        "source": SOURCE,
        "cc_session_id": "s",
        "cc_project": "p",
        "storage_root": "/store",
        "scanned_at": "t",
        "cc_sidechain": True,
        "cc_agent": "agent-x",
        "supersedes": "old",
    }


def test_conversationlog_key_main_vs_sidechain():
    assert conversationlog_key("s") == {"source": "claude", "session": "s"}
    assert conversationlog_key("s", "agent-x") == {
        "source": "claude-sidechain", "session": "s", "agent": "agent-x"}


def test_conversationlog_key_spaces_disjoint_under_subset_semantics():
    """Regression (live backfill): find_by_data matches SUBSET semantics,
    so a 2-component main key {source, session} used to also match
    sidechain children (shared source value) — any session with 2+
    sidechains raised 'ambiguous natural key' on the parent probe. The
    source split must make every cross-matching impossible: neither key
    space can ever subset-match the other's rows."""
    main_key = conversationlog_key("s")
    child_row = conversationlog_key("s", "agent-x")  # stored child data
    main_row = conversationlog_key("s")              # stored main data
    # the main KEY query against a CHILD row fails on source
    assert not all(child_row.get(f) == v for f, v in main_key.items())
    # the child KEY query against a MAIN row fails on source (and agent)
    assert not all(main_row.get(f) == v for f, v in child_row.items())
    # and the split is deterministic in the source value only
    assert conversationlog_source(None) == "claude"
    assert conversationlog_source("agent-x") == "claude-sidechain"


def test_conversationlog_upsert_shape():
    up = conversationlog_upsert(
        session_id="s", agent=None, project="p", parent_uuid=None,
        created_at="2026-09-10T00:00:00Z", updated_at="2026-09-10T01:00:00Z",
        title="slug",
    )
    assert up["op"] == "upsert_entity"
    assert up["type"] == "ConversationLog"
    assert up["key"] == {"source": "claude", "session": "s"}
    data = up["data"]
    # natural key flat in data (runtime find_by_data convention)
    assert data["source"] == "claude"
    assert data["session"] == "s"
    assert data["parent_uuid"] is None
    assert data["items"] == []
    assert data["summary"] is None
    assert data["collapsed"] is False
    assert data["title"] == "slug"
    assert data["cc_project"] == "p"
    assert data["created_at"] == "2026-09-10T00:00:00Z"
    assert data["updated_at"] == "2026-09-10T01:00:00Z"
    assert data["source_status"] == "active"
    assert isinstance(data["etag"], str)
    # metadata is disjoint from data (runtime collision guard)
    assert not (set(up["data"]) & set(up["metadata"]))
    # agent rides data only for sidechains; the sidechain source value
    # carries the key-plane split (payload and key can never drift)
    assert "agent" not in data
    side = conversationlog_upsert(
        session_id="s", agent="agent-x", project="p", parent_uuid="core_1",
        created_at=None, updated_at=None, title=None,
    )
    assert side["data"]["agent"] == "agent-x"
    assert side["data"]["parent_uuid"] == "core_1"
    assert side["key"]["agent"] == "agent-x"
    assert side["data"]["source"] == side["key"]["source"] == \
        "claude-sidechain"


def test_conversationlog_etag_tracks_updated_at():
    kwargs = dict(session_id="s", agent=None, project="p", parent_uuid=None,
                  created_at="c", updated_at="u1", title="t")
    etag1 = conversationlog_upsert(**kwargs)["data"]["etag"]
    kwargs["updated_at"] = "u2"
    etag2 = conversationlog_upsert(**kwargs)["data"]["etag"]
    assert etag1 != etag2


def test_retire_op_shape():
    op = retire_op("s")
    assert op == {"op": "retire_entity", "type": "ConversationLog",
                  "key": {"source": "claude", "session": "s"}}
    assert retire_op("s", "agent-x")["key"]["agent"] == "agent-x"
