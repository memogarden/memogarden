"""file_scopes_or_triage — SG-9 inheritance for the derived planes.

The 2026-11-30 triage dump: downstream creation stamped Triage
unconditionally, so chains rooted at already-decided Files landed in
Triage. The helper reads the source File's CURRENT labels instead;
Triage is only the fallback. Pinned with an in-memory item table (no
system stack — same style as the dispatch_remediation pure tests).
"""

import json
import sqlite3

import ingest_documents as ing


def _soil_with_files(*metadatas):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row  # the system connection sets Row
    conn.execute(
        "CREATE TABLE item (uuid TEXT PRIMARY KEY, _type TEXT, metadata TEXT)")
    for i, meta in enumerate(metadatas):
        conn.execute(
            "INSERT INTO item VALUES (?, 'File', ?)",
            (f"soil_file-{i}", json.dumps(meta)))

    class _Soil:
        _get_connection = staticmethod(lambda: conn)

    return _Soil()


def test_decided_file_inherits_its_labels():
    soil = _soil_with_files({"scopes": ["fin-uuid"]})
    assert ing.file_scopes_or_triage(soil, "soil_file-0", "triage-uuid") == \
        ["fin-uuid"]


def test_explicit_empty_scopes_is_a_decision_inherited_verbatim():
    """Operator-classified unclassified/noise ([] — e.g. inherited from a
    classified WhatsApp ConversationLog) must not bounce back to Triage —
    same ruling as the api's _apply_scope_policy fix (8968d6f)."""
    soil = _soil_with_files({"scopes": []})
    assert ing.file_scopes_or_triage(soil, "soil_file-0", "triage-uuid") == []


def test_absent_scopes_key_is_undecided_and_falls_back_to_triage():
    soil = _soil_with_files({"provider": "x"})  # no scopes key at all
    assert ing.file_scopes_or_triage(soil, "soil_file-0", "triage-uuid") == \
        ["triage-uuid"]


def test_missing_file_falls_back_to_triage():
    soil = _soil_with_files()
    assert ing.file_scopes_or_triage(soil, "soil_absent", "triage-uuid") == \
        ["triage-uuid"]


def test_missing_scope_entity_yields_empty_not_none():
    soil = _soil_with_files({"scopes": []})
    assert ing.file_scopes_or_triage(soil, "soil_file-0", None) == []


def test_multi_label_files_inherit_every_label():
    soil = _soil_with_files({"scopes": ["fin-uuid", "household-uuid"]})
    assert ing.file_scopes_or_triage(soil, "soil_file-0", "triage-uuid") == \
        ["fin-uuid", "household-uuid"]
