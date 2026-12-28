"""Drain worker for the memogarden-sessions staging cache (RFC-013 §8).

The sessions daemon captures downloads and screenshots into per-session
staging dirs (<sessions_root>/<name>/{downloads,screenshots}) and appends
fact-shaped events (§12.1 control/lifecycle vocabulary + page_visited)
to events.jsonl. This provider drains BOTH:

- staged files -> gmail-parity File facts in MemoGarden's shared
  content-addressed store, then the staged copy is deleted. The cache is
  a STAGING AREA, not a residence: steady state is drained and
  near-empty (register D-3: zero local retention post-drain; undrained
  captures are never evicted).
- event lines -> SessionEvent facts (the §12.1 mirror incl. refusals,
  register C4) and PageVisit facts (per-navigation history, C3).

Drain semantics (register B2/B3/B6 + C3/C4):
- Presence-as-queue: a staged file present = pending; gone = drained.
- Ack-after-commit: a file is deleted only AFTER its fact is durably
  committed — deletion happens when the generator is re-entered for the
  next item (the runtime commits per yielded fact), or after the loop
  completes normally. A crash mid-run leaves the file staged; the
  content-hash dedup makes the retry a no-op fact-wise.
- At-least-once is harmless: `already_drained` checks (session, sha256)
  before yielding; events probe (session, seq, ts). Events are NOT
  watermarked (deviation from B4 noted in the register): legacy event
  files contain duplicate seq values across pre-fix daemon restarts, so
  the drain re-reads each file and probes every line — cheap at this
  scale, and exact for both legacy and new files.
- download_captured is FILTERED (D2): it folds into the File
  fact's metadata and never becomes its own fact.

Provenance (register C1/D2): the download_captured event carries
url/captured_at/downloaded_by/size/content_type; the drain folds it into
the File fact.s metadata. Files captured before provenance existed
(mtime-only) drain with captured_at from the file and url=None.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from system.soil import get_soil
from system.soil.fact import generate_soil_uuid
from system.soil.relation import SystemRelation
from utils.attachments import AttachmentStore
from utils.scope import resolve_scope_ref

logger = logging.getLogger(__name__)

# In-flight browser downloads — never drained.
PARTIAL_SUFFIXES = (".crdownload", ".part", ".tmp")

# Staged artifact dirs that drain, and their metadata.stream values.
STREAM_DIRS = (("downloads", "downloads"), ("screenshots", "screenshots"))

# D2: folded into File metadata — never mirrored as a fact.
EVENTS_SKIP = ("download_captured",)

# Save-page (terrarium, R3/R6): the shell's HTMLComplete save lands the
# main HTML in downloads/ and Chromium's resources in <picked-stem>_files/
# beside it — the stem excludes the extension and any ` (i)` unique-target
# suffix (shell save-planner.cjs planTarget). The sweep drains that bundle
# one level down (spec P3 §1) and its resources gain contained_by edges to
# the main File (P3 §3).
BUNDLE_SUFFIX = "_files"


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


# Relation-timestamp convention shared with the mbox/gmail importers.
_RELATION_EPOCH = datetime(2020, 1, 1, tzinfo=timezone.utc)


def _days_since_epoch() -> int:
    return (datetime.now(timezone.utc) - _RELATION_EPOCH).days


class SessionsImporter:
    """Provider contract: cls(config) + sync(since) -> yields fact dicts.

    ENTITY_UPSERTS: every session becomes a first-class Core `Session`
    entity (register C5), natural key (source, session, machine) —
    sessions are machine-bound (RFC-013 §9). Drained facts of that
    session gain relations to the entity (backfilled, covering facts
    drained before this slice): download Files `originated_from`
    (registry row 11, ruling 2026-12-10 — origin, not containment);
    everything else (SessionEvent, PageVisit, screenshot Files)
    `contained_by`.

    Config keys (registry config):
    - sessions_root: staging cache root (default: the daemon's default).
    - store_root:    content-addressed store (default: the shared
                     <data_dir>/attachments residence gmail uses).
    """

    ENTITY_UPSERTS = True

    def __init__(self, config: dict):
        config = config or {}
        self.root = Path(
            config.get("sessions_root")
            or Path.home() / ".local" / "share" / "memogarden" / "sessions"
        )
        self.store_root = Path(
            config.get("store_root")
            or Path.home() / ".local" / "share" / "memogarden" / "attachments"
        )
        self._soil_factory = get_soil  # tests swap this seam
        self._scope_cache: dict = {}  # per-sync (reset in sync)
        self._wa_chat_scope_cache: dict[str, list[str] | None] = {}  # per-sync

    # ------------------------------------------------------------------ sync

    def sync(self, since=None):
        """Yield facts for every staged artifact and every undrained
        event line (see module docstring). `since` is ignored:
        presence-as-queue + dedup probes are the cursor."""
        store = AttachmentStore(self.store_root)
        soil = self._soil_factory()
        self._scope_cache = {}
        self._wa_chat_scope_cache = {}
        pending: Path | None = None
        backfills: list[tuple[dict, str]] = []
        # Save-page containment intents (P3): (session, resource_sha256,
        # main_sha256) — collected during the walk (fresh AND deduped
        # resources), resolved and inserted in the post-loop lane below.
        edge_pairs: list[tuple[str, str, str]] = []
        # Visit-origin intents (FG-8, slice 6): (session, sha256,
        # page_url) of THIS run's FRESH save_page Files — resolved to the
        # earliest live PageVisit and inserted in the post-loop lane
        # below. Deduped re-drains append nothing.
        visit_intents: list[tuple[str, str, str]] = []

        with soil:
            for sdir in self._session_dirs():
                manifest = self._manifest(sdir)
                if manifest is None:
                    continue
                events, events_by_path = self._capture_events(sdir)
                for stream, sdir_path in self._stream_dirs(sdir):
                    for staged in self._staged_items(sdir_path):
                        if staged.name.endswith(PARTIAL_SUFFIXES):
                            continue
                        digest = self._sha256(staged)
                        staged_rel = staged.relative_to(sdir_path).as_posix()
                        edge = self._resource_edge(
                            manifest["name"], events, events_by_path,
                            staged_rel, digest)
                        if edge is not None:
                            edge_pairs.append(edge)
                        if self._already_drained(soil, manifest["name"], digest):
                            self._discard(staged)
                            continue
                        data = staged.read_bytes()
                        rel_path, store_digest = store.write(data, staged.name)
                        fact = self._fact(
                            manifest, staged, stream, events, events_by_path,
                            data=data, digest=store_digest, rel_path=rel_path,
                            staged_rel=staged_rel,
                        )
                        yield fact
                        # Resuming here means the runtime has committed the
                        # yielded fact: the PREVIOUS staged file is now
                        # redundant, and this one becomes the pending ack.
                        if pending is not None:
                            self._discard(pending)
                        pending = staged
                        # FG-8 (slice 6): a fresh save_page File gains an
                        # originated_from edge to the earliest live
                        # PageVisit of its page url. Fresh drains only —
                        # a deduped re-drain appends nothing (its edge
                        # minted at the original drain; no historical
                        # rescan). The actual probe+INSERT runs post-loop.
                        if (fact["metadata"].get("capture") == "save_page"
                                and fact["metadata"].get("url")):
                            visit_intents.append(
                                (manifest["name"], store_digest,
                                 fact["metadata"]["url"]))
                yield from self._drain_events(soil, manifest, sdir)
                # C5: the session becomes a Core entity; its drained facts
                # (this run's AND legacy) gain their relations — downloads
                # originated_from (ruling 2026-12-10), the rest contained_by.
                # The
                # upsert yield resumes only after the runtime committed it,
                # and every earlier yield of this session is committed by
                # then too — the backfill sees all of them.
                yield self._session_upsert(manifest)
                entity_uuid = self._session_entity_uuid(
                    manifest["name"], manifest.get("machine"))
                if entity_uuid:
                    backfills.append((manifest, entity_uuid))
                else:
                    logger.warning(
                        "Session entity for %s not found after upsert; "
                        "relations retried next run", manifest["name"])
            # Backfills run AFTER the last fact yield. A backfill INSERT on
            # THIS connection upgrades the deferred transaction to the
            # write lock, which stays held until the `with soil:` exits —
            # across every later yield. The runtime commits each yielded
            # fact on its OWN connection, so a run that backfilled one
            # session and then yielded another session's fact deadlocked on
            # `database is locked` (found live 2026-12-02 via the download
            # smoke; it never fired before only because backfills had been
            # no-ops for weeks). Post-loop the runtime has committed
            # everything it will, so the lock can collide with nothing; the
            # outer __exit__ commits the backfills.
            for bf_manifest, bf_entity in backfills:
                self._backfill_relations(soil, bf_manifest, bf_entity)
            # Save-page containment edges ride the SAME lane (R6, b99de98
            # deadlock lesson): relation INSERTs must never run inside the
            # yield loop — the write lock would stay held across later
            # yields. Post-loop the runtime has committed everything, so
            # both edge endpoints resolve by (session, sha256) probe —
            # this run's fresh facts AND facts deduped from earlier runs.
            for edge_session, resource_digest, main_digest in edge_pairs:
                self._backfill_containment(
                    soil, edge_session, resource_digest, main_digest)
            # Visit-origin edges ride the SAME lane (b99de98 deadlock
            # lesson): the resolve+INSERT runs only after the runtime has
            # committed this run's file facts AND the events' PageVisit
            # facts — both endpoint probes must see them, and the write
            # lock must collide with no later yield.
            self._backfill_visit_origins(soil, visit_intents)
        if pending is not None:
            # Normal completion: the last fact was committed before the
            # runtime asked for the item after it (StopIteration).
            self._discard(pending)

    def _drain_events(self, soil, manifest: dict, sdir: Path):
        """Mirror events.jsonl into SessionEvent / PageVisit facts.

        Re-read per run and probed per line (see module docstring) — no
        watermark, exact for legacy files whose seq values reset across
        pre-fix daemon restarts.

        Compaction (heal 2026-11-29, register B7): when EVERY parseable
        line is drained and the session is NOT open (no live appender),
        the file truncates to zero — otherwise the probe cost stays
        O(all history) per run forever. Seq continues from the manifest
        across truncation (the shell's log seq persists), so the
        (session, seq, ts) probe stays exact; a torn/malformed line never
        became a fact and doesn't block compaction. Open sessions never
        compact — the shell appends concurrently."""
        log = Path(sdir) / "events.jsonl"
        name = manifest["name"]
        if not log.is_file():
            return
        parseable = 0
        size_after_read = None
        try:
            with log.open() as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    event = rec.get("event")
                    seq, ts = rec.get("seq"), rec.get("ts")
                    if not event or seq is None or ts is None:
                        continue
                    parseable += 1
                    if event in EVENTS_SKIP:
                        continue
                    if self._event_drained(soil, name, seq, ts):
                        continue
                    if event == "page_visited":
                        yield self._visit_fact(manifest, rec)
                    else:
                        yield self._event_fact(manifest, rec)
            size_after_read = log.stat().st_size
        except OSError as e:
            logger.warning("could not read events for %s: %s", name, e)
        if size_after_read is not None and parseable and manifest.get("state") != "open":
            self._compact_events(log, manifest, size_after_read)

    def _compact_events(self, log: Path, manifest: dict, expected_size: int) -> None:
        """Truncate a fully-drained events log. Guards: nothing appended
        since our read (size match) and the session STILL not open
        (fresh manifest read — a rehydrate flips both signals and would
        otherwise lose its first events). The residual non-atomic window
        is accepted and documented (register B7): the probe stays exact,
        so the worst case is one fresh line lost in a sub-millisecond
        rehydrate-during-drain race."""
        try:
            if log.stat().st_size != expected_size:
                return
            fresh = self._manifest(log.parent)
            if not fresh or fresh.get("state") == "open":
                return
            with log.open("w"):
                pass
            logger.info("compacted fully-drained events log for %s",
                        manifest["name"])
        except OSError as e:
            logger.warning("could not compact events for %s: %s",
                           manifest["name"], e)

    # ------------------------------------------------------------- scope

    def _scope_uuid_for(self, manifest: dict) -> str | None:
        """manifest.scope → Scope uuid, cached per sync. None when the
        session carries no scope (facts drain policy-labeled)."""
        ref = manifest.get("scope")
        if not ref:
            return None
        if ref not in self._scope_cache:
            self._scope_cache[ref] = self._resolve_scope_uuid(ref)
        return self._scope_cache[ref]

    def _resolve_scope_uuid(self, ref: str) -> str | None:
        """Resolve a session's scope ref via the SHARED grammar
        (utils.scope.resolve_scope_ref — one grammar for the api runtime's
        policy path and this lane; heal 2026-11-29 removed the verbatim
        mirror). Unknown → None + warning: the facts fall to the
        operator's policy (triage default) — visible failure beats silent
        mislabeling. A resolved-but-ungranted scope instead fails the run
        loudly at write time (RFC-011 §4.5 enforcement): the sessions
        trigger key must hold a grant for any scope sessions may begin
        in."""
        from system.core import get_core

        with get_core() as core:
            uuid_val = resolve_scope_ref(core._conn, ref)
        if uuid_val is None:
            logger.warning(
                "session scope %r unresolved — facts drain policy-labeled "
                "(triage default); fix the name or provision the scope", ref,
            )
        return uuid_val

    def _resolve_wa_chat_scopes(self, chat_jid: str) -> list[str] | None:
        """Look up a WhatsApp ConversationLog's current scopes in Core.

        Returns a list (possibly ``[]`` when explicitly triaged as
        unclassified/noise) when the chat entity exists and carries a
        ``scopes`` list; ``None`` otherwise (fall back to ``manifest.scope``
        / policy).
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

    def _wa_chat_scopes_for(self, chat_jid: str) -> list[str] | None:
        if chat_jid not in self._wa_chat_scope_cache:
            self._wa_chat_scope_cache[chat_jid] = self._resolve_wa_chat_scopes(chat_jid)
        return self._wa_chat_scope_cache[chat_jid]

    def _scoped_metadata(self, manifest: dict, base: dict) -> dict:
        """SG-7: provider-set metadata.scopes wins over the operator's
        scope policy.

        Precedence:
        1. WhatsApp chat scope inheritance: if ``base["annotations"]["wa_chat_jid"]``
           resolves to a Core ``ConversationLog`` with a ``scopes`` list
           (including explicit ``[]``), inherit those scopes verbatim (overriding
           the shared ``whatsapp`` session's ``manifest.scope = "triage"``).
        2. ``manifest.scope`` (begin --scope / terrarium scope).
        3. Absent / unresolved → untouched (framework scope policy applies).
        """
        annotations = base.get("annotations")
        wa_chat = annotations.get("wa_chat_jid") if isinstance(annotations, dict) else None
        if isinstance(wa_chat, str) and wa_chat.strip():
            chat_scopes = self._wa_chat_scopes_for(wa_chat.strip())
            if chat_scopes is not None:
                return {**base, "scopes": chat_scopes}
        scope_uuid = self._scope_uuid_for(manifest)
        if scope_uuid:
            return {**base, "scopes": [scope_uuid]}
        return base

    def _event_fact(self, manifest: dict, rec: dict) -> dict:
        """§12.1 control/lifecycle mirror (register C4): one SessionEvent
        fact kind, the envelope as data (event = discriminator), actor
        mapped server-side later via RFC-010 entities."""
        return {
            "type": "SessionEvent",
            "canonical_at": _iso(rec["ts"]),
            "data": rec,
            "metadata": self._scoped_metadata(manifest, {
                "provider": "memogarden-sessions",
                "source": "browser_session",
                "stream": "events",
                "session": manifest["name"],
                "machine": manifest.get("machine"),
                "actor": rec.get("actor"),
                "drained_at": _iso(time.time()),
            }),
        }

    def _visit_fact(self, manifest: dict, rec: dict) -> dict:
        """Per-navigation history (register C3): generically shaped
        PageVisit (url/title/ts + metadata.source discipline) so other
        sources (e.g. readly reads) can subsume the kind later.

        webNavigation-shape enrichment (shell 2026-12-01), drained when
        present, omitted otherwise (facts stay minimal — legacy events
        drain unchanged):
        - in_page: SPA transition (did-navigate-in-page, not a fresh load)
        - dom_ready_ms: ms from nav commit to DOM-ready
        - frame_hosts / frame_hosts_total: distinct cross-origin subframe
          hosts the visit pulled in (capped list, truthful total)"""
        visited_at = rec.get("visited_at") or _iso(rec["ts"])
        data = {
            "url": rec.get("url"),
            "title": rec.get("title"),
            "visited_at": visited_at,
            "seq": rec.get("seq"),
            "ts": rec.get("ts"),
            "actor": rec.get("actor"),
        }
        for key in ("in_page", "dom_ready_ms", "frame_hosts", "frame_hosts_total"):
            if rec.get(key) is not None:
                data[key] = rec[key]
        return {
            "type": "PageVisit",
            "canonical_at": visited_at,
            "data": data,
            "metadata": self._scoped_metadata(manifest, {
                "provider": "memogarden-sessions",
                "source": "browser_session",
                "stream": "history",
                "session": manifest["name"],
                "machine": manifest.get("machine"),
                "account": manifest["name"],
                "drained_at": _iso(time.time()),
            }),
        }

    @staticmethod
    def _event_drained(soil, session: str, seq, ts) -> bool:
        """(session, seq, ts) probe — ts disambiguates legacy files where
        seq reset across daemon restarts (B3, legacy-safe)."""
        row = soil._get_connection().execute(
            """SELECT 1 FROM item
               WHERE _type IN ('SessionEvent', 'PageVisit')
                 AND json_extract(metadata, '$.session') = ?
                 AND json_extract(data, '$.seq') = ?
                 AND json_extract(data, '$.ts') = ?
               LIMIT 1""",
            (session, seq, ts),
        ).fetchone()
        return row is not None

    # ------------------------------------------------------------- C5 entity

    SESSION_KEY = {"source": "memogarden-sessions"}

    @classmethod
    def _session_etag(cls, manifest: dict) -> str:
        """Manifest-derived etag: any manifest change (state transition,
        reopen) makes the upsert an update; unchanged manifests noop."""
        import hashlib

        payload = json.dumps(manifest, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def _session_upsert(self, manifest: dict) -> dict:
        """C5: the Session as a Core entity — mutable snapshot of the
        manifest, machine-bound natural key. Scope: entities ride the
        session_entity stream (null-scope policy rule; entities are
        config, not content)."""
        name = manifest["name"]
        machine = manifest.get("machine")
        raw_label = manifest.get("label")
        display_label = (
            raw_label.strip()
            if isinstance(raw_label, str) and raw_label.strip()
            else name
        )
        data = {
            "source": "memogarden-sessions",
            "session": name,
            "machine": machine,
            "label": display_label,
            "title": display_label,  # searchable like other entities
            "created_at": manifest.get("created_at"),
            "state": manifest.get("state"),
            "last_opened_at": manifest.get("last_opened_at"),
            "culled_at": manifest.get("culled_at"),
            # begin --task/--scope stamps (config record — NOT data.scopes:
            # the entity itself stays null-scoped, session_entity rule;
            # the scope label is what the FACTS were stamped with).
            "scope": manifest.get("scope"),
            "task": manifest.get("task"),
            "etag": self._session_etag(manifest),
        }
        return {
            "op": "upsert_entity",
            "type": "Session",
            "key": {"source": "memogarden-sessions",
                    "session": name, "machine": machine},
            "data": data,
            "metadata": {
                "provider": "memogarden-sessions",
                "stream": "session_entity",
            },
        }

    def _session_entity_uuid(self, name: str, machine) -> str | None:
        """Natural-key lookup for the freshly upserted Session entity.
        Own Core connection — the runtime's is internal (RFC-014 §3.2)."""
        from system.core import get_core

        with get_core() as core:
            stored = core.entity.find_by_data(
                "Session",
                {"source": "memogarden-sessions",
                 "session": name, "machine": machine},
            )
            return stored["uuid"] if stored else None

    def _backfill_relations(self, soil, manifest: dict, entity_uuid: str):
        """Relation backfill: every drained fact of this session -> the
        Session entity. Covers this run's facts AND everything drained
        before this slice (backfill mandate, register C5).

        Kind split (operator ruling 2026-12-10, relations.md row 11):
        downloads are ORIGIN, not containment — a File with
        metadata.stream='downloads' gets `originated_from` (it came into
        existence through actions that originated from the session; the
        attachment-in-email containment test deliberately fails); the
        session's own diary — SessionEvent, PageVisit and screenshot
        Files — stays `contained_by`.

        UNIQUE(kind, source, target) + the NOT EXISTS probe make reruns
        no-ops. The probe checks the CORRESPONDING kind per row: a
        download File already holding originated_from is never re-linked
        contained_by, and vice versa.

        The scan is typed: this importer only writes File, SessionEvent
        and PageVisit facts, and `json_extract(metadata, …)` alone forces a
        read of every item row's metadata — past every email body. The
        type filter lets it use the item type index (measured on the
        production corpus: a full scan at ~1.4 s became ~0.2 s, and it ran
        twice an hour, reading ~1.25 GB of the database into page cache).
        """
        session = manifest["name"]
        rows = soil._get_connection().execute(
            """SELECT uuid,
                      CASE WHEN item._type = 'File'
                            AND json_extract(item.metadata,
                                             '$.stream') = 'downloads'
                           THEN 'originated_from'
                           ELSE 'contained_by'
                      END AS rel_kind
               FROM item
               WHERE _type IN ('File', 'SessionEvent', 'PageVisit')
                 AND json_extract(metadata, '$.session') = ?
                 AND json_extract(metadata, '$.provider') = 'memogarden-sessions'
                 AND NOT EXISTS (
                     SELECT 1 FROM system_relation r
                     WHERE r.kind =
                             (CASE WHEN item._type = 'File'
                                    AND json_extract(item.metadata,
                                                     '$.stream') = 'downloads'
                                   THEN 'originated_from'
                                   ELSE 'contained_by'
                              END)
                       AND r.source = item.uuid
                       AND r.target = ?)
               LIMIT 5000""",
            (session, entity_uuid),
        ).fetchall()
        if not rows:
            return
        created = 0
        originated = 0
        for row in rows:
            relation = SystemRelation(
                uuid=generate_soil_uuid(),
                kind=row["rel_kind"],
                source=row["uuid"],
                source_type="item",
                target=entity_uuid,
                target_type="entity",
                created_at=_days_since_epoch(),
                evidence=None,
                metadata=None,
            )
            soil.create_relation(relation)
            created += 1
            if row["rel_kind"] == "originated_from":
                originated += 1
        logger.info(
            "backfilled %d relations -> Session %s "
            "(originated_from: %d, contained_by: %d)",
            created, session, originated, created - originated)

    def create_relations(self, fact):
        """Contract hook — unused: relations are backfilled per session in
        sync() (covers legacy facts, which the per-fact hook cannot)."""
        return []

    # --------------------------------------------------------------- helpers

    def _session_dirs(self) -> list[Path]:
        if not self.root.exists():
            return []
        return [d for d in sorted(self.root.iterdir())
                if (d / "session.json").is_file()]

    @staticmethod
    def _manifest(sdir: Path) -> dict | None:
        try:
            manifest = json.loads((sdir / "session.json").read_text())
        except (OSError, ValueError):
            logger.warning("unreadable manifest in %s; skipping", sdir)
            return None
        if not manifest.get("name"):
            return None
        return manifest

    @staticmethod
    def _stream_dirs(sdir: Path):
        for dirname, stream in STREAM_DIRS:
            path = sdir / dirname
            if path.is_dir():
                yield stream, path

    @staticmethod
    def _staged_items(sdir_path: Path):
        """Every drainable staged file under a stream dir, deterministic
        (sorted at every level; a bundle's files walk depth-first in
        name order).

        Spec P3 §1 (R6): a staged DIRECTORY — the save-page
        `<stem>_files/` resources bundle — is swept for FILES as staged
        items of the SAME stream (today `staged.is_file()` skipped it,
        so HTMLComplete resources were never drained, never acked, and
        lingered until cull). The walk recurses through nested subdirs
        (Chromium nests for some sites) but subdirs are never new
        stream dirs — only regular files yield."""
        for entry in sorted(sdir_path.iterdir()):
            if entry.is_dir():
                yield from sorted(p for p in entry.rglob("*") if p.is_file())
            elif entry.is_file():
                yield entry

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def _capture_events(sdir: Path) -> tuple[dict[str, dict], dict[str, dict]]:
        """filename -> latest download_captured event (provenance source),
        plus path -> latest event for save-page resources: their `path`
        (downloads-relative, shell P1 contract) disambiguates same-basename
        files across nested bundle subdirs."""
        log = sdir / "events.jsonl"
        out: dict[str, dict] = {}
        by_path: dict[str, dict] = {}
        if not log.is_file():
            return out, by_path
        try:
            with log.open() as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if rec.get("event") == "download_captured" and rec.get("filename"):
                        out[rec["filename"]] = rec
                        if rec.get("path"):
                            by_path[rec["path"]] = rec
        except OSError:
            pass
        return out, by_path

    @staticmethod
    def _file_uuid(soil, session: str, digest: str) -> str | None:
        """The drained File fact's uuid for (session, sha256) — the
        drain's natural-key probe (`_already_drained` reads it the same
        way)."""
        row = soil._get_connection().execute(
            """SELECT uuid FROM item
               WHERE _type = 'File'
                 AND json_extract(metadata, '$.session') = ?
                 AND json_extract(data, '$.sha256') = ?
               LIMIT 1""",
            (session, digest),
        ).fetchone()
        return row["uuid"] if row else None

    @classmethod
    def _already_drained(cls, soil, session: str, digest: str) -> bool:
        """(session, sha256) instance already extracted? (register B3 —
        makes at-least-once replay harmless.)"""
        return cls._file_uuid(soil, session, digest) is not None

    # --------------------------------------------------- save-page (P3)

    @classmethod
    def _resource_edge(
        cls, session: str, events: dict[str, dict],
        events_by_path: dict[str, dict], staged_rel: str, digest: str,
    ) -> tuple[str, str, str] | None:
        """The containment intent for a staged save-page resource:
        (session, resource_sha256, main_sha256) — or None for everything
        that is not a save-page bundle resource.

        Collected BEFORE the dedupe probe (R6 interplay): a byte-identical
        resource mints no new fact, but the edge from the EXISTING fact's
        uuid to the (possibly new) main must still be written — both
        endpoints resolve by the same (session, sha256) probe in the
        post-loop lane."""
        main = cls._resource_main_event(events, events_by_path, staged_rel)
        if main is None:
            return None
        main_sha = main.get("sha256")
        if not main_sha:
            logger.warning(
                "save_page main event for %s carries no sha256; "
                "containment edge skipped", staged_rel)
            return None
        return (session, digest, main_sha)

    @staticmethod
    def _resource_main_event(
        events: dict[str, dict], events_by_path: dict[str, dict],
        staged_rel: str,
    ) -> dict | None:
        """The save-page main event a staged resource file belongs to.

        Join key (pinned, spec P3 §3): the resource event — matched by
        the staged file's downloads-relative path — must gate on
        capture='save_page' + mode='html+assets' and carry a `path`
        whose first component is the bundle dir `<stem>_files`; the main
        is the gated, path-less event whose filename stem equals that
        stem. Fallback correlation: the shared page url (every event of
        one save carries it). None otherwise — plain downloads and the
        main's own file never match."""
        event = events_by_path.get(staged_rel)
        if not event:
            return None
        if (event.get("capture") != "save_page"
                or event.get("mode") != "html+assets"):
            return None
        rel_parts = str(event.get("path", "")).split("/")
        if len(rel_parts) < 2 or not rel_parts[0].endswith(BUNDLE_SUFFIX):
            logger.warning(
                "save_page resource with unusable path %r; no containment "
                "edge", event.get("path"))
            return None
        stem = rel_parts[0][:-len(BUNDLE_SUFFIX)]
        mains = [
            rec for filename, rec in sorted(events.items())
            if (rec is not event
                and rec.get("capture") == "save_page"
                and rec.get("mode") == "html+assets"
                and not rec.get("path"))
        ]
        for candidate in mains:
            if Path(candidate["filename"]).stem == stem:
                return candidate
        for candidate in mains:  # fallback: the page url both events share
            if candidate.get("url") and candidate.get("url") == event.get("url"):
                return candidate
        return None

    @staticmethod
    def _backfill_containment(
        soil, session: str, resource_digest: str, main_digest: str,
    ) -> None:
        """One save-page containment edge: resource File `contained_by`
        main HTML File (relations.md row 3 — item → item, passive-by,
        inherits; NO new relation kind, NO schema change, R6).

        Both endpoints resolve by the drain's natural key (session,
        sha256): a deduped resource (no new fact this run) still edges
        from the EXISTING fact, and a main drained in an earlier run
        resolves to its existing fact. UNIQUE(kind, source, target) +
        the NOT EXISTS probe make reruns no-ops. Runs in the post-loop
        lane (b99de98 deadlock lesson — see sync())."""
        conn = soil._get_connection()
        resource_uuid = SessionsImporter._file_uuid(soil, session,
                                                    resource_digest)
        main_uuid = SessionsImporter._file_uuid(soil, session, main_digest)
        if not resource_uuid or not main_uuid:
            logger.warning(
                "containment edge unresolved for session %s "
                "(resource %s…, main %s…); retried next run",
                session, resource_digest[:12], main_digest[:12])
            return
        if resource_uuid == main_uuid:  # paranoia: never self-contain
            return
        held = conn.execute(
            """SELECT 1 FROM system_relation
               WHERE kind = 'contained_by'
                 AND source = ? AND target = ? LIMIT 1""",
            (resource_uuid, main_uuid),
        ).fetchone()
        if held is not None:
            return
        soil.create_relation(SystemRelation(
            uuid=generate_soil_uuid(),
            kind="contained_by",
            source=resource_uuid,
            source_type="item",
            target=main_uuid,
            target_type="item",
            created_at=_days_since_epoch(),
            evidence=None,
            metadata=None,
        ))

    # -------------------------------------------------- visit origins (FG-8)

    def _backfill_visit_origins(
        self, soil, intents: list[tuple[str, str, str]],
    ) -> None:
        """save_page Files -> the earliest live PageVisit of their page
        url, `originated_from` (registry row 11 — item → item is legal;
        the muse File→PageVisit precedent minted these by hand —
        scripts/mint_savepage_provenance_20261217.py — slice 6 automates
        the pairing at import time).

        Scope: THIS run's fresh save_page Files only (intents collected
        during the walk) — no historical rescan; dedupe makes re-drains
        mint nothing new. Target resolution (muse convention preserved):
        among LIVE (`superseded_by IS NULL`) PageVisit facts of the
        session, the page url matched under trailing-slash normalization
        (`rstrip('/')` both sides; scheme/host/path otherwise exact),
        earliest by (visited_at, seq) wins — a legal target may predate
        the batch (restore-replay accepted by the mint lanes; not solved
        here). No live visit → skipped with ONE aggregated warning
        (ordinary downloads keep File→Session only).

        UNIQUE(kind, source, target) + the same NOT EXISTS probe pattern
        as the containment lane make reruns no-ops. Runs in the
        post-loop lane (b99de98 deadlock lesson — see sync())."""
        conn = soil._get_connection()
        minted = 0
        unresolved = 0
        for session, digest, page_url in intents:
            file_uuid = SessionsImporter._file_uuid(soil, session, digest)
            if file_uuid is None:
                unresolved += 1
                continue
            visit = conn.execute(
                """SELECT uuid FROM item
                   WHERE _type = 'PageVisit'
                     AND superseded_by IS NULL
                     AND json_extract(metadata, '$.session') = ?
                     AND json_extract(metadata, '$.provider')
                         = 'memogarden-sessions'
                     AND rtrim(json_extract(data, '$.url'), '/')
                         = rtrim(?, '/')
                   ORDER BY json_extract(data, '$.visited_at') ASC,
                            json_extract(data, '$.seq') ASC
                   LIMIT 1""",
                (session, page_url),
            ).fetchone()
            if visit is None:
                unresolved += 1
                continue
            held = conn.execute(
                """SELECT 1 FROM system_relation
                   WHERE kind = 'originated_from'
                     AND source = ? AND target = ? LIMIT 1""",
                (file_uuid, visit["uuid"]),
            ).fetchone()
            if held is not None:
                continue
            soil.create_relation(SystemRelation(
                uuid=generate_soil_uuid(),
                kind="originated_from",
                source=file_uuid,
                source_type="item",
                target=visit["uuid"],
                target_type="item",
                created_at=_days_since_epoch(),
                evidence=None,
                metadata=None,
            ))
            minted += 1
        if unresolved:
            logger.warning(
                "%d save_page File(s) resolved no live PageVisit for "
                "their page url; visit-origin edge skipped "
                "(no historical rescan)", unresolved)
        if minted:
            logger.info(
                "minted %d originated_from edge(s) File -> PageVisit "
                "(save_page provenance)", minted)

    def _fact(
        self, manifest: dict, staged: Path, stream: str,
        events: dict[str, dict], events_by_path: dict[str, dict],
        *, data: bytes, digest: str, rel_path: str,
        staged_rel: str | None = None,
    ) -> dict:
        name = manifest["name"]
        # Match key (pinned, spec P3 §2): a save-page resource event is
        # found by the staged file's downloads-relative path when the
        # event carries one (`path`, shell P1 contract) — that
        # disambiguates same-basename files across nested bundle
        # subdirs; the basename fallback covers mains, plain downloads
        # and path-less events.
        event = None
        if staged_rel is not None:
            event = events_by_path.get(staged_rel)
        if event is None:
            event = events.get(staged.name)
        captured_at = (event or {}).get("captured_at") or _iso(staged.stat().st_mtime)
        now = _iso(time.time())
        mime = (event or {}).get("content_type") or _guess_mime(staged.name)
        meta = {
            "provider": "memogarden-sessions",
            "source": "browser_session",
            "stream": stream,
            "session": name,
            "machine": manifest.get("machine"),
            # RFC-012 attribution: the session IS the account handle;
            # scope rules and triage relabels key on this.
            "account": name,
            "url": (event or {}).get("url"),
            # the daemon's _save_download emits actor= (custody.cjs) —
            # the drain read only downloaded_by= and stamped every
            # downloaded_by 'unknown' (flagged by slice-1's renderer, fixed
            # at the drain side 2026-11-30); actor fallback keeps both
            # field generations draining correctly.
            "downloaded_by": (event or {}).get("downloaded_by")
            or (event or {}).get("actor") or "unknown",
            "captured_at": captured_at,
            "storage_root": str(self.store_root),
            "drained_at": now,
        }
        # 2026-12-02 custody parity: the shell's download_captured carries
        # richer provenance (engine mime, redirect chain, etag, initiator
        # origin for blob: attribution, host page context, tab) — forward
        # each when present; legacy events simply lack the keys.
        # `annotations` (whatsapp-attachment slice) is the pre-arm context
        # object (wa_chat_jid/wa_message_id/…) a scraper armed before
        # clicking a download button — forwarded as a nested object so
        # Message↔File linking can key on it.
        # `capture`/`mode` (save-page, R4) stamp the writer variant;
        # `path` (resources only) is the bundle-relative location — the
        # page url is already in `url` above (R4: no per-resource URL).
        for key in ("url_chain", "mime", "etag", "initiator_origin",
                    "page_url", "page_title", "tab", "annotations",
                    "capture", "mode", "path"):
            value = (event or {}).get(key)
            if value is not None:
                meta[key] = value
        return {
            "type": "File",
            "canonical_at": captured_at,
            "data": {
                "filename": staged.name,
                "mime_type": mime,
                "size": len(data),
                "sha256": digest,
                "title": staged.name,  # searchable like other facts
                "content_path": rel_path,
            },
            "metadata": self._scoped_metadata(manifest, meta),
        }

    @staticmethod
    def _discard(staged: Path) -> None:
        """Delete a drained staged file; prune emptied parent dirs.
        Register F2: zero local retention post-drain.

        The prune cascades while parents are empty: a save-page bundle's
        nested subdirs empty innermost-first, then the `<stem>_files/`
        bundle dir, then the stream dir itself (flat drains already
        pruned downloads/). It stops at the session dir, which always
        holds session.json (drain precondition) — and at any dir still
        holding undrained files, so nothing undrained is ever touched."""
        try:
            staged.unlink(missing_ok=True)
            parent = staged.parent
            while parent.is_dir() and not any(parent.iterdir()):
                emptied = parent
                parent.rmdir()
                parent = emptied.parent
        except OSError as e:
            logger.warning("could not remove drained staging file %s: %s",
                           staged, e)


def _guess_mime(filename: str) -> str:
    import mimetypes

    return mimetypes.guess_type(filename)[0] or "application/octet-stream"
