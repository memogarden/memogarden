"""Cursor state store: shape, defaults, atomicity, corruption recovery,
and the retired-sessions set."""

import json

from claude_importer.state import SyncStateStore, key_id, new_file_entry


def test_load_missing_file_gives_fresh_state(tmp_path):
    store = SyncStateStore(tmp_path / "state.json")
    state = store.load()
    assert state == {"version": 1, "files": {}, "retired_sessions": []}


def test_save_load_roundtrip_and_entry_defaults(tmp_path):
    store = SyncStateStore(tmp_path / "state.json")
    state = store.load()
    entry = new_file_entry()
    entry.update({"inode": 42, "size": 100, "offset": 100,
                  "scanned_at": "t1", "absent_ticks": 0})
    state["files"]["/tmp/x.jsonl"] = entry
    state["retired_sessions"].append(key_id({"source": "claude",
                                             "session": "s"}))
    store.save(state)

    loaded = SyncStateStore(tmp_path / "state.json").load()
    assert loaded["files"]["/tmp/x.jsonl"] == entry
    assert store.is_retired(loaded, {"source": "claude", "session": "s"})
    assert not store.is_retired(loaded, {"source": "claude", "session": "z"})


def test_load_fills_defaults_into_legacy_entries(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({
        "version": 1,
        "files": {"/legacy.jsonl": {"inode": 7, "size": 5, "offset": 5}},
        "retired_sessions": [],
    }))
    state = SyncStateStore(path).load()
    entry = state["files"]["/legacy.jsonl"]
    assert entry["inode"] == 7
    assert entry["absent_ticks"] == 0  # defaulted
    assert entry["scanned_at"] is None


def test_corrupt_state_renamed_aside_and_replaced(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("{not json at all")
    store = SyncStateStore(path)
    state = store.load()
    assert state["files"] == {}
    assert path.with_suffix(".corrupt").read_text() == "{not json at all"
    assert path.exists() is False  # will be written on the next save


def test_non_dict_state_is_corrupt(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps([1, 2, 3]))
    state = SyncStateStore(path).load()
    assert state["files"] == {}


def test_mark_retired_pops_entry_and_records_key(tmp_path):
    store = SyncStateStore(tmp_path / "state.json")
    state = store.load()
    state["files"]["/gone.jsonl"] = new_file_entry()
    key = {"source": "claude", "session": "s"}
    store.mark_retired(state, key, "/gone.jsonl")
    assert "/gone.jsonl" not in state["files"]
    assert store.is_retired(state, key)
    # survives a round trip
    store.save(state)
    assert store.is_retired(store.load(), key)


def test_save_is_atomic_no_tmp_left_behind(tmp_path):
    path = tmp_path / "state.json"
    store = SyncStateStore(path)
    store.save(store.load())
    assert path.exists()
    assert not path.with_suffix(".tmp").exists()
