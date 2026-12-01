"""whatsapp_importer.importer — the in-server half (RFC-016 §4/§10).

Drains whatsapp staging (``whatsapp.stage.v1``, written by the off-server
scraper) into Message facts + ConversationLog entity upserts. Scope:
``triage`` (SG-7 provider-wins). This module never drives a browser and
never imports api code (SG-9).

Dedup + supersede (operator ruling 2026-11-30): messages are recorded
first-seen frozen; the dedup key is the v1 heuristic
``(chat, sender, ts, body-prefix)`` carried in ``metadata.heuristic_key``
plus ``content_hash``. Same key + same hash → skip; same key + different
hash → a new Message fact is yielded with ``metadata.supersedes`` set and
``create_relations`` marks the old fact superseded via the sanctioned
``Soil.mark_superseded`` (immutable memory preserved; views collapse).
v2 (sessions#2 query verb wiring) swaps the key for ``native_id`` — the
swap is local to the key construction.

Scale note: the dedup probe uses ``Soil.list_items("Message")`` filtered
in Python — fine at v1 volume, but the mbox-importer lesson (projected
scans, never list-all) applies once WhatsApp volume grows; upgrade to a
projected metadata scan before the corpus reaches thousands.

Agent upserts are deferred to the v2 JID upgrade: v1 ``sender_jid`` is
null, so the Agent natural key would be a display name (weak identity).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from system.soil import get_soil
from utils.scope import resolve_scope_ref

from .staging import heuristic_key, load_staging

logger = logging.getLogger(__name__)

# staging kind -> Message.message_type enum (text/image/file/system/emoji);
# the untruncated truth rides metadata.kind.
KIND_MAP = {
    "text": "text",
    "image": "image",
    "file": "file",
    "audio": "file",
    "sticker": "image",
    "location": "system",
    "system": "system",
    "tombstone": "system",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WhatsappImporter:
    """Provider contract: cls(config) + sync(since) -> yields fact dicts.

    Config keys (registry config):
    - staging_dir: the scraper's staging root.
    - scope:       scope label stamped on every drained fact
                   (default "triage", RFC-016 §2).
    """

    ENTITY_UPSERTS = True

    def __init__(self, config: dict):
        config = config or {}
        self.staging_dir = Path(
            config.get("staging_dir")
            or Path.home() / ".local" / "share" / "memogarden" / "whatsapp-staging"
        )
        # scope label stamped on drained facts; explicit None disables
        # stamping (tests), default "triage" (RFC-016 §2).
        self.scope_ref = config.get("scope", "triage")
        self._soil_factory = get_soil  # tests swap this seam
        self._scope_cache: dict = {}  # per-sync (reset in sync)

    # ------------------------------------------------------------------ scope

    def _scoped_metadata(self, base: dict) -> dict:
        """SG-7: provider-set metadata.scopes wins over the operator's
        default policy. Unresolved ref → untouched metadata (the scope
        machinery logs it; the facts stay in the ordinary triage flow)."""
        if not self.scope_ref:
            return base
        if self.scope_ref in self._scope_cache:
            scope_uuid = self._scope_cache[self.scope_ref]
        else:
            from system.core import get_core

            with get_core() as core:
                scope_uuid = resolve_scope_ref(core._conn, self.scope_ref)
            self._scope_cache[self.scope_ref] = scope_uuid
        if not scope_uuid:
            return base
        return {**base, "scopes": [scope_uuid]}

    # ------------------------------------------------------------------ facts

    def _message_fact(self, m, scanned_at: str, supersedes: str | None) -> dict:
        kind = m.kind or "text"
        return {
            "type": "Message",
            "data": {
                "native_id": m.native_id,  # null in v1; the v2 dedup key
                "sender": m.sender_name or m.sender_jid or "unknown",
                "recipient": None,
                "channel": m.chat_jid,
                "message_type": KIND_MAP.get(kind, "text" if m.body else "system"),
                "in_reply_to": None,  # v2: native-id resolution (RFC-016 §10.2)
                "subject": None,
                "fragments": [],
                "content_type": "text/plain",
                "body": m.body,
                "sent_at": m.ts,  # as-shown string; tz-less by source
                "edited": m.edited,
                "quote_preview": m.quote_preview,
            },
            "metadata": self._scoped_metadata({
                "source": "whatsapp",
                "provider": "whatsapp-importer",
                "lane": "web",
                "wa_chat_jid": m.chat_jid,
                "wa_sender_jid": m.sender_jid,
                "kind": kind,
                "reactions": m.reactions,
                "tombstone_of": m.tombstone_of,
                "reply_to_native_id": m.reply_to_native_id,
                "content_hash": m.content_hash,
                "heuristic_key": list(heuristic_key(m)),
                "scanned_at": scanned_at,
                **({"supersedes": supersedes} if supersedes else {}),
            }),
        }

    def _chat_upsert(self, chat_jid: str, chat_name: str, chat_type: str) -> dict:
        return {
            "op": "upsert_entity",
            "type": "ConversationLog",
            "key": {"source": "whatsapp", "chat": chat_jid},
            "data": {
                # natural-key fields live IN data (runtime convention —
                # find_by_data queries data; first run failed without them)
                "source": "whatsapp",
                "chat": chat_jid,
                "parent_uuid": None,
                "items": [],  # RFC-016 §10.2: association rides channel; items deferred
                "chat_type": chat_type,
                "title": chat_name,
            },
            "metadata": self._scoped_metadata({
                "provider": "whatsapp-importer",
                "stream": "chat_entity",
            }),
        }

    # ------------------------------------------------------------------ dedup

    def _existing_index(self, soil) -> dict:
        """{heuristic_key tuple: (uuid, content_hash)} over drained WhatsApp
        Message facts. list-all at v1 volume; see module docstring for the
        projected-scan upgrade trigger."""
        index: dict = {}
        for fact in soil.list_items("Message", limit=10000):
            meta = getattr(fact, "metadata", None) or {}
            if not isinstance(meta, dict) or meta.get("source") != "whatsapp":
                continue
            key = tuple(meta.get("heuristic_key") or [])
            if key:
                index[key] = (getattr(fact, "uuid", None), meta.get("content_hash"))
        return index

    # ------------------------------------------------------------------ sync

    def sync(self, since=None):
        """Yield upserts + Message facts for every staged message. `since`
        is ignored: staging-file presence + the dedup index are the cursor.
        Staged files are acked (removed) on generator re-entry after commit
        (sessions-importer pattern — a commit failure leaves the file)."""
        soil = self._soil_factory()
        self._scope_cache = {}
        chats: dict[str, dict] = {}
        new_chats: set[str] = set()  # chats that contributed ≥1 new fact
        pending: Path | None = None

        with soil:
            existing = self._existing_index(soil)
            for path in sorted(self.staging_dir.glob("scan-*.json")):
                if pending is not None:
                    pending.unlink(missing_ok=True)  # ack: previous file committed
                    pending = None
                try:
                    messages = load_staging(path)
                except (ValueError, OSError) as e:
                    logger.warning("skipping unreadable staging file %s: %s", path, e)
                    continue
                pending = path
                file_ts = path.stem.replace("scan-", "", 1)
                for m in messages:
                    chats.setdefault(
                        m.chat_jid,
                        {"chat_name": m.chat_name, "chat_type": m.chat_type},
                    )
                    key = tuple(heuristic_key(m))
                    old = existing.get(key)
                    if old is not None and old[1] == m.content_hash:
                        continue  # seen, unchanged
                    supersedes = old[0] if old is not None else None
                    yield self._message_fact(m, file_ts, supersedes)
                    new_chats.add(m.chat_jid)
                    if old is not None:
                        existing[key] = (old[0], m.content_hash)  # hash advanced
            # chat entities for chats that contributed new facts this sync
            # (a dedup-only tick yields nothing — no entity churn)
            for chat_jid in new_chats:
                c = chats[chat_jid]
                yield self._chat_upsert(chat_jid, c["chat_name"], c["chat_type"])
        # loop exhausted → the final file is acked on the NEXT sync's first
        # advance (the generator may end mid-file by design).

    def create_relations(self, fact) -> None:
        """Post-commit hook: mark the superseded predecessor. Called by the
        runtime for each committed fact."""
        meta = getattr(fact, "metadata", None)
        if isinstance(meta, dict):
            supersedes = meta.get("supersedes")
        elif isinstance(meta, str):
            supersedes = None
        else:
            supersedes = None
        if not supersedes:
            return
        uuid = getattr(fact, "uuid", None)
        if not uuid:
            logger.warning("supersedes set but fact has no uuid — skipping")
            return
        with self._soil_factory() as soil:
            soil.mark_superseded(supersedes, uuid, _now_iso())
            logger.info("marked %s superseded by %s", supersedes, uuid)
