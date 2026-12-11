"""One-shot, PDF-verified repair of the Tier-A wrapped Ref-No drop rows
(issue #30, repair half).

Repairs the 53 Tier-A suspects (51 artifacts): statement transaction rows
whose `Ref No. : <~23-digit>` continuation was emitted by docling as a loose
`texts[]` node below the table bbox and therefore silently dropped from the
row's `desc`/`raw_cells` by the tables-only extractor that produced the
stored `tables[]`. The landed detector (`row_extractor.extract_tables_detailed`,
extractor half of this branch) now folds those nodes at extraction time; this
tool ports the same fold into the STORED artifact content:

  1. DISCOVER the suspect rows from the recon scan's Tier-A record
     (`samples.json` `tiers.tierA...`, join key artifact_uuid + table_fp +
     row_key) or an explicit `--plan` JSON list. Only the three join keys are
     kept — desc/label/amount fields are dropped at load and never printed,
     stamped, or committed (this repo is PUBLIC).
  2. RE-DERIVE each fold at repair time by running the landed detector over
     the artifact's live DoclingDocument JSON (read-only resolution) and
     matching the stored suspect row against the freshly folded table with
     the harness's `_match_suspect` semantics (date + amount + direction +
     desc-base identical, ref tail added). The 53 results are NEVER
     hardcoded — a run that finds no fold writes nothing.
  3. VERIFY against the source PDF (resolved read-only via Soil `File` fact
     `content_path` under the attachment store, run through
     `pdftotext -layout`): every op requires BOTH needles — the folded digit
     run and the merchant prefix (first two desc tokens). The digit run is
     used instead of the full `Ref No. : <digits>` tail because pdftotext
     spacing/punctuation of the label varies across corpus families, while
     the digit run itself is invariant. Unverified artifacts are never
     touched (counted `verify_failed`).
  4. APPLY the fold to the stored row: append ` f"Ref No. : {digits}"` to the
     row's `desc`, to the strip-equal `raw_cells` desc cell (mirroring
     `row_extractor._apply_wrapped_refno_folds`), and re-key the row to the
     freshly extracted content-addressed `row_key`. date/amount/balance/
     currency/direction are NEVER touched. No ConversationLog or anything
     outside the artifact content update pattern is rewritten.
  5. STAMP `classification.tables_review` with
     `{"method": "agent-pdf-reference-fold", "at", "by": "zcode",
       "tool", "repairs": [{op, anomaly_kind, table_fp, old_row_key,
                            new_row_key, ref_digits_len, raw_cells_matched,
                            summary}, ...]}`.
     Row keys are content-addressed and CHANGE with the desc repair, so the
     old→new mapping is what keeps `stmt_row:` pointers in Q&A
     ConversationLogs traceable. An existing `tables_review` stamp of a
     DIFFERENT repair family (e.g. `agent-pdf-reference` from
     repair_statement_rows.py — artifact 1ba8010b carries one) is preserved
     verbatim under `prior`; same-family stamps are union-merged by
     (table_fp, old_row_key). NO ref digits, desc text, merchant names, or
     amounts are ever written into the stamp — `ref_digits_len` carries the
     length only.

Read-only `--dry` is the DEFAULT (and may be passed explicitly); `--wet`
loads live entities via `system.core.get_core()`, applies the verified ops,
stamps, and commits PER ARTIFACT (the WAL writer-lock rule). Idempotent: a
suspect row whose (table_fp, old_row_key) already carries a repair-stamp
entry is skipped (`skipped_already_stamped`).

OUTPUT RULE: prints uuid, table_fp, old/new row_key, folded booleans, and
counts ONLY — never desc tails, ref numbers, merchant names, or amounts.

Usage:
    PYTHONPATH=providers/docling-extractor <api-venv>/bin/python \
        providers/docling-extractor/repair_wrapped_refno.py \
        [--dry | --wet] [--samples PATH] [--plan PATH] [--data-dir PATH]

Defaults:
    --samples  ~/.cache/memogarden-recon/wrapped-cell-scan/samples.json
    --data-dir ~/.local/share/memogarden  (core.db / soil.db / attachments)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import row_extractor  # noqa: E402
import backfill_tables as bt  # noqa: E402  (path/URI/doc resolution helpers)
import verify_wrapped_refno as vw  # noqa: E402  (fold-match semantics, reused)
import repair_statement_rows as rsr  # noqa: E402  (verify_pdf, find_table reused)

TOOL_VERSION = "repair_wrapped_refno.py v1 (2026-12-11)"
STAMP_METHOD = "agent-pdf-reference-fold"
STAMP_BY = "zcode"
PLAN_KEYS = ("artifact_uuid", "table_fp", "row_key")


# ============================================================================
# Repair plan (join keys only — never suspect content)
# ============================================================================

def load_plan(
    samples_path: Path | None,
    plan_path: str | None,
) -> list[dict[str, str]]:
    """Load the Tier-A repair plan as bare join keys.

    Default source is the recon scan's Tier-A record (`samples.json`
    `tiers.tierA_desc_suspect_row_in_artifact_with_loose_node`, 53 rows /
    51 artifacts — the same listing the verification harness's `--all-tier-a`
    mode sweeps). `--plan` overrides with an explicit JSON list of
    `{"artifact_uuid", "table_fp", "row_key"}` entries.

    Privacy: only the three join keys survive; the samples file's desc /
    label / amount fields are dropped here and never printed, stamped, or
    committed (this repo is PUBLIC).
    """
    if plan_path:
        raw = json.loads(Path(plan_path).expanduser().read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError(
                "--plan file must be a JSON list of "
                "{artifact_uuid, table_fp, row_key} entries"
            )
        entries = raw
    else:
        if samples_path is None:
            samples_path = vw.DEFAULT_SAMPLES
        entries = vw._load_tier_a(samples_path)

    plan: list[dict[str, str]] = []
    for e in entries:
        missing = [k for k in PLAN_KEYS if not e.get(k)]
        if missing:
            raise ValueError(
                f"plan entry missing keys {missing}: only "
                f"{', '.join(PLAN_KEYS)} are consumed"
            )
        plan.append({k: str(e[k]) for k in PLAN_KEYS})
    return plan


def group_by_uuid(plan: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    """Group plan entries by artifact_uuid, preserving first-seen order."""
    grouped: dict[str, list[dict[str, str]]] = {}
    for e in plan:
        grouped.setdefault(e["artifact_uuid"], []).append(e)
    return grouped


# ============================================================================
# Fold re-derivation (pure functions over the stored data + fresh doc)
# ============================================================================

def _tail_digits(desc: str) -> str | None:
    """Digit run of a `... Ref No. : <digits>` tail (the exact shape the
    extractor's fold appends), or None when desc carries no tail."""
    m = vw._REF_TAIL_RE.search(desc)
    return m.group(1) if m else None


def _merchant_needle(desc_base: str) -> str | None:
    """Merchant-prefix PDF needle: first two tokens of the pre-fold desc."""
    tokens = str(desc_base).split()
    if not tokens:
        return None
    return " ".join(tokens[:2])


def _stamped_row_keys(data: dict[str, Any]) -> set[tuple[str, str]]:
    """(table_fp, old_row_key) pairs already carrying a repair-stamp entry
    of this tool's family."""
    stamp = (data.get("classification") or {}).get("tables_review") or {}
    if stamp.get("method") != STAMP_METHOD:
        return set()
    return {
        (e.get("table_fp"), e.get("old_row_key"))
        for e in stamp.get("repairs") or []
        if isinstance(e, dict)
    }


def _norm_desc(desc: Any) -> str:
    return " ".join(str(desc or "").split())


def _fold_shape(fresh_desc_norm: str, stored_desc_norm: str) -> bool:
    """True when a fresh desc is exactly the stored desc plus a Ref-No tail
    (the harness `_match_suspect` fold criteria, on normalized descs)."""
    return (
        vw._strip_ref_tail(fresh_desc_norm) == stored_desc_norm
        and fresh_desc_norm != stored_desc_norm
    )


def derive_folds(
    data: dict[str, Any],
    doc: dict[str, Any],
    suspects: list[dict[str, str]],
    *,
    cls: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Re-derive the wrapped-Ref-No folds for one artifact's suspect rows.

    Runs the landed detector (`row_extractor.extract_tables_detailed`) over
    the doc and matches each stored suspect row to the freshly folded row.
    The harness's `_match_suspect` first-match scan is NOT used directly: on
    tables where a sibling row legitimately carries its own `Ref No. :`
    tail on an identical desc base (live artifact 61e90827, table dmr), the
    first scan hit is the wrong twin and would duplicate a ref while
    colliding two row_keys. The repair therefore requires DETECTOR
    AUTHORITY — the target fresh row must be endorsed by an actual
    `wrapped_refno_folded` anomaly of that table:

      1. preferred: the fresh row at the suspect's same `ord` (folds mutate
         descs in place and never add/remove/reorder rows), when endorsed;
      2. fallback: any not-yet-claimed endorsed row of the table whose desc
         is exactly the stored desc plus a tail (guards against ord drift
         and assigns identical-base twins one anomaly each).

    A fresh row with a tail but NO endorsing anomaly is refused as
    `fold_unconfirmed` (a tail there is the row's own in-grid ref, not a
    dropped continuation).

    Returns `(folds, row_reports)`:
      - `folds`: actionable, verified-shape ops carrying
        {table_fp, old_row_key, new_row_key, digits, needles, anomaly_kind,
         ref_digits_len} — `digits` and `needles` live ONLY in memory
         (needle[0] is the digit run, needle[1] the merchant prefix) and are
         never printed, stamped, or committed.
      - `row_reports`: one per suspect — {table_fp, old_row_key, new_row_key,
         folded, status} with status in skipped_already_stamped / derived /
         already_folded / unfolded / fold_unconfirmed / row_not_found.
        No suspect content.
    """
    stored_tables = data.get("tables") if isinstance(data.get("tables"), list) else []
    stored_by_fp = {t.get("table_fp"): t for t in stored_tables}
    detailed = row_extractor.extract_tables_detailed(
        doc, period=cls.get("period"), institution=cls.get("institution"),
    )
    fresh_by_fp = {t.get("table_fp"): t for t in detailed["tables"]}
    # anomaly-endorsed fresh row_keys per table_ord (the detector's own
    # fold pairing — the authority on which row got which tail)
    endorsed_by_ord: dict[int, set[str]] = {}
    for a in detailed["anomalies"]:
        if a.get("kind") == "wrapped_refno_folded":
            endorsed_by_ord.setdefault(a.get("table_ord"), set()).add(
                a.get("row_key")
            )
    stamped = _stamped_row_keys(data)
    used_endorsed: dict[str, set[str]] = {}  # table_fp -> claimed fresh keys

    folds: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    for s in suspects:
        fp, old_rk = s["table_fp"], s["row_key"]
        report: dict[str, Any] = {
            "table_fp": fp,
            "old_row_key": old_rk,
            "new_row_key": None,
            "folded": False,
        }

        # 1. Repair-stamp idempotency gate FIRST: post-repair the old row_key
        # no longer exists in stored tables (rows are content-addressed).
        if (fp, old_rk) in stamped:
            stamp = (data.get("classification") or {}).get("tables_review") or {}
            prev = next(
                e for e in stamp.get("repairs") or []
                if isinstance(e, dict)
                and (e.get("table_fp"), e.get("old_row_key")) == (fp, old_rk)
            )
            report.update(
                status="skipped_already_stamped",
                folded=True,
                new_row_key=prev.get("new_row_key"),
            )
            reports.append(report)
            continue

        stored_tbl = stored_by_fp.get(fp)
        fresh_tbl = fresh_by_fp.get(fp)
        if stored_tbl is None or fresh_tbl is None:
            report["status"] = "row_not_found"
            reports.append(report)
            continue
        stored_row = next(
            (r for r in stored_tbl.get("rows") or [] if r.get("row_key") == old_rk),
            None,
        )
        if stored_row is None:
            report["status"] = "row_not_found"
            reports.append(report)
            continue

        # 2. Already carries a tail without a stamp (repaired by an unstamped
        # path) — never write; report for review.
        if _tail_digits(str(stored_row.get("desc") or "")) is not None:
            report.update(
                status="already_folded",
                folded=True,
                new_row_key=stored_row.get("row_key"),
            )
            reports.append(report)
            continue

        s_desc = _norm_desc(stored_row.get("desc"))
        fresh_rows = fresh_tbl.get("rows") or []
        same_ord = next(
            (r for r in fresh_rows if r.get("ord") == stored_row.get("ord")),
            None,
        )
        endorsed_keys = endorsed_by_ord.get(fresh_tbl.get("ord"), set())
        used = used_endorsed.setdefault(fp, set())
        endorsed = [
            r for r in fresh_rows
            if r.get("row_key") in endorsed_keys
            and r.get("row_key") not in used
        ]

        # 3. Confirmed fold: an unclaimed anomaly-endorsed fresh row whose
        # desc is exactly the stored desc plus a tail.
        target = None
        if (
            same_ord is not None
            and same_ord.get("row_key") in endorsed_keys
            and same_ord.get("row_key") not in used
            and _fold_shape(_norm_desc(same_ord.get("desc")), s_desc)
        ):
            target = same_ord
        if target is None:
            for r in endorsed:
                if _fold_shape(_norm_desc(r.get("desc")), s_desc):
                    target = r
                    break

        if target is not None:
            digits = _tail_digits(_norm_desc(target.get("desc")))
            if digits is not None:
                used.add(target.get("row_key"))
                desc_base = str(stored_row.get("desc") or "")
                merchant = _merchant_needle(desc_base)
                needles = [digits] + ([merchant] if merchant else [])
                folds.append({
                    "table_fp": fp,
                    "old_row_key": old_rk,
                    "new_row_key": target.get("row_key"),
                    "digits": digits,
                    "needles": needles,
                    "anomaly_kind": "wrapped_refno_folded",
                    "ref_digits_len": len(digits),
                })
                report.update(
                    status="derived",
                    folded=True,
                    new_row_key=target.get("row_key"),
                )
                reports.append(report)
                continue
            report.update(
                status="fold_unconfirmed",
                new_row_key=target.get("row_key"),
            )
            reports.append(report)
            continue

        # 4. No endorsed fold for this suspect — diagnose via the same-ord row.
        if same_ord is None:
            report["status"] = "row_not_found"  # extraction drift
        elif _norm_desc(same_ord.get("desc")) == s_desc:
            report.update(
                status="unfolded",
                new_row_key=same_ord.get("row_key"),
            )
        elif _fold_shape(_norm_desc(same_ord.get("desc")), s_desc):
            # tail present at the suspect's position but the detector's
            # anomaly endorses a DIFFERENT row — ambiguous, refuse to write
            report.update(
                status="fold_unconfirmed",
                new_row_key=same_ord.get("row_key"),
            )
        else:
            report["status"] = "row_not_found"
        reports.append(report)

    return folds, reports


# ============================================================================
# Repair ops (pure functions over artifact data dicts)
# ============================================================================

def op_fold_refno(
    data: dict[str, Any],
    table_fp: str,
    old_row_key: str,
    new_row_key: str,
    digits: str,
) -> dict[str, Any]:
    """Apply one wrapped-Ref-No fold to the stored `tables[]` row (pure).

    Appends ` Ref No. : <digits>` to the row's `desc`, to the strip-equal
    raw_cells desc cell (mirroring
    `row_extractor._apply_wrapped_refno_folds`), and re-keys the row to
    `new_row_key` (content-addressed re-derivation taken from the fresh
    extraction, collision-salts included). date/amount/balance/currency/
    direction are never touched.

    Returns `{"applied": bool, "raw_cells_matched": bool | None}`; raises
    LookupError when the table or row is missing (defensive — `derive_folds`
    already validated both).
    """
    tbl = rsr.find_table(data, table_fp)
    row = next(
        (r for r in tbl.get("rows") or [] if r.get("row_key") == old_row_key),
        None,
    )
    if row is None:
        already = any(
            r.get("row_key") == new_row_key
            and _tail_digits(str(r.get("desc") or "")) == digits
            for r in tbl.get("rows") or []
        )
        if already:
            return {"applied": False, "raw_cells_matched": None}
        raise LookupError(
            f"row {old_row_key!r} not found in table {table_fp!r}"
        )
    old_desc = str(row.get("desc") or "")
    if _tail_digits(old_desc) == digits:
        return {"applied": False, "raw_cells_matched": None}  # already folded
    if not old_desc:
        raise ValueError(f"row {old_row_key!r} has an empty desc — refusing")
    tail = f"Ref No. : {digits}"
    row["desc"] = f"{old_desc} {tail}"
    raw_cells_matched = False
    for ci, cell in enumerate(row.get("raw_cells") or []):
        if str(cell).strip() == old_desc:
            row["raw_cells"][ci] = f"{cell} {tail}"
            raw_cells_matched = True
            break
    row["row_key"] = new_row_key
    return {"applied": True, "raw_cells_matched": raw_cells_matched}


def repair_entry(fold: dict[str, Any], raw_cells_matched: bool) -> dict[str, Any]:
    """Structured audit-stamp entry for one applied fold.

    Records the anomaly kind, the OLD and NEW row_keys (row_keys are
    content-addressed and change — this mapping keeps `stmt_row:` pointers
    traceable), and the ref digit-run LENGTH. No ref digits, desc text,
    merchant names, or amounts (this repo is PUBLIC).
    """
    entry = {
        "op": "fold_refno",
        "anomaly_kind": fold["anomaly_kind"],
        "table_fp": fold["table_fp"],
        "old_row_key": fold["old_row_key"],
        "new_row_key": fold["new_row_key"],
        "ref_digits_len": fold["ref_digits_len"],
        "raw_cells_matched": bool(raw_cells_matched),
        "summary": (
            f"fold_refno table {fold['table_fp']}: row {fold['old_row_key']} -> "
            f"{fold['new_row_key']} (wrapped Ref-No continuation folded, "
            f"{fold['ref_digits_len']}-digit ref; anomaly {fold['anomaly_kind']})"
        ),
    }
    return entry


def _merge_stamped_repairs(
    existing: dict[str, Any],
    new_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Union of same-family stamp entries keyed by (table_fp, old_row_key);
    existing entries (earlier runs) keep their position, new ones append."""
    merged = [
        e for e in existing.get("repairs") or [] if isinstance(e, dict)
    ]
    seen = {(e.get("table_fp"), e.get("old_row_key")) for e in merged}
    for e in new_entries:
        key = (e["table_fp"], e["old_row_key"])
        if key not in seen:
            merged.append(e)
            seen.add(key)
    return merged


def stamp_tables_review(data: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    """Stamp `classification.tables_review` with the fold-repair record.

    - No existing stamp: fresh stamp.
    - Same family (`agent-pdf-reference-fold`): union-merge repairs, refresh
      `at`, keep any `prior` stamps carried by the existing stamp.
    - Different family (e.g. `agent-pdf-reference` from
      repair_statement_rows.py): the existing stamp is preserved verbatim
      under `prior` — never destroyed.
    """
    cls = data.get("classification")
    if not isinstance(cls, dict):
        cls = {}
        data["classification"] = cls
    now = datetime.now(timezone.utc).isoformat()
    stamp: dict[str, Any] = {
        "method": STAMP_METHOD,
        "at": now,
        "by": STAMP_BY,
        "tool": TOOL_VERSION,
        "repairs": list(entries),
    }
    existing = cls.get("tables_review")
    if isinstance(existing, dict) and existing.get("method") == STAMP_METHOD:
        stamp["repairs"] = _merge_stamped_repairs(existing, entries)
        if "prior" in existing:
            stamp["prior"] = existing["prior"]
    elif existing is not None:
        stamp["prior"] = [existing]
    cls["tables_review"] = stamp


# ============================================================================
# Per-artifact processing
# ============================================================================

def process_artifact(
    artifact_uuid: str,
    data: dict[str, Any] | None,
    suspects: list[dict[str, str]],
    doc: dict[str, Any] | None,
    cls: dict[str, Any],
    pdf_path,
    *,
    apply_mode: bool,
) -> dict[str, Any]:
    """Re-derive + PDF-verify + apply the folds for one artifact.

    `data` is mutated ONLY when the source-PDF verification passes (the
    caller persists it in wet mode; in dry mode the in-memory copy is never
    written anywhere). Returns a per-artifact record for the summary print —
    no suspect content, only join keys and statuses.
    """
    rec: dict[str, Any] = {
        "artifact_uuid": artifact_uuid,
        "status": "not_found",
        "folds_applied": 0,
        "rows": [],
        "missing_needles": [],
    }
    if data is None:
        return rec
    if doc is None:
        rec["status"] = "docling_missing"
        return rec

    folds, row_reports = derive_folds(data, doc, suspects, cls=cls)
    rec["rows"] = row_reports
    if not folds:
        stamped_rows = [
            r for r in row_reports
            if r.get("status") == "skipped_already_stamped"
        ]
        rec["status"] = (
            "skipped_already_stamped"
            if stamped_rows and len(stamped_rows) == len(row_reports)
            else "no_folds"
        )
        return rec

    needles: list[str] = []
    for f in folds:
        needles.extend(f["needles"])
    if pdf_path is None:
        rec["status"] = "verify_failed"
        rec["missing_needles"] = [
            "<source PDF not found under attachment store>"
        ]
        return rec
    missing = rsr.verify_pdf(pdf_path, needles)
    if missing:
        rec["status"] = "verify_failed"
        rec["missing_needles"] = missing
        return rec

    # Verified against the source PDF — now (and only now) mutate `data`.
    entries: list[dict[str, Any]] = []
    for f in folds:
        res = op_fold_refno(
            data, f["table_fp"], f["old_row_key"], f["new_row_key"], f["digits"],
        )
        report = next(
            (r for r in row_reports if r["old_row_key"] == f["old_row_key"]),
            None,
        )
        if not res["applied"]:
            # Defensive: derive said folded, op says already folded.
            if report is not None:
                report["status"] = "already_folded"
            continue
        entries.append(repair_entry(f, res["raw_cells_matched"]))
        rec["folds_applied"] += 1
        if report is not None and not res["raw_cells_matched"]:
            report["raw_cells"] = "UNMATCHED"

    if entries:
        stamp_tables_review(data, entries)
        rec["status"] = "applied" if apply_mode else "would_apply"
    else:
        rec["status"] = "no_folds"  # defensive: every op reported already-folded
    return rec


# ============================================================================
# CLI entrypoint
# ============================================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repair_wrapped_refno.py",
        description=(
            "One-shot PDF-verified repair of the Tier-A wrapped Ref-No drop "
            "rows (issue #30): re-derives the fold via the landed detector, "
            "PDF-verifies the digit run + merchant prefix, then folds the "
            "ref tail into the stored tables[] row and stamps "
            "classification.tables_review (agent-pdf-reference-fold) with "
            "the old->new row_key mapping. --dry (default) never writes."
        ),
    )
    parser.add_argument(
        "--dry",
        action="store_true",
        help=(
            "Read-only pass with zero DB writes (DEFAULT when --wet is not "
            "given). Opens core.db and soil.db with SQLite mode=ro URI."
        ),
    )
    parser.add_argument(
        "--wet",
        action="store_true",
        help=(
            "Write the repaired entity data via system.core "
            "(core.entity.update_data), committing PER ARTIFACT "
            "(WAL writer-lock rule)."
        ),
    )
    parser.add_argument(
        "--samples",
        metavar="PATH",
        default=None,
        help=(
            "Override the recon samples.json path carrying the Tier-A "
            f"suspect list (default: {vw.DEFAULT_SAMPLES})."
        ),
    )
    parser.add_argument(
        "--plan",
        metavar="PATH",
        default=None,
        help=(
            "Explicit repair plan: JSON list of {artifact_uuid, table_fp, "
            "row_key} entries (overrides --samples)."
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
           WHERE uuid IN (?, ?)
             AND type = 'Artifact' AND superseded_by IS NULL""",
        bt.uid_pair(artifact_uuid),
    ).fetchone()
    return bt._parse_json_obj(row["data"]) if row is not None else None


def _print_records(records: list[dict[str, Any]]) -> dict[str, int]:
    """Per-row printout (uuid / table_fp / old / new row_key / folded only)
    and the status tallies."""
    counts: dict[str, int] = {}
    total_rows = 0
    for rec in records:
        print(f"uuid={rec['artifact_uuid']} status={rec['status']}")
        for r in rec["rows"]:
            total_rows += 1
            status = r.get("status") or ""
            counts[status] = counts.get(status, 0) + 1
            print(
                f"  table_fp={r['table_fp']} "
                f"old_row_key={r['old_row_key']} "
                f"new_row_key={r.get('new_row_key') or '-'} "
                f"folded={str(bool(r.get('folded'))).lower()} "
                f"status={status}"
            )
    counts["suspects"] = total_rows
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.dry and args.wet:
        parser.error("cannot combine --dry and --wet (--dry is the default)")
    wet = bool(args.wet)
    mode_label = "WET" if wet else "DRY"

    data_dir = bt.resolve_data_dir(args.data_dir)
    att_root = bt.resolve_att_root(data_dir, data_dir_explicit=bool(args.data_dir))
    core_db = data_dir / "core.db"
    soil_db = data_dir / "soil.db"
    if args.data_dir and wet:
        os.environ["MEMOGARDEN_DATA_DIR"] = str(data_dir)
        os.environ["MEMOGARDEN_ATTACHMENT_STORE"] = str(att_root)
    if not core_db.is_file():
        print(f"error: core.db not found at {core_db}", file=sys.stderr)
        return 2
    if not soil_db.is_file():
        print(f"error: soil.db not found at {soil_db}", file=sys.stderr)
        return 2

    try:
        plan = load_plan(
            Path(args.samples).expanduser() if args.samples else None,
            args.plan,
        )
    except (OSError, json.JSONDecodeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    grouped = group_by_uuid(plan)

    soil_conn = bt.open_ro_sqlite(soil_db)
    records: list[dict[str, Any]] = []
    try:
        if wet:
            from system.core import get_core  # write path only
            from system.exceptions import ResourceNotFound

            with get_core() as core:
                for uuid, suspects in grouped.items():
                    try:
                        entity = core.entity.get_by_id(uuid)
                    except ResourceNotFound:
                        entity = None
                    data = bt._parse_json_obj(entity.get("data")) if entity else None
                    doc, _kind, _du = (
                        bt.resolve_docling_json(soil_conn, att_root, data)
                        if data is not None else (None, "missing", None)
                    )
                    pdf_path = (
                        bt.resolve_source_pdf(soil_conn, att_root, data)[0]
                        if data is not None else None
                    )
                    rec = process_artifact(
                        uuid,
                        data,
                        suspects,
                        doc,
                        cls=(data or {}).get("classification") or {},
                        pdf_path=pdf_path,
                        apply_mode=True,
                    )
                    if rec["status"] == "applied":
                        core.entity.update_data(uuid, data)
                        if hasattr(core, "_get_conn"):
                            core._get_conn().commit()  # commit per artifact
                    records.append(rec)
        else:
            core_conn = bt.open_ro_sqlite(core_db)
            try:
                for uuid, suspects in grouped.items():
                    data = _fetch_entity_data_ro(core_conn, uuid)
                    doc, _kind, _du = (
                        bt.resolve_docling_json(soil_conn, att_root, data)
                        if data is not None else (None, "missing", None)
                    )
                    pdf_path = (
                        bt.resolve_source_pdf(soil_conn, att_root, data)[0]
                        if data is not None else None
                    )
                    records.append(process_artifact(
                        uuid,
                        data,
                        suspects,
                        doc,
                        cls=(data or {}).get("classification") or {},
                        pdf_path=pdf_path,
                        apply_mode=False,
                    ))
            finally:
                core_conn.close()
    finally:
        soil_conn.close()

    counts = _print_records(records)
    suspects_total = counts.pop("suspects", 0)
    applied = sum(
        1 for r in records if r["status"] in ("applied", "would_apply")
    )
    print(f"summary: {mode_label.lower()} plan_rows={len(plan)} "
          f"artifacts={len(records)} with_folds={applied}")
    print(f"suspects_total={suspects_total}")
    print(
        "row_status: "
        + " ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    )
    if wet and applied:
        print(
            "note: entity_fts re-indexed updated artifacts via the AU trigger "
            "— expect a catch-up delay on the search plane."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
