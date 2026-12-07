"""file_scopes_or_triage — SG-9 inheritance for the derived planes.

The 2026-11-30 triage dump: downstream creation stamped Triage
unconditionally, so chains rooted at already-decided Files landed in
Triage. The helper reads the source File's CURRENT labels instead;
Triage is only the fallback. Pinned with an in-memory item table (no
system stack — same style as the dispatch_remediation pure tests).
The TestMintRequestScopes class pins the same rule for triage_eval's
request mint (resolve_live before the copy — the 12-05 evening
re-pollution class).
"""

import json
import sqlite3

import ingest_documents as ing
import triage_eval as te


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


class TestMintRequestScopes:
    """triage_eval._mint_request — SG-9 for the REQUEST message: the
    source File's scopes are copied at its LIVE generation (resolve_live).
    The request body's file pointer stays historical (house pattern:
    stale pointers + resolve-at-read — the api's _mint_remediation_request
    works the same way via current_labels). The 12-05 evening
    re-pollution minted requests and payloads off superseded rows.
    """

    @staticmethod
    def _soil_with_chain(*versions):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute(
            """CREATE TABLE item (
                   uuid TEXT PRIMARY KEY, _type TEXT NOT NULL,
                   realized_at TEXT NOT NULL, canonical_at TEXT NOT NULL,
                   integrity_hash TEXT, fidelity TEXT NOT NULL DEFAULT 'full',
                   superseded_by TEXT, superseded_at TEXT,
                   data TEXT NOT NULL, metadata TEXT)""")
        n = len(versions)
        for i, meta in enumerate(versions):
            uuid = f"soil_file-{i}"
            supd = f"soil_file-{i + 1}" if i < n - 1 else None
            conn.execute(
                "INSERT INTO item VALUES (?, 'File', ?, ?, NULL, 'full', ?, NULL, ?, ?)",
                (uuid, "2026-12-01T00:00:00+00:00", "2026-12-01T00:00:00+00:00",
                 supd, json.dumps({"filename": "scan.pdf"}),
                 json.dumps(meta)))

        minted = []

        class _Soil:
            _get_connection = staticmethod(lambda: conn)

            def create_fact(self, fact):
                minted.append(fact)
                return fact.uuid

            def create_relation(self, rel):
                minted.append(rel)
                return "soil_rel-1"

        return _Soil(), minted

    @staticmethod
    def _art(scopes=None):
        return {"uuid": "core_art-1",
                "data": {"label": "scan.pdf",
                         "source": {"file_uuid": "soil_file-0",
                                    "document_uuid": "soil_doc-1"},
                         "scopes": scopes or []}}

    def _minted_message(self, minted):
        for m in minted:
            if getattr(m, "_type", None) == "Message":
                return m
        raise AssertionError("no Message minted")

    def test_superseded_file_resolves_to_live_scopes(self):
        soil, minted = self._soil_with_chain(
            {"scopes": ["triage-uuid"]},   # v1 — the pointer the request holds
            {"scopes": ["fin-uuid"]},      # v2 — live, decided
        )
        te._mint_request(soil, self._art(), "auto-checks: sgd_leak")
        msg = self._minted_message(minted)
        assert msg.metadata["scopes"] == ["fin-uuid"]
        # the body's file pointer stays historical (resolve-at-read rule)
        body = json.loads(msg.data["body"])
        assert body["file_uuid"] == "soil_file-0"

    def test_multi_label_live_scopes_copied_verbatim(self):
        soil, minted = self._soil_with_chain(
            {"scopes": ["triage-uuid"]},
            {"scopes": ["fin-uuid", "household-uuid"]},
        )
        te._mint_request(soil, self._art(), "auto-checks: x")
        msg = self._minted_message(minted)
        assert msg.metadata["scopes"] == ["fin-uuid", "household-uuid"]

    def test_unscoped_live_file_falls_back_to_artifact_scopes(self):
        """The request's SG-9 copy takes the ARTIFACT's labels as fallback
        only when the source File carries no labels at all — the copy is
        then the artifact's own (core_-prefixed → bare) uuids. Pins the
        fallback, not the resolution (the resolution tests above pin
        that)."""
        soil, minted = self._soil_with_chain(
            {"scopes": ["triage-uuid"]},
            {"scopes": []},
        )
        te._mint_request(soil, self._art(scopes=["core_triage-uuid"]),
                         "auto-checks: x")
        msg = self._minted_message(minted)
        assert msg.metadata["scopes"] == ["triage-uuid"]
