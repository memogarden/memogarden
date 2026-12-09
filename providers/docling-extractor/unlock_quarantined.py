"""docling unlock — decrypt quarantined password-protected PDFs (operator
in-session tool).

The minutely drain quarantines password-protected PDFs by sha256
(failed.json, reason="password_protected") and never retries them — the
ledger stays forever as the "encrypted, not directly convertible"
registry. This tool decrypts a quarantined source ON OPERATOR REQUEST and
mints a DERIVED `File` fact (the unlocked copy) alongside the untouched
source; the drain picks the derived file up on its own afterwards (its
metadata.source is "gmail_api", so it matches the drain filters).

Passwords are NEVER stored — they arrive transiently via --password
(repeatable) or are extracted from the parent email body (many senders
state the password or show NRIC/DOB-like tokens in the mail). Guards:
  - candidate attempts are bounded per file (<= 25 after dedupe, each
    candidate tried exactly once via pikepdf) — never a brute-force loop;
  - scheme-without-literal statements ("the password is your date of
    birth") emit NO candidate — personal data is never invented; those
    need --password;
  - failed.json is never modified: DONE-ness is computed from the
    existence of a live derived File fact, not from the ledger.

The request/outcome lane (unlock_messages.py): the drain itself mints an
`unlock.request.v1` Message when a PDF is FIRST quarantined (lazily, via
ingest_documents.mint_unlock_request_guarded). This tool mirrors the lane
for backfill and answers: --mint-requests re-derives requests for
quarantined entries that have no live one yet (idempotent, then exit);
--mark REQ_UUID --outcome unlocked|needs-input|impossible [--detail TEXT]
records the operator/agent answer as an `unlock.outcome.v1` Message plus
a `result_of` relation onto the request — the graph is the completion
state, no status field exists.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pikepdf

from system.soil.relation import SystemRelation

import ingest_documents as ing
import unlock_messages as um

# Relation created_at is days since this epoch — the RFC-012 §4.9 shape
# gmail_importer mints contained_by with (kept in parity here rather than
# imported across providers).
_RELATION_EPOCH = datetime(2020, 1, 1, tzinfo=timezone.utc)

# Hard global bound per file AFTER dedupe (operator + email-derived
# combined): one pikepdf open per candidate, and the run must never drift
# into brute-forcing a stranger's statement.
MAX_CANDIDATES_PER_FILE = 25

# Context window around a password statement / digit run — wide enough for
# "please use the following" prose, narrow enough to stay near the mention.
_CONTEXT_CHARS = 120

_PASSWORD_MENTION = re.compile(r"password\s*(?::|is)\s*:?\s*", re.IGNORECASE)
_QUOTED_TOKEN = re.compile(r"[\"'“”‘’]([^\"'“”‘’]{1,64})[\"'“”‘’]")
# "password is your X (FORMAT)": the FORMAT slot counts only when it is a
# literal-like 6-8 digit run — "(DDMMYYYY)" is a scheme, not a value.
_FORMAT_LITERAL = re.compile(r"\((\d{6,8})\)")
_YOUR_SCHEME = re.compile(r"^\s*your\b", re.IGNORECASE)
_NRIC_TOKEN = re.compile(r"\b[STFG]\d{7}[A-Z]\b")
_DIGIT_RUN = re.compile(r"\b\d{6,8}\b")
_NEAR_MENTION = re.compile(r"\b(?:password|dob|birth|pin)\b", re.IGNORECASE)
_STRIP_TOKEN_EDGES = " \t.,;:()[]{}<>\"'“”‘’"


def _explicit_window_candidates(window: str) -> list[str]:
    """Candidates from the ~120 chars right after a `password (is|:)`
    statement. A quoted value is authoritative; a literal FORMAT run is
    the value; a `your ...` continuation is a scheme reference (never a
    value) and is dropped — the operator supplies those via --password
    instead of this tool inventing personal data."""
    quoted = _QUOTED_TOKEN.search(window)
    if quoted:
        token = quoted.group(1).strip(_STRIP_TOKEN_EDGES)
        return [token] if token else []
    fmt = _FORMAT_LITERAL.search(window)
    if fmt:
        return [fmt.group(1)]
    if _YOUR_SCHEME.match(window):
        return []
    words = window.split()
    if not words:
        return []
    token = words[0].strip(_STRIP_TOKEN_EDGES)
    return [token] if token else []


def extract_email_candidates(text: str, cap: int) -> list[str]:
    """Literal password candidates from ONE email body chunk, priority
    order: explicit statements → NRIC-like tokens → 6-8 digit runs near a
    password/dob/pin mention. Deduplicated, capped at `cap`."""
    out: list[str] = []

    def push(cand: str) -> None:
        if cand and cand not in out:
            out.append(cand)

    for m in _PASSWORD_MENTION.finditer(text):
        for cand in _explicit_window_candidates(text[m.end():m.end() + _CONTEXT_CHARS]):
            push(cand)
    for m in _NRIC_TOKEN.finditer(text):
        push(m.group(0))
    for m in _DIGIT_RUN.finditer(text):
        near = text[max(0, m.start() - _CONTEXT_CHARS):m.end() + _CONTEXT_CHARS]
        if _NEAR_MENTION.search(near):
            push(m.group(0))
    return out[:cap]


def _email_body_chunks(data: dict, metadata: dict) -> list[str]:
    """The parent email's searchable body text, HTML stripped + whitespace
    collapsed. html_body rides in data on some importers and in METADATA
    on the gmail/mbox importers (plain-primary mails) — read both so an
    HTML-stated password is never missed."""
    chunks: list[str] = []
    for body in (data.get("description") or "",
                 data.get("html_body") or metadata.get("html_body") or ""):
        if not body:
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()
        if text:
            chunks.append(text)
    return chunks


def _email_body_chunks_for(soil, email_uuid: str) -> list[str]:
    if not email_uuid:
        return []
    row = soil._get_connection().execute(
        """SELECT data, metadata FROM item
           WHERE _type = 'Email' AND uuid IN (?, ?)""",
        (ing.uid_plain(email_uuid), ing.uid_prefixed(email_uuid)),
    ).fetchone()
    if row is None:
        return []
    return _email_body_chunks(
        json.loads(row["data"] or "{}"), json.loads(row["metadata"] or "{}")
    )


def build_candidate_passwords(
    operator_passwords: list[str], email_candidates: list[str]
) -> list[tuple[str, str]]:
    """Per-file candidate list: operator-supplied passwords first (CLI
    order), then email-derived; deduplicated keeping the FIRST origin;
    hard-capped at MAX_CANDIDATES_PER_FILE."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for pw, origin in ([(p, "operator") for p in operator_passwords]
                       + [(p, "email-derived") for p in email_candidates]):
        if pw in seen:
            continue
        seen.add(pw)
        out.append((pw, origin))
    return out[:MAX_CANDIDATES_PER_FILE]


def derived_fact_exists(soil, source_uuid: str) -> str | None:
    """The live unlocked-copy File for a quarantined source, matched on
    derived_from in BOTH uuid forms (the two-path reality — a single-form
    match silently misses and re-mints)."""
    if not source_uuid:
        return None
    row = soil._get_connection().execute(
        """SELECT uuid FROM item
           WHERE _type = 'File' AND superseded_by IS NULL
             AND json_extract(metadata, '$.derived_from') IN (?, ?)
           ORDER BY realized_at DESC""",
        (ing.uid_plain(source_uuid), ing.uid_prefixed(source_uuid)),
    ).fetchone()
    return row["uuid"] if row else None


def unlock_one(store_path: Path, password: str) -> bytes | None:
    """The pikepdf seam (tests pin the real round-trip; monkeypatch here
    for candidate-flow probes). Opens with `password` and saves an
    unencrypted copy to a temp file inside STORE_ROOT — plaintext touches
    disk only transiently and the temp is ALWAYS cleaned up.

    Wrong password → None (a normal outcome, not an error); any other
    pikepdf failure → one-line warning + None."""
    fd, tmp_name = tempfile.mkstemp(suffix=".pdf", dir=ing.STORE_ROOT)
    os.close(fd)
    try:
        with pikepdf.open(str(store_path), password=password) as pdf:
            pdf.save(tmp_name)
        return Path(tmp_name).read_bytes()
    except pikepdf.PasswordError:
        return None
    except pikepdf.PdfError as e:
        ing.log(f"WARN: pikepdf failed on {store_path.name}: {str(e)[:160]}")
        return None
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def mint_derived_file(soil, src_row, unlocked: bytes,
                      password_origin: str) -> tuple[str, str]:
    """Store the unlocked bytes content-addressed, mint the derived File
    fact (+ contained_by the parent email), mirroring ingest_new_file's
    gmail File shape. canonical_at is the SOURCE fact's — the document's
    real user time is when the original was sent, not when it was
    decrypted. Returns (derived_uuid, unlocked_sha)."""
    sha = hashlib.sha256(unlocked).hexdigest()
    # Idempotency re-check: a previous/parallel run may have minted while
    # this one was still working through candidates.
    existing = derived_fact_exists(soil, src_row["uuid"])
    if existing is not None:
        return existing, sha
    dest = ing.STORE_ROOT / sha[0:2] / sha[2:4] / f"{sha}.pdf"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(unlocked)
    src_data = json.loads(src_row["data"] or "{}")
    src_meta = json.loads(src_row["metadata"] or "{}")
    metadata = {
        "provider": "docling-unlock",
        "source": "gmail_api",
        "derived_from": src_row["uuid"],  # as stored — keep the row's prefix form
        "derivation": {
            "engine": "pikepdf",
            "engine_version": pikepdf.__version__,
            "password_origin": password_origin,
        },
    }
    # scopes copy VERBATIM (an explicit [] is a real decision, a missing
    # key stays missing — never a Triage fallback); provenance keys ride
    # along exactly when the source carries them.
    if "scopes" in src_meta:
        metadata["scopes"] = src_meta["scopes"]
    for key in ("account", "email_uuid", "storage_root"):
        if key in src_meta:
            metadata[key] = src_meta[key]
    fact = ing.create_email_item(
        _type="File",
        realized_at=datetime.now(timezone.utc).isoformat(),
        canonical_at=src_row["canonical_at"],
        fidelity="full",
        data={
            "filename": src_data.get("filename"),
            "mime_type": "application/pdf",
            "size": len(unlocked),
            "sha256": sha,
            "title": src_data.get("title"),
            "content_path": f"{sha[0:2]}/{sha[2:4]}/{sha}.pdf",
        },
        metadata=metadata,
    )
    soil.create_fact(fact)
    if metadata.get("email_uuid"):
        soil.create_relation(SystemRelation(
            uuid=ing.generate_soil_uuid(),
            kind="contained_by",
            source=fact.uuid,
            source_type="item",
            target=metadata["email_uuid"],
            target_type="item",
            created_at=(datetime.now(timezone.utc) - _RELATION_EPOCH).days,
            evidence=None,
            metadata=None,
        ))
    return fact.uuid, sha


def _source_file_row(soil, source_uuid: str):
    """The quarantined source's fact row — uuid matched in both forms, the
    live row preferred over superseded history."""
    rows = soil._get_connection().execute(
        """SELECT uuid, canonical_at, data, metadata, superseded_by FROM item
           WHERE _type = 'File' AND uuid IN (?, ?)
           ORDER BY (superseded_by IS NULL) DESC, realized_at DESC""",
        (ing.uid_plain(source_uuid), ing.uid_prefixed(source_uuid)),
    ).fetchall()
    return rows[0] if rows else None


def _source_store_path(src_row) -> Path | None:
    content_path = json.loads(src_row["data"] or "{}").get("content_path")
    if not content_path:
        return None
    path = ing.STORE_ROOT / content_path
    return path if path.exists() else None


def _candidates_for_file(soil, src_row, args) -> list[tuple[str, str]]:
    src_meta = json.loads(src_row["metadata"] or "{}")
    email_cands: list[str] = []
    if args.try_email_derived:
        merged: list[str] = []
        for chunk in _email_body_chunks_for(soil, src_meta.get("email_uuid") or ""):
            for cand in extract_email_candidates(chunk, max(0, args.max_candidates)):
                if cand not in merged:
                    merged.append(cand)
        email_cands = merged[: max(0, args.max_candidates)]
    return build_candidate_passwords(args.password, email_cands)


def quarantined_password_entries() -> dict[str, dict]:
    """The password_protected slice of the failed.json ledger. A ledger
    that exists but does not parse is a HARD error — load_failed_shas
    swallows read failures into an empty dict, and silently reporting a
    clean quarantine would invite re-runs against wrong assumptions."""
    path = ing.failed_file_path()
    failed_map = ing.load_failed_shas()
    if not failed_map and path.exists():
        raw = path.read_text(encoding="utf-8").strip()
        if raw not in ("", "{}"):
            raise ValueError(f"unreadable quarantine ledger at {path}")
    return {
        sha: entry for sha, entry in failed_map.items()
        if entry.get("reason") == "password_protected"
    }


def _sorted_entries(entries: dict[str, dict]) -> list[tuple[str, dict]]:
    return sorted(entries.items(), key=lambda kv: (kv[1].get("filename") or "", kv[0]))


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="MemoGarden docling unlock — decrypt quarantined password-protected PDFs "
                    "into derived File facts"
    )
    ap.add_argument(
        "--list",
        action="store_true",
        help="list quarantined password-protected PDFs with DONE/PENDING status and exit",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="show per-file candidate counts without attempting unlocks or minting facts",
    )
    ap.add_argument(
        "--password",
        action="append",
        default=[],
        metavar="PW",
        help="operator-supplied candidate password (repeatable; never stored)",
    )
    ap.add_argument(
        "--try-email-derived",
        action="store_true",
        help="extract candidates from each file's parent email body "
             "(explicit statements, NRIC-like tokens, digits near a password/dob/pin mention)",
    )
    ap.add_argument(
        "--max-candidates",
        type=int,
        default=20,
        metavar="N",
        help="cap on email-derived candidates per file (default 20)",
    )
    ap.add_argument(
        "--mint-requests",
        action="store_true",
        help="mint unlock.request.v1 Messages for quarantined entries that "
             "have no live request yet (backfill), then exit",
    )
    ap.add_argument(
        "--mark",
        metavar="REQ_UUID",
        default=None,
        help="answer this unlock request uuid and exit",
    )
    ap.add_argument(
        "--outcome",
        choices=list(um.OUTCOMES),
        default=None,
        help="outcome recorded on the --mark answer (with --mark)",
    )
    ap.add_argument(
        "--detail",
        default="",
        help="free-text detail stored on the outcome (with --mark)",
    )
    return ap.parse_args([] if argv is None else argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        entries = quarantined_password_entries()
    except (OSError, ValueError) as e:
        ing.log(f"FATAL: {e}")
        return 1

    with ing.get_soil() as soil:
        if args.list:
            pending = 0
            for sha, entry in _sorted_entries(entries):
                filename = entry.get("filename") or sha[:12]
                derived = derived_fact_exists(soil, entry.get("file_uuid") or "")
                if derived is not None:
                    ing.log(f"  [DONE] {sha[:12]}… {filename} — derived {derived[:13]}…")
                else:
                    pending += 1
                    ing.log(f"  [PENDING] {sha[:12]}… {filename}")
            ing.log(f"list: {len(entries)} quarantined password-protected — "
                    f"{pending} pending, {len(entries) - pending} already done")
            return 0

        if args.dry_run:
            would = done = 0
            for sha, entry in _sorted_entries(entries):
                filename = entry.get("filename") or sha[:12]
                derived = derived_fact_exists(soil, entry.get("file_uuid") or "")
                if derived is not None:
                    done += 1
                    ing.log(f"  [DONE] {filename} — derived fact exists")
                    continue
                src_row = _source_file_row(soil, entry.get("file_uuid") or "")
                if src_row is None:
                    ing.log(f"  [PENDING] {filename} — source File fact not found (would FAIL)")
                    continue
                candidates = _candidates_for_file(soil, src_row, args)
                operator_n = sum(1 for _pw, origin in candidates if origin == "operator")
                # Values are never printed — passwords are transient, and the
                # journal would persist them; per-origin counts prove the
                # extraction worked without storing anything.
                ing.log(f"  [PENDING] {filename} — would try {len(candidates)} "
                        f"candidate(s) (operator={operator_n}, "
                        f"email-derived={len(candidates) - operator_n})")
                would += 1
            ing.log(f"DRY-RUN: {len(entries)} quarantined password-protected — "
                    f"{would} would-be attempt(s), {done} already done; nothing mutated")
            return 0

        if args.mark and not args.outcome:
            ing.log("FATAL: --mark requires --outcome")
            return 1
        if args.mint_requests and args.mark:
            ing.log("FATAL: --mint-requests and --mark are mutually exclusive")
            return 1

        if args.mint_requests:
            try:
                with ing.get_core() as core:
                    triage = ing.triage_scope_uuid(core)
            except Exception:
                triage = None
            minted = exists = skipped = failed = 0
            for sha, entry in _sorted_entries(entries):
                filename = entry.get("filename") or sha[:12]
                try:
                    if derived_fact_exists(soil, entry.get("file_uuid") or "") is not None:
                        skipped += 1  # already unlocked — no request needed
                        continue
                    src_row = _source_file_row(soil, entry.get("file_uuid") or "")
                    if src_row is None:
                        failed += 1
                        ing.log(f"FAIL {filename}: source File fact not found")
                        continue
                    _req, created = um.mint_unlock_request(soil, src_row, triage)
                    if created:
                        minted += 1
                        ing.log(f"REQUEST-MINTED {filename} -> {_req[:19]}…")
                    else:
                        exists += 1
                        ing.log(f"REQUEST-EXISTS {filename} -> {_req[:19]}…")
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    ing.log(f"FAIL {filename}: {type(e).__name__}: {e}")
            soil._get_connection().commit()
            ing.log(f"mint-requests: {minted} minted, {exists} already existed, "
                    f"{skipped} unlocked-skip, {failed} failed")
            return 0

        if args.mark:
            try:
                answer = um.mark_answered(soil, args.mark, args.outcome, args.detail)
                soil._get_connection().commit()
            except (RuntimeError, ValueError) as e:
                ing.log(f"FATAL: {e}")
                return 1
            ing.log(f"MARKED {ing.uid_prefixed(args.mark)[:19]}… outcome={args.outcome} "
                    f"answer={um.uid_prefixed(answer)[:19]}…")
            return 0

        tried = unlocked = wrong_password = already_done = failed = 0
        for sha, entry in _sorted_entries(entries):
            filename = entry.get("filename") or sha[:12]
            source_uuid = entry.get("file_uuid") or ""
            try:
                derived = derived_fact_exists(soil, source_uuid)
                if derived is not None:
                    already_done += 1
                    ing.log(f"ALREADY-DONE {filename} — derived fact {derived[:13]}… exists")
                    continue
                src_row = _source_file_row(soil, source_uuid)
                if src_row is None:
                    failed += 1
                    ing.log(f"FAIL {filename}: source File fact {source_uuid[:13]}… not found")
                    continue
                store_path = _source_store_path(src_row)
                if store_path is None:
                    failed += 1
                    ing.log(f"FAIL {filename}: store copy missing")
                    continue
                candidates = _candidates_for_file(soil, src_row, args)
                if not candidates:
                    failed += 1
                    ing.log(f"NO-CANDIDATES {filename} — pass --password or --try-email-derived")
                    continue
                success = None
                for pw, origin in candidates:  # each candidate tried exactly once
                    tried += 1
                    unlocked_bytes = unlock_one(store_path, pw)
                    if unlocked_bytes is not None:
                        success = (unlocked_bytes, origin)
                        break
                if success is None:
                    wrong_password += 1
                    ing.log(f"WRONG-PASSWORD {filename} ({len(candidates)} candidate(s) tried)")
                    continue
                unlocked_bytes, origin = success
                _uuid, new_sha = mint_derived_file(soil, src_row, unlocked_bytes, origin)
                unlocked += 1
                ing.log(f"UNLOCKED {filename} -> {new_sha[:12]}… (password_origin={origin})")
            except Exception as e:  # noqa: BLE001 — one bad file must not stop the run
                failed += 1
                ing.log(f"FAIL {filename}: {type(e).__name__}: {e}")

        ing.log(f"done: {tried} attempts, {unlocked} unlocked, {wrong_password} wrong-password, "
                f"{already_done} already-done, {failed} failed")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
