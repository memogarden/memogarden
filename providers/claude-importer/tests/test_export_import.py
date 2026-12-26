"""claude_export_import tests — SYNTHETIC export-shaped fixtures built
in-code (never real conversation content), run against temp Soil/Core
databases via the RFC-004 env resolution the script uses.

Covered: mint counts + exact Message/ToolCall mapping (body = text
blocks, NOT the display ``text`` field), tool pairing incl. the null-id
positional join + one capped output (fidelity summary), orphan +
skipped-block counters, ConversationLog entity keys/data, idempotent
re-run, supersede-on-change (both halves), dry-run zero-writes,
--limit.
"""

import hashlib
import io
import json
import sqlite3
import zipfile

import pytest

from system.core import get_core, init_db
from system.soil import Soil

import claude_export_import as cx

# synthetic uuid-shaped ids (uuid spaces in the real export are disjoint
# across conversations — verified; the fixture mirrors that)
CONV_A = "aaaaaaa1-0000-4000-8000-0000000000a1"
CONV_B = "bbbbbbb2-0000-4000-8000-0000000000b2"
MSG_A_HUMAN = "ccccccc3-0000-4000-8000-0000000000c1"
MSG_A_ASST = "ddddddd4-0000-4000-8000-0000000000d1"
MSG_B_HUMAN = "eeeeeee5-0000-4000-8000-0000000000e1"
MSG_B_ASST = "fffffff6-0000-4000-8000-0000000000f1"
TOOL_A = "toolu_fixture_pair_0001"
TOOL_B_UNPAIRED = "toolu_fixture_unpaired_1"
TOOL_ORPHAN_RESULT = "toolu_fixture_orphan_01"

A_CREATED = "2026-01-24T13:45:49.845158Z"
A_ASST_CREATED = "2026-01-24T13:45:52.100001Z"
ROOT_SENTINEL = "00000000-0000-4000-8000-000000000000"

# > 2 * the 4096 cap: the tool output that must land capped
HUGE_OUTPUT = "R" * 10000


def _human_message(uuid, text, created, parent=ROOT_SENTINEL):
    return {
        "uuid": uuid,
        "text": text,
        "sender": "human",
        "created_at": created,
        "updated_at": created,
        "parent_message_uuid": parent,
        "content": [{"type": "text", "text": text}],
        "attachments": [],
        "files": [],
    }


def _conversation_a():
    """Normal pair: human turn + assistant turn with thinking, a text
    answer, and a tool_use/tool_result pair whose output gets capped."""
    return {
        "uuid": CONV_A,
        "name": "Fixture conversation",
        "summary": "A synthetic fixture summary",
        "created_at": "2026-01-24T13:45:48.000000Z",
        "updated_at": "2026-01-26T11:20:05.000000Z",
        "account": {"account_id": "fixture-account"},
        "chat_messages": [
            _human_message(MSG_A_HUMAN, "Please summarize the report.",
                           A_CREATED),
            {
                "uuid": MSG_A_ASST,
                # display string mixing thinking — deliberately NOT the
                # joined text blocks (the verified assistant shape)
                "text": "The user wants a summary of the fixture report.",
                "sender": "assistant",
                "created_at": A_ASST_CREATED,
                "updated_at": A_ASST_CREATED,
                "parent_message_uuid": MSG_A_HUMAN,
                "content": [
                    {"type": "thinking",
                     "thinking": "I should summarize the fixture report."},
                    {"type": "text",
                     "text": "Summary: revenue up 10 percent."},
                    {"type": "tool_use", "id": TOOL_A,
                     "name": "report_reader",
                     "input": {"report_id": "q4"}},
                    {"type": "tool_result", "tool_use_id": TOOL_A,
                     "content": [{"type": "text", "text": HUGE_OUTPUT}],
                     "is_error": False},
                ],
                "attachments": [{"file_name": "notes.txt",
                                 "file_size": 3,
                                 "file_type": "text/plain",
                                 "extracted_content": "synthetic"}],
                "files": [{"file_name": "report.pdf",
                           "file_uuid": "file-fixture-1"}],
            },
        ],
    }


def _conversation_b():
    """Token_budget + injected_prompt_block skips, a null-id tool pair
    (positional join), an unpaired tool_use (result=null), and an orphan
    tool_result (pairing failure). The assistant turn has NO text blocks
    -> no Message."""
    return {
        "uuid": CONV_B,
        "name": None,
        "summary": None,
        "created_at": "2026-02-01T10:00:00.000000Z",
        "updated_at": "2026-02-01T10:05:00.000000Z",
        "account": {"account_id": "fixture-account"},
        "chat_messages": [
            _human_message(MSG_B_HUMAN, "Search for the missing file.",
                           "2026-02-01T10:00:01.000000Z"),
            {
                "uuid": MSG_B_ASST,
                "text": "",
                "sender": "assistant",
                "created_at": "2026-02-01T10:00:05.000000Z",
                "updated_at": "2026-02-01T10:00:05.000000Z",
                "parent_message_uuid": MSG_B_HUMAN,
                "content": [
                    {"type": "token_budget", "remaining": 7},
                    {"type": "injected_prompt_block",
                     "prompt": "synthetic injected instructions"},
                    {"type": "tool_use", "id": None,
                     "name": "web_search", "input": {"query": "fixture"}},
                    {"type": "tool_result", "tool_use_id": None,
                     "content": [{"type": "text", "text": "found it"}],
                     "is_error": False},
                    {"type": "tool_use", "id": TOOL_B_UNPAIRED,
                     "name": "file_reader", "input": {"path": "/x"}},
                    {"type": "tool_result",
                     "tool_use_id": TOOL_ORPHAN_RESULT,
                     "content": [{"type": "text", "text": "orphan"}],
                     "is_error": True},
                ],
                "attachments": [],
                "files": [],
            },
        ],
    }


def write_export_zip(path, conversations):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("conversations.json", json.dumps(conversations))
    return path


@pytest.fixture
def export_env(tmp_path, monkeypatch):
    """Temp Soil/Core pair wired through the RFC-004 env resolution the
    script itself uses (MEMOGARDEN_SOIL_DB / MEMOGARDEN_CORE_DB)."""
    soil_db = tmp_path / "soil.db"
    core_db = tmp_path / "core.db"
    monkeypatch.setenv("MEMOGARDEN_SOIL_DB", str(soil_db))
    monkeypatch.setenv("MEMOGARDEN_CORE_DB", str(core_db))
    soil = Soil(soil_db)
    with soil:
        soil.init_schema()  # idempotent (IF NOT EXISTS)
    init_db()  # core schema, env-resolved
    return {"soil_db": soil_db, "core_db": core_db, "tmp_path": tmp_path}


@pytest.fixture
def export_zip(export_env):
    return write_export_zip(
        export_env["tmp_path"] / "conversations-export.zip",
        [_conversation_a(), _conversation_b()])


def run_import(zip_path, dry_run=False, limit=None):
    out = io.StringIO()
    importer = cx.ExportImporter(zip_path=zip_path, dry_run=dry_run,
                                 limit=limit, out=out)
    counters = importer.run()
    return counters, out.getvalue()


def q(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def one(results, where):
    assert len(results) == 1, f"expected one row for {where}, " \
        f"got {len(results)}"
    return results[0]


# --------------------------------------------------------------------------
# mapping (pure, no db)
# --------------------------------------------------------------------------

def test_map_message_body_is_text_blocks_not_display_text():
    conv = _conversation_a()
    mapped = cx.map_message(conv["chat_messages"][1], 1, CONV_A)
    # the display ``text`` field mixes thinking — the body must be the
    # joined text-type blocks (verified format decision)
    assert mapped["data"]["body"] == "Summary: revenue up 10 percent."
    assert conv["chat_messages"][1]["text"] != mapped["data"]["body"]
    assert mapped["data"]["sender"] == "assistant"
    assert mapped["thinking"] == "I should summarize the fixture report."
    assert mapped["attachments"] == ["notes.txt", "report.pdf"]
    assert mapped["canonical_at"] == A_ASST_CREATED


def test_map_toolcalls_pairing_cap_and_skips():
    convs = [_conversation_a(), _conversation_b()]
    tools_a, orphans_a, skips_a = cx.map_toolcalls(
        convs[0]["chat_messages"], CONV_A, 4096)
    assert len(tools_a) == 1 and orphans_a == 0 and skips_a == {}
    (tool,) = tools_a
    assert tool["native_id"] == TOOL_A
    assert tool["data"]["result"]["status"] == "success"
    assert tool["capped"] is True
    output = tool["data"]["result"]["output"]
    assert output.startswith("R" * 4096) and output.endswith("R" * 4096)
    assert "\n…[claude-importer: elided 1808 bytes]…\n" in output

    tools_b, orphans_b, skips_b = cx.map_toolcalls(
        convs[1]["chat_messages"], CONV_B, 4096)
    assert orphans_b == 1
    assert skips_b == {"token_budget": 1, "injected_prompt_block": 1}
    assert len(tools_b) == 2
    positional = one([t for t in tools_b if t["tid"] is None],
                     "positional tool")
    assert positional["data"]["result"] == {
        "status": "success", "output": "found it",
        "timestamp": "2026-02-01T10:00:05.000000Z"}
    unpaired = one([t for t in tools_b if t["tid"] == TOOL_B_UNPAIRED],
                   "unpaired tool")
    assert unpaired["data"]["result"] is None
    assert unpaired["capped"] is False


def test_export_conversationlog_data_fields():
    conv = _conversation_a()
    data = cx.export_conversationlog_data(conv)
    assert data["source"] == "claude"
    assert data["session"] == CONV_A
    assert data["parent_uuid"] is None
    assert data["items"] == []
    assert data["summary"] == "A synthetic fixture summary"
    assert data["collapsed"] is False
    assert data["title"] == "Fixture conversation"
    assert data["created_at"] == "2026-01-24T13:45:48.000000Z"
    assert data["updated_at"] == "2026-01-26T11:20:05.000000Z"
    assert data["source_status"] == "active"
    assert isinstance(data["etag"], str) and len(data["etag"]) == 64


# --------------------------------------------------------------------------
# live run against temp dbs
# --------------------------------------------------------------------------

def test_live_run_mints_expected_facts(export_env, export_zip):
    counters, out = run_import(export_zip)
    assert counters["conversations_scanned"] == 2
    assert counters["messages_minted"] == 3       # 2 conv A + 1 conv B
    assert counters["toolcalls_minted"] == 3      # capped + positional + unpaired
    assert counters["caps_applied"] == 1
    assert counters["pairing_failures"] == 1
    assert counters["nonnarrative_skipped"] == 1  # conv B assistant turn
    assert counters["attachments_recorded"] == 2
    assert counters["skipped_blocks"] == {
        "token_budget": 1, "injected_prompt_block": 1}
    assert counters["entities_created"] == 2
    assert counters["supersedes_marked"] == 0
    assert "TOTAL" in out

    # Message rows: field-exact on the conv A human message
    rows = q(export_env["soil_db"],
             "SELECT * FROM item WHERE _type = 'Message'")
    assert len(rows) == 3
    human = one([r for r in rows
                 if json.loads(r["data"])["native_id"] == MSG_A_HUMAN],
                MSG_A_HUMAN)
    assert json.loads(human["data"]) == {
        "native_id": MSG_A_HUMAN,
        "sender": "user",
        "recipient": None,
        "channel": CONV_A,
        "message_type": "text",
        "in_reply_to": None,
        "subject": None,
        "fragments": [],
        "content_type": "text/plain",
        "body": "Please summarize the report.",
    }
    meta = json.loads(human["metadata"])
    assert meta["provider"] == "claude-importer"
    assert meta["source"] == "claude_export"  # NOT the CLI lane's claude_code
    assert meta["cc_session_id"] == CONV_A
    assert meta["cc_seq"] == 0
    assert meta["kind"] == "text"
    assert meta["export_zip_sha256"] == hashlib.sha256(
        export_zip.read_bytes()).hexdigest()
    assert meta["content_hash"] == cx.content_hash(json.loads(human["data"]))
    assert "thinking" not in meta
    assert "attachments" not in meta
    assert human["canonical_at"] == A_CREATED
    assert human["fidelity"] == "full"

    asst = one([r for r in rows
                if json.loads(r["data"])["native_id"] == MSG_A_ASST],
               MSG_A_ASST)
    ameta = json.loads(asst["metadata"])
    assert ameta["thinking"] == "I should summarize the fixture report."
    assert ameta["attachments"] == ["notes.txt", "report.pdf"]
    assert ameta["cc_seq"] == 1

    # ToolCall rows: fidelity summary only for the capped one
    tools = q(export_env["soil_db"],
              "SELECT * FROM item WHERE _type = 'ToolCall'")
    assert len(tools) == 3
    capped = one([t for t in tools
                  if json.loads(t["data"])["native_id"] == TOOL_A], TOOL_A)
    assert capped["fidelity"] == "summary"
    tdata = json.loads(capped["data"])
    assert tdata["tool"] == "report_reader"
    assert tdata["operation"] == "report_reader"
    assert tdata["params"] == {"report_id": "q4"}
    assert tdata["caller"] == "agent"
    assert tdata["context"] is None
    assert tdata["result"]["status"] == "success"
    assert "elided 1808 bytes" in tdata["result"]["output"]
    tmeta = json.loads(capped["metadata"])
    assert tmeta["source"] == "claude_export"
    assert "kind" not in tmeta          # kind/thinking are Message-only
    assert "thinking" not in tmeta
    assert "attachments" not in tmeta

    positional = one([t for t in tools
                      if json.loads(t["data"])["native_id"].startswith(
                          "nolid-")], "positional toolcall")
    pdata = json.loads(positional["data"])
    assert pdata["tool"] == "web_search"
    assert pdata["result"]["status"] == "success"
    assert pdata["result"]["output"] == "found it"
    assert positional["fidelity"] == "full"
    # native_id is the deterministic null-id fallback, stable per session
    # (seq 1 = the assistant message's index in conv B's chat_messages)
    basis = f"{CONV_B}|1|tool_use|web_search"
    assert pdata["native_id"] == "nolid-" + hashlib.sha256(
        basis.encode("utf-8")).hexdigest()[:32]

    unpaired = one([t for t in tools
                    if json.loads(t["data"])["native_id"]
                    == TOOL_B_UNPAIRED], TOOL_B_UNPAIRED)
    assert json.loads(unpaired["data"])["result"] is None
    assert unpaired["fidelity"] == "full"


def test_conversationlog_entities_created(export_env, export_zip):
    run_import(export_zip)
    rows = q(export_env["core_db"],
             "SELECT * FROM entity WHERE type = 'ConversationLog'")
    assert len(rows) == 2
    a = one([r for r in rows
             if json.loads(r["data"])["session"] == CONV_A], CONV_A)
    data = json.loads(a["data"])
    assert data["source"] == "claude"
    assert data["parent_uuid"] is None
    assert data["items"] == []
    assert data["summary"] == "A synthetic fixture summary"
    assert data["collapsed"] is False
    assert data["title"] == "Fixture conversation"
    # conv B has name=None -> title falls back to the session uuid
    b = one([r for r in rows
             if json.loads(r["data"])["session"] == CONV_B], CONV_B)
    assert json.loads(b["data"])["title"] == CONV_B
    assert json.loads(b["data"])["summary"] is None
    # the natural key resolves through the public Core API
    with get_core() as core:
        found = core.entity.find_by_data(
            "ConversationLog", {"source": "claude", "session": CONV_A})
    assert found is not None and found["uuid"] == a["uuid"]


def test_idempotent_rerun_is_a_noop(export_env, export_zip):
    first, _ = run_import(export_zip)
    second, out2 = run_import(export_zip)
    assert second["messages_minted"] == 0
    assert second["toolcalls_minted"] == 0
    assert second["messages_deduped"] == first["messages_minted"]
    assert second["toolcalls_deduped"] == first["toolcalls_minted"]
    assert second["messages_superseded"] == 0
    assert second["toolcalls_superseded"] == 0
    assert second["supersedes_marked"] == 0
    assert second["entities_created"] == 0
    assert second["entities_updated"] == 0
    assert second["entities_noop"] == 2
    assert "TOTAL" in out2
    rows = q(export_env["soil_db"],
             "SELECT COUNT(*) AS n FROM item WHERE superseded_by IS NULL")
    assert rows[0]["n"] == (first["messages_minted"]
                            + first["toolcalls_minted"])


def test_changed_content_supersedes_both_halves(export_env, export_zip):
    first, _ = run_import(export_zip)
    # same message uuid, changed body -> supersede on re-run
    convs = [_conversation_a(), _conversation_b()]
    convs[0]["chat_messages"][0]["text"] = "Please summarize it differently."
    convs[0]["chat_messages"][0]["content"][0]["text"] = \
        "Please summarize it differently."
    changed_zip = write_export_zip(
        export_env["tmp_path"] / "changed.zip", convs)
    second, _ = run_import(changed_zip)
    assert second["messages_superseded"] == 1
    assert second["messages_deduped"] == first["messages_minted"] - 1
    assert second["supersedes_marked"] == 1
    assert second["entities_noop"] == 2  # conv fields unchanged -> etag noop

    live = q(export_env["soil_db"],
             "SELECT uuid, data, superseded_by FROM item "
             "WHERE _type = 'Message' AND superseded_by IS NULL AND "
             "json_extract(data, '$.native_id') = ?", (MSG_A_HUMAN,))
    new = one(live, "new human message")
    assert json.loads(new["data"])["body"] == \
        "Please summarize it differently."
    old = one(q(export_env["soil_db"],
                "SELECT uuid, superseded_by FROM item "
                "WHERE _type = 'Message' AND data LIKE ?",
                ('%"Please summarize the report."%',)), "old human message")
    assert old["superseded_by"] == new["uuid"]
    rel = q(export_env["soil_db"],
            "SELECT source, target FROM system_relation "
            "WHERE kind = 'supersedes'")
    assert one(rel, "supersedes relation") == {
        "source": new["uuid"], "target": old["uuid"]}
    nmeta = json.loads(q(export_env["soil_db"],
                         "SELECT metadata FROM item WHERE uuid = ?",
                         (new["uuid"],))[0]["metadata"])
    assert nmeta["supersedes"] == old["uuid"]


# --------------------------------------------------------------------------
# dry run + limit
# --------------------------------------------------------------------------

def test_dry_run_reports_without_writing(export_env, export_zip):
    counters, out = run_import(export_zip, dry_run=True)
    # the same would-mint numbers a live run would produce
    assert counters["messages_minted"] == 3
    assert counters["toolcalls_minted"] == 3
    assert counters["caps_applied"] == 1
    assert counters["pairing_failures"] == 1
    assert counters["entities_created"] == 2
    assert "would mint" in out
    # ZERO writes — both databases still empty
    assert q(export_env["soil_db"],
             "SELECT COUNT(*) AS n FROM item")[0]["n"] == 0
    assert q(export_env["core_db"],
             "SELECT COUNT(*) AS n FROM entity")[0]["n"] == 0

    # dry-run over a populated pair reports dedup, still zero writes
    live, _ = run_import(export_zip)
    counters2, out2 = run_import(export_zip, dry_run=True)
    assert counters2["messages_deduped"] == live["messages_minted"]
    assert counters2["toolcalls_deduped"] == live["toolcalls_minted"]
    assert counters2["messages_minted"] == 0
    assert counters2["entities_noop"] == 2
    assert counters2["entities_created"] == 0
    assert q(export_env["soil_db"],
             "SELECT COUNT(*) AS n FROM item")[0]["n"] == (
        live["messages_minted"] + live["toolcalls_minted"])


def test_limit_bounds_conversations(export_env, export_zip):
    counters, out = run_import(export_zip, limit=1)
    assert counters["conversations_scanned"] == 1
    assert counters["conversations_in_zip"] == 2
    assert counters["messages_minted"] == 2  # conversation A only
    assert counters["toolcalls_minted"] == 1
    assert counters["pairing_failures"] == 0
    assert counters["entities_created"] == 1
    assert "(limit)" in out


def test_missing_zip_and_missing_member_are_errors(export_env, tmp_path):
    with pytest.raises(SystemExit):
        run_import(tmp_path / "nope.zip")
    bare = tmp_path / "bare.zip"
    with zipfile.ZipFile(bare, "w") as zf:
        zf.writestr("unrelated.txt", "not conversations")
    with pytest.raises(ValueError):
        run_import(bare)


def test_guard_rejects_schemaless_dbs(tmp_path, monkeypatch):
    """The 2026-12-27 live-run failure shape: the RFC-004 cwd-relative
    fallback resolved stale schema-less ./{soil,core}.db files whose
    bare existence passed the old is_file() guard, and the first probe
    died with 'no such table: item'. The guard must refuse at startup,
    naming the path and the missing table."""
    soil_db = tmp_path / "soil.db"
    soil_db.write_bytes(b"")  # zero-byte stale file — exists, no schema
    core_db = tmp_path / "core.db"
    core_db.write_bytes(b"")
    monkeypatch.setenv("MEMOGARDEN_SOIL_DB", str(soil_db))
    monkeypatch.setenv("MEMOGARDEN_CORE_DB", str(core_db))
    zip_path = write_export_zip(tmp_path / "conv.zip", [_conversation_a()])
    with pytest.raises(SystemExit) as ei:
        run_import(zip_path, dry_run=True)  # guard fires in both modes
    message = str(ei.value)
    assert str(soil_db) in message and "item" in message
    assert str(core_db) in message and "entity" in message
    # nothing was written anywhere
    assert soil_db.stat().st_size == 0


def test_guard_passes_initialized_pair(export_env, export_zip):
    """Positive lane: an initialized scratch pair clears the schema check
    (both modes resolve through the same guard)."""
    counters, _ = run_import(export_zip, dry_run=True)
    assert counters["messages_minted"] == 3
