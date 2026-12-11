"""remediation.request.v1 minting from the docling drain (issue #29).

The api's flag route (memogarden-api api/v1/artifacts.py
_mint_remediation_request) is the canonical MINT for the remediation
lane; this module is the provider-side copy of that fact shape (SG-9:
the provider lane never imports api code — shapes are copied by hand),
used by two callers:

  - the drain seam (ingest_documents.make_artifact →
    mint_ocr_request_guarded): a PDF conversion whose extracted content
    carries ZERO alphanumeric characters is an image-only scan — the
    conversion process failed to produce a text layer, not a dedupe
    edge case (operator ruling 2026-12-10, issue #29). The seam files a
    remediation request right there so the EXISTING
    memogarden-remediation-dispatch lane re-extracts it through GLM-OCR,
    after which content-identity dedupe works on real text. No dedupe
    special-casing anywhere.

  - the backfill (backfill_vacuous_ocr.py): the existing vacuous-group
    members (the corpus dedupe_artifacts.py excludes as
    vacuous_content_no_alnum) get the same request, once each.

Idempotency: ONE live request per artifact — a live
remediation.request.v1 Message already reached by this artifact's
`triggers` edge blocks a second mint (both uuid forms of the edge
source handled in-SQL). Re-flagging after an answered/parked outcome is
the operator's move (the flag route mints a fresh request); this lane
never re-files automatically.

Vacuous predicate: the EXACT classes dedupe_artifacts.py
(api scripts/dedupe_artifacts.py, R1/vacuous_content_no_alnum) uses —
HTML comments stripped, then zero [0-9A-Za-z] characters — copied by
hand so the drain and the dedupe exclusion can never drift apart.

Writes are bare INSERTs: callers commit (the drain seam commits
immediately so the WAL writer lock never spans the rest of the tick —
dispatch_remediation rule; the backfill commits per request).

Run with the api venv:
PYTHONPATH=providers/docling-extractor <api-venv>/bin/python -m pytest \
    providers/docling-extractor/tests/test_ocr_autofile.py -q
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from system.soil import current_day, generate_soil_uuid
from system.soil.database import create_email_item
from system.soil.relation import SystemRelation

PROTOCOL = "remediation.request.v1"
LANE = "triage"
ACTOR = "docling-ingest"
ENGINE = "glm-ocr"

DEFAULT_REASON = (
    "no_text_layer — PDF conversion produced empty/whitespace-only content "
    "(zero alphanumeric characters); routed to GLM-OCR by the docling drain "
    "(issue #29)"
)

# The exact vacuous-content classes of scripts/dedupe_artifacts.py
# (vacuous_content_no_alnum): IMAGE_MARKER_RE / ALNUM_RE, hand-copied
# (SG-9) so the drain's detection and the dedupe exclusion stay the
# same rule.
IMAGE_MARKER_RE = re.compile(r"<!--.*?-->", re.S)
ALNUM_RE = re.compile(r"[0-9A-Za-z]")


def is_vacuous_content(content: str | None) -> bool:
    """True when the extracted text carries ZERO alphanumeric characters
    after HTML-comment stripping — the image-only-scan signature (no
    text layer). Exactly the dedupe script's vacuous test."""
    return not ALNUM_RE.search(IMAGE_MARKER_RE.sub("", content or ""))


# Both-uuid-form helpers — identical to ingest_documents.uid_plain /
# uid_prefixed and dispatch_remediation's copies. Local definitions (not
# an import of ingest_documents) keep this module importable from the
# drain seam at module top without an import cycle.
def uid_plain(uuid: str) -> str:
    return uuid[5:] if uuid.startswith("soil_") else uuid


def uid_prefixed(uuid: str) -> str:
    return uuid if uuid.startswith("soil_") else f"soil_{uuid}"


def _core_ref(uuid: str) -> str:
    """The core_-prefixed form of an entity uuid (the api flag route's
    uid.add_core_prefix shape for body.artifact_uuid)."""
    u = uid_plain(uuid)
    if u.startswith("core_"):
        u = u[5:]  # strip the core_ prefix itself
    return f"core_{u}"


def find_live_request(soil, artifact_uuid: str) -> str | None:
    """The live remediation.request.v1 Message this artifact already
    triggered, or None. The —triggers→ edge is the causation surface the
    api flag route writes; every pointer form of the artifact (plain,
    core_- or soil_-prefixed) and both uuid forms of the edge target (the
    message) are handled in-SQL (the two-path reality). A superseded
    request does not block."""
    plain = uid_plain(artifact_uuid)
    if plain.startswith("core_"):
        plain = plain[5:]  # strip the core_ prefix; entity uuids stored PLAIN
    row = soil._get_connection().execute(
        """SELECT m.uuid
           FROM system_relation r
           JOIN item m ON m.uuid IN (
               r.target,
               CASE WHEN r.target LIKE 'soil_%' THEN substr(r.target, 6)
                    ELSE 'soil_' || r.target END)
           WHERE r.kind = 'triggers'
             AND r.source IN (?, ?)
             AND m._type = 'Message'
             AND m.superseded_by IS NULL
             AND json_extract(m.metadata, '$.protocol') = ?
           ORDER BY m.realized_at
           LIMIT 1""",
        (plain, uid_prefixed(plain), PROTOCOL),
    ).fetchone()
    return row["uuid"] if row else None


def mint_remediation_request(soil, *, artifact_uuid: str,
                             document_uuid: str | None,
                             file_uuid: str, filename: str | None,
                             scopes: list[str] | None,
                             reason: str = DEFAULT_REASON,
                             engine: str = ENGINE) -> tuple[str, bool]:
    """Mint the remediation REQUEST for one artifact: the Message fact +
    its `triggers` causation edge (the api flag route's
    _mint_remediation_request shape, SG-9 hand-copied).

    Returns (request_uuid, created); created=False when a live request
    already —triggers→ this artifact (no second mint). canonical_at is
    now — unlike an unlock request there is no capture-time email here;
    the vacuous conversion IS the event. Does NOT commit — callers
    commit (matches unlock_messages.mint_unlock_request).

    ``scopes`` carries the SG-9 decision verbatim: a list (including an
    explicit []) is copied as-is — an explicit [] is a REAL decision —
    and None omits the key entirely (no decision, no fallback scope).
    Callers pass the source File's CURRENT labels (the drain seam passes
    file_scopes_or_triage's answer; the backfill resolves the live File
    generation first)."""
    plain_artifact = uid_plain(artifact_uuid)
    if plain_artifact.startswith("core_"):
        plain_artifact = plain_artifact[5:]  # entity uuids are stored PLAIN
    existing = find_live_request(soil, plain_artifact)
    if existing is not None:
        return existing, False

    body = {
        "action": "remediate",
        "artifact_uuid": _core_ref(plain_artifact),
        "document_uuid": uid_prefixed(document_uuid) if document_uuid else None,
        "file_uuid": uid_prefixed(file_uuid),
        "engine": engine,
        "reason": reason,
    }
    metadata = {
        "protocol": PROTOCOL,
        "lane": LANE,
        "from": ACTOR,
        "derived_from": uid_prefixed(file_uuid),
    }
    if scopes is not None:
        metadata["scopes"] = list(scopes)

    now = datetime.now(timezone.utc).isoformat()
    fact = create_email_item(
        _type="Message",
        realized_at=now,
        canonical_at=now,
        fidelity="full",
        data={
            "label": f"Remediation request — {filename or _core_ref(artifact_uuid)}",
            "content_type": "application/json",
            "body": json.dumps(body, ensure_ascii=False),
            "sender": ACTOR,
        },
        metadata=metadata,
    )
    soil.create_fact(fact)
    soil.create_relation(SystemRelation(
        uuid=generate_soil_uuid(),
        kind="triggers",
        source=plain_artifact,  # entity uuids are stored PLAIN
        source_type="entity",
        target=fact.uuid,
        target_type="item",
        created_at=current_day(),
    ))
    return fact.uuid, True
