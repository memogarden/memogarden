"""One-shot backfill / migration: stamp every live Artifact with the
current doc_class rules.

Stage-2 v2 (register C1, amends A2 — provisional). Four modes:

  default              — classify artifacts LACKING a doc_class (the
                         classify-at-arrival path covers new ones); v2 stamp
                         shape, no `category` key.
  --reclassify         — MIGRATION to v2: re-stamp every live artifact (v1
                         `mixed` retirement, `category` removal, structure/
                         institution/period tags). Existing
                         data.classification.review verdicts are PRESERVED —
                         content is unchanged, so a prior human review verdict
                         stays valid; everything else in the classification
                         block is recomputed.
  --statements-refresh — refresh ONLY live Artifacts with doc_class == 'statement'
                         in place: updates classification.{period,structure,
                         institution,confidence,evidence,classified_at} while
                         preserving doc_class, method, review, and all other
                         keys. Skips unchanged period+structure (idempotent).
  --payslips           — targeted re-class of mis-classed payslips: live
                         Artifacts stamped doc_class == 'statement' whose
                         CURRENT rules verdict is 'payslip' are flipped
                         statement -> payslip in place. True statements are
                         never touched (their verdict is statement); tables[],
                         scopes, source, content, review and every other data
                         key are preserved; the classification block is
                         recomputed from the new verdict. Idempotent: flipped
                         docs leave the candidate set (doc_class != statement).
  --payslips-unknown   — same pass from the other side (operator sanction
                         2026-12-09): live Artifacts stamped doc_class ==
                         'unknown' whose CURRENT rules verdict is 'payslip'
                         are flipped unknown -> payslip. True unknowns
                         (verdict unknown) are never touched; same
                         preservation and idempotency as --payslips.
  --realign            — re-stamp rules-v2 Artifacts whose SEMANTIC verdict
                         (doc_class / confidence / institution / period /
                         structure) has drifted from their stored stamp
                         under the CURRENT rules — the alignment lane for
                         any doc_class rules change: run it after editing
                         the rules and exactly the rows whose verdict the
                         change moved get re-stamped (plus unrelated drift
                         healing). Review verdicts are preserved (content
                         is unchanged); evidence/classified_at recompute on
                         every re-stamp but never trigger one by
                         themselves. Legacy rows without the rules-v2
                         method are out of scope.
  --dry                — report only, no writes.

Idempotent: artifacts already carrying classification.method matching
the current rules version are skipped in default/--reclassify modes;
--statements-refresh skips when period and structure are unchanged;
--payslips/--payslips-unknown re-flip nothing once doc_class has moved
off the candidate class; --realign writes only where a semantic field
differs, so a second run is a no-op.

    python backfill_doc_class.py [--dry]
        [--reclassify | --statements-refresh | --payslips
         | --payslips-unknown | --realign]
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import doc_class  # noqa: E402

from system.core import get_core  # noqa: E402

RULES_METHOD = "rules-v2"


def _v2_stamp(verdict: dict, now: str, review: dict | None) -> dict:
    stamp = {
        "method": RULES_METHOD,
        "confidence": verdict["confidence"],
        "evidence": verdict["evidence"],
        "structure": verdict["structure"],
        "institution": verdict["institution"],
        "period": verdict["period"],
        "classified_at": now,
    }
    if review is not None:  # human verdicts survive re-classification
        stamp["review"] = review
    return stamp


def _statements_refresh(rows, core, now: str, dry: bool,
                        only_uuid: str | None = None) -> None:
    """Refresh classification.period/structure for live `statement`
    artifacts in place — doc_class, method, review, content, tables and
    every other data key are left untouched. `only_uuid` scopes the
    refresh to ONE artifact (targeted repair mode)."""
    stats: dict[str, int] = {}
    period_moves: dict[str, int] = {}
    row_moves: dict[str, int] = {}
    reviewed_kept = 0
    considered = 0
    for row in rows:
        if only_uuid and row["uuid"] != only_uuid:
            continue
        data = json.loads(row["data"]) if row["data"] else {}
        if data.get("doc_class") != "statement":
            continue
        current = data.get("classification") or {}
        verdict = doc_class.classify(data.get("content") or "")
        old_period = current.get("period")
        old_rows = (current.get("structure") or {}).get("transaction_rows")
        if (verdict["period"] == old_period
                and verdict["structure"] == current.get("structure")):
            continue  # idempotent: period+structure unchanged, no churn
        if current.get("review") is not None:
            reviewed_kept += 1
        current["period"] = verdict["period"]
        current["structure"] = verdict["structure"]
        current["institution"] = verdict["institution"]
        current["confidence"] = verdict["confidence"]
        current["evidence"] = verdict["evidence"]
        current["classified_at"] = now
        current.setdefault("method", RULES_METHOD)  # preserved if present
        data["classification"] = current
        considered += 1
        stats[verdict["doc_class"]] = stats.get(verdict["doc_class"], 0) + 1
        key = f"{old_period} -> {verdict['period']}"
        period_moves[key] = period_moves.get(key, 0) + 1
        new_rows = verdict["structure"]["transaction_rows"]
        key = f"{old_rows} -> {new_rows}"
        row_moves[key] = row_moves.get(key, 0) + 1
        if dry:
            continue
        core.entity.update_data(row["uuid"], data)

    mode = "DRY" if dry else "WET"
    print(f"{mode} (statements-refresh): {considered} statement artifact(s) "
          f"{'would be' if dry else 'were'} refreshed; "
          f"stats: {json.dumps(stats, sort_keys=True)}")
    print(f"review stamps preserved: {reviewed_kept}")
    print("period transitions:")
    for key, n in sorted(period_moves.items(), key=lambda kv: -kv[1]):
        print(f"  {key}: {n}")
    print("transaction_rows transitions:")
    for key, n in sorted(row_moves.items(), key=lambda kv: -kv[1]):
        print(f"  {key}: {n}")
    if not dry and considered:
        print("note: entity_fts re-indexed every updated artifact via the "
              "AU trigger — expect a catch-up delay on the search plane.")


def _payslips_reclass(
    rows, core, now: str, dry: bool, from_class: str = "statement",
) -> None:
    """Flip mis-classed payslips into the payslip class from one source
    class (`from_class` — 'statement' for --payslips, 'unknown' for
    --payslips-unknown): candidates are live Artifacts stamped
    doc_class == from_class whose CURRENT rules verdict is 'payslip'
    (the fresh verdict wins over the stale stamp — it was made by the
    same content rules before payslip existed, or by no rule at all).

    Only the flip moves data: doc_class + the classification block
    (recomputed from the new verdict, review verdict preserved);
    tables[], scopes, source, content and every other key stay as-is.
    A candidate that still classifies from_class (or anything else) is
    counted `kept`, never written. Idempotent: a flipped doc's doc_class
    is 'payslip', so it is not a candidate on the next run."""
    flipped = 0
    kept = 0
    reviewed_kept = 0
    tag = "payslips" if from_class == "statement" else "payslips-unknown"
    for row in rows:
        data = json.loads(row["data"]) if row["data"] else {}
        if data.get("doc_class") != from_class:
            continue
        current = data.get("classification") or {}
        verdict = doc_class.classify(data.get("content") or "")
        if verdict["doc_class"] != "payslip":
            kept += 1
            continue
        review = current.get("review")
        if review is not None:
            reviewed_kept += 1
        data["doc_class"] = "payslip"
        data["classification"] = _v2_stamp(verdict, now, review)
        flipped += 1
        print(f"  {row['uuid'][:8]}  {data.get('label', '?')}  "
              f"{from_class} -> payslip ({verdict['confidence']})")
        if dry:
            continue
        core.entity.update_data(row["uuid"], data)

    mode = "DRY" if dry else "WET"
    print(f"{mode} ({tag}): {flipped} {from_class}->payslip flip(s) "
          f"{'would be' if dry else 'were'} applied; "
          f"{kept} artifact(s) kept as {from_class}")
    print(f"review stamps preserved: {reviewed_kept}")
    if not dry and flipped:
        print("note: entity_fts re-indexed every updated artifact via the "
              "AU trigger — expect a catch-up delay on the search plane.")


def _realign(rows, core, now: str, dry: bool) -> None:
    """Re-stamp rules-v2 Artifacts whose semantic verdict drifted from
    their stamp under the CURRENT rules. Compared fields: data.doc_class
    plus classification.{confidence, institution, period, structure} —
    evidence and classified_at are recomputed on any re-stamp but never
    trigger one alone (stale evidence on an aligned verdict is cosmetic).
    doc_class + the whole classification block recompute from the fresh
    verdict; review verdicts are preserved; every other data key stays.
    Idempotent: an aligned row produces no write, so a second run is a
    no-op."""
    realigned = 0
    aligned = 0
    reviewed_kept = 0
    for row in rows:
        data = json.loads(row["data"]) if row["data"] else {}
        current = data.get("classification") or {}
        if current.get("method") != RULES_METHOD:
            continue  # legacy rows are the default mode's scope
        verdict = doc_class.classify(data.get("content") or "")
        drifted = (
            data.get("doc_class") != verdict["doc_class"]
            or current.get("confidence") != verdict["confidence"]
            or current.get("institution") != verdict["institution"]
            or current.get("period") != verdict["period"]
            or current.get("structure") != verdict["structure"]
        )
        if not drifted:
            aligned += 1
            continue
        review = current.get("review")
        if review is not None:
            reviewed_kept += 1
        old = (data.get("doc_class"), current.get("institution"),
               current.get("period"))
        new = (verdict["doc_class"], verdict["institution"],
               verdict["period"])
        data["doc_class"] = verdict["doc_class"]
        data["classification"] = _v2_stamp(verdict, now, review)
        realigned += 1
        print(f"  {row['uuid'][:8]}  {data.get('label', '?')[:44]}  "
              f"{'/'.join(str(v) for v in old)} -> "
              f"{'/'.join(str(v) for v in new)}")
        if dry:
            continue
        core.entity.update_data(row["uuid"], data)

    mode = "DRY" if dry else "WET"
    print(f"{mode} (realign): {realigned} artifact(s) "
          f"{'would be' if dry else 'were'} re-stamped; "
          f"{aligned} already aligned")
    print(f"review stamps preserved: {reviewed_kept}")
    if not dry and realigned:
        print("note: entity_fts re-indexed every updated artifact via the "
              "AU trigger — expect a catch-up delay on the search plane.")


def _arg_value(flag: str) -> str | None:
    """Value of a `--flag VALUE` argv option, else None (script uses raw
    argv — argparse would be a larger refactor than this needs)."""
    if flag not in sys.argv:
        return None
    i = sys.argv.index(flag)
    if i + 1 >= len(sys.argv):
        print(f"error: {flag} requires a value", file=sys.stderr)
        sys.exit(2)
    return sys.argv[i + 1]


def main() -> None:
    dry = "--dry" in sys.argv
    reclassify = "--reclassify" in sys.argv
    refresh = "--statements-refresh" in sys.argv
    payslips = "--payslips" in sys.argv
    payslips_unknown = "--payslips-unknown" in sys.argv
    realign = "--realign" in sys.argv
    only_uuid = _arg_value("--uuid")
    modes = [m for m, on in (
        ("--reclassify", reclassify), ("--statements-refresh", refresh),
        ("--payslips", payslips), ("--payslips-unknown", payslips_unknown),
        ("--realign", realign),
    ) if on]
    if len(modes) > 1:
        print("error: --reclassify, --statements-refresh, --payslips, "
              "--payslips-unknown and --realign are mutually exclusive",
              file=sys.stderr)
        sys.exit(2)
    if only_uuid and not refresh:
        print("error: --uuid is only supported with --statements-refresh",
              file=sys.stderr)
        sys.exit(2)
    stats: dict[str, int] = {}
    transitions: dict[str, int] = {}
    reviewed_kept = 0
    considered = 0
    now = datetime.now(timezone.utc).isoformat()  # noqa: UP017 — matches ingest_documents.py

    with get_core() as core:
        conn = core._conn
        rows = conn.execute(
            "SELECT uuid, data FROM entity WHERE type = 'Artifact' "
            "AND superseded_by IS NULL"
        ).fetchall()
        if refresh:
            _statements_refresh(rows, core, now, dry,
                                only_uuid=_arg_value("--uuid"))
            return
        if realign:
            _realign(rows, core, now, dry)
            return
        if payslips or payslips_unknown:
            _payslips_reclass(
                rows, core, now, dry,
                from_class="unknown" if payslips_unknown else "statement")
            return
        for row in rows:
            data = json.loads(row["data"]) if row["data"] else {}
            current = data.get("classification") or {}
            if current.get("method") == RULES_METHOD:
                continue  # idempotent: already on the current rules
            if not reclassify and data.get("doc_class"):
                continue
            verdict = doc_class.classify(data.get("content") or "")
            old = data.get("doc_class", "ABSENT")
            review = current.get("review")
            if review is not None:
                reviewed_kept += 1
            data["doc_class"] = verdict["doc_class"]
            data["classification"] = _v2_stamp(verdict, now, review)
            data.pop("category", None)  # C1: retired, was always "unknown"
            key = f"{old} -> {verdict['doc_class']}"
            transitions[key] = transitions.get(key, 0) + 1
            stats[verdict["doc_class"]] = stats.get(verdict["doc_class"], 0) + 1
            considered += 1
            if dry:
                continue
            core.entity.update_data(row["uuid"], data)

    mode = "DRY" if dry else "WET"
    scope = "reclassify-all" if reclassify else "fill-missing"
    print(f"{mode} ({scope}): {considered} artifact(s) "
          f"{'would be' if dry else 'were'} re-classified; "
          f"stats: {json.dumps(stats, sort_keys=True)}")
    print(f"review stamps preserved: {reviewed_kept}")
    for key, n in sorted(transitions.items(), key=lambda kv: -kv[1]):
        print(f"  {key}: {n}")
    if not dry and considered:
        print("note: entity_fts re-indexed every updated artifact via the "
              "AU trigger — expect a catch-up delay on the search plane.")


if __name__ == "__main__":
    main()
