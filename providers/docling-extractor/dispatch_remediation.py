"""memogarden triage-lane dispatcher — remediation requests → GLM-OCR handler.

The MemoGarden-aware remediation half (register 2026-11-29, operator
rulings): an app flag-button mints a remediation REQUEST as a `Message`
fact (metadata.protocol="remediation.request.v1", metadata.lane="triage"),
and this lane routes it to the GLM-OCR handler that executes D7 — the
scan-table recovery path for scans whose tables docling cannot detect
(knob-exhausted: doc_class experiment 2026-11-29, tables=0 under every
config on the HDB loan scan).

Transport = TIMER TAIL (operator-accepted 2026-11-29; no new daemon): a
systemd timer fires this script every minute; each tick performs a
checkpointed incremental sweep of the Soil change_log — the feed IS the
pubsub (system#12), Message inserts are published events. Completion
state is the relation graph: a LIVE remediation message with no
`result_of` Document is still pending; the handler's outcome answers it.
No mutable status field exists on facts.

Per-tick flow:
  1. flock single-instance; load state (checkpoint + attempts + parked).
  2. Sweep change_log rows after the checkpoint (soil.changes_since);
     keep item-inserts that are triage-lane remediation Messages. First
     run initializes the checkpoint to the current high-water mark (the
     lane starts from now, not from history).
  3. Handle each queued message under a wall budget (see _handle).
  4. Checkpoint advances only through RESOLVED rows (handled / not-our-
     lane / parked). A handler failure pins the checkpoint below the
     failed row — the next tick re-sweeps it; already-handled rows
     replay as no-ops via the graph idempotency check. After
     REMEDIATION_MAX_ATTEMPTS failures the message is PARKED (dead
     letter: stays pending in the graph — visible in artilab as
     "pending" — and the lane moves on).

Runbook:
  systemd units memogarden-remediation-dispatch.{timer,service} (sysinfo).
  journal: `journalctl --user -u memogarden-remediation-dispatch -f`.
  D6 comparison: artilab Documents view, docling v1 vs glm-ocr v2 side
  by side per flagged document.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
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

import doc_class

HOME = Path.home()
STATE_DIR = Path(
    os.environ.get("REMEDIATION_STATE_DIR", HOME / ".local/share/memogarden/remediation")
)
LOCK_FILE = STATE_DIR / "dispatch.lock"
STATE_FILE = STATE_DIR / "dispatch-state.json"

GLMOCR_BIN = os.environ.get("GLMOCR_BIN") or "/usr/bin/glmocr"

# Final remediation stage (operator, 2026-12-04): requests escalated past
# glm-ocr carry engine "manual" — the ZCode agent's review queue. The
# dispatcher claims nothing there; it parks them (pending in the graph)
# and the review's result_of answer resolves them naturally.
MANUAL_ENGINE = "manual"
GLMOCR_TIMEOUT_S = int(os.environ.get("REMEDIATION_GLMOCR_TIMEOUT_S", "300"))
RENDER_DPI = int(os.environ.get("REMEDIATION_RENDER_DPI", "150"))
BUDGET_S = int(os.environ.get("REMEDIATION_DISPATCH_BUDGET_S", "600"))
MAX_ATTEMPTS = int(os.environ.get("REMEDIATION_MAX_ATTEMPTS", "3"))
# Same ceiling as the ingest's DOCLING_MAX_PAGES: remediation targets
# sources the ingest already converted, so anything larger is a bug —
# fail fast (→ attempts → park) instead of burning the tick on it.
MAX_REMEDIATION_PAGES = int(os.environ.get("REMEDIATION_MAX_PAGES", "150"))
MAX_CONTENT_CHARS = 400_000  # same cap as the docling ingest

PROTOCOL = "remediation.request.v1"
LANE = "triage"

SWEEP_LIMIT = 500

OK, FAILED = "ok", "failed"


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[remediation-dispatch {ts}] {msg}", flush=True)


def store_root() -> Path:
    root = os.environ.get("MEMOGARDEN_ATTACHMENT_STORE") or str(
        HOME / ".local/share/memogarden/attachments"
    )
    return Path(root).expanduser()


# ============================================================================
# Tick state — checkpoint + attempt counts + parked (dead letters)
# ============================================================================

class TickState:
    """The dispatcher's on-disk state (atomic JSON): the feed checkpoint,
    per-message attempt counts, and parked message uuids.

    Checkpoint discipline (system#12 rule): the checkpoint may only pass
    rows that are resolved — handled (result_of exists), not-our-lane, or
    parked. A handler failure pins the checkpoint below the failed row;
    the next tick's sweep replays it, and already-handled rows replay as
    no-ops via the graph idempotency check (cheap SELECTs only).
    """

    def __init__(self, checkpoint: int = 0, attempts: dict | None = None,
                 parked: dict | None = None):
        self.checkpoint = checkpoint
        self.attempts: dict[str, int] = attempts or {}
        self.parked: dict[str, str] = parked or {}

    @classmethod
    def load(cls) -> "TickState":
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            raw = json.loads(STATE_FILE.read_text())
            return cls(
                checkpoint=int(raw.get("checkpoint", 0)),
                attempts={k: int(v) for k, v in (raw.get("attempts") or {}).items()},
                parked={str(k): str(v) for k, v in (raw.get("parked") or {}).items()},
            )
        except (OSError, json.JSONDecodeError, ValueError):
            return cls()

    def save(self) -> None:
        """Atomic write (tmp + rename): a crash mid-save keeps the last
        good checkpoint — replay, never skip."""
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({
            "checkpoint": self.checkpoint,
            "attempts": self.attempts,
            "parked": self.parked,
        }, indent=1))
        tmp.replace(STATE_FILE)

    def note_attempt(self, msg_uuid: str) -> int:
        self.attempts[msg_uuid] = self.attempts.get(msg_uuid, 0) + 1
        return self.attempts[msg_uuid]

    def park(self, msg_uuid: str, reason: str) -> None:
        self.parked[msg_uuid] = reason[:200]
        self.attempts.pop(msg_uuid, None)


def parse_request(message_row) -> dict | None:
    """The remediation request body out of a Message fact row.

    Returns {artifact_uuid, document_uuid, file_uuid, engine,
    reason} or None when the row is not a well-formed request (the lane
    filter already matched protocol+lane; this is the deeper shape
    check). Attachments are required — no source bytes, nothing to
    re-extract.
    """
    try:
        data = json.loads(message_row["data"]) if message_row["data"] else {}
        body = json.loads(data.get("body")) if data.get("body") else {}
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(body, dict) or body.get("action") != "remediate":
        return None
    att = body.get("file_uuid")
    if not att:
        return None
    return {
        "artifact_uuid": body.get("artifact_uuid"),
        "document_uuid": body.get("document_uuid"),
        "file_uuid": att,
        "engine": body.get("engine") or "glm-ocr",
        "reason": body.get("reason") or "",
    }


# ============================================================================
# GLM-OCR pass (the D7 engine)
# ============================================================================

def glmocr_page(image: Path) -> str:
    """One page through GLM-OCR (native Text Recognition prompt — tables
    come back as HTML markup). One retry on failure: the Vulkan runner
    can 500 with a graph-buffer allocation failure that succeeds on
    retry (glmocr skill, 2026-10-27 firsthand)."""
    last_err = ""
    for attempt in (1, 2):
        try:
            proc = subprocess.run(
                [GLMOCR_BIN, str(image), "--json"],
                capture_output=True, text=True, timeout=GLMOCR_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            last_err = f"glmocr timeout after {GLMOCR_TIMEOUT_S}s"
            continue
        if proc.returncode == 0:
            try:
                return json.loads(proc.stdout)["text"]
            except (json.JSONDecodeError, KeyError) as e:
                last_err = f"glmocr output unparseable: {e}"
                continue
        last_err = f"glmocr exit {proc.returncode}: {proc.stderr.strip()[:200]}"
    raise RuntimeError(last_err)


def pdf_page_count(pdf_path: Path) -> int | None:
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


def render_pages(pdf_path: Path, tmp: Path) -> list[Path]:
    """PDF → per-page PNGs at RENDER_DPI (poppler; same toolchain the
    ingest's pdfinfo guard uses)."""
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(RENDER_DPI), str(pdf_path), str(tmp / "page")],
        check=True, capture_output=True, timeout=300,
    )
    return sorted(tmp.glob("page-*.png")) or sorted(tmp.glob("page*.png"))


def ocr_pdf(pdf_path: Path) -> tuple[list[dict], float]:
    """The whole source PDF through GLM-OCR, page by page, sequential
    (the local GPU/iGPU serves one request at a time).

    Returns (pages, total_seconds): pages = [{page, seconds, text}] —
    text carries the page's transcription, HTML tables included.
    """
    pages_out: list[dict] = []
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="remediation-glmocr-") as td:
        images = render_pages(pdf_path, Path(td))
        if not images:
            raise RuntimeError("pdftoppm produced no page images")
        for i, image in enumerate(images, start=1):
            t0 = time.monotonic()
            text = glmocr_page(image)
            pages_out.append({
                "page": i,
                "seconds": round(time.monotonic() - t0, 1),
                "text": text,
            })
            log(f"  glm-ocr page {i}/{len(images)}: {len(text)} chars "
                f"in {pages_out[-1]['seconds']}s")
    return pages_out, round(time.monotonic() - started, 1)


def build_payload(att_data: dict, pages: list[dict], seconds: float,
                  model: str) -> dict:
    """The glm_ocr_document payload — the store bytes of the superseding
    Document (same store-ref pattern as the docling Document: hash-bound
    bytes in the store, the fact is the record)."""
    return {
        "schema_name": "GlmOcrDocument",
        "version": "1.0",
        "origin": {
            "file_uuid": att_data.get("uuid") or "",
            "filename": att_data.get("filename"),
            "sha256": att_data.get("sha"),
            "pages": len(pages),
        },
        "engine": {"name": "glm-ocr", "backend": "ollama", "model": model,
                   "dpi": RENDER_DPI},
        "total_seconds": seconds,
        "pages": pages,
    }


def build_markdown(pages: list[dict]) -> str:
    """The re-derived artifact content: page transcriptions joined —
    HTML tables pass through (the unified renderer + DOMPurify render
    them). Capped at MAX_CONTENT_CHARS like the docling ingest."""
    md = "\n\n".join(p["text"].strip() for p in pages if p["text"].strip())
    if len(md) > MAX_CONTENT_CHARS:
        return md[:MAX_CONTENT_CHARS]
    return md


# ============================================================================
# Store + Soil writes (the store-ref pattern from make_document_fact)
# ============================================================================

def store_payload_bytes(payload: dict) -> tuple[str, str, int]:
    """Payload JSON → content-addressed store copy. Returns (sha256,
    store-relative content_path, size)."""
    payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sha = hashlib.sha256(payload_bytes).hexdigest()
    dest = store_root() / sha[0:2] / sha[2:4] / f"{sha}.json"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload_bytes)
    return sha, f"{sha[0:2]}/{sha[2:4]}/{sha}.json", len(payload_bytes)


def attachment_bytes_path(att_data: dict) -> Path:
    """The source PDF's store path, resolved under the store root with the
    same containment guard as the api's /file endpoint."""
    content_path = att_data.get("content_path")
    if not content_path:
        raise RuntimeError("attachment carries no content_path")
    root = store_root().resolve()
    candidate = (root / content_path).resolve()
    if not candidate.is_relative_to(root):
        raise RuntimeError("content_path escapes the attachment store")
    if not candidate.is_file():
        raise RuntimeError(f"stored content missing: {content_path}")
    return candidate


def mint_document(soil, att: dict, pages: list[dict], seconds: float,
                  model: str, msg_meta: dict) -> str:
    """Mint the superseding Document fact (engine glm-ocr, format
    glm_ocr_document). Idempotent on metadata.request_uuid — a crash
    after mint (before the answer relation) replays without double-
    minting, exactly make_document_fact's rule."""
    existing = soil._get_connection().execute(
        """SELECT uuid FROM item
           WHERE _type = 'Document' AND superseded_by IS NULL
             AND json_extract(metadata, '$.request_uuid') = ?""",
        (msg_meta["request_uuid"],),
    ).fetchone()
    if existing is not None:
        return existing["uuid"]
    sha, content_path, size = store_payload_bytes(
        build_payload(att, pages, seconds, model)
    )
    uuid = generate_soil_uuid()
    soil.create_fact(Fact(
        uuid=uuid,
        _type="Document",
        realized_at=datetime.now(timezone.utc).isoformat(),
        canonical_at=datetime.now(timezone.utc).isoformat(),
        data={
            "label": f"{att.get('filename') or 'document'}.glm-ocr.json",
            "content_type": "application/json",
            "format": "glm_ocr_document",
            "sha256": sha,
            "content_path": content_path,
            "size": size,
            "pages": len(pages),
        },
        metadata={
            "provider": "remediation-dispatch",
            "source": "triage_lane",
            "derived_from": att["uuid"],
            "request_uuid": msg_meta["request_uuid"],
            "engine": "glm-ocr",
            "engine_version": model,
            # SG-9 by hand (the provider lane never imports api code):
            # a derived fact is never more visible than its source.
            "scopes": list(att.get("scopes") or []),
        },
        integrity_hash=None,
        fidelity="full",
    ))
    return uuid


def answer_request(soil, new_doc_uuid: str, msg_uuid: str) -> str:
    """The causation edge: document —result_of→ message (existing
    vocabulary; the unique (kind, source, target) constraint makes this
    idempotent)."""
    return soil.create_relation(SystemRelation(
        uuid=generate_soil_uuid(),
        kind="result_of",
        source=new_doc_uuid,
        source_type="item",
        target=msg_uuid,
        target_type="item",
        created_at=current_day(),
    ))


def supersede_old_document(soil, old_doc_uuid: str, new_doc_uuid: str) -> bool:
    """Point the old Document's superseded_by column at the successor —
    THE staleness surface (api rows/detail/?document_stale + artilab
    strip). Only when the old doc is still live (a second remediation
    chain already superseded it → leave that chain alone). Raw UPDATE +
    explicit commit: the column is outside the content-hash (data only)."""
    if not old_doc_uuid:
        return False
    conn = soil._get_connection()
    row = conn.execute(
        "SELECT superseded_by FROM item WHERE uuid IN (?, ?)",
        (uid_plain(old_doc_uuid), uid_prefixed(old_doc_uuid)),
    ).fetchone()
    if row is None or row["superseded_by"]:
        return False
    conn.execute(
        "UPDATE item SET superseded_by = ? WHERE uuid IN (?, ?)",
        (new_doc_uuid, uid_plain(old_doc_uuid), uid_prefixed(old_doc_uuid)),
    )
    conn.commit()
    # Note: this UPDATE fires the change_log item-update trigger
    # (superseded_by IS in its guard) — an item-update feed row per
    # remediation is expected; this lane consumes inserts only, so no
    # feedback loop.
    return True


def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else uuid


def uid_prefixed(uuid: str) -> str:
    return uuid if uuid.startswith("soil_") else f"soil_{uuid}"


def rederive_artifact(new_doc_uuid: str, att_uuid: str, old_doc_uuid: str | None,
                      markdown: str, pages: int) -> str | None:
    """Re-derive the flagged artifact from the new Document (the loop's
    last hop): content + extraction block + doc_class re-run + the
    source pointer MOVED to the live Document (which is what clears the
    stale surface — new doc is live, artifact derives from it).

    Finds the live artifact via the OLD document_uuid (falling back to
    the attachment linkage for requests minted before any Document
    existed). Returns the artifact uuid, or None when nothing points
    here (the request still gets its outcome — the artifact link is
    best-effort re-derivation).
    """
    with get_core() as core:
        row = None
        if old_doc_uuid:
            row = core._get_conn().execute(
                """SELECT uuid, data FROM entity
                   WHERE type = 'Artifact' AND superseded_by IS NULL
                     AND json_extract(data, '$.source.document_uuid') IN (?, ?)""",
                (uid_plain(old_doc_uuid), uid_prefixed(old_doc_uuid)),
            ).fetchone()
        if row is None:
            row = core._get_conn().execute(
                """SELECT uuid, data FROM entity
                   WHERE type = 'Artifact' AND superseded_by IS NULL
                     AND json_extract(data, '$.source.file_uuid') IN (?, ?)""",
                (uid_plain(att_uuid), uid_prefixed(att_uuid)),
            ).fetchone()
        if row is None:
            return None
        artifact_uuid = row["uuid"]
        data = json.loads(row["data"]) if row["data"] else {}
        source = data.get("source") or {}
        source["document_uuid"] = new_doc_uuid
        data["source"] = source
        classification = doc_class.classify(markdown)
        data["content"] = markdown
        data["content_type"] = "text/markdown"
        # Derived-data invariant: content change without recomputed rows
        # drops stale `tables` so the artifact surfaces loudly as unextracted.
        data.pop("tables", None)
        data["doc_class"] = classification["doc_class"]
        data["classification"] = {
            "method": "rules-v2",
            "confidence": classification.get("confidence"),
            "evidence": classification.get("evidence", []),
            "structure": classification.get("structure", {}),
            "institution": classification.get("institution"),
            "period": classification.get("period"),
            "classified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        data["extraction"] = {
            "engine": "glm-ocr",
            "version": "remediation",
            "pages": pages,
            "truncated": len(markdown) >= MAX_CONTENT_CHARS,
        }
        core.entity.update_data(artifact_uuid, data)
        core._get_conn().commit()
    return artifact_uuid


def load_message(soil, msg_uuid: str):
    conn = soil._get_connection()
    return conn.execute(
        "SELECT uuid, data, metadata, realized_at FROM item "
        "WHERE _type = 'Message' AND uuid IN (?, ?)",
        (uid_plain(msg_uuid), uid_prefixed(msg_uuid)),
    ).fetchone()


def is_answered(soil, msg_uuid: str) -> bool:
    """Graph idempotency: any result_of edge answering this message means
    the request is handled (its outcome may itself be superseded — the
    ANSWER is still the answer)."""
    conn = soil._get_connection()
    row = conn.execute(
        "SELECT 1 FROM system_relation WHERE kind = 'result_of' "
        "AND target IN (?, ?) LIMIT 1",
        (uid_plain(msg_uuid), uid_prefixed(msg_uuid)),
    ).fetchone()
    return row is not None


# ============================================================================
# The handler + the tick
# ============================================================================

def load_attachment(soil, att_uuid: str):
    """The source File fact for a remediation request — resolved to its
    LIVE generation before the SG-9 scope copy. A relabel is a new
    superseding version, so the operator's decision lives on the live
    row; the stale row a request happened to reference minted payloads
    with pre-decision scopes (5+ Triage payloads on decided Finances
    trees, 12-05 evening — requests from 11-30 referenced Files amended
    v1→v4 since). resolve_live is the canonical walker (the api's
    current_labels shares it); unknown uuids resolve to themselves and
    keep the 'not found' failure below."""
    live_uuid, _chain = resolve_live(soil, att_uuid)
    conn = soil._get_connection()
    return conn.execute(
        "SELECT uuid, data, metadata FROM item "
        "WHERE _type = 'File' AND uuid IN (?, ?)",
        (uid_plain(live_uuid), uid_prefixed(live_uuid)),
    ).fetchone()


def _handle(soil, msg_row, req: dict) -> dict:
    """One remediation request through the D7 pass.

    Returns {status: 'ok'|'failed', ...}. 'ok' covers the full loop:
    superseding Document minted (or found idempotently), old Document
    superseded, result_of written, artifact re-derived (or absent).
    Raises nothing — failures come back as {status: 'failed', reason}.
    """
    msg_uuid = msg_row["uuid"]
    att_row = load_attachment(soil, req["file_uuid"])
    if att_row is None:
        return {"status": FAILED, "reason": "source attachment not found"}
    att_meta = json.loads(att_row["metadata"]) if att_row["metadata"] else {}
    att_data = json.loads(att_row["data"]) if att_row["data"] else {}
    att = {
        # Historical pointer from the request (house rule: pointers stay
        # capture-time, readers resolve — api chains.py matches derived_from
        # per generation; the rederive fallback matches recorded
        # source.file_uuid). load_attachment resolved LIVE only for the
        # scope copy below; the uuid must not move.
        "uuid": uid_prefixed(req["file_uuid"]),
        "filename": att_data.get("filename"),
        "sha": att_data.get("sha256"),
        "content_path": att_data.get("content_path"),
        "scopes": att_meta.get("scopes") or [],
    }

    pdf_path = attachment_bytes_path(att)
    n_pages = pdf_page_count(pdf_path)
    if n_pages is not None and n_pages > MAX_REMEDIATION_PAGES:
        return {
            "status": FAILED,
            "reason": f"{n_pages} pages > cap {MAX_REMEDIATION_PAGES} — "
                      "not a remediable scan (ingest never mints these)",
        }
    pages, seconds = ocr_pdf(pdf_path)
    if not any(p["text"].strip() for p in pages):
        return {"status": FAILED, "reason": "glm-ocr produced no text"}

    markdown = build_markdown(pages)
    model = os.environ.get("GLMOCR_MODEL") or "glm-ocr:q8_0"
    msg_meta = {"request_uuid": uid_prefixed(msg_uuid)}

    # The tick's soil handle is passed in — a nested get_soil() inside an
    # active context breaks the store's context flag (live gotcha).
    new_doc_uuid = mint_document(soil, att, pages, seconds, model, msg_meta)
    supersede_old_document(soil, req.get("document_uuid"), new_doc_uuid)
    answer_request(soil, new_doc_uuid, uid_prefixed(msg_uuid))
    # COMMIT NOW: create_fact/create_relation are bare INSERTs (legacy
    # isolation leaves an implicit txn open) — an uncommitted write here
    # would hold the WAL writer lock across the NEXT message's
    # minutes-long GLM-OCR pass and lock out every other writer.
    soil._get_connection().commit()

    artifact_uuid = rederive_artifact(
        new_doc_uuid, att["uuid"], req.get("document_uuid"), markdown, len(pages)
    )
    log(f"  minted {uid_prefixed(new_doc_uuid)[:19]}… "
        f"({len(pages)}pp, {seconds}s) artifact="
        f"{f'core_{artifact_uuid}'[:19] if artifact_uuid else 'none'}…")
    return {"status": OK, "document_uuid": new_doc_uuid,
            "artifact_uuid": artifact_uuid}


def sweep_queue(soil, state: TickState) -> tuple[list[tuple[int, str]], int]:
    """The tick's work queue + the sweep's high-water mark.

    Returns (queue, swept_through): queue = change_log rows after the
    checkpoint that are item-inserts of triage-lane remediation Messages
    (by seq order); swept_through = the highest seq examined — non-lane
    rows resolve trivially, so the checkpoint may pass them once the
    queue is resolved. Rows whose fact has been deleted since
    publication are skipped.
    """
    queue: list[tuple[int, str]] = []
    cursor = state.checkpoint
    while True:
        rows = soil.changes_since(cursor, limit=SWEEP_LIMIT)
        if not rows:
            break
        for r in rows:
            cursor = max(cursor, int(r["seq"]))
            if r["tbl"] != "item" or r["kind"] != "insert":
                continue
            row = soil._get_connection().execute(
                "SELECT data, metadata FROM item WHERE uuid = ?", (r["uuid"],)
            ).fetchone()
            if row is None:
                continue
            try:
                meta = json.loads(row["metadata"]) if row["metadata"] else {}
            except json.JSONDecodeError:
                continue
            if meta.get("protocol") != PROTOCOL or meta.get("lane") != LANE:
                continue
            if uid_prefixed(r["uuid"]) in state.parked:
                continue
            queue.append((int(r["seq"]), r["uuid"]))
        if len(rows) < SWEEP_LIMIT:
            break
    return queue, cursor


def run_tick() -> int:
    """One dispatcher tick. Returns a process exit code."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock = open(LOCK_FILE, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another dispatch tick holds the lock — exiting")
        return 0

    state = TickState.load()
    started = time.monotonic()

    with get_soil() as soil:
        if state.checkpoint <= 0:
            # First run (or state reset): the lane starts from NOW —
            # history is not re-processed.
            state.checkpoint = soil.max_change_seq()
            log(f"checkpoint initialized at {state.checkpoint}")
            state.save()

        queue, swept_through = sweep_queue(soil, state)
        if queue:
            log(f"{len(queue)} remediation request(s) queued")

        # Checkpoint bookkeeping: non-lane rows resolve trivially (the
        # sweep has classified every row it saw), lane rows resolve by
        # being handled / answered / parked. Any unresolved row pins the
        # checkpoint below itself — the next tick re-sweeps it.
        resolved_through = state.checkpoint
        completed = True
        for seq, msg_uuid in queue:
            if time.monotonic() - started > BUDGET_S:
                log(f"budget ({BUDGET_S}s) exhausted — remaining rows "
                    f"re-sweep next tick")
                completed = False
                break
            if is_answered(soil, msg_uuid):
                resolved_through = max(resolved_through, seq)
                continue  # replay of an already-handled request — no-op
            msg_row = load_message(soil, msg_uuid)
            if msg_row is None:
                resolved_through = max(resolved_through, seq)
                continue  # deleted since publication
            req = parse_request(msg_row)
            if req is None:
                # Malformed requests are deterministic — retrying cannot
                # heal them; park at once (dead letter, stays pending in
                # the graph for the operator to see).
                state.park(msg_uuid, "malformed request body")
                state.save()
                resolved_through = max(resolved_through, seq)
                log(f"  parked {msg_uuid[:19]}… (malformed request body)")
                continue

            if req.get("engine") == MANUAL_ENGINE:
                state.park(msg_uuid, "manual review stage — ZCode agent queue")
                state.save()
                resolved_through = max(resolved_through, seq)
                log(f"  parked {msg_uuid[:19]}… — manual review queue (ZCode agent)")
                continue

            try:
                result = _handle(soil, msg_row, req)
            except Exception as e:  # a crashing handler is a failed attempt
                result = {"status": FAILED, "reason": f"{type(e).__name__}: {e}"}
            if result["status"] == OK:
                state.attempts.pop(msg_uuid, None)
                state.save()
                resolved_through = max(resolved_through, seq)
            else:
                attempts = state.note_attempt(msg_uuid)
                log(f"  attempt {attempts}/{MAX_ATTEMPTS} failed: {result.get('reason')}")
                if attempts >= MAX_ATTEMPTS:
                    state.park(msg_uuid, result.get("reason", "repeated failures"))
                    state.save()
                    resolved_through = max(resolved_through, seq)
                    log(f"  parked {msg_uuid[:19]}… — dead letter (stays pending in graph)")
                    continue
                completed = False  # pin the checkpoint; retry next tick
                break

        if completed:
            resolved_through = max(resolved_through, swept_through)
        state.checkpoint = max(state.checkpoint, resolved_through)
        state.save()
    return 0


def main() -> int:
    return run_tick()


if __name__ == "__main__":
    sys.exit(main())
