"""backfill_vacuous_ocr — the existing-corpus filing tool (issue #29).

Pins: the filing set is exactly the vacuous content-identity groups
(>1 live member, all members zero-alnum — the dedupe script's
vacuous_content_no_alnum rule); singleton vacuous artifacts are NOT
groups; PDF provenance gates the filing (a captured note in a group is
skipped, its PDF twin still filed); SG-9 scopes off the source File's
LIVE generation (verbatim / explicit-[] verbatim / missing-key → Triage
fallback); a dangling source File skips instead of dead-lettering;
--wet is idempotent (re-run files nothing new) and honours a
pre-existing live request. Same harness family as test_ingest_dedupe.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_backfill_vacuous_ocr.py -q
"""

import hashlib
import json
import types

import pytest

import backfill_vacuous_ocr as bf
import remediation_requests as rr
from system.soil.database import Soil, create_email_item
from test_ingest_dedupe import NOW, Harness, _core_ctx, _soil_ctx
from test_unlock_quarantined import _SYSTEM_RELATION_DDL

VACUOUS = "  \n\t  "  # zero alphanumeric characters
TEXTUAL = "hello statement\n"


@pytest.fixture
def h(tmp_path, monkeypatch):
    harness = Harness(tmp_path, monkeypatch)
    harness.soil._conn.execute(_SYSTEM_RELATION_DDL)
    harness.soil.create_relation = types.MethodType(
        Soil.create_relation, harness.soil)
    monkeypatch.setattr(bf, "get_core", lambda: _core_ctx(harness.core))
    monkeypatch.setattr(bf, "get_soil", lambda: _soil_ctx(harness.soil))
    return harness


def _artifact(h, *, content, filename, scopes=...):
    """One live Artifact with PDF provenance: a documents_watch File fact
    (scopes `...` → ["scope-x"], [] → decided-empty, None → missing key)
    plus the artifact pointing at it. Returns (artifact_uuid, file_uuid)."""
    sha = hashlib.sha256(filename.encode()).hexdigest()
    if scopes is ...:
        meta_scopes = ["scope-x"]
    else:
        meta_scopes = scopes
    metadata = {"provider": "docling", "source": "documents_watch",
                "origin_path": filename}
    if meta_scopes is not None:
        metadata["scopes"] = meta_scopes
    fact = create_email_item(
        _type="File", realized_at=NOW, canonical_at=NOW, fidelity="full",
        data={"filename": filename, "mime_type": "application/pdf",
              "size": 10, "sha256": sha, "title": filename,
              "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"},
        metadata=metadata,
    )
    h.soil.create_fact(fact)
    art_uuid = h.core.entity.create("Artifact", {
        "label": filename,
        "content": content,
        "content_type": "text/markdown",
        "source": {"file_uuid": fact.uuid, "sha256": sha,
                   "document_uuid": f"soil_doc-{sha[:8]}"},
    })
    return art_uuid, fact.uuid


def _requests(h):
    return h.soil._conn.execute(
        "SELECT * FROM item WHERE _type='Message'"
        " AND json_extract(metadata, '$.protocol') = ?",
        (rr.PROTOCOL,)).fetchall()


def _request_targets(h):
    """The artifact uuids (plain) that live requests trigger from."""
    return {r["source"] for r in h.soil._conn.execute(
        "SELECT r.source AS source FROM system_relation r"
        " JOIN item m ON m.uuid = r.target"
        " WHERE r.kind='triggers' AND m.superseded_by IS NULL"
        " AND json_extract(m.metadata, '$.protocol') = ?",
        (rr.PROTOCOL,)).fetchall()}


# ---------------------------------------------------------------------------
# The filing set: vacuous groups only
# ---------------------------------------------------------------------------

def test_vacuous_group_files_one_request_per_member(h):
    a1, f1 = _artifact(h, content=VACUOUS, filename="nric.pdf")
    a2, f2 = _artifact(h, content=VACUOUS, filename="passport.pdf")
    _artifact(h, content=TEXTUAL, filename="statement.pdf")  # not vacuous
    assert bf.main(["--wet"]) == 0

    reqs = _requests(h)
    assert len(reqs) == 2
    assert _request_targets(h) == {a1, a2}
    bodies = {json.loads(json.loads(r["data"])["body"])["file_uuid"]
              for r in reqs}
    assert bodies == {rr.uid_prefixed(f1), rr.uid_prefixed(f2)}


def test_dry_run_writes_nothing(h):
    _artifact(h, content=VACUOUS, filename="a.pdf")
    _artifact(h, content=VACUOUS, filename="b.pdf")
    assert bf.main([]) == 0  # dry is the default
    assert _requests(h) == []


def test_singleton_vacuous_artifact_is_not_a_group(h):
    _artifact(h, content=VACUOUS, filename="lonely.pdf")
    assert bf.main(["--wet"]) == 0
    assert _requests(h) == []


def test_two_distinct_vacuous_singletons_are_not_a_group(h):
    """Different content, both zero-alnum: separate content groups, each a
    singleton — dedupe has nothing to say, so the backfill neither."""
    _artifact(h, content="  \n", filename="one.pdf")
    _artifact(h, content="<!-- empty -->", filename="two.pdf")
    assert bf.main(["--wet"]) == 0
    assert _requests(h) == []


# ---------------------------------------------------------------------------
# Provenance + SG-9
# ---------------------------------------------------------------------------

def test_member_without_pdf_provenance_is_skipped(h):
    """A captured note sharing the vacuous content with a PDF copy: the
    group's PDF member files, the note is skipped."""
    a_pdf, _ = _artifact(h, content=VACUOUS, filename="scan.pdf")
    note_uuid = h.core.entity.create("Artifact", {
        "label": "captured note", "content": VACUOUS,
        "content_type": "text/markdown",
    })  # no source at all — captured notes are not remediable
    assert bf.main(["--wet"]) == 0
    assert _request_targets(h) == {a_pdf}
    assert note_uuid not in _request_targets(h)


def test_dangling_source_file_skips_cleanly(h):
    art_uuid, _ = _artifact(h, content=VACUOUS, filename="ghost.pdf")
    # cut the artifact's file link loose — the File fact is gone
    sha = hashlib.sha256(b"ghost.pdf").hexdigest()
    h.soil._conn.execute("DELETE FROM item WHERE _type='File'")
    assert bf.main(["--wet"]) == 0
    assert _requests(h) == []  # skipped, not dead-lettered later


def test_sg9_scopes_off_the_live_file_generation(h):
    """A relabel supersedes the File fact; the request copies the LIVE
    generation's scopes, never the stale version's (the artifact's
    recorded pointer stays capture-time — the derived_from pin)."""
    a1, f1 = _artifact(h, content=VACUOUS, filename="relabelled.pdf",
                       scopes=["scope-x"])          # v1: stale scopes
    _artifact(h, content=VACUOUS, filename="relabelled-twin.pdf")  # group mass
    sha = hashlib.sha256(b"relabelled.pdf").hexdigest()
    live = create_email_item(
        _type="File", realized_at=NOW, canonical_at=NOW, fidelity="full",
        data={"filename": "relabelled.pdf", "mime_type": "application/pdf",
              "size": 10, "sha256": sha, "title": "relabelled.pdf",
              "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"},
        metadata={"provider": "docling", "source": "documents_watch",
                  "origin_path": "relabelled.pdf", "scopes": []},
    )                                                # v2: decided []
    h.soil.create_fact(live)
    h.soil._conn.execute(
        "UPDATE item SET superseded_by=? WHERE uuid=?", (live.uuid, f1))
    assert bf.main(["--wet"]) == 0
    req = next(r for r in _requests(h)
               if json.loads(json.loads(r["data"])["body"])["artifact_uuid"]
               == f"core_{a1}")
    meta = json.loads(req["metadata"])
    assert meta["scopes"] == []  # the live generation's verbatim decision
    assert meta["derived_from"] == rr.uid_prefixed(f1)


def test_missing_scopes_key_falls_back_to_triage(h):
    a1, _ = _artifact(h, content=VACUOUS, filename="undecided.pdf", scopes=None)
    _artifact(h, content=VACUOUS, filename="undecided-twin.pdf")  # group mass
    assert bf.main(["--wet"]) == 0
    req = next(r for r in _requests(h)
               if json.loads(json.loads(r["data"])["body"])["artifact_uuid"]
               == f"core_{a1}")
    assert json.loads(req["metadata"])["scopes"] == [h.triage_uuid()]


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------

def test_wet_rerun_is_a_noop(h):
    a1, _ = _artifact(h, content=VACUOUS, filename="nric.pdf")
    a2, _ = _artifact(h, content=VACUOUS, filename="passport.pdf")
    assert bf.main(["--wet"]) == 0
    assert len(_requests(h)) == 2
    assert bf.main(["--wet"]) == 0  # re-run: everything exists
    assert len(_requests(h)) == 2


def test_preexisting_live_request_is_respected(h):
    """A request the drain seam / flag route already minted blocks a
    second copy for that member."""
    a1, f1 = _artifact(h, content=VACUOUS, filename="already.pdf")
    a2, _ = _artifact(h, content=VACUOUS, filename="fresh.pdf")
    with bf.get_soil() as soil:
        rr.mint_remediation_request(
            soil, artifact_uuid=a1, document_uuid=None,
            file_uuid=f1, filename="already.pdf", scopes=["scope-x"])
        soil._get_connection().commit()
    assert bf.main(["--wet"]) == 0
    assert len(_requests(h)) == 2
    assert _request_targets(h) == {a1, a2}  # a2 filed, a1 untouched


def test_superseded_request_does_not_block(h):
    """A SUPERSEDED request is history, not a live block."""
    a1, f1 = _artifact(h, content=VACUOUS, filename="revived.pdf")
    a2, _ = _artifact(h, content=VACUOUS, filename="revived-twin.pdf")
    with bf.get_soil() as soil:
        req_uuid, _ = rr.mint_remediation_request(
            soil, artifact_uuid=a1, document_uuid=None,
            file_uuid=f1, filename="revived.pdf", scopes=["scope-x"])
        soil._get_connection().commit()
    h.soil._conn.execute(
        "UPDATE item SET superseded_by='soil_successor' WHERE uuid=?",
        (req_uuid,))
    assert bf.main(["--wet"]) == 0
    # the superseded request stays in the graph (history) AND a fresh one
    # is minted for a1; a2 files its own — 3 total, both members live-covered
    assert len(_requests(h)) == 3
    assert _request_targets(h) == {a1, a2}
