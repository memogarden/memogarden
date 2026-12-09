"""Backfill embedded `tables[]` into live statement Core Artifacts and audit
extraction accuracy against source DoclingDocument JSONs.

Supports statement row extraction for the transaction reconciliation workflow:
  - Read-only default (`--dry`): opens `core.db` and `soil.db` via SQLite URI
    `mode=ro`, resolves each live `doc_class = 'statement'` artifact to its
    DoclingDocument JSON, runs `row_extractor.extract_tables`, and reports exact
    counts without taking write locks.
  - Write mode (`--apply`): persists `tables[]` into each live statement
    Artifact via `system.core.get_core()` -> `core.entity.update_data()`.
    Idempotent by default (skips artifacts already carrying `"tables"` unless
    `--force` is supplied).
  - Accuracy verification (`--audit`, `--audit-json`, `--sample-md`): runs
    `row_extractor.audit_tables` across the statement corpus — preferring each
    artifact's STORED `tables[]` (what reconciliation consumes; stable under
    PDF-verified repairs, recorded as `audit_source: "stored"`) and falling
    back to a fresh `extract_tables` preview when no tables are stored yet
    (`audit_source: "fresh"`) — summarizes checksum verification and anomalies
    by product family, prints every failing statement in full, and generates a
    markdown gold-sample audit pack for operator eyeball review against
    source PDFs.
  - Missing-docling recovery (`--convert-missing`): locates the source PDF via
    `source.file_uuid` (following `superseded_by`) or `source.sha256`, converts
    it via the docling worker, persists a Soil `Document` fact, and extracts
    tables from the returned document payload.

Usage:
    python backfill_tables.py [--dry | --apply [--force]] [--audit]
                              [--audit-json PATH] [--sample-md PATH]
                              [--convert-missing] [--data-dir PATH]
                              [--uuid ARTIFACT_UUID]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

_SCRIPT_DIR = str(Path(__file__).parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import row_extractor  # noqa: E402

SOURCE_KINDS = (
    "direct_live",
    "superseded_chain",
    "sibling_by_sha256",
    "converted",
    "missing",
)

SOURCE_KIND_LABELS = {
    "direct_live": "Direct live docling_document",
    "superseded_chain": "Superseded docling_document chain",
    "sibling_by_sha256": "GLM-OCR sibling by PDF sha256",
    "converted": "Converted on demand (--convert-missing)",
    "missing": "Missing (no on-disk docling JSON)",
}

PRODUCT_FAMILY_ORDER = (
    "DBS POSB Consolidated",
    "UOB One Account",
    "UOB Combine",
    "UOB Personal Credit Card",
    "DBS Visa Debit Card",
    "DBS Cashline",
)

_NON_SGD_FX_RE = re.compile(
    r"\b(?:USD|EUR|GBP|JPY|AUD|CAD|CHF|HKD|MYR|THB|CNY|RMB|KRW|TWD|IDR|PHP|VND|NZD|INR)\b"
)
_CR_MARKER_RE = re.compile(r"\bCR\b", re.I)
_MAX_CHAIN_HOPS = 64


# ============================================================================
# Path, URI, and UUID helpers
# ============================================================================

def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else uuid


def uid_prefixed(uuid: str) -> str:
    return uuid if uuid.startswith("soil_") else f"soil_{uuid}"


def uid_pair(uuid: str) -> tuple[str, str]:
    plain = uid_plain(uuid)
    return plain, f"soil_{plain}"


def resolve_data_dir(data_dir_arg: str | None = None) -> Path:
    """Resolve the MemoGarden data directory from CLI arg, env, or default."""
    if data_dir_arg:
        return Path(data_dir_arg).expanduser()
    env_dir = os.environ.get("MEMOGARDEN_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    return Path.home() / ".local/share/memogarden"


def resolve_att_root(data_dir: Path, *, data_dir_explicit: bool = False) -> Path:
    """Resolve the attachment store root directory."""
    if data_dir_explicit:
        return data_dir / "attachments"
    env_att = os.environ.get("MEMOGARDEN_ATTACHMENT_STORE")
    if env_att:
        return Path(env_att).expanduser()
    return data_dir / "attachments"


def open_ro_sqlite(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite database strictly read-only via URI (`mode=ro`) so dry
    runs and audits never take write locks or create missing files."""
    encoded = quote(str(db_path.resolve()), safe="/")
    conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_json_obj(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw or not isinstance(raw, str):
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


# ============================================================================
# Read-only DoclingDocument JSON resolution
# ============================================================================

def _fetch_soil_item(
    soil_conn: sqlite3.Connection,
    item_uuid: str,
) -> sqlite3.Row | None:
    return soil_conn.execute(
        """SELECT uuid, _type, data, metadata, superseded_by, realized_at, canonical_at
           FROM item
           WHERE uuid IN (?, ?)
           LIMIT 1""",
        uid_pair(item_uuid),
    ).fetchone()


def _safe_store_file(att_root: Path, content_path: Any) -> Path | None:
    if not content_path or not isinstance(content_path, str):
        return None
    root = att_root.resolve()
    try:
        candidate = (root / content_path).resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(root):
        return None
    if not candidate.is_file():
        return None
    return candidate


def _load_docling_json(
    att_root: Path,
    item_data: dict[str, Any],
) -> dict[str, Any] | None:
    if item_data.get("format") != "docling_document":
        return None
    path = _safe_store_file(att_root, item_data.get("content_path"))
    if path is None:
        return None
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def resolve_docling_json(
    soil_conn: sqlite3.Connection,
    att_root: Path,
    artifact_data: dict[str, Any],
) -> tuple[dict[str, Any] | None, str, str | None]:
    """Resolve a live statement Artifact to its on-disk DoclingDocument JSON.

    Returns `(doc_dict | None, source_kind, doc_uuid)` where `source_kind` is:
      - `"direct_live"`: `source.document_uuid` is a live `docling_document`
        with on-disk JSON.
      - `"superseded_chain"`: `source.document_uuid` is a superseded
        `docling_document` whose chain tip (or own/ancestor `content_path`) is
        a `docling_document` with on-disk JSON.
      - `"sibling_by_sha256"`: artifact currently points to `glm_ocr_document`
        (or a non-docling / missing document), resolved via a `docling_document`
        Document in Soil whose `metadata.derived_from` points to a `File` fact
        sharing `source.sha256` (preferring live `superseded_by IS NULL`, else
        latest) with on-disk JSON.
      - `"missing"`: no on-disk `docling_document` JSON found.
    """
    source = artifact_data.get("source") or {}
    doc_uuid = source.get("document_uuid")

    if doc_uuid:
        row = _fetch_soil_item(soil_conn, str(doc_uuid))
        if row is not None:
            row_data = _parse_json_obj(row["data"])
            if row_data.get("format") == "docling_document":
                if row["superseded_by"] is None:
                    doc = _load_docling_json(att_root, row_data)
                    if doc is not None:
                        return doc, "direct_live", row["uuid"]
                else:
                    chain = [row]
                    seen = {uid_plain(row["uuid"])}
                    cur = row
                    while cur["superseded_by"] and len(chain) < _MAX_CHAIN_HOPS:
                        nxt = _fetch_soil_item(soil_conn, str(cur["superseded_by"]))
                        if nxt is None or uid_plain(nxt["uuid"]) in seen:
                            break
                        seen.add(uid_plain(nxt["uuid"]))
                        chain.append(nxt)
                        cur = nxt
                    for node in reversed(chain):
                        node_data = _parse_json_obj(node["data"])
                        doc = _load_docling_json(att_root, node_data)
                        if doc is not None:
                            return doc, "superseded_chain", node["uuid"]

    sha = source.get("sha256")
    if sha:
        file_rows = soil_conn.execute(
            """SELECT uuid FROM item
               WHERE _type = 'File'
                 AND json_extract(data, '$.sha256') = ?""",
            (str(sha),),
        ).fetchall()
        file_variants: list[str] = []
        seen_variants: set[str] = set()
        for frow in file_rows:
            for variant in uid_pair(frow["uuid"]):
                if variant not in seen_variants:
                    seen_variants.add(variant)
                    file_variants.append(variant)
        if file_variants:
            placeholders = ", ".join("?" for _ in file_variants)
            doc_rows = soil_conn.execute(
                f"""SELECT uuid, data, superseded_by, realized_at
                    FROM item
                    WHERE _type = 'Document'
                      AND json_extract(data, '$.format') = 'docling_document'
                      AND json_extract(metadata, '$.derived_from') IN ({placeholders})
                    ORDER BY (superseded_by IS NULL) DESC, realized_at DESC, uuid DESC""",
                file_variants,
            ).fetchall()
            for drow in doc_rows:
                ddata = _parse_json_obj(drow["data"])
                doc = _load_docling_json(att_root, ddata)
                if doc is not None:
                    return doc, "sibling_by_sha256", drow["uuid"]

    return None, "missing", None


# ============================================================================
# Optional missing-PDF conversion (--convert-missing)
# ============================================================================

def resolve_source_pdf(
    soil_conn: sqlite3.Connection,
    att_root: Path,
    artifact_data: dict[str, Any],
) -> tuple[Path | None, str | None, str | None, str | None, str | None]:
    """Locate the source PDF for an artifact lacking a DoclingDocument JSON.

    Checks `source.file_uuid` (following `superseded_by` to live tip) first,
    then falls back to `source.sha256` (Soil `File` facts and direct
    content-addressed store path).

    Returns `(pdf_path, file_uuid, filename, sha256, canonical_at)`.
    """
    source = artifact_data.get("source") or {}
    fallback_name = artifact_data.get("label") or "statement.pdf"
    source_sha = source.get("sha256")

    file_uuid = source.get("file_uuid")
    if file_uuid:
        row = _fetch_soil_item(soil_conn, str(file_uuid))
        if row is not None:
            chain = [row]
            seen = {uid_plain(row["uuid"])}
            cur = row
            while cur["superseded_by"] and len(chain) < _MAX_CHAIN_HOPS:
                nxt = _fetch_soil_item(soil_conn, str(cur["superseded_by"]))
                if nxt is None or uid_plain(nxt["uuid"]) in seen:
                    break
                seen.add(uid_plain(nxt["uuid"]))
                chain.append(nxt)
                cur = nxt
            tip = chain[-1]
            for node in reversed(chain):
                ndata = _parse_json_obj(node["data"])
                pdf = _safe_store_file(att_root, ndata.get("content_path"))
                if pdf is not None:
                    return (
                        pdf,
                        tip["uuid"],
                        ndata.get("filename") or fallback_name,
                        ndata.get("sha256") or source_sha,
                        tip["canonical_at"] or node["canonical_at"],
                    )

    if source_sha and isinstance(source_sha, str) and len(source_sha) >= 4:
        file_rows = soil_conn.execute(
            """SELECT uuid, data, canonical_at
               FROM item
               WHERE _type = 'File'
                 AND json_extract(data, '$.sha256') = ?
               ORDER BY (superseded_by IS NULL) DESC, realized_at DESC, uuid DESC""",
            (source_sha,),
        ).fetchall()
        for frow in file_rows:
            fdata = _parse_json_obj(frow["data"])
            pdf = _safe_store_file(att_root, fdata.get("content_path"))
            if pdf is not None:
                return (
                    pdf,
                    frow["uuid"],
                    fdata.get("filename") or fallback_name,
                    source_sha,
                    frow["canonical_at"],
                )
        direct_rel = f"{source_sha[0:2]}/{source_sha[2:4]}/{source_sha}.pdf"
        direct_pdf = _safe_store_file(att_root, direct_rel)
        if direct_pdf is not None:
            return (
                direct_pdf,
                str(file_uuid) if file_uuid else None,
                fallback_name,
                source_sha,
                None,
            )

    return None, None, None, None, None


def convert_missing_docling(
    soil_conn: sqlite3.Connection,
    att_root: Path,
    artifact_data: dict[str, Any],
    *,
    timeout_s: int | None = None,
) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Convert a missing statement PDF via the docling worker and persist its
    Document fact in Soil.

    Returns `(doc_dict | None, doc_uuid | None, error_msg | None)`.
    """
    pdf_path, file_uuid, filename, sha, canonical_at = resolve_source_pdf(
        soil_conn, att_root, artifact_data
    )
    if pdf_path is None:
        return None, None, "source PDF not found under attachment store"

    # Lazy imports keep `--dry --audit` free of system/ingest side effects.
    import ingest_documents
    from system.core import get_core
    from system.soil import get_soil

    ingest_documents.STORE_ROOT = att_root
    eff_timeout = timeout_s if timeout_s is not None else ingest_documents.SMALL_TIMEOUT_S
    try:
        resp = ingest_documents.worker_convert(pdf_path, eff_timeout)
    except (OSError, RuntimeError, ValueError) as exc:
        return None, None, f"worker_convert failed: {exc}"

    if resp.get("status") != "ok":
        return None, None, f"worker status={resp.get('status')}: {resp.get('error')}"
    doc = resp.get("document")
    if not isinstance(doc, dict):
        return None, None, "worker response missing document payload"

    doc_uuid: str | None = None
    if file_uuid:
        with get_core() as core:
            triage = ingest_documents.triage_scope_uuid(core) or ""
        canonical = canonical_at or datetime.now(timezone.utc).isoformat()
        with get_soil() as soil:
            doc_uuid, _doc_path, _doc_size = ingest_documents.make_document_fact(
                soil,
                resp,
                file_uuid,
                filename or pdf_path.name,
                sha or ingest_documents.sha256_of(pdf_path),
                canonical,
                triage,
                source="backfill_tables",
            )
            soil._get_connection().commit()

    return doc, doc_uuid, None


# ============================================================================
# Product-family classification & corpus scanning
# ============================================================================

def classify_product_family(artifact_data: dict[str, Any]) -> str:
    """Bucket a statement Artifact into its human-readable product family for
    audit reporting and gold-sample selection."""
    label = (artifact_data.get("label") or "").lower()
    origin = ((artifact_data.get("source") or {}).get("origin_path") or "").lower()
    head = (artifact_data.get("content") or "")[:1200].lower()
    inst = (artifact_data.get("classification") or {}).get("institution") or ""
    name_text = f"{label} {origin}"

    if "cashline" in name_text or "dbs cashline" in head:
        return "DBS Cashline"
    if "debit card" in name_text or "visa debit card" in head:
        return "DBS Visa Debit Card"
    if "personal credit card" in name_text or "credit card(s) statement" in head:
        return "UOB Personal Credit Card"
    if "combine statement" in name_text or "portfolio overview as at" in head:
        return "UOB Combine"
    if "one account" in name_text or "one account" in head:
        return "UOB One Account"
    if (
        "consolidated statement" in name_text
        or "dbsposbconsolidatedstatement" in name_text
        or "dbs_posb" in name_text
        or "consolidated statement" in head
        or ("account summary as at" in head and ("dbs" in head or "posb" in head or inst == "DBS POSB"))
    ):
        return "DBS POSB Consolidated"
    return f"{inst} Statement" if inst else "Other"


def load_live_statements(
    core_conn: sqlite3.Connection,
) -> list[tuple[str, dict[str, Any]]]:
    """Fetch all live `doc_class = 'statement'` Core Artifacts."""
    rows = core_conn.execute(
        """SELECT uuid, data
           FROM entity
           WHERE type = 'Artifact'
             AND superseded_by IS NULL
             AND json_extract(data, '$.doc_class') = 'statement'
           ORDER BY uuid"""
    ).fetchall()
    return [(row["uuid"], _parse_json_obj(row["data"])) for row in rows]


def process_statements(
    core_conn: sqlite3.Connection,
    soil_conn: sqlite3.Connection,
    att_root: Path,
    *,
    apply_mode: bool = False,
    force: bool = False,
    run_audit: bool = False,
    convert_missing: bool = False,
    convert_timeout_s: int | None = None,
    keep_tables: bool = False,
    only_uuid: str | None = None,
) -> tuple[list[dict[str, Any]], list[tuple[str, list[dict[str, Any]]]]]:
    """Read-only extraction + optional audit pass over all live statement
    Artifacts.

    `only_uuid` scopes the pass to ONE artifact (targeted repair mode —
    keeps `--apply --force` from rewriting the whole corpus).

    Returns `(records, pending_updates)` where `pending_updates` holds
    `(artifact_uuid, extracted_tables)` pairs ready for `--apply`.
    """
    statements = load_live_statements(core_conn)
    if only_uuid:
        statements = [(u, d) for u, d in statements if u == only_uuid]
    records: list[dict[str, Any]] = []
    pending_updates: list[tuple[str, list[dict[str, Any]]]] = []

    for artifact_uuid, data in statements:
        cls = data.get("classification") or {}
        src = data.get("source") or {}
        ext = data.get("extraction") or {}
        had_existing = "tables" in data
        existing_tables = data.get("tables") if isinstance(data.get("tables"), list) else None
        family = classify_product_family(data)

        doc, source_kind, doc_uuid = resolve_docling_json(soil_conn, att_root, data)
        convert_error: str | None = None
        if doc is None and convert_missing:
            c_doc, c_uuid, convert_error = convert_missing_docling(
                soil_conn, att_root, data, timeout_s=convert_timeout_s
            )
            if c_doc is not None:
                doc = c_doc
                source_kind = "converted"
                doc_uuid = c_uuid

        tables: list[dict[str, Any]] | None = None
        audit: dict[str, Any] | None = None
        audit_source: str | None = None

        if doc is None:
            action = "missing_docling"
            if existing_tables is not None:
                tables = existing_tables
            if run_audit:
                audit = {
                    "status": "missing",
                    "checks_passed": 0,
                    "checks_failed": 0,
                    "total_tables": len(tables) if tables else 0,
                    "total_rows": sum(len(t.get("rows") or []) for t in tables) if tables else 0,
                    "stmt_period": cls.get("period"),
                    "failures": [],
                    "anomalies": [],
                }
        else:
            skip_write = had_existing and not force
            if skip_write and not run_audit and not keep_tables:
                tables = existing_tables or []
                action = "skipped"
            else:
                extracted = row_extractor.extract_tables(
                    doc,
                    period=cls.get("period"),
                    institution=cls.get("institution"),
                )
                if skip_write:
                    action = "skipped"
                    if existing_tables is not None:
                        # Stored `tables[]` are what reconciliation consumes —
                        # audit them instead of a fresh re-extraction so the
                        # audit stays stable under PDF-verified repairs (a
                        # still-fused docling grid would otherwise reproduce
                        # the pre-repair rows). Fresh extraction remains the
                        # backfill preview for artifacts without stored tables.
                        tables = existing_tables
                        audit_source = "stored"
                    else:
                        tables = extracted
                        audit_source = "fresh"
                else:
                    action = "pending_update" if apply_mode else "would_update"
                    tables = extracted
                    audit_source = "fresh"
                    pending_updates.append((artifact_uuid, extracted))
                if run_audit:
                    audit = row_extractor.audit_tables(
                        doc,
                        tables,
                        period=cls.get("period"),
                    )

        total_tables = len(tables) if tables is not None else 0
        total_rows = sum(len(t.get("rows") or []) for t in tables) if tables is not None else 0
        inferred_period = (
            audit.get("stmt_period")
            if audit and audit.get("stmt_period")
            else cls.get("period")
        )

        rec: dict[str, Any] = {
            "uuid": artifact_uuid,
            "label": data.get("label") or "",
            "origin_path": src.get("origin_path") or "",
            "product_family": family,
            "institution": cls.get("institution"),
            "classification_period": cls.get("period"),
            "inferred_period": inferred_period,
            "extraction_engine": ext.get("engine"),
            "docling_source": source_kind,
            "docling_doc_uuid": doc_uuid,
            "audit_source": audit_source,
            "had_existing_tables": had_existing,
            "action": action,
            "total_tables": total_tables,
            "total_rows": total_rows,
        }
        if convert_error:
            rec["convert_error"] = convert_error
        if audit is not None:
            rec["audit"] = audit
        if keep_tables:
            rec["_tables"] = tables or []
        records.append(rec)

    return records, pending_updates


def _carry_row_annotations(
    old_tables: list[dict[str, Any]] | None,
    new_tables: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Carry row-level human annotations across a re-extraction.

    `meaning` (stmt.meaning) rides rows but is NOT extraction output — a
    force re-extract must not silently drop it. Rows are matched by
    (table_fp, ord) — both stable because the source docling grid is the
    same — and only when the row's extraction content is identical
    (desc, amount, direction, currency, raw_cells): a changed date/key is
    exactly the expected diff, changed CONTENT is not. Returns the merged
    tables and a {carried, dropped} counter (dropped = meanings whose row
    no longer exists or changed content — reported, never guessed).
    """
    stats = {"carried": 0, "dropped": 0}
    if not isinstance(old_tables, list):
        return new_tables, stats
    old_by_pos: dict[tuple[str, int], dict[str, Any]] = {}
    for t in old_tables or []:
        for r in t.get("rows") or []:
            if r.get("meaning"):
                old_by_pos[(t.get("table_fp"), r.get("ord"))] = r
    if not old_by_pos:
        return new_tables, stats
    carried_keys: set[tuple[str, int]] = set()
    for t in new_tables:
        for r in t.get("rows") or []:
            if r.get("meaning"):
                continue
            old = old_by_pos.get((t.get("table_fp"), r.get("ord")))
            if old is None:
                continue
            same = (
                old.get("desc") == r.get("desc")
                and old.get("amount") == r.get("amount")
                and old.get("direction") == r.get("direction")
                and old.get("currency") == r.get("currency")
                and old.get("raw_cells") == r.get("raw_cells")
            )
            if same:
                r["meaning"] = old["meaning"]
                stats["carried"] += 1
                carried_keys.add((t.get("table_fp"), r.get("ord")))
    stats["dropped"] = len(old_by_pos) - len(carried_keys)
    return new_tables, stats


def apply_updates(
    pending_updates: list[tuple[str, list[dict[str, Any]]]],
    records: list[dict[str, Any]],
    *,
    force: bool = False,
) -> tuple[int, int]:
    """Persist computed `tables[]` to Core Artifacts via `system.core.get_core()`.

    Re-reads each entity fresh before updating so concurrent metadata changes
    are never clobbered. A force overwrite carries row `meaning` annotations
    over from the stored tables (`_carry_row_annotations`). Returns
    `(updated_count, concurrent_skipped_count)`.
    """
    if not pending_updates:
        return 0, 0

    from system.core import get_core

    rec_by_uuid = {r["uuid"]: r for r in records}
    updated = 0
    skipped = 0

    with get_core() as core:
        for artifact_uuid, tables in pending_updates:
            entity = core.entity.get_by_id(artifact_uuid)
            if not entity:
                skipped += 1
                if artifact_uuid in rec_by_uuid:
                    rec_by_uuid[artifact_uuid]["action"] = "skipped"
                continue
            raw_data = entity.get("data")
            data = _parse_json_obj(raw_data)
            if not force and "tables" in data:
                skipped += 1
                if artifact_uuid in rec_by_uuid:
                    rec_by_uuid[artifact_uuid]["action"] = "skipped"
                continue
            if force and isinstance(data.get("tables"), list):
                tables, ann_stats = _carry_row_annotations(data["tables"], tables)
                if ann_stats["carried"] or ann_stats["dropped"]:
                    print(f"  {artifact_uuid[:8]}: meanings "
                          f"carried={ann_stats['carried']} "
                          f"dropped={ann_stats['dropped']}")
            data["tables"] = tables
            core.entity.update_data(artifact_uuid, data)
            updated += 1
            if artifact_uuid in rec_by_uuid:
                rec_by_uuid[artifact_uuid]["action"] = "updated"
        if hasattr(core, "_get_conn"):
            core._get_conn().commit()

    return updated, skipped


# ============================================================================
# Aggregation & reporting
# ============================================================================

def summarize_results(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build aggregate counts across statement records."""
    source_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()
    anomaly_counts: Counter[str] = Counter()
    audit_source_counts: Counter[str] = Counter()
    by_family: dict[str, dict[str, Any]] = {}

    total_tables = 0
    total_rows = 0
    checks_passed = 0
    checks_failed = 0
    statements_with_anomalies = 0

    for rec in records:
        source_counts[rec["docling_source"]] += 1
        action_counts[rec["action"]] += 1
        total_tables += rec["total_tables"]
        total_rows += rec["total_rows"]

        fam = rec["product_family"]
        fstat = by_family.setdefault(
            fam,
            {
                "total": 0,
                "pass": 0,
                "unchecked": 0,
                "fail": 0,
                "missing": 0,
                "tables": 0,
                "rows": 0,
                "anomalies": 0,
            },
        )
        fstat["total"] += 1
        fstat["tables"] += rec["total_tables"]
        fstat["rows"] += rec["total_rows"]

        audit = rec.get("audit")
        if audit is not None:
            st = audit["status"]
            status_counts[st] += 1
            if st in fstat:
                fstat[st] += 1
            checks_passed += audit.get("checks_passed", 0)
            checks_failed += audit.get("checks_failed", 0)
        anoms = audit.get("anomalies") or []
        if anoms:
            statements_with_anomalies += 1
            fstat["anomalies"] += len(anoms)
            for a in anoms:
                anomaly_counts[a.get("kind") or "unknown"] += 1

        if rec.get("audit_source"):
            audit_source_counts[rec["audit_source"]] += 1

    ordered_families: dict[str, dict[str, Any]] = {}
    for fam in PRODUCT_FAMILY_ORDER:
        if fam in by_family:
            ordered_families[fam] = by_family[fam]
    for fam in sorted(by_family):
        if fam not in ordered_families:
            ordered_families[fam] = by_family[fam]

    return {
        "total_statements": len(records),
        "docling_sources": {k: source_counts.get(k, 0) for k in SOURCE_KINDS},
        "actions": dict(sorted(action_counts.items())),
        "updated": action_counts.get("updated", 0) + action_counts.get("would_update", 0),
        "skipped": action_counts.get("skipped", 0),
        "missing_docling": action_counts.get("missing_docling", 0),
        "total_tables": total_tables,
        "total_rows": total_rows,
        "audit_status": {
            "pass": status_counts.get("pass", 0),
            "unchecked": status_counts.get("unchecked", 0),
            "fail": status_counts.get("fail", 0),
            "missing": status_counts.get("missing", 0),
        },
        "checks_passed": checks_passed,
        "checks_failed": checks_failed,
        "audit_sources": {
            "stored": audit_source_counts.get("stored", 0),
            "fresh": audit_source_counts.get("fresh", 0),
        },
        "statements_with_anomalies": statements_with_anomalies,
        "total_anomalies": sum(anomaly_counts.values()),
        "anomaly_counts": dict(sorted(anomaly_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "by_product_family": ordered_families,
    }


def _strip_internal(rec: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in rec.items() if not k.startswith("_")}


def build_audit_json(
    records: list[dict[str, Any]],
    summary: dict[str, Any],
    *,
    mode: str,
) -> dict[str, Any]:
    """Assemble the full machine-readable `--audit-json` payload."""
    failing = [
        _strip_internal(r)
        for r in records
        if (r.get("audit") or {}).get("status") == "fail"
    ]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "summary": summary,
        "failures": failing,
        "artifacts": [_strip_internal(r) for r in records],
    }


def format_audit_report(
    records: list[dict[str, Any]],
    summary: dict[str, Any],
) -> str:
    """Format console summary for `--audit`."""
    lines: list[str] = []
    st = summary["audit_status"]
    total = summary["total_statements"]
    checked = st["pass"] + st["fail"]
    pass_rate = (100.0 * st["pass"] / checked) if checked else 0.0

    lines.append("")
    lines.append("=== Statement Extraction Audit ===")
    lines.append(
        f"Status: pass={st['pass']}, unchecked={st['unchecked']}, "
        f"fail={st['fail']}, missing={st['missing']} "
        f"(total={total}, checked pass rate={pass_rate:.1f}%)"
    )
    lines.append(
        f"Checks: passed={summary['checks_passed']}, failed={summary['checks_failed']} | "
        f"Tables={summary['total_tables']}, Rows={summary['total_rows']}"
    )
    lines.append(
        "Audit input: stored tables[]="
        f"{summary['audit_sources']['stored']} (what reconciliation consumes), "
        f"fresh extraction={summary['audit_sources']['fresh']} (backfill preview)"
    )
    lines.append(
        "Docling sources: "
        + ", ".join(f"{k}={v}" for k, v in summary["docling_sources"].items())
    )

    lines.append("")
    lines.append("Per-product-family breakdown:")
    header = (
        f"  {'Product Family':<26} {'Total':>5} {'Pass':>5} {'Unchk':>5} "
        f"{'Fail':>5} {'Tables':>6} {'Rows':>7} {'Anom':>5}"
    )
    lines.append(header)
    lines.append("  " + "-" * (len(header) - 2))
    for fam, fs in summary["by_product_family"].items():
        lines.append(
            f"  {fam:<26} {fs['total']:>5} {fs['pass']:>5} {fs['unchecked']:>5} "
            f"{fs['fail']:>5} {fs['tables']:>6} {fs['rows']:>7} {fs['anomalies']:>5}"
        )

    lines.append("")
    if summary["anomaly_counts"]:
        lines.append(
            f"Anomalies: {summary['total_anomalies']} across "
            f"{summary['statements_with_anomalies']} statement(s):"
        )
        for kind, count in summary["anomaly_counts"].items():
            lines.append(f"  - {kind}: {count}")
    else:
        lines.append("Anomalies: 0")

    failing = [r for r in records if (r.get("audit") or {}).get("status") == "fail"]
    lines.append("")
    if not failing:
        lines.append("Failing statements: 0")
    else:
        lines.append(f"Failing statements ({len(failing)}):")
        for rec in failing:
            audit = rec["audit"]
            lines.append(
                f"  - {rec['uuid']} | {rec['label']} | {rec['product_family']} | "
                f"period={rec['inferred_period']} | source={rec['docling_source']} | "
                f"audit_src={rec.get('audit_source') or '?'} | "
                f"passed={audit['checks_passed']} failed={audit['checks_failed']}"
            )
            for fail in audit.get("failures") or []:
                lines.append(f"      {json.dumps(fail, ensure_ascii=False, sort_keys=True)}")

    return "\n".join(lines)


# ============================================================================
# Gold-sample selection & markdown pack (--sample-md)
# ============================================================================

def _iter_rec_rows(rec: dict[str, Any]):
    for tbl in rec.get("_tables") or []:
        for row in tbl.get("rows") or []:
            yield row


def _row_has_fx(row: dict[str, Any]) -> bool:
    if (row.get("currency") or "SGD").upper() != "SGD":
        return True
    if _NON_SGD_FX_RE.search(row.get("desc") or ""):
        return True
    return any(_NON_SGD_FX_RE.search(str(c)) for c in (row.get("raw_cells") or []))


def _row_has_cr(row: dict[str, Any]) -> bool:
    if row.get("direction") == "credit":
        return True
    return any(_CR_MARKER_RE.search(str(c)) for c in (row.get("raw_cells") or []))


def _row_has_split_dollar(row: dict[str, Any]) -> bool:
    for cell in row.get("raw_cells") or []:
        s = str(cell).strip()
        if s in ("$", "S$") or s.endswith(" $") or s.endswith(" S$"):
            return True
    return False


def _rec_traits(rec: dict[str, Any]) -> set[str]:
    traits: set[str] = set()
    rows = list(_iter_rec_rows(rec))
    if not rows:
        traits.add("empty-shell")
    else:
        traits.add("movements")
        if any(r.get("direction") == "debit" for r in rows) and any(
            r.get("direction") == "credit" for r in rows
        ):
            traits.add("debit+credit")
        if any(_row_has_fx(r) for r in rows):
            traits.add("FX")
        if any(_row_has_cr(r) for r in rows):
            traits.add("CR")
        if any(_row_has_split_dollar(r) for r in rows):
            traits.add("split-$")
    if rec.get("docling_source") == "sibling_by_sha256":
        traits.add("glm-sibling")
    if rec.get("total_tables", 0) > 1:
        traits.add("multi-table")
    return traits


def _sample_sort_key(rec: dict[str, Any], *, target_rows: int = 16) -> tuple:
    status = (rec.get("audit") or {}).get("status")
    status_rank = {"pass": 0, "unchecked": 1, "fail": 2, "missing": 3}.get(status, 4)
    n_rows = rec.get("total_rows", 0)
    # Prefer readable moderate-size statements (~6-30 rows) when movements exist
    size_pen = abs(n_rows - target_rows) if n_rows > 0 else 9999
    return (status_rank, size_pen, -(len(rec.get("_tables") or [])), rec["uuid"])


def _pick_first(
    candidates: list[dict[str, Any]],
    chosen_ids: set[str],
    predicate,
    *,
    target_rows: int = 16,
) -> dict[str, Any] | None:
    pool = [r for r in candidates if r["uuid"] not in chosen_ids and predicate(r)]
    if not pool:
        return None
    pool.sort(key=lambda r: _sample_sort_key(r, target_rows=target_rows))
    return pool[0]


def select_gold_samples(
    records: list[dict[str, Any]],
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Select 2-3 representative statements per product family covering key
    structural variants (movements, empty shells, FX, CR, split `$`, siblings)."""
    by_family: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        by_family.setdefault(rec["product_family"], []).append(rec)

    ordered_families = [f for f in PRODUCT_FAMILY_ORDER if f in by_family]
    ordered_families.extend(sorted(f for f in by_family if f not in PRODUCT_FAMILY_ORDER))

    out: list[tuple[str, list[dict[str, Any]]]] = []
    for family in ordered_families:
        pool = by_family[family]
        traits_map = {r["uuid"]: _rec_traits(r) for r in pool}
        chosen: list[dict[str, Any]] = []
        chosen_ids: set[str] = set()

        def add_pick(rec: dict[str, Any] | None, reason: str) -> None:
            if rec is None or rec["uuid"] in chosen_ids:
                return
            chosen_ids.add(rec["uuid"])
            copy = dict(rec)
            copy["_sample_reason"] = reason
            copy["_traits"] = sorted(traits_map[rec["uuid"]])
            chosen.append(copy)

        if family == "DBS POSB Consolidated":
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "debit+credit" in traits_map[r["uuid"]] and r["total_rows"] >= 4),
                "movements (debit+credit)",
            )
            add_pick(
                _pick_first(
                    pool,
                    chosen_ids,
                    lambda r: "empty-shell" in traits_map[r["uuid"]] and r["total_tables"] > 0,
                    target_rows=0,
                )
                or _pick_first(pool, chosen_ids, lambda r: "empty-shell" in traits_map[r["uuid"]], target_rows=0),
                "empty ledger shell",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "movements" in traits_map[r["uuid"]] and "multi-table" in traits_map[r["uuid"]]),
                "multi-table movements",
            )
        elif family == "UOB Personal Credit Card":
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "FX" in traits_map[r["uuid"]] and "CR" in traits_map[r["uuid"]]),
                "FX + CR rows",
            )
            if not any("FX" in traits_map[r["uuid"]] for r in chosen):
                add_pick(
                    _pick_first(pool, chosen_ids, lambda r: "FX" in traits_map[r["uuid"]]),
                    "FX rows",
                )
            if not any("CR" in traits_map[r["uuid"]] for r in chosen):
                add_pick(
                    _pick_first(pool, chosen_ids, lambda r: "CR" in traits_map[r["uuid"]]),
                    "CR rows",
                )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "glm-sibling" in traits_map[r["uuid"]] and "movements" in traits_map[r["uuid"]]),
                "GLM-OCR sibling docling",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "movements" in traits_map[r["uuid"]]),
                "representative movements",
            )
        elif family == "DBS Visa Debit Card":
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "split-$" in traits_map[r["uuid"]] and "FX" in traits_map[r["uuid"]]),
                "split-$ + FX rows",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "CR" in traits_map[r["uuid"]]),
                "CR row",
            )
            if not any("split-$" in traits_map[r["uuid"]] for r in chosen):
                add_pick(
                    _pick_first(pool, chosen_ids, lambda r: "split-$" in traits_map[r["uuid"]]),
                    "split-$ layout",
                )
            if not any("FX" in traits_map[r["uuid"]] for r in chosen):
                add_pick(
                    _pick_first(pool, chosen_ids, lambda r: "FX" in traits_map[r["uuid"]]),
                    "FX rows",
                )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "movements" in traits_map[r["uuid"]]),
                "representative movements",
            )
        elif family in ("UOB One Account", "UOB Combine"):
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "debit+credit" in traits_map[r["uuid"]] and "glm-sibling" not in traits_map[r["uuid"]]),
                "direct/chain movements",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "glm-sibling" in traits_map[r["uuid"]] and "movements" in traits_map[r["uuid"]]),
                "GLM-OCR sibling docling",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "multi-table" in traits_map[r["uuid"]] and "movements" in traits_map[r["uuid"]]),
                "multi-table movements",
            )
        elif family == "DBS Cashline":
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "debit+credit" in traits_map[r["uuid"]]),
                "movements (debit+credit)",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "movements" in traits_map[r["uuid"]]),
                "movements",
            )
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "empty-shell" in traits_map[r["uuid"]], target_rows=0),
                "empty shell",
            )
        else:
            add_pick(
                _pick_first(pool, chosen_ids, lambda r: "movements" in traits_map[r["uuid"]]),
                "representative movements",
            )

        target_count = min(3 if family in PRODUCT_FAMILY_ORDER else 2, len(pool))
        while len(chosen) < target_count:
            nxt = _pick_first(pool, chosen_ids, lambda _r: True)
            if nxt is None:
                break
            add_pick(nxt, "additional sample")

        out.append((family, chosen[:target_count]))

    return out


def _md_escape(text: Any) -> str:
    s = " ".join(str(text if text is not None else "").split())
    return s.replace("|", "\\|")


def _md_code(text: Any) -> str:
    escaped = _md_escape(text).replace("`", "'")
    return f"`{escaped}`"


def _format_rows_table(
    rows: list[dict[str, Any]],
    *,
    max_rows: int | None = 45,
    highlight_ords: set[int] | None = None,
) -> list[str]:
    """Render extracted rows side-by-side with `raw_cells` as a compact GFM table."""
    if not rows:
        return ["_No movement rows extracted (empty ledger shell)._"]

    selected_indices: list[int]
    if max_rows is None or len(rows) <= max_rows:
        selected_indices = list(range(len(rows)))
    else:
        head_n = 20
        tail_n = 10
        keep: set[int] = set(range(min(head_n, len(rows))))
        keep.update(range(max(0, len(rows) - tail_n), len(rows)))
        for idx, r in enumerate(rows):
            if (highlight_ords and r.get("ord") in highlight_ords) or (
                _row_has_fx(r) or _row_has_cr(r) or _row_has_split_dollar(r)
            ):
                keep.add(idx)
                if len(keep) >= max_rows + 15:
                    break
        selected_indices = sorted(keep)

    lines = [
        "| ord | row_key | date | dir | amount | bal | ccy | desc | raw_cells |",
        "| ---: | :---: | :---: | :---: | ---: | ---: | :---: | :--- | :--- |",
    ]
    prev_idx = -1
    for idx in selected_indices:
        if prev_idx >= 0 and idx > prev_idx + 1:
            skipped_n = idx - prev_idx - 1
            lines.append(
                f"| ... | ... | ... | ... | ... | ... | ... | "
                f"_({skipped_n} rows omitted)_ | ... |"
            )
        r = rows[idx]
        ord_str = f"**{r['ord']}**" if (highlight_ords and r.get("ord") in highlight_ords) else str(r["ord"])
        bal_str = f"{r['balance']:.2f}" if r.get("balance") is not None else "-"
        amt_str = f"{r['amount']:.2f}" if r.get("amount") is not None else "-"
        raw_str = _md_code(json.dumps(r.get("raw_cells") or [], ensure_ascii=False))
        lines.append(
            f"| {ord_str} | {_md_code(r.get('row_key'))} | "
            f"{_md_escape(r.get('date') or '-')} | {_md_escape(r.get('direction'))} | "
            f"{amt_str} | {bal_str} | {_md_escape(r.get('currency'))} | "
            f"{_md_escape(r.get('desc'))} | {raw_str} |"
        )
        prev_idx = idx

    return lines


def render_sample_markdown(
    records: list[dict[str, Any]],
    summary: dict[str, Any],
) -> str:
    """Render the complete gold-sample accuracy audit pack as markdown."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    st = summary["audit_status"]
    total = summary["total_statements"]
    checked = st["pass"] + st["fail"]
    pass_rate_checked = (100.0 * st["pass"] / checked) if checked else 0.0
    pass_rate_all = (100.0 * st["pass"] / total) if total else 0.0
    fail_rate_checked = (100.0 * st["fail"] / checked) if checked else 0.0

    lines: list[str] = [
        "# Statement Row Extraction — Gold-Sample Accuracy Audit Pack",
        "",
        f"- Generated: `{now}`",
        f"- Live statement artifacts audited: **{total}**",
        f"- Extracted totals: **{summary['total_tables']}** tables, **{summary['total_rows']}** rows",
        f"- Mathematical self-verification: **{st['pass']}** pass, **{st['unchecked']}** unchecked, "
        f"**{st['fail']}** fail, **{st['missing']}** missing "
        f"({pass_rate_checked:.1f}% pass of {checked} checked; {pass_rate_all:.1f}% of all; "
        f"{fail_rate_checked:.1f}% fail of checked)",
        f"- Check assertions: **{summary['checks_passed']}** passed, **{summary['checks_failed']}** failed",
        f"- Audit input: **{summary['audit_sources']['stored']}** artifact(s) audited from stored "
        f"tables[] (what reconciliation consumes), **{summary['audit_sources']['fresh']}** from "
        "fresh extraction (backfill preview)",
        "",
        "## 1. Corpus Summary",
        "",
        "### DoclingDocument Source Breakdown",
        "",
        "| Source Kind | Description | Count |",
        "| :--- | :--- | ---: |",
    ]
    for kind in SOURCE_KINDS:
        lines.append(
            f"| `{kind}` | {SOURCE_KIND_LABELS[kind]} | {summary['docling_sources'].get(kind, 0)} |"
        )

    lines.extend([
        "",
        "### Per-Product-Family Audit Breakdown",
        "",
        "| Product Family | Statements | Pass | Unchecked | Fail | Missing | Tables | Rows | Anomalies |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for fam, fs in summary["by_product_family"].items():
        lines.append(
            f"| {_md_escape(fam)} | {fs['total']} | {fs['pass']} | {fs['unchecked']} | "
            f"{fs['fail']} | {fs['missing']} | {fs['tables']} | {fs['rows']} | {fs['anomalies']} |"
        )

    lines.extend(["", "### Anomaly Summary", ""])
    if not summary["anomaly_counts"]:
        lines.append("No extraction anomalies detected across the statement corpus.")
    else:
        lines.append(
            f"**{summary['total_anomalies']}** anomaly event(s) across "
            f"**{summary['statements_with_anomalies']}** statement(s):"
        )
        lines.append("")
        lines.append("| Anomaly Kind | Count |")
        lines.append("| :--- | ---: |")
        for kind, count in summary["anomaly_counts"].items():
            lines.append(f"| `{_md_escape(kind)}` | {count} |")

        # Show sample anomaly rows so operators can inspect exact raw cells
        examples_by_kind: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
        for rec in records:
            for anom in (rec.get("audit") or {}).get("anomalies") or []:
                k = anom.get("kind") or "unknown"
                bucket = examples_by_kind.setdefault(k, [])
                if len(bucket) < 10:
                    bucket.append((rec, anom))
        lines.append("")
        lines.append("#### Anomaly Examples (up to 10 per kind)")
        lines.append("")
        for kind, items in sorted(examples_by_kind.items()):
            lines.append(f"- **`{kind}`**:")
            for rec, anom in items:
                raw_cells = _md_escape(json.dumps(anom.get("raw_cells") or [], ensure_ascii=False))
                row_part = f" row={anom['row_ord']}" if "row_ord" in anom else ""
                lines.append(
                    f"  - `{rec['uuid']}` ({_md_escape(rec['label'])}, tbl={anom.get('table_ord')}{row_part}): "
                    f"`{raw_cells}`"
                )

    # Section 2: Every failing statement in full
    failing = [r for r in records if (r.get("audit") or {}).get("status") == "fail"]
    lines.extend(["", "## 2. Failing Statements (Complete List)", ""])
    if not failing:
        lines.append("0 failing statements across the entire corpus.")
    else:
        lines.append(f"All **{len(failing)}** failing statement(s) listed in full below.")
        for rec in failing:
            audit = rec["audit"]
            lines.extend([
                "",
                f"### `{rec['uuid']}` — {_md_escape(rec['label'])}",
                "",
                f"- **Product family**: {rec['product_family']}",
                f"- **Origin path**: `{rec['origin_path']}`",
                f"- **Institution**: `{rec['institution']}` | **Inferred period**: `{rec['inferred_period']}`",
                f"- **Docling source**: `{rec['docling_source']}` (`{rec['docling_doc_uuid']}`)",
                f"- **Audit**: `fail` (passed={audit['checks_passed']}, failed={audit['checks_failed']}, "
                f"tables={rec['total_tables']}, rows={rec['total_rows']}; "
                f"audit input: `{rec.get('audit_source') or '?'}`)",
                "",
                "**Discrepancy payload:**",
                "```json",
                json.dumps(audit.get("failures") or [], indent=2, ensure_ascii=False),
                "```",
            ])
            offending_tables: dict[int, set[int]] = {}
            for fl in audit.get("failures") or []:
                t_ord = fl.get("table_ord")
                if isinstance(t_ord, int):
                    ords = offending_tables.setdefault(t_ord, set())
                    if isinstance(fl.get("row_ord"), int):
                        ords.add(fl["row_ord"])
            rec_tables = rec.get("_tables") or []
            if not offending_tables and rec_tables:
                offending_tables = {i: set() for i in range(len(rec_tables))}
            for t_ord, row_ords in sorted(offending_tables.items()):
                if 0 <= t_ord < len(rec_tables):
                    tbl = rec_tables[t_ord]
                    lines.append("")
                    lines.append(
                        f"**Offending Table {tbl['ord']}** "
                        f"(`table_fp={tbl['table_fp']}`, page={tbl['page']}, rows={len(tbl['rows'])}):"
                    )
                    lines.append("")
                    lines.extend(
                        _format_rows_table(
                            tbl["rows"],
                            max_rows=None,
                            highlight_ords=row_ords or None,
                        )
                    )

    # Section 3: Gold Sample per Product Family
    samples = select_gold_samples(records)
    lines.extend([
        "",
        "## 3. Gold-Sample Verification Pack (By Product Family)",
        "",
        "Representative 2–3 statements per product family for operator eyeball verification "
        "against source PDFs. Every row shows structured fields side-by-side with `raw_cells`.",
    ])

    for family, fam_samples in samples:
        lines.extend(["", f"### {family}", ""])
        for rec in fam_samples:
            audit = rec.get("audit") or {}
            reason = rec.get("_sample_reason") or "representative"
            traits = ", ".join(rec.get("_traits") or [])
            lines.extend([
                f"#### {_md_escape(rec['label'])} (`{rec['uuid']}`)",
                "",
                f"- **Sample role**: {reason}" + (f" ({traits})" if traits else ""),
                f"- **Artifact UUID**: `{rec['uuid']}`",
                f"- **Label**: `{_md_escape(rec['label'])}`",
                f"- **Origin path**: `{_md_escape(rec['origin_path'])}`",
                f"- **Institution**: `{rec['institution']}` | **Inferred period**: `{rec['inferred_period']}`"
                + (
                    f" (classification period: `{rec['classification_period']}`)"
                    if rec.get("classification_period") != rec.get("inferred_period")
                    else ""
                ),
                f"- **Docling source**: `{rec['docling_source']}` (doc `{rec['docling_doc_uuid']}`, "
                f"artifact engine `{rec['extraction_engine']}`)",
                f"- **Audit status**: `{audit.get('status', 'not-run')}` "
                f"(checks passed={audit.get('checks_passed', 0)}, failed={audit.get('checks_failed', 0)}, "
                f"tables={rec['total_tables']}, rows={rec['total_rows']}; "
                f"audit input: `{rec.get('audit_source') or '?'}`)",
            ])
            rec_tables = rec.get("_tables") or []
            if not rec_tables:
                lines.extend(["", "_No ledger tables extracted for this statement._", ""])
            else:
                for tbl in rec_tables:
                    lines.extend([
                        "",
                        f"##### Table {tbl['ord']} (`table_fp={tbl['table_fp']}`, "
                        f"page={tbl['page']}, rows={len(tbl['rows'])})",
                        "",
                    ])
                    lines.extend(_format_rows_table(tbl["rows"], max_rows=45))
                lines.append("")

    return "\n".join(lines).rstrip() + "\n"


# ============================================================================
# CLI entrypoint
# ============================================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backfill_tables.py",
        description=(
            "Backfill embedded `tables[]` into live `doc_class = 'statement'` "
            "Core Artifacts from DoclingDocument JSON, run mathematical "
            "self-verification, and optionally emit audit JSON and a markdown "
            "gold-sample verification pack."
        ),
    )
    parser.add_argument(
        "--dry",
        action="store_true",
        help=(
            "Read-only pass with zero DB writes (default when --apply is not "
            "given). Opens core.db and soil.db with SQLite mode=ro URI."
        ),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Write extracted `tables[]` to each live statement Artifact via "
            "core.entity.update_data(). Skips artifacts that already carry "
            "`tables` unless --force is also passed."
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="With --apply, recompute and overwrite existing `tables[]`.",
    )
    parser.add_argument(
        "--audit",
        action="store_true",
        help=(
            "Run row_extractor.audit_tables on every live statement artifact "
            "and print summary counts, product-family breakdown, anomalies, "
            "and every failing statement in full."
        ),
    )
    parser.add_argument(
        "--audit-json",
        metavar="PATH",
        help="Write full per-artifact audit results as formatted JSON to PATH.",
    )
    parser.add_argument(
        "--sample-md",
        metavar="PATH",
        help=(
            "Generate a markdown gold-sample accuracy audit pack at PATH for "
            "operator eyeball verification against source PDFs."
        ),
    )
    parser.add_argument(
        "--convert-missing",
        action="store_true",
        help=(
            "When a statement has no on-disk docling_document JSON, locate its "
            "source PDF, invoke the docling worker, persist a Document fact in "
            "Soil, and extract tables from the returned document (cannot be "
            "combined with --dry)."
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
    parser.add_argument(
        "--uuid",
        metavar="ARTIFACT_UUID",
        help=(
            "Scope the whole pass to ONE statement artifact (targeted "
            "repair mode) instead of the full corpus."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.dry and args.apply:
        parser.error("cannot combine --dry and --apply")
    if args.dry and args.convert_missing:
        parser.error("--convert-missing persists Document facts and cannot be combined with --dry")

    apply_mode = bool(args.apply)
    dry_mode = not apply_mode
    need_audit = bool(args.audit or args.audit_json or args.sample_md)
    keep_tables = bool(args.sample_md)

    data_dir = resolve_data_dir(args.data_dir)
    att_root = resolve_att_root(data_dir, data_dir_explicit=bool(args.data_dir))
    core_db = data_dir / "core.db"
    soil_db = data_dir / "soil.db"

    if args.data_dir and (apply_mode or args.convert_missing):
        os.environ["MEMOGARDEN_DATA_DIR"] = str(data_dir)
        os.environ["MEMOGARDEN_ATTACHMENT_STORE"] = str(att_root)

    if not core_db.is_file():
        print(f"error: core.db not found at {core_db}", file=sys.stderr)
        return 2
    if not soil_db.is_file():
        print(f"error: soil.db not found at {soil_db}", file=sys.stderr)
        return 2

    core_conn = open_ro_sqlite(core_db)
    soil_conn = open_ro_sqlite(soil_db)
    try:
        records, pending_updates = process_statements(
            core_conn,
            soil_conn,
            att_root,
            apply_mode=apply_mode,
            force=bool(args.force),
            run_audit=need_audit,
            convert_missing=bool(args.convert_missing),
            keep_tables=keep_tables,
            only_uuid=args.uuid,
        )
    finally:
        core_conn.close()
        soil_conn.close()

    if apply_mode:
        apply_updates(pending_updates, records, force=bool(args.force))

    summary = summarize_results(records)
    mode_label = "DRY" if dry_mode else "APPLY"
    verb = "would update" if dry_mode else "updated"
    print(
        f"{mode_label} (force={bool(args.force)}): "
        f"statements={summary['total_statements']}, "
        f"{verb}={summary['updated']}, "
        f"skipped={summary['skipped']}, "
        f"missing_docling={summary['missing_docling']}, "
        f"total_tables={summary['total_tables']}, "
        f"total_rows={summary['total_rows']}"
    )
    print(
        "docling_sources: "
        + json.dumps(summary["docling_sources"], sort_keys=True)
    )

    if apply_mode and summary["updated"] > 0:
        print(
            "note: entity_fts re-indexed every updated artifact via the "
            "AU trigger — expect a catch-up delay on the search plane."
        )

    if args.audit:
        print(format_audit_report(records, summary))

    if args.audit_json:
        out_json = Path(args.audit_json).expanduser()
        out_json.parent.mkdir(parents=True, exist_ok=True)
        payload = build_audit_json(records, summary, mode="dry" if dry_mode else "apply")
        out_json.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"wrote audit JSON: {out_json}")

    if args.sample_md:
        out_md = Path(args.sample_md).expanduser()
        out_md.parent.mkdir(parents=True, exist_ok=True)
        md_text = render_sample_markdown(records, summary)
        out_md.write_text(md_text, encoding="utf-8")
        print(f"wrote gold-sample markdown: {out_md}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
