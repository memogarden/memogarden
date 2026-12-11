"""Tests for the Tier-A wrapped Ref-No repair tool
(`repair_wrapped_refno.py`, issue #30 repair half): plan loading (join keys
only), fold re-derivation via the landed detector, the fold op
(desc + raw_cells + row_key), the `agent-pdf-reference-fold` audit stamp
(old→new row_key mapping, prior-stamp preservation, NO suspect content),
PDF-needle gating, idempotency, and the --dry/--wet CLI paths against
hand-built tmp core.db/soil.db (zero live data).

ALL fixture ref numbers, merchant names, amounts, and labels are SYNTHETIC
(zero-padded digit runs, EXAMPLE-* merchants) — this repo is public; never
replace them with real statement data.

Run with the api venv:
`PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_repair_wrapped_refno.py -v`
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path

import pytest

import row_extractor as rx
import repair_wrapped_refno as rwr
import verify_wrapped_refno as vw


# ============================================================================
# Synthetic constants + docling fixture builders (mirrors
# test_row_extractor_wrapped_refno.py)
# ============================================================================

REF_SIB_1 = "0000000000000000000011111"
REF_SIB_2 = "0000000000000000000022222"
REF_NODE = "0000000000000000000033333"

MERCHANT_TARGET = "EXAMPLE SUPERMARKET SINGAPORE"
AMOUNT_TARGET = 3.10  # the only amount ever asserted; synthetic

ART_UUID = "art-1"  # opaque plan uuid; joined via bt.uid_pair either way

CC_HEADER = ["Transaction Date", "Post Date", "Description", "Amount (S$)"]
CC_BBOX = {
    "l": 140.0, "t": 300.0, "r": 500.0, "b": 93.17,
    "coord_origin": "BOTTOMLEFT",
}


def _cell(text: str, *, header: bool = False) -> dict:
    return {"text": text, "column_header": header}


def _grid(header_rows: list[list[str]], body_rows: list[list[str]]) -> list:
    out = [[_cell(c, header=True) for c in row] for row in header_rows]
    out.extend([[_cell(c, header=False) for c in row] for row in body_rows])
    return out


def _loose_ref(digits: str) -> dict:
    return {
        "text": f"Ref No. : {digits}",
        "prov": [{
            "page_no": 1,
            "bbox": {"l": 149.0, "t": 96.0, "r": 285.0, "b": 91.0,
                     "coord_origin": "BOTTOMLEFT"},
        }],
    }


BODY_ROWS = [
    ["03 Jul", "04 Jul", f"EXAMPLE MART SINGAPORE Ref No. : {REF_SIB_1}", "12.34"],
    ["05 Jul", "06 Jul", f"EXAMPLE CAFE SINGAPORE Ref No. : {REF_SIB_2}", "5.67"],
    ["18 Jul", "19 Jul", MERCHANT_TARGET, f"{AMOUNT_TARGET:.2f}"],
]


def _fixture_doc(*, with_node: bool = True) -> dict:
    """DoclingDocument-shaped doc whose fresh extraction folds REF_NODE into
    the ref-less EXAMPLE SUPERMARKET row."""
    texts: list = [{"text": "UOB Card Statement Example"}]
    if with_node:
        texts.append(_loose_ref(REF_NODE))
    return {
        "texts": texts,
        "tables": [{
            "prov": [{"page_no": 1, "bbox": dict(CC_BBOX)}],
            "data": {"grid": _grid([CC_HEADER], BODY_ROWS)},
        }],
    }


def _fixture_fresh() -> dict:
    return rx.extract_tables_detailed(_fixture_doc(), period="2026-07")


def _fixture_stored() -> tuple[dict, str, str]:
    """Pre-fold stored artifact data mirroring the live shape: the fresh
    extraction minus the fold on the target row, keyed content-addressed.
    Returns (data, table_fp, old_row_key)."""
    fresh = _fixture_fresh()["tables"][0]
    rows = copy.deepcopy(fresh["rows"])
    target = rows[-1]
    assert target["desc"] == f"{MERCHANT_TARGET} Ref No. : {REF_NODE}"
    assert target["amount"] == AMOUNT_TARGET
    # rewind the fold: strip tail from desc + raw_cells, re-key to the
    # pre-fold content address (what the old tables-only extractor stored)
    old_rk = rx.base36_id(rx.row_canonical(
        target["date"], MERCHANT_TARGET,
        target["amount"], target["direction"], target["currency"],
    ))
    target["desc"] = MERCHANT_TARGET
    target["raw_cells"][2] = MERCHANT_TARGET
    target["row_key"] = old_rk
    data = {
        "label": "EXAMPLE_CARD_STATEMENT_202607.pdf",
        "doc_class": "statement",
        "source": {},
        "classification": {
            "method": "rules-v2",
            "institution": "UOB",
            "period": "2026-07",
            "review": {"method": "human", "at": "2026-12-01T00:00:00+00:00"},
        },
        "tables": [{
            "table_fp": fresh["table_fp"],
            "ord": 0,
            "page": 1,
            "rows": rows,
        }],
    }
    return data, fresh["table_fp"], old_rk


def _suspect(table_fp: str, old_rk: str) -> dict[str, str]:
    return {
        "artifact_uuid": ART_UUID,
        "table_fp": table_fp,
        "row_key": old_rk,
    }


# ============================================================================
# Minimal stub PDF (copied from test_row_repair.py — correct xref offsets)
# ============================================================================

def _build_stub_pdf(path: Path, text: str) -> Path:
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


# ============================================================================
# 1. Plan loading — join keys only (public-repo discipline)
# ============================================================================

class TestLoadPlan:
    def test_samples_fields_are_dropped(self, tmp_path):
        # samples-like entry carrying desc/label/amount alongside join keys —
        # only the join keys may survive (never printed/stamped/committed).
        samples = {
            "tiers": {
                "tierA_desc_suspect_row_in_artifact_with_loose_node": [{
                    "artifact_uuid": ART_UUID,
                    "label": "EXAMPLE_CARD_STATEMENT_202607.pdf",
                    "institution": "UOB",
                    "period": "2026-07",
                    "table_fp": "t00",
                    "row_key": "abc",
                    "date": "2026-07-18",
                    "amount": AMOUNT_TARGET,
                    "direction": "debit",
                    "desc": f"{MERCHANT_TARGET} Ref No. : {REF_NODE}",
                    "table_rows": 3,
                    "table_ref_frac": 0.67,
                }],
            },
        }
        p = tmp_path / "samples.json"
        p.write_text(json.dumps(samples), encoding="utf-8")
        plan = rwr.load_plan(p, None)
        assert plan == [{"artifact_uuid": ART_UUID, "table_fp": "t00", "row_key": "abc"}]

    def test_explicit_plan_overrides(self, tmp_path):
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps([
            {"artifact_uuid": ART_UUID, "table_fp": "t01", "row_key": "xyz"},
        ]), encoding="utf-8")
        assert rwr.load_plan(tmp_path / "does-not-exist.json", str(plan_file)) == [
            {"artifact_uuid": ART_UUID, "table_fp": "t01", "row_key": "xyz"}
        ]

    def test_plan_entry_missing_key_raises(self, tmp_path):
        p = tmp_path / "plan.json"
        p.write_text(json.dumps([{"artifact_uuid": ART_UUID}]), encoding="utf-8")
        with pytest.raises(ValueError):
            rwr.load_plan(None, str(p))

    def test_plan_non_list_raises(self, tmp_path):
        p = tmp_path / "plan.json"
        p.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
        with pytest.raises(ValueError):
            rwr.load_plan(None, str(p))


# ============================================================================
# 2. Fold re-derivation via the landed detector
# ============================================================================

class TestDeriveFolds:
    def test_happy_path_derives_one_fold(self):
        data, fp, old_rk = _fixture_stored()
        fresh = _fixture_fresh()
        new_rk = fresh["tables"][0]["rows"][-1]["row_key"]
        folds, reports = rwr.derive_folds(
            data, _fixture_doc(), [_suspect(fp, old_rk)], cls=data["classification"],
        )
        assert len(folds) == 1
        f = folds[0]
        assert f["table_fp"] == fp
        assert f["old_row_key"] == old_rk
        assert f["new_row_key"] == new_rk
        assert f["digits"] == REF_NODE
        assert f["needles"] == [REF_NODE, "EXAMPLE SUPERMARKET"]
        assert f["anomaly_kind"] == "wrapped_refno_folded"
        assert f["ref_digits_len"] == len(REF_NODE)
        assert reports == [{
            "table_fp": fp, "old_row_key": old_rk,
            "new_row_key": new_rk, "folded": True, "status": "derived",
        }]

    def test_stamped_row_is_skipped_before_row_lookup(self):
        data, fp, old_rk = _fixture_stored()
        # Post-repair shape: stamp present, target row already folded and
        # re-keyed (the plan's old key no longer exists in stored tables).
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        data["classification"]["tables_review"] = {
            "method": rwr.STAMP_METHOD,
            "at": "2026-12-11T00:00:00+00:00",
            "by": rwr.STAMP_BY,
            "tool": rwr.TOOL_VERSION,
            "repairs": [rwr.repair_entry({
                "table_fp": fp, "old_row_key": old_rk, "new_row_key": new_rk,
                "anomaly_kind": "wrapped_refno_folded",
                "ref_digits_len": len(REF_NODE),
            }, True)],
        }
        tbl = data["tables"][0]
        tbl["rows"][-1] = copy.deepcopy(
            _fixture_fresh()["tables"][0]["rows"][-1]
        )
        folds, reports = rwr.derive_folds(
            data, _fixture_doc(), [_suspect(fp, old_rk)], cls=data["classification"],
        )
        assert folds == []
        assert reports == [{
            "table_fp": fp, "old_row_key": old_rk, "new_row_key": new_rk,
            "folded": True, "status": "skipped_already_stamped",
        }]

    def test_no_loose_node_reports_unfolded(self):
        data, fp, old_rk = _fixture_stored()
        # fresh extraction without the node == stored exactly
        fresh = rx.extract_tables_detailed(_fixture_doc(with_node=False), period="2026-07")
        assert fresh["tables"][0]["rows"][-1]["row_key"] == old_rk
        folds, reports = rwr.derive_folds(
            data, _fixture_doc(with_node=False), [_suspect(fp, old_rk)],
            cls=data["classification"],
        )
        assert folds == []
        assert len(reports) == 1
        assert reports[0]["status"] == "unfolded"
        assert reports[0]["folded"] is False

    def test_unknown_table_fp_reports_row_not_found(self):
        data, _fp, old_rk = _fixture_stored()
        folds, reports = rwr.derive_folds(
            data, _fixture_doc(), [_suspect("zzz", old_rk)],
            cls=data["classification"],
        )
        assert folds == []
        assert reports[0]["status"] == "row_not_found"

    def test_stored_row_missing_reports_row_not_found(self):
        data, fp, old_rk = _fixture_stored()
        data["tables"][0]["rows"] = data["tables"][0]["rows"][:2]  # target gone
        folds, reports = rwr.derive_folds(
            data, _fixture_doc(), [_suspect(fp, old_rk)], cls=data["classification"],
        )
        assert folds == []
        assert reports[0]["status"] == "row_not_found"

    def test_tail_without_stamped_row_reports_already_folded(self):
        data, fp, old_rk = _fixture_stored()
        # Contrived defensive path: stored row keyed old_rk but its desc
        # already carries the tail (repaired by an unstamped path).
        tbl = data["tables"][0]
        tbl["rows"][-1] = copy.deepcopy(_fixture_fresh()["tables"][0]["rows"][-1])
        tbl["rows"][-1]["row_key"] = old_rk
        folds, reports = rwr.derive_folds(
            data, _fixture_doc(), [_suspect(fp, old_rk)], cls=data["classification"],
        )
        assert folds == []
        assert reports[0]["status"] == "already_folded"

    def test_twin_own_ref_sibling_routes_to_endorsed_row(self):
        # Live 61e90827/dmr hazard: a sibling row legitimately carries its
        # OWN `Ref No. :` tail on an IDENTICAL desc base as the suspect. The
        # harness's first-match _match_suspect scan pairs the suspect with
        # the wrong twin (would duplicate a ref and collide two row_keys);
        # the repair must route to the anomaly-endorsed fresh row.
        base = "EXAMPLE MART SINGAPORE"
        # both rows share date + amount + direction (like the live twins);
        # only the desc differs: the twin carries its own in-grid ref tail
        twin_rows = [
            ["10 Jul", "11 Jul", f"{base} Ref No. : {REF_SIB_1}", "7.77"],
            ["10 Jul", "11 Jul", base, "7.77"],
        ]
        doc = {
            "texts": [{"text": "UOB Card Statement Example"}, _loose_ref(REF_NODE)],
            "tables": [{
                "prov": [{"page_no": 1, "bbox": dict(CC_BBOX)}],
                "data": {"grid": _grid([CC_HEADER], twin_rows)},
            }],
        }
        fresh = rx.extract_tables_detailed(doc, period="2026-07")["tables"][0]
        stored_rows = copy.deepcopy(fresh["rows"])
        old_rk = rx.base36_id(rx.row_canonical(
            stored_rows[1]["date"], base,
            stored_rows[1]["amount"], stored_rows[1]["direction"],
            stored_rows[1]["currency"],
        ))
        stored_rows[1]["desc"] = base
        stored_rows[1]["raw_cells"][2] = base
        stored_rows[1]["row_key"] = old_rk
        data = {
            "label": "EXAMPLE_CARD_STATEMENT_202607B.pdf",
            "doc_class": "statement",
            "source": {},
            "classification": {
                "method": "rules-v2", "institution": "UOB", "period": "2026-07",
            },
            "tables": [{
                "table_fp": fresh["table_fp"], "ord": 0, "page": 1,
                "rows": stored_rows,
            }],
        }

        twin_rk = fresh["rows"][0]["row_key"]
        endorsed_rk = fresh["rows"][1]["row_key"]
        # sanity: the loose first-match scan really does hit the wrong twin
        srow = next(
            r for r in data["tables"][0]["rows"] if r["row_key"] == old_rk
        )
        folded, wrong_rk = vw._match_suspect(srow, fresh)
        assert folded is True and wrong_rk == twin_rk

        folds, reports = rwr.derive_folds(
            data, doc, [_suspect(fresh["table_fp"], old_rk)],
            cls=data["classification"],
        )
        assert len(folds) == 1
        assert folds[0]["new_row_key"] == endorsed_rk  # NOT the twin
        assert folds[0]["old_row_key"] == old_rk
        assert folds[0]["digits"] == REF_NODE
        assert reports[0]["status"] == "derived"


# ============================================================================
# 3. The fold op — desc + raw_cells + row_key consistency
# ============================================================================

class TestOpFoldRefno:
    def test_updates_desc_raw_cells_and_row_key(self):
        data, fp, old_rk = _fixture_stored()
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        before = copy.deepcopy(data)
        res = rwr.op_fold_refno(data, fp, old_rk, new_rk, REF_NODE)
        assert res == {"applied": True, "raw_cells_matched": True}
        row = data["tables"][0]["rows"][-1]
        assert row["desc"] == f"{MERCHANT_TARGET} Ref No. : {REF_NODE}"
        assert row["raw_cells"][2] == row["desc"]  # desc cell mirrors desc
        assert row["raw_cells"][:2] == ["18 Jul", "19 Jul"]
        assert row["raw_cells"][3] == f"{AMOUNT_TARGET:.2f}"
        assert row["row_key"] == new_rk
        # never touches anything but desc/raw_cells/row_key
        for field in ("date", "amount", "direction", "balance", "currency", "ord"):
            assert row[field] == before["tables"][0]["rows"][-1][field]
        # siblings untouched
        assert data["tables"][0]["rows"][0]["row_key"] == before["tables"][0]["rows"][0]["row_key"]
        assert data["tables"][0]["rows"][1]["desc"].endswith(f"Ref No. : {REF_SIB_2}")

    def test_second_call_is_noop(self):
        data, fp, old_rk = _fixture_stored()
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        assert rwr.op_fold_refno(data, fp, old_rk, new_rk, REF_NODE)["applied"] is True
        after = copy.deepcopy(data)
        assert rwr.op_fold_refno(data, fp, old_rk, new_rk, REF_NODE) == {
            "applied": False, "raw_cells_matched": None,
        }
        assert data == after

    def test_missing_table_raises(self):
        data, _fp, old_rk = _fixture_stored()
        with pytest.raises(LookupError):
            rwr.op_fold_refno(data, "zzz", old_rk, "n00", REF_NODE)


# ============================================================================
# 4. The audit stamp — shape, privacy, prior preservation
# ============================================================================

class TestStamp:
    def _folded(self):
        data, fp, old_rk = _fixture_stored()
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        fold = {
            "table_fp": fp, "old_row_key": old_rk, "new_row_key": new_rk,
            "digits": REF_NODE, "needles": [REF_NODE, "EXAMPLE SUPERMARKET"],
            "anomaly_kind": "wrapped_refno_folded",
            "ref_digits_len": len(REF_NODE),
        }
        return data, fp, old_rk, new_rk, fold

    def test_stamp_shape_and_privacy(self):
        data, fp, old_rk, new_rk, fold = self._folded()
        res = rwr.op_fold_refno(data, fp, old_rk, new_rk, REF_NODE)
        rwr.stamp_tables_review(data, [rwr.repair_entry(fold, res["raw_cells_matched"])])
        stamp = data["classification"]["tables_review"]
        assert stamp["method"] == "agent-pdf-reference-fold"
        assert stamp["by"] == "zcode"
        assert stamp["tool"] == rwr.TOOL_VERSION
        assert stamp["at"]  # ISO timestamp present
        assert data["classification"]["review"]["method"] == "human"  # preserved
        (entry,) = stamp["repairs"]
        assert entry["op"] == "fold_refno"
        assert entry["anomaly_kind"] == "wrapped_refno_folded"
        assert entry["table_fp"] == fp
        assert entry["old_row_key"] == old_rk
        assert entry["new_row_key"] == new_rk
        assert entry["ref_digits_len"] == len(REF_NODE)
        assert entry["raw_cells_matched"] is True
        assert "summary" in entry
        # privacy: NO ref digits, merchant text, or amounts in the stamp
        blob = json.dumps(stamp)
        assert REF_NODE not in blob
        assert REF_SIB_1 not in blob
        assert MERCHANT_TARGET not in blob
        assert "3.10" not in blob

    def test_prior_stamp_preserved_for_different_method(self):
        data, fp, old_rk, new_rk, fold = self._folded()
        prior = {
            "method": "agent-pdf-reference",
            "at": "2026-12-08T23:25:47+00:00",
            "by": "zcode",
            "repairs": ["add_row xyz (prior repair summary)"],
        }
        data["classification"]["tables_review"] = prior
        rwr.stamp_tables_review(data, [rwr.repair_entry(fold, True)])
        stamp = data["classification"]["tables_review"]
        assert stamp["method"] == "agent-pdf-reference-fold"
        assert stamp["prior"] == [prior]  # never destroyed

    def test_same_method_union_merges(self):
        data, fp, old_rk, new_rk, fold = self._folded()
        existing = {
            "method": "agent-pdf-reference-fold",
            "at": "2026-12-10T00:00:00+00:00",
            "by": "zcode",
            "tool": rwr.TOOL_VERSION,
            "repairs": [rwr.repair_entry(fold, True)],  # same row
        }
        other = rwr.repair_entry(
            {**fold, "table_fp": "t9", "old_row_key": "q7", "new_row_key": "p2"}, True,
        )
        data["classification"]["tables_review"] = existing
        rwr.stamp_tables_review(data, [existing["repairs"][0], other])
        stamp = data["classification"]["tables_review"]
        assert len(stamp["repairs"]) == 2  # deduped by (table_fp, old_row_key)
        assert stamp["repairs"][1] == other
        assert stamp["at"] != existing["at"]  # refreshed


# ============================================================================
# 5. process_artifact — verify gating, apply, idempotency
# ============================================================================

def _process(pdf_text: str | None, *, apply_mode: bool):
    data, fp, old_rk = _fixture_stored()
    pdf = None
    if pdf_text is not None:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as fh:
            pdf = _build_stub_pdf(Path(fh.name), pdf_text)
    rec = rwr.process_artifact(
        ART_UUID, data, [_suspect(fp, old_rk)], _fixture_doc(),
        cls=data["classification"], pdf_path=pdf, apply_mode=apply_mode,
    )
    return rec, data, fp, old_rk


class TestProcessArtifact:
    def test_apply_updates_content_and_stamps(self):
        rec, data, fp, old_rk = _process(
            f"EXAMPLE SUPERMARKET SINGAPORE Ref No. : {REF_NODE}",
            apply_mode=True,
        )
        assert rec["status"] == "applied"
        assert rec["folds_applied"] == 1
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        row = data["tables"][0]["rows"][-1]
        assert row["desc"] == f"{MERCHANT_TARGET} Ref No. : {REF_NODE}"
        assert row["raw_cells"][2] == row["desc"]
        assert row["row_key"] == new_rk
        stamp = data["classification"]["tables_review"]
        assert stamp["repairs"][0]["old_row_key"] == old_rk
        assert stamp["repairs"][0]["new_row_key"] == new_rk

    def test_dry_reports_would_apply_with_same_mutation_in_memory(self):
        rec, data, _fp, _old_rk = _process(
            f"EXAMPLE SUPERMARKET SINGAPORE Ref No. : {REF_NODE}",
            apply_mode=False,
        )
        assert rec["status"] == "would_apply"
        assert rec["folds_applied"] == 1
        assert "tables_review" in data["classification"]  # in-memory only

    def test_verify_failure_means_no_write(self):
        # PDF lacks the digit run -> verify_failed, data untouched
        rec, data, fp, old_rk = _process("UNRELATED TEXT ONLY", apply_mode=True)
        assert rec["status"] == "verify_failed"
        assert rec["missing_needles"] == [REF_NODE, "EXAMPLE SUPERMARKET"]
        row = data["tables"][0]["rows"][-1]
        assert row["desc"] == MERCHANT_TARGET  # never mutated
        assert row["row_key"] == old_rk
        assert "tables_review" not in data["classification"]

    def test_missing_pdf_means_no_write(self):
        rec, data, _fp, _old_rk = _process(None, apply_mode=True)
        assert rec["status"] == "verify_failed"
        assert rec["missing_needles"] == ["<source PDF not found under attachment store>"]
        assert data["tables"][0]["rows"][-1]["desc"] == MERCHANT_TARGET

    def test_second_run_skips_already_stamped(self):
        pdf_text = f"EXAMPLE SUPERMARKET SINGAPORE Ref No. : {REF_NODE}"
        rec1, data, fp, old_rk = _process(pdf_text, apply_mode=True)
        assert rec1["status"] == "applied"
        stamp_at = data["classification"]["tables_review"]["at"]
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        rec2 = rwr.process_artifact(
            ART_UUID, data, [_suspect(fp, old_rk)], _fixture_doc(),
            cls=data["classification"],
            pdf_path=None,  # never reached: stamped rows skip verification
            apply_mode=True,
        )
        assert rec2["status"] == "skipped_already_stamped"
        assert rec2["folds_applied"] == 0
        assert data["classification"]["tables_review"]["at"] == stamp_at
        assert data["tables"][0]["rows"][-1]["row_key"] == new_rk

    def test_missing_doc_reports_docling_missing(self):
        data, fp, old_rk = _fixture_stored()
        rec = rwr.process_artifact(
            ART_UUID, data, [_suspect(fp, old_rk)], None,
            cls=data["classification"], pdf_path=None, apply_mode=True,
        )
        assert rec["status"] == "docling_missing"

    def test_missing_data_reports_not_found(self):
        rec = rwr.process_artifact(
            ART_UUID, None, [], None, cls={}, pdf_path=None, apply_mode=True,
        )
        assert rec["status"] == "not_found"


# ============================================================================
# 6. CLI --dry / --wet against hand-built tmp core.db / soil.db
# ============================================================================

DOC_PATH_REL = "pdfs/example.json"
PDF_PATH_REL = "pdfs/example.pdf"
SOURCE_SHA = "ab" * 32  # synthetic sha256-shaped hex


def _make_att_store(data_dir: Path) -> Path:
    att = data_dir / "attachments"
    (att / "pdfs").mkdir(parents=True, exist_ok=True)
    (att / DOC_PATH_REL).write_text(
        json.dumps(_fixture_doc()), encoding="utf-8"
    )
    _build_stub_pdf(
        att / PDF_PATH_REL,
        f"EXAMPLE SUPERMARKET SINGAPORE Ref No. : {REF_NODE}",
    )
    return att


def _make_soil_db(data_dir: Path) -> Path:
    soil_path = data_dir / "soil.db"
    conn = sqlite3.connect(str(soil_path))
    conn.execute(
        """CREATE TABLE item (
               uuid TEXT PRIMARY KEY, _type TEXT, data TEXT, metadata TEXT,
               superseded_by TEXT, realized_at TEXT, canonical_at TEXT)"""
    )
    conn.execute(
        "INSERT INTO item VALUES ('doc-1', 'Document', ?, '{}', NULL, '2026-01-01', '2026-01-01')",
        (json.dumps({"format": "docling_document", "content_path": DOC_PATH_REL}),),
    )
    conn.execute(
        "INSERT INTO item VALUES ('file-1', 'File', ?, '{}', NULL, '2026-01-01', '2026-01-01')",
        (json.dumps({
            "sha256": SOURCE_SHA, "content_path": PDF_PATH_REL,
            "filename": "EXAMPLE_CARD_STATEMENT_202607.pdf",
        }),),
    )
    conn.commit()
    conn.close()
    return soil_path


def _stored_with_source() -> tuple[dict, str, str]:
    data, fp, old_rk = _fixture_stored()
    data["source"] = {
        "document_uuid": "doc-1",
        "file_uuid": "file-1",
        "sha256": SOURCE_SHA,
    }
    return data, fp, old_rk


def _make_core_db(data_dir: Path, artifact_data: dict) -> None:
    conn = sqlite3.connect(str(data_dir / "core.db"))
    conn.execute(
        """CREATE TABLE entity (
               uuid TEXT PRIMARY KEY, type TEXT, data TEXT,
               superseded_by TEXT)"""
    )
    conn.execute(
        "INSERT INTO entity VALUES (?, 'Artifact', ?, NULL)",
        (ART_UUID, json.dumps(artifact_data)),
    )
    conn.commit()
    conn.close()


def _samples_file(tmp_path: Path, fp: str, old_rk: str) -> Path:
    samples = {
        "tiers": {
            "tierA_desc_suspect_row_in_artifact_with_loose_node": [{
                "artifact_uuid": ART_UUID,
                "table_fp": fp,
                "row_key": old_rk,
                "desc": f"{MERCHANT_TARGET} Ref No. : {REF_NODE}",
                "amount": AMOUNT_TARGET,
            }],
        },
    }
    p = tmp_path / "samples.json"
    p.write_text(json.dumps(samples), encoding="utf-8")
    return p


SUSPECT_PRIVACY_TOKENS = (
    REF_NODE, REF_SIB_1, REF_SIB_2, MERCHANT_TARGET,
    "EXAMPLE MART", "EXAMPLE CAFE", "3.10", "12.34", "5.67",
)


class TestCliDry:
    def test_dry_prints_keys_only_and_never_writes(self, tmp_path, capsys):
        data, fp, old_rk = _stored_with_source()
        _make_core_db(tmp_path, data)
        _make_soil_db(tmp_path)
        _make_att_store(tmp_path)
        samples = _samples_file(tmp_path, fp, old_rk)

        rc = rwr.main([
            "--data-dir", str(tmp_path), "--samples", str(samples),
        ])
        assert rc == 0
        out = capsys.readouterr().out
        assert f"uuid={ART_UUID}" in out
        assert f"old_row_key={old_rk}" in out
        assert f"new_row_key=" in out and "folded=true" in out
        assert "status=derived" in out
        # privacy: no suspect content in the output
        for token in SUSPECT_PRIVACY_TOKENS:
            assert token not in out
        # dry never wrote: the stored artifact carries no stamp
        conn = sqlite3.connect(str(tmp_path / "core.db"))
        stored = json.loads(
            conn.execute("SELECT data FROM entity WHERE uuid = ?", (ART_UUID,)).fetchone()[0]
        )
        conn.close()
        assert "tables_review" not in stored["classification"]
        assert stored["tables"][0]["rows"][-1]["desc"] == MERCHANT_TARGET

    def test_dry_explicit_flag_is_accepted(self, tmp_path):
        data, fp, old_rk = _stored_with_source()
        _make_core_db(tmp_path, data)
        _make_soil_db(tmp_path)
        _make_att_store(tmp_path)
        samples = _samples_file(tmp_path, fp, old_rk)
        assert rwr.main([
            "--dry", "--data-dir", str(tmp_path), "--samples", str(samples),
        ]) == 0

    def test_missing_db_exits_2(self, tmp_path):
        assert rwr.main(["--data-dir", str(tmp_path)]) == 2

    def test_missing_plan_file_exits_2(self, tmp_path, capsys):
        data, fp, old_rk = _stored_with_source()
        _make_core_db(tmp_path, data)
        _make_soil_db(tmp_path)
        rc = rwr.main([
            "--data-dir", str(tmp_path),
            "--plan", str(tmp_path / "nope.json"),
        ])
        assert rc == 2

    def test_dry_wet_conflict_is_rejected(self):
        with pytest.raises(SystemExit) as ei:
            rwr.main(["--dry", "--wet"])
        assert ei.value.code == 2


class TestCliWet:
    @pytest.fixture
    def wet_env(self, tmp_path, monkeypatch):
        monkeypatch.setenv("MEMOGARDEN_DATA_DIR", str(tmp_path))
        monkeypatch.setenv("MEMOGARDEN_ATTACHMENT_STORE", str(tmp_path / "attachments"))
        from system.core import init_db  # noqa: E402  (system lane, tmp DB only)
        init_db()  # fresh core.db with the real schema
        _make_soil_db(tmp_path)
        _make_att_store(tmp_path)
        return tmp_path

    def _run_wet(self, data_dir: Path, plan_path: Path) -> int:
        return rwr.main([
            "--wet", "--data-dir", str(data_dir), "--plan", str(plan_path),
        ])

    def _fetch(self, uuid: str) -> dict:
        from system.core import get_core  # noqa: E402
        with get_core() as core:
            raw = core.entity.get_by_id(uuid)["data"]
            return raw if isinstance(raw, dict) else json.loads(raw)

    def test_wet_updates_db_consistently_then_skips(self, wet_env, capsys):
        from system.core import get_core  # noqa: E402
        data, fp, old_rk = _stored_with_source()
        with get_core() as core:
            uuid = core.entity.create("Artifact", data=json.dumps(data))
        plan_path = wet_env / "plan.json"
        plan_path.write_text(json.dumps([
            {"artifact_uuid": uuid, "table_fp": fp, "row_key": old_rk},
        ]), encoding="utf-8")

        assert self._run_wet(wet_env, plan_path) == 0
        out = capsys.readouterr().out
        assert f"uuid={uuid}" in out
        assert "status=applied" in out
        assert "folded=true" in out
        for token in SUSPECT_PRIVACY_TOKENS:
            assert token not in out

        stored = self._fetch(uuid)
        new_rk = _fixture_fresh()["tables"][0]["rows"][-1]["row_key"]
        row = stored["tables"][0]["rows"][-1]
        assert row["desc"] == f"{MERCHANT_TARGET} Ref No. : {REF_NODE}"
        assert row["raw_cells"][2] == row["desc"]
        assert row["row_key"] == new_rk
        stamp = stored["classification"]["tables_review"]
        assert stamp["method"] == "agent-pdf-reference-fold"
        assert stamp["repairs"][0]["old_row_key"] == old_rk
        assert stamp["repairs"][0]["new_row_key"] == new_rk
        blob = json.dumps(stamp)
        assert REF_NODE not in blob  # privacy holds in the persisted stamp too

        # idempotent second wet run: skipped, DB unchanged
        stamp_at = stamp["at"]
        assert self._run_wet(wet_env, plan_path) == 0
        out2 = capsys.readouterr().out
        assert "status=skipped_already_stamped" in out2
        stored2 = self._fetch(uuid)
        assert stored2 == stored
        assert stored2["classification"]["tables_review"]["at"] == stamp_at

    def test_wet_preserves_prior_stamp_family(self, wet_env, capsys):
        from system.core import get_core  # noqa: E402
        data, fp, old_rk = _stored_with_source()
        data["classification"]["tables_review"] = {
            "method": "agent-pdf-reference",
            "at": "2026-12-08T00:00:00+00:00",
            "by": "zcode",
            "repairs": ["add_row xyz (prior repair summary)"],
        }
        with get_core() as core:
            uuid = core.entity.create("Artifact", data=json.dumps(data))
        plan_path = wet_env / "plan.json"
        plan_path.write_text(json.dumps([
            {"artifact_uuid": uuid, "table_fp": fp, "row_key": old_rk},
        ]), encoding="utf-8")
        assert self._run_wet(wet_env, plan_path) == 0
        capsys.readouterr()
        stored = self._fetch(uuid)
        stamp = stored["classification"]["tables_review"]
        assert stamp["method"] == "agent-pdf-reference-fold"
        assert stamp["prior"] == [{
            "method": "agent-pdf-reference",
            "at": "2026-12-08T00:00:00+00:00",
            "by": "zcode",
            "repairs": ["add_row xyz (prior repair summary)"],
        }]
