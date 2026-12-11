"""Backfill: remediation.request.v1 requests for the EXISTING vacuous
artifact groups (issue #29).

The drain seam (ingest_documents.make_artifact → remediation_requests)
auto-files GLM-OCR requests for NEW image-only scans; the current corpus
already holds vacuous groups — live Artifacts whose identical extracted
content carries ZERO alphanumeric characters — that dedupe_artifacts.py
excludes as ``vacuous_content_no_alnum`` (correctly: collapsing them
would merge DIFFERENT PDFs whose only common product is "no text").
Those scans sit unprocessed. This tool files the SAME remediation
request the drain seam and the api flag route mint, one per member, so
the existing memogarden-remediation-dispatch lane re-extracts each
through GLM-OCR; once real text exists, content-identity dedupe resumes
normally. No dedupe special-casing.

Grouping = the dedupe script's vacuous rule, hand-copied (SG-9 — the
provider lane never imports api code): LIVE Artifacts grouped by
content sha256; a group with >1 member whose members ALL carry zero
alphanumeric characters (HTML comments stripped — the exact
IMAGE_MARKER_RE / ALNUM_RE predicate in remediation_requests) is
vacuous. PDF provenance (data.source.sha256) gates the filing —
captured notes are not remediable.

Idempotent: a member with a LIVE —triggers→ remediation.request.v1
request is skipped (remediation_requests.find_live_request), so the
tool, the drain seam and the flag route converge on exactly one request
per artifact. Re-runs are no-ops.

Dry by default; --wet writes (one commit per request — the WAL writer
lock never spans the run). Run with the api venv and an explicit data
dir:

    MEMOGARDEN_DATA_DIR=<data-dir> PYTHONPATH=providers/docling-extractor \
        <api-venv>/bin/python providers/docling-extractor/backfill_vacuous_ocr.py [--wet]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys

from system.core import get_core
from system.soil import get_soil, resolve_live

import remediation_requests as rr
from ingest_documents import triage_scope_uuid
from remediation_requests import is_vacuous_content, uid_plain, uid_prefixed


def load_live_artifacts(core) -> list[dict]:
    """LIVE Artifact entities with their filing inputs (content, PDF
    provenance pointers). Scope-blind — artifact dedupe is global, and
    the vacuous scans span every doc_class."""
    rows = core._get_conn().execute(
        """SELECT uuid, data, created_at FROM entity
           WHERE type = 'Artifact' AND superseded_by IS NULL"""
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        d = json.loads(r["data"]) if r["data"] else {}
        src = d.get("source") or {}
        out.append({
            "uuid": r["uuid"],
            "created_at": r["created_at"],
            "label": d.get("label") or "",
            "content": d.get("content") or "",
            "sha256": src.get("sha256") or "",
            "file_uuid": src.get("file_uuid") or "",
            "document_uuid": src.get("document_uuid") or "",
        })
    return out


def vacuous_groups(artifacts: list[dict]) -> list[list[dict]]:
    """Content-identity groups (>1 live member) whose members ALL carry
    zero alphanumeric characters — the dedupe script's
    vacuous_content_no_alnum groups. Singleton vacuous artifacts are NOT
    groups (dedupe has nothing to say about them; they stay out of
    scope)."""
    by_content: dict[str, list[dict]] = {}
    for a in artifacts:
        content_hash = hashlib.sha256(
            a["content"].encode("utf-8")).hexdigest()
        by_content.setdefault(content_hash, []).append(a)
    return [g for h, g in sorted(by_content.items())
            if len(g) > 1 and all(is_vacuous_content(a["content"]) for a in g)]


def source_file_scopes(soil, file_uuid: str,
                       triage_uuid: str | None) -> tuple[list[str] | None, str] | None:
    """SG-9 scopes for the request off the source File's LIVE generation
    (resolve_live walk — a relabel is a new version and the operator's
    decision lives there; dispatch_remediation.load_attachment's rule).
    Returns (scopes, live_file_uuid), or None when the source File fact
    is missing (a dangling pointer — the dispatcher would only dead-letter
    it, so the backfill skips instead). scopes: verbatim when the File
    decided (an explicit [] is a real decision), [triage] fallback when
    the scopes key is missing, None when there is no decision and no
    triage scope (the key is omitted — unlock_messages' exact ladder)."""
    live_uuid, _chain = resolve_live(soil, file_uuid)
    row = soil._get_connection().execute(
        "SELECT metadata FROM item WHERE _type = 'File' AND uuid IN (?, ?)",
        (uid_plain(live_uuid), uid_prefixed(live_uuid)),
    ).fetchone()
    if row is None:
        return None
    meta = json.loads(row["metadata"] or "{}")
    if "scopes" in meta:
        return list(meta["scopes"]), live_uuid
    return ([triage_uuid] if triage_uuid else None), live_uuid


def file_one(soil, member: dict, triage_uuid: str | None) -> dict:
    """One member through the filing ladder. Returns an outcome line:
    {status: filed|exists|skipped, artifact, label, detail}."""
    art = f"core_{uid_plain(member['uuid'])}"
    if not member["file_uuid"] or not member["sha256"]:
        return {"status": "skipped", "artifact": art,
                "label": member["label"],
                "detail": "no PDF provenance (captured note?)"}
    try:
        resolved = source_file_scopes(soil, member["file_uuid"], triage_uuid)
    except Exception as e:  # noqa: BLE001 — one bad member must not stop the run
        return {"status": "skipped", "artifact": art, "label": member["label"],
                "detail": f"source resolution failed: {type(e).__name__}: {e}"}
    if resolved is None:
        return {"status": "skipped", "artifact": art, "label": member["label"],
                "detail": f"source File fact missing "
                          f"({uid_prefixed(member['file_uuid'])[:19]}…)"}
    scopes, _live_file = resolved
    req_uuid, created = rr.mint_remediation_request(
        soil,
        artifact_uuid=member["uuid"],
        document_uuid=member["document_uuid"] or None,
        file_uuid=member["file_uuid"],
        filename=member["label"],
        scopes=scopes,
    )
    soil._get_connection().commit()  # per request — never span the run
    verb = "filed" if created else "exists"
    return {"status": verb, "artifact": art, "label": member["label"],
            "detail": f"request {uid_prefixed(req_uuid)[:19]}…"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--wet", action="store_true",
                    help="write the requests (default: dry run)")
    args = ap.parse_args([] if argv is None else argv)

    with get_core() as core:
        groups = vacuous_groups(load_live_artifacts(core))
        triage = triage_scope_uuid(core)
        members = [a for g in groups for a in g]

    print(f"vacuous groups            : {len(groups)}")
    print(f"vacuous group members     : {len(members)}")
    for g in groups:
        content_hash = hashlib.sha256(g[0]["content"].encode("utf-8")).hexdigest()
        print(f"  GROUP {content_hash[:12]}… members={len(g)} "
              f"labels={sorted({a['label'] for a in g})}")

    if not args.wet:
        for a in members:
            prov = "pdf" if (a["sha256"] and a["file_uuid"]) else "NO-PROVENANCE"
            print(f"  WOULD FILE [{prov}] core_{uid_plain(a['uuid'])} "
                  f"label={a['label']!r} file={a['file_uuid'] or '-'} "
                  f"doc={a['document_uuid'] or '-'}")
        print(f"\n(dry run — {len(members)} request(s) would be filed; "
              "pass --wet to write)")
        return 0

    filed = exists = skipped = 0
    with get_soil() as soil:
        for a in members:
            outcome = file_one(soil, a, triage)
            print(f"  {outcome['status'].upper():7} {outcome['artifact']} "
                  f"label={outcome['label']!r} — {outcome['detail']}")
            if outcome["status"] == "filed":
                filed += 1
            elif outcome["status"] == "exists":
                exists += 1
            else:
                skipped += 1
    print(f"\n(wet) filed={filed} exists={exists} skipped={skipped} — "
          "the memogarden-remediation-dispatch lane picks these up on its "
          "next tick (~1-2 min/page through GLM-OCR)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
