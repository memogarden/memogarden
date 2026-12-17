"""Staging record + cursor state for the WhatsApp importer (RFC-016 §10).

The scraper (off-server) writes staging JSON; the in-server importer drains
it. The staging file is the ONLY coupling between the halves: the scraper
holds zero Core credentials (artifact-handler precedent), the importer
holds zero browser knowledge.

v1 extraction is content-parsing: ``native_id`` is null (the DOM's
``data-id`` is unreachable until sessions#2 lands) and dedup rides the
heuristic key ``(chat_jid, sender, ts, body-prefix)`` + ``content_hash``.
The cursor is designed around ``native_id`` NOW so the v2 query-verb
upgrade is a drop-in (RFC-016 §7.4).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .parse import CHAT_FILTERS, ChatEntry, actor_stripped, resolve_ts_label

STAGING_SCHEMA = "whatsapp.stage.v1"

# Per-chat drain watermarks (undrained-first-50 selection policy, operator
# ruling 2026-12-09). SINGLE-WRITER: only the importer advances this file
# (on staging ack — a drain counts only once its facts committed); the
# scraper reads it for selection and never writes it, so no two-writer
# clobber window exists.
WATERMARKS_FILENAME = "watermarks.v1.json"


@dataclass
class StagingMessage:
    """One message row as scraped from the WhatsApp Web DOM (RFC-016 §10.1)."""

    chat_jid: str                     # "...@s.whatsapp.net" | "...@g.us"
    chat_name: str
    chat_type: str                    # "direct" | "group"
    native_id: str | None             # data-id (live again — probe 2026-12-17); null in text land
    sender_jid: str | None
    sender_name: str
    ts: str | None                    # ISO-ish as shown; None when unparseable
    kind: str                         # text|image|file|audio|sticker|location|system|tombstone
    body: str
    tombstone_of: str | None = None   # native id of the deleted message
    reply_to_native_id: str | None = None
    quote_preview: str | None = None
    edited: bool = False
    reactions: list[dict] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)
    # system rows only (robustness slice 2026-12-17): the row's OWN as-shown
    # ts (None for the ts-less rows). ``ts`` carries the R2 neighborhood for
    # sent_at; the dedup key uses THIS field so scan-to-scan neighborhood
    # drift cannot re-key a ts-less system row (R7).
    system_ts: str | None = None
    content_hash: str = ""

    def compute_hash(self) -> str:
        """SHA-256 of the canonical content — the revision-detection key."""
        canonical = json.dumps(
            {
                "kind": self.kind,
                "body": self.body,
                "sender": self.sender_name,
                "ts": self.ts,
                "attachments": self.attachments,
                "reactions": self.reactions,
                "edited": self.edited,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        self.content_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return self.content_hash

    def to_dict(self) -> dict:
        return {
            "schema": STAGING_SCHEMA,
            "chat_jid": self.chat_jid,
            "chat_name": self.chat_name,
            "chat_type": self.chat_type,
            "native_id": self.native_id,
            "sender_jid": self.sender_jid,
            "sender_name": self.sender_name,
            "ts": self.ts,
            "kind": self.kind,
            "body": self.body,
            "tombstone_of": self.tombstone_of,
            "reply_to_native_id": self.reply_to_native_id,
            "quote_preview": self.quote_preview,
            "edited": self.edited,
            "reactions": self.reactions,
            "attachments": self.attachments,
            "system_ts": self.system_ts,
            "content_hash": self.content_hash,
        }

    @classmethod
    def from_dict(cls, d: dict) -> StagingMessage:
        known = {f for f in cls.__dataclass_fields__}  # noqa: F401
        return cls(**{k: v for k, v in d.items() if k in known and k != "schema"})


def heuristic_key(msg: StagingMessage) -> tuple:
    """The v1 dedup key — (chat, sender, ts, body-prefix). v2 replaces this
    with native_id (RFC-016 §7.4); the key shape is designed so the swap
    is local to this function.

    System rows (R7, 2026-12-17): ``(chat, "system", system_ts or None,
    actor-stripped body[:64])``. The ACTOR of a system row flip-flops
    between ``~Name`` and ``+Phone`` renders across scans (live: the
    Luca twins ``soil_1f3addcc``/``soil_7185ad68``), so the key strips
    it (body from the first system starter on); the ts component is the
    row's OWN ``system_ts`` (None for the ts-less rows) — the
    neighborhood ``ts`` would drift scan-to-scan as the mounted window
    moves and re-key the same logical row. Known accepted limit: two
    DIFFERENT actors in system rows that strip to the same body within
    one neighborhood share a key (keep-latest collapses them; R7's
    letter, noted in the probe doc)."""
    if msg.kind == "system":
        return (msg.chat_jid, "system", msg.system_ts or None,
                actor_stripped(msg.body)[:64])
    prefix = (msg.body or "")[:64]
    return (msg.chat_jid, msg.sender_name, msg.ts, prefix)


def write_staging(
    dir_path: Path,
    messages: list[StagingMessage],
    scanned_at: str,
    chats: list[dict] | None = None,
    drains: list[dict] | None = None,
) -> Path:
    """Atomic staging write (tmp + rename) — the importer drains + acks by
    removing the file (RFC-016 §7.4).

    ``drains`` carries per-chat scrape results for the watermark policy
    (``{"chat_jid", "preview_hash", "preview", "ts_label", "unread",
    "list_pos", "ok", "messages"}`` — the forensic row state observed at
    selection time, memogarden#31 R3); the importer advances watermarks
    from it at ack time. ``None`` = no watermark coupling (``--chat``
    bypass and ``--positional-slice`` legacy ticks)."""
    dir_path.mkdir(parents=True, exist_ok=True)
    payload: dict = {
        "schema": STAGING_SCHEMA,
        "scanned_at": scanned_at,
        "messages": [m.to_dict() for m in messages],
    }
    if chats is not None:
        payload["chats"] = list(chats)
    if drains is not None:
        payload["drains"] = list(drains)
    fd, tmp = tempfile.mkstemp(dir=str(dir_path), prefix="scan-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        target = dir_path / f"scan-{scanned_at.replace(':', '')}.json"
        os.rename(tmp, target)
        return target
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_staging_bundle(path: Path) -> tuple[list[StagingMessage], list[dict], list[dict]]:
    """Load staged messages, discovered chats, and drain records from a
    ``whatsapp.stage.v1`` file (chats/drains default to ``[]`` on legacy
    bundles)."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema") != STAGING_SCHEMA:
        raise ValueError(f"unexpected staging schema: {payload.get('schema')!r}")
    messages = [StagingMessage.from_dict(d) for d in payload.get("messages", [])]
    raw_chats = payload.get("chats") or []
    chats = [c for c in raw_chats if isinstance(c, dict)]
    raw_drains = payload.get("drains") or []
    drains = [d for d in raw_drains if isinstance(d, dict)]
    return messages, chats, drains


def load_staging(path: Path) -> list[StagingMessage]:
    messages, _, _ = load_staging_bundle(path)
    return messages


# ------------------------------------------------------------------ watermarks


def watermark_path(dir_path: Path) -> Path:
    return Path(dir_path) / WATERMARKS_FILENAME


def load_watermarks(dir_path: Path) -> dict:
    """{chat_name: {preview_hash, drained_at[, preview, ts_label, unread,
    list_pos]}}; missing/corrupt file = {}."""
    try:
        payload = json.loads(watermark_path(dir_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def preview_hash(preview: str | None, ts: str | None = None,
                 today: dt.date | None = None) -> str:
    """SHA-256 of the canonical (preview, resolved-ts) pair — the drain
    watermark (memogarden#31 R1). The preview is whitespace-normalized as
    before; the row's timestamp label is canonicalized via
    ``resolve_ts_label`` and hashed alongside: a NEW latest message always
    advances the label, even when a bare-document tile keeps preview
    extraction stable — the #31 blind spot closed. Form drift stays
    invisible: ``12:31`` → ``Yesterday`` → ``dd/mm/yyyy`` across midnight
    resolve to compatible instants (the original exclusion rationale,
    preserved in canonical form). Cost (accepted): a time-label →
    relative-label transition drops HH:MM — one harmless re-drain per chat
    per form transition (dedup absorbs). One-time migration: stored
    preview-only hashes all mismatch → every chat re-candidates once
    (full pass ≈ 8 ticks at 50/tick; dedup absorbs)."""
    normalized = re.sub(r"\s+", " ", (preview or "")).strip()
    canonical = json.dumps(
        {"preview": normalized, "ts": resolve_ts_label(ts, today=today) or ""},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def advance_watermarks(dir_path: Path, drains: list[dict], acked_at: str) -> int:
    """Merge ``ok=True`` drains into the watermark file (atomic tmp+rename).

    Importer-side only (single-writer, see WATERMARKS_FILENAME). Called at
    the staging ack point — a drain advances its chat's watermark only
    after that bundle's facts committed, so a failed drain (db-lock,
    crash) leaves the chat a candidate and the next tick retries it.
    Returns the number of watermarks advanced."""
    marks = load_watermarks(dir_path)
    advanced = 0
    for d in drains or []:
        if not isinstance(d, dict) or not d.get("ok"):
            continue  # scrape failed this tick → retried next tick
        chat = (d.get("chat_jid") or "").strip()
        if not chat or chat in CHAT_FILTERS:
            continue
        entry = {
            "preview_hash": d.get("preview_hash") or "",
            "drained_at": acked_at,
        }
        # Forensic row state beside the hash (#31 R3) — the next bare-doc
        # occurrence diagnoses from disk instead of by inference. Legacy
        # drains (pre-#31) lack the fields → omit them, never write nulls.
        for key in ("preview", "ts_label", "unread", "list_pos"):
            if d.get(key) is not None:
                entry[key] = d[key]
        marks[chat] = entry
        advanced += 1
    if not advanced:
        return 0
    target = watermark_path(dir_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix="watermarks-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(marks, fh, ensure_ascii=False, indent=1, sort_keys=True)
        os.rename(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return advanced


def select_drain_targets(
    entries: list[ChatEntry], watermarks: dict, limit: int | None = None
) -> list[ChatEntry]:
    """The undrained-first-50 policy (operator ruling 2026-12-09): the
    first ``limit`` entries IN DISCOVERY (list) ORDER that are candidates.

    ``entries`` arrive in discovery order (top-down viewport walk), so an
    entry's observed list position is its index — WhatsApp's list is
    recency-ranked, and any new message strictly improves the chat's
    position (memogarden#31 R4, the PRIMARY live signal: preview tiles
    yield junk that stays stable across a bare-doc arrival). A chat is a
    candidate iff

    - it has no watermark yet, or
    - the observed (preview, resolved-ts) hash differs from the stored
      one (R1 — the ts label renders for time-labeled rows, live 13:01
      tick: ``11:44`` on the tile row itself, so the hash component
      fires whenever the label extracts; R4 recency-rank covers rows
      where no label extracts), or
    - its stored ``list_pos`` exists and the observed position improved
      on it, or
    - its unread badge is non-zero (R2 selection override — badge set at
      selection, cleared by our own drain: as hash-input that flip would
      force a second drain per message cycle; as an override it converges
      in one).

    Pinned chats are the R4 corner: fixed top slots never improve rank →
    they rely on the hash and the badge. False candidates are accepted
    and cheap (dedup absorbs): own outgoing messages improve rank too,
    as do deletions/archivings of chats above.

    Missing/empty observed preview with no watermark → candidate (the
    bootstrap pass must reach quiet chats whose previews never rendered);
    with a watermark present, ``hash("")`` + ts resolution vs stored
    decides — an empty-preview chat is re-drained once, then stable.
    Edit/reaction preview flips that dedup absorbs are harmless
    re-drains."""
    targets: list[ChatEntry] = []
    for pos, e in enumerate(entries):
        stored = watermarks.get(e.name)
        if stored is not None \
                and stored.get("preview_hash") == preview_hash(e.preview, e.ts) \
                and not (stored.get("list_pos") is not None and pos < stored["list_pos"]) \
                and e.unread == 0:
            continue
        targets.append(e)
        if limit is not None and len(targets) >= limit:
            break
    return targets
