"""dispatch_remediation pure helpers — request parsing, payload/markdown
builders, tick-state bookkeeping.

The Soil-touching half (sweep/handler/supersede) follows the
live-verified ingest_documents.py conventions and is verified end-to-end
(the flagged scan → dispatcher tick → GLM-OCR Document → re-derived
artifact); the pure parts are pinned here. Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest
providers/docling-extractor/tests -q`
"""

import json
import os
import sqlite3
import tempfile
from pathlib import Path

# STATE_DIR is read at import time — point it at a scratch dir first.
os.environ.setdefault(
    "REMEDIATION_STATE_DIR", tempfile.mkdtemp(prefix="dispatch-test-state-")
)

import dispatch_remediation as dr  # noqa: E402


class TestParseRequest:
    def _row(self, body=None, raw_data=None):
        class Row(dict):
            def __getitem__(self, k):
                return dict.__getitem__(self, k)
        if raw_data is not None:
            return Row(data=raw_data)
        return Row(data=json.dumps({"content_type": "application/json",
                                    "body": json.dumps(body)}))

    def test_valid_request(self):
        row = self._row({"action": "remediate", "artifact_uuid": "core_a",
                         "document_uuid": "soil_d", "file_uuid": "soil_att",
                         "engine": "glm-ocr", "reason": "tables lost"})
        req = dr.parse_request(row)
        assert req == {"artifact_uuid": "core_a", "document_uuid": "soil_d",
                       "file_uuid": "soil_att", "engine": "glm-ocr",
                       "reason": "tables lost"}

    def test_engine_defaults_to_glm_ocr(self):
        req = dr.parse_request(self._row({"action": "remediate",
                                          "file_uuid": "soil_att"}))
        assert req["engine"] == "glm-ocr"
        assert req["document_uuid"] is None

    def test_wrong_action_is_malformed(self):
        assert dr.parse_request(self._row({"action": "summarize",
                                           "file_uuid": "x"})) is None

    def test_missing_attachment_is_malformed(self):
        assert dr.parse_request(self._row({"action": "remediate"})) is None

    def test_corrupt_body_is_malformed(self):
        assert dr.parse_request(self._row(raw_data="{not json")) is None
        assert dr.parse_request(self._row(raw_data="plain text body")) is None


class TestBuildPayload:
    def test_origin_and_engine_shape(self):
        pages = [{"page": 1, "seconds": 40.0, "text": "hello <table>…</table>"}]
        att = {"uuid": "soil_att", "filename": "scan.pdf", "sha": "abc123"}
        payload = dr.build_payload(att, pages, 40.0, "glm-ocr:q8_0")
        assert payload["schema_name"] == "GlmOcrDocument"
        assert payload["origin"] == {"file_uuid": "soil_att",
                                     "filename": "scan.pdf", "sha256": "abc123",
                                     "pages": 1}
        assert payload["engine"]["model"] == "glm-ocr:q8_0"
        assert payload["engine"]["dpi"] == dr.RENDER_DPI
        assert payload["pages"][0]["text"].startswith("hello")


class TestBuildMarkdown:
    def test_joins_pages_with_blank_lines(self):
        md = dr.build_markdown([{"text": "page one"}, {"text": "page two"}])
        assert md == "page one\n\npage two"

    def test_caps_at_content_limit(self):
        page = {"text": "x" * (dr.MAX_CONTENT_CHARS + 10)}
        assert len(dr.build_markdown([page])) == dr.MAX_CONTENT_CHARS


class TestUidHelpers:
    def test_roundtrip_both_forms(self):
        plain = "abc12345"
        assert dr.uid_prefixed(plain) == f"soil_{plain}"
        assert dr.uid_plain(f"soil_{plain}") == plain
        assert dr.uid_plain(plain) == plain
        assert dr.uid_prefixed(f"soil_{plain}") == f"soil_{plain}"


class TestTickState:
    def test_save_load_roundtrip(self):
        st = dr.TickState(checkpoint=42)
        st.note_attempt("msg-1")
        st.note_attempt("msg-1")
        st.park("msg-2", "broken")
        st.save()
        loaded = dr.TickState.load()
        assert loaded.checkpoint == 42
        assert loaded.attempts == {"msg-1": 2}
        assert loaded.parked == {"msg-2": "broken"}

    def test_missing_state_file_starts_fresh(self):
        dr.STATE_FILE.unlink(missing_ok=True)
        st = dr.TickState.load()
        assert st.checkpoint == 0 and st.attempts == {} and st.parked == {}

    def test_corrupt_state_starts_fresh(self):
        dr.STATE_FILE.write_text("{not json")
        st = dr.TickState.load()
        assert st.checkpoint == 0

    def test_park_clears_attempts(self):
        st = dr.TickState()
        st.note_attempt("m")
        st.park("m", "reason")
        assert "m" not in st.attempts and st.parked["m"] == "reason"


class TestLoadAttachment:
    """load_attachment resolves the request's file reference to its LIVE
    generation before the SG-9 scope copy.

    The 2026-12-05 evening re-pollution: 11-30-era requests referenced
    Files since amended v1→v4 (operator decided Finances on the live
    chain); the raw row read copied the SUPERSEDED row's stale [Triage]
    onto freshly minted payloads. A relabel is a new version — the
    operator's decision lives there (the api's current_labels shares
    this rule via resolve_live).
    """

    @staticmethod
    def _soil_with_chain(*versions):
        """In-memory item table (real column shapes) + a _Soil stub.
        versions = [metadata_dict, ...] oldest first; each supersedes the
        previous, the last one live."""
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
                (uuid, f"2026-12-0{i + 1}T00:00:00+00:00",
                 f"2026-12-0{i + 1}T00:00:00+00:00", supd,
                 json.dumps({"filename": "scan.pdf", "content_path": "ab/cd/ef.json"}),
                 json.dumps(meta)))

        class _Soil:
            _get_connection = staticmethod(lambda: conn)

        return _Soil(), conn

    def test_superseded_reference_resolves_to_live_scopes(self):
        soil, _conn = self._soil_with_chain(
            {"scopes": ["triage-uuid"]},          # v1 — what the request holds
            {"scopes": ["fin-uuid"]},             # v2 — live, decided
        )
        row = dr.load_attachment(soil, "soil_file-0")
        assert row is not None
        assert json.loads(row["metadata"])["scopes"] == ["fin-uuid"]

    def test_multi_hop_chain_resolves_to_last_generation(self):
        """The real 12-05 shape: File amended 4× — decide → re-open →
        re-file. Only the last generation's scopes may be copied."""
        soil, _conn = self._soil_with_chain(
            {"scopes": ["triage-uuid"]},
            {"scopes": ["fin-uuid"]},
            {"scopes": ["fin-uuid", "triage-uuid"]},  # the re-open shape
            {"scopes": ["fin-uuid"]},                 # live after re-file
        )
        row = dr.load_attachment(soil, "soil_file-0")
        assert json.loads(row["metadata"])["scopes"] == ["fin-uuid"]

    def test_live_file_read_verbatim(self):
        soil, _conn = self._soil_with_chain({"scopes": []})
        row = dr.load_attachment(soil, "soil_file-0")
        assert json.loads(row["metadata"])["scopes"] == []

    def test_unknown_uuid_returns_none(self):
        soil, _conn = self._soil_with_chain({"scopes": ["triage-uuid"]})
        assert dr.load_attachment(soil, "soil_absent") is None

    def test_row_uuid_stays_prefixed(self):
        soil, _conn = self._soil_with_chain(
            {"scopes": ["triage-uuid"]},
            {"scopes": ["fin-uuid"]},
        )
        row = dr.load_attachment(soil, "soil_file-0")
        assert row["uuid"] == "soil_file-1"  # the LIVE generation's uuid
