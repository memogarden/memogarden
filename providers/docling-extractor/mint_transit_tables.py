"""One-shot, PDF-verified minting of day-grain `tables[]` onto 5 live
transit-statement Core Artifacts.

The 5 SimplyGo transit statements (Jul-Nov 2026, DBS DEBIT ****5317) were
ingested via the ~/Documents watch and minted as Artifacts, but docling
extracted almost no body text (image placeholders), so there is no
DoclingDocument table. The reconciliation corpus needs them as
doc_class='statement' with `tables[]` rows. doc_class was already set
(agent-decision classification block, 2026-12-10); this script mints the
rows BY HAND from the authoritative PDF text — day-grain (one row per
tap-day; amount = that day's total across its journey groups).

Structure mirrors `repair_statement_rows.py`: every artifact is needle-
verified against `pdftotext -layout` of its source PDF (resolved read-only
via Soil `File` fact `content_path` through backfill_tables helpers) BEFORE
any write — "Transit Statement", the period range line, the "Total: $ X.XX"
line, and EVERY journey line about to be minted. Any needle miss or a
month-total mismatch aborts that artifact (never written). `fp`/`key`
derivation REUSES row_extractor (`table_fingerprint` on a synthetic
Date|Journey|Charges header grid; `base36_id(row_canonical(...))` with a
per-table taken set) — the canon is never reimplemented here.

Read-only `--dry` (default) opens `core.db`/`soil.db` via SQLite URI
`mode=ro` and never writes; `--apply` loads live entities via
`system.core.get_core()`, sets `data.tables = [table]`, stamps
`classification.tables_review`, and commits per artifact. Idempotent: an
artifact already carrying a tables[] row matching the first planned row
is skipped.

Usage:
    python mint_transit_tables.py [--dry | --apply] [--data-dir PATH]
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import row_extractor  # noqa: E402
import backfill_tables as bt  # noqa: E402  (reuses path/URI/PDF helpers)
from repair_statement_rows import verify_pdf  # noqa: E402  (needle semantics single-sourced)


# ============================================================================
# Mint plan (hard-coded, PDF-verified ground truth)
# ============================================================================

_MINT_HEADER = ("Date", "Journey", "Charges")
_ROW_MEANING = "SimplyGo transit fare"
_TABLES_REVIEW_NOTE = (
    "day-grain mint from PDF text (docling yielded no table); "
    "needles verified; month total checked"
)

# rows: date | amount | desc | raw_cells (spec-pinned, one row per tap-day)
PLAN: list[dict[str, Any]] = [
    {
        "artifact_uuid": "3b63bcb5-0b8d-46e1-8a4f-e5e5402448a0",
        "label": "simplygo-transit-2026-07.pdf",
        "period": "2026-07",
        "total": 3.65,
        "rows": [
            {
                "date": "2026-07-30",
                "amount": 1.75,
                "desc": "Kovan - Little India NEL (train)",
                "raw_cells": [
                    "30 Jul 2026 (Thu)",
                    "08:11 PM - 08:27 PM Train Kovan - Little India NEL $1.75",
                ],
            },
            {
                "date": "2026-07-31",
                "amount": 1.90,
                "desc": "Bus 51 Bugis Stn Exit A - Blk 106",
                "raw_cells": [
                    "31 Jul 2026 (Fri)",
                    "12:39 AM - 01:14 AM Bus 51 Bugis Stn Exit A - Blk 106 $1.90",
                ],
            },
        ],
    },
    {
        "artifact_uuid": "13e31527-7bf1-4c64-b87b-380320b656b0",
        "label": "simplygo-transit-2026-08.pdf",
        "period": "2026-08",
        "total": 5.12,
        "rows": [
            {
                "date": "2026-08-16",
                "amount": 2.56,
                "desc": "MRT City Hall - Somerset x2 (2 journeys)",
                "raw_cells": [
                    "16 Aug 2026 (Sun)",
                    "05:47 PM - 05:54 PM Train City Hall - Somerset $1.28",
                    "06:09 PM - 06:16 PM Train Somerset - City Hall $1.28",
                ],
            },
            {
                "date": "2026-08-29",
                "amount": 2.56,
                "desc": "Bus 53M Opp Yuying Sec Sch - Kovan Hub"
                        " + Bus 115 Kovan Hub - Blk 239 (2 journeys)",
                "raw_cells": [
                    "29 Aug 2026 (Sat)",
                    "07:52 AM - 07:56 AM Bus 53M Opp Yuying Sec Sch - Kovan Hub $1.28",
                    "08:49 AM - 08:52 AM Bus 115 Kovan Hub - Blk 239 $1.28",
                ],
            },
        ],
    },
    {
        "artifact_uuid": "6ec266c8-88f4-47ff-974e-b5c52560319a",
        "label": "simplygo-transit-2026-09.pdf",
        "period": "2026-09",
        "total": 8.96,
        "rows": [
            {
                "date": "2026-09-07",
                "amount": 1.28,
                "desc": "Train Cove - Punggol + Bus 34 (transfer $0.00)",
                "raw_cells": [
                    "07 Sep 2026 (Mon)",
                    "04:00 PM - 04:35 PM Train Cove - Punggol $1.28",
                    "05:06 PM - 05:10 PM Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296 $0.00",
                ],
            },
            {
                "date": "2026-09-12",
                "amount": 1.28,
                "desc": "Bus 34 Opp Blk 199C - Punggol Stn + Bus 62 (transfer $0.00)",
                "raw_cells": [
                    "12 Sep 2026 (Sat)",
                    "07:32 PM - 07:39 PM Bus 34 Opp Blk 199C - Punggol Stn $1.28",
                    "07:45 PM - 07:48 PM Bus 62 Punggol Int B3 - Opp Blk 201A $0.00",
                ],
            },
            {
                "date": "2026-09-13",
                "amount": 1.28,
                "desc": "Bus 82 Punggol Int B3 - Opp Blk 201A",
                "raw_cells": [
                    "13 Sep 2026 (Sun)",
                    "03:03 PM - 03:05 PM Bus 82 Punggol Int B3 - Opp Blk 201A $1.28",
                ],
            },
            {
                "date": "2026-09-27",
                "amount": 2.56,
                "desc": "Train Cove - Punggol + Bus 34 x2 (2 journeys)",
                "raw_cells": [
                    "27 Sep 2026 (Sun)",
                    "07:14 PM - 07:21 PM Train Cove - Punggol $1.28",
                    "08:46 PM - 08:50 PM Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296 $1.28",
                ],
            },
            {
                "date": "2026-09-29",
                "amount": 1.28,
                "desc": "Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296",
                "raw_cells": [
                    "29 Sep 2026 (Tue)",
                    "08:33 PM - 08:37 PM Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296 $1.28",
                ],
            },
            {
                "date": "2026-09-30",
                "amount": 1.28,
                "desc": "Train Punggol + Bus 34 (transfer $0.00)",
                "raw_cells": [
                    "30 Sep 2026 (Wed)",
                    "08:02 PM - 08:05 PM Train Punggol - Punggol $1.28",
                    "08:33 PM - 08:38 PM Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296 $0.00",
                ],
            },
        ],
    },
    {
        "artifact_uuid": "0c80b1ff-d3e6-4388-a4e0-a2ac4f429017",
        "label": "simplygo-transit-2026-10.pdf",
        "period": "2026-10",
        "total": 11.57,
        "rows": [
            {
                "date": "2026-10-15",
                "amount": 2.30,
                "desc": "Train King Albert Park - Punggol",
                "raw_cells": [
                    "15 Oct 2026 (Thu)",
                    "10:07 PM - 10:57 PM Train King Albert Park - Punggol $2.30",
                ],
            },
            {
                "date": "2026-10-23",
                "amount": 2.56,
                "desc": "Train Punggol - Punggol Coast + Bus 117 (2 journeys)",
                "raw_cells": [
                    "23 Oct 2026 (Fri)",
                    "08:31 AM - 08:35 AM Train Punggol - Punggol Coast $1.28",
                    "04:53 PM - 04:57 PM Bus 117 Opp One Punggol - Opp Punggol Int $1.28",
                ],
            },
            {
                "date": "2026-10-25",
                "amount": 2.56,
                "desc": "Bus 34 Opp Blk 199C - Punggol Stn + Bus 384 (2 journeys)",
                "raw_cells": [
                    "25 Oct 2026 (Sun)",
                    "10:44 AM - 10:49 AM Bus 34 Opp Blk 199C - Punggol Stn $1.28",
                    "12:23 PM - 12:29 PM Bus 384 Opp Blk 264A - Punggol Int Alighting $1.28",
                ],
            },
            {
                "date": "2026-10-27",
                "amount": 2.87,
                "desc": "Train Marymount - Lorong Chuan x2 + Bus 74 (3 journeys)",
                "raw_cells": [
                    "27 Oct 2026 (Tue)",
                    "09:04 AM - 09:11 AM Train Marymount - Lorong Chuan $1.38",
                    "04:09 PM - 04:15 PM Train Lorong Chuan - Marymount $1.38",
                    "04:22 PM - 04:28 PM Bus 74 Marymount Stn - Marymount CC $0.11",
                ],
            },
            {
                "date": "2026-10-28",
                "amount": 1.28,
                "desc": "Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296",
                "raw_cells": [
                    "28 Oct 2026 (Wed)",
                    "08:11 PM - 08:17 PM Bus 34 Punggol Stn/Waterway Pt - Opp Blk 296 $1.28",
                ],
            },
        ],
    },
    {
        "artifact_uuid": "a259b70f-f9f5-4c0f-8c22-432e235e9717",
        "label": "simplygo-transit-2026-11.pdf",
        "period": "2026-11",
        "total": 8.84,
        "rows": [
            {
                "date": "2026-11-01",
                "amount": 2.56,
                "desc": "Train Punggol - Oasis + Train Oasis - Cove (2 journeys)",
                "raw_cells": [
                    "01 Nov 2026 (Sun)",
                    "08:27 PM - 08:40 PM Train Punggol - Oasis $1.28",
                    "09:01 PM - 09:10 PM Train Oasis - Cove $1.28",
                ],
            },
            {
                "date": "2026-11-08",
                "amount": 2.56,
                "desc": "Bus 34 x2 (2 journeys)",
                "raw_cells": [
                    "08 Nov 2026 (Sun)",
                    "10:45 AM - 10:50 AM Bus 34 Opp Blk 199C - Punggol Stn $1.28",
                    "12:12 PM - 12:18 PM Bus 34 Opp Blk 264A - Opp Blk 296 $1.28",
                ],
            },
            {
                "date": "2026-11-27",
                "amount": 3.72,
                "desc": "Train Punggol - Tai Seng x2 (2 journeys)",
                "raw_cells": [
                    "27 Nov 2026 (Fri)",
                    "06:50 PM - 07:17 PM Train Punggol - Tai Seng $1.86",
                    "10:00 PM - 10:28 PM Train Tai Seng - Punggol $1.86",
                ],
            },
        ],
    },
]

# Period range line per artifact (verified against each PDF, 2026-12-10).
_PERIOD_LINES = {
    "2026-07": "01 Jul 2026 - 31 Jul 2026",
    "2026-08": "01 Aug 2026 - 31 Aug 2026",
    "2026-09": "01 Sep 2026 - 30 Sep 2026",
    "2026-10": "01 Oct 2026 - 31 Oct 2026",
    "2026-11": "01 Nov 2026 - 30 Nov 2026",
}


# ============================================================================
# fp / key derivation (REUSES row_extractor — canon never reimplemented)
# ============================================================================

def mint_table_fp() -> str:
    """table_fp via row_extractor.table_fingerprint on a synthetic single
    header-row grid ["Date", "Journey", "Charges"], 3 cols — the exact
    construction the extractor uses for extracted tables."""
    grid = [[{"text": cell, "column_header": True} for cell in _MINT_HEADER]]
    return row_extractor.table_fingerprint(grid)


def mint_rows(rows_spec: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build day-grain rows with content-addressed row_keys exactly as
    row_extractor assigns them: base36_id(row_canonical(...)) with a
    per-table taken set (row_extractor.py:670-672)."""
    taken_row_keys: set[str] = set()
    rows_out: list[dict[str, Any]] = []
    for spec in rows_spec:
        canon = row_extractor.row_canonical(
            spec["date"], spec["desc"], spec["amount"], "debit", "SGD"
        )
        rkey = row_extractor.base36_id(canon, taken_row_keys)
        taken_row_keys.add(rkey)
        rows_out.append({
            "row_key": rkey,
            "ord": len(rows_out),
            "date": spec["date"],
            "desc": spec["desc"],
            "amount": spec["amount"],
            "direction": "debit",
            "balance": None,
            "currency": "SGD",
            "raw_cells": list(spec["raw_cells"]),
            "meaning": _ROW_MEANING,
        })
    return rows_out


def mint_table(rows_spec: list[dict[str, Any]], table_fp: str) -> dict[str, Any]:
    """Full minted table: {"table_fp", "ord": 0, "page": 1, "rows"}."""
    return {
        "table_fp": table_fp,
        "ord": 0,
        "page": 1,
        "rows": mint_rows(rows_spec),
    }


def plan_needles(spec: dict[str, Any]) -> list[str]:
    """Needles that must appear in the source PDF before any write:
    document kind, period range, total line, and EVERY journey line about to
    be minted. Journey needles use the PDF's "$ X.XX" spacing (verify_pdf
    collapses whitespace, so layout gaps don't matter). Day-heading cells
    ("30 Jul 2026 (Thu)") are NOT needled: the PDF wraps the weekday onto a
    line AFTER the journey heading, so the composed string is not contiguous
    in the pdftotext token stream."""
    needles = ["Transit Statement", _PERIOD_LINES[spec["period"]],
               f"Total: $ {spec['total']:.2f}"]
    for row in spec["rows"]:
        needles.extend(
            cell.replace("$", "$ ") for cell in row["raw_cells"] if "$" in cell
        )
    return needles


def sum_ok(spec: dict[str, Any]) -> bool:
    """Month-total self-check: sum of planned row amounts == statement total."""
    return abs(sum(r["amount"] for r in spec["rows"]) - spec["total"]) < 1e-9


def _already_minted(data: dict[str, Any], first_row: dict[str, Any]) -> bool:
    """True when the artifact already carries a tables[] row matching the
    first planned row (same content-addressed row_key or same date)."""
    for tbl in data.get("tables") or []:
        for r in tbl.get("rows") or []:
            if (
                r.get("row_key") == first_row.get("row_key")
                or r.get("date") == first_row.get("date")
            ):
                return True
    return False


# ============================================================================
# Per-artifact processing (mirrors repair_statement_rows.process_artifact)
# ============================================================================

def process_artifact(
    spec: dict[str, Any],
    data: dict[str, Any] | None,
    pdf_path,
    table_fp: str,
    *,
    apply_mode: bool,
) -> dict[str, Any]:
    """Needle-verify + sum-check against the source PDF, then set
    `data['tables'] = [table]` and stamp `classification.tables_review`.
    `data` is mutated ONLY when every gate passes (the caller persists it in
    apply mode; in dry mode the in-memory copy is never written anywhere)."""
    rec: dict[str, Any] = {
        "artifact_uuid": spec["artifact_uuid"],
        "label": spec["label"],
        "period": spec["period"],
        "status": "not_found",
        "verified": False,
        "n_rows": 0,
        "table_fp": table_fp,
        "row_keys": [],
        "missing_needles": [],
        "sum_expected": spec["total"],
        "sum_actual": None,
    }
    if data is None:
        return rec

    table = mint_table(spec["rows"], table_fp)
    first_row = table["rows"][0]
    rec["n_rows"] = len(table["rows"])
    rec["row_keys"] = [r["row_key"] for r in table["rows"]]

    if _already_minted(data, first_row):
        rec["status"] = "skipped_already_minted"
        rec["verified"] = True  # previously verified by an identical run
        return rec

    if pdf_path is None:
        rec["status"] = "verify_failed"
        rec["missing_needles"] = ["<source PDF not found under attachment store>"]
        return rec
    missing = verify_pdf(pdf_path, plan_needles(spec))
    if missing:
        rec["status"] = "verify_failed"
        rec["missing_needles"] = missing
        return rec

    rec["sum_actual"] = sum(r["amount"] for r in table["rows"])
    if not sum_ok(spec):
        rec["status"] = "sum_failed"
        return rec

    # Verified against the source PDF and totals — now (and only now) mutate.
    data["tables"] = [table]
    data.setdefault("classification", {})
    data["classification"]["tables_review"] = {
        "at": datetime.now(timezone.utc).isoformat(),
        "by": "agent js-xiaomi-zcode",
        "note": _TABLES_REVIEW_NOTE,
    }
    rec["verified"] = True
    rec["status"] = "applied" if apply_mode else "would_apply"
    return rec


# ============================================================================
# CLI entrypoint (mirrors repair_statement_rows.main)
# ============================================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mint_transit_tables.py",
        description=(
            "One-shot PDF-verified minting of day-grain tables[] onto the 5 "
            "live SimplyGo transit-statement artifacts (Jul-Nov 2026), with a "
            "classification.tables_review audit stamp."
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
            "Write the minted tables via system.core "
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


def _print_record(rec: dict[str, Any]) -> None:
    missing = (
        "; missing needles: " + " | ".join(rec["missing_needles"])
        if rec["missing_needles"] else ""
    )
    print(
        f"  {rec['status']:<24} verified={rec['verified']} "
        f"rows={rec['n_rows']} table_fp={rec['table_fp']} "
        f"{rec['artifact_uuid']} ({rec['label']}, {rec['period']}){missing}"
    )
    if rec["status"] in ("would_apply", "applied", "skipped_already_minted"):
        print(
            f"    sum check: {rec['sum_actual']:.2f} == {rec['sum_expected']:.2f}"
            if rec["sum_actual"] is not None
            else "    sum check: n/a (skipped)"
        )
        for i, rk in enumerate(rec["row_keys"]):
            print(f"    row[{i}] row_key={rk}")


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
    if apply_mode:
        # Align the write path with the read path: system.core's get_db_path
        # resolves MEMOGARDEN_{LAYER}_DB -> MEMOGARDEN_DATA_DIR/{layer}.db ->
        # ./{layer}.db (RFC-004 INV-PKG-001). Without this pin an unset
        # MEMOGARDEN_DATA_DIR makes get_core() create and use an EMPTY
        # ./core.db in the cwd instead of the live data dir (observed
        # 2026-12-10: stray 4KB core.db dropped in the script's cwd).
        os.environ["MEMOGARDEN_DATA_DIR"] = str(data_dir)
        os.environ["MEMOGARDEN_ATTACHMENT_STORE"] = str(att_root)
    if not core_db.is_file():
        print(f"error: core.db not found at {core_db}", file=sys.stderr)
        return 2
    if not soil_db.is_file():
        print(f"error: soil.db not found at {soil_db}", file=sys.stderr)
        return 2

    table_fp = mint_table_fp()
    soil_conn = bt.open_ro_sqlite(soil_db)
    records: list[dict[str, Any]] = []
    try:
        if apply_mode:
            from system.core import get_core  # write path only
            from system.exceptions import ResourceNotFound

            with get_core() as core:
                for spec in PLAN:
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
                        spec, data, pdf_path, table_fp, apply_mode=True
                    )
                    if rec["status"] == "applied":
                        core.entity.update_data(spec["artifact_uuid"], data)
                        if hasattr(core, "_get_conn"):
                            core._get_conn().commit()  # commit per artifact
                    records.append(rec)
        else:
            core_conn = bt.open_ro_sqlite(core_db)
            try:
                for spec in PLAN:
                    data = _fetch_entity_data_ro(core_conn, spec["artifact_uuid"])
                    pdf_path = (
                        bt.resolve_source_pdf(soil_conn, att_root, data)[0]
                        if data is not None else None
                    )
                    records.append(process_artifact(
                        spec, data, pdf_path, table_fp, apply_mode=False
                    ))
            finally:
                core_conn.close()
    finally:
        soil_conn.close()

    print(f"{mode_label}: {len(records)} artifact(s) in mint plan "
          f"(table_fp {table_fp} from header {' | '.join(_MINT_HEADER)}, cols=3)")
    settled = 0
    for rec in records:
        if rec["status"] in ("applied", "would_apply", "skipped_already_minted"):
            settled += 1
        _print_record(rec)
    print(
        f"summary: {mode_label.lower()} "
        f"{settled}/{len(records)} settled "
        f"(applied/would_apply/skipped), "
        f"rows_minted={sum(r['n_rows'] for r in records if r['status'] in ('applied', 'would_apply'))}, "
        f"verify_failed={sum(r['status'] == 'verify_failed' for r in records)}, "
        f"sum_failed={sum(r['status'] == 'sum_failed' for r in records)}"
    )
    blocked = any(
        r["status"] in ("verify_failed", "sum_failed", "not_found")
        for r in records
    )
    if apply_mode and settled:
        print(
            "note: entity_fts re-indexed updated artifacts via the AU trigger "
            "— expect a catch-up delay on the search plane."
        )
    return 1 if (apply_mode and blocked) else 0


if __name__ == "__main__":
    raise SystemExit(main())
