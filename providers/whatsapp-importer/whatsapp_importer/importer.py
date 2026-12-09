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

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from system.soil import get_soil
from system.soil.fact import generate_soil_uuid
from system.soil.relation import SystemRelation
from utils.scope import resolve_scope_ref

from .parse import CHAT_FILTERS
from .staging import advance_watermarks, heuristic_key, load_staging_bundle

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
        self._chat_scope_cache: dict[str, list[str] | None] = {}  # per-sync
        self._inrun_index: dict = {}  # per-sync (reset in sync); see sync()

    # ------------------------------------------------------------------ scope

    def _resolve_scope_uuid(self, ref: str) -> str | None:
        from system.core import get_core

        with get_core() as core:
            return resolve_scope_ref(core._conn, ref)

    def _resolve_chat_scopes(self, chat_jid: str) -> list[str] | None:
        """Look up a WhatsApp ConversationLog's current scopes in Core.

        Returns a list (possibly ``[]`` when explicitly triaged as
        unclassified/noise) when the chat entity exists and carries a
        ``scopes`` list; ``None`` otherwise (fall back to ``self.scope_ref``).
        """
        from system.core import get_core

        with get_core() as core:
            stored = core.entity.find_by_data(
                "ConversationLog",
                {"source": "whatsapp", "chat": chat_jid},
            )
        if not stored:
            return None
        data = stored.get("data")
        if isinstance(data, str):
            data = json.loads(data) if data else {}
        scopes = (data or {}).get("scopes")
        if isinstance(scopes, list):
            return list(scopes)
        return None

    def _chat_scopes_for(self, chat_jid: str) -> list[str] | None:
        if chat_jid not in self._chat_scope_cache:
            self._chat_scope_cache[chat_jid] = self._resolve_chat_scopes(chat_jid)
        return self._chat_scope_cache[chat_jid]

    def _scoped_metadata(self, base: dict, *, chat_jid: str | None = None) -> dict:
        """SG-7: provider-set metadata.scopes wins over the operator's
        default policy.

        When ``chat_jid`` is supplied (Message facts), inherit the chat's
        current ConversationLog scopes from Core (including explicit ``[]``
        for noise/unclassified chats); absent/undecided chats fall back to
        ``self.scope_ref`` (default ``"triage"``).
        """
        if not self.scope_ref:
            return base
        if chat_jid:
            chat_scopes = self._chat_scopes_for(chat_jid)
            if chat_scopes is not None:
                return {**base, "scopes": chat_scopes}
        if self.scope_ref in self._scope_cache:
            scope_uuid = self._scope_cache[self.scope_ref]
        else:
            scope_uuid = self._resolve_scope_uuid(self.scope_ref)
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
                # ATTACH_RE stubs (filename, pages) — the File↔Message
                # linking key: a drained download annotated with
                # annotations.wa_chat_jid = chat + a matching filename
                # links to the unique Message carrying that stub
                # (2026-12-02; the stubs were dropped before staging until
                # found by the attachment-slice mapper).
                "attachments": m.attachments or [],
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
            }, chat_jid=m.chat_jid),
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
        """{heuristic_key tuple: (uuid, content_hash, realized_at)} over LIVE
        drained WhatsApp Message facts, newest per key.

        list_items orders ``realized_at DESC`` and RETURNS SUPERSEDED
        facts — an unguarded last-wins build let a stale twin (older or
        already-superseded) overwrite the live hash for a shared key, and
        every later drain took the supersede path again, re-inserting the
        same message forever (live 2026-12-10: 60 excess live duplicates).
        Skip superseded; keep the max realized_at per key (order-proof).
        list-all at v1 volume; see module docstring for the projected-scan
        upgrade trigger."""
        index: dict = {}
        for fact in soil.list_items("Message", limit=10000):
            if getattr(fact, "superseded_by", None):
                continue
            meta = getattr(fact, "metadata", None) or {}
            if not isinstance(meta, dict) or meta.get("source") != "whatsapp":
                continue
            key = tuple(meta.get("heuristic_key") or [])
            if not key:
                continue
            realized = getattr(fact, "realized_at", "") or ""
            prev = index.get(key)
            if prev is None or realized >= prev[2]:
                index[key] = (getattr(fact, "uuid", None),
                              meta.get("content_hash"), realized)
        return index

    # ------------------------------------------------------------------ sync

    def sync(self, since=None):
        """Yield upserts + Message facts for every staged message. `since`
        is ignored: staging-file presence + the dedup index are the cursor.
        Staged files are acked (removed) on generator re-entry after commit
        (sessions-importer pattern — a commit failure leaves the file);
        the ack point also advances the per-chat drain watermarks from the
        bundle's ``drains`` records (ok=True only — a scrape that failed
        this tick stays a candidate for the next tick)."""
        soil = self._soil_factory()
        self._scope_cache = {}
        self._chat_scope_cache = {}
        # within-run dedup state: one sync can drain MULTIPLE staging
        # bundles, and the same message can appear in several of them.
        # The db index is rebuilt only at sync start, so a key yielded by
        # an earlier bundle of THIS run must be tracked here — otherwise
        # a later bundle re-inserts it (live 2026-12-10: 2 live twins from
        # one run). uuid fills in via create_relations post-commit.
        self._inrun_index: dict = {}
        chats: dict[str, dict] = {}
        new_chats: set[str] = set()  # chats that contributed ≥1 new fact
        pending: Path | None = None
        pending_drains: list[dict] = []

        with soil:
            existing = self._existing_index(soil)
            for path in sorted(self.staging_dir.glob("scan-*.json")):
                if pending is not None:
                    pending.unlink(missing_ok=True)  # ack: previous file committed
                    if pending_drains:
                        try:
                            advanced = advance_watermarks(
                                self.staging_dir, pending_drains, _now_iso())
                            if advanced:
                                logger.info("advanced %d drain watermark(s)", advanced)
                        except OSError as e:
                            # non-fatal: those chats re-drain next tick
                            # (dedup absorbs it) and the watermark file
                            # advances at the following ack
                            logger.warning("watermark advance failed: %s", e)
                    pending = None
                    pending_drains = []
                try:
                    messages, staged_chats, drains = load_staging_bundle(path)
                except (ValueError, OSError) as e:
                    logger.warning("skipping unreadable staging file %s: %s", path, e)
                    continue
                pending = path
                pending_drains = drains
                file_ts = path.stem.replace("scan-", "", 1)
                for c in staged_chats:
                    cid = (c.get("chat_jid") or c.get("chat_name") or "").strip()
                    if not cid or cid in CHAT_FILTERS:
                        continue
                    cname = (c.get("chat_name") or cid).strip()
                    ctype = c.get("chat_type") or "direct"
                    chats.setdefault(cid, {"chat_name": cname, "chat_type": ctype})
                    new_chats.add(cid)
                for m in messages:
                    if m.chat_jid and m.chat_jid not in CHAT_FILTERS:
                        existing_chat = chats.get(m.chat_jid)
                        if existing_chat is None:
                            chats[m.chat_jid] = {
                                "chat_name": m.chat_name,
                                "chat_type": m.chat_type,
                            }
                        elif existing_chat["chat_type"] == "direct" and m.chat_type != "direct":
                            existing_chat["chat_type"] = m.chat_type
                    key = tuple(heuristic_key(m))
                    # in-run state first: a key this run already yielded is
                    # newer than anything the db index saw at sync start
                    old = self._inrun_index.get(key) or existing.get(key)
                    if old is not None and old[1] == m.content_hash:
                        continue  # seen, unchanged
                    supersedes = old[0] if old is not None else None
                    self._inrun_index[key] = (None, m.content_hash)
                    yield self._message_fact(m, file_ts, supersedes)
                    if m.chat_jid and m.chat_jid not in CHAT_FILTERS:
                        new_chats.add(m.chat_jid)
            # chat entities for discovered chats + chats that contributed new facts
            # (a dedup-only tick without staged chats yields nothing — no entity churn)
            for chat_jid, c in chats.items():
                if chat_jid in new_chats:
                    yield self._chat_upsert(chat_jid, c["chat_name"], c["chat_type"])
            # File↔Message linking (whatsapp-attachment slice, 2026-12-02):
            # runs INSIDE the soil context after the last yield — the
            # runtime commits the final fact before the generator resumes
            # past it, so these inserts can never collide with a pending
            # fact commit (the sessions-importer backfill lesson).
            try:
                self._link_download_files(soil)
            except Exception as e:  # linking is best-effort; never fail the drain
                logger.warning("File↔Message linking failed: %s", e)
        # loop exhausted → the final file is acked on the NEXT sync's first
        # advance (the generator may end mid-file by design).

    def _link_download_files(self, soil) -> int:
        """File↔Message linking (whatsapp-attachment slice, 2026-12-02).

        Files downloaded from WhatsApp chats drain via the SESSIONS provider
        with ``metadata.annotations`` (armed by the scraper's download loop
        via the shell's annotate_next_download hook). Link each unlinked
        annotated File to the unique live Message fact in the same chat
        whose attachment stub carries the same filename
        (``File contained_by Message``, item→item — mirroring gmail's
        File→Email edge). Ambiguous filenames (the same file sent more than
        once in one chat) stay Message-unlinked — ``metadata.annotations``
        remains the precise query key. Idempotent: the NOT EXISTS probe +
        ``UNIQUE(kind, source, target)`` make reruns no-ops."""
        conn = soil._get_connection()
        chats = [r[0] for r in conn.execute(
            """SELECT DISTINCT json_extract(metadata, '$.annotations.wa_chat_jid')
               FROM item
               WHERE _type = 'File'
                 AND json_extract(metadata, '$.provider') = 'memogarden-sessions'
                 AND json_extract(metadata, '$.annotations.wa_chat_jid') IS NOT NULL
               LIMIT 200"""
        ).fetchall()]
        created = 0
        for chat in chats:
            files = conn.execute(
                """SELECT uuid,
                          json_extract(metadata, '$.annotations.filename') AS fn
                   FROM item
                   WHERE _type = 'File'
                     AND json_extract(metadata, '$.provider') = 'memogarden-sessions'
                     AND json_extract(metadata, '$.annotations.wa_chat_jid') = ?
                     AND NOT EXISTS (
                         SELECT 1 FROM system_relation r
                         WHERE r.kind = 'contained_by'
                           AND r.source = item.uuid
                           AND r.target_type = 'item')
                   LIMIT 500""", (chat,)).fetchall()
            for f in files:
                fn = f["fn"]
                if not fn:
                    continue
                msgs = conn.execute(
                    """SELECT uuid FROM item
                       WHERE _type = 'Message'
                         AND json_extract(metadata, '$.wa_chat_jid') = ?
                         AND superseded_by IS NULL
                         AND EXISTS (
                             SELECT 1 FROM json_each(json_extract(data, '$.attachments')) je
                             WHERE json_extract(je.value, '$.filename') = ?)
                         LIMIT 2""", (chat, fn)).fetchall()
                if len(msgs) != 1:
                    continue  # no stub match, or ambiguous — stay unlinked
                soil.create_relation(SystemRelation(
                    uuid=generate_soil_uuid(),
                    kind="contained_by",
                    source=f["uuid"],
                    source_type="item",
                    target=msgs[0]["uuid"],
                    target_type="item",
                    created_at=_now_iso(),
                    evidence=None,
                    metadata=None,
                ))
                created += 1
        if created:
            logger.info("linked %d downloaded File(s) → WhatsApp Message facts", created)
        return created

    def create_relations(self, fact) -> None:
        """Post-commit hook: mark the superseded predecessor. Called by the
        runtime for each committed fact. Also fills the in-run dedup index
        with the committed uuid (sync() can only placeholder it at yield
        time — the uuid exists after the runtime commits)."""
        meta = getattr(fact, "metadata", None)
        if isinstance(meta, dict) and meta.get("heuristic_key") \
                and getattr(fact, "uuid", None):
            self._inrun_index[tuple(meta["heuristic_key"])] = (
                fact.uuid, meta.get("content_hash"))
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
