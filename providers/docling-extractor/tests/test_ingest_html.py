"""HTML ingest (2026-12-17) — the documents lane takes saved-page .html.

Pins the suffix-dispatch contract: an .html watch file mints the same
File → Document → Artifact chain as a PDF but with a text/html File
fact, a {sha}.html store copy, and NO pdfinfo probe (HTML has no page
concept, the worker reports pages itself); a misnamed .html (non-HTML
bytes) quarantines with reason ``not_html`` in the failed ledger before
the worker is ever touched; and a PDF still flows to the exact
pre-HTML stores ({sha}.pdf, application/pdf) — the shared helpers are
suffix-dispatched, not html-special-cased. No system stack: in-memory
sqlite with the real column shapes (the test_ingest_dedupe style), a
real filesystem for the watch / store / mirror dirs, worker + page-count
faked at the module seam.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_ingest_html.py -q
"""

import hashlib
import json
import sqlite3
import uuid as uuid_mod
from contextlib import contextmanager

import pytest

import ingest_documents as ing

NOW = "2026-12-17T00:00:00+00:00"


def _item_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row  # the system connection sets Row
    conn.execute(
        """CREATE TABLE item (
               uuid TEXT PRIMARY KEY, _type TEXT NOT NULL,
               realized_at TEXT NOT NULL, canonical_at TEXT NOT NULL,
               integrity_hash TEXT, fidelity TEXT NOT NULL DEFAULT 'full',
               superseded_by TEXT, superseded_at TEXT,
               data TEXT NOT NULL, metadata TEXT)"""
    )
    return conn


def _entity_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE entity (
               uuid TEXT PRIMARY KEY, type TEXT NOT NULL, data TEXT,
               created_at TEXT, updated_at TEXT, superseded_by TEXT)"""
    )
    return conn


class _FakeSoil:
    def __init__(self, conn):
        self._conn = conn

    def _get_connection(self):
        return self._conn

    def create_fact(self, fact):
        self._conn.execute(
            """INSERT INTO item (uuid, _type, realized_at, canonical_at,
                                 integrity_hash, fidelity, superseded_by,
                                 superseded_at, data, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (fact.uuid, fact._type, fact.realized_at, fact.canonical_at,
             fact.integrity_hash, fact.fidelity, fact.superseded_by,
             fact.superseded_at,
             json.dumps(fact.data),
             json.dumps(fact.metadata) if fact.metadata else None),
        )


class _FakeEntityTable:
    def __init__(self, conn):
        self._conn = conn

    def create(self, entity_type, data):
        u = str(uuid_mod.uuid4())  # core entity uuids are PLAIN
        self._conn.execute(
            """INSERT INTO entity (uuid, type, data, created_at, updated_at,
                                   superseded_by)
               VALUES (?, ?, ?, ?, ?, NULL)""",
            (u, entity_type, json.dumps(data), NOW, NOW),
        )
        return u


class _FakeCore:
    def __init__(self, conn):
        self._conn = conn
        self.entity = _FakeEntityTable(conn)

    def _get_conn(self):
        return self._conn


@contextmanager
def _soil_ctx(soil):
    yield soil


@contextmanager
def _core_ctx(core):
    yield core


class Harness:
    """One ingest environment: fake Soil/Core, real watch/store dirs,
    counted fake conversion."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.soil = _FakeSoil(_item_conn())
        self.core = _FakeCore(_entity_conn())
        self.core.entity.create("Scope", {"label": "Triage / Untrusted"})

        watch = tmp_path / "watch"
        watch.mkdir()
        store = tmp_path / "store"
        store.mkdir()
        monkeypatch.setattr(ing, "WATCH_DIR", watch)
        monkeypatch.setattr(ing, "DONE_DIR", watch / "ingested")
        monkeypatch.setattr(ing, "STORE_ROOT", store)
        monkeypatch.setattr(ing, "LOCK_FILE", tmp_path / "ingest.lock")
        monkeypatch.setattr(ing, "get_soil", lambda: _soil_ctx(self.soil))
        monkeypatch.setattr(ing, "get_core", lambda: _core_ctx(self.core))

        self.conversions = 0

        def _fake_convert(path, timeout_s):
            self.conversions += 1
            return {"status": "ok",
                    "document": {"name": path.name},
                    "markdown": "hello statement\n",
                    "engine": {"name": "docling", "version": "2.153.0"},
                    "seconds": 1.0, "pages": 1}

        monkeypatch.setattr(ing, "worker_convert", _fake_convert)
        monkeypatch.setattr(ing, "page_count", lambda p: 1)

    # -- driving ---------------------------------------------------------

    def add_file(self, name, body):
        p = ing.WATCH_DIR / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
        return p

    def run(self):
        return ing.main()

    # -- observing -------------------------------------------------------

    def counts(self):
        """(live File facts, live Documents, live Artifacts) across ALL
        shas — the corpus the tests mint."""
        files = self.soil._conn.execute(
            "SELECT COUNT(*) c FROM item WHERE _type='File'"
            " AND superseded_by IS NULL").fetchone()["c"]
        docs = self.soil._conn.execute(
            "SELECT COUNT(*) c FROM item WHERE _type='Document'"
            " AND superseded_by IS NULL").fetchone()["c"]
        arts = self.core._conn.execute(
            "SELECT COUNT(*) c FROM entity WHERE type='Artifact'"
            " AND superseded_by IS NULL").fetchone()["c"]
        return files, docs, arts

    def rows_of_type(self, _type):
        return self.soil._conn.execute(
            "SELECT * FROM item WHERE _type=?", (_type,)).fetchall()

    def triage_uuid(self):
        row = self.core._conn.execute(
            "SELECT uuid FROM entity WHERE type='Scope'").fetchone()
        return row["uuid"]


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch)


# ---------------------------------------------------------------------------
# The happy path: a saved-page .html mints the full chain, HTML provenance
# ---------------------------------------------------------------------------

def test_html_watch_file_mints_full_chain_with_html_provenance(h):
    body = b"<!doctype html><html><body>saved page</body></html>"
    p = h.add_file("saved.html", body)
    assert h.run() == 0
    sha = hashlib.sha256(body).hexdigest()

    assert h.counts() == (1, 1, 1)
    assert h.conversions == 1

    fact = h.rows_of_type("File")[0]
    data = json.loads(fact["data"])
    meta = json.loads(fact["metadata"])
    assert data["mime_type"] == "text/html"
    assert data["content_path"] == f"{sha[0:2]}/{sha[2:4]}/{sha}.html"
    assert meta["provider"] == "docling"
    assert meta["source"] == "documents_watch"
    assert meta["origin_path"] == "saved.html"
    assert meta["scopes"] == [h.triage_uuid()]

    store_copy = ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.html"
    assert store_copy.read_bytes() == body
    assert not p.exists()                     # mirror move happened
    assert (ing.DONE_DIR / "saved.html").exists()
    assert ing.pending_new_documents() == []  # no per-minute refire

    doc = h.rows_of_type("Document")[0]
    assert json.loads(doc["data"])["format"] == "docling_document"

    art = h.core._conn.execute(
        "SELECT data FROM entity WHERE type='Artifact'").fetchone()
    art_data = json.loads(art["data"])
    assert art_data["content"] == "hello statement\n"
    assert art_data["source"]["sha256"] == sha
    assert art_data["source"]["file_uuid"] == fact["uuid"]


# ---------------------------------------------------------------------------
# The misnamed class: non-HTML bytes behind an .html name quarantine early
# ---------------------------------------------------------------------------

def test_misnamed_html_quarantines_not_html(h, capsys):
    body = b"%PDF-1.4 not actually html"
    p = h.add_file("looks-html.html", body)
    assert h.run() == 0
    sha = hashlib.sha256(body).hexdigest()

    # the File fact + mirror slot still happen (quarantine keeps the fact)
    assert h.counts() == (1, 0, 0)
    assert h.conversions == 0                 # the worker was never touched
    assert ing.pending_new_documents() == []  # and it left the watch

    ledger = json.loads(ing.failed_file_path().read_text())
    assert ledger[sha]["reason"] == "not_html"
    assert ledger[sha]["filename"] == "looks-html.html"

    out = capsys.readouterr().out
    assert "ARTIFACT-SKIP(not_html)" in out


# ---------------------------------------------------------------------------
# The PDF lane is untouched: same stores, same mime, suffix-dispatched
# ---------------------------------------------------------------------------

def test_pdf_lane_unchanged(h):
    body = b"%PDF-1.4 suffix dispatch pin"
    p = h.add_file("statement.pdf", body)
    assert h.run() == 0
    sha = hashlib.sha256(body).hexdigest()

    fact = h.rows_of_type("File")[0]
    data = json.loads(fact["data"])
    assert data["mime_type"] == "application/pdf"
    assert data["content_path"] == f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"

    assert (ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf").exists()
    assert not p.exists()
    assert (ing.DONE_DIR / "statement.pdf").exists()
    assert h.counts() == (1, 1, 1)
    assert h.conversions == 1


def test_inspect_document_dispatches_on_suffix(h):
    pdf = h.add_file("a.pdf", b"%PDF-1.4 real pdf")
    html = h.add_file("b.html", b"<html><body>hi</body></html>")
    fake = h.add_file("c.html", b"%PDF-1.4 misnamed")
    dat = h.add_file("d.dat", b"%PDF-1.4 odd suffix")
    junk = h.add_file("e.dat", b"neither pdf nor html")
    # pdf (and unknown suffixes) go through the pdfinfo probe lane
    assert ing.inspect_document(pdf) == (1, None)
    assert ing.inspect_document(dat) == (1, None)
    assert ing.inspect_document(junk) == (None, "not_pdf")
    # html: content check only — no page-count probe, worker reports pages
    assert ing.inspect_document(html) == (None, None)
    assert ing.inspect_document(fake) == (None, "not_html")


def test_is_html_file_content_check(h, tmp_path):
    htmls = {
        "plain": b"<html><body>x</body></html>",
        "doctype": b"<!doctype html><html>",
        "upper": b"<!DOCTYPE HTML>",
        "bom": b"\xef\xbb\xbf<html>",
        "lead-ws": b"\n\n  <!doctype html>",
        "bom-ws": b"\xef\xbb\xbf  <html>",
    }
    for name, body in htmls.items():
        p = tmp_path / f"{name}.html"
        p.write_bytes(body)
        assert ing.is_html_file(p) is True, name
    non_htmls = {
        "empty": b"",
        "pdf-bytes": b"%PDF-1.4 <html>",
        "binary": b"\x89PNG\r\n\x1a\n<html",
        "markup-not-leading": b"plain text mentioning <html> late",
    }
    for name, body in non_htmls.items():
        p = tmp_path / f"{name}.bin"
        p.write_bytes(body)
        assert ing.is_html_file(p) is False, name
    assert ing.is_html_file(tmp_path / "missing.html") is False


def test_store_copy_no_suffix_keeps_pdf_naming(h):
    p = h.tmp / "suffixless"
    p.write_bytes(b"%PDF-1.4 no suffix")
    sha = "ab" * 32
    dest = ing.store_copy(p, sha)
    assert dest.name == f"{sha}.pdf"
    assert dest.exists()
