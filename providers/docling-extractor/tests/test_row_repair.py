"""Tests for the fused prev-balance audit seeding fix and the one-shot
PDF-verified statement row repair (`repair_statement_rows.py`).

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_row_repair.py -v`
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

import row_extractor as rx
import repair_statement_rows as rsr


# ============================================================================
# DoclingDocument card-ledger fixture with a fused PREVIOUS BALANCE row
# ============================================================================

def _cell(text: str, *, header: bool = False) -> dict:
    return {"text": text, "column_header": header}


def _card_doc_with_fused_prev_balance() -> dict:
    """Minimal UOB-style credit-card ledger whose PREVIOUS BALANCE summary
    line was fused by docling with a following transaction row: desc cell
    'PREVIOUS BALANCE <merchant>' and amount cell '1,765.38 0.30 CR'.

    Extractor skips the unparseable fused row (losing the 0.30 CR credit);
    audit_tables must still seed prev balance 1,765.38 via `_first_amount`
    so SUB TOTAL closes: 1765.38 + 26.50 - 0.30 == 1791.58.
    """
    return {
        "texts": [
            {"text": "UOB Personal Credit Card(s) Statement"},
            {"text": "Statement Date: 29 Jul 2026"},
        ],
        "tables": [
            {
                "prov": [{"page_no": 1}],
                "data": {
                    "grid": [
                        [
                            _cell("Post Date", header=True),
                            _cell("Trans Date", header=True),
                            _cell("Description of Transaction", header=True),
                            _cell("Transaction Amount (SGD)", header=True),
                        ],
                        [_cell(""), _cell(""), _cell("PREVIOUS BALANCE TrainPal London"), _cell("1,765.38 0.30 CR")],
                        [_cell("13 JUL"), _cell("09 JUL"), _cell("NTUC FairPrice App Payment"), _cell("26.50")],
                        [_cell("27 JUL"), _cell("22 JUL"), _cell("TrainPal London"), _cell("0.30 CR")],
                        [_cell(""), _cell(""), _cell("SUB TOTAL"), _cell("1791.58")],
                    ]
                },
            }
        ],
    }


# ============================================================================
# 1. `_first_amount` fused-cell helper
# ============================================================================

class TestFirstAmount:
    def test_fused_prev_balance_plus_lost_row(self):
        assert rx._first_amount("1,765.38 0.30 CR") == 1765.38

    def test_simple_cr_cell(self):
        assert rx._first_amount("0.30 CR") == 0.30

    def test_empty_and_bare_unit_cells(self):
        assert rx._first_amount("") is None
        assert rx._first_amount("$") is None
        assert rx._first_amount("S$") is None

    def test_no_decimal_figure(self):
        # Long REF-NO digits without a 2dp decimal are not a figure
        assert rx._first_amount("REF NO :. VT190080125011440000089") is None

    def test_first_match_wins(self):
        assert rx._first_amount("TOTAL $ 21.80") == 21.80
        assert rx._first_amount("829.34 1,765.38") == 829.34


# ============================================================================
# 2. audit_tables seeds prev balance from a fused PREVIOUS BALANCE cell
# ============================================================================

class TestAuditFusedPrevBalanceSeeding:
    def test_extract_and_audit_close_like_the_real_case(self):
        doc = _card_doc_with_fused_prev_balance()
        tables = rx.extract_tables(doc)
        assert len(tables) == 1
        rows = tables[0]["rows"]
        # Fused PREVIOUS BALANCE row skipped as a summary; both real rows kept
        assert [(r["date"], r["amount"], r["direction"]) for r in rows] == [
            ("2026-07-09", 26.50, "debit"),
            ("2026-07-22", 0.30, "credit"),
        ]

        report = rx.audit_tables(doc, tables)
        assert report["status"] == "pass", report
        assert report["checks_failed"] == 0
        assert report["failures"] == []
        # Closure REQUIRES the seeded prev balance: 1765.38 + 26.50 - 0.30
        assert report["checks_passed"] >= 1
        # The fallback that made closure possible is recorded as an anomaly
        fused = [a for a in report["anomalies"] if a["kind"] == "fused_prev_balance_cell"]
        assert len(fused) == 1
        assert fused[0]["raw_cells"] == [
            "", "", "PREVIOUS BALANCE TrainPal London", "1,765.38 0.30 CR",
        ]

    def test_unfused_prev_balance_row_still_negates_on_clean_cr(self):
        # A clean '... CR' prev-balance cell parses via _parse_amount and the
        # CR suffix negates it — the fallback must not disturb that path.
        # Stated SUB TOTAL for prev -1765.38: -1765.38 + 26.50 - 0.30 = -1739.18
        doc = _card_doc_with_fused_prev_balance()
        grid = doc["tables"][0]["data"]["grid"]
        grid[1][2]["text"] = "PREVIOUS BALANCE"
        grid[1][3]["text"] = "1,765.38 CR"
        grid[4][3]["text"] = "1739.18 CR"
        tables = rx.extract_tables(doc)
        report = rx.audit_tables(doc, tables)
        assert report["status"] == "pass", report
        assert not any(
            a["kind"] == "fused_prev_balance_cell" for a in report["anomalies"]
        )


# ============================================================================
# 3. Repair ops as pure functions over synthetic artifact data copies
# ============================================================================

def _row(row_key, ord_, date, desc, amount, direction, raw=None, balance=None, currency="SGD"):
    return {
        "row_key": row_key,
        "ord": ord_,
        "date": date,
        "desc": desc,
        "amount": amount,
        "direction": direction,
        "balance": balance,
        "currency": currency,
        "raw_cells": raw or [],
    }


def _artifact1_data() -> dict:
    """Synthetic copy of artifact 087cadb5... shaped like the live entity data
    (two tables; table 0pm ends with the bogus fused row `dgu`)."""
    return {
        "label": "Debit Card Statement_201901.pdf",
        "doc_class": "statement",
        "source": {"sha256": "0501be0a", "file_uuid": "soil_file-1"},
        "classification": {
            "method": "rules-v2",
            "institution": "DBS POSB",
            "review": {"method": "human", "at": "2026-12-01T00:00:00+00:00"},
        },
        "tables": [
            {
                "table_fp": "ig8", "ord": 0, "page": 1,
                "rows": [
                    _row("mjb", 0, "2018-12-14", "SP DIGITAL PTE LTD", 130.92, "debit"),
                    _row("39p", 1, "2018-12-15", "DBS VISA DEBIT 5% CASHBACK (NOV)", 12.20, "credit"),
                ],
            },
            {
                "table_fp": "0pm", "ord": 1, "page": 2,
                "rows": [
                    _row("h0f", 0, "2019-01-03", "PUTIEN RESTAURANT NEX", 31.85, "debit"),
                    _row("qc2", 1, "2019-01-09", "PUTIEN RESTAURANT NEX SG 07 JAN", 46.10, "debit"),
                    _row(
                        "dgu", 2, None, "REF NO :. VT190080125011440000089", 1587.16, "debit",
                        raw=["", "REF NO :. VT190080125011440000089", "$", "1,587.16"],
                    ),
                ],
            },
        ],
    }


def _artifact2_data() -> dict:
    """Synthetic copy of artifact 1ba8010b... (table p3i carries the real 8
    row_keys/ords from the live artifact; the lost TrainPal row is absent)."""
    p3i_rows = [
        ("1jx", "2026-07-23", "HDB-RESALE DEPT Singapore Ref No. : 74556226204109773878613", 38.30),
        ("3nw", "2026-07-23", "Lazada SG SINGAPORE Ref No. : 74541836205288078398361", 8.23),
        ("7e6", "2026-07-23", "NTUC FairPrice App PaymenSINGAPORE Ref No. : 74508986205024581887887", 3.25),
        ("941", "2026-07-25", "SPC-UPP SERANGOON SINGAPORE Ref No. : 74541836206288071236674", 63.82),
        ("cm8", "2026-07-25", "SIMBATELECOM*129113873 0098650580 Ref No. : 74103086206629795635877", 50.00),
        ("mvm", "2026-07-25", "NTUC FP-HOUGANG A SINGAPORE Ref No. : 74508986206024591628304", 63.07),
        ("bbk", "2026-07-25", "HAKKA YU PTE. LTD. Singapore Ref No. : 74777156206000115576066", 63.79),
        ("yem", "2026-07-26", "LAZADA SINGAPORE SINGAPORE Ref No. : 74143256207100042870154", 11.60),
    ]
    return {
        "label": "PERSONAL CREDIT CARD STATEMENT_20260729.pdf",
        "doc_class": "statement",
        "source": {"sha256": "832183fb", "file_uuid": "soil_file-2"},
        "classification": {"method": "rules-v2", "institution": "UOB"},
        "tables": [
            {"table_fp": "u6c", "ord": 0, "page": 1, "rows": [_row("vb6", 0, "2026-07-22", "TrainPal London Ref No. : 74875306205002204758210 GBP 11.45", 18.97, "credit")]},
            {"table_fp": "lgs", "ord": 1, "page": 2, "rows": [_row("3jj", 0, "2026-07-18", "SPC-UPP SERANGOON SINGAPORE", 59.90, "debit")]},
            {
                "table_fp": "p3i", "ord": 2, "page": 3,
                "rows": [
                    _row(k, i, d, s, a, "debit") for i, (k, d, s, a) in enumerate(p3i_rows)
                ],
            },
        ],
    }


def _artifact1_ops() -> list[dict]:
    return copy.deepcopy(
        [s for s in rsr.REPAIRS if s["artifact_uuid"].startswith("087cadb5")][0]["ops"]
    )


def _artifact2_ops() -> list[dict]:
    return copy.deepcopy(
        [s for s in rsr.REPAIRS if s["artifact_uuid"].startswith("1ba8010b")][0]["ops"]
    )


class TestRemoveRowOp:
    def test_removes_bogus_row_and_renumbers(self):
        data = _artifact1_data()
        assert rsr.op_remove_row(data, "0pm", "dgu") is True
        tbl = rsr.find_table(data, "0pm")
        assert [r["row_key"] for r in tbl["rows"]] == ["h0f", "qc2"]
        assert [r["ord"] for r in tbl["rows"]] == [0, 1]
        # Other table untouched
        assert [r["row_key"] for r in rsr.find_table(data, "ig8")["rows"]] == ["mjb", "39p"]

    def test_second_run_is_noop(self):
        data = _artifact1_data()
        assert rsr.op_remove_row(data, "0pm", "dgu") is True
        assert rsr.op_remove_row(data, "0pm", "dgu") is False
        assert len(rsr.find_table(data, "0pm")["rows"]) == 2

    def test_missing_table_raises(self):
        data = _artifact1_data()
        with pytest.raises(LookupError):
            rsr.op_remove_row(data, "zzz", "dgu")


class TestAddRowOp:
    def test_adds_lost_row_at_ord0_with_content_addressed_key(self):
        data = _artifact2_data()
        op = _artifact2_ops()[0]
        expected_key = rx.base36_id(
            rx.row_canonical(
                op["row"]["date"], op["row"]["desc"],
                op["row"]["amount"], op["row"]["direction"], op["row"]["currency"],
            )
        )
        assert op["row"]["row_key"] == expected_key  # REPAIRS plan key matches

        assert rsr.op_add_row(data, "p3i", op["row"]) is True
        tbl = rsr.find_table(data, "p3i")
        assert len(tbl["rows"]) == 9
        added = tbl["rows"][0]
        assert added["row_key"] == expected_key
        assert added["ord"] == 0
        assert added["date"] == "2026-07-22"
        assert added["desc"] == (
            "TrainPal London Ref No. : 74875306205002204707217 GBP 0.18"
        )
        assert added["amount"] == 0.30
        assert added["direction"] == "credit"
        assert added["balance"] is None
        assert added["currency"] == "SGD"
        assert added["raw_cells"] == [
            "27 JUL", "22 JUL",
            "TrainPal London Ref No. : 74875306205002204707217 GBP 0.18",
            "0.30 CR",
        ]
        # Existing rows shifted by exactly one ord, keys and order preserved
        assert [r["row_key"] for r in tbl["rows"][1:]] == [
            "1jx", "3nw", "7e6", "941", "cm8", "mvm", "bbk", "yem",
        ]
        assert [r["ord"] for r in tbl["rows"][1:]] == list(range(1, 9))

    def test_second_run_is_noop_and_does_not_alias_plan_row(self):
        data = _artifact2_data()
        op = _artifact2_ops()[0]
        assert rsr.op_add_row(data, "p3i", op["row"]) is True
        assert rsr.op_add_row(data, "p3i", op["row"]) is False
        # Mutating the inserted row must not leak into the REPAIRS constant
        rsr.find_table(data, "p3i")["rows"][0]["raw_cells"].append("MUTATED")
        assert "MUTATED" not in rsr._TRAINPAL_ROW["raw_cells"]

    def test_missing_table_raises(self):
        data = _artifact2_data()
        with pytest.raises(LookupError):
            rsr.op_add_row(data, "zzz", _artifact2_ops()[0]["row"])


class TestRepairData:
    def test_applies_stamps_and_preserves_classification(self):
        data = _artifact1_data()
        result = rsr.repair_data(data, _artifact1_ops())
        assert result is not None
        assert result["rows_removed"] == 1
        assert result["rows_added"] == 0
        assert len(result["summaries"]) == 1
        stamp = data["classification"]["tables_review"]
        assert stamp["method"] == "agent-pdf-reference"
        assert stamp["by"] == "zcode"
        assert stamp["repairs"] == result["summaries"]
        assert "at" in stamp
        # Existing classification content (incl. review) preserved
        assert data["classification"]["review"]["method"] == "human"
        assert data["classification"]["institution"] == "DBS POSB"
        assert data["label"] == "Debit Card Statement_201901.pdf"

    def test_idempotent_second_run(self):
        data = _artifact1_data()
        first = rsr.repair_data(data, _artifact1_ops())
        assert first is not None
        stamp_at = data["classification"]["tables_review"]["at"]
        assert rsr.repair_data(data, _artifact1_ops()) is None
        assert data["classification"]["tables_review"]["at"] == stamp_at
        assert [r["row_key"] for r in rsr.find_table(data, "0pm")["rows"]] == ["h0f", "qc2"]

    def test_different_repairs_overwrite_stamp(self):
        data = _artifact1_data()
        rsr.repair_data(data, _artifact1_ops())
        other_ops = [{"op": "remove_row", "table_fp": "ig8", "row_key": "mjb"}]
        result = rsr.repair_data(data, other_ops)
        assert result is not None  # not considered already-stamped
        assert rsr.find_table(data, "ig8")["rows"][0]["row_key"] == "39p"

    def test_artifact2_repair_computes_expected_key(self):
        data = _artifact2_data()
        result = rsr.repair_data(data, _artifact2_ops())
        assert result is not None
        assert result["rows_added"] == 1
        added = rsr.find_table(data, "p3i")["rows"][0]
        assert added["row_key"] == "kwv"  # as validated against live data
        stamp = data["classification"]["tables_review"]
        assert stamp["repairs"] == [rsr.op_summary(_artifact2_ops()[0])]


# ============================================================================
# 4. verify_pdf + process_artifact gating (stub PDFs, no live data)
# ============================================================================

def _build_stub_pdf(path: Path, text: str) -> Path:
    """Write a minimal valid one-page PDF (correct xref offsets) whose text
    layer contains exactly `text`."""
    stream = f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode()
        + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objs) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode()
    path.write_bytes(bytes(out))
    return path


ART1_NEEDLES = _artifact1_ops()[0]["verify_pdf_contains"]


class TestVerifyPdf:
    def test_needle_present(self, tmp_path):
        pdf = _build_stub_pdf(tmp_path / "a.pdf", "REF NO :. VT190080125011440000089")
        assert rsr.verify_pdf(pdf, ["VT190080125011440000089"]) == []

    def test_missing_needle_reported(self, tmp_path):
        pdf = _build_stub_pdf(tmp_path / "a.pdf", "SOMETHING UNRELATED")
        missing = rsr.verify_pdf(pdf, ART1_NEEDLES)
        assert missing == ART1_NEEDLES

    def test_case_and_whitespace_insensitive(self, tmp_path):
        pdf = _build_stub_pdf(tmp_path / "a.pdf", "grand   TOTAL")
        assert rsr.verify_pdf(pdf, ["Grand Total"]) == []

    def test_pdftotext_failure_counts_as_missing(self, tmp_path):
        missing = rsr.verify_pdf(tmp_path / "not-a-pdf.pdf", ["ANYTHING"])
        assert missing == ["<pdftotext failed rc=1>"]


class TestProcessArtifact:
    def test_verify_failure_means_no_write(self, tmp_path):
        data = _artifact1_data()
        before = copy.deepcopy(data)
        rec = rsr.process_artifact(
            "087cadb5-ac83-46e7-83b3-dcb9c90048af",
            data,
            _artifact1_ops(),
            _build_stub_pdf(tmp_path / "a.pdf", "UNRELATED TEXT ONLY"),
            apply_mode=True,
        )
        assert rec["status"] == "verify_failed"
        assert rec["verified"] is False
        assert rec["rows_removed"] == 0
        assert rec["missing_needles"] == ART1_NEEDLES
        # Absolutely no mutation
        assert data == before

    def test_missing_pdf_means_no_write(self):
        data = _artifact1_data()
        before = copy.deepcopy(data)
        rec = rsr.process_artifact(
            "087cadb5-ac83-46e7-83b3-dcb9c90048af",
            data,
            _artifact1_ops(),
            None,
            apply_mode=True,
        )
        assert rec["status"] == "verify_failed"
        assert rec["missing_needles"] == [
            "<source PDF not found under attachment store>"
        ]
        assert data == before

    def test_apply_then_second_run_skips(self, tmp_path):
        pdf = _build_stub_pdf(
            tmp_path / "a.pdf",
            "REF NO :. VT190080125011440000089 GRAND TOTAL",
        )
        data = _artifact1_data()
        rec1 = rsr.process_artifact(
            "087cadb5-ac83-46e7-83b3-dcb9c90048af",
            data, _artifact1_ops(), pdf, apply_mode=True,
        )
        assert rec1["status"] == "applied"
        assert rec1["verified"] is True
        assert rec1["rows_removed"] == 1
        assert rec1["rows_added"] == 0
        assert [r["row_key"] for r in rsr.find_table(data, "0pm")["rows"]] == ["h0f", "qc2"]
        assert "tables_review" in data["classification"]

        rec2 = rsr.process_artifact(
            "087cadb5-ac83-46e7-83b3-dcb9c90048af",
            data, _artifact1_ops(), pdf, apply_mode=True,
        )
        assert rec2["status"] == "skipped_already_stamped"
        assert rec2["rows_removed"] == 0

    def test_dry_mode_reports_would_apply(self, tmp_path):
        pdf = _build_stub_pdf(
            tmp_path / "a.pdf",
            "REF NO :. VT190080125011440000089 GRAND TOTAL",
        )
        data = _artifact1_data()
        rec = rsr.process_artifact(
            "087cadb5-ac83-46e7-83b3-dcb9c90048af",
            data, _artifact1_ops(), pdf, apply_mode=False,
        )
        assert rec["status"] == "would_apply"
        assert rec["rows_removed"] == 1

    def test_artifact_not_found(self, tmp_path):
        rec = rsr.process_artifact(
            "00000000-0000-0000-0000-000000000000",
            None, _artifact1_ops(), None, apply_mode=False,
        )
        assert rec["status"] == "not_found"
