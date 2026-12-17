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

ARTIFACT-level dedupe is GLOBAL (operator ruling 2026-12-10, proven bug
artifact 27442695): a live Artifact with the same source.sha256 is a
duplicate NO MATTER which scope it lives in — dedupe is not
scope-partitioned (the pre-12-10 within-scope semantics let a
Triage-scoped re-ingest mint a parallel chain over a Finances-scoped
original). Skip ONLY on a live match: a superseded-only predecessor
means the chain was deliberately retired, and a FRESH ingestion of the
file is honest new state. But the HEAL lane (Phase 2/3, recovery for
facts whose artifact never landed) must never re-mint a fact that
already minted ONCE — a retired chain on a live fact is a deliberate
decision, not an outage (the 27442695 bug was exactly the heal
re-minting over the retired f2ebd18e). File FACTS are deliberately NOT
globally deduped: provenance facts may legitimately repeat across
ingestion paths and scopes (issue #23's within-scope reuse in
provider_runtime is the File-fact layer and stays untouched) — do not
"fix" that here. Skips surface as `artifacts_deduped` in the run
summary.

Issue #29 (operator ruling 2026-12-10): a PDF whose extraction carries
NO alphanumeric content is an image-only scan — a conversion-process
gap, not a dedupe edge case. make_artifact files a
remediation.request.v1 Message for such mints (remediation_requests;
DOCLING_OCR_AUTOFILE=0 disables), so the existing GLM-OCR dispatch lane
re-extracts the scan and content-identity dedupe resumes on real text.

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
import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from system.core import get_core
from system.soil import Fact, generate_soil_uuid, get_soil
from system.soil.database import create_email_item

import doc_class
import remediation_requests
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
# Per-tick wall budget for Phase 2 (external Soil File drain + heal), in
# seconds. Keeps minutely timer runs bounded and responsive to fresh arrivals
# while leaving the Docling worker warm between ticks. <= 0 disables the cap.
DRAIN_BUDGET_S = int(os.environ.get("DOCLING_DRAIN_BUDGET_S", "1200"))
# Stage-2: the document-mint backfill (legacy artifacts without a
# Document fact) runs only in idle tail, under a per-tick wall budget.
DOCUMENT_BACKFILL_BUDGET_S = int(
    os.environ.get("DOCLING_DOCUMENT_BACKFILL_BUDGET_S", "480")
)

OK, FAILED, DEFERRED, DUP, PERMANENT = (
    "ok", "failed", "deferred", "dup", "permanent",
)

_UNSET = object()
_TRANSIENT_ERROR_MARKERS = (
    "memoryerror",
    "timeout",
    "timed out",
    "bad request",
    "cannot allocate memory",
)


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[docling-ingest {ts}] {msg}", flush=True)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_pdf_file(pdf_path: Path) -> bool:
    """Quick magic-byte check (PDF spec allows up to 1024 leading bytes before
    ``%PDF-``). Rejects HTML error pages, images, or binary blobs misnamed
    ``.pdf`` without invoking pdfinfo or the Docling worker."""
    try:
        with pdf_path.open("rb") as f:
            return b"%PDF-" in f.read(1024)
    except OSError:
        return False


def is_html_file(html_path: Path) -> bool:
    """Quick content check (a UTF-8 BOM and leading whitespace may precede
    the markup). Rejects PDFs, images, or binary blobs misnamed ``.html``
    without invoking pdfinfo or the Docling worker."""
    try:
        with html_path.open("rb") as f:
            head = f.read(1024)
    except OSError:
        return False
    if head.startswith(b"\xef\xbb\xbf"):
        head = head[3:]
    return head.lstrip().lower().startswith((b"<!doctype html", b"<html"))


# SPA bundles keep the story prose inside <iframe srcdoc="…"> attribute
# values (HTML-escaped markup) the HTML backend never walks. The raw
# attribute value cannot carry a raw quote (it is escaped), so an
# attribute-safe regex is enough here; the muse.ai shape
# (<html>…<iframe … srcdoc="ESCAPED">…</iframe>…</html>, ESCAPED holding
# &lt; &gt; &amp; &quot; forms) is the target.
_SRCDOC_IFRAME_RE = re.compile(
    r"<iframe\b[^>]*?\ssrcdoc\s*=\s*(\"[^\"]*\"|'[^']*')[^>]*>",
    re.IGNORECASE | re.DOTALL,
)
# Strip script/style from the INSERTED fragments only — docling already
# drops the outer document's script content, but fragments re-inserted
# from srcdoc would only duplicate noise.
_FRAGMENT_NOISE_RE = re.compile(
    r"<script\b.*?</script\s*>|<style\b.*?</style\s*>",
    re.IGNORECASE | re.DOTALL,
)


def flatten_html(html_text: str, max_depth: int = 4) -> str:
    """Unwrap ``<iframe srcdoc="…">`` tags into the markup they carry.

    Each iframe tag carrying a srcdoc attribute is replaced by its
    HTML-unescaped value (script/style stripped from the inserted
    fragment), recursively up to ``max_depth`` so srcdoc content that
    itself embeds srcdoc iframes flattens too; deeper nesting is left
    as-is. No srcdoc → input returned unchanged. Guard against
    pathological growth: a pass that inflates the text beyond 8× its
    input returns that input unchanged.
    """
    if max_depth <= 0:
        return html_text

    def _insert(match: re.Match) -> str:
        frag = html.unescape(match.group(1)[1:-1])
        frag = _FRAGMENT_NOISE_RE.sub("", frag)
        return flatten_html(frag, max_depth - 1)

    out = _SRCDOC_IFRAME_RE.sub(_insert, html_text)
    if len(out) > 8 * max(len(html_text), 1):
        return html_text
    return out


def _probe_pdfinfo(pdf_path: Path) -> tuple[int | None, str | None]:
    """Run ``pdfinfo`` once to extract page count and detect user-password
    encryption. Owner-only restrictions (empty open password) exit 0 with a
    page count and remain convertible."""
    try:
        res = subprocess.run(
            ["pdfinfo", str(pdf_path)], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    if res.returncode != 0:
        err = (res.stderr or "").lower()
        if "incorrect password" in err:
            return None, "password_protected"
        return None, None
    for line in res.stdout.splitlines():
        if line.startswith("Pages:"):
            try:
                return int(line.split()[-1]), None
            except ValueError:
                return None, None
    return None, None


def page_count(pdf_path: Path) -> int | None:
    return _probe_pdfinfo(pdf_path)[0]


_DEFAULT_PAGE_COUNT = page_count


def inspect_pdf(pdf_path: Path) -> tuple[int | None, str | None]:
    """Lazily validate a candidate PDF and return ``(pages, permanent_reason)``.

    Checks ``%PDF-`` magic bytes first, then runs a single ``pdfinfo`` call
    (honoring monkeypatched ``page_count`` in tests). ``permanent_reason`` is
    non-None only for unconvertible content (``not_pdf``, ``password_protected``).
    """
    if not is_pdf_file(pdf_path):
        return None, "not_pdf"
    if page_count is not _DEFAULT_PAGE_COUNT:
        return page_count(pdf_path), None
    return _probe_pdfinfo(pdf_path)


def inspect_document(store_path: Path) -> tuple[int | None, str | None]:
    """Validate a store copy by suffix: PDFs (and unknown suffixes) go
    through inspect_pdf; HTML gets the content check only — no pdfinfo
    probe (HTML has no page concept, the worker reports pages itself).
    ``permanent_reason`` is non-None only for unconvertible content
    (``not_html`` on the HTML lane)."""
    if store_path.suffix.lower() == ".html":
        if not is_html_file(store_path):
            return None, "not_html"
        return None, None
    return inspect_pdf(store_path)


def failed_file_path() -> Path:
    """Path to the permanent-failure quarantine ledger (keyed by sha256).

    Defaults next to ``LOCK_FILE`` so tests that redirect ``LOCK_FILE`` into a
    temp directory never touch the live ledger.
    """
    env_val = os.environ.get("DOCLING_FAILED_FILE")
    if env_val:
        return Path(env_val)
    return LOCK_FILE.with_name("failed.json")


def load_failed_shas() -> dict[str, dict]:
    path = failed_file_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
        log(f"WARN: ignoring non-dict failed ledger at {path}")
        return {}
    except (OSError, ValueError) as e:
        log(f"WARN: failed to read {path}: {e}")
        return {}


def record_failed_sha(
    failed_map: dict[str, dict],
    *,
    sha: str,
    reason: str,
    detail: str,
    filename: str,
    file_uuid: str,
    source: str,
    account: str | None = None,
) -> None:
    """Persist a permanent conversion failure keyed by sha256 so future ticks
    do not retry encrypted/corrupt/non-PDF attachments forever."""
    failed_map[sha] = {
        "reason": reason,
        "detail": detail[:240],
        "filename": filename,
        "file_uuid": file_uuid,
        "source": source,
        "account": account,
        "failed_at": datetime.now(timezone.utc).isoformat(),
    }
    path = failed_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(failed_map, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def pending_new_documents() -> list[Path]:
    return sorted(
        p for pattern in ("*.pdf", "*.html")
        for p in WATCH_DIR.rglob(pattern)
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


def mint_unlock_request_guarded(file_uuid: str, triage, filename: str) -> None:
    """unlock.request.v1 seam: a freshly quarantined password_protected
    PDF mints its agent request Message (unlock_messages). Best-effort by
    contract — ANY failure logs a WARN and never fails the tick; the
    backfill tool (--mint-requests) re-derives anything missed from the
    failed.json ledger."""
    if not file_uuid:
        log("WARN: unlock request skipped — quarantined file has no File fact")
        return
    try:
        import unlock_messages as um  # lazy: ing never imports um at import time
        with get_soil() as soil:
            row = um.source_file_row(soil, file_uuid)
            if row is None:
                log(f"WARN: unlock request skipped — File fact {file_uuid[:13]}… not found")
                return
            req_uuid, created = um.mint_unlock_request(soil, row, triage)
            # commit NOW: an uncommitted write would hold the WAL writer
            # lock across the rest of the tick (dispatch_remediation rule)
            soil._get_connection().commit()
            verb = "UNLOCK-REQUEST" if created else "UNLOCK-REQUEST-EXISTS"
            log(f"{verb} {filename} -> {um.uid_prefixed(req_uuid)[:19]}…")
    except Exception as e:  # noqa: BLE001 — one bad mint must not fail the tick
        log(f"WARN: unlock request mint failed for {filename}: {type(e).__name__}: {e}")


def ocr_autofile_enabled() -> bool:
    """Issue #29 kill switch: DOCLING_OCR_AUTOFILE=0 (or false/off/no)
    disables the vacuous-scan auto-filing without a redeploy. Default ON.
    Read at seam time (the resolve_drain_sources pattern) so tests and
    the unit's environment can toggle it per run."""
    return os.environ.get("DOCLING_OCR_AUTOFILE", "1").strip().lower() \
        not in ("0", "false", "off", "no")


def srcdoc_flatten_enabled() -> bool:
    """HTML srcdoc unwrap kill switch: DOCLING_SRCDOC_FLATTEN=0 (or
    false/off/no) converts the store bytes verbatim, pre-flatten
    behavior. Default ON. Read at seam time (the DOCLING_OCR_AUTOFILE
    pattern) so tests and the unit's environment can toggle it per run."""
    return os.environ.get("DOCLING_SRCDOC_FLATTEN", "1").strip().lower() \
        not in ("0", "false", "off", "no")


def mint_ocr_request_guarded(artifact_uuid: str, document_uuid: str | None,
                             file_uuid: str, filename: str,
                             scopes: list[str]) -> None:
    """issue #29 seam: a PDF conversion that produced NO alphanumeric
    content (image-only scan, the vacuous_content_no_alnum class) files a
    remediation.request.v1 Message (remediation_requests) so the existing
    memogarden-remediation-dispatch lane re-extracts it through GLM-OCR;
    once real text exists, content-identity dedupe resumes normally.

    Called from make_artifact after a fresh Artifact mint — the ONLY
    chokepoint every conversion path (fresh/heal/idle-large) funnels
    through, and the drain is PDF-only by construction (every store copy
    is <sha>.pdf; the sha dedupe gate gives once-per-sha idempotency).
    remediation_requests' live-request guard additionally blocks any
    double-file. Best-effort by contract — ANY failure logs a WARN and
    never fails the tick."""
    if not ocr_autofile_enabled() or not artifact_uuid:
        return
    try:
        with get_soil() as soil:
            req_uuid, created = remediation_requests.mint_remediation_request(
                soil,
                artifact_uuid=artifact_uuid,
                document_uuid=document_uuid,
                file_uuid=file_uuid,
                filename=filename,
                # SG-9: file_scopes_or_triage's answer — verbatim when the
                # File decided (an explicit [] is a real decision), the
                # Triage fallback when it did not.
                scopes=scopes,
            )
            # commit NOW: an uncommitted write would hold the WAL writer
            # lock across the rest of the tick (dispatch_remediation rule)
            soil._get_connection().commit()
        verb = "OCR-REQUEST" if created else "OCR-REQUEST-EXISTS"
        log(f"{verb} {filename} -> "
            f"{remediation_requests.uid_prefixed(req_uuid)[:19]}…")
    except Exception as e:  # noqa: BLE001 — one bad mint must not fail the tick
        log(f"WARN: OCR request mint failed for {filename}: "
            f"{type(e).__name__}: {e}")


def fact_exists_for_sha(
    soil, sha: str, scopes: list[str] | None = None
) -> str | None:
    """The LIVE File fact for a content sha256 across all providers, scoped to
    `scopes` when given (memogarden#23 within-scope / Triage dedupe + issue #21
    guard audit: never hand back a superseded fact). Superseded facts are
    history: see file_fact_history_exists.

    NOTE (operator ruling 2026-12-10): File-fact reuse stays WITHIN-SCOPE by
    design — only Artifact-level dedupe is global. Provenance facts may
    legitimately repeat across ingestion paths and scopes; do not widen this
    into a global File-fact dedupe."""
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


def live_chain_for_sha(core, sha: str) -> str | None:
    """THE artifact-level content dedupe guard (issue #21; made GLOBAL by
    the operator ruling 2026-12-10 — dedupe is not scope-partitioned): the
    earliest live Artifact whose source PDF sha256 == sha, across ALL
    scopes. Only a LIVE (superseded_by IS NULL) artifact is a dup; a
    superseded-only predecessor is a deliberate retirement and a fresh
    ingestion of the bytes is honest new state. One json_extract scan over
    type='Artifact' (~2.3k rows) per candidate mint — no index needed at
    this scale."""
    row = core._get_conn().execute(
        """SELECT uuid FROM entity
           WHERE type = 'Artifact' AND superseded_by IS NULL
             AND json_extract(data, '$.source.sha256') = ?
           ORDER BY created_at LIMIT 1""",
        (sha,),
    ).fetchone()
    return row["uuid"] if row else None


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
    ext = src.suffix.lower() or ".pdf"
    dest = STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}{ext}"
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
    metadata = {
        "provider": "docling-extractor",
        "source": source,
        "derived_from": file_uuid,
        "engine": (resp.get("engine") or {}).get("name") or "docling",
        "engine_version": (resp.get("engine") or {}).get("version") or "",
        "scopes": file_scopes_or_triage(soil, file_uuid, triage),
    }
    # Absent-vs-present matters (the pre-flatten chains carry no key at
    # all) — only flatten-applied conversions set resp["preprocess"].
    if "preprocess" in resp:
        metadata["preprocess"] = resp.get("preprocess")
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
        metadata=metadata,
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
                  source: str = "documents_watch",
                  pages: int | None | object = _UNSET) -> tuple[str, str]:
    """Convert via the worker; capture the engine output as a Document
    fact; create the Core Artifact derived from that Document.

    Returns (OK | FAILED | PERMANENT | DEFERRED | DUP, detail). DEFERRED = the
    document is over the page cap and this call is not an idle-phase
    slot — it does not touch the worker, so it can never clog the
    pipeline. DUP = the idempotency guards fired and nothing was minted
    (nor the worker touched), two cases:
      - the fact already minted an artifact ONCE, live or superseded —
        a retired chain is a deliberate decision, not an outage; the
        heal re-minting over one is the 2026-12-09 duplicate bug
        (artifact 27442695 minted over the retired f2ebd18e). This is
        also why a reused fact (fresh file matching a live Triage fact
        whose chain was retired) never mints a second chain;
      - a LIVE Artifact with the same source.sha256 exists in ANY scope
        (operator ruling 2026-12-10 — artifact dedupe is global, never
        scope-partitioned; skip only on a live match).
    PERMANENT = the worker cleanly rejected the PDF content
    (corrupt/unsupported/encrypted) so callers should quarantine the sha
    rather than retry every tick.
    """
    with get_core() as core:
        minted = core._get_conn().execute(
            """SELECT uuid FROM entity
               WHERE type = 'Artifact'
                 AND json_extract(data, '$.source.file_uuid') IN (?, ?)
               LIMIT 1""",
            (uid_plain(fact_uuid), uid_prefixed(fact_uuid)),
        ).fetchone()
        if minted is not None:
            return DUP, (f"fact {uid_prefixed(fact_uuid)[:19]}… already minted "
                         f"artifact {minted['uuid'][:13]}… (retired chains are "
                         "deliberate — not re-minting)")
        covering = live_chain_for_sha(core, sha)
    if covering:
        return DUP, (f"live chain {covering[:13]}… already covers sha "
                     f"{sha[:12]}… — skipped")
    with get_soil() as soil:
        inherit_scopes = file_scopes_or_triage(soil, fact_uuid, triage)
    if pages is _UNSET:
        pages = page_count(store_path)
    if pages is not None and pages > MAX_PAGES and not large:
        return DEFERRED, f"{pages} pages > cap {MAX_PAGES} — deferred to idle"
    timeout_s = SMALL_TIMEOUT_S
    if large:
        # scale with page count so a monster conversion can complete
        timeout_s = max(SMALL_TIMEOUT_S, (pages or 0) * LARGE_S_PER_PAGE + 600)
    # HTML srcdoc unwrap (SPA bundles): story prose lives inside
    # srcdoc="…" attribute values the HTML backend never walks. When the
    # flatten changes the text, convert a /tmp copy of the unwrapped
    # markup — the ORIGINAL store bytes are never modified. The temp is
    # unlinked on every path (success/exception) via the finally.
    convert_path = store_path
    tmp_path: Path | None = None
    try:
        if store_path.suffix.lower() == ".html" and srcdoc_flatten_enabled():
            source_text = store_path.read_text(encoding="utf-8")
            flat = flatten_html(source_text)
            if flat != source_text:
                tmp = tempfile.NamedTemporaryFile(
                    suffix=".html", delete=False)
                tmp_path = Path(tmp.name)  # before the write: the finally
                try:                       # must reach it on ANY failure
                    tmp.write(flat.encode("utf-8"))
                finally:
                    tmp.close()
                convert_path = tmp_path
        resp = worker_convert(convert_path, timeout_s)
    except (OSError, RuntimeError, ValueError) as e:
        return FAILED, f"worker unreachable: {e}"
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass
    if tmp_path is not None:
        # honesty marker: this chain converted the unwrapped srcdoc copy
        resp["preprocess"] = "srcdoc_flatten"
    if resp.get("status") != "ok":
        err = str(resp.get("error", "?"))
        if any(m in err.lower() for m in _TRANSIENT_ERROR_MARKERS):
            return FAILED, f"convert failed: {err[:160]}"
        return PERMANENT, f"convert failed: {err[:160]}"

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
    # Issue #29: an image-only scan (no text layer) files its GLM-OCR
    # remediation request right here — the vacuous_content_no_alnum class
    # is a conversion-process gap, not a dedupe edge case. Every
    # conversion path (fresh/heal/idle-large) funnels through this mint.
    if remediation_requests.is_vacuous_content(content):
        mint_ocr_request_guarded(artifact_uuid, document_uuid,
                                 fact_uuid, filename, inherit_scopes)
    return OK, f"{artifact_uuid} ({resp['pages']}p, {resp['seconds']}s)"


def ingest_new_file(src: Path, triage: str) -> tuple[str, str | None, str, Path]:
    """Fresh-file path: content-dedupe gate, then fact + mirror, then
    convert if small (via make_artifact from the caller).

    The gate (issue #21, keyed on content sha256):
      - a LIVE chain covers the sha — in ANY scope (operator ruling
        2026-12-10: artifact dedupe is global) → DUP; the file still
        leaves the watch dir (a DUP left in place refires every minute)
        but nothing is minted — never a parallel chain;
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
        covering = live_chain_for_sha(core, sha)
    if covering:
        mirror_move(src, rel)
        log(f"DUP {rel} — live chain {covering[:13]}… covers sha "
            f"{sha[:12]}… — skipped")
        return DUP, fact_uuid, sha, rel

    if not fact_uuid:
        ext = src.suffix.lower() or ".pdf"
        with get_soil() as soil:
            fact = create_email_item(
                _type="File",
                realized_at=datetime.now(timezone.utc).isoformat(),
                canonical_at=canonical_at,
                fidelity="full",
                data={
                    "filename": src.name,
                    "mime_type": "text/html" if ext == ".html"
                    else "application/pdf",
                    "size": src.stat().st_size,
                    "sha256": sha,
                    "title": src.stem,
                    "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}{ext}",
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


def resolve_drain_accounts(cli_accounts: str | None = None) -> tuple[str, ...]:
    """Resolve optional account filter (case-insensitive) for account-bearing
    extra Soil ``File`` sources such as ``gmail_api``.

    Default empty tuple (unfiltered). Set ``DOCLING_DRAIN_ACCOUNTS`` (comma-
    separated, e.g. ``ngjunsiang@gmail.com``) or pass ``--drain-accounts`` to
    stage rollout per account. Sources without ``metadata.account`` (such as
    ``documents_watch`` and ``browser_session``) are never filtered out.
    ``*`` clears the filter.
    """
    raw_parts: list[str] = []
    env_val = os.environ.get("DOCLING_DRAIN_ACCOUNTS", "")
    if env_val:
        raw_parts.extend(env_val.split(","))
    if cli_accounts:
        raw_parts.extend(cli_accounts.split(","))

    out: list[str] = []
    for part in raw_parts:
        s = part.strip().lower()
        if not s:
            continue
        if s == "*":
            return ()
        if s not in out:
            out.append(s)
    return tuple(out)


def missing_candidates(
    extra_sources: tuple[str, ...] = (),
    extra_accounts: tuple[str, ...] = (),
    failed_shas: dict[str, dict] | set[str] | None = None,
) -> list[dict]:
    """Live File facts without a live Artifact, ordered without invoking
    ``pdfinfo`` so large backlogs (thousands of Gmail PDFs) do not fork a
    subprocess per queued file on every tick.

    Always includes ``documents_watch`` (heal/idle); when ``extra_sources`` is
    non-empty (via DOCLING_DRAIN_SOURCES / --drain-downloads / --drain-sources),
    also picks up live PDF ``File`` facts from those Soil sources (or ``*`` for
    any source), matching both ``mime_type = 'application/pdf'`` and ``.pdf``
    filenames (for senders that attach PDFs as ``application/octet-stream``).
    Ordering prioritizes ``documents_watch`` → ``browser_session`` → other
    sources, newest-first (``canonical_at DESC``) within each tier.
    """
    is_pdf_sql = (
        "(lower(COALESCE(json_extract(data, '$.mime_type'), '')) = 'application/pdf' "
        "OR lower(COALESCE(json_extract(data, '$.filename'), '')) LIKE '%.pdf')"
    )
    params_list: list[str] = []
    acct_clause = ""
    if extra_accounts:
        acct_placeholders = ", ".join("?" for _ in extra_accounts)
        acct_clause = (
            " AND (json_extract(metadata, '$.account') IS NULL "
            f"OR lower(json_extract(metadata, '$.account')) IN ({acct_placeholders}))"
        )

    if not extra_sources:
        where_source = "json_extract(metadata, '$.source') = 'documents_watch'"
    elif "*" in extra_sources:
        where_source = (
            "(json_extract(metadata, '$.source') = 'documents_watch' "
            f"OR ({is_pdf_sql}{acct_clause}))"
        )
        params_list.extend(extra_accounts)
    else:
        placeholders = ", ".join("?" for _ in extra_sources)
        where_source = (
            "(json_extract(metadata, '$.source') = 'documents_watch' "
            f"OR (json_extract(metadata, '$.source') IN ({placeholders}) "
            f"AND {is_pdf_sql}{acct_clause}))"
        )
        params_list.extend(extra_sources)
        params_list.extend(extra_accounts)
    params = tuple(params_list)

    with get_soil() as soil:
        facts = soil._get_connection().execute(
            f"""SELECT uuid,
                       canonical_at,
                       json_extract(data, '$.sha256') AS sha,
                       json_extract(data, '$.filename') AS filename,
                       json_extract(data, '$.content_path') AS content_path,
                       json_extract(metadata, '$.origin_path') AS origin_path,
                       json_extract(metadata, '$.source') AS source,
                       json_extract(metadata, '$.account') AS account,
                       json_extract(metadata, '$.scopes') AS scopes
                FROM item
                WHERE _type = 'File'
                  AND superseded_by IS NULL
                  AND json_extract(data, '$.content_path') IS NOT NULL
                  AND json_extract(data, '$.sha256') IS NOT NULL
                  AND {where_source}
                ORDER BY CASE json_extract(metadata, '$.source')
                           WHEN 'documents_watch' THEN 0
                           WHEN 'browser_session' THEN 1
                           ELSE 2
                         END ASC,
                         canonical_at DESC,
                         realized_at DESC""",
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
        # Two-path normalization (issue #21 guard audit): compare PLAIN
        # forms on both sides — a plain-form pointer in stored data would
        # silently miss a prefixed fact uuid and re-list the fact as
        # missing (re-minting via the heal). Artifact coverage is checked
        # GLOBALLY (operator ruling 2026-12-10 — dedupe is not
        # scope-partitioned), not per effective scope set.
        art_rows = core._get_conn().execute(
            """SELECT json_extract(data, '$.source.file_uuid') AS uuid,
                      json_extract(data, '$.source.sha256') AS sha,
                      (superseded_by IS NULL) AS live
               FROM entity
               WHERE type = 'Artifact'"""
        ).fetchall()
        # LIVE chains seed the CSS20 forward-propagation: a predecessor
        # File fact's live Artifact covers its amended successor with the
        # SAME content sha256 even if scopes changed.
        live_uuids = {
            uid_plain(r["uuid"]) for r in art_rows if r["uuid"] and r["live"]
        }
        forward: dict[str, list[str]] = {}
        for edge in supersede_edges:
            if edge["prev_sha"] and edge["prev_sha"] == edge["next_sha"]:
                forward.setdefault(uid_plain(edge["prev_uuid"]), []).append(
                    uid_plain(edge["next_uuid"])
                )
        frontier = list(live_uuids)
        while frontier:
            cur = frontier.pop()
            for nxt in forward.get(cur, ()):
                if nxt not in live_uuids:
                    live_uuids.add(nxt)
                    frontier.append(nxt)
        # A fact that already minted an artifact ONCE is never a heal
        # candidate, even when that artifact was later superseded: the
        # heal exists for facts whose artifact never landed (crash/
        # outage recovery), and a retired chain is a deliberate decision
        # — re-minting over one is the 2026-12-09 duplicate bug
        # (artifact 27442695 re-minted over the retired f2ebd18e).
        minted_uuids = live_uuids | {
            uid_plain(r["uuid"]) for r in art_rows if r["uuid"]
        }
        # LIVE same-sha coverage, any scope: skip before the worker.
        # Superseded-only sha history does NOT block here — a fact that
        # never minted and has no live same-sha chain stays a genuine
        # heal case (make_artifact re-checks both guards).
        have_shas = {r["sha"] for r in art_rows if r["live"] and r["sha"]}
    pending: list[dict] = []
    seen_shas: set[str] = set()
    for row in facts:
        if uid_plain(row["uuid"]) in minted_uuids:
            continue
        if failed_shas and row["sha"] in failed_shas:
            continue
        if row["sha"] in have_shas or row["sha"] in seen_shas:
            continue
        store_path = STORE_ROOT / row["content_path"]
        if not store_path.exists():
            log(f"HEAL-SKIP {row['filename']} — store copy missing ({row['content_path']})")
            continue
        size = store_path.stat().st_size
        if size == 0 or size > MAX_SINGLE_FILE_BYTES:
            log(f"HEAL-SKIP {row['filename']} — invalid size ({size} B)")
            continue
        seen_shas.add(row["sha"])
        f = dict(row)  # sqlite3.Row is immutable — copy before annotating
        f["store_path"] = store_path
        pending.append(f)
    return pending


def missing_artifacts(
    extra_sources: tuple[str, ...] = (),
    extra_accounts: tuple[str, ...] = (),
    failed_shas: dict[str, dict] | set[str] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Live File facts without a live Artifact, split by page cap.

    Retained for callers/tests that expect ``(small, large)`` eagerly split;
    ``main()`` iterates ``missing_candidates()`` lazily so large backlogs do
    not run ``pdfinfo`` over thousands of queued files on every tick.
    """
    small: list[dict] = []
    large: list[dict] = []
    for f in missing_candidates(
        extra_sources=extra_sources,
        extra_accounts=extra_accounts,
        failed_shas=failed_shas,
    ):
        pages = page_count(f["store_path"])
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
             "(e.g. browser_session,gmail_api or '*' for all PDFs; merges with DOCLING_DRAIN_SOURCES)",
    )
    ap.add_argument(
        "--drain-accounts",
        default=None,
        help="optional comma-separated metadata.account filter for account-bearing sources like "
             "gmail_api (merges with DOCLING_DRAIN_ACCOUNTS; '*' = unfiltered)",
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
    extra_accounts = resolve_drain_accounts(cli_accounts=args.drain_accounts)
    failed_map = load_failed_shas()

    if args.dry_run:
        candidates = pending_new_documents()
        pending = missing_candidates(
            extra_sources=extra_sources,
            extra_accounts=extra_accounts,
            failed_shas=failed_map,
        )
        log(f"DRY-RUN: extra_sources={list(extra_sources)} | "
            f"extra_accounts={list(extra_accounts)} | "
            f"watch={len(candidates)} | pending_files={len(pending)} | "
            f"quarantined={len(failed_map)}")
        for src in candidates:
            log(f"  [watch] {src}")
        for f in pending:
            acct = f" account={f['account']}" if f.get("account") else ""
            log(f"  [pending] {f['uuid'][:13]}… {f.get('canonical_at', '')[:10]} "
                f"source={f.get('source')}{acct} {f['filename']}")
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

    processed = healed = dups = skipped = failed = deferred = quarantined = 0
    # artifacts_deduped: artifact-mint guards fired (make_artifact DUP) —
    # a live same-sha chain (any scope) or a fact that already minted once.
    # `dups` above counts the earlier file-level gate (watch arrivals
    # skipped by ingest_new_file before any fact/artifact work).
    artifacts_deduped = 0

    # Phase 1 — fresh files: new documents ALWAYS go first
    candidates = pending_new_documents()
    if candidates:
        log(f"{len(candidates)} document(s) pending in {WATCH_DIR}")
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
            ext = src.suffix.lower() or ".pdf"
            store_path = STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}{ext}"
            pages, perm_err = inspect_document(store_path)
            if perm_err:
                record_failed_sha(
                    failed_map, sha=sha, reason=perm_err, detail=perm_err,
                    filename=src.name, file_uuid=fact_uuid or "",
                    source="documents_watch",
                )
                if perm_err == "password_protected":
                    mint_unlock_request_guarded(fact_uuid or "", triage, src.name)
                quarantined += 1
                log(f"ARTIFACT-SKIP({perm_err}) {rel} ({sha[:12]}…) — quarantined")
                continue
            large = pages is not None and pages > MAX_PAGES
            if large:
                deferred += 1
                log(f"LARGE-DEFERRED {rel} ({pages}p) — fact + mirror done; "
                    "converts in an idle-phase slot")
                continue
            ok, detail = make_artifact(store_path, fact_uuid, sha,
                                       str(rel), src.name, triage, pages=pages)
            if ok == OK:
                processed += 1
                log(f"ARTIFACT {rel} -> {detail}")
            elif ok == DUP:
                artifacts_deduped += 1
                log(f"ARTIFACT-DEDUPED {rel} — {detail}")
            elif ok == PERMANENT:
                record_failed_sha(
                    failed_map, sha=sha, reason="convert_failed", detail=detail,
                    filename=src.name, file_uuid=fact_uuid or "",
                    source="documents_watch",
                )
                quarantined += 1
                log(f"ARTIFACT-QUARANTINED {rel}: {detail}")
            else:
                failed += 1
                log(f"ARTIFACT-FAILED {rel}: {detail} — fact kept, artifact deferred")
        except Exception as e:  # noqa: BLE001 — one bad file must not stop the run
            failed += 1
            log(f"ERROR {src}: {type(e).__name__}: {e}")

    # Phase 2 — heal small facts (crash/outage recovery + flagged extra Soil
    # File sources), newest-first, lazily probed, preemptible by fresh
    # ~/Documents arrivals, and bounded by DRAIN_BUDGET_S per tick.
    pending = missing_candidates(
        extra_sources=extra_sources,
        extra_accounts=extra_accounts,
        failed_shas=failed_map,
    )
    large_missing: list[dict] = []
    paused_early = False
    deadline = (time.monotonic() + DRAIN_BUDGET_S) if DRAIN_BUDGET_S > 0 else None
    checked = 0
    for f in pending:
        fresh = pending_new_documents()
        if fresh:
            log(f"DRAIN-PAUSED: {len(fresh)} new document(s) arrived — "
                f"{len(pending) - checked} pending file(s) deferred to next tick")
            paused_early = True
            break
        if deadline is not None and time.monotonic() >= deadline:
            log(f"DRAIN-BUDGET: {DRAIN_BUDGET_S}s budget reached — "
                f"{len(pending) - checked} pending file(s) left for later ticks")
            paused_early = True
            break
        checked += 1
        src_tag = f.get("source") or "documents_watch"
        try:
            pages, perm_err = inspect_document(f["store_path"])
            if perm_err:
                record_failed_sha(
                    failed_map, sha=f["sha"], reason=perm_err, detail=perm_err,
                    filename=f["filename"], file_uuid=f["uuid"],
                    source=src_tag, account=f.get("account"),
                )
                if perm_err == "password_protected":
                    mint_unlock_request_guarded(f["uuid"], triage, f["filename"])
                quarantined += 1
                log(f"ARTIFACT-SKIP({perm_err}:{src_tag}) {f['filename']} ({f['sha'][:12]}…)")
                continue
            if pages is not None and pages > MAX_PAGES:
                f["pages"] = pages
                large_missing.append(f)
                deferred += 1
                continue
            ok, detail = make_artifact(f["store_path"], f["uuid"], f["sha"],
                                       f["origin_path"] or f["filename"],
                                       f["filename"], triage,
                                       canonical_at=f.get("canonical_at"),
                                       source=src_tag, pages=pages)
            if ok == OK:
                healed += 1
                log(f"ARTIFACT({src_tag}) {f['filename']} -> {detail}")
            elif ok == DUP:
                artifacts_deduped += 1
                log(f"ARTIFACT({src_tag}-deduped) {f['filename']} — {detail}")
            elif ok == DEFERRED:
                large_missing.append(f)
                deferred += 1
            elif ok == PERMANENT:
                record_failed_sha(
                    failed_map, sha=f["sha"], reason="convert_failed", detail=detail,
                    filename=f["filename"], file_uuid=f["uuid"],
                    source=src_tag, account=f.get("account"),
                )
                quarantined += 1
                log(f"ARTIFACT-QUARANTINED({src_tag}) {f['filename']}: {detail}")
            else:
                failed += 1
                log(f"ARTIFACT-FAILED {f['filename']}: {detail}")
        except Exception as e:  # noqa: BLE001 — one bad file must not stop the batch
            failed += 1
            log(f"ERROR({src_tag}) {f['filename']}: {type(e).__name__}: {e}")

    # Phase 3 — idle tail: LARGE documents, preemptible by new arrivals
    if large_missing and not paused_early:
        log(f"IDLE: {len(large_missing)} large document(s) queued "
            f"(> {MAX_PAGES} pages); pausing if new files arrive")
        for f in large_missing:
            fresh = pending_new_documents()
            if fresh:
                log(f"IDLE-PAUSED: {len(fresh)} new document(s) arrived — "
                    "large queue deferred to the next tick")
                break
            src_tag = f.get("source") or "documents_watch"
            ok, detail = make_artifact(f["store_path"], f["uuid"], f["sha"],
                                       f["origin_path"] or f["filename"],
                                       f["filename"], triage, large=True,
                                       canonical_at=f.get("canonical_at"),
                                       source=src_tag,
                                       pages=f.get("pages", _UNSET))
            if ok == OK:
                processed += 1
                log(f"ARTIFACT(large:{src_tag}) {f['filename']} -> {detail}")
            elif ok == DUP:
                artifacts_deduped += 1
                log(f"ARTIFACT(large-deduped) {f['filename']} — {detail}")
            elif ok == PERMANENT:
                record_failed_sha(
                    failed_map, sha=f["sha"], reason="convert_failed", detail=detail,
                    filename=f["filename"], file_uuid=f["uuid"],
                    source=src_tag, account=f.get("account"),
                )
                quarantined += 1
                log(f"ARTIFACT-QUARANTINED(large:{src_tag}) {f['filename']}: {detail}")
            else:
                failed += 1
                log(f"ARTIFACT-FAILED(large) {f['filename']}: {detail}")

    # Phase 4 — document-mint backfill: legacy artifacts whose source
    # predates Document capture. Idle tail only, preemptible by fresh
    # arrivals, under a per-tick wall budget (re-conversion costs ~1-2
    # min/doc; the backlog drains over successive ticks). Each pass mints
    # the Document fact and relinks the artifact's source to it.
    backlog = [] if paused_early else missing_documents()
    if backlog:
        log(f"DOC-BACKFILL: {len(backlog)} artifact(s) without a Document — "
            f"minting under a {DOCUMENT_BACKFILL_BUDGET_S}s budget")
        deadline = time.monotonic() + DOCUMENT_BACKFILL_BUDGET_S
        minted = 0
        for f in backlog:
            fresh = pending_new_documents()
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
        f"{artifacts_deduped} artifacts_deduped, {skipped} skipped, "
        f"{deferred} deferred, {quarantined} quarantined, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
