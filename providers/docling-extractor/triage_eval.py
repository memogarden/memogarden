"""Triage eval runner (operator directive, 2026-11-30): run the content
checks over the live artifacts, mark failures for glm-ocr remediation,
and report the documents that fall through both extraction tiers.

Buckets, per LIVE Artifact with PDF provenance:
  fail      — one or more checks failed. Docling artifacts get stamped
              (classification.review verdict=remediate, by=triage-eval)
              and a remediation request minted (the same Message the
              flag/review endpoints mint) — with --apply only. glm-ocr
              artifacts are NEVER re-minted: their failures are the
              two-tier fall-through list (step 4, the instructive one).
  pass      — clean; eligible for agent verification (eval step 3).
  unchecked — no parseable transaction table (not failing; honest
              coverage).

Idempotent: an artifact with a pending remediation request (triggers ->
Message, no result_of outcome) or an existing remediate stamp is not
re-minted/re-stamped.

Report JSON: ~/.local/share/memogarden/triage-model/doc_checks_<ts>.json
Dry-run by default; --apply writes stamps + mints requests.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from system.core import get_core
from system.soil import (
    Fact,
    SystemRelation,
    current_day,
    generate_soil_uuid,
    get_soil,
    resolve_live,
)

from content_checks import is_uob_content, run_checks


def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else uuid


def uid_prefixed(uuid: str) -> str:
    return uuid if uuid.startswith("soil_") else f"soil_{uuid}"

PROTOCOL = "remediation.request.v1"
LANE = "triage"
ACTOR = "triage-eval"
ENGINE = "glm-ocr"
AUTO_MINT_MAX_TOTALS_DRIFT = 1.00  # cents-level drift is unsure, not damage


def _totals_drift(result: dict) -> float:
    """Largest |cumulative - total_row| among the totals failures."""
    drift = 0.0
    for c in result["checks"]["checks"]:
        if c["name"] != "totals":
            continue
        for f in c["failures"]:
            for a, b in zip(f.get("cumulative") or [], f.get("total_row") or []):
                drift = max(drift, abs(a - b))
    return drift


def disposition(result: dict) -> str:
    """mint  — auto-remediate: continuity break, the calibrated cosmetic
    classes, or a totals drift too large to be rounding (UOB content
    only — other issuers' layouts are unchecked territory: suspect).
    minor  — totals drift under the rounding bound: stay in the queue
    for agent verification (step 3).
    suspect — failure on a layout the checks were never calibrated for
    (non-UOB content): report only, never stamped."""
    failed = result["checks"]["failed"]
    if not failed:
        return "pass"
    if not is_uob_content(result.get("_content") or ""):
        return "suspect"
    structural = [f for f in failed
                  if not f.startswith("totals")]
    if structural:
        return "mint"
    return "mint" if _totals_drift(result) > AUTO_MINT_MAX_TOTALS_DRIFT \
        else "minor"


def has_pending_request(artifact_uuid: str) -> bool:
    """A triggers -> remediation Message with no result_of outcome yet —
    the graph is the completion state (the dispatcher's rule)."""
    plain = artifact_uuid[5:] if artifact_uuid.startswith("core_") else artifact_uuid
    with get_soil() as soil:
        conn = soil._get_connection()
        rels = conn.execute(
            "SELECT target FROM system_relation "
            "WHERE kind = 'triggers' AND source = ? AND target_type = 'item'",
            (plain,),
        ).fetchall()
        for rel in rels:
            t = rel["target"]
            tp = t[5:] if t.startswith("soil_") else t
            m = conn.execute(
                "SELECT metadata FROM item WHERE uuid IN (?, ?) AND _type = 'Message'",
                (tp, f"soil_{tp}"),
            ).fetchone()
            if m is None:
                continue
            meta = json.loads(m["metadata"]) if m["metadata"] else {}
            if meta.get("protocol") != PROTOCOL:
                continue
            answered = conn.execute(
                "SELECT 1 FROM system_relation WHERE kind = 'result_of' "
                "AND target IN (?, ?) LIMIT 1",
                (tp, f"soil_{tp}"),
            ).fetchone()
            if not answered:
                return True
    return False


def _mint_request(soil, art: dict, reason: str) -> str:
    """The remediation request — the api's _mint_remediation_request
    shape, SG-9 scopes by hand (provider lane never imports api code):
    the source File's labels copied onto the message, artifact labels
    as the fallback."""
    src = art["data"].get("source") or {}
    file_uuid = src.get("file_uuid")
    doc_uuid = src.get("document_uuid")
    body = {
        "action": "remediate",
        "artifact_uuid": f"core_{art['uuid']}",
        "document_uuid": doc_uuid,
        "file_uuid": file_uuid,
        "engine": ENGINE,
        "reason": reason,
    }
    metadata = {
        "protocol": PROTOCOL,
        "lane": LANE,
        "from": ACTOR,
        "derived_from": file_uuid,
    }
    # SG-9 by hand: the derived request is never more visible than its
    # source File; artifact scopes are the fallback. The File is read at
    # its LIVE generation (resolve_live): a relabel is a new superseding
    # version, so the operator's decision lives on the live row — the
    # request's pointer may reference a superseded version whose scopes
    # predate the decision (the 12-05 evening re-pollution class). A
    # file-less artifact (no source bytes) skips to the fallback — same
    # explicit refusal the api's flag route raises (artifacts.py).
    if file_uuid:
        live_uuid, _chain = resolve_live(soil, file_uuid)
        frow = soil._get_connection().execute(
            "SELECT metadata FROM item WHERE uuid IN (?, ?)",
            (uid_plain(live_uuid), uid_prefixed(live_uuid)),
        ).fetchone()
    else:
        frow = None
    fmeta = json.loads(frow["metadata"]) if frow and frow["metadata"] else {}
    scopes = [s for s in (fmeta.get("scopes") or []) if isinstance(s, str)]
    if not scopes:
        scopes = [s[5:] if s.startswith("core_") else s
                  for s in art["data"].get("scopes") or []
                  if isinstance(s, str)]
    if scopes:
        metadata["scopes"] = scopes
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    msg_uuid = soil.create_fact(Fact(
        uuid=generate_soil_uuid(),
        _type="Message",
        realized_at=now,
        canonical_at=now,
        data={
            "label": f"Remediation request — {art['data'].get('label') or 'artifact'}",
            "content_type": "application/json",
            "body": json.dumps(body, ensure_ascii=False),
            "sender": ACTOR,
        },
        metadata=metadata,
        integrity_hash=None,
        fidelity="full",
    ))
    soil.create_relation(SystemRelation(
        uuid=generate_soil_uuid(),
        kind="triggers",
        source=art["uuid"],  # entity uuid as stored
        source_type="entity",
        target=msg_uuid,
        target_type="item",
        created_at=current_day(),
    ))
    return msg_uuid


def evaluate(core) -> list[dict]:
    """Run the checks over every live artifact with PDF provenance."""
    out = []
    rows = core._conn.execute(
        """SELECT uuid, data, updated_at FROM entity
           WHERE type = 'Artifact' AND superseded_by IS NULL"""
    ).fetchall()
    for r in rows:
        d = json.loads(r["data"]) if r["data"] else {}
        src = d.get("source") or {}
        if not src.get("sha256"):
            continue  # captured notes etc. — never eval'd
        content = d.get("content") or ""
        checks = run_checks(content)
        out.append({
            "uuid": r["uuid"],
            "label": d.get("label"),
            "engine": (d.get("extraction") or {}).get("engine") or "docling",
            "doc_class": d.get("doc_class"),
            "verdict": ((d.get("classification") or {}).get("review") or {}).get("verdict"),
            "checks": checks,
            "_content": content,
            # the mint path's view of the artifact (source refs + scopes)
            "data": {"label": d.get("label"), "source": src,
                     "scopes": d.get("scopes") or []},
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true",
                    help="stamp docling failures + mint requests")
    args = ap.parse_args()

    with get_core() as core:
        results = evaluate(core)
        for r in results:
            r["bucket"] = disposition(r)
        passes = [r for r in results if r["bucket"] == "pass"]
        mint = [r for r in results if r["bucket"] == "mint"]
        minor = [r for r in results if r["bucket"] == "minor"]
        suspect = [r for r in results if r["bucket"] == "suspect"]
        docling_fails = [r for r in mint if r["engine"] != "glm-ocr"]
        glm_fails = [r for r in results
                     if r["engine"] == "glm-ocr" and r["bucket"] != "pass"]

        print(f"evaluated        : {len(results)}")
        print(f"pass             : {len(passes)}")
        print(f"mint (docling)   : {len(docling_fails)}  <- stamp + request on --apply")
        print(f"minor (queue)    : {len(minor)}  <- cents-level totals; agent verifies")
        print(f"suspect          : {len(suspect)}  <- uncalibrated layouts; report only")
        print(f"glm-ocr non-pass : {len(glm_fails)}  <- two-tier fall-throughs")

        for r in docling_fails:
            print(f"  [mint   ] {r['label']}: {', '.join(r['checks']['failed'])}")
        for r in minor:
            print(f"  [minor  ] {r['label']}: {', '.join(r['checks']['failed'])} "
                  f"(drift {_totals_drift(r):.2f})")
        for r in suspect:
            print(f"  [suspect] {r['label']}: {', '.join(r['checks']['failed'])}")
        for r in glm_fails:
            print(f"  [glm-ocr] {r['label']}: {', '.join(r['checks']['failed'])}")

        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        for r in results:
            r.pop("_content", None)  # keep the report lean
        report_path = Path.home() / \
            ".local/share/memogarden/triage-model" / f"doc_checks_{ts}.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({
            "generated": ts,
            "results": results,
        }, indent=1))
        print(f"report: {report_path}")

        if not args.apply:
            print("\n(dry run — pass --apply to stamp docling failures "
                  "+ mint requests)")
            return 0

        with get_soil() as soil:
            stamped = minted = skipped = 0
            for r in docling_fails:
                if r["verdict"] == "remediate" or has_pending_request(r["uuid"]):
                    skipped += 1
                    continue
                reason = "auto-checks: " + ", ".join(r["checks"]["failed"])
                _mint_request(soil, r, reason)
                row = core._conn.execute(
                    "SELECT data FROM entity WHERE uuid = ?", (r["uuid"],)
                ).fetchone()
                data = json.loads(row["data"]) if row["data"] else {}
                classification = data.get("classification") or {}
                classification["review"] = {
                    "verdict": "remediate",
                    "reason": reason,
                    "by": ACTOR,
                    "at": datetime.now(timezone.utc)
                        .isoformat(timespec="seconds").replace("+00:00", "Z"),
                }
                data["classification"] = classification
                core.entity.update_data(r["uuid"], data)
                stamped += 1
                minted += 1
            soil._get_connection().commit()
        print(f"\napplied: stamped+minted={stamped}, skipped={skipped} "
              "(already stamped or request pending)")
        return 0


if __name__ == "__main__":
    sys.exit(main())
