"""The notify → Trigger coupling (Slice B half 2 — the unified
notification layer's tada importer leg).

When the entity lane mirrors an item or series template with `notify`,
the matching Trigger is upserted through the verb family
(POST /api/v1/triggers) so memogarden-control arms real reminders; when
an item completes, cancels, or vanishes from the inventory, its trigger
is cancelled. Conventions of record (slice B spec; syntax doc v0.2 §7):

- creator ``tada`` — the lane credential binds it (an agent-bound key on
  the Agent labeled ``tada``); the payload never names a creator
  (key lanes cannot choose one — api/notification_lanes.py).
- source_key ``<uid>:start`` (one-shot item shape) /
  ``series-<uid>:slot`` (recurrence-slot series shape).
- condition ``at_time`` target_field on ``start_at`` (items) or
  recurrence_slot anchor ``start_at`` + rrule_ref ``recurrence_of``
  (series — the target IS the Recurrence entity, the schema's
  "rule + anchor"), liveness ``while notify=true``, ``on_miss: drop``.
- action ``notify.create`` with ``{target.*}`` templates; ``open_path``
  is app-relative (``tada/i/<ref>``) — trellises compose
  ``<origin>/apps/<first-segment>/ + open_path``. The occurrence form
  ``<uid>@<slot>`` ports tada's deep-link convention; ``{slot}`` renders
  UTC ISO (tada's resolve tolerates the UTC-suffixed occurrence form).

Idempotency: the natural key {creator, source_key} makes converged
re-creates silent no-ops server-side, so the hourly mirror never
re-fires a fired one-shot. Existence + notify liveness are all the
importer maintains — fire times live in the target's live state (a
start change re-derives slots with NO importer action). The one
importer-owned transition: Control auto-cancels a trigger when its
``while`` clause reads false (the notify toggle), and a converged
re-create cannot resurrect a cancelled row — so arming re-POSTs with a
``refs.tada.rearm`` generation bump (a changed payload merges + re-arms;
Slice A decision 5), remembering the generation in the ledger so the
payload converges again immediately after.

Cancellations ride the ledger's remembered trigger uuid; a lost ledger
falls back to a /mg query on (creator, source_key). Everything here is
best-effort: a failure logs and skips — the mirror itself must never
break, and the next hourly sync retries (the verbs are idempotent).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

# The creator convention of record (slice B spec; the lane credential
# must bind it — an Agent labeled ``tada``).
CREATOR = "tada"


class TriggerApiError(Exception):
    """Raised when the api rejects or cannot serve a trigger-verb call."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def load_api_key(path: str | None) -> str | None:
    """Read MEMOGARDEN_API_KEY from a mode-600 env file (the
    ``~/.config/memogarden/agents.d/`` convention). Returns None when the
    file or key is absent — the trigger lane stays dormant."""
    if not path:
        return None
    file = Path(path).expanduser()
    try:
        text = file.read_text()
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() == "MEMOGARDEN_API_KEY":
            value = value.strip().strip('"').strip("'")
            return value or None
    return None


def load_api_url(path: str | None) -> str | None:
    """Optional MEMOGARDEN_API_URL override from the same env file."""
    if not path:
        return None
    file = Path(path).expanduser()
    try:
        text = file.read_text()
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() == "MEMOGARDEN_API_URL":
            value = value.strip().strip('"').strip("'")
            return value or None
    return None


def item_source_key(uid: str) -> str:
    """One-shot item trigger source_key (syntax doc §7)."""
    return f"{uid}:start"


def series_source_key(uid: str) -> str:
    """Recurrence-slot series trigger source_key (syntax doc §7)."""
    return f"series-{uid}:slot"


def source_key_uid(source_key: str) -> str:
    """The tada uid half of a source_key (ledger bookkeeping)."""
    if source_key.startswith("series-") and source_key.endswith(":slot"):
        return source_key[len("series-") : -len(":slot")]
    if source_key.endswith(":start"):
        return source_key[: -len(":start")]
    return source_key


def item_trigger_payload(target_uuid: str) -> dict:
    """The one-shot item trigger intent (values of record — the desktop
    and webapp surfaces must produce the SAME values so every surface's
    upsert converges on one row instead of re-arming each other)."""
    return {
        "target_uuid": f"core_{target_uuid}",
        "condition": {
            "kind": "at_time",
            "at_time": {"kind": "target_field", "field": "start_at"},
            "while": {"field": "notify", "equals": True},
            "on_miss": "drop",
        },
        "action": {
            "verb": "notify.create",
            "args": {
                "title": "tada — {target.title}",
                "body": "{target.title} — {target.start_at}",
                "open_path": "tada/i/{target.source_id}",
            },
        },
    }


def series_trigger_payload(target_uuid: str) -> dict:
    """The recurrence-slot series trigger intent (values of record —
    see item_trigger_payload). The target is the Recurrence entity
    itself (the schema's "rule + anchor"); rrule_ref is grammar-pinned
    and names the instantiation-convention field, unused for
    Recurrence-typed targets (the rule is the target)."""
    return {
        "target_uuid": f"core_{target_uuid}",
        "condition": {
            "kind": "at_time",
            "at_time": {
                "kind": "recurrence_slot",
                "anchor_field": "start_at",
                "rrule_ref": "recurrence_of",
            },
            "while": {"field": "notify", "equals": True},
            "on_miss": "drop",
        },
        "action": {
            "verb": "notify.create",
            "args": {
                "title": "tada — {target.title}",
                "open_path": "tada/i/{target.source_id}@{slot}",
            },
        },
    }


class TriggerApiClient:
    """Thin client over the trigger verb family + the /mg query surface
    (the importer's mg_api-capability key; creator binds via the key's
    Agent). stdlib-only like the tada bridge client."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self._base = base_url.rstrip("/")
        self._key = api_key
        self._timeout = timeout

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self._base}{path}",
            data=data,
            headers={
                "content-type": "application/json",
                "X-API-Key": self._key,
                "accept": "application/json",
            },
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            try:
                payload = json.load(e)
                error = payload.get("error") or {}
                message = error.get("message", str(e))
                code = error.get("details", {}).get("code")
            except (ValueError, AttributeError):
                message, code = str(e), None
            raise TriggerApiError(
                f"{method} {path} failed: {message}", status_code=e.code
            ) from e
        except urllib.error.URLError as e:
            raise TriggerApiError(f"{method} {path} failed: {e.reason}") from e

    def upsert(self, payload: dict) -> dict:
        """POST /api/v1/triggers — the natural-key upsert. 201 created,
        200 idempotent no-op or merged re-arm. Raises on 4xx/5xx."""
        _, body = self._request("POST", "/api/v1/triggers", payload)
        return body

    def cancel(self, trigger_uuid: str) -> dict:
        """POST /api/v1/triggers/<uuid>/cancel — the creator's terminal
        write. Returns {"converged": true} on the already-cancelled 409
        and {"missing": true} on 404 (nothing left to cancel)."""
        try:
            _, body = self._request(
                "POST", f"/api/v1/triggers/{trigger_uuid}/cancel", {}
            )
            return body
        except TriggerApiError as e:
            if e.status_code == 409:
                return {"converged": True}
            if e.status_code == 404:
                return {"missing": True}
            raise

    def find(self, source_key: str) -> dict | None:
        """The trigger row for (creator tada, source_key) via the /mg
        query surface, or None. Ledger-lost cancels fall back here."""
        body = {
            "op": "query",
            "target_type": "entity",
            "filters": {"_type": "Trigger", "creator": CREATOR, "source_key": source_key},
            "count": 5,
            "start_index": 0,
        }
        _, envelope = self._request("POST", "/mg", body)
        result = envelope.get("result") or {}
        rows = result.get("results") or []
        return rows[0] if rows else None


class TriggerLedger:
    """The armed-trigger bookkeeping, riding the provider's sync state
    (``~/.local/share/memogarden/tada-sync-state.json`` under
    ``"triggers"``): per source_key — the trigger uuid (cancel addressing)
    and the rearm generation (the refs bump payload stays converged
    after a forced re-arm)."""

    def __init__(self, store: dict, on_change=None):
        self._triggers: dict = store.setdefault("triggers", {})
        self._on_change = on_change

    def get(self, source_key: str) -> dict:
        return self._triggers.get(source_key) or {}

    def record(self, source_key: str, trigger_uuid: str | None, rearm: int) -> None:
        entry = self._triggers.get(source_key) or {}
        entry["rearm"] = rearm
        if trigger_uuid:
            entry["uuid"] = trigger_uuid
        self._triggers[source_key] = entry
        if self._on_change:
            self._on_change()

    def forget(self, source_key: str) -> None:
        if source_key in self._triggers:
            del self._triggers[source_key]
            if self._on_change:
                self._on_change()

    def source_keys(self) -> list[str]:
        return list(self._triggers)


class TriggerSync:
    """One sync's trigger lane: arm what the mirror keeps live with
    notify, cancel what left the live set. Best-effort — failures log
    and skip; the verbs' idempotency makes the next sync converge."""

    def __init__(self, client: TriggerApiClient, ledger: TriggerLedger, log=None):
        self._client = client
        self._ledger = ledger
        self._log = log or (lambda msg: None)
        self.armed = 0
        self.cancelled = 0
        self.errors: list[str] = []

    # -- arm --------------------------------------------------------------

    def arm(self, source_key: str, target_uuid: str, payload: dict) -> None:
        """Upsert the trigger; force a re-arm when the stored row sits
        cancelled (Control's liveness auto-cancel — a converged re-create
        alone cannot resurrect it)."""
        try:
            entry = self._ledger.get(source_key)
            rearm = int(entry.get("rearm") or 0)
            body = dict(payload)
            body["source_key"] = source_key  # the natural key's other half
            if rearm:
                # The generation rides the intent etag — keep sending it
                # so post-re-arm syncs converge instead of flip-flopping.
                body["refs"] = {"tada": {"rearm": str(rearm)}}
            response = self._client.upsert(body)
            if response.get("idempotent") and response.get("status") == "cancelled":
                rearm += 1
                body["refs"] = {"tada": {"rearm": str(rearm)}}
                response = self._client.upsert(body)
                self._log(f"re-armed cancelled trigger {source_key} (generation {rearm})")
            self._ledger.record(source_key, response.get("uuid"), rearm)
            self.armed += 1
        except TriggerApiError as e:
            self.errors.append(f"arm {source_key}: {e}")
            self._log(f"arm {source_key} failed ({e}); retry next sync")

    # -- cancel -------------------------------------------------------------

    def cancel(self, source_key: str) -> None:
        try:
            entry = self._ledger.get(source_key)
            trigger_uuid = entry.get("uuid")
            if not trigger_uuid:
                row = self._client.find(source_key)
                trigger_uuid = (row or {}).get("uuid")
                if not trigger_uuid:
                    self._ledger.forget(source_key)
                    return  # never armed (or already gone) — converged
            try:
                result = self._client.cancel(trigger_uuid)
            except TriggerApiError as e:
                # Defensive convergence: the client maps the terminal 409 /
                # missing 404 itself; a raw raise of either status means the
                # same thing (never an error to retry).
                if e.status_code == 409:
                    result = {"converged": True}
                elif e.status_code == 404:
                    result = {"missing": True}
                else:
                    raise
            if not (result.get("missing") or result.get("converged")):
                self.cancelled += 1
            self._ledger.forget(source_key)
        except TriggerApiError as e:
            self.errors.append(f"cancel {source_key}: {e}")
            self._log(f"cancel {source_key} failed ({e}); retry next sync")

    # -- the per-sync plan ----------------------------------------------------

    def run_plan(
        self,
        arm_items: dict[str, str],
        arm_series: dict[str, str],
        cancel_keys: set[str],
        seen_uids: set[str],
    ) -> None:
        """Arm the notified live set, cancel explicit terminals (resolved /
        cancelled) and vanished ledger entries (uids the inventory no
        longer lists at all)."""
        for uid, target_uuid in sorted(arm_items.items()):
            self.arm(item_source_key(uid), target_uuid, item_trigger_payload(target_uuid))
        for uid, target_uuid in sorted(arm_series.items()):
            self.arm(series_source_key(uid), target_uuid, series_trigger_payload(target_uuid))
        for source_key in sorted(cancel_keys):
            self.cancel(source_key)
        for source_key in self._ledger.source_keys():
            uid = source_key_uid(source_key)
            if uid not in seen_uids:
                self.cancel(source_key)
                self._log(f"cancelled vanished trigger {source_key}")
