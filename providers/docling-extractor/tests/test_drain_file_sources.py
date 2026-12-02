"""Flagged Soil File PDF drain seam (Blocker 5, 2026-12-02).

Pins the toggleable seam that lets `ingest_documents.py` drain live PDF
`File` facts from non-`documents_watch` sources (e.g. `browser_session`
for Terrarium / WhatsApp downloads) into the Docling Document → Artifact
pipeline, while remaining OFF by default until switched on.
"""

import hashlib
import json

import pytest

import ingest_documents as ing
from test_ingest_dedupe import Harness, NOW


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.delenv("DOCLING_DRAIN_SOURCES", raising=False)
    return Harness(tmp_path, monkeypatch)


def _seed_external_file(
    h: Harness,
    *,
    body: bytes = b"%PDF-1.4 whatsapp deposit",
    filename: str = "20261130_1069_Deposit.pdf",
    mime_type: str = "application/pdf",
    source: str = "browser_session",
    provider: str = "memogarden-sessions",
    scopes: list[str] | None = None,
    canonical_at: str = "2026-12-02T09:04:59+00:00",
    write_blob: bool = True,
) -> tuple[str, str]:
    sha = hashlib.sha256(body).hexdigest()
    ext = ".pdf" if mime_type == "application/pdf" else ".bin"
    rel_path = f"{sha[0:2]}/{sha[2:4]}/{sha}{ext}"
    if write_blob:
        blob = ing.STORE_ROOT / rel_path
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_bytes(body)
    u = f"soil_{sha[:8]}"
    h.soil._conn.execute(
        """INSERT INTO item (uuid, _type, realized_at, canonical_at,
                             fidelity, superseded_by, data, metadata)
           VALUES (?, 'File', ?, ?, 'full', NULL, ?, ?)""",
        (
            u,
            NOW,
            canonical_at,
            json.dumps({
                "filename": filename,
                "mime_type": mime_type,
                "size": len(body),
                "sha256": sha,
                "title": filename,
                "content_path": rel_path,
            }),
            json.dumps({
                "provider": provider,
                "source": source,
                "session": "whatsapp",
                "scopes": scopes if scopes is not None else [h.triage_uuid()],
            }),
        ),
    )
    return u, sha


def test_default_off_ignores_browser_session_files(h):
    _seed_external_file(h)
    assert ing.main() == 0
    assert h.conversions == 0
    assert h.counts() == (1, 0, 0)  # File exists; no Document or Artifact minted


def test_drain_downloads_flag_converts_pdf_with_scope_and_provenance(h):
    household = "09566185-0000-0000-0000-000000000000"
    file_uuid, sha = _seed_external_file(
        h,
        scopes=[household],
        canonical_at="2026-12-02T09:04:59+00:00",
    )
    assert ing.main(["--drain-downloads"]) == 0
    assert h.conversions == 1
    assert h.counts() == (1, 1, 1)

    doc = h.rows_of_type("Document")[0]
    doc_meta = json.loads(doc["metadata"])
    assert doc_meta["source"] == "browser_session"
    assert doc_meta["derived_from"] == file_uuid
    assert doc_meta["scopes"] == [household]
    assert doc["canonical_at"] == "2026-12-02T09:04:59+00:00"

    art = h.core._conn.execute(
        "SELECT data FROM entity WHERE type='Artifact'"
    ).fetchone()
    art_data = json.loads(art["data"])
    assert art_data["scopes"] == [household]
    assert art_data["source"]["file_uuid"] == file_uuid
    assert art_data["source"]["sha256"] == sha
    assert art_data["source"]["origin_path"] == "20261130_1069_Deposit.pdf"

    # Idempotent rerun: second tick does not reconvert
    assert ing.main(["--drain-downloads"]) == 0
    assert h.conversions == 1


def test_env_var_enables_drain_and_skips_non_pdfs(h, monkeypatch):
    _seed_external_file(h, body=b"%PDF-1.4 env toggle", filename="a.pdf")
    _seed_external_file(
        h, body=b"\x89PNGfake", filename="shot.png", mime_type="image/png"
    )
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "browser_session")

    assert ing.main() == 0
    assert h.conversions == 1
    assert h.counts() == (2, 1, 1)  # only the PDF minted Document + Artifact


def test_cross_source_sha256_dedupe_skips_reconvert(h):
    body = b"%PDF-1.4 shared between docs and whatsapp"
    h.add_pdf(name="watch.pdf", body=body)
    assert ing.main() == 0
    assert h.conversions == 1

    # Same bytes also arrive as a browser_session File fact
    _seed_external_file(h, body=body, filename="wa-copy.pdf")
    assert ing.main(["--drain-downloads"]) == 0
    assert h.conversions == 1  # sha256 already covered — zero extra worker calls
    assert h.counts() == (2, 1, 1)


def test_wildcard_drain_sources_and_dry_run(h):
    _seed_external_file(
        h,
        body=b"%PDF-1.4 gmail attachment",
        filename="statement.pdf",
        source="gmail",
        provider="gmail-importer",
    )
    # Dry-run discovers it without mutating Soil/Core or calling worker
    assert ing.main(["--drain-sources", "*", "--dry-run"]) == 0
    assert h.conversions == 0
    assert h.counts() == (1, 0, 0)

    # Real run with wildcard converts it
    assert ing.main(["--drain-sources", "*"]) == 0
    assert h.conversions == 1
    assert h.counts() == (1, 1, 1)


def test_resolve_drain_sources_normalizes_and_dedupes(monkeypatch):
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", " browser_session , documents_watch , gmail ")
    assert ing.resolve_drain_sources(
        cli_sources="gmail,browser_session", drain_downloads=True
    ) == ("browser_session", "gmail")
    assert ing.resolve_drain_sources(cli_sources="*") == ("*",)
