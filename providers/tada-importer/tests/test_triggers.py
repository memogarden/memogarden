"""The notify → Trigger coupling tests (Slice B half 2): payload shapes
of record, the idempotent arm + cancelled-re-arm dance, ledger-driven
cancels (explicit terminals + vanished), and the provider-level plan
wiring — all against fakes, never a real api surface."""

import json

import pytest
from conftest import FakeTadaClient, make_provider

from tada_importer.triggers import (
    CREATOR,
    TriggerApiError,
    TriggerApiClient,
    TriggerLedger,
    TriggerSync,
    item_source_key,
    item_trigger_payload,
    load_api_key,
    load_api_url,
    series_source_key,
    series_trigger_payload,
    source_key_uid,
)


# ---------------------------------------------------------------------------
# payload shapes (the values of record — desktop/webapp must converge)
# ---------------------------------------------------------------------------


def test_item_trigger_payload_shape():
    payload = item_trigger_payload("abc-uuid")
    assert payload == {
        "target_uuid": "core_abc-uuid",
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
    assert "creator" not in payload  # the lane credential binds it


def test_series_trigger_payload_shape():
    payload = series_trigger_payload("rec-uuid")
    assert payload["condition"]["at_time"] == {
        "kind": "recurrence_slot",
        "anchor_field": "start_at",
        "rrule_ref": "recurrence_of",
    }
    assert payload["condition"]["while"] == {"field": "notify", "equals": True}
    assert payload["condition"]["on_miss"] == "drop"
    assert payload["action"]["args"]["open_path"] == "tada/i/{target.source_id}@{slot}"


def test_source_key_conventions():
    assert item_source_key("uid-1") == "uid-1:start"
    assert series_source_key("tpl-9") == "series-tpl-9:slot"
    assert source_key_uid("uid-1:start") == "uid-1"
    assert source_key_uid("series-tpl-9:slot") == "tpl-9"
    assert source_key_uid("odd-key") == "odd-key"


def test_creator_convention():
    assert CREATOR == "tada"


# ---------------------------------------------------------------------------
# env-file key loading
# ---------------------------------------------------------------------------


def test_load_api_key(tmp_path):
    env = tmp_path / "tada-importer.env"
    env.write_text("# comment\nMEMOGARDEN_API_KEY=mg_sk_agent_abc\n")
    assert load_api_key(str(env)) == "mg_sk_agent_abc"
    assert load_api_url(str(env)) is None


def test_load_api_key_quoted_and_url(tmp_path):
    env = tmp_path / "tada-importer.env"
    env.write_text('MEMOGARDEN_API_KEY="quoted-key"\nMEMOGARDEN_API_URL=http://127.0.0.1:17400\n')
    assert load_api_key(str(env)) == "quoted-key"
    assert load_api_url(str(env)) == "http://127.0.0.1:17400"


def test_load_api_key_missing_file(tmp_path):
    assert load_api_key(str(tmp_path / "absent.env")) is None
    assert load_api_key(None) is None


# ---------------------------------------------------------------------------
# fakes
# ---------------------------------------------------------------------------


class FakeTriggerApi:
    """Scripted stand-in for TriggerApiClient: records calls, returns
    canned responses, raises on demand."""

    def __init__(self, upserts=None, find_result=None):
        self.upsert_calls: list[dict] = []
        self.cancel_calls: list[str] = []
        self.find_calls: list[str] = []
        self.upserts = list(upserts or [])  # popped per call
        self.find_result = find_result

    def upsert(self, payload):
        self.upsert_calls.append(dict(payload))
        if not self.upserts:
            raise TriggerApiError("scripted out", status_code=500)
        return self.upserts.pop(0)

    def cancel(self, trigger_uuid):
        self.cancel_calls.append(trigger_uuid)
        return {"status": "cancelled", "status_reason": "app_cancelled"}

    def find(self, source_key):
        self.find_calls.append(source_key)
        return self.find_result


def ledger():
    store: dict = {}
    return TriggerLedger(store)


# ---------------------------------------------------------------------------
# arm: create, converge, cancelled-re-arm
# ---------------------------------------------------------------------------


def test_arm_create_records_ledger():
    api = FakeTriggerApi(upserts=[{"uuid": "trg-1", "status": "armed", "created": True}])
    sync = TriggerSync(api, ledger())
    sync.arm("uid-1:start", "core-x", item_trigger_payload("x"))
    expected = item_trigger_payload("x")
    expected["source_key"] = "uid-1:start"  # the natural key's other half
    assert api.upsert_calls == [expected]
    assert sync.armed == 1 and sync.errors == []


def test_arm_converged_armed_stays_put():
    api = FakeTriggerApi(
        upserts=[{"uuid": "trg-1", "status": "armed", "idempotent": True}]
    )
    store: dict = {}
    led = TriggerLedger(store)
    led.record("uid-1:start", "trg-1", 0)
    sync = TriggerSync(api, led)
    sync.arm("uid-1:start", "core-x", item_trigger_payload("x"))
    assert len(api.upsert_calls) == 1  # no re-arm dance
    assert sync.armed == 1


def test_arm_cancelled_row_forces_rearm_generation():
    api = FakeTriggerApi(
        upserts=[
            {"uuid": "trg-1", "status": "cancelled", "idempotent": True},
            {"uuid": "trg-1", "status": "armed", "idempotent": False},
        ]
    )
    sync = TriggerSync(api, ledger())
    sync.arm("uid-1:start", "core-x", item_trigger_payload("x"))
    assert len(api.upsert_calls) == 2
    assert "refs" not in api.upsert_calls[0]
    assert api.upsert_calls[1]["refs"] == {"tada": {"rearm": "1"}}
    assert sync.armed == 1


def test_arm_after_rearm_keeps_refs_converged():
    """Once a generation exists, every later upsert carries it — the
    post-re-arm syncs converge on the same etag instead of flip-flopping
    the refs field (one delta per notify cycle, not two)."""
    api = FakeTriggerApi(
        upserts=[{"uuid": "trg-1", "status": "armed", "idempotent": True}]
    )
    led = ledger()
    led.record("uid-1:start", "trg-1", 3)
    sync = TriggerSync(api, led)
    sync.arm("uid-1:start", "core-x", item_trigger_payload("x"))
    (call,) = api.upsert_calls
    assert call["refs"] == {"tada": {"rearm": "3"}}


def test_arm_failure_is_best_effort():
    api = FakeTriggerApi(upserts=[])  # always raises
    sync = TriggerSync(api, ledger())
    sync.arm("uid-1:start", "core-x", item_trigger_payload("x"))
    assert sync.armed == 0 and len(sync.errors) == 1


# ---------------------------------------------------------------------------
# cancel: ledger uuid, converged 409, missing 404, find fallback
# ---------------------------------------------------------------------------


def test_cancel_via_ledger_uuid():
    api = FakeTriggerApi()
    led = ledger()
    led.record("uid-1:start", "trg-1", 0)
    sync = TriggerSync(api, led)
    sync.cancel("uid-1:start")
    assert api.cancel_calls == ["trg-1"]
    assert api.find_calls == []
    assert led.source_keys() == []  # forgotten after cancel
    assert sync.cancelled == 1


def test_cancel_find_fallback_when_ledger_lost():
    api = FakeTriggerApi(find_result={"uuid": "trg-9"})
    sync = TriggerSync(api, ledger())
    sync.cancel("series-t:slot")
    assert api.find_calls == ["series-t:slot"]
    assert api.cancel_calls == ["trg-9"]
    assert sync.cancelled == 1


def test_cancel_find_empty_forgets_quietly():
    api = FakeTriggerApi(find_result=None)
    led = ledger()
    led.record("uid-1:start", "", 0)  # ledger row without a uuid
    sync = TriggerSync(api, led)
    sync.cancel("uid-1:start")
    assert api.cancel_calls == []
    assert led.source_keys() == []
    assert sync.cancelled == 0  # nothing to cancel — converged


def test_cancel_409_and_404_converge(monkeypatch):
    api = FakeTriggerApi()
    led = ledger()
    led.record("uid-1:start", "trg-1", 0)

    def conflict(uuid):
        api.cancel_calls.append(uuid)
        raise TriggerApiError("already cancelled", status_code=409)

    def missing(uuid):
        api.cancel_calls.append(uuid)
        raise TriggerApiError("no row", status_code=404)

    monkeypatch.setattr(api, "cancel", conflict)
    sync = TriggerSync(api, led)
    sync.cancel("uid-1:start")
    assert sync.errors == [] and led.source_keys() == []
    assert sync.cancelled == 0

    monkeypatch.setattr(api, "cancel", missing)
    led.record("uid-2:start", "trg-2", 0)
    sync.cancel("uid-2:start")
    assert sync.errors == [] and led.source_keys() == []


def test_cancel_transport_failure_retries_later():
    api = FakeTriggerApi()
    led = ledger()
    led.record("uid-1:start", "trg-1", 0)

    def unreachable(uuid):
        raise TriggerApiError("connection refused")

    api.cancel = unreachable  # plain attribute shadow — transport down
    sync = TriggerSync(api, led)
    sync.cancel("uid-1:start")
    assert len(sync.errors) == 1
    assert led.source_keys() == ["uid-1:start"]  # kept for the retry


# ---------------------------------------------------------------------------
# run_plan: arms, explicit cancels, vanished cleanup
# ---------------------------------------------------------------------------


def test_run_plan_arms_and_cancels():
    api = FakeTriggerApi(
        upserts=[
            {"uuid": "trg-item", "status": "armed", "created": True},
            {"uuid": "trg-series", "status": "armed", "created": True},
        ]
    )
    led = ledger()
    led.record("old:start", "trg-old", 0)      # a vanished item's trigger
    led.record("done-uid:start", "trg-done", 0)  # an explicit terminal's
    sync = TriggerSync(api, led)
    sync.run_plan(
        arm_items={"uid-1": "task-1"},
        arm_series={"tpl-1": "rec-1"},
        cancel_keys={"done-uid:start"},
        seen_uids={"uid-1", "tpl-1", "done-uid"},
    )
    expected_item = item_trigger_payload("task-1")
    expected_item["source_key"] = "uid-1:start"
    expected_series = series_trigger_payload("rec-1")
    expected_series["source_key"] = "series-tpl-1:slot"
    assert api.upsert_calls == [expected_item, expected_series]
    # explicit terminal first (sorted cancel keys), then the vanished sweep
    assert api.cancel_calls == ["trg-done", "trg-old"]
    assert led.source_keys() == ["uid-1:start", "series-tpl-1:slot"]
    entry = led.get("uid-1:start")
    assert entry["uuid"] == "trg-item"


def test_run_plan_vanished_detection_uses_uids():
    api = FakeTriggerApi(upserts=[])
    led = ledger()
    led.record("gone:start", "trg-gone", 0)
    sync = TriggerSync(api, led)
    sync.run_plan(arm_items={}, arm_series={}, cancel_keys=set(), seen_uids=set())
    assert api.cancel_calls == ["trg-gone"]


def test_run_plan_muted_item_stays(monkeypatch):
    """A muted (notify off) but present item is NOT importer-cancelled —
    its silence rides the while clause (Control owns the liveness
    cancel); only terminals and vanished leaves cancel."""
    api = FakeTriggerApi(upserts=[])
    led = ledger()
    led.record("muted:start", "trg-muted", 0)
    sync = TriggerSync(api, led)
    monkeypatch.setattr(
        TriggerLedger, "source_keys", lambda self: ["muted:start"]
    )
    sync.run_plan(
        arm_items={},
        arm_series={},
        cancel_keys=set(),
        seen_uids={"muted"},  # still in the inventory — just muted
    )
    assert api.cancel_calls == []
    assert led.source_keys() == ["muted:start"]


# ---------------------------------------------------------------------------
# provider wiring: the plan from the inventory, the lane dormant-safe
# ---------------------------------------------------------------------------


class FakeCoreEntity:
    def __init__(self, rows):
        self._rows = rows

    def find_by_data(self, entity_type, key):
        hit = self._rows.get((entity_type, key.get("source_id")))
        return dict(hit) if hit else None


class FakeCore:
    def __init__(self, rows):
        self.entity = FakeCoreEntity(rows)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def trigger_env(tmp_path):
    env = tmp_path / "tada-importer.env"
    env.write_text("MEMOGARDEN_API_KEY=test-key\n")
    return str(env)


def inventory_client(items=(), templates=()):
    return FakeTadaClient(inventory_result={"items": list(items), "templates": list(templates)})


def notified_open(uid, **extra):
    item = {
        "uid": uid,
        "title": "Water the garden",
        "status": "confirmed",
        "updatedAt": "2026-12-15T01:00",
        "notify": True,
        "start": "2026-12-16T09:00",
    }
    item.update(extra)
    return item


def test_provider_arms_notified_item(soil, state_path, trigger_env, monkeypatch):
    client = inventory_client(items=[notified_open("uid-1")])
    provider = make_provider(
        soil, state_path, client, notify_triggers=True, api_key_path=trigger_env
    )
    fake_api = FakeTriggerApi(upserts=[{"uuid": "trg-1", "status": "armed"}])
    monkeypatch.setattr(provider, "_trigger_client", fake_api)
    rows = {
        ("Task", "uid-1"): {"uuid": "core-task-1", "superseded_by": None},
    }
    import system.core as system_core

    monkeypatch.setattr(system_core, "get_core", lambda: FakeCore(rows))
    list(provider.sync())
    (call,) = fake_api.upsert_calls
    expected = item_trigger_payload("core-task-1")
    expected["source_key"] = "uid-1:start"
    assert call == expected
    state = json.loads(open(state_path).read())
    assert state["triggers"]["uid-1:start"]["uuid"] == "trg-1"


def test_provider_cancels_completed_item(soil, state_path, trigger_env, monkeypatch):
    with open(state_path, "w") as fh:
        json.dump({"triggers": {"uid-1:start": {"uuid": "trg-1", "rearm": 0}}}, fh)
    client = inventory_client(items=[notified_open("uid-1", completedAt="2026-12-15T02:00")])
    provider = make_provider(
        soil, state_path, client, notify_triggers=True, api_key_path=trigger_env
    )
    fake_api = FakeTriggerApi()
    monkeypatch.setattr(provider, "_trigger_client", fake_api)
    import system.core as system_core

    monkeypatch.setattr(system_core, "get_core", lambda: FakeCore({}))
    list(provider.sync())
    assert fake_api.cancel_calls == ["trg-1"]
    state = json.loads(open(state_path).read())
    assert "uid-1:start" not in state.get("triggers", {})


def test_provider_dormant_without_key(soil, state_path, capsys):
    client = inventory_client(items=[notified_open("uid-1")])
    provider = make_provider(
        soil,
        state_path,
        client,
        notify_triggers=True,
        api_key_path=str(state_path + ".absent-env"),
    )
    list(provider.sync())
    assert "dormant" in capsys.readouterr().out


def test_provider_disabled_lane_never_runs(soil, state_path, trigger_env):
    client = inventory_client(items=[notified_open("uid-1")])
    provider = make_provider(soil, state_path, client)  # notify_triggers off (test default)
    list(provider.sync())
    # No trigger plan execution artifacts: nothing raised, nothing called —
    # the provider._trigger_client is None even with the env file present.
    assert provider._trigger_client is None


def test_provider_no_inventory_plan_skips_lane(soil, state_path, trigger_env, monkeypatch):
    """An inventory fetch failure defers the trigger lane too — a vanished
    cancel must never run against an inventory the entity lane never saw."""
    from tada_importer.client import TadaApiError

    class FailingInventory(FakeTadaClient):
        def inventory(self, resolved_within=2):
            raise TadaApiError("bridge down", status_code=503)

    provider = make_provider(
        soil,
        state_path,
        FailingInventory(),
        notify_triggers=True,
        api_key_path=trigger_env,
    )
    fake_api = FakeTriggerApi()
    monkeypatch.setattr(provider, "_trigger_client", fake_api)
    list(provider.sync())
    assert fake_api.upsert_calls == [] and fake_api.cancel_calls == []


def test_trigger_api_client_wire(monkeypatch):
    """The real client's wire shape: POST /api/v1/triggers with the key
    header; cancel maps 409/404 to converged/missing."""
    captured = {}

    class FakeResp:
        status = 201

        def read(self):
            return json.dumps({"uuid": "trg-1", "status": "armed"}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.headers)
        captured["body"] = json.loads(req.data.decode())
        return FakeResp()

    import tada_importer.triggers as trig

    monkeypatch.setattr(trig.urllib.request, "urlopen", fake_urlopen)
    client = TriggerApiClient("http://127.0.0.1:17400/", "k-1", timeout=5)
    body = client.upsert(item_trigger_payload("x"))
    assert body["uuid"] == "trg-1"
    assert captured["url"] == "http://127.0.0.1:17400/api/v1/triggers"
    headers = {k.lower(): v for k, v in captured["headers"].items()}
    assert headers.get("x-api-key") == "k-1"
    assert captured["body"]["target_uuid"] == "core_x"
