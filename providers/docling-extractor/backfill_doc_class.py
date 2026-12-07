"""One-shot backfill / migration: stamp every live Artifact with the
current doc_class rules.

Stage-2 v2 (register C1, amends A2 — provisional). Two modes:

  default      — classify artifacts LACKING a doc_class (the
                 classify-at-arrival path covers new ones); v2 stamp
                 shape, no `category` key.
  --reclassify — MIGRATION to v2: re-stamp every live artifact (v1
                 `mixed` retirement, `category` removal, structure/
                 institution/period tags). Existing
                 data.classification.review verdicts are PRESERVED —
                 content is unchanged, so a prior human review verdict
                 stays valid; everything else in the classification
                 block is recomputed.
  --dry        — report only, no writes.

Idempotent: artifacts already carrying classification.method matching
the current rules version are skipped in both modes — reruns are safe.

    python backfill_doc_class.py [--dry] [--reclassify]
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


def main() -> None:
    dry = "--dry" in sys.argv
    reclassify = "--reclassify" in sys.argv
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
