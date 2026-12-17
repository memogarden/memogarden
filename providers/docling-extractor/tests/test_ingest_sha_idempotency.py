"""Artifact-level sha256 idempotency (operator ruling 2026-12-10).

"Repeated ingestion runs should not be producing duplicate files." The
proven live bug: artifact 27442695 (PERSONAL CREDIT CARD STATEMENT_Nov
2026.pdf) was minted 2026-12-09T16:04Z by the heal lane over the
deliberately retired f2ebd18e — same source.sha256, same File fact —
because every artifact-level guard was (a) scope-partitioned and (b)
live-only, so a retired chain read as "missing artifact".

The pins here:
  - artifact dedupe is GLOBAL (a live same-sha Artifact in any scope is a
    dup — never a parallel chain across scopes);
  - skip ONLY on a live match at the FRESH gate (a superseded-only
    predecessor is a deliberate retirement; a fresh ingestion is honest
    new state);
  - the heal lane never re-mints a fact that already minted ONCE (live
    or superseded chain on the fact = not an outage);
  - File facts are NOT globally deduped (provenance facts may repeat —
    the within-scope reuse is the File-fact layer's contract);
  - every artifact-mint guard skip surfaces as `artifacts_deduped` in
    the run summary.

No system stack: in-memory sqlite with the real column shapes
(the test_ingest_dedupe Harness), worker + page-count faked at the
module seam.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_ingest_sha_idempotency.py -q
"""

import hashlib
from pathlib import Path

import pytest

import ingest_documents as ing
from test_ingest_dedupe import NOW, Harness


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch)


# -- helpers -------------------------------------------------------------


def _artifact_for(h, fact_uuid: str, sha: str, scopes: list[str]) -> str:
    """Mint an Artifact row the way make_artifact would (core entity,
    plain uuid), pointing at `fact_uuid`."""
    return h.core.entity.create("Artifact", {
        "label": "artifact.pdf", "content": "c",
        "scopes": scopes,
        "source": {"file_uuid": fact_uuid, "sha256": sha},
    })


def _sha_of(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def _artifact_uuid_by_sha(h, sha: str) -> str:
    return h.core._conn.execute(
        """SELECT uuid FROM entity WHERE type='Artifact'
             AND json_extract(data,'$.source.sha256')=?""",
        (sha,),
    ).fetchone()["uuid"]


def _store_copy(h, body: bytes) -> None:
    sha = _sha_of(body)
    p = ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)


# -- the proven bug: heal over a deliberately retired chain ---------------


def test_proven_bug_heal_never_remints_retired_chain(h):
    """2026-12-09 live bug, regression-pinned: artifact 27442695 was
    minted by the heal over retired f2ebd18e (operator dedupe superseded
    it into a DIFFERENT-sha canonical of the same statement). After the
    fix, the tick must see the fact as already-minted and do NOTHING."""
    body_a = b"%PDF-1.4 statement file A (11145bd4-analogue)"
    h.add_pdf(name="statement_a.pdf", body=body_a)
    assert h.run() == 0
    body_b = b"%PDF-1.4 statement file B (re-download, byte-different)"
    h.add_pdf(name="statement_b.pdf", body=body_b)
    assert h.run() == 0
    assert h.counts() == (2, 2, 2)

    # operator dedupe: retire A1 into B2 — cross-sha supersede, the
    # 1955daeb shape (same statement, different file bytes)
    a1 = _artifact_uuid_by_sha(h, _sha_of(body_a))
    b2 = _artifact_uuid_by_sha(h, _sha_of(body_b))
    h.core._conn.execute(
        "UPDATE entity SET superseded_by=? WHERE uuid=?", (b2, a1))

    # the next tick: fact A still live, its only artifact retired — the
    # pre-12-10 pipeline minted a third artifact here (27442695)
    assert h.run() == 0
    assert h.counts() == (2, 2, 1)   # retired A1 stays retired; NO re-mint
    assert h.conversions == 2        # the worker was never re-consulted
    assert ing.missing_candidates() == []  # not even listed as pending


def test_heal_prefilter_covers_minted_once_fact_even_retired(h):
    """Unit pin for the pre-filter: a live File fact whose artifact was
    superseded is in minted_uuids — never a heal candidate (the heal is
    for facts whose artifact never landed)."""
    body = b"%PDF-1.4 retired chain probe"
    sha = _sha_of(body)
    _store_copy(h, body)
    fact_uuid = h.mint_file_fact(sha, filename="retired-chain.pdf")
    art = _artifact_for(h, fact_uuid, sha, ["scope-x"])
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_canonical' WHERE uuid=?",
        (art,))
    assert ing.missing_candidates() == []


# -- guard contract on make_artifact (the minting chokepoint) --------------


def test_make_artifact_refuses_fact_with_retired_chain(h):
    sha = "ee" * 32
    fact_uuid = h.mint_file_fact(sha, filename="retired.pdf")
    art = _artifact_for(h, fact_uuid, sha, ["scope-x"])
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_canon' WHERE uuid=?", (art,))
    status, detail = ing.make_artifact(
        Path("/unused/never-probed.pdf"), fact_uuid, sha,
        "rel", "retired.pdf", h.triage_uuid())
    assert status == ing.DUP
    assert "already minted" in detail
    assert h.conversions == 0  # decided before the worker seam


def test_make_artifact_retired_chain_guard_matches_both_uuid_forms(h):
    """Two-path reality: a plain-form file_uuid pointer in a stored
    artifact must still match the prefixed fact uuid (and vice versa)."""
    sha = "ab" * 32
    prefixed = h.mint_file_fact(sha, filename="forms.pdf")
    plain = prefixed[5:]
    _artifact_for(h, plain, sha, ["scope-x"])  # plain pointer, live
    status, _ = ing.make_artifact(
        Path("/unused.pdf"), prefixed, sha, "rel", "forms.pdf",
        h.triage_uuid())
    assert status == ing.DUP


def test_make_artifact_global_live_guard_cross_scope(h):
    """A LIVE same-sha Artifact in another scope is a dup — the guard no
    longer partitions by scope set (the pre-12-10 hole)."""
    sha = "ff" * 32
    fact_uuid = h.mint_file_fact(sha, filename="fresh.pdf")  # never minted
    _artifact_for(h, "soil_finance_fact", sha, ["scope-finance"])  # live
    status, detail = ing.make_artifact(
        Path("/unused.pdf"), fact_uuid, sha, "rel", "fresh.pdf",
        h.triage_uuid())
    assert status == ing.DUP
    assert "already covers" in detail
    assert h.conversions == 0


# -- the fresh gate: global, live-only -------------------------------------


def test_watch_gate_global_live_chain_mints_nothing(h):
    """A fresh watch file whose sha is covered by a live Artifact in
    another scope: skipped BEFORE any File fact / Document / conversion —
    never a parallel chain, nothing minted at all."""
    body = b"%PDF-1.4 already filed elsewhere"
    sha = _sha_of(body)
    _artifact_for(h, "soil_finance_fact", sha, ["scope-finance"])  # live
    h.add_pdf(name="copy.pdf", body=body)
    assert h.run() == 0
    assert h.counts() == (0, 0, 1)   # no new File fact, no Document, no Artifact
    assert h.conversions == 0
    assert ing.pending_new_documents() == []  # the file still left the watch dir


def test_reused_fact_with_retired_chain_does_not_remint(h, capsys):
    """A live Triage fact whose chain the operator retired: a watch
    reappearance reuses the fact, make_artifact's retired-chain guard
    fires, the run summary shows artifacts_deduped: 1."""
    body = b"%PDF-1.4 retire me"
    h.add_pdf(body=body)
    assert h.run() == 0
    sha = _sha_of(body)
    fact_uuid = h.soil._conn.execute(
        "SELECT uuid FROM item WHERE _type='File'").fetchone()["uuid"]
    art = _artifact_uuid_by_sha(h, sha)
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_canonical' WHERE uuid=?",
        (art,))

    h.add_pdf(body=body)  # the user re-downloads the same file
    assert h.run() == 0
    # one live chain-shape only: the retired artifact stays retired
    assert h.counts() == (1, 1, 0)
    assert h.conversions == 1  # no second conversion
    assert "1 artifacts_deduped" in capsys.readouterr().out


def test_watch_gate_live_only_superseded_chain_mints_fresh(h):
    """Ruling clause 2: the only same-sha Artifact is SUPERSEDED and the
    prior File fact was in another scope → a fresh ingestion mints
    normally (deliberate retirement; fresh ingestion is honest new
    state). Within-scope history stays CSS20-DUPed at the File-fact
    gate — untouched here."""
    old_body = b"%PDF-1.4 deliberately retired bytes"
    old_sha = _sha_of(old_body)
    old_fact = h.mint_file_fact(old_sha, superseded_by="soil_successor",
                                filename="old.pdf")
    art = _artifact_for(h, old_fact, old_sha, ["scope-x"])
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_canon' WHERE uuid=?", (art,))

    h.add_pdf(name="fresh.pdf", body=old_body)
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)   # minted: new Triage fact → doc → artifact
    assert h.conversions == 1


def test_different_sha_after_retirement_mints_normally(h):
    """No over-block: a genuinely new document (different sha) ingests
    even though some other sha's chain was retired."""
    old_sha = "cd" * 32
    old_fact = h.mint_file_fact(old_sha, superseded_by="soil_succ",
                                filename="old.pdf")
    art = _artifact_for(h, old_fact, old_sha, ["scope-x"])
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_canon' WHERE uuid=?", (art,))

    body = b"%PDF-1.4 brand new document"
    h.add_pdf(name="new.pdf", body=body)
    assert h.run() == 0
    assert h.counts() == (1, 1, 1)
    assert h.conversions == 1


# -- heal pre-filter: global live-sha coverage ------------------------------


def test_heal_prefilter_global_sha_coverage_any_scope(h, capsys):
    """A heal candidate whose sha has a LIVE Artifact anywhere is dropped
    before the worker — scope sets are not consulted."""
    body = b"%PDF-1.4 heal dedupe probe"
    sha = _sha_of(body)
    _store_copy(h, body)
    h.mint_file_fact(sha, filename="heal.pdf")           # live, never minted
    _artifact_for(h, "soil_y", sha, ["scope-y"])          # live, other scope

    assert ing.missing_candidates() == []
    assert h.run() == 0
    assert h.conversions == 0
    assert h.counts() == (1, 0, 1)   # no Document, no parallel Artifact
    # dropped at the pre-filter, so the mint guard never fired
    assert "0 artifacts_deduped" in capsys.readouterr().out


def test_heal_still_mints_when_no_live_chain_and_never_minted(h):
    """No over-block: superseded-only sha history elsewhere + a fact that
    never minted = still a genuine heal (crash recovery)."""
    old_body = b"%PDF-1.4 old superseded elsewhere"
    old_sha = _sha_of(old_body)
    old_fact = h.mint_file_fact(old_sha, superseded_by="soil_succ",
                                filename="old.pdf")
    art = _artifact_for(h, old_fact, old_sha, ["scope-x"])
    h.core._conn.execute(
        "UPDATE entity SET superseded_by='entity_canon' WHERE uuid=?", (art,))

    body = b"%PDF-1.4 crashed mid-flight"
    sha = _sha_of(body)
    _store_copy(h, body)
    h.mint_file_fact(sha, filename="crashed.pdf")
    assert h.run() == 0
    assert h.conversions == 1
    assert h.counts() == (1, 1, 1)
