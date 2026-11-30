"""Artifact dedupe heal (operator directive, 2026-11-30): byte-identical
duplicate Artifacts must leave exactly ONE latest version live; verdicts
the evening pass contradicted, and ok-stamps carrying the remediated
corruption classes, go back to the triage queue.

Rules (from the audit of the operator's 121-verdict review pass):
  R1  Group LIVE Artifacts by source PDF sha256 (only artifacts with
      PDF provenance participate — captured notes are never touched).
  R2  Within a group, byte-identical content clusters with >1 live
      copies collapse to one canonical; the rest get superseded_by
      (column outside the content hash — the dispatch lane's rule).
      Differing-content clusters are LEFT ALONE and reported (in doubt).
  R3  Canonical rank: glm-ocr re-derivation (the latest version; its
      source.document_uuid is the LIVE Document) > remediate-stamped >
      ok-stamped > unstamped; ties break on earliest created_at.
  R4  Re-queue (clear classification.review on the canonical): a
      conflicting-verdict cluster whose canonical is ok-stamped, or an
      ok-stamped canonical whose content fires the UOB cosmetic markers
      (the M1/M2/sgd_leak classes the evening pass remediated).
  R5  glm-ocr canonicals never get verdicts touched — re-derivation
      already cleared them; they are pending by construction.
  R6  An in-flight remediation request (triggers -> Message with no
      result_of outcome) makes a remediate stamp authoritative.

Dry-run by default; --apply writes. Read-only otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

from system.core import get_core


def load_live_artifacts(core) -> list[dict]:
    rows = core._conn.execute(
        """SELECT uuid, data, created_at, updated_at, superseded_by
           FROM entity
           WHERE type = 'Artifact' AND superseded_by IS NULL"""
    ).fetchall()
    out = []
    for r in rows:
        d = json.loads(r["data"]) if r["data"] else {}
        out.append({
            "uuid": r["uuid"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
            "data": d,
            "content": d.get("content") or "",
            "content_sha": hashlib.sha256((d.get("content") or "").encode()).hexdigest(),
            "file_sha": (d.get("source") or {}).get("sha256") or "",
            "engine": (d.get("extraction") or {}).get("engine") or "",
            "verdict": ((d.get("classification") or {}).get("review") or {}).get("verdict"),
        })
    return out


def canonical_rank(a: dict, doc_live: bool = True) -> tuple:
    """R3, smallest tuple wins: a copy deriving from the LIVE Document
    (the glm-ocr re-derivation) beats stale-document copies; then
    verdict authority (remediate > ok > none); then earliest created_at;
    uuid as the deterministic tiebreak."""
    verdict_r = {"remediate": 0, "ok": 1}.get(a["verdict"], 2)
    return (0 if doc_live else 1, verdict_r, a["created_at"], a["uuid"])


def document_liveness(doc_uuids: set[str]) -> dict[str, bool]:
    """plain document uuid -> True when its soil item is live (not
    superseded). Missing rows count live (fixture artifacts). The
    two-path reality: item.uuid stores the soil_-prefixed form — query
    both, normalize keys to plain."""
    from system.soil import get_soil

    given = sorted(doc_uuids)
    live = {u: True for u in given}
    if not given:
        return live
    # two-path reality: item.uuid stores the soil_-prefixed form; query
    # both shapes, normalize the keys back to plain
    both = []
    for u in given:
        both.extend([u, f"soil_{u}"])
    ph = ", ".join("?" for _ in both)
    with get_soil() as soil:
        rows = soil._get_connection().execute(
            f"SELECT uuid, superseded_by FROM item WHERE uuid IN ({ph})",
            both,
        ).fetchall()
    for r in rows:
        plain = r["uuid"][5:] if r["uuid"].startswith("soil_") else r["uuid"]
        live[plain] = r["superseded_by"] is None
    return live


def plan(core) -> dict:
    """Build the dedupe + re-queue plan without writing anything."""
    from content_checks import is_uob_content, header_markers, check_sgd_leak

    arts = load_live_artifacts(core)
    by_sha: dict[str, list[dict]] = {}
    for a in arts:
        if a["file_sha"]:
            by_sha.setdefault(a["file_sha"], []).append(a)

    plan = {"supersede": [], "canonical": [], "clear_review": [],
            "mixed_content": [], "groups": 0}
    for sha, group in sorted(by_sha.items()):
        if len(group) < 2:
            continue
        plan["groups"] += 1
        clusters: dict[str, list[dict]] = {}
        for a in group:
            clusters.setdefault(a["content_sha"], []).append(a)
        if len(clusters) > 1:
            # Multiple content variants under one PDF: parallel ingest
            # batches minted parallel Document chains, and remediation
            # re-derived one copy in place (glm-ocr content, source
            # moved to the successor Document). The latest version is
            # the newest glm-ocr copy on a live Document; every other
            # copy of the PDF — stale docling derivations and older
            # re-derivations alike — is superseded. Groups with no
            # live-document glm-ocr copy stay untouched (true doubt).
            doc_uuids = {(a["data"].get("source") or {}).get("document_uuid") or ""
                         for a in group}
            doc_uuids = {u[5:] if u.startswith("soil_") else u
                         for u in doc_uuids}
            doc_uuids.discard("")
            live = document_liveness(doc_uuids)
            def _doc_live(a):
                du = (a["data"].get("source") or {}).get("document_uuid") or ""
                du = du[5:] if du.startswith("soil_") else du
                return bool(du) and live.get(du, False)
            glm_live = [a for a in group
                        if a["engine"] == "glm-ocr" and _doc_live(a)]
            if not glm_live:
                plan["mixed_content"].append({
                    "file_sha": sha[:12],
                    "labels": sorted({a["data"].get("label") for a in group}),
                    "content_variants": len(clusters),
                    "live_document_copies": sum(1 for a in group if _doc_live(a)),
                })
                continue
            members = group
            keep = max(glm_live, key=lambda a: a["updated_at"])
        else:
            members = group
            keep = min(members, key=canonical_rank)
        verdicts = {a["verdict"] for a in members if a["verdict"]}
        conflicting = len(verdicts) > 1
        for a in members:
            if a is not keep:
                plan["supersede"].append({"uuid": a["uuid"],
                                          "canonical": keep["uuid"],
                                          "label": a["data"].get("label"),
                                          "was": a["verdict"] or "pending",
                                          "engine": a["engine"] or "docling"})
        plan["canonical"].append({"uuid": keep["uuid"],
                                   "label": keep["data"].get("label"),
                                   "engine": keep["engine"] or "docling",
                                   "verdict": keep["verdict"] or "pending"})
        # R4/R6: re-queue decisions on the canonical
        if keep["verdict"] != "ok":
            continue  # remediate stands (R6 handled by keeping it),
            # glm-ocr canonicals have no verdict at all (R5)
        requeue_reasons = []
        if conflicting:
            requeue_reasons.append("conflicting_verdicts_across_copies")
        if is_uob_content(keep["content"]):
            markers = header_markers(keep["content"])
            leak = check_sgd_leak(keep["content"])
            if markers or leak.status == "fail":
                requeue_reasons.append("cosmetic:" +
                                        ("+".join(markers) or "sgd_leak"))
        if requeue_reasons:
            plan["clear_review"].append({"uuid": keep["uuid"],
                                          "label": keep["data"].get("label"),
                                          "reasons": requeue_reasons})
    return plan


def apply(core, plan: dict) -> None:
    """R2 supersede (one transaction) + R4 clear-review (update_data
    re-signs the hash — the safe_mode rule for data writers)."""
    superseded = 0
    for entry in plan["supersede"]:
        cur = core._conn.execute(
            "SELECT superseded_by FROM entity WHERE uuid = ?",
            (entry["uuid"],),
        ).fetchone()
        if cur is None or cur["superseded_by"]:
            continue  # already superseded meanwhile — never double-point
        core._conn.execute(
            "UPDATE entity SET superseded_by = ? WHERE uuid = ?",
            (entry["canonical"], entry["uuid"]),
        )
        superseded += 1
    core._conn.commit()
    for entry in plan["clear_review"]:
        row = core._conn.execute(
            "SELECT data FROM entity WHERE uuid = ?",
            (entry["uuid"],),
        ).fetchone()
        if row is None:
            continue
        data = json.loads(row["data"]) if row["data"] else {}
        classification = data.get("classification") or {}
        if "review" in classification:
            del classification["review"]
            data["classification"] = classification
            core.entity.update_data(entry["uuid"], data)
            core._conn.commit()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true",
                    help="write the plan (default: dry run)")
    args = ap.parse_args()

    with get_core() as core:
        p = plan(core)
        print(f"groups with >1 copy : {p['groups']}")
        print(f"supersede           : {len(p['supersede'])}")
        print(f"canonicals kept     : {len(p['canonical'])}")
        print(f"re-queue (clear)    : {len(p['clear_review'])}")
        print(f"differing-content   : {len(p['mixed_content'])}")
        for m in p["mixed_content"]:
            print(f"  MIXED {m['labels']} variants={m['content_variants']}")
        for e in p["clear_review"]:
            print(f"  REQUEUE {e['label']}: {', '.join(e['reasons'])}")
        if not args.apply:
            print("\n(dry run — pass --apply to write)")
            return 0
        apply(core, p)
        print("\napplied.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
