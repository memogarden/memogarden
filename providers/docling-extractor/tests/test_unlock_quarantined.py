"""Unlock-on-drain: derived File facts for quarantined password-protected PDFs.

Pins unlock_quarantined.py end-to-end with a REAL pikepdf round-trip (the
encrypted fixture is built in-test; pikepdf is never mocked): one run
mints exactly one derived File fact (+ contained_by the parent email)
with the pinned metadata shape, re-runs are no-ops, wrong passwords mint
nothing, email-derived candidates never invent personal data, and
--list/--dry-run mutate nothing. Same harness family as
test_ingest_dedupe (in-memory sqlite, fake Soil/Core seams, real store
dirs) plus the system_relation table bound to the REAL Soil.create_relation.

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_unlock_quarantined.py -q
"""

import hashlib
import io
import json
import types

import pikepdf
import pytest

import ingest_documents as ing
import unlock_quarantined as uq
from system.soil.database import Soil
from test_ingest_dedupe import NOW, Harness

# >120 chars of mention-free prose — keeps the sample's 20261231 date run
# outside any password/dob/pin mention window (the email-derived digit rule).
_LONG_FILLER = (
    "Please find the document attached for your records; contact our hotline "
    "if you have any queries about your account balance or recent transactions "
    "and branch opening hours. "
)
_SAMPLE_BODY = (
    "Dear customer, your statement for the period ending 20261231 is ready. "
    f"{_LONG_FILLER}The password is AbC123. "
    "Your NRIC S1234567D appears on the statement."
)

# Mirrors schemas/memogarden/sql/soil.sql — the fake soil only knows `item`.
_SYSTEM_RELATION_DDL = """CREATE TABLE system_relation (
    uuid TEXT PRIMARY KEY, kind TEXT NOT NULL, source TEXT NOT NULL,
    source_type TEXT NOT NULL, target TEXT NOT NULL, target_type TEXT NOT NULL,
    created_at INTEGER NOT NULL, evidence JSON, metadata JSON,
    UNIQUE(kind, source, target))"""


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.delenv("DOCLING_FAILED_FILE", raising=False)
    harness = Harness(tmp_path, monkeypatch)
    harness.soil._conn.execute(_SYSTEM_RELATION_DDL)
    # bind the real relation mint — the production SQL path runs against
    # the in-memory table
    harness.soil.create_relation = types.MethodType(Soil.create_relation, harness.soil)
    return harness


def _encrypted_pdf_bytes(password: str) -> bytes:
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(72, 72))
    buf = io.BytesIO()
    pdf.save(buf, encryption=pikepdf.Encryption(user=password))
    return buf.getvalue()


def _seed_quarantined_gmail_file(
    h,
    *,
    password=None,
    body=None,
    filename="statement_2026.pdf",
    scopes=None,  # None → Triage; pass [] for the explicit-empty case
    account="ngjunsiang@gmail.com",
    canonical_at="2026-11-15T08:00:00+00:00",
    email_body=None,
    email_subject="Your statement",
    with_email=True,
) -> tuple[str, str, str | None]:
    """A gmail_api File fact quarantined as password_protected, with its
    parent Email fact and store blob — the _seed_external_file shape plus
    the failed.json entry. Returns (file_uuid, sha, email_uuid)."""
    if body is None:
        body = _encrypted_pdf_bytes(password) if password else b"%PDF-1.4 stub"
    sha = hashlib.sha256(body).hexdigest()
    blob = ing.STORE_ROOT / f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(body)

    email_uuid = None
    if with_email:
        email = ing.create_email_item(
            _type="Email", realized_at=NOW, canonical_at=NOW, fidelity="full",
            data={
                "rfc_message_id": f"<{sha[:12]}@mail.test>",
                "from_address": "statements@bank.example",
                "title": email_subject,
                "description": email_body or "Your statement is attached.",
                "content_type": "text/plain",
                "sent_at": NOW,
            },
            metadata={"provider": "google", "source": "gmail_api", "account": account},
        )
        h.soil.create_fact(email)
        email_uuid = email.uuid

    meta = {
        "provider": "google",
        "source": "gmail_api",
        "account": account,
        "storage_root": str(ing.STORE_ROOT),
        "scopes": scopes if scopes is not None else [h.triage_uuid()],
    }
    if email_uuid:
        meta["email_uuid"] = email_uuid
    file_fact = ing.create_email_item(
        _type="File", realized_at=NOW, canonical_at=canonical_at, fidelity="full",
        data={
            "filename": filename, "mime_type": "application/pdf",
            "size": len(body), "sha256": sha, "title": filename,
            "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf",
        },
        metadata=meta,
    )
    h.soil.create_fact(file_fact)

    ledger = ing.load_failed_shas()  # record_failed_sha rewrites the whole file
    ing.record_failed_sha(
        ledger, sha=sha, reason="password_protected", detail="password_protected",
        filename=filename, file_uuid=file_fact.uuid, source="gmail_api",
        account=account,
    )
    return file_fact.uuid, sha, email_uuid


def _live_files(h):
    return h.soil._conn.execute(
        "SELECT uuid FROM item WHERE _type='File' AND superseded_by IS NULL"
    ).fetchall()


def _derived_rows(h):
    return h.soil._conn.execute(
        "SELECT * FROM item WHERE _type='File'"
        " AND json_extract(metadata, '$.derived_from') IS NOT NULL"
    ).fetchall()


def _contained_by(h):
    return h.soil._conn.execute(
        "SELECT * FROM system_relation WHERE kind='contained_by'"
    ).fetchall()


# ---------------------------------------------------------------------------
# The real round-trip: unlock → derived fact + relation, source untouched
# ---------------------------------------------------------------------------

def test_real_roundtrip_mints_derived_file_relation_and_keeps_quarantine(h, capsys):
    src_uuid, enc_sha, email_uuid = _seed_quarantined_gmail_file(h, password="pw")

    assert uq.main(["--password", "pw"]) == 0
    out = capsys.readouterr().out
    assert "UNLOCKED statement_2026.pdf" in out
    assert "(password_origin=operator)" in out

    # exactly one derived File fact beside the untouched source
    assert len(_live_files(h)) == 2
    derived = _derived_rows(h)
    assert len(derived) == 1
    row = derived[0]
    data = json.loads(row["data"])
    meta = json.loads(row["metadata"])

    unlocked_sha = hashlib.sha256(
        (ing.STORE_ROOT / data["content_path"]).read_bytes()
    ).hexdigest()
    assert data["sha256"] == unlocked_sha
    assert data["content_path"] == (
        f"{unlocked_sha[0:2]}/{unlocked_sha[2:4]}/{unlocked_sha}.pdf"
    )
    stored_bytes = (ing.STORE_ROOT / data["content_path"]).read_bytes()
    assert data["size"] == len(stored_bytes)
    assert data["filename"] == "statement_2026.pdf"
    assert data["title"] == "statement_2026.pdf"
    assert data["mime_type"] == "application/pdf"
    with pikepdf.open(io.BytesIO(stored_bytes)) as check:  # no password needed
        assert len(check.pages) == 1

    assert meta == {
        "provider": "docling-unlock",
        "source": "gmail_api",
        "account": "ngjunsiang@gmail.com",
        "email_uuid": email_uuid,
        "scopes": [h.triage_uuid()],
        "storage_root": str(ing.STORE_ROOT),
        "derived_from": src_uuid,
        "derivation": {
            "engine": "pikepdf",
            "engine_version": pikepdf.__version__,
            "password_origin": "operator",
        },
    }
    assert row["canonical_at"] == "2026-11-15T08:00:00+00:00"  # the source's

    rels = _contained_by(h)
    assert len(rels) == 1
    assert rels[0]["source"] == row["uuid"]
    assert rels[0]["target"] == email_uuid
    assert rels[0]["source_type"] == "item"
    assert rels[0]["target_type"] == "item"

    # the source fact + its encrypted store blob are untouched; the ledger
    # keeps the entry forever (the encrypted registry is never erased)
    src_row = h.soil._conn.execute(
        "SELECT * FROM item WHERE uuid=?", (src_uuid,)
    ).fetchone()
    assert src_row["superseded_by"] is None
    assert json.loads(src_row["data"])["sha256"] == enc_sha
    ledger = ing.load_failed_shas()
    assert ledger[enc_sha]["reason"] == "password_protected"


def test_idempotent_rerun_mints_nothing_new(h, capsys):
    _seed_quarantined_gmail_file(h, password="pw")
    assert uq.main(["--password", "pw"]) == 0
    assert uq.main(["--password", "pw"]) == 0
    out = capsys.readouterr().out
    assert "ALREADY-DONE statement_2026.pdf" in out
    assert "0 unlocked" in out  # second run's summary
    assert len(_derived_rows(h)) == 1
    assert len(_live_files(h)) == 2
    assert len(_contained_by(h)) == 1


def test_wrong_password_only_mints_nothing(h, capsys):
    _seed_quarantined_gmail_file(h, password="pw")
    assert uq.main(["--password", "nope"]) == 0  # unlock failure ≠ process failure
    out = capsys.readouterr().out
    assert "WRONG-PASSWORD statement_2026.pdf" in out
    assert "1 wrong-password" in out
    assert _derived_rows(h) == []
    assert len(_live_files(h)) == 1
    assert _contained_by(h) == []


# ---------------------------------------------------------------------------
# Email-derived candidates: real unlock + extractor pins
# ---------------------------------------------------------------------------

def test_email_derived_unlock_uses_explicit_phrase_first(h, capsys):
    _seed_quarantined_gmail_file(h, password="AbC123", email_body=_SAMPLE_BODY)

    assert uq.main(["--try-email-derived"]) == 0
    out = capsys.readouterr().out
    assert "(password_origin=email-derived)" in out
    derived = _derived_rows(h)
    assert len(derived) == 1
    derivation = json.loads(derived[0]["metadata"])["derivation"]
    assert derivation["password_origin"] == "email-derived"


def test_extract_email_candidates_pins_order_cap_and_no_invented_dob():
    # explicit phrase first, NRIC second, the mention-far 20261231 excluded
    assert uq.extract_email_candidates(_SAMPLE_BODY, cap=20) == [
        "AbC123", "S1234567D",
    ]

    # cap respected — the highest-priority candidates survive the cut
    many = " ".join(f"the password is token{i:02d} here." for i in range(30))
    assert uq.extract_email_candidates(many, cap=7) == [
        f"token{i:02d}" for i in range(7)
    ]

    # scheme-without-literal: NEVER invent personal data — no candidate
    assert uq.extract_email_candidates(
        "Your password is your date of birth (DDMMYYYY).", cap=20
    ) == []
    assert uq.extract_email_candidates(
        "Your password is your NRIC.", cap=20
    ) == []

    # the FORMAT slot emits only when it is a literal-like digit run
    assert uq.extract_email_candidates(
        "password is your ID (123456), case sensitive", cap=20
    ) == ["123456"]

    # quoted beats prose; the password-is-colon shape is covered too
    assert uq.extract_email_candidates(
        "the password is 'My Secret' today", cap=20
    ) == ["My Secret"]
    assert uq.extract_email_candidates("Password: P@ss1", cap=20) == ["P@ss1"]


def test_candidate_passwords_operator_first_deduped_and_hard_capped():
    email_cands = [f"e{i:02d}" for i in range(30)]
    out = uq.build_candidate_passwords(["op1", "e00", "op2"], email_cands)
    assert [pw for pw, _origin in out][:5] == ["op1", "e00", "op2", "e01", "e02"]
    assert [origin for _pw, origin in out[:3]] == ["operator"] * 3
    assert len(out) == 25  # hard global bound: 3 operator + first 22 email
    assert out[24][1] == "email-derived"


def test_attempt_cap_never_bruteforces_beyond_25(h, monkeypatch):
    _seed_quarantined_gmail_file(h, password="pw")
    tried: list[str] = []
    monkeypatch.setattr(uq, "unlock_one", lambda path, pw: tried.append(pw) or None)
    argv: list[str] = []
    for i in range(30):
        argv += ["--password", f"p{i:02d}"]

    assert uq.main(argv) == 0
    assert tried == [f"p{i:02d}" for i in range(25)]  # each candidate once, capped


# ---------------------------------------------------------------------------
# Metadata fidelity + no-op modes
# ---------------------------------------------------------------------------

def test_explicit_empty_scopes_preserved_verbatim(h):
    _seed_quarantined_gmail_file(h, password="pw", scopes=[])
    assert uq.main(["--password", "pw"]) == 0
    meta = json.loads(_derived_rows(h)[0]["metadata"])
    assert meta["scopes"] == []  # a real decision — not Triage, not None


def test_list_and_dry_run_mutate_nothing(h, capsys):
    _seed_quarantined_gmail_file(h, password="pw")
    assert uq.main(["--password", "pw"]) == 0  # unlock the first file
    capsys.readouterr()
    _seed_quarantined_gmail_file(
        h, password="pw2", filename="other_2026.pdf", email_subject="Other"
    )
    before = (h.counts(), len(_contained_by(h)))

    assert uq.main(["--list"]) == 0
    list_out = capsys.readouterr().out
    assert "[DONE] " in list_out and "statement_2026.pdf" in list_out
    assert "[PENDING] " in list_out and "other_2026.pdf" in list_out

    assert uq.main(["--dry-run", "--password", "pw2"]) == 0
    dry_out = capsys.readouterr().out
    assert "would try 1 candidate(s) (operator=1, email-derived=0)" in dry_out
    assert "nothing mutated" in dry_out

    assert (h.counts(), len(_contained_by(h))) == before


def test_already_unlocked_skip_matches_both_uuid_forms(h, capsys):
    src_uuid, _sha, _email = _seed_quarantined_gmail_file(h, password="pw")
    plain = src_uuid[5:] if src_uuid.startswith("soil_") else src_uuid
    pre = ing.create_email_item(
        _type="File", realized_at=NOW, canonical_at=NOW, fidelity="full",
        data={"filename": "statement_2026.pdf", "mime_type": "application/pdf",
              "size": 5, "sha256": "ff" * 32, "title": "statement_2026.pdf",
              "content_path": f"ff/ff/{'ff' * 32}.pdf"},
        metadata={"provider": "docling-unlock", "source": "gmail_api",
                  "derived_from": plain,  # the OTHER uuid form
                  "scopes": [h.triage_uuid()]},
    )
    h.soil.create_fact(pre)

    assert uq.main(["--password", "pw"]) == 0
    assert "ALREADY-DONE statement_2026.pdf" in capsys.readouterr().out
    assert len(_derived_rows(h)) == 1  # the pre-minted one — no second mint
    assert len(_live_files(h)) == 2


def test_missing_parent_email_mints_fact_but_skips_relation(h):
    _seed_quarantined_gmail_file(h, password="pw", with_email=False)
    assert uq.main(["--password", "pw"]) == 0
    derived = _derived_rows(h)
    assert len(derived) == 1
    assert "email_uuid" not in json.loads(derived[0]["metadata"])  # missing stays missing
    assert _contained_by(h) == []


def test_unreadable_ledger_is_a_hard_error(h, capsys):
    ing.failed_file_path().write_text("not json at all", encoding="utf-8")
    assert uq.main() == 1
    assert "FATAL" in capsys.readouterr().out
