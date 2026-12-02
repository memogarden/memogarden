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

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

STAGING_SCHEMA = "whatsapp.stage.v1"


@dataclass
class StagingMessage:
    """One message row as scraped from the WhatsApp Web DOM (RFC-016 §10.1)."""

    chat_jid: str                     # "...@s.whatsapp.net" | "...@g.us"
    chat_name: str
    chat_type: str                    # "direct" | "group"
    native_id: str | None             # data-id; null in v1 (content parsing)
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
            "content_hash": self.content_hash,
        }

    @classmethod
    def from_dict(cls, d: dict) -> StagingMessage:
        known = {f for f in cls.__dataclass_fields__}  # noqa: F401
        return cls(**{k: v for k, v in d.items() if k in known and k != "schema"})


def heuristic_key(msg: StagingMessage) -> tuple:
    """The v1 dedup key — (chat, sender, ts, body-prefix). v2 replaces this
    with native_id (RFC-016 §7.4); the key shape is designed so the swap
    is local to this function."""
    prefix = (msg.body or "")[:64]
    return (msg.chat_jid, msg.sender_name, msg.ts, prefix)


def write_staging(
    dir_path: Path,
    messages: list[StagingMessage],
    scanned_at: str,
    chats: list[dict] | None = None,
) -> Path:
    """Atomic staging write (tmp + rename) — the importer drains + acks by
    removing the file (RFC-016 §7.4)."""
    dir_path.mkdir(parents=True, exist_ok=True)
    payload: dict = {
        "schema": STAGING_SCHEMA,
        "scanned_at": scanned_at,
        "messages": [m.to_dict() for m in messages],
    }
    if chats is not None:
        payload["chats"] = list(chats)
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


def load_staging_bundle(path: Path) -> tuple[list[StagingMessage], list[dict]]:
    """Load both staged messages and optional discovered chats from a
    ``whatsapp.stage.v1`` file."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema") != STAGING_SCHEMA:
        raise ValueError(f"unexpected staging schema: {payload.get('schema')!r}")
    messages = [StagingMessage.from_dict(d) for d in payload.get("messages", [])]
    raw_chats = payload.get("chats") or []
    chats = [c for c in raw_chats if isinstance(c, dict)]
    return messages, chats


def load_staging(path: Path) -> list[StagingMessage]:
    messages, _ = load_staging_bundle(path)
    return messages
