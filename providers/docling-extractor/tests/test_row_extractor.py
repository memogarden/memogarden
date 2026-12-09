"""Tests for statement row extraction (`row_extractor.py`), schema conformance,
and derived-data invariants across ingest and remediation.

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_row_extractor.py -v`
"""

from __future__ import annotations

import copy
import datetime as _dt
import json
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

# STATE_DIR is read at import time by dispatch_remediation — point at scratch dir.
os.environ.setdefault(
    "REMEDIATION_STATE_DIR", tempfile.mkdtemp(prefix="dispatch-row-ext-state-")
)

import pytest

import dispatch_remediation as dr
import ingest_documents as ing
import row_extractor as rx

SCHEMA_PATH = (
    Path(__file__).resolve().parents[3]
    / "schemas"
    / "types"
    / "entities"
    / "artifact.schema.json"
)


# ============================================================================
# DoclingDocument JSON fixture builders
# ============================================================================

def _cell(text: str, *, header: bool = False) -> dict:
    return {"text": text, "column_header": header}


def _grid(header_rows: list[list[str]], body_rows: list[list[str]]) -> list[list[dict]]:
    out = [[_cell(c, header=True) for c in row] for row in header_rows]
    out.extend([[_cell(c, header=False) for c in row] for row in body_rows])
    return out


def _table(
    header_rows: list[list[str]],
    body_rows: list[list[str]],
    *,
    page: int | None = 1,
) -> dict:
    tbl: dict = {"data": {"grid": _grid(header_rows, body_rows)}}
    if page is not None:
        tbl["prov"] = [{"page_no": page}]
    return tbl


def _doc(texts: list[str], tables: list[dict]) -> dict:
    return {
        "texts": [{"text": t} for t in texts],
        "tables": tables,
    }


# ============================================================================
# Arithmetically consistent statement fixtures (all 5 statement families)
# ============================================================================

def _uob_one_account_doc() -> dict:
    return _doc(
        ["United Overseas Bank", "Statement of Account as at 31 Dec 2021"],
        [
            _table(
                [["Date", "Description", "Withdrawals SGD", "Deposits SGD", "Balance SGD"]],
                [
                    ["", "BALANCE B/F", "", "", "1,000.00"],
                    ["02 Dec", "One Bonus Interest", "", "0.38", "1,000.38"],
                    ["05 Dec", "FAST Transfer Out", "250.50", "", "749.88"],
                    ["18 Dec", "Salary GIRO", "", "3,500.00", "4,249.88"],
                    ["29 Dec", "SP Group Bill", "120.25", "", "4,129.63"],
                    ["", "Total", "370.75", "3,500.38", ""],
                ],
                page=2,
            ),
        ],
    )


def _uob_fused_header_doc() -> dict:
    return _doc(
        ["UOB One Account", "Statement as at 30 Jun 2025"],
        [
            _table(
                [["Date", "Description BALANCE B/F", "Withdrawals SGD", "Deposits SGD", "Balance SGD 1,817.78"]],
                [
                    ["01 Jun", "Monthly Interest", "", "2.22", "1,820.00"],
                    ["10 Jun", "ATM Withdrawal", "200.00", "", "1,620.00"],
                    ["Total", "", "200.00", "2.22", ""],
                ],
                page=2,
            ),
        ],
    )


def _uob_combine_deposits_only_doc() -> dict:
    return _doc(
        ["United Overseas Bank", "Statement as at 31 Mar 2024"],
        [
            _table(
                [["Date", "Description", "Deposits SGD", "Balance SGD"]],
                [
                    ["", "BALANCE B/F", "", "500.00"],
                    ["01 Mar", "Interest Credit", "1.25", "501.25"],
                    ["15 Mar", "Cashback Reward", "10.00", "511.25"],
                    ["", "Total", "11.25", ""],
                ],
                page=3,
            ),
        ],
    )


def _dbs_consolidated_srs_cpfis_doc() -> dict:
    return _doc(
        ["DBS Consolidated Statement as at 30 Nov 2026"],
        [
            _table(
                [["Date", "Description", "Withdrawal (SGD)", "Deposit (SGD)", "Balance (SGD)"]],
                [
                    ["", "Balance Brought Forward", "", "", "10,000.00"],
                    ["05 Nov", "SRS Top-Up", "", "1,500.00", "11,500.00"],
                    ["20 Nov", "ETF Purchase", "500.00", "", "11,000.00"],
                    ["", "Total Balance Carried Forward", "", "", "11,000.00"],
                ],
                page=2,
            ),
            _table(
                [["Date", "Description", "Withdrawal (SGD)", "Deposit (SGD)", "Balance (SGD)"]],
                [
                    ["", "Balance Brought Forward", "", "", "4,250.00"],
                    ["", "Total Balance Carried Forward", "", "", "4,250.00"],
                ],
                page=3,
            ),
        ],
    )


def _uob_credit_card_doc() -> dict:
    summary = _table(
        [["Statement Summary", "12 JAN"]],
        [["Statement Date", "2022"]],
        page=1,
    )
    page2 = _table(
        [["Post Date", "Trans Date", "Description of Transaction", "Transaction Amount (SGD)"]],
        [
            ["", "", "PREVIOUS BALANCE", "500.00"],
            ["28 Dec", "27 Dec", "PAYMENT - THANK YOU", "500.00 CR"],
            ["04 Jan", "03 Jan", "AMAZON US USD 50.00", "67.50"],
        ],
        page=2,
    )
    page3 = _table(
        [["Post Date", "Trans Date", "Description of Transaction", "Transaction Amount (SGD)"]],
        [
            ["08 Jan", "07 Jan", "FAIRPRICE XTRA", "42.30"],
            ["10 Jan", "09 Jan", "REFUND MERCHANT", "10.00 CR"],
            ["", "", "SUB TOTAL", "99.80"],
        ],
        page=3,
    )
    return _doc(["UOB Personal Credit Card(s) Statement"], [summary, page2, page3])


def _uob_credit_card_202312_doc() -> dict:
    """PERSONAL CREDIT CARD STATEMENT_202312 shape: the printed closing
    date ('12 DEC 2023') is split across THREE cells — month-only in the
    summary row, DAY YEAR in the statement-date row — and a W.E.F
    rate-revision notice precedes it in the text stream (the poison the
    last-resort head scan used to swallow)."""
    summary = _table(
        [["Statement Summary", "DEC"]],
        [
            ["Statement Date Total Credit Limit", "12 2023"],
            ["", "SGD 5,000"],
        ],
        page=1,
    )
    ledger = _table(
        [["Post Date", "Trans Date", "Description of Transaction", "Transaction Amount"]],
        [
            ["", "", "PREVIOUS BALANCE", "2,073.21"],
            ["14 NOV", "13 NOV", "DBS VPP VISA DIRECT", "2,000.00 CR"],
            ["14 NOV", "12 NOV", "LAZADA SINGAPORE SINGAPORE", "15.50"],
            ["17 NOV", "17 NOV", "SPC-YIO CHU KANG SINGAPORE", "48.00"],
            ["20 NOV", "18 NOV", "HELPLING* SG-3800589 SINGAPORE", "112.50"],
            ["12 DEC", "12 DEC", "COLD STORAGE HOUGANG SINGAPORE", "11.55"],
        ],
        page=2,
    )
    return _doc(
        [
            "UOB Credit Card Annual Fees Adjustment W.E.F 1 Jun 2023, "
            "the prevailing interest rate for computing finance charges "
            "applicable to your card account will be revised.",
            "UOB Personal Credit Card(s) Statement",
        ],
        [summary, ledger],
    )


def _dbs_debit_card_doc() -> dict:
    return _doc(
        ["DBS Visa Debit Card", "Statement Date: 20 Aug 2020"],
        [
            _table(
                [["DATE", "DESCRIPTION", "", "", "", "", "AMOUNT (S$)", ""]],
                [
                    [
                        "JANE DOE'S CARD CARD NO.: 4000-XXXX-XXXX-1234",
                        "JANE DOE'S CARD CARD NO.: 4000-XXXX-XXXX-1234",
                        "", "", "", "", "", "",
                    ],
                    [
                        "NEW TRANSACTIONS", "NEW TRANSACTIONS",
                        "", "", "", "", "", "",
                    ],
                    ["05 AUG", "GRAB *GRABFOOD", "", "SINGAPORE", "SG", "$", "$", "14.50"],
                    ["12 AUG", "FAIRPRICE FINEST", "", "SINGAPORE", "SG", "", "", "AUG $ 21.88"],
                    ["16 AUG", "KOPI TIAM $", "", "", "", "", "$", "67.50"],
                    ["TOTAL", "TOTAL", "", "", "", "", "$", "103.88"],
                    ["GRAND TOTAL", "", "", "", "", "", "$", "103.88"],
                ],
                page=1,
            ),
        ],
    )


def _dbs_cashline_doc() -> dict:
    info_tbl = _table(
        [["ACCOUNT NUMBER", "STATEMENT PRINTED ON"]],
        [["012-345678-9", "20 Mar 2020"]],
        page=1,
    )
    ledger = _table(
        [["DATE", "TRANSACTION ACTIVITY", "AMOUNT ($)"]],
        [
            ["", "PREVIOUS BALANCE", "1,000.00"],
            ["02 Mar", "CASHLINE INTEREST CHARGE", "15.50"],
            ["10 Mar", "FAST PAYMENT RECEIVED", "500.00 CR"],
            ["", "SUB-TOTAL", "515.50"],
            ["", "CLOSING BALANCE", "515.50"],
            ["", "MINIMUM PAYMENT DUE", "50.00"],
        ],
        page=1,
    )
    return _doc(
        ["DBS Cashline Statement"] + [f"Header filler {i}" for i in range(30)],
        [info_tbl, ledger],
    )


# ============================================================================
# 1. Content-addressed IDs & fingerprints
# ============================================================================

class TestBase36Id:
    def test_deterministic_and_3char_base36(self):
        first = rx.base36_id("Date|Description|Amount|cols=3")
        second = rx.base36_id("Date|Description|Amount|cols=3")
        assert first == second
        assert re.fullmatch(r"[0-9a-z]{3}", first)

    def test_collision_salt_bumping(self):
        base = rx.base36_id("same-input")
        bump1 = rx.base36_id("same-input", {base})
        bump2 = rx.base36_id("same-input", {base, bump1})
        assert len({base, bump1, bump2}) == 3
        for tok in (base, bump1, bump2):
            assert re.fullmatch(r"[0-9a-z]{3}", tok)
        # Bumping is deterministic for the same taken set
        assert rx.base36_id("same-input", {base}) == bump1
        assert rx.base36_id("same-input", {base, bump1}) == bump2


class TestTableFingerprint:
    def test_header_cells_and_ncol_sensitivity(self):
        g1 = _grid([["Date", "Description", "Amount"]], [["01 Jan", "Tea", "2.00"]])
        g2 = _grid([["Date", "Activity", "Amount"]], [["01 Jan", "Tea", "2.00"]])
        g3 = _grid([["Date", "Description", "Amount", ""]], [["01 Jan", "Tea", "2.00", ""]])
        fp1 = rx.table_fingerprint(g1)
        fp2 = rx.table_fingerprint(g2)
        fp3 = rx.table_fingerprint(g3)
        assert len({fp1, fp2, fp3}) == 3
        # Same header + ncol with different body yields identical fingerprint
        g1_other_body = _grid([["Date", "Description", "Amount"]], [["05 Feb", "Coffee", "5.50"]])
        assert rx.table_fingerprint(g1_other_body) == fp1

    def test_multi_row_header(self):
        single = _grid([["Date", "Description", "Amount"]], [["01 Jan", "Tea", "2.00"]])
        multi = _grid(
            [["Transaction Details", "Transaction Details", "Transaction Details"],
             ["Date", "Description", "Amount"]],
            [["01 Jan", "Tea", "2.00"]],
        )
        assert rx.table_fingerprint(single) != rx.table_fingerprint(multi)

    def test_headerless_first_row_fallback_and_empty_grid(self):
        headerless = [
            [_cell("Date"), _cell("Description"), _cell("Amount")],
            [_cell("01 Jan"), _cell("Tea"), _cell("2.00")],
        ]
        with_hdr = _grid([["Date", "Description", "Amount"]], [["01 Jan", "Tea", "2.00"]])
        assert rx.table_fingerprint(headerless) == rx.table_fingerprint(with_hdr)
        assert rx.table_fingerprint([]) == rx.base36_id("|cols=0")

    def test_artifact_scoped_collision_bumping(self):
        g = _grid([["Date", "Description", "Amount"]], [["01 Jan", "Tea", "2.00"]])
        taken: set[str] = set()
        fp1 = rx.table_fingerprint(g, taken)
        taken.add(fp1)
        fp2 = rx.table_fingerprint(g, taken)
        taken.add(fp2)
        fp3 = rx.table_fingerprint(g, taken)
        assert len({fp1, fp2, fp3}) == 3


class TestRowCanonicalAndKey:
    def test_row_canonical_normalization(self):
        c1 = rx.row_canonical("2024-05-01", "  FairPrice   Finest \n SG ", 12.5, "debit", "SGD")
        c2 = rx.row_canonical("2024-05-01", "fairprice finest sg", 12.50, "debit", "SGD")
        assert c1 == c2 == "2024-05-01|fairprice finest sg|12.50|debit|SGD"
        assert rx.row_canonical(None, "Fee", 1, "debit", "SGD") == "|fee|1.00|debit|SGD"

    def test_duplicate_rows_and_hash_collisions_receive_deterministic_occurrence_salts(self):
        # Precomputed 16-bit hash collision in row_canonical space:
        # both "merchant-257" and "merchant-358" hash to "dw0".
        c1 = rx.row_canonical("2024-05-01", "merchant-257", 10.00, "debit", "SGD")
        c2 = rx.row_canonical("2024-05-01", "merchant-358", 10.00, "debit", "SGD")
        assert c1 != c2
        assert rx.base36_id(c1) == rx.base36_id(c2) == "dw0"

        doc = _doc(
            ["Statement Date: 31 May 2024"],
            [
                _table(
                    [["DATE", "DESCRIPTION", "AMOUNT (S$)"]],
                    [
                        ["01 May", "merchant-257", "10.00"],
                        ["01 May", "  MERCHANT-257  ", "10.00"],  # 2nd identical occurrence
                        ["01 May", "merchant-257", "10.00"],      # 3rd identical occurrence
                        ["01 May", "merchant-358", "10.00"],      # distinct canonical, colliding hash
                    ],
                ),
            ],
        )
        tables = rx.extract_tables(doc)
        assert len(tables) == 1
        rows = tables[0]["rows"]
        assert len(rows) == 4
        assert [r["ord"] for r in rows] == [0, 1, 2, 3]
        # Every row in the table receives a strictly unique key
        assert len({r["row_key"] for r in rows}) == len(rows)
        # 1st, 2nd, 3rd duplicate occurrences receive deterministic #0/#1/#2 salts
        assert rows[0]["row_key"] == rx.base36_id(c1) == "dw0"
        assert rows[1]["row_key"] == rx.base36_id(c1, {rows[0]["row_key"]})
        assert rows[2]["row_key"] == rx.base36_id(c1, {rows[0]["row_key"], rows[1]["row_key"]})
        # Distinct colliding canonical string is deterministically salt-bumped
        assert rows[3]["row_key"] == rx.base36_id(
            c2, {rows[0]["row_key"], rows[1]["row_key"], rows[2]["row_key"]}
        )

        # Inserting an unrelated row earlier in the table leaves duplicate rows' keys unchanged
        doc_shifted = _doc(
            ["Statement Date: 31 May 2024"],
            [
                _table(
                    [["DATE", "DESCRIPTION", "AMOUNT (S$)"]],
                    [
                        ["01 May", "unrelated coffee shop", "4.50"],
                        ["01 May", "merchant-257", "10.00"],
                        ["01 May", "  MERCHANT-257  ", "10.00"],
                        ["01 May", "merchant-257", "10.00"],
                        ["01 May", "merchant-358", "10.00"],
                    ],
                ),
            ],
        )
        shifted_rows = rx.extract_tables(doc_shifted)[0]["rows"]
        assert len(shifted_rows) == 5
        assert len({r["row_key"] for r in shifted_rows}) == len(shifted_rows)
        assert [r["row_key"] for r in shifted_rows[1:4]] == [
            rows[0]["row_key"],
            rows[1]["row_key"],
            rows[2]["row_key"],
        ]


# ============================================================================
# 2. Statement period & row date parsing
# ============================================================================

class TestInferStatementPeriod:
    def test_as_at(self):
        doc = _doc(["Statement of Account as at 30 Nov 2026"], [])
        assert rx.infer_statement_period(doc) == (2026, 11)

    def test_statement_date(self):
        doc = _doc(["Statement Date: 15 Oct 2025"], [])
        assert rx.infer_statement_period(doc) == (2025, 10)

    def test_split_cell_statement_summary_day_then_mon_year(self):
        tbl = _table(
            [["Statement Summary", "12"]],
            [["Statement Date (Date of Statement)", "NOV 2026"]],
        )
        assert rx.infer_statement_period(_doc([], [tbl])) == (2026, 11)

    def test_split_cell_statement_summary_day_mon_then_year(self):
        tbl = _table(
            [["Statement Summary", "12 JAN"]],
            [["Statement Date (Date of Statement)", "2022"]],
        )
        assert rx.infer_statement_period(_doc([], [tbl])) == (2022, 1)

    def test_split_cell_statement_summary_mon_then_day_year(self):
        """202312 corpus shape: month rides the summary row, DAY YEAR the
        statement-date row (PERSONAL CREDIT CARD STATEMENT_202312)."""
        tbl = _table(
            [["Statement Summary", "DEC"]],
            [["Statement Date Total Credit Limit", "12 2023"]],
        )
        assert rx.infer_statement_period(_doc([], [tbl])) == (2023, 12)

    def test_effective_dated_notice_is_not_last_resort_closing(self):
        """202312 regression: with no parsable closing stamp anywhere, the
        last-resort head scan must not anchor on a rate-revision notice
        ('W.E.F 1 Jun 2023') — that anchor year-shifted Nov/Dec rows by
        one. Honest fallback is None."""
        decoy = _doc(
            ["UOB Credit Card Annual Fees Adjustment W.E.F 1 Jun 2023, "
             "the prevailing interest rate will be revised."],
            [],
        )
        assert rx.infer_statement_period(decoy) is None

    def test_last_resort_skips_effective_dated_and_takes_real_date(self):
        texts = (
            ["Rates revision W.E.F 1 Jun 2023, see brochure."]
            + [f"Filler {i}" for i in range(20)]
            + ["Issued 20 Mar 2020"]
        )
        assert rx.infer_statement_period(_doc(texts, [])) == (2020, 3)

    def test_range_end(self):
        doc = _doc(["Statement Period: 01 Dec 2023 to 31 Jan 2024"], [])
        assert rx.infer_statement_period(doc) == (2024, 1)

    def test_fallback_period_used_when_no_explicit_closing_date(self):
        doc = _doc(["DBS Account Summary", "Printed 15 Jan 2023"], [])
        assert rx.infer_statement_period(doc, fallback_period="2024-06") == (2024, 6)

    def test_cashline_statement_printed_on_in_table_and_text(self):
        # Column-aligned table with another date in a neighboring column
        tbl = _table(
            [["PAYMENT DUE DATE", "STATEMENT PRINTED ON"]],
            [["15 Apr 2020", "20 Mar 2020"]],
        )
        assert rx.infer_statement_period(_doc(["DBS Cashline"], [tbl])) == (2020, 3)

        # Inline text form
        doc_inline = _doc(["DBS Cashline", "STATEMENT PRINTED ON 20 Mar 2020"], [])
        assert rx.infer_statement_period(doc_inline) == (2020, 3)

    def test_cashline_full_date_beyond_chunk_25_within_60(self):
        texts = [f"Header line {i}" for i in range(40)] + ["20 Mar 2020"]
        assert rx.infer_statement_period(_doc(texts, [])) == (2020, 3)

    def test_none_when_absent(self):
        doc = _doc(["No dates anywhere in this document"], [])
        assert rx.infer_statement_period(doc) is None


class TestParseRowDate:
    def test_dd_mon_same_year(self):
        assert rx.parse_row_date("02 Dec", (2021, 12)) == "2021-12-02"

    def test_dec_to_jan_year_wraparound(self):
        assert rx.parse_row_date("30 Dec", (2022, 1)) == "2021-12-30"
        assert rx.parse_row_date("05 Jan", (2022, 1)) == "2022-01-05"

    def test_dd_mon_yyyy(self):
        assert rx.parse_row_date("14 Feb 2023", None) == "2023-02-14"

    def test_dd_slash_mm(self):
        assert rx.parse_row_date("05/08", (2024, 8)) == "2024-08-05"
        assert rx.parse_row_date("28/12", (2024, 1)) == "2023-12-28"

    def test_invalid_day_rejected(self):
        assert rx.parse_row_date("32 Dec", (2021, 12)) is None
        assert rx.parse_row_date("29 Feb 2023", None) is None

    def test_none_when_period_missing(self):
        assert rx.parse_row_date("02 Dec", None) is None
        assert rx.parse_row_date("05/08", None) is None


# ============================================================================
# 3. Extraction across all 5 statement families + non-ledger rejection
# ============================================================================

class TestExtractTables:
    def test_uob_one_account(self):
        tables = rx.extract_tables(_uob_one_account_doc())
        assert len(tables) == 1
        t = tables[0]
        assert t["ord"] == 0
        assert t["page"] == 2
        assert re.fullmatch(r"[0-9a-z]{3}", t["table_fp"])
        rows = t["rows"]
        # BALANCE B/F and Total excluded
        assert len(rows) == 4
        assert [(r["date"], r["desc"], r["amount"], r["direction"], r["balance"], r["currency"]) for r in rows] == [
            ("2021-12-02", "One Bonus Interest", 0.38, "credit", 1000.38, "SGD"),
            ("2021-12-05", "FAST Transfer Out", 250.50, "debit", 749.88, "SGD"),
            ("2021-12-18", "Salary GIRO", 3500.00, "credit", 4249.88, "SGD"),
            ("2021-12-29", "SP Group Bill", 120.25, "debit", 4129.63, "SGD"),
        ]
        assert rows[0]["raw_cells"] == ["02 Dec", "One Bonus Interest", "", "0.38", "1,000.38"]

    def test_uob_combine_deposits_only(self):
        tables = rx.extract_tables(_uob_combine_deposits_only_doc())
        assert len(tables) == 1
        rows = tables[0]["rows"]
        assert len(rows) == 2
        assert all(r["direction"] == "credit" for r in rows)
        assert [r["amount"] for r in rows] == [1.25, 10.00]
        assert [r["balance"] for r in rows] == [501.25, 511.25]

    def test_dbs_consolidated_srs_and_empty_cpfis_shell(self):
        tables = rx.extract_tables(_dbs_consolidated_srs_cpfis_doc())
        assert len(tables) == 2
        assert tables[0]["ord"] == 0 and tables[0]["page"] == 2
        assert tables[1]["ord"] == 1 and tables[1]["page"] == 3
        # Identical headers across two tables produce distinct bumped fingerprints
        assert tables[0]["table_fp"] != tables[1]["table_fp"]
        # SRS movements extracted
        assert [(r["date"], r["amount"], r["direction"], r["balance"]) for r in tables[0]["rows"]] == [
            ("2026-11-05", 1500.00, "credit", 11500.00),
            ("2026-11-20", 500.00, "debit", 11000.00),
        ]
        # Empty CPFIS ledger shell (B/F + C/F only) emitted with empty rows
        assert tables[1]["rows"] == []

    def test_uob_personal_credit_card_continued_pages_and_fx(self):
        tables = rx.extract_tables(_uob_credit_card_doc())
        assert len(tables) == 2
        assert tables[0]["page"] == 2 and tables[1]["page"] == 3
        assert tables[0]["table_fp"] != tables[1]["table_fp"]

        all_rows = tables[0]["rows"] + tables[1]["rows"]
        assert len(all_rows) == 4
        assert all(r["balance"] is None for r in all_rows)
        assert [(r["date"], r["desc"], r["amount"], r["direction"], r["currency"]) for r in all_rows] == [
            ("2021-12-27", "PAYMENT - THANK YOU", 500.00, "credit", "SGD"),
            ("2022-01-03", "AMAZON US USD 50.00", 67.50, "debit", "SGD"),
            ("2022-01-07", "FAIRPRICE XTRA", 42.30, "debit", "SGD"),
            ("2022-01-09", "REFUND MERCHANT", 10.00, "credit", "SGD"),
        ]

    def test_dbs_visa_debit_card_spanned_desc_banners_totals_and_leaked_month(self):
        tables = rx.extract_tables(_dbs_debit_card_doc())
        assert len(tables) == 1
        rows = tables[0]["rows"]
        # Banner rows, NEW TRANSACTIONS, TOTAL, GRAND TOTAL all skipped; 3 real rows kept
        assert len(rows) == 3
        assert all(r["balance"] is None and r["direction"] == "debit" and r["currency"] == "SGD" for r in rows)
        assert [(r["date"], r["desc"], r["amount"]) for r in rows] == [
            ("2020-08-05", "GRAB *GRABFOOD SINGAPORE SG", 14.50),
            ("2020-08-12", "FAIRPRICE FINEST SINGAPORE SG", 21.88),
            ("2020-08-16", "KOPI TIAM", 67.50),
        ]

    def test_col0_total_summary_rows_excluded(self):
        # Covers col-0 GRAND TOTAL, TOTAL|TOTAL, and balance-ledger col-0 Total
        assert rx._is_summary_row(["GRAND TOTAL", "$", "103.88"], "GRAND TOTAL")
        assert rx._is_summary_row(["TOTAL", "TOTAL", "$ 52.35"], "TOTAL")
        assert rx._is_summary_row(["Total", "", "0.00 0.00", ""], "Total")
        assert rx._is_summary_row(["SGD", "SUB TOTAL", "$ 52.35"], "SGD")
        # Real dated row with 'Total' in description is not skipped
        assert not rx._is_summary_row(["02 Dec", "Total Energies", "50.00"], "02 Dec")

    def test_dbs_cashline(self):
        tables = rx.extract_tables(_dbs_cashline_doc())
        assert len(tables) == 1
        rows = tables[0]["rows"]
        assert len(rows) == 2
        assert [(r["date"], r["desc"], r["amount"], r["direction"], r["balance"], r["currency"]) for r in rows] == [
            ("2020-03-02", "CASHLINE INTEREST CHARGE", 15.50, "debit", None, "SGD"),
            ("2020-03-10", "FAST PAYMENT RECEIVED", 500.00, "credit", None, "SGD"),
        ]

    def test_non_ledger_tables_rejected(self):
        fx_tbl = _table(
            [["Code", "FX, Gold, Silver", "Rate"]],
            [["USD", "US Dollar", "1.3400"], ["EUR", "Euro", "1.4500"]],
        )
        deposits_summary = _table(
            [["Deposits", "Currency", "Interest Earned^", "Charged^", "Balance"]],
            [["One Account", "SGD", "12.34", "0.00", "5,000.00"]],
        )
        portfolio_overview = _table(
            [["Account", "Currency", "Balance (SGD Equivalent)"]],
            [["Savings", "SGD", "5,000.00"], ["Total", "SGD", "5,000.00"]],
        )
        doc = _doc(
            ["Statement as at 30 Nov 2026"],
            [fx_tbl, deposits_summary, portfolio_overview],
        )
        assert rx.extract_tables(doc) == []

    def test_misflagged_balance_brought_forward_column_header(self):
        period_row = ["Period: 01 Jan 2024 to 31 Mar 2024", "", "", "", "", ""]
        col_header = ["Date", "Description", "Contract No.", "Withdrawal", "Deposit", "Balance (S$)"]
        bf_row = ["", "Balance Brought Forward", "", "", "", "0.00"]
        movements = [
            ["15 Jan", "Dividend Credit", "C1001", "", "125.50", "125.50"],
            ["20 Feb", "CPF Agent Bank Fee", "C1002", "2.18", "", "123.32"],
            ["", "Balance Carried Forward", "", "", "", "123.32"],
        ]

        doc_misflagged = _doc(
            ["DBS CPF Investment Account Statement"],
            [_table([period_row, col_header, bf_row], movements, page=1)],
        )
        doc_clean = _doc(
            ["DBS CPF Investment Account Statement"],
            [_table([period_row, col_header], [bf_row] + movements, page=1)],
        )

        tables_misflagged = rx.extract_tables(doc_misflagged)
        tables_clean = rx.extract_tables(doc_clean)

        assert len(tables_misflagged) == 1
        assert len(tables_clean) == 1
        assert tables_misflagged[0]["table_fp"] == tables_clean[0]["table_fp"]
        assert tables_misflagged[0]["rows"] == tables_clean[0]["rows"]
        assert [
            (r["date"], r["desc"], r["amount"], r["direction"], r["balance"], r["currency"])
            for r in tables_misflagged[0]["rows"]
        ] == [
            ("2024-01-15", "Dividend Credit", 125.50, "credit", 125.50, "SGD"),
            ("2024-02-20", "CPF Agent Bank Fee", 2.18, "debit", 123.32, "SGD"),
        ]

        report = rx.audit_tables(doc_misflagged, tables_misflagged)
        assert report["status"] == "pass", report
        assert report["checks_failed"] == 0
        assert report["checks_passed"] == 2

        # Also verify BALANCE B/F misflagged as column_header=True
        bf_short_misflagged = _grid(
            [col_header, ["", "BALANCE B/F", "", "", "", "0.00"]],
            movements,
        )
        bf_short_clean = _grid(
            [col_header],
            [["", "BALANCE B/F", "", "", "", "0.00"]] + movements,
        )
        assert rx.table_fingerprint(bf_short_misflagged) == rx.table_fingerprint(bf_short_clean)
        assert rx._grid_to_header_body(bf_short_misflagged) == rx._grid_to_header_body(bf_short_clean)


    def test_uob_202312_month_split_anchor_and_row_years(self):
        """202312 regression, end to end: the closing anchor must come
        from the split summary cells (2023, 12) — NOT from the 'W.E.F
        1 Jun 2023' rate notice via the last-resort head scan — so the
        month-only Nov/Dec rows resolve to 2023, not 2022."""
        doc = _uob_credit_card_202312_doc()
        assert rx.infer_statement_period(doc) == (2023, 12)
        tables = rx.extract_tables(doc)
        rows = [r for t in tables for r in t["rows"]]
        assert len(rows) == 5
        assert rows[0]["date"] == "2023-11-13"
        assert rows[-1]["date"] == "2023-12-12"


# ============================================================================
# 4. Mathematical self-verification audit (pass & fail paths)
# ============================================================================

class TestAuditTables:
    @pytest.mark.parametrize(
        "doc_factory",
        [
            _uob_one_account_doc,
            _uob_fused_header_doc,
            _uob_combine_deposits_only_doc,
            _dbs_consolidated_srs_cpfis_doc,
            _uob_credit_card_doc,
            _dbs_debit_card_doc,
            _dbs_cashline_doc,
        ],
        ids=[
            "uob_one_account",
            "uob_fused_header",
            "uob_combine_deposits_only",
            "dbs_srs_cpfis",
            "uob_credit_card",
            "dbs_debit_card",
            "dbs_cashline",
        ],
    )
    def test_pass_paths(self, doc_factory):
        doc = doc_factory()
        tables = rx.extract_tables(doc)
        report = rx.audit_tables(doc, tables)
        assert report["status"] == "pass", report
        assert report["checks_failed"] == 0
        assert report["checks_passed"] >= 1
        assert report["failures"] == []

    def test_debit_card_grand_total_only_in_col0_passes(self):
        doc = _doc(
            ["DBS Visa Debit Card", "Statement Date: 20 Aug 2020"],
            [
                _table(
                    [["DATE", "DESCRIPTION", "AMOUNT (S$)"]],
                    [
                        ["05 AUG", "GRAB *GRABFOOD", "$ 40.00"],
                        ["12 AUG", "FAIRPRICE FINEST", "AUG $ 63.88"],
                        ["GRAND TOTAL", "$", "103.88"],
                    ],
                ),
            ],
        )
        tables = rx.extract_tables(doc)
        assert len(tables[0]["rows"]) == 2
        report = rx.audit_tables(doc, tables)
        assert report["status"] == "pass"
        assert report["checks_passed"] == 1
        assert report["checks_failed"] == 0

    def test_fail_tampered_balance_continuity(self):
        doc = _uob_one_account_doc()
        tables = rx.extract_tables(doc)
        # Tamper running balance on row 1 (expected 749.88 -> 799.88)
        tables[0]["rows"][1]["balance"] = 799.88
        report = rx.audit_tables(doc, tables)
        assert report["status"] == "fail"
        assert report["checks_failed"] >= 1
        assert any(f["kind"] == "balance_continuity" for f in report["failures"])

    def test_fail_dropped_credit_card_cr_row(self):
        doc = _uob_credit_card_doc()
        tables = rx.extract_tables(doc)
        # Drop the 10.00 CR refund row on page 3
        tables[1]["rows"] = [r for r in tables[1]["rows"] if r["direction"] != "credit"]
        report = rx.audit_tables(doc, tables)
        assert report["status"] == "fail"
        assert any(f["kind"] == "credit_card_total_mismatch" for f in report["failures"])

    def test_fail_mismatched_debit_card_total(self):
        doc = copy.deepcopy(_dbs_debit_card_doc())
        # Tamper GRAND TOTAL to disagree with itemized sum (103.88 -> 199.00)
        grid = doc["tables"][0]["data"]["grid"]
        grid[-1][-1]["text"] = "199.00"
        tables = rx.extract_tables(doc)
        report = rx.audit_tables(doc, tables)
        assert report["status"] == "fail"
        assert any(f["kind"] == "debit_card_total_mismatch" for f in report["failures"])

    def test_overdraft_od_balance_parsing_and_continuity_audit(self):
        assert rx._parse_amount("22.50OD") == (22.50, True, None, False)
        assert rx._parse_amount("22.50 OD") == (22.50, True, None, False)
        assert rx._parse_amount("SGD 22.50OD") == (22.50, True, "SGD", False)
        # Non-numeric words ending in "od" must not match OD suffix
        assert rx._parse_amount("Period") == (None, False, None, True)
        assert rx._parse_amount("Food") == (None, False, None, True)
        assert rx._parse_amount("OD") == (None, False, None, True)

        doc = _doc(
            ["United Overseas Bank", "Statement of Account as at 31 Dec 2023"],
            [
                _table(
                    [["Date", "Description", "Withdrawals SGD", "Deposits SGD", "Balance SGD"]],
                    [
                        ["", "BALANCE B/F", "", "", "42.36"],
                        ["10 Dec", "GIRO Deduction", "64.86", "", "22.50OD"],
                        ["10 Dec", "GIRO Reversal", "", "64.86", "42.36"],
                        ["", "Total", "64.86", "64.86", ""],
                    ],
                    page=2,
                ),
            ],
        )
        tables = rx.extract_tables(doc)
        assert len(tables) == 1
        rows = tables[0]["rows"]
        assert [(r["date"], r["desc"], r["amount"], r["direction"], r["balance"]) for r in rows] == [
            ("2023-12-10", "GIRO Deduction", 64.86, "debit", -22.50),
            ("2023-12-10", "GIRO Reversal", 64.86, "credit", 42.36),
        ]

        report = rx.audit_tables(doc, tables)
        assert report["status"] == "pass", report
        assert report["checks_failed"] == 0
        assert report["checks_passed"] >= 2
        assert report["failures"] == []
        assert report["anomalies"] == []


# ============================================================================
# 5. Schema conformance against schemas/types/entities/artifact.schema.json
# ============================================================================

def _matches_json_type(value, expected_type: str) -> bool:
    if expected_type == "null":
        return value is None
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "object":
        return isinstance(value, dict)
    raise AssertionError(f"Unsupported schema type: {expected_type}")


def _validate_against_schema(value, schema: dict, path: str = "$") -> None:
    expected = schema.get("type")
    if expected is not None:
        allowed = expected if isinstance(expected, list) else [expected]
        assert any(_matches_json_type(value, t) for t in allowed), (
            f"{path}: {value!r} does not match type {allowed}"
        )
    if value is None:
        return
    if "enum" in schema:
        assert value in schema["enum"], f"{path}: {value!r} not in {schema['enum']}"
    if "pattern" in schema and isinstance(value, str):
        assert re.search(schema["pattern"], value) is not None, (
            f"{path}: {value!r} does not match pattern {schema['pattern']!r}"
        )
    if schema.get("format") == "date" and isinstance(value, str):
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), f"{path}: bad ISO date {value!r}"
        _dt.date.fromisoformat(value)
    if "minimum" in schema and isinstance(value, (int, float)):
        assert value >= schema["minimum"], f"{path}: {value} < minimum {schema['minimum']}"
    if isinstance(value, list) and "items" in schema:
        for idx, item in enumerate(value):
            _validate_against_schema(item, schema["items"], f"{path}[{idx}]")
    if isinstance(value, dict):
        props = schema.get("properties") or {}
        for req in schema.get("required") or []:
            assert req in value, f"{path}: missing required field {req!r}"
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(props)
            assert not extra, f"{path}: unexpected properties {sorted(extra)}"
        for key, prop_val in value.items():
            if key in props:
                _validate_against_schema(prop_val, props[key], f"{path}.{key}")


class TestArtifactSchemaConformance:
    def test_extracted_tables_conform_to_artifact_schema(self):
        schema_doc = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        artifact_props = schema_doc["allOf"][1]["properties"]
        tables_schema = artifact_props["tables"]

        for factory in (
            _uob_one_account_doc,
            _uob_fused_header_doc,
            _uob_combine_deposits_only_doc,
            _dbs_consolidated_srs_cpfis_doc,
            _uob_credit_card_doc,
            _dbs_debit_card_doc,
            _dbs_cashline_doc,
        ):
            tables = rx.extract_tables(factory())
            assert tables, f"{factory.__name__} produced no tables"
            _validate_against_schema(tables, tables_schema, f"{factory.__name__}.tables")


# ============================================================================
# 6. Derived-data invariants (ingest wiring & remediation invalidation)
# ============================================================================

class _FakeEntityAPI:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
        self._seq = 0

    def create(self, entity_type: str, data: dict) -> str:
        self._seq += 1
        uuid = f"core_art-{self._seq}"
        self._conn.execute(
            """INSERT INTO entity (uuid, type, data, created_at, updated_at, superseded_by)
               VALUES (?, ?, ?, '2026-12-08T00:00:00+00:00', '2026-12-08T00:00:00+00:00', NULL)""",
            (uuid, entity_type, json.dumps(data)),
        )
        return uuid

    def update_data(self, uuid: str, data: dict) -> None:
        self._conn.execute(
            "UPDATE entity SET data = ? WHERE uuid = ?",
            (json.dumps(data), uuid),
        )


class _FakeCore:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
        self.entity = _FakeEntityAPI(conn)

    def _get_conn(self) -> sqlite3.Connection:
        return self._conn


class _FakeSoil:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def _get_connection(self) -> sqlite3.Connection:
        return self._conn

    def create_fact(self, fact) -> None:
        self._conn.execute(
            """INSERT INTO item (uuid, _type, realized_at, canonical_at,
                                 integrity_hash, fidelity, superseded_by,
                                 superseded_at, data, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fact.uuid,
                fact._type,
                fact.realized_at,
                fact.canonical_at,
                fact.integrity_hash,
                fact.fidelity,
                fact.superseded_by,
                fact.superseded_at,
                json.dumps(fact.data),
                json.dumps(fact.metadata) if fact.metadata else None,
            ),
        )


def _make_entity_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE entity (
               uuid TEXT PRIMARY KEY, type TEXT NOT NULL, data TEXT,
               created_at TEXT, updated_at TEXT, superseded_by TEXT)"""
    )
    return conn


def _make_item_conn() -> sqlite3.Connection:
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


@contextmanager
def _ctx(obj):
    yield obj


class TestDerivedDataInvariants:
    def test_rederive_artifact_drops_stale_tables(self, monkeypatch):
        conn = _make_entity_conn()
        stale_tables = rx.extract_tables(_uob_one_account_doc())
        assert stale_tables
        initial_data = {
            "label": "One_Account_202112.pdf",
            "content": "old docling markdown",
            "content_type": "text/markdown",
            "source": {
                "document_uuid": "soil_old-doc",
                "file_uuid": "soil_file-1",
                "sha256": "deadbeef",
            },
            "tables": stale_tables,
        }
        conn.execute(
            """INSERT INTO entity (uuid, type, data, created_at, updated_at, superseded_by)
               VALUES (?, 'Artifact', ?, '2026-12-08T00:00:00+00:00', '2026-12-08T00:00:00+00:00', NULL)""",
            ("core_art-stale", json.dumps(initial_data)),
        )
        core = _FakeCore(conn)
        monkeypatch.setattr(dr, "get_core", lambda: _ctx(core))

        updated_uuid = dr.rederive_artifact(
            new_doc_uuid="soil_new-glm-doc",
            att_uuid="soil_file-1",
            old_doc_uuid="soil_old-doc",
            markdown="United Overseas Bank Statement of Account as at 31 Dec 2021\n" + ("x" * 80),
            pages=2,
        )
        assert updated_uuid == "core_art-stale"
        row = conn.execute("SELECT data FROM entity WHERE uuid = ?", (updated_uuid,)).fetchone()
        saved = json.loads(row["data"])
        assert "tables" not in saved
        assert saved["source"]["document_uuid"] == "soil_new-glm-doc"
        assert saved["extraction"]["engine"] == "glm-ocr"

    def test_make_artifact_populates_tables_for_statement_only(self, tmp_path, monkeypatch):
        item_conn = _make_item_conn()
        item_conn.execute(
            "INSERT INTO item VALUES ('soil_file-1', 'File', '2026-12-08T00:00:00+00:00', "
            "'2026-12-08T00:00:00+00:00', NULL, 'full', NULL, NULL, ?, ?)",
            (json.dumps({"filename": "stmt.pdf"}), json.dumps({"scopes": ["triage-1"]})),
        )
        entity_conn = _make_entity_conn()
        soil = _FakeSoil(item_conn)
        core = _FakeCore(entity_conn)

        monkeypatch.setattr(ing, "STORE_ROOT", tmp_path / "store")
        monkeypatch.setattr(ing, "get_soil", lambda: _ctx(soil))
        monkeypatch.setattr(ing, "get_core", lambda: _ctx(core))
        monkeypatch.setattr(ing, "page_count", lambda p: 2)

        stmt_md = (
            "United Overseas Bank Statement of Account as at 31 Dec 2021\n\n"
            "| Date | Description | Withdrawals SGD | Deposits SGD | Balance SGD |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| | BALANCE B/F | | | 1,000.00 |\n"
            "| 02 Dec | One Bonus Interest | | 0.38 | 1,000.38 |\n"
        )
        monkeypatch.setattr(
            ing,
            "worker_convert",
            lambda path, timeout_s: {
                "status": "ok",
                "document": _uob_one_account_doc(),
                "markdown": stmt_md,
                "engine": {"name": "docling", "version": "2.153.0"},
                "seconds": 1.2,
                "pages": 2,
            },
        )
        status, _detail = ing.make_artifact(
            tmp_path / "stmt.pdf",
            fact_uuid="soil_file-1",
            sha="a" * 64,
            rel="stmt.pdf",
            filename="stmt.pdf",
            triage="triage-1",
        )
        assert status == ing.OK
        saved = json.loads(
            entity_conn.execute("SELECT data FROM entity WHERE uuid = 'core_art-1'").fetchone()["data"]
        )
        assert saved["doc_class"] == "statement"
        assert "tables" in saved and len(saved["tables"]) == 1
        assert len(saved["tables"][0]["rows"]) == 4

        # Non-statement artifact (tax invoice / bill) does not get `tables`
        item_conn.execute(
            "INSERT INTO item VALUES ('soil_file-2', 'File', '2026-12-08T00:00:00+00:00', "
            "'2026-12-08T00:00:00+00:00', NULL, 'full', NULL, NULL, ?, ?)",
            (json.dumps({"filename": "bill.pdf"}), json.dumps({"scopes": ["triage-1"]})),
        )
        bill_md = (
            "SP Group Tax Invoice\nInvoice No: 12345\nBilling Period: 01 Nov 2026 to 30 Nov 2026\n"
            "Total Amount Payable: SGD 88.50\nPayment Due: 15 Dec 2026\n"
        )
        monkeypatch.setattr(
            ing,
            "worker_convert",
            lambda path, timeout_s: {
                "status": "ok",
                "document": _doc([bill_md], []),
                "markdown": bill_md,
                "engine": {"name": "docling", "version": "2.153.0"},
                "seconds": 0.8,
                "pages": 1,
            },
        )
        status2, _detail2 = ing.make_artifact(
            tmp_path / "bill.pdf",
            fact_uuid="soil_file-2",
            sha="b" * 64,
            rel="bill.pdf",
            filename="bill.pdf",
            triage="triage-1",
        )
        assert status2 == ing.OK
        saved_bill = json.loads(
            entity_conn.execute("SELECT data FROM entity WHERE uuid = 'core_art-2'").fetchone()["data"]
        )
        assert saved_bill["doc_class"] == "bill"
        assert "tables" not in saved_bill
