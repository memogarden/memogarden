"""unlock.request.v1 message lane — mint, answer, pending-ness.

Pins unlock_messages.py end-to-end on the Harness family (in-memory
sqlite, fake Soil/Core seams, real store dirs; the system_relation table
bound to the REAL Soil.create_relation): a quarantined password-
protected PDF mints exactly ONE unlock.request.v1 Message (idempotent
across both uuid forms, canonical_at inherited from the source File,
scopes SG-9 verbatim / Triage-fallback / omitted), the drain seam mints
at FIRST quarantine in both phases (and only for password_protected —
not_pdf and convert_failed stay request-free), a seam failure never
fails the tick, --mark answers with an unlock.outcome.v1 Message plus a
result_of relation (the graph IS the completion state — no status
field), and pendingness follows that relation in both target uuid
forms. Same harness family as test_unlock_quarantined /
test_ingest_dedupe.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_unlock_messages.py -q
"""

import hashlib
import json
import types

import pytest

import ingest_documents as ing
import unlock_messages as um
import unlock_quarantined as uq
from system.soil.database import Soil
from test_ingest_dedupe import NOW, Harness
from test_unlock_quarantined import (
    _SYSTEM_RELATION_DDL,
    _seed_quarantined_gmail_file,
)

_SCHEME_BODY = (
    "Please find attached your statement for the period ending 31 Dec 2026. "
    "The password is your NRIC (format DDMMYYYY). Enter it to open the file. "
    "Contact our hotline if you have any queries about your account balance."
)


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.delenv("DOCLING_FAILED_FILE", raising=False)
    monkeypatch.delenv("DOCLING_DRAIN_SOURCES", raising=False)
    monkeypatch.delenv("DOCLING_DRAIN_ACCOUNTS", raising=False)
    harness = Harness(tmp_path, monkeypatch)
    harness.soil._conn.execute(_SYSTEM_RELATION_DDL)
    # bind the real relation mint — the production SQL path runs against
    # the in-memory table
    harness.soil.create_relation = types.MethodType(Soil.create_relation, harness.soil)
    return harness


def _requests(h):
    return h.soil._conn.execute(
        "SELECT * FROM item WHERE _type='Message'"
        " AND json_extract(metadata, '$.protocol') = ?",
        (um.PROTOCOL,),
    ).fetchall()


def _messages_of_protocol(h, protocol):
    return h.soil._conn.execute(
        "SELECT * FROM item WHERE _type='Message'"
        " AND json_extract(metadata, '$.protocol') = ?",
        (protocol,),
    ).fetchall()


def _seed_file_no_scopes(h, *, filename="noscope.pdf"):
    """A quarantined gmail_api File fact whose metadata carries NO scopes
    key at all — _seed_quarantined_gmail_file always defaults scopes to
    Triage, so the missing-key case needs a hand mint (the seeder's
    metadata dict shape, scopes omitted). Returns (file_uuid, sha)."""
    body = f"%PDF-1.4 no scopes {filename}".encode()
    sha = hashlib.sha256(body).hexdigest()
    blob = ing.STORE_ROOT / f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(body)
    fact = ing.create_email_item(
        _type="File", realized_at=NOW, canonical_at=NOW, fidelity="full",
        data={"filename": filename, "mime_type": "application/pdf",
              "size": len(body), "sha256": sha, "title": filename,
              "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"},
        metadata={"provider": "google", "source": "gmail_api",
                  "storage_root": str(ing.STORE_ROOT)},
    )
    h.soil.create_fact(fact)
    ledger = ing.load_failed_shas()  # record_failed_sha rewrites the whole file
    ing.record_failed_sha(
        ledger, sha=sha, reason="password_protected", detail="password_protected",
        filename=filename, file_uuid=fact.uuid, source="gmail_api",
    )
    return fact.uuid, sha


def _seed_external_gmail_file(h, *, filename="ext_statement.pdf",
                              body=b"%PDF-1.4 external encrypted"):
    """A gmail_api File fact via the raw-INSERT shape from
    test_drain_file_sources._seed_external_file — blob + item row; the
    failed.json entry lands via record_failed_sha when the drain itself
    quarantines it. Returns (file_uuid, sha)."""
    sha = hashlib.sha256(body).hexdigest()
    rel = f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"
    blob = ing.STORE_ROOT / rel
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(body)
    u = f"soil_{sha[:8]}"
    meta = {"provider": "google", "source": "gmail_api",
            "account": "ngjunsiang@gmail.com",
            "storage_root": str(ing.STORE_ROOT),
            "scopes": [h.triage_uuid()]}
    h.soil._conn.execute(
        """INSERT INTO item (uuid, _type, realized_at, canonical_at,
                             fidelity, superseded_by, data, metadata)
           VALUES (?, 'File', ?, ?, 'full', NULL, ?, ?)""",
        (u, NOW, "2026-12-02T09:04:59+00:00",
         json.dumps({"filename": filename, "mime_type": "application/pdf",
                     "size": len(body), "sha256": sha, "title": filename,
                     "content_path": rel}),
         json.dumps(meta)),
    )
    return u, sha


def _insert_request(h, uuid, derived_from):
    """A hand-shaped request Message row (uuid exactly as given — the
    pending-query test needs a PLAIN-form uuid, which create_email_item
    can never produce)."""
    h.soil._conn.execute(
        """INSERT INTO item (uuid, _type, realized_at, canonical_at,
                             fidelity, superseded_by, data, metadata)
           VALUES (?, 'Message', ?, ?, 'full', NULL, ?, ?)""",
        (uuid, NOW, NOW,
         json.dumps({"label": "Unlock request — seeded",
                     "content_type": "application/json",
                     "body": json.dumps({"action": "unlock"}),
                     "sender": um.ACTOR}),
         json.dumps({"protocol": um.PROTOCOL, "lane": um.LANE,
                     "from": um.ACTOR, "derived_from": derived_from})),
    )


# ---------------------------------------------------------------------------
# 1-2. The request mint: shape, canonical_at inheritance, idempotency
# ---------------------------------------------------------------------------

def test_mint_request_shape_and_canonical_at(h):
    src_uuid, sha, email_uuid = _seed_quarantined_gmail_file(
        h, email_body=_SCHEME_BODY
    )
    triage = h.triage_uuid()
    row = um.source_file_row(h.soil, src_uuid)
    assert row is not None

    req_uuid, created = um.mint_unlock_request(h.soil, row, triage)
    assert created is True

    messages = _messages_of_protocol(h, um.PROTOCOL)
    assert len(messages) == 1  # exactly one request Message
    m = messages[0]
    assert m["uuid"] == req_uuid
    assert m["canonical_at"] == "2026-11-15T08:00:00+00:00"  # the source's
    meta = json.loads(m["metadata"])
    assert meta == {
        "protocol": "unlock.request.v1",
        "lane": "triage",
        "from": "docling-ingest",
        "derived_from": src_uuid,  # as stored
        "scopes": [triage],
    }
    data = json.loads(m["data"])
    assert data["label"] == "Unlock request — statement_2026.pdf"
    assert data["sender"] == "docling-ingest"
    body = json.loads(data["body"])
    assert set(body.keys()) == {
        "action", "file_uuid", "sha256", "filename", "email_uuid",
        "scheme_snippet", "reason",
    }
    assert body["action"] == "unlock"
    assert body["file_uuid"] == src_uuid
    assert body["sha256"] == sha
    assert body["filename"] == "statement_2026.pdf"
    assert body["email_uuid"] == email_uuid
    assert "password is your NRIC" in body["scheme_snippet"]
    assert body["reason"] == "password_protected — quarantined by the docling drain"


def test_mint_request_idempotent_both_uuid_forms(h, tmp_path, monkeypatch):
    src_uuid, _sha, _email = _seed_quarantined_gmail_file(h)
    row = um.source_file_row(h.soil, src_uuid)
    req1, created1 = um.mint_unlock_request(h.soil, row, h.triage_uuid())
    assert created1 is True
    req2, created2 = um.mint_unlock_request(h.soil, row, h.triage_uuid())
    assert (req2, created2) == (req1, False)  # same request, no second mint
    assert len(_requests(h)) == 1

    # separate harness: a request pre-inserted with the PLAIN derived_from
    # form must still block the mint for the prefixed file row (the
    # two-path reality — a single-form match silently re-mints)
    (tmp_path / "second").mkdir()  # Harness mkdirs its own subdirs (exist_ok=False)
    h2 = Harness(tmp_path / "second", monkeypatch)
    h2.soil._conn.execute(_SYSTEM_RELATION_DDL)
    src2, _sha2, _email2 = _seed_quarantined_gmail_file(h2, body=b"%PDF-1.4 h2 stub")
    assert src2.startswith("soil_")
    plain2 = src2[5:]
    _insert_request(h2, f"soil_{plain2[:24]}pre", plain2)  # derived_from PLAIN
    row2 = um.source_file_row(h2.soil, src2)
    req3, created3 = um.mint_unlock_request(h2.soil, row2, h2.triage_uuid())
    assert created3 is False
    assert len(_requests(h2)) == 1  # the pre-inserted one — no second mint


# ---------------------------------------------------------------------------
# 3-4. Snippet extraction + SG-9 scopes discipline
# ---------------------------------------------------------------------------

def test_scheme_snippet_html_metadata_and_bounds(h):
    # gmail form: html_body rides in METADATA; description plain, mention-free
    _u, _s, html_email = _seed_quarantined_gmail_file(
        h, body=b"%PDF-1.4 html case",
        email_body="Please find the statement attached for your records.",
    )
    row = h.soil._conn.execute(
        "SELECT metadata FROM item WHERE uuid=?", (html_email,)
    ).fetchone()
    meta = json.loads(row["metadata"])
    meta["html_body"] = "<b>password</b> is your DOB (format DDMMYYYY)"
    h.soil._conn.execute(
        "UPDATE item SET metadata=? WHERE uuid=?",
        (json.dumps(meta), html_email),
    )
    snippet = um.scheme_snippet_for(h.soil, html_email)
    assert "<b>" not in snippet  # tags stripped
    assert "password is your DOB (format DDMMYYYY)" in snippet

    # bounds: a 1000-char body with the mention at position 600 → window
    # is capped at _SNIPPET_MAX_CHARS
    long_body = "x" * 600 + "password" + "y" * 392
    assert len(long_body) == 1000
    _u2, _s2, long_email = _seed_quarantined_gmail_file(
        h, body=b"%PDF-1.4 long case", email_body=long_body
    )
    long_snippet = um.scheme_snippet_for(h.soil, long_email)
    assert "password" in long_snippet
    assert len(long_snippet) <= um._SNIPPET_MAX_CHARS

    # falsy email uuid → "" ; an email with no mention → ""
    assert um.scheme_snippet_for(h.soil, "") == ""
    _u3, _s3, quiet_email = _seed_quarantined_gmail_file(
        h, body=b"%PDF-1.4 quiet case",
        email_body="Your statement is attached for your records.",
    )
    assert um.scheme_snippet_for(h.soil, quiet_email) == ""


def test_scopes_verbatim_missing_and_none_fallbacks(h):
    triage = h.triage_uuid()

    # explicit [] is a REAL decision — verbatim, never bounced to Triage
    src_empty, _sha_e, _em = _seed_quarantined_gmail_file(
        h, body=b"%PDF-1.4 public decision", scopes=[]
    )
    row_e = um.source_file_row(h.soil, src_empty)
    req_e, _created_e = um.mint_unlock_request(h.soil, row_e, triage)
    m_e = h.soil._conn.execute(
        "SELECT metadata FROM item WHERE uuid=?", (req_e,)
    ).fetchone()
    assert json.loads(m_e["metadata"])["scopes"] == []

    # NO scopes key at all → the Triage fallback
    src_none, _sha_n = _seed_file_no_scopes(h, filename="noscope.pdf")
    row_n = um.source_file_row(h.soil, src_none)
    req_n, _created_n = um.mint_unlock_request(h.soil, row_n, triage)
    m_n = h.soil._conn.execute(
        "SELECT metadata FROM item WHERE uuid=?", (req_n,)
    ).fetchone()
    assert json.loads(m_n["metadata"])["scopes"] == [triage]

    # no key AND no triage scope → the key is omitted entirely
    src_none2, _sha_n2 = _seed_file_no_scopes(h, filename="noscope2.pdf")
    row_n2 = um.source_file_row(h.soil, src_none2)
    req_n2, _created_n2 = um.mint_unlock_request(h.soil, row_n2, None)
    m_n2 = h.soil._conn.execute(
        "SELECT metadata FROM item WHERE uuid=?", (req_n2,)
    ).fetchone()
    assert json.loads(m_n2["metadata"]) == {
        "protocol": um.PROTOCOL, "lane": um.LANE,
        "from": um.ACTOR, "derived_from": src_none2,
    }


# ---------------------------------------------------------------------------
# 5-7. The drain seam: mint on FIRST quarantine, only for password_protected,
#      best-effort by contract
# ---------------------------------------------------------------------------

def test_drain_mints_on_first_quarantine_phase1_and_phase2(h, monkeypatch, capsys):
    body1 = b"%PDF-1.4 encrypted watch"
    h.add_pdf("enc.pdf", body=body1)
    sha1 = hashlib.sha256(body1).hexdigest()
    monkeypatch.setattr(ing, "inspect_pdf", lambda path: (None, "password_protected"))

    # Phase 1: the fresh watch-dir PDF is quarantined and its request minted
    assert ing.main() == 0
    out1 = capsys.readouterr().out
    reqs = _requests(h)
    assert len(reqs) == 1
    assert "UNLOCK-REQUEST" in out1
    ledger = ing.load_failed_shas()
    assert ledger[sha1]["reason"] == "password_protected"
    derived_phase1 = json.loads(reqs[0]["metadata"])["derived_from"]

    # Phase 2: an external gmail_api File drains into the same quarantine
    # and gets its own request (derived_from == that file's uuid)
    u2, sha2 = _seed_external_gmail_file(h, filename="ext_statement.pdf")
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")
    assert ing.main() == 0
    out2 = capsys.readouterr().out

    reqs = _requests(h)
    assert len(reqs) == 2
    derived_froms = {json.loads(r["metadata"])["derived_from"] for r in reqs}
    assert derived_froms == {derived_phase1, u2}
    assert out1.count("UNLOCK-REQUEST") == 1
    assert out2.count("UNLOCK-REQUEST") == 1
    ledger = ing.load_failed_shas()
    assert ledger[sha2]["reason"] == "password_protected"


def test_no_request_for_not_pdf_or_convert_failed(h, monkeypatch):
    u_a, sha_a = _seed_external_gmail_file(
        h, filename="broken.pdf", body=b"<html>404 not a pdf</html>"
    )
    u_b, sha_b = _seed_external_gmail_file(
        h, filename="corrupt.pdf", body=b"%PDF-1.4 broken xref"
    )
    monkeypatch.setenv("DOCLING_DRAIN_SOURCES", "gmail_api")

    def _fake_inspect(path):
        if sha_a in str(path):
            return None, "not_pdf"
        return 1, None

    def _failed_convert(path, timeout_s):
        return {"status": "failed", "error": "ConversionError: invalid PDF xref"}

    monkeypatch.setattr(ing, "inspect_pdf", _fake_inspect)
    monkeypatch.setattr(ing, "worker_convert", _failed_convert)

    assert ing.main() == 0
    # zero Messages of ANY type — the seam fires only for password_protected
    n = h.soil._conn.execute(
        "SELECT COUNT(*) c FROM item WHERE _type='Message'"
    ).fetchone()["c"]
    assert n == 0
    ledger = ing.load_failed_shas()
    assert ledger[sha_a]["reason"] == "not_pdf"
    assert ledger[sha_b]["reason"] == "convert_failed"


def test_seam_failure_does_not_fail_tick(h, monkeypatch, capsys):
    body = b"%PDF-1.4 seam bomb"
    h.add_pdf("enc.pdf", body=body)
    sha = hashlib.sha256(body).hexdigest()

    def _bomb(soil, file_row, triage_uuid):
        raise RuntimeError("mint exploded")

    monkeypatch.setattr(um, "mint_unlock_request", _bomb)
    monkeypatch.setattr(ing, "inspect_pdf", lambda path: (None, "password_protected"))

    assert ing.main() == 0  # the WARN path never fails the tick
    out = capsys.readouterr().out
    assert "WARN: unlock request mint failed" in out
    ledger = ing.load_failed_shas()
    assert ledger[sha]["reason"] == "password_protected"
    n = h.soil._conn.execute(
        "SELECT COUNT(*) c FROM item WHERE _type='Message'"
    ).fetchone()["c"]
    assert n == 0


# ---------------------------------------------------------------------------
# 8-10. The answer side: outcome fact + result_of relation = completion state
# ---------------------------------------------------------------------------

def test_mark_answered_mints_outcome_relation_and_pending_excludes(h):
    src_uuid, _sha, _email = _seed_quarantined_gmail_file(h)
    req, _created = um.mint_unlock_request(
        h.soil, um.source_file_row(h.soil, src_uuid), h.triage_uuid()
    )
    assert [r["uuid"] for r in um.pending_unlock_requests(h.soil)] == [req]

    answer = um.mark_answered(
        h.soil, req, "unlocked", "via DOB", derived_file_uuid="soil_derived1"
    )
    prefixed_req = ing.uid_prefixed(req)

    out_rows = _messages_of_protocol(h, um.OUTCOME_PROTOCOL)
    assert len(out_rows) == 1
    ometa = json.loads(out_rows[0]["metadata"])
    assert ometa["protocol"] == "unlock.outcome.v1"
    assert ometa["derived_from"] == prefixed_req
    obody = json.loads(json.loads(out_rows[0]["data"])["body"])
    assert obody == {
        "action": "unlock_outcome",
        "request_uuid": prefixed_req,
        "outcome": "unlocked",
        "detail": "via DOB",
        "derived_file_uuid": "soil_derived1",
    }

    rels = h.soil._conn.execute(
        "SELECT * FROM system_relation WHERE kind='result_of'"
    ).fetchall()
    assert len(rels) == 1
    assert rels[0]["target"] == prefixed_req
    assert rels[0]["source"] == answer

    # the graph is the completion state: answered → no longer pending
    assert um.pending_unlock_requests(h.soil) == []

    # idempotent: a second mark returns the SAME answer, mints nothing new
    answer2 = um.mark_answered(
        h.soil, req, "unlocked", "via DOB", derived_file_uuid="soil_derived1"
    )
    assert answer2 == answer
    assert len(_messages_of_protocol(h, um.OUTCOME_PROTOCOL)) == 1
    assert len(h.soil._conn.execute(
        "SELECT 1 FROM system_relation WHERE kind='result_of'"
    ).fetchall()) == 1


def test_pending_query_both_target_forms(h):
    _insert_request(h, "plainform-aaa", "whatever-source")       # PLAIN uuid
    _insert_request(h, "soil_plainform-bbb", "whatever-source")  # prefixed
    pending = [r["uuid"] for r in um.pending_unlock_requests(h.soil)]
    assert sorted(pending) == ["plainform-aaa", "soil_plainform-bbb"]

    # answering the plain-uuid request clears it (the relation lands on the
    # prefixed form; the pending query must honor both target forms in-SQL)
    um.mark_answered(h.soil, "plainform-aaa", "impossible", "corrupt beyond repair")
    pending = [r["uuid"] for r in um.pending_unlock_requests(h.soil)]
    assert pending == ["soil_plainform-bbb"]


def test_outcome_validation(h):
    with pytest.raises(ValueError):
        um.mark_answered(h.soil, "soil_nonexistent", "maybe", "")


# ---------------------------------------------------------------------------
# 11-13. The tool modes: --mint-requests backfill, --mark answers, exclusivity
# ---------------------------------------------------------------------------

def test_tool_mint_requests_flag(h, capsys):
    _seed_quarantined_gmail_file(h, body=b"%PDF-1.4 quarantined A")
    _seed_quarantined_gmail_file(
        h, body=b"%PDF-1.4 quarantined B", filename="second_2026.pdf"
    )

    assert uq.main(["--mint-requests"]) == 0
    out = capsys.readouterr().out
    assert out.count("REQUEST-MINTED") == 2
    assert "mint-requests: 2 minted, 0 already existed, 0 unlocked-skip, 0 failed" in out
    assert len(_requests(h)) == 2

    # rerun: idempotent — every request already exists
    assert uq.main(["--mint-requests"]) == 0
    out = capsys.readouterr().out
    assert out.count("REQUEST-EXISTS") == 2
    assert "mint-requests: 0 minted, 2 already existed, 0 unlocked-skip, 0 failed" in out
    assert len(_requests(h)) == 2

    # a third file that is ALREADY unlocked (a live derived File fact exists)
    # is skipped — an unlocked file needs no request
    src_c, _sha_c, _em = _seed_quarantined_gmail_file(
        h, body=b"%PDF-1.4 quarantined C", filename="third_2026.pdf"
    )
    plain_c = src_c[5:] if src_c.startswith("soil_") else src_c
    pre = ing.create_email_item(
        _type="File", realized_at=NOW, canonical_at=NOW, fidelity="full",
        data={"filename": "third_2026.pdf", "mime_type": "application/pdf",
              "size": 5, "sha256": "ff" * 32, "title": "third_2026.pdf",
              "content_path": f"ff/ff/{'ff' * 32}.pdf"},
        metadata={"provider": "docling-unlock", "source": "gmail_api",
                  "derived_from": plain_c,  # the OTHER uuid form
                  "scopes": [h.triage_uuid()]},
    )
    h.soil.create_fact(pre)

    assert uq.main(["--mint-requests"]) == 0
    out = capsys.readouterr().out
    assert "mint-requests: 0 minted, 2 already existed, 1 unlocked-skip, 0 failed" in out
    assert len(_requests(h)) == 2
    derived_froms = {json.loads(r["metadata"])["derived_from"] for r in _requests(h)}
    assert src_c not in derived_froms  # no request for the unlocked file


def test_tool_mark_flag(h, capsys):
    _seed_quarantined_gmail_file(h)
    assert uq.main(["--mint-requests"]) == 0
    capsys.readouterr()
    req = _requests(h)[0]["uuid"]
    prefixed_req = ing.uid_prefixed(req)

    assert uq.main(["--mark", req, "--outcome", "needs-input",
                    "--detail", "GE scheme mismatch"]) == 0
    out = capsys.readouterr().out
    assert "MARKED" in out
    outcomes = _messages_of_protocol(h, um.OUTCOME_PROTOCOL)
    assert len(outcomes) == 1
    assert json.loads(outcomes[0]["metadata"])["derived_from"] == prefixed_req
    rels = h.soil._conn.execute(
        "SELECT * FROM system_relation WHERE kind='result_of' AND target=?",
        (prefixed_req,),
    ).fetchall()
    assert len(rels) == 1

    # --mark without --outcome is a hard usage error, before any mutation
    assert uq.main(["--mark", req]) == 1
    assert "FATAL" in capsys.readouterr().out


def test_tool_modes_mutually_exclusive(h, capsys):
    assert uq.main(["--mint-requests", "--mark", "soil_x",
                    "--outcome", "unlocked"]) == 1
    out = capsys.readouterr().out
    assert "FATAL" in out
    assert "mutually exclusive" in out
