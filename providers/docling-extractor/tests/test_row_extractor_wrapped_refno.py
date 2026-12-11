"""Tests for wrapped-cell Ref-No rectification (issue #30, extractor half):
loose `texts[]` node association + fold into ref-less card_ledger rows,
payment/rebate/fee exclusion, claimed/grid skip guards, sibling-convention
gate, in-grid continuation flag, and the `extract_tables` vs
`extract_tables_detailed` API split.

ALL fixture ref numbers, merchant names, and amounts are SYNTHETIC
(zero-padded digit runs, EXAMPLE-* merchants) — this repo is public; never
replace them with real statement data.

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_row_extractor_wrapped_refno.py -v`
"""

from __future__ import annotations

import re

import pytest

import row_extractor as rx


# ============================================================================
# DoclingDocument JSON fixture builders (mirrors test_row_extractor.py,
# extended with prov bboxes and structured loose texts nodes)
# ============================================================================

def _cell(text: str, *, header: bool = False) -> dict:
    return {"text": text, "column_header": header}


def _grid(
    header_rows: list[list[str]],
    body_rows: list[list[str]],
) -> list[list[dict]]:
    out = [[_cell(c, header=True) for c in row] for row in header_rows]
    out.extend([[_cell(c, header=False) for c in row] for row in body_rows])
    return out


def _table(
    header_rows: list[list[str]],
    body_rows: list[list[str]],
    *,
    page: int | None = 1,
    bbox: dict | None = None,
) -> dict:
    tbl: dict = {"data": {"grid": _grid(header_rows, body_rows)}}
    if page is not None:
        prov: dict = {"page_no": page}
        if bbox is not None:
            prov["bbox"] = bbox
        tbl["prov"] = [prov]
    return tbl


def _doc(texts: list, tables: list[dict]) -> dict:
    """texts entries: plain str -> {"text": s}; dict -> used verbatim
    (structured loose node carrying prov/bbox)."""
    return {
        "texts": [t if isinstance(t, dict) else {"text": t} for t in texts],
        "tables": tables,
    }


# --- UOB-CC-shaped card_ledger fixtures (synthetic values only) ---

CC_HEADER = ["Transaction Date", "Post Date", "Description", "Amount (S$)"]
CC_BBOX = {
    "l": 140.0, "t": 300.0, "r": 500.0, "b": 93.17,
    "coord_origin": "BOTTOMLEFT",
}


def _cc_table(body_rows: list[list[str]], *, page: int = 1, bbox: dict | None = CC_BBOX) -> dict:
    # NOTE: `_table` takes header_rows as a list of ROWS (list of lists),
    # mirroring test_row_extractor.py — CC_HEADER is a single row.
    return _table([CC_HEADER], body_rows, page=page, bbox=bbox)


def _loose_ref(
    digits: str,
    *,
    page: int = 1,
    t: float = 96.0,
    b: float = 91.0,
    l: float = 149.0,
    r: float = 285.0,
) -> dict:
    return {
        "text": f"Ref No. : {digits}",
        "prov": [{
            "page_no": page,
            "bbox": {"l": l, "t": t, "r": r, "b": b, "coord_origin": "BOTTOMLEFT"},
        }],
    }


REF_SIB_1 = "0000000000000000000011111"
REF_SIB_2 = "0000000000000000000022222"
REF_NODE_A = "0000000000000000000033333"
REF_NODE_B = "0000000000000000000044444"

REF_TAIL_RE = re.compile(r"\s+Ref No\. : \d{6,}$")


def _strip_ref_tail(desc: str) -> str:
    m = REF_TAIL_RE.search(desc)
    return desc[:m.start()] if m else desc


def _cc_doc(
    body_rows: list[list[str]],
    *,
    nodes: list[dict] | tuple = (),
    page: int = 1,
    bbox: dict | None = CC_BBOX,
) -> dict:
    return _doc(list(nodes), [_cc_table(body_rows, page=page, bbox=bbox)])


HAPPY_ROWS = [
    ["03 Jul", "04 Jul", f"EXAMPLE MART SINGAPORE Ref No. : {REF_SIB_1}", "12.34"],
    ["05 Jul", "06 Jul", f"EXAMPLE CAFE SINGAPORE Ref No. : {REF_SIB_2}", "5.67"],
    ["18 Jul", "19 Jul", "EXAMPLE SUPERMARKET SINGAPORE", "3.10"],
]


# ============================================================================
# 1. Happy-path fold
# ============================================================================

def test_happy_path_folds_ref_into_refless_row():
    doc = _cc_doc(HAPPY_ROWS, nodes=[_loose_ref(REF_NODE_A)])
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")

    assert len(out["tables"]) == 1
    rows = out["tables"][0]["rows"]
    assert len(rows) == 3
    folded = rows[-1]
    assert folded["date"] == "2026-07-18"
    assert folded["amount"] == 3.10
    assert folded["direction"] == "debit"
    assert folded["desc"] == f"EXAMPLE SUPERMARKET SINGAPORE Ref No. : {REF_NODE_A}"
    # raw_cells stay consistent: desc cell gains the tail, movement cells untouched
    assert folded["raw_cells"][2] == folded["desc"]
    assert folded["raw_cells"][0] == "18 Jul"
    assert folded["raw_cells"][1] == "19 Jul"
    assert folded["raw_cells"][3] == "3.10"
    # siblings untouched
    assert rows[0]["desc"] == f"EXAMPLE MART SINGAPORE Ref No. : {REF_SIB_1}"
    assert rows[1]["desc"] == f"EXAMPLE CAFE SINGAPORE Ref No. : {REF_SIB_2}"
    # content-addressed row_key changed for the folded row only
    assert rows[-1]["row_key"] != baseline[0]["rows"][-1]["row_key"]
    assert rows[0]["row_key"] == baseline[0]["rows"][0]["row_key"]
    assert rows[1]["row_key"] == baseline[0]["rows"][1]["row_key"]
    # exactly one folded anomaly with full context
    folded_anoms = [
        a for a in out["anomalies"] if a["kind"] == "wrapped_refno_folded"
    ]
    assert len(folded_anoms) == 1
    a = folded_anoms[0]
    assert a["table_ord"] == 0
    assert a["row_ord"] == folded["ord"] == 2
    assert a["row_key"] == folded["row_key"]


# ============================================================================
# 2. Payment-kind exclusion
# ============================================================================

def test_payment_kind_row_excluded_from_fold():
    rows = HAPPY_ROWS[:2] + [
        ["09 Jul", "10 Jul", "PAYMT THRU E-BANK (EP12345678)", "500.00"],
    ]
    doc = _cc_doc(rows, nodes=[_loose_ref(REF_NODE_A)])
    out = rx.extract_tables_detailed(doc, period="2026-07")
    table = out["tables"][0]
    assert table["rows"][-1]["desc"] == "PAYMT THRU E-BANK (EP12345678)"
    assert not any(
        a["kind"] == "wrapped_refno_folded" for a in out["anomalies"]
    )
    unmatched = [
        a for a in out["anomalies"] if a["kind"] == "wrapped_refno_unmatched"
    ]
    assert len(unmatched) == 1
    assert unmatched[0]["table_ord"] == 0


def test_rebate_and_fee_kind_rows_excluded_from_fold():
    rows = HAPPY_ROWS[:2] + [
        ["09 Jul", "10 Jul", "CASH REBATE", "1.20"],
        ["11 Jul", "12 Jul", "CARD MEMBERSHIP FEE", "96.00"],
    ]
    doc = _cc_doc(rows, nodes=[_loose_ref(REF_NODE_A)])
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert not any(
        a["kind"] == "wrapped_refno_folded" for a in out["anomalies"]
    )
    unmatched = [
        a for a in out["anomalies"] if a["kind"] == "wrapped_refno_unmatched"
    ]
    assert len(unmatched) == 1
    # both ref-less non-payment rows stayed ref-less
    descs = [r["desc"] for r in out["tables"][0]["rows"]]
    assert "CASH REBATE" in descs
    assert "CARD MEMBERSHIP FEE" in descs


# ============================================================================
# 3. Claimed-by-desc / grid skip guards
# ============================================================================

def test_node_claimed_by_sibling_desc_is_skipped_silently():
    doc = _cc_doc(HAPPY_ROWS, nodes=[_loose_ref(REF_SIB_1)])
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


def test_node_digits_fused_into_grid_cell_are_skipped_silently():
    fused_rows = HAPPY_ROWS + [["", f"CARD NO. : {REF_NODE_A}", "", ""]]
    doc = _cc_doc(fused_rows, nodes=[_loose_ref(REF_NODE_A)])
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


def test_duplicate_node_digits_fold_once():
    doc = _cc_doc(HAPPY_ROWS, nodes=[
        _loose_ref(REF_NODE_A, t=96.0),
        _loose_ref(REF_NODE_A, t=80.0),  # same digit run, lower on the page
    ])
    out = rx.extract_tables_detailed(doc, period="2026-07")
    folded = [
        a for a in out["anomalies"] if a["kind"] == "wrapped_refno_folded"
    ]
    assert len(folded) == 1
    assert not any(
        a["kind"] == "wrapped_refno_unmatched" for a in out["anomalies"]
    )
    assert out["tables"][0]["rows"][-1]["desc"] == (
        f"EXAMPLE SUPERMARKET SINGAPORE Ref No. : {REF_NODE_A}"
    )


# ============================================================================
# 4. Multi-loose-node ordering
# ============================================================================

def test_two_loose_nodes_claim_two_rows_in_reading_order():
    rows = [
        ["03 Jul", "04 Jul", f"EXAMPLE MART SINGAPORE Ref No. : {REF_SIB_1}", "12.34"],
        ["07 Jul", "08 Jul", "EXAMPLE BOOKSTORE", "9.99"],
        ["12 Jul", "13 Jul", "EXAMPLE PHARMACY", "4.55"],
        ["18 Jul", "19 Jul", f"EXAMPLE CAFE SINGAPORE Ref No. : {REF_SIB_2}", "5.67"],
    ]
    nodes = [
        _loose_ref(REF_NODE_A, t=96.0),  # topmost -> nearest (last) eligible row
        _loose_ref(REF_NODE_B, t=80.0),  # lower -> remaining eligible row
    ]
    doc = _cc_doc(rows, nodes=nodes)
    baseline = rx.extract_tables(_cc_doc(rows), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    trows = out["tables"][0]["rows"]
    assert len(trows) == 4
    assert trows[1]["desc"] == f"EXAMPLE BOOKSTORE Ref No. : {REF_NODE_B}"
    assert trows[2]["desc"] == f"EXAMPLE PHARMACY Ref No. : {REF_NODE_A}"
    assert trows[1]["row_key"] != baseline[0]["rows"][1]["row_key"]
    assert trows[2]["row_key"] != baseline[0]["rows"][2]["row_key"]
    folded = sorted(
        a["row_ord"] for a in out["anomalies"]
        if a["kind"] == "wrapped_refno_folded"
    )
    assert folded == [1, 2]


# ============================================================================
# 5. No-sibling-convention no-op
# ============================================================================

def test_no_sibling_ref_convention_is_silent_noop():
    rows = [
        ["03 Jul", "04 Jul", "EXAMPLE MART SINGAPORE", "12.34"],
        ["18 Jul", "19 Jul", "EXAMPLE SUPERMARKET SINGAPORE", "3.10"],
    ]
    doc = _cc_doc(rows, nodes=[_loose_ref(REF_NODE_A)])
    baseline = rx.extract_tables(_cc_doc(rows), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


# ============================================================================
# 6. In-grid continuation flag (flag-only, never folded)
# ============================================================================

def test_ingrid_continuation_row_is_flagged_not_folded():
    rows = [
        ["03 Jul", "04 Jul", f"EXAMPLE MART SINGAPORE Ref No. : {REF_SIB_1}", "12.34"],
        ["", "", "EXAMPLE BOOKSTORE CONTINUED", ""],
        ["18 Jul", "19 Jul", f"EXAMPLE CAFE SINGAPORE Ref No. : {REF_SIB_2}", "5.67"],
    ]
    out = rx.extract_tables_detailed(_cc_doc(rows), period="2026-07")
    trows = out["tables"][0]["rows"]
    assert len(trows) == 2  # the continuation row is still skipped
    suspects = [
        a for a in out["anomalies"]
        if a["kind"] == "ingrid_continuation_suspect"
    ]
    assert len(suspects) == 1
    assert suspects[0]["table_ord"] == 0
    assert suspects[0]["raw_cells"] == ["", "", "EXAMPLE BOOKSTORE CONTINUED", ""]
    assert not any(
        a["kind"] == "wrapped_refno_folded" for a in out["anomalies"]
    )


def test_ingrid_continuation_requires_convention_and_numbered_neighbor():
    # No ref-carrying sibling anywhere -> no flag.
    rows_no_conv = [
        ["03 Jul", "04 Jul", "EXAMPLE MART SINGAPORE", "12.34"],
        ["", "", "EXAMPLE BOOKSTORE CONTINUED", ""],
        ["18 Jul", "19 Jul", "EXAMPLE SUPERMARKET SINGAPORE", "3.10"],
    ]
    out = rx.extract_tables_detailed(_cc_doc(rows_no_conv), period="2026-07")
    assert out["anomalies"] == []

    # Continuation row NOT directly beneath a numbered row -> no flag.
    rows_gap = [
        ["03 Jul", "04 Jul", f"EXAMPLE MART SINGAPORE Ref No. : {REF_SIB_1}", "12.34"],
        ["", "", "", ""],
        ["", "", "EXAMPLE BOOKSTORE CONTINUED", ""],
        ["18 Jul", "19 Jul", f"EXAMPLE CAFE SINGAPORE Ref No. : {REF_SIB_2}", "5.67"],
    ]
    out = rx.extract_tables_detailed(_cc_doc(rows_gap), period="2026-07")
    assert out["anomalies"] == []


# ============================================================================
# 7. Negative controls
# ============================================================================

def test_no_loose_nodes_output_matches_baseline_with_zero_anomalies():
    out = rx.extract_tables_detailed(_cc_doc(HAPPY_ROWS), period="2026-07")
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    assert out["anomalies"] == []
    assert out["tables"] == baseline


def test_plain_texts_entries_without_prov_are_ignored():
    doc = _doc(
        ["United Overseas Bank", f"Ref No. : {REF_NODE_A}"],  # plain strings
        [_cc_table(HAPPY_ROWS)],
    )
    baseline = rx.extract_tables(
        _doc([], [_cc_table(HAPPY_ROWS)]), period="2026-07"
    )
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


def test_non_ref_node_text_is_ignored():
    doc = _cc_doc(HAPPY_ROWS, nodes=[{
        "text": "EXAMPLE PROMOTION LINE",
        "prov": [{"page_no": 1, "bbox": dict(CC_BBOX)}],
    }])
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


def test_node_on_other_page_is_ignored():
    doc = _cc_doc(HAPPY_ROWS, nodes=[_loose_ref(REF_NODE_A, page=2)])
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


def test_table_without_bbox_is_never_associated():
    doc = _cc_doc(HAPPY_ROWS, nodes=[_loose_ref(REF_NODE_A)], bbox=None)
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS, bbox=None), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


def test_non_bottomleft_coord_origin_is_never_associated():
    doc = _cc_doc(HAPPY_ROWS, nodes=[{
        "text": f"Ref No. : {REF_NODE_A}",
        "prov": [{"page_no": 1, "bbox": {
            "l": 149.0, "t": 96.0, "r": 285.0, "b": 91.0,
            "coord_origin": "TOPLEFT",
        }}],
    }])
    baseline = rx.extract_tables(_cc_doc(HAPPY_ROWS), period="2026-07")
    out = rx.extract_tables_detailed(doc, period="2026-07")
    assert out["tables"] == baseline
    assert out["anomalies"] == []


# ============================================================================
# 8. API-shape regression
# ============================================================================

def test_api_shape_bare_list_and_detailed_dict():
    doc = _cc_doc(HAPPY_ROWS, nodes=[_loose_ref(REF_NODE_A)])
    bare = rx.extract_tables(doc, period="2026-07")
    detailed = rx.extract_tables_detailed(doc, period="2026-07")
    assert isinstance(bare, list)
    assert isinstance(detailed, dict)
    assert set(detailed.keys()) == {"tables", "anomalies"}
    assert detailed["tables"] == bare
    assert detailed["anomalies"]
    # backfill_tables compatibility: the bare list already carries the fold
    assert bare[0]["rows"][-1]["desc"].endswith(f"Ref No. : {REF_NODE_A}")
