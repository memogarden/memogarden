"""Tests for `backfill_tables.process_statements` audit-source behavior:
stored `tables[]` are preferred as the audit input (what reconciliation
consumes, stable under PDF-verified repairs); fresh `extract_tables` runs
only as the backfill preview when no tables are stored yet.

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_backfill_audit_source.py -v`
"""

from __future__ import annotations

import copy
import json
import sqlite3

import backfill_tables as bt
import row_extractor as rx

DOC_UUID = "soil_doc-1"


# ============================================================================
# Fixtures: arithmetically consistent UOB One Account docling document
# ============================================================================

def _cell(text: str, *, header: bool = False) -> dict:
    return {"text": text, "column_header": header}


def _uob_one_account_doc() -> dict:
    grid = [
        [_cell(c, header=True) for c in
         ["Date", "Description", "Withdrawals SGD", "Deposits SGD", "Balance SGD"]],
        [_cell(""), _cell("BALANCE B/F"), _cell(""), _cell(""), _cell("1,000.00")],
        [_cell("02 Dec"), _cell("One Bonus Interest"), _cell(""), _cell("0.38"), _cell("1,000.38")],
        [_cell("05 Dec"), _cell("FAST Transfer Out"), _cell("250.50"), _cell(""), _cell("749.88")],
        [_cell("18 Dec"), _cell("Salary GIRO"), _cell(""), _cell("3,500.00"), _cell("4,249.88")],
        [_cell("29 Dec"), _cell("SP Group Bill"), _cell("120.25"), _cell(""), _cell("4,129.63")],
        [_cell(""), _cell("Total"), _cell("370.75"), _cell("3,500.38"), _cell("")],
    ]
    return {
        "texts": [
            {"text": "United Overseas Bank"},
            {"text": "Statement of Account as at 31 Dec 2021"},
        ],
        "tables": [{"prov": [{"page_no": 2}], "data": {"grid": grid}}],
    }


def _fresh_tables() -> list[dict]:
    tables = rx.extract_tables(_uob_one_account_doc())
    assert tables and len(tables[0]["rows"]) == 4
    return tables


def _tampered_stored_tables() -> list[dict]:
    """Fresh extraction with one running balance tampered — the fresh audit
    would PASS on the clean docling doc, so any `fail` proves the audit
    consumed the STORED tables instead of re-extracting."""
    tables = _fresh_tables()
    tables[0]["rows"][1]["balance"] = 799.88  # expected 749.88
    return tables


def _make_core_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE entity (
               uuid TEXT PRIMARY KEY, type TEXT NOT NULL, data TEXT,
               created_at TEXT, updated_at TEXT, superseded_by TEXT)"""
    )
    return conn


def _make_soil_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE item (
               uuid TEXT PRIMARY KEY, _type TEXT NOT NULL,
               realized_at TEXT NOT NULL, canonical_at TEXT NOT NULL,
               integrity_hash TEXT, fidelity TEXT NOT NULL DEFAULT 'full',
               superseded_by TEXT, superseded_at TEXT,
               data TEXT NOT NULL, metadata TEXT)"""
    )
    return conn


def _insert_docling_doc(soil_conn: sqlite3.Connection, att_root, *, doc_uuid=DOC_UUID) -> None:
    content_path = "ab/cd/docling.json"
    doc_file = att_root / content_path
    doc_file.parent.mkdir(parents=True, exist_ok=True)
    doc_file.write_text(json.dumps(_uob_one_account_doc()), encoding="utf-8")
    soil_conn.execute(
        """INSERT INTO item (uuid, _type, realized_at, canonical_at,
                             integrity_hash, fidelity, superseded_by,
                             superseded_at, data, metadata)
           VALUES (?, 'Document', '2026-12-09T00:00:00+00:00',
                   '2026-12-09T00:00:00+00:00', NULL, 'full', NULL, NULL, ?, NULL)""",
        (doc_uuid, json.dumps({"format": "docling_document", "content_path": content_path})),
    )


def _insert_statement(core_conn: sqlite3.Connection, uuid: str, *, tables: list | None) -> None:
    data: dict = {
        "label": "One_Account_202112.pdf",
        "doc_class": "statement",
        "content": "United Overseas Bank Statement of Account as at 31 Dec 2021",
        "source": {
            "document_uuid": DOC_UUID,
            "file_uuid": "soil_file-1",
            "sha256": "aa" * 32,
            "origin_path": "Statements/One_Account_202112.pdf",
        },
        "classification": {
            "method": "rules-v2",
            "institution": "UOB",
            "period": "2021-12",
        },
    }
    if tables is not None:
        data["tables"] = tables
    core_conn.execute(
        """INSERT INTO entity (uuid, type, data, created_at, updated_at, superseded_by)
           VALUES (?, 'Artifact', ?, '2026-12-09T00:00:00+00:00',
                   '2026-12-09T00:00:00+00:00', NULL)""",
        (uuid, json.dumps(data)),
    )


def _run(tmp_path, entities: list[tuple[str, list | None]], **kwargs) -> list[dict]:
    core_conn = _make_core_conn()
    soil_conn = _make_soil_conn()
    att_root = tmp_path / "attachments"
    _insert_docling_doc(soil_conn, att_root)
    for uuid, tables in entities:
        _insert_statement(core_conn, uuid, tables=tables)
    records, _pending = bt.process_statements(
        core_conn, soil_conn, att_root, run_audit=True, **kwargs
    )
    core_conn.close()
    soil_conn.close()
    return records


# ============================================================================
# Stored-preferred audit
# ============================================================================

class TestStoredPreferredAudit:
    def test_stored_tables_audited_even_when_tampered(self, tmp_path):
        records = _run(
            tmp_path,
            [("core_art-stored", _tampered_stored_tables())],
        )
        assert len(records) == 1
        rec = records[0]
        # Fresh extraction of the clean docling doc would PASS (4 clean rows);
        # the tamper lives only in the STORED tables — so a fail here proves
        # the audit consumed the stored tables[].
        assert rec["action"] == "skipped"
        assert rec["audit_source"] == "stored"
        assert rec["audit"]["status"] == "fail"
        assert any(
            f["kind"] == "balance_continuity" for f in rec["audit"]["failures"]
        )
        # The audited balance is the stored tamper (799.88), not the fresh 749.88
        continuity = [f for f in rec["audit"]["failures"]
                      if f["kind"] == "balance_continuity"][0]
        assert continuity["got"] == 799.88

    def test_clean_stored_tables_pass(self, tmp_path):
        records = _run(tmp_path, [("core_art-clean", _fresh_tables())])
        rec = records[0]
        assert rec["audit_source"] == "stored"
        assert rec["audit"]["status"] == "pass"
        assert rec["audit"]["checks_failed"] == 0

    def test_stored_tables_win_over_fresh_reextraction(self, tmp_path):
        """Same doc, stored tables differ from fresh extraction in row count:
        total_rows must reflect the STORED tables when auditing."""
        stored = _fresh_tables()
        stored[0]["rows"] = stored[0]["rows"][:2]  # drop 2 rows from stored copy
        records = _run(tmp_path, [("core_art-stored", stored)])
        rec = records[0]
        assert rec["audit_source"] == "stored"
        assert rec["total_rows"] == 2
        assert rec["audit"]["total_rows"] == 2


# ============================================================================
# Fresh fallback (backfill preview)
# ============================================================================

class TestFreshFallbackAudit:
    def test_no_stored_tables_falls_back_to_fresh(self, tmp_path):
        records = _run(tmp_path, [("core_art-fresh", None)])
        rec = records[0]
        assert rec["audit_source"] == "fresh"
        assert rec["action"] == "would_update"
        assert rec["audit"]["status"] == "pass"
        assert rec["audit"]["checks_passed"] >= 1
        # 4 extracted rows: B/F + Total excluded by the extractor
        assert rec["total_rows"] == 4

    def test_apply_force_audits_fresh_preview(self, tmp_path):
        """With --apply --force the stored tables are about to be overwritten:
        the audit previews the FRESH extraction even when tables are stored."""
        records = _run(
            tmp_path,
            [("core_art-stored", _tampered_stored_tables())],
            apply_mode=True,
            force=True,
        )
        rec = records[0]
        assert rec["action"] == "pending_update"
        assert rec["audit_source"] == "fresh"
        assert rec["audit"]["status"] == "pass"  # clean doc re-extracts clean

    def test_missing_docling_has_no_audit_source(self, tmp_path):
        core_conn = _make_core_conn()
        soil_conn = _make_soil_conn()
        _insert_statement(core_conn, "core_art-ghost", tables=_fresh_tables())
        records, _pending = bt.process_statements(
            core_conn, soil_conn, tmp_path / "empty-attachments", run_audit=True
        )
        rec = records[0]
        assert rec["action"] == "missing_docling"
        assert rec["docling_source"] == "missing"
        assert rec["audit_source"] is None
        assert rec["audit"]["status"] == "missing"
        core_conn.close()
        soil_conn.close()


# ============================================================================
# Summary & audit-JSON surfacing
# ============================================================================

class TestAuditSourceSurfacing:
    def test_summary_counts_and_json_payload(self, tmp_path):
        records = _run(
            tmp_path,
            [
                ("core_art-stored", _tampered_stored_tables()),
                ("core_art-fresh", None),
            ],
        )
        summary = bt.summarize_results(copy.deepcopy(records))
        assert summary["audit_sources"] == {"stored": 1, "fresh": 1}

        payload = bt.build_audit_json(records, summary, mode="dry")
        assert payload["summary"]["audit_sources"] == {"stored": 1, "fresh": 1}
        by_uuid = {a["uuid"]: a for a in payload["artifacts"]}
        assert by_uuid["core_art-stored"]["audit_source"] == "stored"
        assert by_uuid["core_art-fresh"]["audit_source"] == "fresh"
        # The failing statement lands in the failures list with its source
        assert len(payload["failures"]) == 1
        assert payload["failures"][0]["audit_source"] == "stored"
        assert payload["failures"][0]["audit"]["status"] == "fail"

    def test_report_line_names_audit_source(self, tmp_path):
        records = _run(
            tmp_path,
            [("core_art-stored", _tampered_stored_tables())],
        )
        summary = bt.summarize_results(copy.deepcopy(records))
        report = bt.format_audit_report(records, summary)
        assert "audit_src=stored" in report
        assert "stored tables[]=1" in report

    def test_sample_markdown_names_audit_source(self, tmp_path):
        records = _run(
            tmp_path,
            [("core_art-stored", _tampered_stored_tables())],
            keep_tables=True,
        )
        summary = bt.summarize_results(copy.deepcopy(records))
        md = bt.render_sample_markdown(records, summary)
        assert "audit input: `stored`" in md
        assert "audited from stored" in md


# ============================================================================
# Force re-extract carries row `meaning` annotations (202312 year fix)
# ============================================================================

class TestCarryRowAnnotations:
    """`_carry_row_annotations` merges row `meaning` (stmt.meaning — human
    annotation, NOT extraction output) across a force re-extraction. Rows
    match by (table_fp, ord) — stable when the docling grid is unchanged —
    and only when the row's extraction content is identical: a changed
    date/row_key is the expected diff, changed content is not."""

    @staticmethod
    def _row(key, date, desc, amount, direction="debit", meaning=None):
        row = {
            "row_key": key, "ord": 0, "date": date, "desc": desc,
            "amount": amount, "direction": direction, "balance": None,
            "currency": "SGD", "raw_cells": ["17 NOV", date[5:], desc,
                                             f"{amount:.2f}"],
        }
        if meaning:
            row["meaning"] = meaning
        return row

    def test_meaning_carried_when_only_date_changed(self):
        old = [{"table_fp": "lgs", "rows": [
            self._row("5sw", "2022-11-17", "SPC 95", 48.0,
                      meaning="Levo 95 petrol"),
        ]}]
        new = [{"table_fp": "lgs", "rows": [
            self._row("zz9", "2023-11-17", "SPC 95", 48.0),
        ]}]
        merged, stats = bt._carry_row_annotations(old, new)
        assert stats == {"carried": 1, "dropped": 0}
        assert merged[0]["rows"][0]["meaning"] == "Levo 95 petrol"
        # the new row keeps its NEW row_key (content-addressed on the
        # corrected date) — the meaning rides, the address moves
        assert merged[0]["rows"][0]["row_key"] == "zz9"

    def test_meaning_dropped_when_content_changed(self):
        old = [{"table_fp": "lgs", "rows": [
            self._row("5sw", "2022-11-17", "SPC 95", 48.0,
                      meaning="Levo 95 petrol"),
        ]}]
        new = [{"table_fp": "lgs", "rows": [
            self._row("qq1", "2023-11-17", "SPC 95 DIFFERENT", 99.0),
        ]}]
        _, stats = bt._carry_row_annotations(old, new)
        assert stats == {"carried": 0, "dropped": 1}

    def test_existing_meaning_on_new_row_wins(self):
        old = [{"table_fp": "lgs", "rows": [
            self._row("5sw", "2022-11-17", "SPC 95", 48.0,
                      meaning="stale"),
        ]}]
        new = [{"table_fp": "lgs", "rows": [
            self._row("zz9", "2023-11-17", "SPC 95", 48.0,
                      meaning="fresh operator wording"),
        ]}]
        merged, stats = bt._carry_row_annotations(old, new)
        assert stats["carried"] == 0
        assert merged[0]["rows"][0]["meaning"] == "fresh operator wording"

    def test_no_old_tables_is_noop(self):
        new = [{"table_fp": "lgs", "rows": [self._row("zz9", "2023-11-17", "SPC 95", 48.0)]}]
        merged, stats = bt._carry_row_annotations(None, new)
        assert merged is new and stats == {"carried": 0, "dropped": 0}
