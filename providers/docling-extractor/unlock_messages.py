"""unlock.request.v1 — the password-quarantine message lane.

The docling drain quarantines password-protected PDFs into failed.json
(reason "password_protected") and never retries them; until an operator
or agent decrypts them, those statements stay dark. This module is the
lane that ASKS for the unlock and RECORDS its answer — both directions as
plain Message facts, content-agnostic (no pikepdf, no unlock_quarantined
import; the lane outlives any particular decryption engine).

  request — minted at FIRST quarantine (the drain's seam,
  ingest_documents.mint_unlock_request_guarded, imports this module
  lazily so ingest_documents never imports it at module top — no
  circular import; the backfill path is unlock_quarantined
  --mint-requests): one unlock.request.v1 Message per quarantined File
  fact, carrying the file/sha/filename pointers, the parent email uuid,
  and the best password-scheme snippet found in that email's body (HTML
  stripped — "the password is your NRIC (format DDMMYYYY)" prose
  survives). The answering agent gets context, NEVER a stored password.

  outcome — the answer, minted by the daily agent tick
  (unlock_quarantined --mark REQ_UUID --outcome ...): an
  unlock.outcome.v1 Message plus a `result_of` system_relation onto the
  request (dispatch_remediation.answer_request shape).

Completion state is the relation graph (dispatch_remediation.is_answered
semantics): a live request with no incoming `result_of` edge is still
pending; there is NO mutable status field on facts — pending_unlock_requests
is that rule in ONE SQL query, both target uuid forms handled in-SQL.

Idempotency: a live request Message whose metadata.derived_from matches
the source File uuid (either uuid form) blocks a second mint — quarantine
re-runs, the drain seam, and the backfill tool converge on exactly one
request per file. mark_answered mirrors it: a request that already has an
incoming result_of returns the EXISTING answer uuid and mints nothing (a
crashed tick between fact and relation would otherwise double-mint).

SG-9 by hand (the provider lane never imports api code): the request and
its outcome are never more visible than their source File — the File's
scopes metadata is copied VERBATIM (an explicit [] is a real decision);
a MISSING scopes key falls back to [triage_uuid]; with neither, the key
is omitted entirely.

Writes are bare INSERTs: callers commit (the drain seam commits
immediately so the WAL writer lock never spans the rest of the tick —
dispatch_remediation rule; the tool modes commit before their summary).

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_unlock_messages.py -q
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import ingest_documents as ing  # uid forms, log, create_email_item, get_soil
from system.soil import current_day, generate_soil_uuid
from system.soil.database import create_email_item
from system.soil.relation import SystemRelation

PROTOCOL = "unlock.request.v1"
OUTCOME_PROTOCOL = "unlock.outcome.v1"
LANE = "triage"
ACTOR = "docling-ingest"
OUTCOMES = ("unlocked", "needs-input", "impossible")
# snippet window: 200 chars back from the mention, hard-capped at 300 total
_SNIPPET_BACK_CHARS = 200
_SNIPPET_MAX_CHARS = 300
_SCHEME_KEYWORDS = re.compile(r"\b(format|enter|is)\b", re.IGNORECASE)

# Both-uuid-form discipline lives on ingest_documents (uid_plain /
# uid_prefixed); the lane re-exports them so callers (the drain seam's
# log, the tool's --mark log) can spell them um.uid_* without a second
# import. Same functions, one source of truth.
uid_plain = ing.uid_plain
uid_prefixed = ing.uid_prefixed


def source_file_row(soil, file_uuid):
    """The quarantined source's File fact row — uuid matched in both forms,
    the live row preferred over superseded history. Own copy of
    unlock_quarantined._source_file_row (two one-liner SELECTs): keeps the
    message lane decoupled from pikepdf. Returns the row or None."""
    rows = soil._get_connection().execute(
        """SELECT uuid, canonical_at, data, metadata, superseded_by FROM item
           WHERE _type = 'File' AND uuid IN (?, ?)
           ORDER BY (superseded_by IS NULL) DESC, realized_at DESC""",
        (ing.uid_plain(file_uuid), ing.uid_prefixed(file_uuid)),
    ).fetchall()
    return rows[0] if rows else None


def _body_text(data: dict, metadata: dict) -> str:
    """The email's merged searchable body text: description plus html_body
    (which rides in data on some importers and in METADATA on the gmail/
    mbox importers), HTML stripped + whitespace collapsed. Same stripping
    as unlock_quarantined._email_body_chunks — an HTML-stated scheme is
    never missed."""
    chunks: list[str] = []
    for body in (data.get("description") or "",
                 data.get("html_body") or metadata.get("html_body") or ""):
        if not body:
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()
        if text:
            chunks.append(text)
    return " ".join(chunks)


def scheme_snippet_for(soil, email_uuid: str) -> str:
    """The password-statement context snippet for the answering agent:
    the window(s) around each case-insensitive `password` mention in the
    parent email's body — the FIRST window that reads like a scheme
    statement (format/enter/is) wins, else the first window. Empty when
    there is no email, no readable body, or no mention at all (a bare
    attachment mail says nothing worth carrying)."""
    if not email_uuid:
        return ""
    row = soil._get_connection().execute(
        """SELECT data, metadata FROM item
           WHERE _type = 'Email' AND uuid IN (?, ?)""",
        (ing.uid_plain(email_uuid), ing.uid_prefixed(email_uuid)),
    ).fetchone()
    if row is None:
        return ""
    text = _body_text(
        json.loads(row["data"] or "{}"), json.loads(row["metadata"] or "{}")
    )
    mentions = [m.start() for m in re.finditer(r"password", text, re.IGNORECASE)]
    if not mentions:
        return ""
    windows = [
        text[max(0, i - _SNIPPET_BACK_CHARS): i + _SNIPPET_BACK_CHARS]
        [: _SNIPPET_MAX_CHARS]
        for i in mentions
    ]
    for window in windows:
        if _SCHEME_KEYWORDS.search(window):
            return window
    return windows[0]


def mint_unlock_request(soil, file_row, triage_uuid) -> tuple[str, bool]:
    """Mint the unlock.request.v1 Message for a quarantined source File
    fact row (keys uuid / canonical_at / data / metadata, AS stored — the
    pointer keeps the row's prefix form). Returns (request_uuid, created);
    created=False when a live request already exists for the file (either
    uuid form) — no second mint. canonical_at is the SOURCE fact's: the
    document's real user time is when the original was sent, not when the
    quarantine noticed it. Does NOT commit — callers commit (matches
    triage_eval._mint_request)."""
    existing = soil._get_connection().execute(
        """SELECT uuid FROM item
           WHERE _type = 'Message' AND superseded_by IS NULL
             AND json_extract(metadata, '$.protocol') = ?
             AND json_extract(metadata, '$.derived_from') IN (?, ?)""",
        (PROTOCOL, ing.uid_plain(file_row["uuid"]),
         ing.uid_prefixed(file_row["uuid"])),
    ).fetchone()
    if existing is not None:
        return existing["uuid"], False

    src_data = json.loads(file_row["data"] or "{}")
    src_meta = json.loads(file_row["metadata"] or "{}")
    email_uuid = src_meta.get("email_uuid") or ""
    snippet = scheme_snippet_for(soil, email_uuid)
    body = {
        "action": "unlock",
        "file_uuid": file_row["uuid"],  # as stored
        "sha256": src_data.get("sha256"),
        "filename": src_data.get("filename"),
        "email_uuid": email_uuid,  # "" when absent
        "scheme_snippet": snippet,  # "" when none
        "reason": "password_protected — quarantined by the docling drain",
    }
    metadata = {
        "protocol": PROTOCOL,
        "lane": LANE,
        "from": ACTOR,
        "derived_from": file_row["uuid"],
    }
    # SG-9 by hand: verbatim copy when the source decided (even []), the
    # Triage fallback for a File with NO scopes key at all, and NO key
    # when there is no decision and no triage scope to fall back to.
    if "scopes" in src_meta:
        metadata["scopes"] = src_meta["scopes"]
    elif triage_uuid:
        metadata["scopes"] = [triage_uuid]
    fact = create_email_item(
        _type="Message",
        realized_at=datetime.now(timezone.utc).isoformat(),
        canonical_at=file_row["canonical_at"],
        fidelity="full",
        data={
            "label": f"Unlock request — {src_data.get('filename') or file_row['uuid']}",
            "content_type": "application/json",
            "body": json.dumps(body, ensure_ascii=False),
            "sender": ACTOR,
        },
        metadata=metadata,
    )
    soil.create_fact(fact)
    return fact.uuid, True


def pending_unlock_requests(soil) -> list:
    """Requests still awaiting an answer, oldest first. Completion state is
    the relation graph: a request is pending iff no `result_of` edge
    points at it — in EITHER target uuid form, handled in-SQL (the
    CASE/substr flip), so a plain-uuid request answered against its
    prefixed form (or vice versa) is never re-reported. One query, no
    per-row round trips."""
    return soil._get_connection().execute(
        """SELECT m.uuid, m.canonical_at, m.data, m.metadata, m.realized_at
           FROM item m
           WHERE m._type = 'Message' AND m.superseded_by IS NULL
             AND json_extract(m.metadata, '$.protocol') = :protocol
             AND json_extract(m.metadata, '$.lane') = :lane
             AND NOT EXISTS (
                 SELECT 1 FROM system_relation r
                 WHERE r.kind = 'result_of'
                   AND r.target IN (m.uuid,
                       CASE WHEN m.uuid LIKE 'soil_%' THEN substr(m.uuid, 6)
                            ELSE 'soil_' || m.uuid END)
             )
           ORDER BY m.realized_at""",
        {"protocol": PROTOCOL, "lane": LANE},
    ).fetchall()


def mark_answered(soil, req_uuid, outcome, detail,
                  derived_file_uuid=None) -> str:
    """Answer a request: mint the unlock.outcome.v1 Message plus the
    `result_of` relation onto the request (uid_prefixed form — the
    dispatch_remediation.answer_request shape; created_at IS days-since-
    2020 per current_day()). Idempotent: a request that already has an
    incoming result_of (either uuid form) returns the EXISTING answer
    uuid and mints nothing — a crashed tick between fact and relation
    replays safe. outcome must be one of OUTCOMES; unknown request →
    RuntimeError. The outcome inherits the REQUEST's scopes verbatim when
    it carries a scopes key (SG-9: the answer is never more visible than
    what it answers). canonical_at is the request's. Does NOT commit;
    returns the answer uuid."""
    if outcome not in OUTCOMES:
        raise ValueError(
            f"outcome must be one of {OUTCOMES}, got {outcome!r}"
        )
    conn = soil._get_connection()
    row = conn.execute(
        """SELECT uuid, canonical_at, metadata FROM item
           WHERE _type = 'Message' AND uuid IN (?, ?)""",
        (ing.uid_plain(req_uuid), ing.uid_prefixed(req_uuid)),
    ).fetchone()
    if row is None:
        raise RuntimeError(
            f"unlock request {req_uuid[:19]}… not found"
        )
    existing = conn.execute(
        """SELECT source FROM system_relation
           WHERE kind = 'result_of' AND target IN (?, ?)""",
        (ing.uid_plain(row["uuid"]), ing.uid_prefixed(row["uuid"])),
    ).fetchone()
    if existing is not None:
        return existing["source"]  # already answered — mint nothing

    req_meta = json.loads(row["metadata"] or "{}")
    body = {
        "action": "unlock_outcome",
        "request_uuid": uid_prefixed(req_uuid),
        "outcome": outcome,
        "detail": detail,
        "derived_file_uuid": derived_file_uuid,
    }
    metadata = {
        "protocol": OUTCOME_PROTOCOL,
        "lane": LANE,
        "from": ACTOR,
        "derived_from": uid_prefixed(req_uuid),
    }
    if "scopes" in req_meta:
        metadata["scopes"] = req_meta["scopes"]
    answer = create_email_item(
        _type="Message",
        realized_at=datetime.now(timezone.utc).isoformat(),
        canonical_at=row["canonical_at"],
        fidelity="full",
        data={
            "label": f"Unlock outcome — {outcome}",
            "content_type": "application/json",
            "body": json.dumps(body, ensure_ascii=False),
            "sender": ACTOR,
        },
        metadata=metadata,
    )
    soil.create_fact(answer)
    soil.create_relation(SystemRelation(
        uuid=generate_soil_uuid(),
        kind="result_of",
        source=answer.uuid,
        source_type="item",
        target=uid_prefixed(req_uuid),
        target_type="item",
        created_at=current_day(),
    ))
    return answer.uuid
