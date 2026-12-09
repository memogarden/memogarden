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
    monkeypatch.delenv("DOCLING_DRAIN_ACCOUNTS", raising=False)
    monkeypatch.delenv("DOCLING_FAILED_FILE", raising=False)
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
    account: str | None = None,
    write_blob: bool = True,
) -> tuple[str, str]:
    sha = hashlib.sha256(body).hexdigest()
    ext = ".pdf" if (mime_type == "application/pdf" or filename.lower().endswith(".pdf")) else ".bin"
    rel_path = f"{sha[0:2]}/{sha[2:4]}/{sha}{ext}"
    if write_blob:
        blob = ing.STORE_ROOT / rel_path
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_bytes(body)
    u = f"soil_{sha[:8]}"
    meta: dict = {
        "provider": provider,
        "source": source,
        "session": "whatsapp",
        "scopes": scopes if scopes is not None else [h.triage_uuid()],
    }
    if account is not None:
        meta["account"] = account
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
            json.dumps(meta),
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


def test_resolve_drain_accounts_normalizes_and_wildcard(monkeypatch):
    monkeypatch.setenv("DOCLING_DRAIN_ACCOUNTS", " NgJunSiang@gmail.com , kureshii@gmail.com ")
    assert ing.resolve_drain_accounts(cli_accounts="kureshii@gmail.com") == (
        "ngjunsiang@gmail.com",
        "kureshii@gmail.com",
    )
    assert ing.resolve_drain_accounts(cli_accounts="*") == ()


def test_drain_accounts_filters_gmail_without_blocking_browser_session(h, monkeypatch):
    _seed_external_file(
        h, body=b"%PDF-1.4 personal receipt", filename="railway.pdf",
        source="gmail_api", provider="google", account="ngjunsiang@gmail.com",
    )
    _seed_external_file(
        h, body=b"%PDF-1.4 work exam", filename="exam.pdf",
        source="gmail_api", provider="google", account="ng_jun_siang@nyjc.edu.sg",
    )
    _seed_external_file(
        h, body=b"%PDF-1.4 whatsapp file", filename="wa.pdf",
        source="browser_session", provider="memogarden-sessions", account=None,
    )
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "browser_session,gmail_api")
    monkeypatch.setenv("DOCLING_DRAIN_ACCOUNTS", "ngjunsiang@gmail.com")

    assert ing.main() == 0
    assert h.conversions == 2
    labels = {
        json.loads(r["data"])["label"]
        for r in h.core._conn.execute("SELECT data FROM entity WHERE type='Artifact'").fetchall()
    }
    assert labels == {"railway.pdf", "wa.pdf"}


def test_octet_stream_pdf_recovered_and_non_pdf_quarantined(h, monkeypatch):
    _seed_external_file(
        h, body=b"%PDF-1.4 octet-stream invoice", filename="Invoice_SAJ_2026.pdf",
        mime_type="application/octet-stream", source="gmail_api",
        account="ngjunsiang@gmail.com",
    )
    _, bad_sha = _seed_external_file(
        h, body=b"<html>404 not a pdf</html>", filename="broken.pdf",
        mime_type="application/octet-stream", source="gmail_api",
        account="ngjunsiang@gmail.com",
    )
    _seed_external_file(
        h, body=b"\x00\x01binary", filename="blob.bin",
        mime_type="application/octet-stream", source="gmail_api",
        account="ngjunsiang@gmail.com",
    )
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")

    assert ing.main() == 0
    assert h.conversions == 1
    assert h.counts() == (3, 1, 1)
    ledger = ing.load_failed_shas()
    assert bad_sha in ledger
    assert ledger[bad_sha]["reason"] == "not_pdf"

    # Second tick skips quarantined non-PDF cleanly with zero work
    assert ing.main() == 0
    assert h.conversions == 1


def test_ordering_priority_and_newest_first(h, monkeypatch):
    _seed_external_file(
        h, body=b"%PDF-1.4 old gmail", filename="old_2025.pdf",
        source="gmail_api", account="ngjunsiang@gmail.com",
        canonical_at="2025-10-07T00:00:00+00:00",
    )
    _seed_external_file(
        h, body=b"%PDF-1.4 new gmail", filename="new_2026.pdf",
        source="gmail_api", account="ngjunsiang@gmail.com",
        canonical_at="2026-12-08T08:16:15+00:00",
    )
    _seed_external_file(
        h, body=b"%PDF-1.4 wa older date", filename="wa_nov.pdf",
        source="browser_session", canonical_at="2026-11-01T00:00:00+00:00",
    )

    seen_order: list[str] = []
    orig_make = ing.make_artifact

    def _recording_make(*args, **kwargs):
        seen_order.append(args[4])  # filename
        return orig_make(*args, **kwargs)

    monkeypatch.setattr(ing, "make_artifact", _recording_make)
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "browser_session,gmail_api")

    assert ing.main() == 0
    assert seen_order == ["wa_nov.pdf", "new_2026.pdf", "old_2025.pdf"]


def test_phase2_budget_caps_tick_and_is_lazy_on_inspect(h, monkeypatch):
    for i, day in enumerate(("2026-12-08", "2026-12-07", "2026-12-06")):
        _seed_external_file(
            h, body=f"%PDF-1.4 doc {i}".encode(), filename=f"doc_{day}.pdf",
            source="gmail_api", account="ngjunsiang@gmail.com",
            canonical_at=f"{day}T00:00:00+00:00",
        )

    clock = [0.0]
    inspected: list[str] = []
    orig_convert = ing.worker_convert

    def _advancing_convert(path, timeout_s):
        clock[0] += 6.0
        return orig_convert(path, timeout_s)

    def _counting_inspect(path):
        inspected.append(path.name)
        return 1, None

    monkeypatch.setattr(ing.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ing, "DRAIN_BUDGET_S", 10)
    monkeypatch.setattr(ing, "worker_convert", _advancing_convert)
    monkeypatch.setattr(ing, "inspect_pdf", _counting_inspect)
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")

    # Tick 1: converts 2 newest docs (0->6->12 >= 10), stops lazily without probing doc #3
    assert ing.main() == 0
    assert h.conversions == 2
    assert len(inspected) == 2

    # Tick 2: finishes remaining oldest doc
    assert ing.main() == 0
    assert h.conversions == 3
    assert len(inspected) == 3


def test_phase2_preempts_on_fresh_watch_arrival(h, monkeypatch):
    _seed_external_file(
        h, body=b"%PDF-1.4 gmail 1", filename="gmail_1.pdf",
        source="gmail_api", canonical_at="2026-12-08T00:00:00+00:00",
    )
    _seed_external_file(
        h, body=b"%PDF-1.4 gmail 2", filename="gmail_2.pdf",
        source="gmail_api", canonical_at="2026-12-07T00:00:00+00:00",
    )

    orig_convert = ing.worker_convert
    dropped = [False]

    def _drop_during_first(path, timeout_s):
        res = orig_convert(path, timeout_s)
        if not dropped[0]:
            dropped[0] = True
            h.add_pdf(name="urgent_watch.pdf", body=b"%PDF-1.4 urgent watch")
        return res

    monkeypatch.setattr(ing, "worker_convert", _drop_during_first)
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")

    # Tick 1 converts gmail_1, sees urgent_watch.pdf, pauses before gmail_2
    assert ing.main() == 0
    assert h.conversions == 1

    # Tick 2 processes urgent_watch.pdf first (Phase 1) and finishes gmail_2 (Phase 2)
    assert ing.main() == 0
    assert h.conversions == 3


def test_password_protected_and_permanent_vs_transient_failures(h, monkeypatch):
    _, pwd_sha = _seed_external_file(
        h, body=b"%PDF-1.4 encrypted bank note", filename="confirmation_note.pdf",
        source="gmail_api", canonical_at="2026-12-08T00:00:00+00:00",
    )
    _, corrupt_sha = _seed_external_file(
        h, body=b"%PDF-1.4 broken xref", filename="corrupt.pdf",
        source="gmail_api", canonical_at="2026-12-07T00:00:00+00:00",
    )
    _, flaky_sha = _seed_external_file(
        h, body=b"%PDF-1.4 worker hiccup", filename="flaky.pdf",
        source="gmail_api", canonical_at="2026-12-06T00:00:00+00:00",
    )

    def _fake_inspect(path):
        if pwd_sha in path.name:
            return None, "password_protected"
        return 1, None

    attempts = {"flaky": 0, "corrupt": 0}

    def _fake_convert(path, timeout_s):
        if corrupt_sha in path.name:
            attempts["corrupt"] += 1
            return {"status": "failed", "error": "ConversionError: invalid PDF xref"}
        if flaky_sha in path.name:
            attempts["flaky"] += 1
            if attempts["flaky"] == 1:
                raise OSError("worker temporarily down")
            return {
                "status": "ok", "document": {"name": path.name},
                "markdown": "recovered\n",
                "engine": {"name": "docling", "version": "2.153.0"},
                "seconds": 0.5, "pages": 1,
            }
        raise AssertionError(f"unexpected convert for {path.name}")

    monkeypatch.setattr(ing, "inspect_pdf", _fake_inspect)
    monkeypatch.setattr(ing, "worker_convert", _fake_convert)
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")

    # Tick 1: pwd + corrupt quarantined; flaky returns transient FAILED (exit 1)
    assert ing.main() == 1
    ledger = ing.load_failed_shas()
    assert ledger[pwd_sha]["reason"] == "password_protected"
    assert ledger[corrupt_sha]["reason"] == "convert_failed"
    assert flaky_sha not in ledger
    assert attempts == {"flaky": 1, "corrupt": 1}

    # Tick 2: pwd + corrupt skipped; flaky retried and succeeds (exit 0)
    assert ing.main() == 0
    assert attempts == {"flaky": 2, "corrupt": 1}


def test_probe_pdfinfo_distinguishes_password_vs_owner_encrypted(tmp_path, monkeypatch):
    import subprocess

    p = tmp_path / "sample.pdf"
    p.write_bytes(b"%PDF-1.4 stub")

    # User-password protected -> non-zero + Incorrect password
    monkeypatch.setattr(
        ing.subprocess, "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 1, stdout="", stderr="Command Line Error: Incorrect password\n"
        ),
    )
    assert ing._probe_pdfinfo(p) == (None, "password_protected")

    # Owner-restricted only (empty open password) -> exit 0 + Pages
    monkeypatch.setattr(
        ing.subprocess, "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 0, stdout="Pages:          4\nEncrypted:      yes (print:yes copy:no)\n", stderr=""
        ),
    )
    assert ing._probe_pdfinfo(p) == (4, None)


def test_global_sha_dedupe_ignores_scope_partition(h, monkeypatch):
    """Operator ruling 2026-12-10: artifact dedupe is GLOBAL, never
    scope-partitioned — a live same-sha Artifact covers the File no matter
    which scope either side carries (Triage, Public/[], or labeled). The
    ``[]``-is-a-real-decision semantics live on in scope INHERITANCE at
    mint time (test_scope_inheritance), not in dedupe."""
    # Case 1: Public (scopes=[]) Artifact covers a Public File with same sha
    body_pub = b"%PDF-1.4 railway 2025 public receipt"
    sha_pub = hashlib.sha256(body_pub).hexdigest()
    h.core.entity.create("Artifact", {
        "label": "Receipt-old.pdf", "content": "paid",
        "scopes": [],
        "source": {"file_uuid": "soil_other", "sha256": sha_pub},
    })
    _seed_external_file(
        h, body=body_pub, filename="Receipt-old.pdf",
        source="gmail_api", scopes=[],
    )

    # Case 2 (the ruling's exact shape): a Triage-scoped Artifact DOES cover
    # a Public (scopes=[]) File with the same sha — cross-scope is still a dup
    body_diff = b"%PDF-1.4 same pdf in public vs triage"
    sha_diff = hashlib.sha256(body_diff).hexdigest()
    h.core.entity.create("Artifact", {
        "label": "doc.pdf", "content": "triage copy",
        "scopes": [h.triage_uuid()],
        "source": {"file_uuid": "soil_triage_copy", "sha256": sha_diff},
    })
    _seed_external_file(
        h, body=body_diff, filename="doc-public.pdf",
        source="gmail_api", scopes=[],
    )

    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")
    pending = ing.missing_candidates(extra_sources=("gmail_api",))
    assert pending == []  # both covered — no parallel chains across scopes

