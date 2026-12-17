"""srcdoc flatten (2026-12-17) — SPA bundles keep their prose inside
<iframe srcdoc="…"> attribute values the docling HTML backend never
walks; make_artifact now unwraps them pre-conversion via a /tmp copy
(original store bytes never touched), stamping a preprocess marker on
the Document fact. Pins: the happy path (worker receives the unescaped
fragment, temp cleaned up), the direct-store path when no srcdoc exists,
nested-srcdoc depth cap, fragment-only script/style stripping, the
DOCLING_SRCDOC_FLATTEN kill switch, a muse-style bundle end-to-end, and
flatten_html unit edges (quote styles, multiple iframes, empty value,
8× growth guard). No system stack: in-memory sqlite with the real
column shapes (the test_ingest_html style), a real filesystem for the
watch / store / mirror dirs, worker + page-count faked at the module
seam — the fake worker records the path and text it received.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_ingest_html_flatten.py -q
"""

import hashlib
import json
import sqlite3
import tempfile
import uuid as uuid_mod
from contextlib import contextmanager
from pathlib import Path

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


def esc(s: str) -> str:
    """One HTML-attribute escaping layer (& first) — the muse srcdoc
    shape (&lt; &gt; &amp; &quot; forms)."""
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace('"', "&quot;"))


def _nested(levels: int) -> str:
    """A srcdoc iframe nested `levels` deep (level 1 = outermost)."""
    frag = f"<p>LEVEL{levels}</p>"
    for n in range(levels - 1, 0, -1):
        frag = f'<p>LEVEL{n}</p><iframe srcdoc="{esc(frag)}"></iframe>'
    return f"<html><body>{frag}</body></html>"


class Harness:
    """One ingest environment: fake Soil/Core, real watch/store dirs,
    counted fake conversion that records what it received."""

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
        # pin both kill switches ON regardless of ambient environment
        monkeypatch.setenv("DOCLING_SRCDOC_FLATTEN", "1")
        monkeypatch.setenv("DOCLING_OCR_AUTOFILE", "1")

        self.conversions = 0
        self.received_path: Path | None = None
        self.received_text: str | None = None
        self.received_existed: bool | None = None

        def _fake_convert(path, timeout_s):
            self.conversions += 1
            self.received_path = Path(path)
            self.received_existed = self.received_path.exists()
            self.received_text = self.received_path.read_text(
                encoding="utf-8")
            return {"status": "ok",
                    "document": {"name": path.name},
                    "markdown": self.received_text,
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
        """(live File facts, live Documents, live Artifacts)."""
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

    def store_copy_for(self, body):
        sha = hashlib.sha256(body).hexdigest()
        return (ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.html")

    def artifact_data(self):
        art = self.core._conn.execute(
            "SELECT data FROM entity WHERE type='Artifact'").fetchone()
        return json.loads(art["data"])

    def document_metadata(self):
        doc = self.rows_of_type("Document")[0]
        return json.loads(doc["metadata"])


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch)


# ---------------------------------------------------------------------------
# (a) happy path: the worker receives the unwrapped fragment via a /tmp
# copy; store bytes untouched; preprocess marker on the Document fact
# ---------------------------------------------------------------------------

def test_srcdoc_html_converts_unwrapped_temp_copy(h):
    story = "<h1>Caravan Notes</h1><p>The caravan left at dawn.</p>"
    body = ("<!doctype html><html><head><title>Saved</title></head><body>"
            "<nav>chrome bar</nav>"
            '<iframe width="600" srcdoc="' + esc(story)
            + '" allowfullscreen></iframe>'
            "</body></html>").encode()
    h.add_file("story.html", body)
    assert h.run() == 0
    store_copy = h.store_copy_for(body)

    assert h.counts() == (1, 1, 1)
    assert h.conversions == 1
    # the worker saw a /tmp .html copy, not the store bytes
    assert h.received_path is not None
    assert h.received_path != store_copy
    assert h.received_path.suffix == ".html"
    assert h.received_path.parent == Path(tempfile.gettempdir())
    assert h.received_existed is True
    assert "The caravan left at dawn." in h.received_text
    assert "<h1>Caravan Notes</h1>" in h.received_text
    assert "srcdoc" not in h.received_text.lower()
    # the temp is gone once run() returned
    assert not h.received_path.exists()
    # the original store bytes were never modified
    assert store_copy.read_bytes() == body

    assert "The caravan left at dawn." in h.artifact_data()["content"]
    assert h.document_metadata()["preprocess"] == "srcdoc_flatten"


# ---------------------------------------------------------------------------
# (b) no srcdoc → the store path itself converts; no preprocess key
# ---------------------------------------------------------------------------

def test_no_srcdoc_html_converts_store_path_directly(h):
    body = b"<!doctype html><html><body>plain saved page</body></html>"
    h.add_file("plain.html", body)
    assert h.run() == 0
    store_copy = h.store_copy_for(body)

    assert h.counts() == (1, 1, 1)
    assert h.conversions == 1
    assert h.received_path == store_copy
    assert "preprocess" not in h.document_metadata()


# ---------------------------------------------------------------------------
# (c) nested srcdoc: flattened up to the max_depth cap, deeper nesting
# left as-is (escaped) without crashing
# ---------------------------------------------------------------------------

def test_nested_srcdoc_flattens_to_cap_and_leaves_deeper_escaped():
    out = ing.flatten_html(_nested(6))  # default cap 4 → 4 unwraps
    assert all(f"LEVEL{n}" in out for n in range(1, 6))
    assert out.count("<iframe") == 1          # only the level-6 shell left
    assert "&lt;p&gt;LEVEL6&lt;/p&gt;" in out
    assert "LEVEL6<" not in out               # deeper content stayed escaped

    out8 = ing.flatten_html(_nested(6), max_depth=8)
    assert out8.count("<iframe") == 0
    assert "LEVEL6" in out8


# ---------------------------------------------------------------------------
# (d) script/style blocks inside the fragment are stripped from what the
# worker receives; the outer document's own blocks stay (fragments only)
# ---------------------------------------------------------------------------

def test_script_style_stripped_from_inserted_fragment_only(h):
    frag = ('<style>.prose{color:red}</style>'
            "<p>PROSE PARAGRAPH</p>"
            "<script>tracker()</script>")
    body = ("<html><head><style>nav{color:blue}</style></head><body>"
            '<iframe srcdoc="' + esc(frag) + '"></iframe>'
            "</body></html>").encode()
    h.add_file("noisy.html", body)
    assert h.run() == 0

    assert ".prose{color:red}" not in h.received_text
    assert "tracker()" not in h.received_text
    assert "<script>" not in h.received_text  # fragment's script stripped,
    # and the outer document's own style block survives (stripping is
    # fragment-only — docling already drops outer script content)
    assert "PROSE PARAGRAPH" in h.received_text
    # the outer document's own style block survives (stripping is
    # fragment-only — docling already drops outer script content)
    assert "nav{color:blue}" in h.received_text
    assert h.document_metadata()["preprocess"] == "srcdoc_flatten"


# ---------------------------------------------------------------------------
# (e) kill switch: DOCLING_SRCDOC_FLATTEN off → store path converts
# verbatim, no preprocess marker
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("off", ["0", "false", "off", "no"])
def test_kill_switch_converts_store_verbatim(h, monkeypatch, off):
    body = ('<html><body><iframe srcdoc="' + esc("<p>Switch prose.</p>")
            + '"></iframe></body></html>').encode()
    h.add_file("switched.html", body)
    monkeypatch.setenv("DOCLING_SRCDOC_FLATTEN", off)
    assert h.run() == 0
    store_copy = h.store_copy_for(body)

    assert h.conversions == 1
    assert h.received_path == store_copy
    assert "&lt;p&gt;" in h.received_text  # verbatim escaped bytes
    assert "preprocess" not in h.document_metadata()
    assert store_copy.read_bytes() == body


# ---------------------------------------------------------------------------
# (f) minimal muse-style bundle end-to-end through ing.main()
# ---------------------------------------------------------------------------

def test_muse_style_bundle_end_to_end(h):
    story = ("<h1>The Night Market</h1>"
             "<p>Lanterns swung over the alley while vendors called "
             "out the evening specials.</p>"
             "<blockquote>Every stall had its own story.</blockquote>")
    body = ('<!doctype html><html><head><meta charset="utf-8">'
            "<title>Saved muse page</title></head>"
            "<body><nav>site chrome</nav>"
            '<iframe width="640" height="360" srcdoc="' + esc(story)
            + '" allowfullscreen></iframe>'
            "</body></html>").encode()
    h.add_file("muse.html", body)
    assert h.run() == 0

    assert h.counts() == (1, 1, 1)  # File → Document → Artifact chain minted
    art_data = h.artifact_data()
    assert "The Night Market" in art_data["content"]
    assert "Lanterns swung over the alley" in art_data["content"]
    assert art_data["doc_class"]
    assert art_data["classification"]["method"] == "rules-v2"
    assert h.document_metadata()["preprocess"] == "srcdoc_flatten"


# ---------------------------------------------------------------------------
# (g) flatten_html unit edges
# ---------------------------------------------------------------------------

def test_flatten_html_quote_styles():
    dbl = ('<html><body><p>A</p>'
           '<iframe class="x" srcdoc="&lt;b&gt;deep&lt;/b&gt;"></iframe>'
           "</body></html>")
    out = ing.flatten_html(dbl)
    assert "<b>deep</b>" in out
    assert "srcdoc" not in out.lower()

    sgl = "<html><body><iframe srcdoc='&lt;i&gt;solo&lt;/i&gt;'></iframe></body></html>"
    out = ing.flatten_html(sgl)
    assert "<i>solo</i>" in out
    assert "srcdoc" not in out.lower()


def test_flatten_html_multiple_iframes():
    body = ("<body>"
            '<iframe srcdoc="&lt;p&gt;one&lt;/p&gt;"></iframe>'
            "<p>middle</p>"
            "<iframe srcdoc='&lt;p&gt;two&lt;/p&gt;'></iframe>"
            "</body>")
    out = ing.flatten_html(body)
    assert "<p>one</p>" in out
    assert "<p>two</p>" in out
    assert "<p>middle</p>" in out
    assert "srcdoc" not in out.lower()


def test_flatten_html_empty_srcdoc_no_crash():
    body = '<p>keep</p><iframe srcdoc=""></iframe>'
    assert "keep" in ing.flatten_html(body)


def test_flatten_html_no_srcdoc_noop():
    body = "<html><body><p>plain</p></body></html>"
    assert ing.flatten_html(body) == body


def test_flatten_html_growth_cap_returns_input(monkeypatch):
    # unescape alone can only shrink, so the 8× guard is exercised by
    # inflating at the html.unescape seam (monkeypatch restores it)
    monkeypatch.setattr(
        ing.html, "unescape",
        lambda s: s + "<p>" + "filler " * (8 * max(len(s), 1)) + "</p>",
    )
    body = ('<html><body>'
            '<iframe srcdoc="&lt;p&gt;x&lt;/p&gt;"></iframe>'
            "</body></html>")
    assert ing.flatten_html(body) == body
