"""Ingest-time content dedupe (issue #21) — the double-ingest invariant.

Fires the ingest twice over the same PDF set and asserts exactly one
live File → Document → Artifact chain per sha256, the second pass a
no-op; plus the guard-audit pins: two-path uuid forms (soil_-prefixed vs
plain), superseded-history reappearance (CSS20), the heal-vs-dedupe
interplay (an amended fact whose predecessor's chain is live is COVERED,
not a mint queue), and the heal still minting when genuinely nothing
exists. No system stack: in-memory sqlite with the real column shapes
(the test_scope_inheritance style), a real filesystem for the watch /
store / mirror dirs, worker + page-count faked at the module seam.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_ingest_dedupe.py -q
"""

import hashlib
import json
import sqlite3
import uuid as uuid_mod
from contextlib import contextmanager

import pytest

import ingest_documents as ing

NOW = "2026-12-01T00:00:00+00:00"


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

    def add_pdf(self, name="statement.pdf", body=b"%PDF-1.4 dedupe me"):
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

    def mint_file_fact(self, sha, superseded_by=None,
                       realized=NOW, filename="amended.pdf"):
        """A documents_watch File fact, optionally stamped superseded
        (the amend flow's shape: successor live, predecessor marked)."""
        fact = ing.create_email_item(
            _type="File", realized_at=realized, canonical_at=NOW,
            fidelity="full",
            data={"filename": filename, "mime_type": "application/pdf",
                  "size": 10, "sha256": sha, "title": "amended",
                  "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"},
            metadata={"provider": "docling", "source": "documents_watch",
                      "origin_path": filename, "scopes": ["scope-x"]},
        )
        self.soil.create_fact(fact)
        if superseded_by:
            self.soil._conn.execute(
                "UPDATE item SET superseded_by=? WHERE uuid=?",
                (superseded_by, fact.uuid))
        return fact.uuid

    def triage_uuid(self):
        row = self.core._conn.execute(
            "SELECT uuid FROM entity WHERE type='Scope'").fetchone()
        return row["uuid"]


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch)


# ---------------------------------------------------------------------------
# The issue's invariant: double ingest → one live chain, second pass a no-op
# ---------------------------------------------------------------------------

def test_double_ingest_mints_one_chain_and_second_pass_is_noop(h):
    h.add_pdf()
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)
    assert h.conversions == 1

    # the same content reappears in the watch dir (the 2026-11-30 wave
    # shape: byte-identical PDF, ~one mint per watch firing before the fix)
    h.add_pdf()
    assert h.run() == 0  # a DUP tick must not fail the run

    assert h.counts() == (1, 1, 1)  # exactly ONE live chain per sha256
    assert h.conversions == 1       # second pass did not reconvert
    assert ing.pending_new_documents() == []  # no per-minute refire


def test_two_different_pdfs_ingest_two_chains(h):
    h.add_pdf("a.pdf", b"%PDF-1.4 document A")
    h.add_pdf("b.pdf", b"%PDF-1.4 document B")
    assert h.run() == 0
    assert h.counts() == (2, 2, 2)
    h.add_pdf("a.pdf", b"%PDF-1.4 document A")  # only a.pdf reappears
    h.add_pdf("b.pdf", b"%PDF-1.4 document B")
    assert h.run() == 0
    assert h.counts() == (2, 2, 2)
    assert h.conversions == 2


# ---------------------------------------------------------------------------
# Guard-audit pins: fact lookup vs superseded history
# ---------------------------------------------------------------------------

def test_fact_exists_for_sha_returns_live_newest_and_skips_history(h):
    sha = "aa" * 32
    v1 = h.mint_file_fact(sha, realized="2026-11-26T13:59:42+00:00")
    v2 = h.mint_file_fact(sha, realized="2026-11-29T23:10:30+00:00")
    h.soil._conn.execute(
        "UPDATE item SET superseded_by=? WHERE uuid=?", (v2, v1))
    # amend shape: predecessor superseded, successor live → successor wins
    assert ing.fact_exists_for_sha(h.soil, sha) == v2

    # history only: everything superseded → None (a mint would be CSS20)
    h.soil._conn.execute(
        "UPDATE item SET superseded_by=? WHERE uuid=?", ("soil_x", v2))
    assert ing.fact_exists_for_sha(h.soil, sha) is None
    assert ing.file_fact_history_exists(h.soil, sha) is True


def test_superseded_history_reappearance_does_not_reingest(h):
    body = b"%PDF-1.4 deliberately superseded"
    h.add_pdf(body=body)
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)

    # the operator supersedes the whole chain (dedupe heal / remediation)
    h.soil._conn.execute(
        "UPDATE item SET superseded_by='soil_successor' WHERE _type IN"
        " ('File', 'Document')")
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_successor'"
        " WHERE type='Artifact'")

    h.add_pdf(body=body)  # the file reappears anyway
    assert h.run() == 0
    assert h.counts() == (0, 0, 0)   # nothing re-minted (CSS20 gate)
    assert h.conversions == 1
    assert ing.pending_new_documents() == []  # and it left the watch


# ---------------------------------------------------------------------------
# Guard-audit pins: the two-path uuid trap
# ---------------------------------------------------------------------------

def test_make_document_fact_idempotent_across_uuid_forms(h):
    sha = "bb" * 32
    resp = {"status": "ok", "document": {"k": "v"}, "markdown": "m",
            "engine": {"name": "docling", "version": "2"}, "seconds": 1.0,
            "pages": 1}
    prefixed = "soil_12345678-1111-2222-3333-444444444444"
    plain = prefixed[5:]
    u1, _, _ = ing.make_document_fact(h.soil, resp, prefixed, "d.pdf",
                                      sha, NOW, "triage")
    u2, _, _ = ing.make_document_fact(h.soil, resp, plain, "d.pdf",
                                      sha, NOW, "triage")
    assert u1 == u2  # one live Document — the plain-form lookup must hit
    assert len(h.rows_of_type("Document")) == 1


def test_missing_artifacts_have_set_matches_both_pointer_forms(h):
    sha = "cc" * 32
    prefixed_fact = h.mint_file_fact(sha)
    # historical pointers could land plain (the two-path reality); both
    # forms must count as COVERED
    for pointer in (prefixed_fact, prefixed_fact[5:]):
        h.core.entity.create("Artifact", {
            "label": "x", "content": "c",
            "source": {"file_uuid": pointer, "sha256": sha},
        })
        small, large = ing.missing_artifacts()
        assert small == [] and large == []  # fact is covered either way


# ---------------------------------------------------------------------------
# The wave classes the fix exists for
# ---------------------------------------------------------------------------

def test_amended_fact_reappearance_covered_by_predecessor_chain(h):
    """The COMBINE STATEMENT_202406 wave: the operator amends the File
    fact (supersede + successor), the chain stays on the predecessor —
    a reappearance must be COVERED, not mint a parallel chain for the
    successor (the heal's 2026-11-30 duplicate)."""
    body = b"%PDF-1.4 amended statement"
    h.add_pdf(body=body)
    assert h.run() == 0
    files, docs, _ = h.counts()
    assert (files, docs) == (1, 1)

    # the amend: successor minted live, predecessor marked superseded
    sha = hashlib.sha256(body).hexdigest()
    v1 = h.soil._conn.execute(
        "SELECT uuid FROM item WHERE _type='File'").fetchone()["uuid"]
    v2 = h.mint_file_fact(sha, realized="2026-11-29T23:10:30+00:00")
    h.soil._conn.execute(
        "UPDATE item SET superseded_by=? WHERE uuid=?", (v2, v1))

    h.add_pdf(body=body)  # reappearance post-amend
    assert h.run() == 0
    f, d, a = h.counts()
    assert (f, d, a) == (1, 1, 1)    # still ONE live chain for the sha
    assert h.conversions == 1
    # the live fact is the successor, but no chain was minted for it —
    # the predecessor's chain covers the content
    live_files = h.soil._conn.execute(
        "SELECT uuid FROM item WHERE _type='File'"
        " AND superseded_by IS NULL").fetchall()
    assert [r["uuid"] for r in live_files] == [v2]


def test_make_artifact_sha_guard_skips_without_touching_worker(h):
    body = b"%PDF-1.4 guard probe"
    h.add_pdf(body=body)
    assert h.run() == 0
    assert h.conversions == 1
    sha = hashlib.sha256(body).hexdigest()  # the original left the watch
    store_path = ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf"
    fact_uuid = h.soil._conn.execute(
        "SELECT uuid FROM item WHERE _type='File'").fetchone()["uuid"]
    status, detail = ing.make_artifact(store_path, fact_uuid, sha,
                                       "rel", "probe.pdf", h.triage_uuid())
    assert status == ing.DUP
    # the fact's own chain (live) is the most specific guard
    assert "already minted" in detail
    assert h.conversions == 1  # the worker was never touched


def test_cross_provider_file_in_triage_is_reused_not_duplicated(h):
    """memogarden#23: a File fact already ingested by another provider (e.g.
    gmail_api) in Triage is reused by docling-extractor instead of minting a
    duplicate File fact."""
    body = b"%PDF-1.4 already from gmail"
    sha = hashlib.sha256(body).hexdigest()
    gmail_fact = ing.create_email_item(
        _type="File",
        realized_at=NOW,
        canonical_at=NOW,
        fidelity="full",
        data={
            "filename": "invoice.pdf",
            "mime_type": "application/pdf",
            "size": len(body),
            "sha256": sha,
            "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf",
        },
        metadata={
            "provider": "gmail",
            "source": "gmail_api",
            "scopes": [h.triage_uuid()],
        },
    )
    h.soil.create_fact(gmail_fact)

    h.add_pdf(name="invoice.pdf", body=body)
    assert h.run() == 0
    f, d, a = h.counts()
    assert (f, d, a) == (1, 1, 1)
    live_uuids = [
        r["uuid"]
        for r in h.soil._conn.execute(
            "SELECT uuid FROM item WHERE _type='File' AND superseded_by IS NULL"
        ).fetchall()
    ]
    assert live_uuids == [gmail_fact.uuid]


def test_cross_scope_file_does_not_block_triage_ingest(h):
    """memogarden#23 (File-fact layer, untouched by the 2026-12-10 ruling):
    identical bytes whose only prior presence is a File fact in another
    scope still mint a separate File fact + chain in Triage. (Artifact-level
    dedupe would block only on a LIVE same-sha Artifact — none exists here;
    and File facts deliberately stay within-scope, never globally deduped.)"""
    body = b"%PDF-1.4 separate scope copy"
    sha = hashlib.sha256(body).hexdigest()
    other_fact = ing.create_email_item(
        _type="File",
        realized_at=NOW,
        canonical_at=NOW,
        fidelity="full",
        data={
            "filename": "copy.pdf",
            "mime_type": "application/pdf",
            "size": len(body),
            "sha256": sha,
            "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf",
        },
        metadata={
            "provider": "gmail",
            "source": "gmail_api",
            "scopes": ["scope-other"],
        },
    )
    h.soil.create_fact(other_fact)

    h.add_pdf(name="copy.pdf", body=body)
    assert h.run() == 0
    f, d, a = h.counts()
    assert (f, d, a) == (2, 1, 1)


def test_superseded_history_in_other_scope_does_not_block_triage(h):
    """memogarden#23: CSS20 history gating is scoped — a superseded File in a
    different scope must not block ingesting the same bytes into Triage."""
    body = b"%PDF-1.4 superseded elsewhere"
    sha = hashlib.sha256(body).hexdigest()
    h.mint_file_fact(sha, superseded_by="soil_deadbeef", filename="old.pdf")

    h.add_pdf(name="fresh.pdf", body=body)
    assert h.run() == 0
    f, d, a = h.counts()
    assert (f, d, a) == (1, 1, 1)

    assert h.conversions == 1  # the worker was never touched


def test_heal_still_mints_when_no_chain_exists(h):
    """No over-block: a fact whose artifact genuinely never landed (crash
    recovery) must still heal through make_artifact's guard."""
    sha = "dd" * 32
    fact_uuid = h.mint_file_fact(sha, filename="crashed.pdf")
    store_path = ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf"
    store_path.parent.mkdir(parents=True, exist_ok=True)
    store_path.write_bytes(b"%PDF-1.4 crashed")  # the store copy exists

    assert h.run() == 0          # phase 1 empty; phase 2 heals the fact
    assert h.conversions == 1
    files, docs, arts = h.counts()
    assert (files, docs, arts) == (1, 1, 1)
