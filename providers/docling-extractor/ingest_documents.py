"""memogarden-docling trial ingest — /home/kureshii/Documents into MemoGarden.

The MemoGarden-aware half of the docling pipeline (the worker daemon in
memogarden-docling/ is content-agnostic). Idempotent by sha256; designed
to run every minute under a systemd timer and to catch up after downtime.

Ingest-time content dedupe (issue #21, 2026-12-01): keyed on the content
sha256, BEFORE anything is minted — a live Document+Artifact chain (any
fact version) for the sha makes the file a DUP (moved to the mirror,
nothing minted — never a parallel chain); facts that exist only as
superseded history make it a DUP too (CSS20: history is not a mint
queue); a live fact without a chain is the heal; otherwise the fact is
minted. make_artifact re-checks the sha guard so every path (fresh,
heal, idle-large) is covered, and the uuid guards match both prefix
forms (the two-path reality).

Two-phase scheduler (operator directive 2026-11-26: large documents are
deferred so they cannot clog the pipeline, and ingested during idle
periods; new documents always go first):

  Phase 1 (fresh)   — new PDFs in the watch root: sha256 → AttachmentStore
                      copy → `File` fact (renamed from Attachment 2026-11-30) (Triage, trial phase) → move
                      to the `ingested/` mirror → convert if small. Large
                      files (> DOCLING_MAX_PAGES) get their fact + mirror
                      slot and are DEFERRED.
  Phase 2 (heal)    — small facts whose Artifact is missing (crash/
                      worker-outage recovery): the STORE copy is what
                      converts, so the original file's position is
                      irrelevant.
  Phase 3 (idle)    — LARGE facts, converted back-to-back, but between any
                      two conversions the watch root is re-checked; if new
                      documents arrived, large-doc work PAUSES (deferred to
                      the next tick) so new documents never queue behind a
                      monster. The client timeout for a large conversion
                      scales with its page count so it can complete.

`File` fact (renamed from Attachment 2026-11-30) shape mirrors the gmail facts (filename, mime_type,
size, sha256, title, content_path) with metadata.provider="docling",
metadata.source="documents_watch", metadata.scopes=[Triage] (trial phase —
unclassified content, operator decision 2026-11-26).

`Artifact` entity: label/content/content_type per schema, data.scopes=
the source File's current scope labels (SG-9 inheritance, Triage
fallback — file_scopes_or_triage), data.source={file_uuid, sha256,
origin_path} (the linkage:
artifact -> fact; reverse lookups query
json_extract(data,'$.source.file_uuid')), data.doc_class +
data.classification={method, confidence, evidence, structure,
institution, period} per doc_class v2 (register C1 — item metadata;
scopes stay the task/policy plane), data.extraction={engine, version,
seconds, pages, truncated}.

canonical_at = the source file's mtime (documents have a real user time);
realized_at = now. Failures keep their fact and mirror slot and are
logged — retryable by hand; nothing is silently lost.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from system.core import get_core
from system.soil import Fact, generate_soil_uuid, get_soil
from system.soil.database import create_email_item

import doc_class
import row_extractor

HOME = Path.home()
WATCH_DIR = Path(os.environ.get("DOCLING_WATCH_DIR", HOME / "Documents"))
DONE_DIR = Path(os.environ.get("DOCLING_DONE_DIR", WATCH_DIR / "ingested"))
SOCK = Path(
    os.environ.get(
        "DOCLING_SOCK",
        os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        + "/memogarden-docling/docling.sock",
    )
)
STORE_ROOT = Path(
    os.environ.get(
        "MEMOGARDEN_ATTACHMENT_STORE", HOME / ".local/share/memogarden/attachments"
    )
)
LOCK_FILE = HOME / ".local/share/memogarden/docling/ingest.lock"
MAX_CONTENT_CHARS = int(os.environ.get("DOCLING_MAX_CONTENT_CHARS", "400000"))
MAX_SINGLE_FILE_BYTES = 100 * 1024 * 1024
MAX_PAGES = int(os.environ.get("DOCLING_MAX_PAGES", "150"))
SMALL_TIMEOUT_S = int(os.environ.get("DOCLING_SOCK_TIMEOUT_S", "1800"))
LARGE_S_PER_PAGE = int(os.environ.get("DOCLING_LARGE_S_PER_PAGE", "90"))
# Stage-2: the document-mint backfill (legacy artifacts without a
# Document fact) runs only in idle tail, under a per-tick wall budget.
DOCUMENT_BACKFILL_BUDGET_S = int(
    os.environ.get("DOCLING_DOCUMENT_BACKFILL_BUDGET_S", "480")
)

OK, FAILED, DEFERRED, DUP = "ok", "failed", "deferred", "dup"


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[docling-ingest {ts}] {msg}", flush=True)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def page_count(pdf_path: Path) -> int | None:
    try:
        out = subprocess.run(
            ["pdfinfo", str(pdf_path)], capture_output=True, text=True, timeout=30
        ).stdout
        for line in out.splitlines():
            if line.startswith("Pages:"):
                return int(line.split()[-1])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return None


def pending_new_pdfs() -> list[Path]:
    return sorted(
        p for p in WATCH_DIR.rglob("*.pdf")
        if p.is_file() and DONE_DIR not in p.parents
    )


def triage_scope_uuid(core) -> str | None:
    row = core._get_conn().execute(
        """SELECT uuid FROM entity
           WHERE type = 'Scope' AND superseded_by IS NULL
             AND json_extract(data, '$.label') = 'Triage / Untrusted'"""
    ).fetchone()
    return row["uuid"] if row else None


def file_scopes_or_triage(soil, file_uuid: str, triage: str | None) -> list[str]:
    """SG-9 inheritance for the derived planes: a Document/Artifact is
    born with its source File's CURRENT scope labels — never more visible
    than its source (the remediation lane already does this by hand,
    dispatch_remediation.py). An explicit ``[]`` is a REAL decision (the
    operator's unclassified/noise ruling, mirrored from the api's
    ``_apply_scope_policy`` fix 8968d6f and the api#94 series semantics)
    and inherits verbatim — it must not bounce back to Triage. Falls back
    to Triage only when the source File has NO scopes key at all
    (truly undecided; new files still ingest as Triage, operator decision
    2026-11-26). The D8 console cascade (memogarden-api feat/document-
    chain-rescope) covers chains decided after the fact.
    """
    row = soil._get_connection().execute(
        "SELECT metadata FROM item WHERE _type = 'File' AND uuid = ?",
        (file_uuid,),
    ).fetchone()
    if row is not None:
        scopes = json.loads(row["metadata"] or "{}").get("scopes")
        if isinstance(scopes, list):
            return list(scopes)
    return [triage] if triage else []


def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else uuid


def uid_prefixed(uuid: str) -> str:
    return uuid if uuid.startswith("soil_") else f"soil_{uuid}"


from utils.scope import normalized_scope_set as _normalized_scope_set


def fact_exists_for_sha(
    soil, sha: str, scopes: list[str] | None = None
) -> str | None:
    """The LIVE File fact for a content sha256 across all providers, scoped to
    `scopes` when given (memogarden#23 within-scope / Triage dedupe + issue #21
    guard audit: never hand back a superseded fact). Superseded facts are
    history: see file_fact_history_exists."""
    rows = soil._get_connection().execute(
        """SELECT uuid, json_extract(metadata, '$.scopes') AS scopes
           FROM item
           WHERE _type = 'File'
             AND superseded_by IS NULL
             AND json_extract(data, '$.sha256') = ?
           ORDER BY realized_at DESC""",
        (sha,),
    ).fetchall()
    if scopes is None:
        return rows[0]["uuid"] if rows else None
    target = _normalized_scope_set(scopes)
    for row in rows:
        if _normalized_scope_set(row["scopes"]) == target:
            return row["uuid"]
    return None


def file_fact_history_exists(
    soil, sha: str, scopes: list[str] | None = None
) -> bool:
    """Facts exist for this sha (within `scopes` when given) but ALL are
    superseded (amend versions, deliberate chain supersedes): CSS20 — history
    is not a mint queue, a reappearing file must not re-ingest."""
    rows = soil._get_connection().execute(
        """SELECT json_extract(metadata, '$.scopes') AS scopes
           FROM item
           WHERE _type = 'File'
             AND superseded_by IS NOT NULL
             AND json_extract(data, '$.sha256') = ?""",
        (sha,),
    ).fetchall()
    if scopes is None:
        return bool(rows)
    target = _normalized_scope_set(scopes)
    return any(_normalized_scope_set(r["scopes"]) == target for r in rows)


def live_chain_for_sha(
    core, sha: str, scopes: list[str] | None = None
) -> str | None:
    """THE content dedupe guard (issue #21 + memogarden#23): a live Artifact
    whose source PDF sha256 == sha (within `scopes` when given). Stops
    parallel-chain minting within the same scope while allowing separate
    scopes to hold their own Artifact chains."""
    rows = core._get_conn().execute(
        """SELECT uuid, json_extract(data, '$.scopes') AS scopes
           FROM entity
           WHERE type = 'Artifact' AND superseded_by IS NULL
             AND json_extract(data, '$.source.sha256') = ?
           ORDER BY created_at""",
        (sha,),
    ).fetchall()
    if scopes is None:
        return rows[0]["uuid"] if rows else None
    target = _normalized_scope_set(scopes)
    for row in rows:
        if _normalized_scope_set(row["scopes"]) == target:
            return row["uuid"]
    return None


def worker_convert(pdf_path: Path, timeout_s: int) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout_s)
        s.connect(str(SOCK))
        s.sendall((json.dumps({"path": str(pdf_path)}) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(1 << 20)
            if not chunk:
                raise RuntimeError("worker closed the connection mid-response")
            buf += chunk
    return json.loads(buf.decode())


def store_copy(src: Path, sha: str) -> Path:
    dest = STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    return dest


def mirror_move(src: Path, rel: Path) -> Path:
    dest = DONE_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        stem, suffix = dest.stem, dest.suffix
        n = 1
        while dest.exists():
            dest = dest.with_name(f"{stem}-{n}{suffix}")
            n += 1
    shutil.move(str(src), str(dest))
    return dest


def make_document_fact(soil, resp: dict, file_uuid: str, filename: str,
                       sha: str, canonical_at: str, triage: str,
                       source: str = "documents_watch") -> tuple[str, str, int]:
    """Capture the engine's structured output as a Document fact.

    The DoclingDocument JSON bytes go into the content-addressed store
    (sha-bound, like the source PDF); the fact is the hash-bound record —
    mirroring the Attachment pattern (now File) keeps multi-megabyte engine payloads
    out of item.data (and out of the full-text index). Generic fields on
    data (format/content_type/pages); docling-specific detail lives in
    metadata, per the operator's type ruling. Scope: inherited from the
    source File's current labels (SG-9), Triage fallback.

    Returns (document_fact_uuid, json_store_path, json_size).
    """
    payload = json.dumps(resp.get("document") or {}, ensure_ascii=False)
    payload_bytes = payload.encode("utf-8")
    dsha = hashlib.sha256(payload_bytes).hexdigest()
    dest = STORE_ROOT / dsha[0:2] / dsha[2:4] / f"{dsha}.json"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload_bytes)
    rel_content_path = f"{dsha[0:2]}/{dsha[2:4]}/{dsha}.json"
    # Idempotency: a crash between fact-mint and artifact-link must not
    # double-mint on retry — one LIVE docling Document per source file.
    # Two-path match (issue #21 guard audit): soil uuids travel prefixed
    # and plain; a single-form match silently misses and re-mints.
    existing = soil._get_connection().execute(
        """SELECT uuid FROM item
           WHERE _type = 'Document' AND superseded_by IS NULL
             AND json_extract(metadata, '$.derived_from') IN (?, ?)
             AND json_extract(metadata, '$.engine') = 'docling'""",
        (uid_plain(file_uuid), uid_prefixed(file_uuid)),
    ).fetchone()
    if existing is not None:
        return existing["uuid"], dest, len(payload_bytes)
    uuid = generate_soil_uuid()
    soil.create_fact(Fact(
        uuid=uuid,
        _type="Document",
        realized_at=datetime.now(timezone.utc).isoformat(),
        canonical_at=canonical_at,
        data={
            "label": f"{filename}.docling.json",
            "content_type": "application/json",
            "format": "docling_document",
            "sha256": dsha,
            "content_path": rel_content_path,
            "size": len(payload_bytes),
            "pages": resp.get("pages"),
        },
        metadata={
            "provider": "docling-extractor",
            "source": source,
            "derived_from": file_uuid,
            "engine": (resp.get("engine") or {}).get("name") or "docling",
            "engine_version": (resp.get("engine") or {}).get("version") or "",
            "scopes": file_scopes_or_triage(soil, file_uuid, triage),
        },
        integrity_hash=None,
        fidelity="full",
    ))
    return uuid, dest, len(payload_bytes)


def link_artifact_to_document(artifact_uuid: str, document_uuid: str) -> None:
    """Point a legacy artifact's source at its minted Document (the file
    provenance fields stay). update_data re-chains the hash."""
    with get_core() as core:
        entity = core.entity.get_by_id(artifact_uuid)
    data = entity.get("data") or {}
    source = data.get("source") or {}
    source["document_uuid"] = document_uuid
    data["source"] = source
    with get_core() as core:
        core.entity.update_data(artifact_uuid, data)


def missing_documents() -> list[dict]:
    """Legacy artifacts whose source predates Document capture: live
    Artifacts with a source attachment but no source.document_uuid,
    joined with their fact's store path and file metadata."""
    with get_core() as core:
        pending = core._get_conn().execute(
            """SELECT uuid AS artifact_uuid,
                      json_extract(data, '$.source.file_uuid') AS att
               FROM entity
               WHERE type = 'Artifact' AND superseded_by IS NULL
                 AND json_extract(data, '$.source.file_uuid') IS NOT NULL
                 AND json_extract(data, '$.source.document_uuid') IS NULL"""
        ).fetchall()
        pending_atts = {r["att"] for r in pending}
    out: list[dict] = []
    if not pending_atts:
        return out
    with get_soil() as soil:
        facts = soil._get_connection().execute(
            """SELECT uuid AS file_uuid,
                      json_extract(data, '$.sha256') AS sha,
                      json_extract(data, '$.filename') AS filename,
                      json_extract(data, '$.content_path') AS content_path,
                      json_extract(metadata, '$.origin_path') AS origin_path,
                      canonical_at
               FROM item
               WHERE _type = 'File'
                 AND json_extract(metadata, '$.source') = 'documents_watch'"""
        ).fetchall()
    by_uuid = {r["file_uuid"]: dict(r) for r in facts}
    for att in sorted(pending_atts):
        f = by_uuid.get(att)
        if not f:
            log(f"DOC-BACKFILL-SKIP {att[:13]} — source attachment not found")
            continue
        store_path = STORE_ROOT / f["content_path"]
        if not store_path.exists():
            log(f"DOC-BACKFILL-SKIP {f['filename']} — store copy missing")
            continue
        f["store_path"] = store_path
        f["file_uuid"] = att
        out.append(f)
    return out


def _artifact_uuid_for_attachment(core, att: str) -> str | None:
    row = core._get_conn().execute(
        """SELECT uuid FROM entity
           WHERE type = 'Artifact' AND superseded_by IS NULL
             AND json_extract(data, '$.source.file_uuid') = ?""",
        (att,),
    ).fetchone()
    return row["uuid"] if row else None


def make_artifact(store_path: Path, fact_uuid: str, sha: str, rel: str,
                  filename: str, triage: str, large: bool = False,
                  canonical_at: str | None = None,
                  source: str = "documents_watch") -> tuple[str, str]:
    """Convert via the worker; capture the engine output as a Document
    fact; create the Core Artifact derived from that Document.

    Returns (OK | FAILED | DEFERRED | DUP, detail). DEFERRED = the
    document is over the page cap and this call is not an idle-phase
    slot — it does not touch the worker, so it can never clog the
    pipeline. DUP = a live chain already covers this sha256 (issue #21
    ingest-time content dedupe): skipped without touching the worker,
    the mint being the bug this guard exists to stop.
    """
    with get_soil() as soil:
        inherit_scopes = file_scopes_or_triage(soil, fact_uuid, triage)
    with get_core() as core:
        covering = live_chain_for_sha(core, sha, scopes=inherit_scopes)
    if covering:
        return DUP, (f"live chain {covering[:13]}… already covers sha "
                     f"{sha[:12]}… — skipped")
    pages = page_count(store_path)
    if pages is not None and pages > MAX_PAGES and not large:
        return DEFERRED, f"{pages} pages > cap {MAX_PAGES} — deferred to idle"
    timeout_s = SMALL_TIMEOUT_S
    if large:
        # scale with page count so a monster conversion can complete
        timeout_s = max(SMALL_TIMEOUT_S, pages * LARGE_S_PER_PAGE + 600)
    try:
        resp = worker_convert(store_path, timeout_s)
    except (OSError, RuntimeError, ValueError) as e:
        return FAILED, f"worker unreachable: {e}"
    if resp.get("status") != "ok":
        return FAILED, f"convert failed: {str(resp.get('error', '?'))[:160]}"

    canonical = canonical_at or datetime.now(timezone.utc).isoformat()
    with get_soil() as soil:
        document_uuid, _doc_path, _doc_size = make_document_fact(
            soil, resp, fact_uuid, filename, sha, canonical, triage,
            source=source,
        )

    content = resp["markdown"]
    truncated = len(content) > MAX_CONTENT_CHARS
    if truncated:
        content = content[:MAX_CONTENT_CHARS]
    # Stage-2 v2 (register C1, amends A2 — provisional): content-only
    # species rules at the extraction seam — filenames are never a
    # signal; unknown stays in Triage (D11). Species +
    # structure/institution/period tags ride along as item metadata; no
    # `mixed` value — composition lives in classification.structure.
    verdict = doc_class.classify(content)
    artifact_data = {
        "label": filename,
        "content": content,
        "content_type": "text/markdown",
        "scopes": inherit_scopes,
        "source": {"document_uuid": document_uuid,
                   "file_uuid": fact_uuid, "sha256": sha,
                   "origin_path": rel},
        "doc_class": verdict["doc_class"],
        "classification": {
            "method": "rules-v2",
            "confidence": verdict["confidence"],
            "evidence": verdict["evidence"],
            "structure": verdict["structure"],
            "institution": verdict["institution"],
            "period": verdict["period"],
            "classified_at": datetime.now(timezone.utc).isoformat(),
        },
        "extraction": {
            "engine": resp["engine"]["name"],
            "version": resp["engine"]["version"],
            "seconds": resp["seconds"],
            "pages": resp["pages"],
            "truncated": truncated,
        },
    }
    if verdict["doc_class"] == "statement" and resp.get("document"):
        artifact_data["tables"] = row_extractor.extract_tables(
            resp["document"],
            period=verdict.get("period"),
            institution=verdict.get("institution"),
        )
    with get_core() as core:
        artifact_uuid = core.entity.create(entity_type="Artifact",
                                           data=artifact_data)
        core._get_conn().commit()
    return OK, f"{artifact_uuid} ({resp['pages']}p, {resp['seconds']}s)"


def ingest_new_file(src: Path, triage: str) -> tuple[str, str | None, str, Path]:
    """Fresh-file path: content-dedupe gate, then fact + mirror, then
    convert if small (via make_artifact from the caller).

    The gate (issue #21, keyed on content sha256):
      - a live chain covers the sha → DUP; the file still leaves the
        watch dir (a DUP left in place refires every minute) but nothing
        is minted — never a parallel chain;
      - only superseded facts exist for the sha → DUP too (CSS20:
        history is not a mint queue);
      - a live fact without a chain → reuse it (that is the heal);
      - nothing → mint the fact.

    Returns (status, fact_uuid, sha, rel). status is OK (fact minted or
    reused) or DUP (nothing to do — fact_uuid is the covering live fact
    when one exists, else None).
    """
    rel = src.relative_to(WATCH_DIR)
    sha = sha256_of(src)
    canonical_at = datetime.fromtimestamp(
        src.stat().st_mtime, tz=timezone.utc
    ).isoformat()

    target_scopes = [triage]
    with get_soil() as soil:
        fact_uuid = fact_exists_for_sha(soil, sha, scopes=target_scopes)
        history = fact_uuid is None and file_fact_history_exists(
            soil, sha, scopes=target_scopes
        )
    if fact_uuid is None and history:
        mirror_move(src, rel)
        log(f"DUP(history) {rel} — superseded chain holds sha {sha[:12]}…; "
            "not re-ingesting (CSS20)")
        return DUP, None, sha, rel
    with get_core() as core:
        covering = live_chain_for_sha(core, sha, scopes=target_scopes)
    if covering:
        mirror_move(src, rel)
        log(f"DUP {rel} — live chain {covering[:13]}… covers sha "
            f"{sha[:12]}… — skipped")
        return DUP, fact_uuid, sha, rel

    if not fact_uuid:
        with get_soil() as soil:
            fact = create_email_item(
                _type="File",
                realized_at=datetime.now(timezone.utc).isoformat(),
                canonical_at=canonical_at,
                fidelity="full",
                data={
                    "filename": src.name,
                    "mime_type": "application/pdf",
                    "size": src.stat().st_size,
                    "sha256": sha,
                    "title": src.stem,
                    "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf",
                },
                metadata={
                    "provider": "docling",
                    "source": "documents_watch",
                    "storage_root": str(STORE_ROOT),
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "origin_path": str(rel),
                    "scopes": [triage],
                },
            )
            soil.create_fact(fact)
            fact_uuid = fact.uuid
    store_copy(src, sha)
    mirror_move(src, rel)
    return OK, fact_uuid, sha, rel


def resolve_drain_sources(cli_sources: str | None = None,
                          drain_downloads: bool = False) -> tuple[str, ...]:
    """Resolve optional extra Soil `File` metadata.source values to drain into
    Docling alongside `documents_watch`.

    Default OFF (empty tuple): set `DOCLING_DRAIN_SOURCES` (comma-separated,
    e.g. `browser_session` or `*`) or pass `--drain-downloads` /
    `--drain-sources` to switch on.
    """
    raw_parts: list[str] = []
    env_val = os.environ.get("DOCLING_DRAIN_SOURCES", "")
    if env_val:
        raw_parts.extend(env_val.split(","))
    if cli_sources:
        raw_parts.extend(cli_sources.split(","))
    if drain_downloads:
        raw_parts.append("browser_session")

    out: list[str] = []
    for part in raw_parts:
        s = part.strip()
        if not s or s == "documents_watch":
            continue
        if s == "*":
            return ("*",)
        if s not in out:
            out.append(s)
    return tuple(out)


def missing_artifacts(
    extra_sources: tuple[str, ...] = (),
) -> tuple[list[dict], list[dict]]:
    """Live File facts without a live Artifact, split by page cap.

    Always includes `documents_watch` (heal/idle); when `extra_sources` is
    non-empty (via DOCLING_DRAIN_SOURCES / --drain-downloads / --drain-sources),
    also picks up live PDF `File` facts from those Soil sources (or `*` for
    any source). Superseded Files are history — healing them re-mints
    duplicates (the 2026-11-30 CSS20 lesson)."""
    if not extra_sources:
        where_source = "json_extract(metadata, '$.source') = 'documents_watch'"
        params: tuple = ()
    elif "*" in extra_sources:
        where_source = (
            "(json_extract(metadata, '$.source') = 'documents_watch' "
            "OR lower(COALESCE(json_extract(data, '$.mime_type'), '')) = 'application/pdf')"
        )
        params = ()
    else:
        placeholders = ", ".join("?" for _ in extra_sources)
        where_source = (
            "(json_extract(metadata, '$.source') = 'documents_watch' "
            f"OR (json_extract(metadata, '$.source') IN ({placeholders}) "
            "AND lower(COALESCE(json_extract(data, '$.mime_type'), '')) = 'application/pdf'))"
        )
        params = tuple(extra_sources)

    with get_soil() as soil:
        facts = soil._get_connection().execute(
            f"""SELECT uuid,
                       canonical_at,
                       json_extract(data, '$.sha256') AS sha,
                       json_extract(data, '$.filename') AS filename,
                       json_extract(data, '$.content_path') AS content_path,
                       json_extract(metadata, '$.origin_path') AS origin_path,
                       json_extract(metadata, '$.source') AS source,
                       json_extract(metadata, '$.scopes') AS scopes
                FROM item
                WHERE _type = 'File'
                  AND superseded_by IS NULL
                  AND json_extract(data, '$.content_path') IS NOT NULL
                  AND json_extract(data, '$.sha256') IS NOT NULL
                  AND {where_source}
                ORDER BY realized_at ASC""",
            params,
        ).fetchall()
        supersede_edges = soil._get_connection().execute(
            """SELECT a.uuid AS prev_uuid,
                      a.superseded_by AS next_uuid,
                      json_extract(a.data, '$.sha256') AS prev_sha,
                      json_extract(b.data, '$.sha256') AS next_sha
               FROM item a
               JOIN item b ON b.uuid = a.superseded_by
               WHERE a._type = 'File'
                 AND a.superseded_by IS NOT NULL
                 AND b._type = 'File'"""
        ).fetchall()
    with get_core() as core:
        triage = triage_scope_uuid(core)
        # Two-path normalization (issue #21 guard audit): compare PLAIN
        # forms on both sides — a plain-form pointer in stored data would
        # silently miss a prefixed fact uuid and re-list the fact as
        # missing (re-minting via the heal). Also check covered sha256s
        # within the same effective scope set (memogarden#23) so
        # cross-source duplicates don't refire while separate scopes can
        # each hold their own Artifact chain.
        art_rows = core._get_conn().execute(
            """SELECT json_extract(data, '$.source.file_uuid') AS uuid,
                      json_extract(data, '$.source.sha256') AS sha,
                      json_extract(data, '$.scopes') AS scopes
               FROM entity
               WHERE type = 'Artifact' AND superseded_by IS NULL"""
        ).fetchall()
        have_uuids = {uid_plain(r["uuid"]) for r in art_rows if r["uuid"]}
        # Propagate coverage forward along File supersede chains (CSS20):
        # if a predecessor File fact already has a live Artifact, its
        # amended successor with the SAME content sha256 is covered even if
        # its scopes changed.
        forward: dict[str, list[str]] = {}
        for edge in supersede_edges:
            if edge["prev_sha"] and edge["prev_sha"] == edge["next_sha"]:
                forward.setdefault(uid_plain(edge["prev_uuid"]), []).append(
                    uid_plain(edge["next_uuid"])
                )
        frontier = list(have_uuids)
        while frontier:
            cur = frontier.pop()
            for nxt in forward.get(cur, ()):
                if nxt not in have_uuids:
                    have_uuids.add(nxt)
                    frontier.append(nxt)
        have_shas = {
            (r["sha"], _normalized_scope_set(r["scopes"]))
            for r in art_rows
            if r["sha"]
        }
    triage_set = frozenset({triage}) if triage else frozenset()
    small: list[dict] = []
    large: list[dict] = []
    seen_shas: set[tuple[str, frozenset[str]]] = set()
    for row in facts:
        if uid_plain(row["uuid"]) in have_uuids:
            continue
        effective_scopes = _normalized_scope_set(row["scopes"]) or triage_set
        sha_key = (row["sha"], effective_scopes)
        if sha_key in have_shas or sha_key in seen_shas:
            continue
        store_path = STORE_ROOT / row["content_path"]
        if not store_path.exists():
            log(f"HEAL-SKIP {row['filename']} — store copy missing ({row['content_path']})")
            continue
        size = store_path.stat().st_size
        if size == 0 or size > MAX_SINGLE_FILE_BYTES:
            log(f"HEAL-SKIP {row['filename']} — invalid size ({size} B)")
            continue
        seen_shas.add(sha_key)
        pages = page_count(store_path)
        f = dict(row)  # sqlite3.Row is immutable — copy before annotating
        f["store_path"] = store_path
        (large if (pages is not None and pages > MAX_PAGES) else small).append(f)
    return small, large


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="MemoGarden docling ingest — ~/Documents watch + optional Soil File PDF drain"
    )
    ap.add_argument(
        "--drain-downloads",
        action="store_true",
        help="also drain live PDF File facts from browser_session (Terrarium/WhatsApp downloads)",
    )
    ap.add_argument(
        "--drain-sources",
        default=None,
        help="comma-separated Soil File metadata.source values to drain alongside documents_watch "
             "(e.g. browser_session,gmail or '*' for all PDFs; merges with DOCLING_DRAIN_SOURCES)",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="list pending watch-dir and Soil File PDFs without mutating Soil/Core or calling Docling",
    )
    return ap.parse_args([] if argv is None else argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    extra_sources = resolve_drain_sources(
        cli_sources=args.drain_sources,
        drain_downloads=args.drain_downloads,
    )

    if args.dry_run:
        candidates = pending_new_pdfs()
        small_missing, large_missing = missing_artifacts(extra_sources=extra_sources)
        log(f"DRY-RUN: extra_sources={list(extra_sources)} | "
            f"watch={len(candidates)} | small_files={len(small_missing)} | "
            f"large_files={len(large_missing)}")
        for src in candidates:
            log(f"  [watch] {src}")
        for f in small_missing:
            log(f"  [small] {f['uuid'][:13]}… source={f.get('source')} {f['filename']}")
        for f in large_missing:
            log(f"  [large] {f['uuid'][:13]}… source={f.get('source')} {f['filename']}")
        return 0

    DONE_DIR.mkdir(parents=True, exist_ok=True)
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    lock = LOCK_FILE.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another ingest run holds the lock — exiting")
        return 0

    with get_core() as core:
        triage = triage_scope_uuid(core)
    if triage is None:
        log("FATAL: Triage / Untrusted scope not found in core — not ingesting")
        return 1

    processed = healed = dups = skipped = failed = deferred = 0

    # Phase 1 — fresh files: new documents ALWAYS go first
    candidates = pending_new_pdfs()
    if candidates:
        log(f"{len(candidates)} PDF(s) pending in {WATCH_DIR}")
    for src in candidates:
        try:
            if src.stat().st_size > MAX_SINGLE_FILE_BYTES:
                log(f"SKIP oversized {src.name}")
                skipped += 1
                continue
            if src.stat().st_size == 0:
                log(f"SKIP empty {src.name}")
                skipped += 1
                continue
            rel = src.relative_to(WATCH_DIR)
            status, fact_uuid, sha, rel = ingest_new_file(src, triage)
            if status == DUP:
                dups += 1
                continue
            store_path = STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf"
            pages = page_count(store_path)
            large = pages is not None and pages > MAX_PAGES
            if large:
                deferred += 1
                log(f"LARGE-DEFERRED {rel} ({pages}p) — fact + mirror done; "
                    "converts in an idle-phase slot")
                continue
            ok, detail = make_artifact(store_path, fact_uuid, sha,
                                       str(rel), src.name, triage)
            if ok == OK:
                processed += 1
                log(f"ARTIFACT {rel} -> {detail}")
            else:
                failed += 1
                log(f"ARTIFACT-FAILED {rel}: {detail} — fact kept, artifact deferred")
        except Exception as e:  # noqa: BLE001 — one bad file must not stop the run
            failed += 1
            log(f"ERROR {src}: {type(e).__name__}: {e}")

    # Phase 2 — heal small facts (crash/outage recovery + flagged extra Soil File sources)
    small_missing, large_missing = missing_artifacts(extra_sources=extra_sources)
    for f in small_missing:
        src_tag = f.get("source") or "documents_watch"
        ok, detail = make_artifact(f["store_path"], f["uuid"], f["sha"],
                                   f["origin_path"] or f["filename"],
                                   f["filename"], triage,
                                   canonical_at=f.get("canonical_at"),
                                   source=src_tag)
        if ok == OK:
            healed += 1
            log(f"ARTIFACT({src_tag}) {f['filename']} -> {detail}")
        elif ok == DUP:
            dups += 1
            log(f"ARTIFACT({src_tag}-dup) {f['filename']} — {detail}")
        else:
            failed += 1
            log(f"ARTIFACT-FAILED {f['filename']}: {detail}")

    # Phase 3 — idle tail: LARGE documents, preemptible by new arrivals
    if large_missing:
        log(f"IDLE: {len(large_missing)} large document(s) queued "
            f"(> {MAX_PAGES} pages); pausing if new files arrive")
        for f in large_missing:
            fresh = pending_new_pdfs()
            if fresh:
                log(f"IDLE-PAUSED: {len(fresh)} new document(s) arrived — "
                    "large queue deferred to the next tick")
                break
            src_tag = f.get("source") or "documents_watch"
            ok, detail = make_artifact(f["store_path"], f["uuid"], f["sha"],
                                       f["origin_path"] or f["filename"],
                                       f["filename"], triage, large=True,
                                       canonical_at=f.get("canonical_at"),
                                       source=src_tag)
            if ok == OK:
                processed += 1
                log(f"ARTIFACT(large:{src_tag}) {f['filename']} -> {detail}")
            elif ok == DUP:
                dups += 1
                log(f"ARTIFACT(large-dup) {f['filename']} — {detail}")
            else:
                failed += 1
                log(f"ARTIFACT-FAILED(large) {f['filename']}: {detail}")

    # Phase 4 — document-mint backfill: legacy artifacts whose source
    # predates Document capture. Idle tail only, preemptible by fresh
    # arrivals, under a per-tick wall budget (re-conversion costs ~1-2
    # min/doc; the backlog drains over successive ticks). Each pass mints
    # the Document fact and relinks the artifact's source to it.
    backlog = missing_documents()
    if backlog:
        log(f"DOC-BACKFILL: {len(backlog)} artifact(s) without a Document — "
            f"minting under a {DOCUMENT_BACKFILL_BUDGET_S}s budget")
        deadline = time.monotonic() + DOCUMENT_BACKFILL_BUDGET_S
        minted = 0
        for f in backlog:
            fresh = pending_new_pdfs()
            if fresh:
                log(f"DOC-BACKFILL-PAUSED: {len(fresh)} new document(s) "
                    "arrived — backlog deferred to the next tick")
                break
            if time.monotonic() >= deadline:
                log(f"DOC-BACKFILL: budget exhausted — "
                    f"{len(backlog) - minted} left for later ticks")
                break
            try:
                pages = page_count(f["store_path"])
                timeout_s = max(
                    SMALL_TIMEOUT_S,
                    (pages or 0) * LARGE_S_PER_PAGE + 600,
                )
                resp = worker_convert(f["store_path"], timeout_s)
                if resp.get("status") != "ok":
                    failed += 1
                    log(f"DOC-MINT-FAILED {f['filename']}: "
                        f"{str(resp.get('error', '?'))[:140]}")
                    continue
                with get_soil() as soil:
                    doc_uuid, _p, _s = make_document_fact(
                        soil, resp, f["file_uuid"], f["filename"],
                        f["sha"], f["canonical_at"], triage
                    )
                with get_core() as core:
                    artifact_uuid = _artifact_uuid_for_attachment(
                        core, f["file_uuid"]
                    )
                if artifact_uuid is None:
                    failed += 1
                    log(f"DOC-MINT-SKIP {f['filename']} — artifact vanished")
                    continue
                link_artifact_to_document(artifact_uuid, doc_uuid)
                minted += 1
                log(f"DOC-MINT {f['filename']} -> {doc_uuid[:13]}… "
                    f"(artifact relinked)")
            except Exception as e:  # noqa: BLE001 — one miss must not stop the run
                failed += 1
                log(f"DOC-MINT-ERROR {f['filename']}: {type(e).__name__}: {e}")

    log(f"done: {processed} artifacts ({healed} healed), {dups} dups, "
        f"{skipped} skipped, {deferred} deferred, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
