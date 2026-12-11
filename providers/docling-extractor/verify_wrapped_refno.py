#!/usr/bin/env python3
"""Read-only verification harness for wrapped Ref-No folding (issue #30,
extractor half). NEVER WRITES: SQLite URI `mode=ro` only, stdlib +
`row_extractor` + `backfill_tables` helper imports.

Runs `row_extractor.extract_tables_detailed` fresh over the issue-#30
regression-corpus artifacts (or every Tier-A suspect artifact with
`--all-tier-a`), matches the freshly folded rows against the Tier-A
suspect rows recorded by the recon scan (`samples.json` tiers.tierA...
join key: artifact_uuid + table_fp + row_key), and reports per suspect
whether the wrapped Ref-No line now folds into the extracted row.

A suspect row "folds correctly" iff the fresh extraction of its table
yields a row whose (a) date + amount + direction match the stored suspect
row and (b) desc carries a `Ref No. : <digits>` tail absent from the
stored desc (i.e. desc minus the tail equals the stored desc exactly).
Negative-control artifacts (One Account / COMBINE / Debit statements)
must show ZERO `wrapped_refno_folded` anomalies.

OUTPUT RULE: prints uuid, label, table_fp, row_key (old and, when folded,
new), folded booleans, and counts ONLY — never desc tails, ref numbers,
or amounts. Exit code is always 0.

Usage:
    PYTHONPATH=providers/docling-extractor <api-venv>/bin/python \
        providers/docling-extractor/verify_wrapped_refno.py \
        [--corpus PATH] [--samples PATH] [--all-tier-a] [--data-dir PATH]

Defaults:
    --corpus  ~/.cache/memogarden-recon/wrapped-cell-scan/regression-corpus.json
    --samples ~/.cache/memogarden-recon/wrapped-cell-scan/samples.json
    --data-dir ~/.local/share/memogarden  (core.db / soil.db / attachments)

Note: only 16 of the 53 Tier-A rows live in the 19-entry regression corpus
(14 artifacts); run with `--all-tier-a` to sweep all 53 Tier-A rows across
their 51 artifacts. Tier B (26 rows / 22 artifacts) is intentionally NOT
swept — no loose nodes there, out of scope for the extractor half.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import row_extractor  # noqa: E402  (provider dir on sys.path via insert above)
import backfill_tables as bt  # noqa: E402  (import-safe without DB)

DEFAULT_CACHE_DIR = Path.home() / ".cache" / "memogarden-recon" / "wrapped-cell-scan"
DEFAULT_CORPUS = DEFAULT_CACHE_DIR / "regression-corpus.json"
DEFAULT_SAMPLES = DEFAULT_CACHE_DIR / "samples.json"

# 8-char uuid prefixes of the negative-control artifacts (design note):
NEGATIVE_CONTROL_PREFIXES = ("14d5b125", "bb15a7bf", "087cadb5", "39e81c0b")

# Fold tail shape written by row_extractor (single-space join convention).
_REF_TAIL_RE = re.compile(r"\s+Ref No\. : (\d{6,})$")


def _parse_json(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _strip_ref_tail(desc: str) -> str:
    m = _REF_TAIL_RE.search(desc)
    return desc[:m.start()] if m else desc


def _load_tier_a(samples_path: Path) -> list[dict]:
    samples = json.loads(samples_path.read_text(encoding="utf-8"))
    return samples["tiers"]["tierA_desc_suspect_row_in_artifact_with_loose_node"]


def _match_suspect(stored_row: dict, fresh_table: dict) -> tuple[bool, str | None]:
    """Return (folded, new_row_key) for one Tier-A suspect against a fresh
    table. `folded` is False when the row is present but unfolded, and
    (False, None) when no matching fresh row exists at all (extraction
    drift) — the harness distinguishes via new_row_key is None."""
    s_date = stored_row.get("date")
    s_amount = stored_row.get("amount")
    s_dir = stored_row.get("direction")
    s_desc = " ".join(str(stored_row.get("desc") or "").split())
    for r in fresh_table.get("rows") or []:
        if r.get("date") != s_date:
            continue
        if r.get("amount") != s_amount or r.get("direction") != s_dir:
            continue
        desc = " ".join(str(r.get("desc") or "").split())
        if _strip_ref_tail(desc) == s_desc and desc != s_desc:
            return True, r.get("row_key")  # folded: tail present, base identical
        if desc == s_desc:
            return False, r.get("row_key")  # present, unfolded
    return False, None  # no fresh row matches date+amount+direction+desc-base


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    ap.add_argument("--samples", default=str(DEFAULT_SAMPLES))
    ap.add_argument("--all-tier-a", action="store_true",
                    help="sweep every Tier-A artifact (51 uuids), not just "
                         "the 19-entry regression corpus")
    ap.add_argument("--data-dir", default=None,
                    help="MemoGarden data dir (default: "
                         "~/.local/share/memogarden or MEMOGARDEN_DATA_DIR)")
    args = ap.parse_args()

    corpus_path = Path(args.corpus).expanduser()
    samples_path = Path(args.samples).expanduser()

    data_dir = bt.resolve_data_dir(args.data_dir)
    att_root = bt.resolve_att_root(data_dir)
    core = bt.open_ro_sqlite(data_dir / "core.db")
    soil = bt.open_ro_sqlite(data_dir / "soil.db")

    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    tier_a = _load_tier_a(samples_path)
    suspects_by_uuid: dict[str, list[dict]] = {}
    for s in tier_a:
        suspects_by_uuid.setdefault(s["artifact_uuid"], []).append(s)

    # Ordered unique artifact sweep list.
    entries: list[dict] = list(corpus)
    if args.all_tier_a:
        seen = {e["uuid"] for e in entries}
        for uuid in sorted(suspects_by_uuid):
            if uuid not in seen:
                entries.append({"uuid": uuid, "label": "(tier-a sweep)"})

    neg_by_uuid: dict[str, list[dict]] = {}
    for e in entries:
        for pfx in NEGATIVE_CONTROL_PREFIXES:
            if str(e["uuid"]).startswith(pfx):
                neg_by_uuid.setdefault(e["uuid"], []).append(e)

    print("=== wrapped Ref-No verification harness (READ-ONLY) ===")
    print(f"mode: corpus({len(corpus)} entries)"
          + (" + all-tier-a" if args.all_tier_a else ""))
    print(f"data_dir: {data_dir}")

    totals = {
        "artifacts": 0,
        "docling_missing": 0,
        "suspects_seen": 0,
        "folded": 0,
        "unfolded": 0,
        "row_not_found": 0,
        "folded_anoms": 0,
        "unmatched_anoms": 0,
        "ingrid_anoms": 0,
    }
    neg_results: list[tuple[str, int, bool]] = []

    for e in entries:
        uuid = e["uuid"]
        totals["artifacts"] += 1
        row = core.execute(
            """SELECT uuid, data FROM entity
               WHERE type = 'Artifact' AND superseded_by IS NULL
                 AND uuid IN (?, ?)""",
            bt.uid_pair(uuid),
        ).fetchone()
        if row is None:
            print(f"uuid={uuid} artifact=NOT-LIVE skip")
            continue
        data = _parse_json(row["data"])
        cls = data.get("classification") or {}
        stored_tables = data.get("tables") if isinstance(data.get("tables"), list) else []
        stored_by_fp = {t.get("table_fp"): t for t in stored_tables}

        doc, source_kind, _doc_uuid = bt.resolve_docling_json(soil, att_root, data)
        if doc is None:
            totals["docling_missing"] += 1
            print(f"uuid={uuid} label={e.get('label')} docling=MISSING ({source_kind}) skip")
            continue

        detailed = row_extractor.extract_tables_detailed(
            doc,
            period=cls.get("period"),
            institution=cls.get("institution"),
        )
        fresh_by_fp = {t.get("table_fp"): t for t in detailed["tables"]}
        anom_kinds = [a.get("kind") for a in detailed["anomalies"]]
        n_folded = anom_kinds.count("wrapped_refno_folded")
        n_unmatched = anom_kinds.count("wrapped_refno_unmatched")
        n_ingrid = anom_kinds.count("ingrid_continuation_suspect")
        totals["folded_anoms"] += n_folded
        totals["unmatched_anoms"] += n_unmatched
        totals["ingrid_anoms"] += n_ingrid

        is_neg = uuid in neg_by_uuid
        if is_neg:
            neg_results.append((uuid, n_folded, n_folded == 0))

        suspects = suspects_by_uuid.get(uuid) or []
        line = (
            f"uuid={uuid} label={e.get('label')} docling={source_kind} "
            f"folded_anoms={n_folded} unmatched={n_unmatched} ingrid={n_ingrid} "
            f"suspects={len(suspects)}"
        )
        if is_neg:
            line += " NEGATIVE-CONTROL"
        print(line)

        for s in suspects:
            totals["suspects_seen"] += 1
            fp = s.get("table_fp")
            rk = s.get("row_key")
            stored_tbl = stored_by_fp.get(fp)
            fresh_tbl = fresh_by_fp.get(fp)
            if stored_tbl is None or fresh_tbl is None:
                totals["row_not_found"] += 1
                print(f"  suspect table_fp={fp} row_key={rk} table=MISSING")
                continue
            stored_row = next(
                (r for r in stored_tbl.get("rows") or [] if r.get("row_key") == rk),
                None,
            )
            if stored_row is None:
                totals["row_not_found"] += 1
                print(f"  suspect table_fp={fp} row_key={rk} stored_row=MISSING")
                continue
            folded, new_rk = _match_suspect(stored_row, fresh_tbl)
            if new_rk is None:
                totals["row_not_found"] += 1
                print(f"  suspect table_fp={fp} row_key={rk} fresh_row=NOT-FOUND folded=False")
            elif folded:
                totals["folded"] += 1
                print(f"  suspect table_fp={fp} row_key={rk} folded=True new_row_key={new_rk}")
            else:
                totals["unfolded"] += 1
                print(f"  suspect table_fp={fp} row_key={rk} folded=False new_row_key={new_rk}")

    print("--- negative controls ---")
    neg_pass = 0
    for uuid, n_folded, ok in neg_results:
        neg_pass += 1 if ok else 0
        print(f"uuid={uuid} folded_anomalies={n_folded} {'PASS' if ok else 'FAIL'}")

    print("--- summary ---")
    print(
        f"artifacts={totals['artifacts']} docling_missing={totals['docling_missing']}"
    )
    print(
        f"tier_a_suspects_seen={totals['suspects_seen']} "
        f"folded={totals['folded']} unfolded={totals['unfolded']} "
        f"row_not_found={totals['row_not_found']}"
    )
    print(
        f"negative_controls={len(neg_results)} pass={neg_pass} "
        f"fail={len(neg_results) - neg_pass}"
    )
    print(
        f"anomalies_total: wrapped_refno_folded={totals['folded_anoms']} "
        f"wrapped_refno_unmatched={totals['unmatched_anoms']} "
        f"ingrid_continuation_suspect={totals['ingrid_anoms']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
