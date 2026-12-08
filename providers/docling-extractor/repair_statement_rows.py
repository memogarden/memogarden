"""One-shot, PDF-verified repair of two docling-fused statement artifacts.

Repairs exactly two live statement Core Artifacts whose embedded `tables[]`
were corrupted by docling fusing two PDF lines into one grid cell:

1. `087cadb5-ac83-46e7-83b3-dcb9c90048af` (`Debit Card Statement_201901.pdf`)
   — table `0pm` row `dgu` is bogus: docling fused the wrapped REF-NO
   continuation of the preceding PUTIEN row with the GRAND TOTAL value
   (`1,587.16`), yielding a phantom debit row. Repair: REMOVE the row. The
   debit-card checksum then closes (net 1,587.16 == stated GRAND TOTAL).
2. `1ba8010b-44fa-4807-bac7-6af14b788b6c`
   (`PERSONAL CREDIT CARD STATEMENT_20260729.pdf`) — docling fused the
   `PREVIOUS BALANCE` summary line with a real `TrainPal London` transaction
   into grid row 2 of the source table behind extracted table `p3i`
   (`...04707217 GBP 0.18` + `1,765.38 0.30 CR`). The extractor skipped the
   unparseable row, losing a real 0.30 CR credit. Repair: ADD the lost row at
   ord 0 (renumbering subsequent ords). Together with the fused prev-balance
   seeding fix in `row_extractor.audit_tables`, the credit-card checksum then
   closes (1,765.38 + net == 829.34 == stated SUB TOTAL).

Every op is guarded by `verify_pdf_contains` needles: the source PDF (resolved
read-only via Soil `File` fact `content_path` under the attachments store) is
run through `pdftotext -layout` and EVERY needle must appear (case-insensitive,
whitespace-collapsed) before any write happens. Unverified artifacts are never
touched (counted as `verify_failed`).

Structure mirrors `backfill_tables.py`: read-only `--dry` (default) opens
`core.db`/`soil.db` via SQLite URI `mode=ro` and never writes; `--apply` loads
live entities via `system.core.get_core()`, applies the ops, stamps
`classification.tables_review`, and commits per artifact. Idempotent: an
artifact already stamped with identical repairs is skipped.

Usage:
    python repair_statement_rows.py [--dry | --apply] [--data-dir PATH]
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import row_extractor  # noqa: E402
import backfill_tables as bt  # noqa: E402  (reuses path/URI/PDF helpers)

_PDFTOTEXT_TIMEOUT_S = 120


# ============================================================================
# Repair plan (hard-coded, PDF-verified ground truth)
# ============================================================================

# Exact desc as it would have been extracted had docling not fused the
# PREVIOUS BALANCE summary line into this grid row — verified against the
# docling grid (desc cell 'PREVIOUS BALANCE TrainPal London Ref No. :
# 74875306205002204707217 GBP 0.18') and the PDF (three desc lines: merchant,
# Ref No., GBP 0.18), matching the sibling row convention that keeps the FX
# suffix inside the desc (e.g. 'TrainPal London Ref No. : 74875306205002204758210
# GBP 11.45').
_TRAINPAL_DESC = "TrainPal London Ref No. : 74875306205002204707217 GBP 0.18"
_TRAINPAL_ROW = {
    "row_key": row_extractor.base36_id(
        row_extractor.row_canonical("2026-07-22", _TRAINPAL_DESC, 0.30, "credit", "SGD")
    ),
    "ord": 0,
    "date": "2026-07-22",
    "desc": _TRAINPAL_DESC,
    "amount": 0.30,
    "direction": "credit",
    "balance": None,
    "currency": "SGD",
    "raw_cells": ["27 JUL", "22 JUL", _TRAINPAL_DESC, "0.30 CR"],
}

REPAIRS: list[dict[str, Any]] = [
    {
        "artifact_uuid": "087cadb5-ac83-46e7-83b3-dcb9c90048af",
        "label": "Debit Card Statement_201901.pdf",
        "ops": [
            {
                "op": "remove_row",
                "table_fp": "0pm",
                "row_key": "dgu",
                "verify_pdf_contains": [
                    "REF NO :. VT190080125011440000089",
                    "GRAND TOTAL",
                ],
            },
        ],
    },
    {
        "artifact_uuid": "1ba8010b-44fa-4807-bac7-6af14b788b6c",
        "label": "PERSONAL CREDIT CARD STATEMENT_20260729.pdf",
        "ops": [
            {
                "op": "add_row",
                "table_fp": "p3i",
                "row": _TRAINPAL_ROW,
                "verify_pdf_contains": [
                    "PREVIOUS BALANCE",
                    "TrainPal London",
                    "74875306205002204707217",
                    "0.30 CR",
                ],
            },
        ],
    },
]


# ============================================================================
# Repair ops (pure functions over artifact data dicts)
# ============================================================================

def find_table(data: dict[str, Any], table_fp: str) -> dict[str, Any]:
    """Locate `data['tables']` entry by `table_fp`; raise LookupError if absent."""
    for tbl in data.get("tables") or []:
        if tbl.get("table_fp") == table_fp:
            return tbl
    raise LookupError(f"table_fp {table_fp!r} not found in artifact tables")


def op_remove_row(data: dict[str, Any], table_fp: str, row_key: str) -> bool:
    """Remove the row with `row_key` from table `table_fp` and renumber ords.

    Returns True when the row was removed, False when it is already absent
    (idempotent). Raises LookupError when the table itself is missing.
    """
    tbl = find_table(data, table_fp)
    kept = [r for r in tbl.get("rows") or [] if r.get("row_key") != row_key]
    if len(kept) == len(tbl.get("rows") or []):
        return False
    for i, r in enumerate(kept):
        r["ord"] = i
    tbl["rows"] = kept
    return True


def op_add_row(data: dict[str, Any], table_fp: str, row: dict[str, Any]) -> bool:
    """Insert `row` at ord 0 of table `table_fp`, renumbering subsequent ords.

    Returns True when inserted, False when a row with the same content-
    addressed `row_key` already exists in the table (idempotent). Raises
    LookupError when the table itself is missing.
    """
    tbl = find_table(data, table_fp)
    rows = list(tbl.get("rows") or [])
    if any(r.get("row_key") == row["row_key"] for r in rows):
        return False
    row = copy.deepcopy(row)  # never alias the module-level REPAIRS constant
    row["ord"] = 0
    for i, r in enumerate(rows):
        r["ord"] = i + 1
    tbl["rows"] = [row] + rows
    return True


def op_summary(op: dict[str, Any]) -> str:
    """Deterministic human-readable op summary (also used for idempotency)."""
    if op["op"] == "remove_row":
        return (
            f"remove_row {op['row_key']} from table {op['table_fp']} "
            "(docling-fused REF-NO continuation + GRAND TOTAL amount)"
        )
    if op["op"] == "add_row":
        r = op["row"]
        return (
            f"add_row {r['row_key']} ({r['date']} {r['direction']} "
            f"{r['amount']:.2f} {r['currency']}) at ord 0 of table "
            f"{op['table_fp']} (docling-fused PREVIOUS BALANCE + lost transaction)"
        )
    raise ValueError(f"unknown op kind: {op['op']!r}")


def _already_stamped(data: dict[str, Any], summaries: list[str]) -> bool:
    """True when `data` carries an agent-pdf-reference tables_review stamp
    with identical repairs (i.e. this exact repair was already applied)."""
    existing = (data.get("classification") or {}).get("tables_review") or {}
    return (
        existing.get("method") == "agent-pdf-reference"
        and existing.get("by") == "zcode"
        and existing.get("repairs") == summaries
    )


def repair_data(
    data: dict[str, Any],
    ops: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Apply repair ops to `data` and stamp `classification.tables_review`.

    PRESERVES every other key of `data` and `data['classification']`
    (including any existing `review`). Returns
    `{"summaries": [...], "rows_removed": n, "rows_added": n}`, or None when
    the artifact is already stamped with identical repairs (idempotent
    no-op, nothing mutated).
    """
    summaries = [op_summary(op) for op in ops]
    if _already_stamped(data, summaries):
        return None

    rows_removed = 0
    rows_added = 0
    for op in ops:
        if op["op"] == "remove_row":
            if op_remove_row(data, op["table_fp"], op["row_key"]):
                rows_removed += 1
        elif op["op"] == "add_row":
            if op_add_row(data, op["table_fp"], op["row"]):
                rows_added += 1
        else:
            raise ValueError(f"unknown op kind: {op['op']!r}")

    data["classification"]["tables_review"] = {
        "method": "agent-pdf-reference",
        "at": datetime.now(timezone.utc).isoformat(),
        "by": "zcode",
        "repairs": summaries,
    }
    return {
        "summaries": summaries,
        "rows_removed": rows_removed,
        "rows_added": rows_added,
    }


# ============================================================================
# PDF ground-truth verification (read-only)
# ============================================================================

def verify_pdf(pdf_path, needles: list[str]) -> list[str]:
    """Return the needles MISSING from `pdftotext -layout` output.

    Text is compared case-insensitively with all whitespace runs collapsed.
    A non-empty return means ground truth is unverified — never apply.
    """
    proc = subprocess.run(
        ["pdftotext", "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        timeout=_PDFTOTEXT_TIMEOUT_S,
        check=False,
    )
    if proc.returncode != 0:
        return [f"<pdftotext failed rc={proc.returncode}>"]
    text = re.sub(r"\s+", " ", proc.stdout).lower()
    return [
        n for n in needles
        if re.sub(r"\s+", " ", n).lower() not in text
    ]


def process_artifact(
    artifact_uuid: str,
    data: dict[str, Any] | None,
    ops: list[dict[str, Any]],
    pdf_path,
    *,
    apply_mode: bool,
) -> dict[str, Any]:
    """Verify needles against the source PDF, then apply ops to `data`.

    `data` is mutated ONLY when verification passes (the caller persists it in
    apply mode; in dry mode the in-memory copy is never written anywhere).
    Returns a per-artifact record for the summary print.
    """
    rec: dict[str, Any] = {
        "artifact_uuid": artifact_uuid,
        "label": (data or {}).get("label") or "",
        "verified": False,
        "status": "not_found",
        "rows_removed": 0,
        "rows_added": 0,
        "missing_needles": [],
    }
    if data is None:
        return rec

    summaries = [op_summary(op) for op in ops]
    if _already_stamped(data, summaries):
        rec["status"] = "skipped_already_stamped"
        rec["verified"] = True  # previously verified by an identical run
        return rec

    needles: list[str] = []
    for op in ops:
        needles.extend(op.get("verify_pdf_contains") or [])
    if pdf_path is None:
        rec["status"] = "verify_failed"
        rec["missing_needles"] = ["<source PDF not found under attachment store>"]
        return rec
    missing = verify_pdf(pdf_path, needles)
    if missing:
        rec["status"] = "verify_failed"
        rec["missing_needles"] = missing
        return rec

    # Verified against the source PDF — now (and only now) mutate `data`.
    result = repair_data(data, ops)
    if result is None:  # defensive; _already_stamped above
        rec["status"] = "skipped_already_stamped"
        rec["verified"] = True
        return rec
    rec["rows_removed"] = result["rows_removed"]
    rec["rows_added"] = result["rows_added"]
    rec["verified"] = True
    rec["status"] = "applied" if apply_mode else "would_apply"
    return rec


# ============================================================================
# CLI entrypoint
# ============================================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repair_statement_rows.py",
        description=(
            "One-shot PDF-verified repair of the two docling-fused statement "
            "artifacts (remove bogus debit-card total row; restore the lost "
            "TrainPal London credit row) with a classification.tables_review "
            "audit stamp."
        ),
    )
    parser.add_argument(
        "--dry",
        action="store_true",
        help=(
            "Read-only pass with zero DB writes (default when --apply is not "
            "given). Opens core.db and soil.db with SQLite mode=ro URI."
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Write the repaired entity data via system.core "
            "(core.entity.update_data), committing per artifact."
        ),
    )
    parser.add_argument(
        "--data-dir",
        metavar="PATH",
        help=(
            "Override MEMOGARDEN_DATA_DIR (defaults to $MEMOGARDEN_DATA_DIR "
            "or ~/.local/share/memogarden)."
        ),
    )
    return parser


def _fetch_entity_data_ro(core_conn, artifact_uuid: str) -> dict[str, Any] | None:
    row = core_conn.execute(
        """SELECT data FROM entity
           WHERE uuid = ? AND type = 'Artifact' AND superseded_by IS NULL""",
        (artifact_uuid,),
    ).fetchone()
    return bt._parse_json_obj(row["data"]) if row is not None else None


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.dry and args.apply:
        parser.error("cannot combine --dry and --apply")
    apply_mode = bool(args.apply)
    mode_label = "APPLY" if apply_mode else "DRY"

    data_dir = bt.resolve_data_dir(args.data_dir)
    att_root = bt.resolve_att_root(data_dir, data_dir_explicit=bool(args.data_dir))
    core_db = data_dir / "core.db"
    soil_db = data_dir / "soil.db"
    if args.data_dir and apply_mode:
        os.environ["MEMOGARDEN_DATA_DIR"] = str(data_dir)
        os.environ["MEMOGARDEN_ATTACHMENT_STORE"] = str(att_root)
    if not core_db.is_file():
        print(f"error: core.db not found at {core_db}", file=sys.stderr)
        return 2
    if not soil_db.is_file():
        print(f"error: soil.db not found at {soil_db}", file=sys.stderr)
        return 2

    soil_conn = bt.open_ro_sqlite(soil_db)
    records: list[dict[str, Any]] = []
    try:
        if apply_mode:
            from system.core import get_core  # write path only
            from system.exceptions import ResourceNotFound

            with get_core() as core:
                for spec in REPAIRS:
                    try:
                        entity = core.entity.get_by_id(spec["artifact_uuid"])
                    except ResourceNotFound:
                        entity = None
                    data = bt._parse_json_obj(entity.get("data")) if entity else None
                    pdf_path = (
                        bt.resolve_source_pdf(soil_conn, att_root, data)[0]
                        if data is not None else None
                    )
                    rec = process_artifact(
                        spec["artifact_uuid"],
                        data,
                        spec["ops"],
                        pdf_path,
                        apply_mode=True,
                    )
                    if rec["status"] == "applied":
                        core.entity.update_data(spec["artifact_uuid"], data)
                        if hasattr(core, "_get_conn"):
                            core._get_conn().commit()  # commit per artifact
                    records.append(rec)
        else:
            core_conn = bt.open_ro_sqlite(core_db)
            try:
                for spec in REPAIRS:
                    data = _fetch_entity_data_ro(core_conn, spec["artifact_uuid"])
                    pdf_path = (
                        bt.resolve_source_pdf(soil_conn, att_root, data)[0]
                        if data is not None else None
                    )
                    records.append(process_artifact(
                        spec["artifact_uuid"],
                        data,
                        spec["ops"],
                        pdf_path,
                        apply_mode=False,
                    ))
            finally:
                core_conn.close()
    finally:
        soil_conn.close()

    print(f"{mode_label}: {len(records)} artifact(s) in repair plan")
    applied = 0
    for rec in records:
        if rec["status"] in ("applied", "would_apply"):
            applied += 1
        missing = (
            "; missing needles: " + " | ".join(rec["missing_needles"])
            if rec["missing_needles"] else ""
        )
        print(
            f"  {rec['status']:<24} verified={rec['verified']} "
            f"rows_removed={rec['rows_removed']} rows_added={rec['rows_added']} "
            f"{rec['artifact_uuid']} ({rec['label']}){missing}"
        )
    print(
        f"summary: {mode_label.lower()} "
        f"{applied}/{len(records)} applied, "
        f"rows_removed={sum(r['rows_removed'] for r in records)}, "
        f"rows_added={sum(r['rows_added'] for r in records)}"
    )
    if apply_mode and applied:
        print(
            "note: entity_fts re-indexed updated artifacts via the AU trigger "
            "— expect a catch-up delay on the search plane."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
