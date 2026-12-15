"""TadaProvider — tada's drain as a registered Provider Protocol
implementation (PRD Provider Plugin Interface; RFC-005 registry entry
`tada`), running BOTH lanes:

- The FACT lane: the snapshot day-walk. The provider's cursor is the last
  fully-ingested local day (tada-sync-state.json) — provider-managed, so
  the runtime's `since` timestamp is accepted but ignored (sync is
  day-keyed, not timestamp-keyed). Today's snapshot is still mutating, so
  the walk stops at yesterday; a day with no snapshot file simply returns
  no entries. Post-flip (2026-11-19 ontology) the walk yields EVENT facts
  (+ Notes) — it doubles as the outage backstop for resolutions the
  entity lane's trailing window misses.

- The ENTITY lane: the inventory walk (tada's read-only `inventory` op —
  open items + window-resolved items + every series template). Open
  items upsert Task entities (etag = updatedAt no-op); window-resolved
  items CONVERT (Event fact, then the Task retire — task.yaml RESOLUTION);
  templates upsert Recurrence entities. The window re-observes
  completions same-day; the day-walk covers anything the window misses
  (outages longer than it). Both lanes share the Event done-set, so a
  resolution lands exactly once whichever lane reaches it first; retires
  are idempotent noops on the runtime side.

Dedup on the native uid: the Event done-set (read back from Soil —
correctness lives in memogarden) and the Note done-set are tracked
separately: a run that died between an Event and its Note repairs itself
on the next sync (the Event is skipped, the Note re-delivered, and
create_relations resolves the already-stored Event). sync() yields dicts
in the runtime's normalized shape ({type, data, metadata, canonical_at,
realized_at} for facts; {op, ...} for entity upserts/retires); the
runtime validates and stores (PRD split: providers yield, memogarden
stores).

Backfill: with no stored cursor the walk starts at `backfill_since` (the
first day in tada's snapshot archive) and is capped at `batch_limit` days
per sync — the cursor stays put until a batch completes cleanly, and the
done-set absorbs whatever already landed on re-delivery.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from tada_importer.client import TadaApiClient, TadaApiError
from tada_importer.translate import event_facts
from tada_importer.translate_entities import (
    cancelled_retire,
    conversion_yields,
    recurrence_upsert,
    task_upsert,
)
from tada_importer.triggers import (
    TriggerApiClient,
    TriggerLedger,
    TriggerSync,
    load_api_key,
    load_api_url,
)

# Relation created_at convention shared with the gmail provider: day-granularity
# ints counted from this epoch (RFC-002 says "days since epoch"; the epoch
# choice follows the existing live data).
_RELATION_EPOCH = datetime(2020, 1, 1, tzinfo=UTC)

_DEFAULTS = {
    "base_url": "http://127.0.0.1:7427",
    "backfill_since": "2019-08-19",  # first day in tada's snapshot archive
    "batch_limit": 400,              # max snapshot days per sync
    "resolved_within": 2,            # entity-lane trailing window (days)
    "sync_state_path": "~/.local/share/memogarden/tada-sync-state.json",
    "zone": None,                    # resolved from /health when unset
    "request_timeout": 30.0,
    # The notify → Trigger lane (Slice B half 2): armed triggers ride the
    # api's trigger verbs with an mg_api-capability key. The key lives in a
    # mode-600 env file (agents.d convention) — references only in the
    # registry config; no key material here. Absent key/file = dormant lane.
    "notify_triggers": True,
    "api_base_url": "http://127.0.0.1:8600",
    "api_key_path": "~/.config/memogarden/agents.d/tada-importer.env",
}


class TadaProvider:
    """Provider Protocol implementation over tada's POST /cmd bridge."""

    # Capability declarations (derived at registration; the runtime refuses
    # undeclared yields): the entity lane upserts Task/Recurrence entities
    # and retires resolved Tasks (the Task→Event conversion).
    ENTITY_UPSERTS = True
    ENTITY_RETIRES = True

    def __init__(self, config: dict):
        merged = {**_DEFAULTS, **(config or {})}
        expand = lambda p: str(Path(p).expanduser())
        self._sync_state_path = expand(merged["sync_state_path"])
        self._batch_limit = int(merged["batch_limit"])
        self._resolved_within = int(merged["resolved_within"])
        self._backfill_since = merged["backfill_since"]
        self._api_key_path = expand(merged["api_key_path"])
        self.client = TadaApiClient(
            merged["base_url"], timeout=float(merged["request_timeout"])
        )
        self._zone = merged.get("zone") or self.client.zone()

        # Soil: explicit path override, else the runtime's default resolution
        # (verb-based — identical to whatever environment we execute in).
        if merged.get("soil_path"):
            from system.soil import Soil

            soil = Soil(expand(merged["soil_path"]))
        else:
            from system.soil import get_soil

            soil = get_soil()
        self._soil = soil
        with soil:
            # Construction AND schema init (idempotent), like the gmail provider.
            soil.init_schema()

        # The notify → Trigger lane (dormant without its key): the api key
        # loads from the env file; MEMOGARDEN_API_URL there overrides the
        # configured base URL (the file is the secret's home, so the URL
        # rides beside it).
        self._trigger_plan: dict | None = None
        self._triggers_enabled = bool(merged.get("notify_triggers"))
        api_key = load_api_key(self._api_key_path) if self._triggers_enabled else None
        if api_key:
            api_base = load_api_url(self._api_key_path) or merged["api_base_url"]
            self._trigger_client: TriggerApiClient | None = TriggerApiClient(
                api_base, api_key, timeout=float(merged["request_timeout"])
            )
        else:
            self._trigger_client = None
        # The ledger persists with the sync state (one file, both cursors):
        # one in-memory state dict is the single writer's truth; the ledger
        # wraps its "triggers" section by reference.
        self._state: dict = self._load_state()
        self._trigger_ledger = TriggerLedger(
            self._state, on_change=self._persist_state
        )

    def _log(self, msg: str) -> None:
        print(f"[tada provider] {msg}")

    # ------------------------------------------------------------------
    # Provider Protocol
    # ------------------------------------------------------------------

    def sync(self, since: str | None = None) -> Iterator[dict]:
        """Yield facts, entity upserts and retires for everything NEW since
        the stored day cursor.

        Args:
            since: Ignored — the day cursor in the sync state is the cursor.

        Cursor advancement: the sync state advances to the last day of the
        batch only when the generator runs to completion; a truncated batch
        (batch_limit) re-delivers the remainder next sync, with the done-set
        absorbing what already landed. The entity lane runs after the fact
        lane on every sync (the runtime commits per yield, so ordering is
        durable).
        """
        today = self._today()
        days = self._pending_days(today)
        if days:
            batch = days[: self._batch_limit]
            truncated = len(days) > len(batch)
            self._log(
                f"walking {len(batch)} day(s) {batch[0]}..{batch[-1]}"
                + (" (truncated)" if truncated else "")
            )
            yield from self._sync_batch(batch)
        else:
            self._log(f"no pending days (cursor at {self._state.get('last_day')})")
        yield from self._sync_entities(today)
        # The trigger lane runs LAST: its target lookups read Core rows the
        # runtime just committed (per-yield), and a vanished trigger cancel
        # must never run against an inventory the entity lane never saw.
        self._run_trigger_sync()

    def create_relations(self, fact) -> list:
        """Link each tada Note to its Event (`contained_by`, mirroring the
        Attachment→Email precedent). Resolves the Event by the note's
        metadata.task_source_id — the Event was yielded first, so it is
        already stored by the time the runtime calls this."""
        if getattr(fact, "_type", None) != "Note":
            return []
        task_source_id = (fact.metadata or {}).get("task_source_id")
        if not task_source_id:
            return []

        from system.soil import generate_soil_uuid
        from system.soil.relation import SystemRelation

        with self._soil as soil:
            row = soil._get_connection().execute(
                """SELECT uuid FROM item WHERE _type = 'Event'
                   AND json_extract(data, '$.source_id') = ?""",
                (task_source_id,),
            ).fetchone()
        if row is None:
            return []

        days = (datetime.now(UTC) - _RELATION_EPOCH).days
        return [
            SystemRelation(
                uuid=generate_soil_uuid(),
                kind="contained_by",
                source=fact.uuid,
                source_type="item",
                target=row["uuid"],
                target_type="item",
                created_at=days,
                evidence=None,
                metadata=None,
            )
        ]

    # ------------------------------------------------------------------
    # Fact lane: the snapshot day-walk (also the outage backstop)
    # ------------------------------------------------------------------

    def _sync_batch(self, batch: list[str]) -> Iterator[dict]:
        events_done = self._landed_event_ids()
        notes_done = self._ingested_note_task_ids()
        realized_at = datetime.now(UTC).isoformat()
        completed = False
        try:
            for day in batch:
                for entry in self.client.list_day(day):
                    uid = entry.get("uid")
                    if not uid:
                        continue
                    if uid in events_done and uid in notes_done:
                        continue
                    item = self._enrich(uid)
                    for fact in event_facts(
                        entry, day, self._zone, item=item, realized_at=realized_at
                    ):
                        if fact["type"] == "Event" and uid in events_done:
                            continue
                        if fact["type"] == "Note" and uid in notes_done:
                            continue
                        # Conversion companionship: the retire rides
                        # whichever lane lands the Event (idempotent noop
                        # when the entity never existed or already retired).
                        yield fact
                        if fact["type"] == "Event":
                            yield {
                                "op": "retire_entity",
                                "type": "Task",
                                "key": {"source": "tada", "source_id": uid},
                            }
                    events_done.add(uid)
                    notes_done.add(uid)
            completed = True
        finally:
            # Advance the cursor only on full, clean consumption: by the time
            # the runtime asks for the item past the end, everything yielded
            # is already committed in Soil by the runtime itself.
            if completed:
                self._store_state(batch[-1])

    def _sync_entities(self, today: date) -> Iterator[dict]:
        """The entity lane: inventory walk → Task/Recurrence upserts for the
        open set and templates, Event+retire conversion for window
        resolutions. Runs on EVERY sync (no cursor — the runtime's etag
        no-op makes full walks cheap; conversion dedup rides the shared
        Event done-set). The inventory's shape also builds the trigger
        lane's plan (arm/cancel sets — Slice B half 2)."""
        realized_at = datetime.now(UTC).isoformat()
        try:
            inventory = self.client.inventory(resolved_within=self._resolved_within)
        except TadaApiError as e:
            # The fact lane must not be poisoned by the entity lane's
            # transport (tada reachable for snapshots but not inventory is
            # a transient shape); the next heartbeat retries.
            self._log(f"inventory failed ({e}); entity lane deferred")
            self._trigger_plan = None
            return
        events_done = self._landed_event_ids()
        notes_done = self._ingested_note_task_ids()
        items = inventory.get("items") or []
        cancelled = [
            i for i in items
            if i.get("status") == "cancelled" and not i.get("completedAt")
        ]
        open_items = [
            i for i in items
            if not i.get("completedAt") and i.get("status") != "cancelled"
        ]
        resolved = [i for i in items if i.get("completedAt")]
        templates = inventory.get("templates") or []
        self._log(
            f"inventory: {len(open_items)} open, {len(resolved)} window-resolved, "
            f"{len(cancelled)} cancelled (retire-only), {len(templates)} templates"
        )
        # Trigger-lane plan: the inventory IS the live set — open+notified
        # arms, resolved/cancelled cancels, and vanished detection rides the
        # full uid set vs the ledger.
        plan = {
            "arm_items": [
                i["uid"] for i in open_items
                if i.get("uid") and i.get("notify")
            ],
            "arm_series": [
                t["uid"] for t in templates
                if t.get("uid") and t.get("notify")
            ],
            "cancel_uids": {
                i["uid"] for i in cancelled + resolved if i.get("uid")
            },
            "seen_uids": {
                i["uid"] for i in open_items + cancelled + resolved if i.get("uid")
            } | {t["uid"] for t in templates if t.get("uid")},
        }
        self._trigger_plan = plan
        for item in open_items:
            if not item.get("uid") or not item.get("updatedAt"):
                continue
            yield task_upsert(item, self._zone)
        for item in cancelled:
            if not item.get("uid"):
                continue
            yield cancelled_retire(item)
        for template in templates:
            if not template.get("uid") or not template.get("updatedAt"):
                continue
            yield recurrence_upsert(template, self._zone)
        for item in resolved:
            uid = item.get("uid")
            if not uid:
                continue
            if uid not in events_done:
                for yielded in conversion_yields(
                    item, today.isoformat(), self._zone, realized_at=realized_at
                ):
                    yield yielded
                events_done.add(uid)
                notes_done.add(uid)
            else:
                # The Event already landed (day-walk reached it first);
                # the retire still rides — idempotent on the runtime side.
                yield {
                    "op": "retire_entity",
                    "type": "Task",
                    "key": {"source": "tada", "source_id": uid},
                }

    def _enrich(self, uid: str) -> dict | None:
        """Best-effort show() — recurrence_of / follows_from / source /
        notes fallback ride along when the store still has the item;
        entry-only otherwise."""
        try:
            return self.client.show(uid)
        except TadaApiError as e:
            self._log(f"show {uid} failed ({e}); storing entry-only")
            return None

    def _today(self) -> date:
        # Test seam: fixed today overrides the zone-local clock.
        fixed = getattr(self, "_fixed_today", None)
        if fixed is not None:
            return fixed
        return datetime.now(ZoneInfo(self._zone)).date()

    def _pending_days(self, today: date) -> list[str]:
        """Local days strictly between the cursor and today (exclusive) —
        today's snapshot is still mutating."""
        state = self._state
        if state.get("last_day"):
            start = date.fromisoformat(state["last_day"]) + timedelta(days=1)
        else:
            start = date.fromisoformat(self._backfill_since)
        days: list[str] = []
        d = start
        while d < today:
            days.append(d.isoformat())
            d += timedelta(days=1)
        return days

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def _load_state(self) -> dict:
        path = Path(self._sync_state_path)
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text())
        except ValueError:
            return {}

    def _store_state(self, last_day: str) -> None:
        """Advance the day cursor (the trigger ledger rides the same dict)."""
        self._state["last_day"] = last_day
        self._persist_state()

    def _persist_state(self, state: dict | None = None) -> None:
        """Write the in-memory state (the trigger ledger's change hook).
        One writer, one process — the in-memory dict IS the truth."""
        path = Path(self._sync_state_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self._state))

    # ------------------------------------------------------------------
    # Trigger lane (Slice B half 2 — the notify → Trigger coupling)
    # ------------------------------------------------------------------

    def _core_entity_uuid(self, entity_type: str, source_id: str) -> str | None:
        """The live Core entity's plain uuid for a mirrored row — a
        read-only in-process lookup (the provider runs inside the api
        server, where memogarden-system resolves; the natural key is the
        mirror's (source, source_id)). None when the row is absent or no
        longer live (retired = superseded)."""
        try:
            from system.core import get_core
        except ImportError:
            self._log("system.core unavailable; trigger lane deferred")
            return None
        with get_core() as core:
            row = core.entity.find_by_data(
                entity_type, {"source": "tada", "source_id": source_id}
            )
        if row is None or row.get("superseded_by"):
            return None
        return row["uuid"]

    def _run_trigger_sync(self) -> None:
        """Arm/cancel triggers per the inventory plan collected by the
        entity lane. Best-effort and dormant-capable: no key, no plan, or
        a disabled config logs and skips — the mirror never breaks here,
        and every verb is idempotent so the next hourly sync converges."""
        plan = self._trigger_plan
        self._trigger_plan = None
        if not self._triggers_enabled:
            return
        if plan is None:
            self._log("trigger lane skipped (no inventory plan this sync)")
            return
        if self._trigger_client is None:
            self._log(
                "trigger lane dormant (no MEMOGARDEN_API_KEY in "
                f"{self._api_key_path})"
            )
            return
        sync = TriggerSync(self._trigger_client, self._trigger_ledger, log=self._log)
        arm_items: dict[str, str] = {}
        arm_series: dict[str, str] = {}
        for uid in plan["arm_items"]:
            target = self._core_entity_uuid("Task", uid)
            if target:
                arm_items[uid] = target
            else:
                self._log(f"trigger target Task/{uid} not live yet; retry next sync")
        for uid in plan["arm_series"]:
            target = self._core_entity_uuid("Recurrence", uid)
            if target:
                arm_series[uid] = target
            else:
                self._log(f"trigger target Recurrence/{uid} not live yet; retry next sync")
        cancel_keys = {
            f"{uid}:start" for uid in plan["cancel_uids"]
            if uid not in arm_items  # an arm target never cancels
        }
        sync.run_plan(
            arm_items, arm_series, cancel_keys, plan["seen_uids"]
        )
        self._log(
            f"trigger lane: armed {sync.armed}, cancelled {sync.cancelled}"
            + (f", errors {len(sync.errors)}" if sync.errors else "")
        )

    def _landed_event_ids(self) -> set[str]:
        with self._soil as soil:
            rows = soil._get_connection().execute(
                """SELECT json_extract(data, '$.source_id') AS sid FROM item
                   WHERE _type = 'Event'
                     AND json_extract(metadata, '$.source') = 'tada'"""
            ).fetchall()
        return {r["sid"] for r in rows if r["sid"]}

    def _ingested_note_task_ids(self) -> set[str]:
        with self._soil as soil:
            rows = soil._get_connection().execute(
                """SELECT json_extract(metadata, '$.task_source_id') AS tid FROM item
                   WHERE _type = 'Note'
                     AND json_extract(metadata, '$.source') = 'tada'"""
            ).fetchall()
        return {r["tid"] for r in rows if r["tid"]}
