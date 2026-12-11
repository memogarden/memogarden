"""issue #29 — the drain's OCR autofile seam (remediation_requests).

Pins: a PDF conversion whose markdown carries zero alphanumeric
characters (image-only scan, no text layer) files exactly ONE
remediation.request.v1 Message + `triggers` edge at the artifact mint
(fresh AND heal paths covered), shaped exactly like the api flag route's
_mint_remediation_request (dispatcher-consumable: dr.parse_request
accepts it); text-bearing PDFs file nothing; re-ingest and a
pre-existing live request never double-file; SG-9 scopes (verbatim
copy, explicit-[] verbatim, missing-key → Triage fallback);
DOCLING_OCR_AUTOFILE=0 kills the seam; a mint failure never fails the
tick. Same harness family as test_ingest_dedupe / test_unlock_messages.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_ocr_autofile.py -q
"""

import hashlib
import json
import types

import pytest

import dispatch_remediation as dr
import ingest_documents as ing
import remediation_requests as rr
from system.soil.database import Soil
from test_ingest_dedupe import NOW, Harness
from test_unlock_quarantined import _SYSTEM_RELATION_DDL

# The image-only-scan signature: docling on a scan with no text layer
# yields whitespace (and possibly HTML comment markers) only.
SCAN_MARKDOWN = "  \n\t  \n"


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.delenv("DOCLING_OCR_AUTOFILE", raising=False)
    monkeypatch.delenv("DOCLING_FAILED_FILE", raising=False)
    monkeypatch.delenv("DOCLING_DRAIN_SOURCES", raising=False)
    monkeypatch.delenv("DOCLING_DRAIN_ACCOUNTS", raising=False)
    harness = Harness(tmp_path, monkeypatch)
    harness.soil._conn.execute(_SYSTEM_RELATION_DDL)
    # bind the real relation mint — the production SQL path runs against
    # the in-memory table
    harness.soil.create_relation = types.MethodType(
        Soil.create_relation, harness.soil)
    return harness


def _convert_returns(h, monkeypatch, markdown):
    """Swap the harness's fake conversion for one returning `markdown` —
    the conversion counter stays on the harness."""
    def _fake(path, timeout_s):
        h.conversions += 1
        return {"status": "ok", "document": {"name": path.name},
                "markdown": markdown,
                "engine": {"name": "docling", "version": "2.153.0"},
                "seconds": 1.0, "pages": 1}
    monkeypatch.setattr(ing, "worker_convert", _fake)


def _requests(h):
    return h.soil._conn.execute(
        "SELECT * FROM item WHERE _type='Message'"
        " AND json_extract(metadata, '$.protocol') = ?",
        (rr.PROTOCOL,)).fetchall()


def _triggers(h):
    return h.soil._conn.execute(
        "SELECT * FROM system_relation WHERE kind='triggers'").fetchall()


def _seed_file_fact(h, sha, *, filename="healed.pdf", scopes=...):
    """A documents_watch File fact for the heal path. scopes `...` keeps
    the default ["scope-x"]; pass [] for the decided-empty case and None
    for the missing-key case."""
    if scopes is ...:
        metadata = {"provider": "docling", "source": "documents_watch",
                    "origin_path": filename, "scopes": ["scope-x"]}
    elif scopes is None:
        metadata = {"provider": "docling", "source": "documents_watch",
                    "origin_path": filename}
    else:
        metadata = {"provider": "docling", "source": "documents_watch",
                    "origin_path": filename, "scopes": scopes}
    fact = ing.create_email_item(
        _type="File", realized_at=NOW, canonical_at=NOW, fidelity="full",
        data={"filename": filename, "mime_type": "application/pdf",
              "size": 10, "sha256": sha, "title": filename,
              "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"},
        metadata=metadata,
    )
    h.soil.create_fact(fact)
    blob = ing.STORE_ROOT / f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(b"%PDF-1.4 seeded")
    return fact.uuid


# ---------------------------------------------------------------------------
# The seam: a vacuous scan mint files exactly one remediation request
# ---------------------------------------------------------------------------

def test_scan_pdf_mints_one_dispatcher_shaped_request(h, monkeypatch):
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)
    h.add_pdf("nric-scan.pdf", b"%PDF-1.4 scan")
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)

    reqs = _requests(h)
    assert len(reqs) == 1
    req = reqs[0]
    meta = json.loads(req["metadata"])
    assert meta["protocol"] == "remediation.request.v1"
    assert meta["lane"] == "triage"
    assert meta["from"] == "docling-ingest"
    body = json.loads(json.loads(req["data"])["body"])
    assert body["action"] == "remediate"
    assert body["engine"] == "glm-ocr"
    assert body["artifact_uuid"].startswith("core_")
    assert body["file_uuid"].startswith("soil_")
    assert body["document_uuid"].startswith("soil_")
    assert "no_text_layer" in body["reason"]
    # SG-9: the fresh path's File fact carries [triage] — copied verbatim
    assert meta["scopes"] == [h.triage_uuid()]

    # the causation edge: artifact entity —triggers→ message
    edges = _triggers(h)
    assert len(edges) == 1
    art_uuid = h.core._conn.execute(
        "SELECT uuid FROM entity WHERE type='Artifact'").fetchone()["uuid"]
    assert edges[0]["source"] == art_uuid
    assert edges[0]["target"] == req["uuid"]

    # dispatcher-consumable: the flag route's parser accepts the shape
    parsed = dr.parse_request(req)
    assert parsed is not None
    assert parsed["file_uuid"] == body["file_uuid"]
    assert parsed["document_uuid"] == body["document_uuid"]
    assert parsed["artifact_uuid"] == body["artifact_uuid"]
    assert parsed["engine"] == "glm-ocr"


def test_text_pdf_files_no_request(h):
    h.add_pdf("statement.pdf")  # the harness default converts real text
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)
    assert _requests(h) == []
    assert _triggers(h) == []


def test_reingest_does_not_double_file(h, monkeypatch):
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)
    body = b"%PDF-1.4 same scan"
    h.add_pdf("scan.pdf", body)
    assert h.run() == 0
    assert len(_requests(h)) == 1

    edges_before = len(_triggers(h))
    h.add_pdf("scan.pdf", body)  # byte-identical reappearances (DUP path)
    assert h.run() == 0
    assert len(_requests(h)) == 1
    assert len(_triggers(h)) == edges_before  # no second edge either


def test_heal_path_files_request_with_verbatim_scopes(h, monkeypatch):
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)
    sha = "ee" * 32
    fact_uuid = _seed_file_fact(h, sha, filename="healed-scan.pdf")
    assert h.run() == 0          # phase 1 empty; phase 2 heals the fact
    assert h.conversions == 1
    reqs = _requests(h)
    assert len(reqs) == 1
    meta = json.loads(reqs[0]["metadata"])
    assert meta["scopes"] == ["scope-x"]  # the File's decision, verbatim
    body = json.loads(json.loads(reqs[0]["data"])["body"])
    assert body["file_uuid"] == rr.uid_prefixed(fact_uuid)


# ---------------------------------------------------------------------------
# SG-9 scope ladder on the mint
# ---------------------------------------------------------------------------

def test_explicit_empty_scopes_copied_verbatim(h, monkeypatch):
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)
    sha = "ea" * 32
    _seed_file_fact(h, sha, filename="decided-empty.pdf", scopes=[])
    assert h.run() == 0
    meta = json.loads(_requests(h)[0]["metadata"])
    assert meta["scopes"] == []  # an explicit [] is a REAL decision


def test_missing_scopes_key_falls_back_to_triage(h, monkeypatch):
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)
    sha = "eb" * 32
    _seed_file_fact(h, sha, filename="undecided.pdf", scopes=None)
    assert h.run() == 0
    meta = json.loads(_requests(h)[0]["metadata"])
    assert meta["scopes"] == [h.triage_uuid()]


# ---------------------------------------------------------------------------
# Idempotency: one live request per artifact
# ---------------------------------------------------------------------------

def test_mint_guard_blocks_second_request_per_artifact(h):
    with ing.get_soil() as soil:
        u1, created1 = rr.mint_remediation_request(
            soil, artifact_uuid="art-1", document_uuid="soil_d",
            file_uuid="soil_f", filename="x.pdf", scopes=["tri"])
        soil._get_connection().commit()
        u2, created2 = rr.mint_remediation_request(
            soil, artifact_uuid="art-1", document_uuid="soil_d",
            file_uuid="soil_f", filename="x.pdf", scopes=["tri"])
        soil._get_connection().commit()
        u3, created3 = rr.mint_remediation_request(
            soil, artifact_uuid="art-2", document_uuid=None,
            file_uuid="soil_g", filename="y.pdf", scopes=None)
        soil._get_connection().commit()
    assert created1 is True
    assert created2 is False
    assert u1 == u2  # the EXISTING request is returned, no second mint
    assert created3 is True  # a different artifact files its own


def test_mint_guard_holds_across_artifact_uuid_forms(h):
    """The guard matches the triggers edge in both uuid forms (the
    two-path reality)."""
    with ing.get_soil() as soil:
        u1, _ = rr.mint_remediation_request(
            soil, artifact_uuid="art-9", document_uuid=None,
            file_uuid="soil_f", filename="x.pdf", scopes=None)
        soil._get_connection().commit()
    with ing.get_soil() as soil:
        # a caller holding the core_-prefixed pointer still finds it
        u2, created = rr.mint_remediation_request(
            soil, artifact_uuid="core_art-9", document_uuid=None,
            file_uuid="soil_f", filename="x.pdf", scopes=None)
    assert created is False and u1 == u2


# ---------------------------------------------------------------------------
# The kill switch + the best-effort contract
# ---------------------------------------------------------------------------

def test_env_kill_switch(h, monkeypatch):
    monkeypatch.setenv("DOCLING_OCR_AUTOFILE", "0")
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)
    h.add_pdf("scan.pdf")
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)  # the chain still mints normally
    assert _requests(h) == []


def test_seam_failure_never_fails_the_tick(h, monkeypatch):
    _convert_returns(h, monkeypatch, SCAN_MARKDOWN)

    def _boom(*a, **k):
        raise RuntimeError("soil unavailable")

    monkeypatch.setattr(rr, "mint_remediation_request", _boom)
    h.add_pdf("scan.pdf")
    assert h.run() == 0           # the tick must not fail
    assert h.counts() == (1, 1, 1)  # the artifact still minted
    assert _requests(h) == []


# ---------------------------------------------------------------------------
# The vacuous predicate — exactly the dedupe script's classes
# ---------------------------------------------------------------------------

def test_is_vacuous_content_matches_dedupe_predicate():
    assert rr.is_vacuous_content("") is True
    assert rr.is_vacuous_content(None) is True
    assert rr.is_vacuous_content("  \n\t  ") is True
    assert rr.is_vacuous_content("<!-- docling engine note -->") is True
    assert rr.is_vacuous_content("hello statement") is False
    assert rr.is_vacuous_content("<!-- note --> 1") is False  # digit outside
    assert rr.is_vacuous_content("第1页") is False            # '1' is alnum
    # pinned AS-IS (the shared [0-9A-Za-z] rule — the drain's detection
    # and the dedupe exclusion must never drift): pure CJK prose reads
    # vacuous under it
    assert rr.is_vacuous_content("第页") is True
