"""Provider drain tests: pagination, cursor/state durability, minting,
idempotency, update_data on changes, dbEpoch reset, double-mint backstop,
runtime sync() contract, TOML config loading, and HTTP bridge integration."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from conftest import FakeBillyClient, fetch_all_transactions, make_tx
from utils import hash_chain, isodatetime, uid

from billy_importer.client import BillyApiError
from billy_importer.provider import BillyProvider
from billy_importer.translate import sg_today


def _make_provider(
    state_path: Path,
    client: FakeBillyClient | None = None,
    **config,
) -> BillyProvider:
    cfg = {
        "sync_state_path": str(state_path),
        "config_path": None,  # isolate from any host ~/.config/memogarden/billy-importer.toml
        **config,
    }
    provider = BillyProvider(config=cfg)
    if client is not None:
        provider.client = client
    return provider


# ---------------------------------------------------------------------------
# Delta pagination & cursor state file semantics
# ---------------------------------------------------------------------------


def test_delta_pagination_two_pages_advances_cursor(patched_core, state_path):
    tx1 = make_tx(uid="tx-1", updatedAt="2026-12-01T10:00:00Z")
    tx2 = make_tx(uid="tx-2", updatedAt="2026-12-01T11:00:00Z")
    tx3 = make_tx(uid="tx-3", updatedAt="2026-12-02T09:00:00Z")

    cursor_p1 = "2026-12-01T11:00:00Z|tx-2"
    cursor_p2 = "2026-12-02T09:00:00Z|tx-3"

    client = FakeBillyClient(
        pages={
            None: {
                "transactions": [tx1, tx2],
                "nextCursor": cursor_p1,
                "syncCursor": cursor_p1,
                "dbEpoch": "epoch-1",
                "hasMore": True,
            },
            cursor_p1: {
                "transactions": [tx3],
                "nextCursor": None,
                "syncCursor": cursor_p2,
                "dbEpoch": "epoch-1",
                "hasMore": False,
            },
        }
    )

    provider = _make_provider(state_path, client, page_limit=2)
    summary = provider.drain(criterion_day="2026-12-20")

    assert summary == {
        "pages": 2,
        "seen": 3,
        "created": 3,
        "updated": 0,
        "unchanged": 0,
        "skipped_deleted": 0,
        "db_epoch_reset": False,
        "rules_seen": 0,
        "rules_selected": 0,
        "rules_stayed_local": 0,
        "rules_skipped_deleted": 0,
        "rules_created": 0,
        "rules_updated": 0,
        "rules_unchanged": 0,
        "rules_criterion_day": "2026-12-20",
    }
    assert [c["cursor"] for c in client.calls] == [None, cursor_p1]
    assert all(c["limit"] == 2 and c["include_deleted"] is False for c in client.calls)

    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved == {"cursor": cursor_p2, "db_epoch": "epoch-1", "rules": {}}

    rows = fetch_all_transactions(patched_core)
    assert [r["data"]["refs"]["billy"] for r in rows] == ["tx-1", "tx-2", "tx-3"]
    assert all(r["data"]["scopes"] == [] for r in rows)
    assert all(r["data"]["author"] == "billy-drain" for r in rows)


def test_mid_batch_http_failure_leaves_cursor_at_last_committed_page(
    patched_core, state_path
):
    tx1 = make_tx(uid="tx-1", updatedAt="2026-12-01T10:00:00Z")
    cursor_p1 = "2026-12-01T10:00:00Z|tx-1"

    client = FakeBillyClient(
        pages={
            None: {
                "transactions": [tx1],
                "nextCursor": cursor_p1,
                "syncCursor": cursor_p1,
                "dbEpoch": "epoch-1",
                "hasMore": True,
            },
            cursor_p1: BillyApiError("bridge timeout", status_code=504),
        }
    )

    provider = _make_provider(state_path, client)
    with pytest.raises(BillyApiError, match="bridge timeout"):
        provider.drain()

    # Page 1 committed and flushed its cursor; page 2 failed cleanly.
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "cursor": cursor_p1,
        "db_epoch": "epoch-1",
        "rules": {},
    }
    rows = fetch_all_transactions(patched_core)
    assert [r["data"]["refs"]["billy"] for r in rows] == ["tx-1"]


def test_mid_page_core_failure_rolls_back_page_and_leaves_cursor_unchanged(
    patched_core, state_path, monkeypatch
):
    tx1 = make_tx(uid="tx-1", updatedAt="2026-12-01T10:00:00Z")
    tx2 = make_tx(uid="tx-2", updatedAt="2026-12-02T10:00:00Z")
    tx3 = make_tx(uid="tx-3", updatedAt="2026-12-02T11:00:00Z")
    cursor_p1 = "2026-12-01T10:00:00Z|tx-1"
    cursor_p2 = "2026-12-02T11:00:00Z|tx-3"

    client = FakeBillyClient(
        pages={
            None: {
                "transactions": [tx1],
                "nextCursor": cursor_p1,
                "syncCursor": cursor_p1,
                "dbEpoch": "epoch-1",
                "hasMore": True,
            },
            cursor_p1: {
                "transactions": [tx2, tx3],
                "nextCursor": None,
                "syncCursor": cursor_p2,
                "dbEpoch": "epoch-1",
                "hasMore": False,
            },
        }
    )

    from system.core.entity import EntityOperations

    orig_create = EntityOperations.create

    def flaky_create(self, entity_type, group_id=None, derived_from=None, data=None):
        if isinstance(data, dict) and data.get("refs", {}).get("billy") == "tx-3":
            raise RuntimeError("simulated DB failure mid-page")
        return orig_create(self, entity_type, group_id, derived_from, data)

    monkeypatch.setattr(EntityOperations, "create", flaky_create)

    provider = _make_provider(state_path, client)
    with pytest.raises(RuntimeError, match="simulated DB failure mid-page"):
        provider.drain()

    # Page 2 rolled back completely: tx-2 must NOT be committed either, and
    # cursor must remain at page 1's cursor.
    rows = fetch_all_transactions(patched_core)
    assert [r["data"]["refs"]["billy"] for r in rows] == ["tx-1"]
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "cursor": cursor_p1,
        "db_epoch": "epoch-1",
        "rules": {},
    }


def test_first_page_failure_does_not_create_state_file(patched_core, state_path):
    client = FakeBillyClient(
        pages={None: BillyApiError("connection refused")}
    )
    provider = _make_provider(state_path, client)
    with pytest.raises(BillyApiError, match="connection refused"):
        provider.drain()
    assert not state_path.exists()
    assert fetch_all_transactions(patched_core) == []


# ---------------------------------------------------------------------------
# Minting, idempotency, update_data on change, dbEpoch flip, double-mint backstop
# ---------------------------------------------------------------------------


def test_minting_create_then_unchanged_then_update_on_change(
    patched_core, state_path
):
    tx_v1 = make_tx(
        uid="tx-100",
        amount=-25.00,
        description="Coffee",
        category="Food",
        notes=None,
        updatedAt="2026-12-01T08:00:00Z",
    )

    # 1. First drain: creates entity (version 1)
    client1 = FakeBillyClient(
        responses=[
            {
                "transactions": [tx_v1],
                "nextCursor": None,
                "syncCursor": "2026-12-01T08:00:00Z|tx-100",
                "dbEpoch": "epoch-1",
                "hasMore": False,
            }
        ]
    )
    provider = _make_provider(state_path, client1)
    s1 = provider.drain()
    assert s1["created"] == 1
    assert s1["updated"] == 0
    assert s1["unchanged"] == 0

    rows_after_1 = fetch_all_transactions(patched_core)
    assert len(rows_after_1) == 1
    entity_v1 = rows_after_1[0]
    assert not entity_v1["uuid"].startswith("core_")  # plain UUID in DB
    assert entity_v1["version"] == 1
    assert entity_v1["previous_hash"] is None
    assert entity_v1["data"]["amount"] == -25.00
    assert entity_v1["data"]["refs"] == {"billy": "tx-100"}

    # 2. Second drain returning the same unchanged row -> all unchanged, no version bump
    provider.client = FakeBillyClient(
        responses=[
            {
                "transactions": [tx_v1],
                "nextCursor": None,
                "syncCursor": "2026-12-01T08:00:00Z|tx-100",
                "dbEpoch": "epoch-1",
                "hasMore": False,
            }
        ]
    )
    s2 = provider.drain()
    assert s2["created"] == 0
    assert s2["updated"] == 0
    assert s2["unchanged"] == 1

    rows_after_2 = fetch_all_transactions(patched_core)
    assert len(rows_after_2) == 1
    assert rows_after_2[0]["uuid"] == entity_v1["uuid"]
    assert rows_after_2[0]["version"] == 1
    assert rows_after_2[0]["hash"] == entity_v1["hash"]

    # 3. Third drain with changed row (billy_updated_at bumped + edited fields) -> update_data
    tx_v2 = make_tx(
        uid="tx-100",
        amount=-28.50,
        description="Coffee + pastry",
        category="Cafe",
        notes="Adjusted tip",
        updatedAt="2026-12-02T09:30:00Z",
    )
    provider.client = FakeBillyClient(
        responses=[
            {
                "transactions": [tx_v2],
                "nextCursor": None,
                "syncCursor": "2026-12-02T09:30:00Z|tx-100",
                "dbEpoch": "epoch-1",
                "hasMore": False,
            }
        ]
    )
    s3 = provider.drain()
    assert s3["created"] == 0
    assert s3["updated"] == 1
    assert s3["unchanged"] == 0

    rows_after_3 = fetch_all_transactions(patched_core)
    assert len(rows_after_3) == 1
    entity_v2 = rows_after_3[0]
    assert entity_v2["uuid"] == entity_v1["uuid"]  # stable UUID
    assert entity_v2["version"] == 2               # version chain advanced
    assert entity_v2["previous_hash"] == entity_v1["hash"]
    assert entity_v2["data"]["amount"] == -28.50
    assert entity_v2["data"]["description"] == "Coffee + pastry"
    assert entity_v2["data"]["category"] == "Cafe"
    assert entity_v2["data"]["notes"] == "Adjusted tip"
    assert entity_v2["data"]["billy"]["billy_updated_at"] == "2026-12-02T09:30:00Z"


def test_db_epoch_flip_resets_cursor_and_rewalks_idempotently(
    patched_core, state_path
):
    tx1 = make_tx(uid="tx-a", updatedAt="2026-12-01T10:00:00Z")
    tx2 = make_tx(uid="tx-b", updatedAt="2026-12-02T10:00:00Z")
    end_cursor = "2026-12-02T10:00:00Z|tx-b"

    # Initial drain under epoch-1
    provider = _make_provider(
        state_path,
        FakeBillyClient(
            responses=[
                {
                    "transactions": [tx1, tx2],
                    "nextCursor": None,
                    "syncCursor": end_cursor,
                    "dbEpoch": "epoch-1",
                    "hasMore": False,
                }
            ]
        ),
    )
    s1 = provider.drain()
    assert s1["created"] == 2
    assert s1["db_epoch_reset"] is False
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "cursor": end_cursor,
        "db_epoch": "epoch-1",
        "rules": {},
    }

    # DB restored -> epoch flips to epoch-2!
    # First call passes old cursor and receives epoch-2 (empty stale-cursor page);
    # provider must discard it, reset cursor=None, and re-walk from start.
    client2 = FakeBillyClient(
        pages={
            end_cursor: {
                "transactions": [],
                "nextCursor": None,
                "syncCursor": end_cursor,
                "dbEpoch": "epoch-2",
                "hasMore": False,
            },
            None: {
                "transactions": [tx1, tx2],
                "nextCursor": None,
                "syncCursor": "2026-12-02T10:00:00Z|tx-b",
                "dbEpoch": "epoch-2",
                "hasMore": False,
            },
        }
    )
    provider.client = client2
    s2 = provider.drain()

    assert [c["cursor"] for c in client2.calls] == [end_cursor, None]
    assert s2 == {
        "pages": 1,
        "seen": 2,
        "created": 0,
        "updated": 0,
        "unchanged": 2,
        "skipped_deleted": 0,
        "db_epoch_reset": True,
        "rules_seen": 0,
        "rules_selected": 0,
        "rules_stayed_local": 0,
        "rules_skipped_deleted": 0,
        "rules_created": 0,
        "rules_updated": 0,
        "rules_unchanged": 0,
        "rules_criterion_day": sg_today(),
    }
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "cursor": end_cursor,
        "db_epoch": "epoch-2",
        "rules": {},
    }
    rows = fetch_all_transactions(patched_core)
    assert len(rows) == 2
    assert all(r["version"] == 1 for r in rows)


def test_double_mint_backstop_raw_sql_preinsert_updates_never_duplicates(
    patched_core, state_path
):
    """Pre-insert a Transaction entity with refs.billy via raw SQL; drain must
    match it and update in place (never create a duplicate row)."""
    pre_uuid = uid.generate_uuid()
    now = isodatetime.now()
    pre_hash = hash_chain.compute_entity_hash(
        entity_type="Transaction",
        created_at=now,
        updated_at=now,
        previous_hash=None,
    )
    pre_data = {
        "amount": -40.00,
        "currency": "SGD",
        "transaction_date": "2026-12-01",
        "description": "Pre-seeded belief",
        "account": "Personal",
        "category": None,
        "author": "reconcile-step-3",
        "recurrence_id": None,
        "notes": "From bank statement",
        "refs": {"billy": "tx-backstop-1", "statement": "stmt-42"},
        "scopes": [],
    }
    with patched_core() as core:
        core._get_conn().execute(
            """INSERT INTO entity
               (uuid, type, hash, previous_hash, version, created_at, updated_at, data)
               VALUES (?, 'Transaction', ?, NULL, 1, ?, ?, ?)""",
            (pre_uuid, pre_hash, now, now, json.dumps(pre_data)),
        )

    billy_tx = make_tx(
        uid="tx-backstop-1",
        amount=-45.50,
        description="NTUC FairPrice",
        category="Groceries",
        notes="Updated in Billy",
        updatedAt="2026-12-03T15:00:00Z",
    )
    provider = _make_provider(
        state_path,
        FakeBillyClient(
            responses=[
                {
                    "transactions": [billy_tx],
                    "nextCursor": None,
                    "syncCursor": "2026-12-03T15:00:00Z|tx-backstop-1",
                    "dbEpoch": "epoch-1",
                    "hasMore": False,
                }
            ]
        ),
    )

    summary = provider.drain()
    assert summary["created"] == 0
    assert summary["updated"] == 1
    assert summary["unchanged"] == 0

    rows = fetch_all_transactions(patched_core)
    assert len(rows) == 1
    row = rows[0]
    assert row["uuid"] == pre_uuid
    assert row["version"] == 2
    assert row["previous_hash"] == pre_hash
    assert row["data"]["amount"] == -45.50
    assert row["data"]["description"] == "NTUC FairPrice"
    assert row["data"]["category"] == "Groceries"
    assert row["data"]["notes"] == "Updated in Billy"
    assert row["data"]["refs"] == {"billy": "tx-backstop-1", "statement": "stmt-42"}
    assert row["data"]["billy"]["billy_updated_at"] == "2026-12-03T15:00:00Z"


def test_superseded_entity_does_not_block_live_mint(patched_core, state_path):
    with patched_core() as core:
        old_uuid = core.entity.create(
            entity_type="Transaction",
            data={
                "amount": -10.0,
                "currency": "SGD",
                "transaction_date": "2026-12-01",
                "description": "Retired",
                "account": "Personal",
                "category": None,
                "author": "billy-drain",
                "refs": {"billy": "tx-reborn"},
                "scopes": [],
            },
        )
        tomb_uuid = core.entity.create(entity_type="Tombstone")
        core.entity.supersede(old_uuid, tomb_uuid)

    provider = _make_provider(
        state_path,
        FakeBillyClient(
            responses=[
                {
                    "transactions": [make_tx(uid="tx-reborn", amount=-15.0)],
                    "nextCursor": None,
                    "syncCursor": "2026-12-01T12:31:00Z|tx-reborn",
                    "dbEpoch": "epoch-1",
                    "hasMore": False,
                }
            ]
        ),
    )
    summary = provider.drain()
    assert summary["created"] == 1
    assert summary["updated"] == 0

    rows = fetch_all_transactions(patched_core)
    live = [r for r in rows if r["superseded_by"] is None]
    assert len(live) == 1
    assert live[0]["uuid"] != old_uuid
    assert live[0]["data"]["amount"] == -15.0


def test_defensive_skipped_deleted_row(patched_core, state_path):
    deleted_tx = make_tx(uid="tx-del", deletedAt="2026-12-04T00:00:00Z")
    live_tx = make_tx(uid="tx-live")
    provider = _make_provider(
        state_path,
        FakeBillyClient(
            responses=[
                {
                    "transactions": [deleted_tx, live_tx],
                    "nextCursor": None,
                    "syncCursor": "2026-12-01T12:31:00Z|tx-live",
                    "dbEpoch": "epoch-1",
                    "hasMore": False,
                }
            ]
        ),
    )
    summary = provider.drain()
    assert summary["seen"] == 2
    assert summary["created"] == 1
    assert summary["skipped_deleted"] == 1
    rows = fetch_all_transactions(patched_core)
    assert [r["data"]["refs"]["billy"] for r in rows] == ["tx-live"]


# ---------------------------------------------------------------------------
# Provider runtime contract (sync) + TOML config + live in-test HTTP bridge
# ---------------------------------------------------------------------------


def test_sync_runtime_contract_yields_no_facts_and_returns_summary(
    patched_core, state_path
):
    client = FakeBillyClient(
        responses=[
            {
                "transactions": [make_tx(uid="tx-sync-1")],
                "nextCursor": None,
                "syncCursor": "2026-12-01T12:31:00Z|tx-sync-1",
                "dbEpoch": "epoch-1",
                "hasMore": False,
            }
        ]
    )
    provider = _make_provider(state_path, client)

    # Mirrors api/provider_runtime.py: `for yielded in provider.sync(since=since):`
    gen = provider.sync(since="2020-01-01T00:00:00Z")
    yielded = []
    returned = None
    try:
        while True:
            yielded.append(next(gen))
    except StopIteration as stop:
        returned = stop.value

    assert yielded == []
    assert returned == {
        "pages": 1,
        "seen": 1,
        "created": 1,
        "updated": 0,
        "unchanged": 0,
        "skipped_deleted": 0,
        "db_epoch_reset": False,
        "rules_seen": 0,
        "rules_selected": 0,
        "rules_stayed_local": 0,
        "rules_skipped_deleted": 0,
        "rules_created": 0,
        "rules_updated": 0,
        "rules_unchanged": 0,
        "rules_criterion_day": sg_today(),
    }
    assert provider.last_summary == returned
    # Runtime's `since` was ignored; first page sent cursor=None
    assert client.calls[0]["cursor"] is None


def test_toml_config_loading_and_precedence(tmp_path: Path, state_path: Path):
    cfg_file = tmp_path / "billy-importer.toml"
    cfg_file.write_text(
        'base_url = "http://127.0.0.1:9999"\npage_limit = 250\n',
        encoding="utf-8",
    )

    p_from_file = BillyProvider(
        config={"config_path": str(cfg_file), "sync_state_path": str(state_path)}
    )
    assert p_from_file.client._base == "http://127.0.0.1:9999"
    assert p_from_file._page_limit == 250

    p_override = BillyProvider(
        config={
            "config_path": str(cfg_file),
            "sync_state_path": str(state_path),
            "base_url": "http://10.0.0.5:7430",
        }
    )
    assert p_override.client._base == "http://10.0.0.5:7430"
    assert p_override._page_limit == 250


def test_core_path_config_override(core_db_path: Path, open_test_core, state_path: Path):
    client = FakeBillyClient(
        responses=[
            {
                "transactions": [make_tx(uid="tx-corepath-1")],
                "nextCursor": None,
                "syncCursor": "2026-12-01T12:31:00Z|tx-corepath-1",
                "dbEpoch": "epoch-1",
                "hasMore": False,
            }
        ]
    )
    provider = _make_provider(state_path, client, core_path=str(core_db_path))
    summary = provider.drain()
    assert summary["created"] == 1
    rows = fetch_all_transactions(open_test_core)
    assert [r["data"]["refs"]["billy"] for r in rows] == ["tx-corepath-1"]


def test_end_to_end_over_http_bridge(patched_core, state_path):
    tx1 = make_tx(uid="http-tx-1", amount=-19.90, updatedAt="2026-12-01T10:00:00Z")
    tx2 = make_tx(uid="http-tx-2", amount=500.00, kind="income", updatedAt="2026-12-02T10:00:00Z")

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("content-length", 0))
            req = json.loads(self.rfile.read(length))
            assert req["op"] == "inventory"
            args = req["args"]
            if "cursor" not in args:
                result = {
                    "transactions": [tx1],
                    "nextCursor": "2026-12-01T10:00:00Z|http-tx-1",
                    "syncCursor": "2026-12-01T10:00:00Z|http-tx-1",
                    "dbEpoch": "http-epoch-1",
                    "hasMore": True,
                }
            else:
                result = {
                    "transactions": [tx2],
                    "nextCursor": None,
                    "syncCursor": "2026-12-02T10:00:00Z|http-tx-2",
                    "dbEpoch": "http-epoch-1",
                    "hasMore": False,
                }
            body = json.dumps({"ok": True, "result": result}).encode("utf-8")
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        provider = _make_provider(
            state_path,
            base_url=f"http://127.0.0.1:{httpd.server_port}",
            page_limit=1,
        )
        summary = provider.drain()
    finally:
        httpd.shutdown()

    assert summary == {
        "pages": 2,
        "seen": 2,
        "created": 2,
        "updated": 0,
        "unchanged": 0,
        "skipped_deleted": 0,
        "db_epoch_reset": False,
        "rules_seen": 0,
        "rules_selected": 0,
        "rules_stayed_local": 0,
        "rules_skipped_deleted": 0,
        "rules_created": 0,
        "rules_updated": 0,
        "rules_unchanged": 0,
        "rules_criterion_day": sg_today(),
    }
    rows = fetch_all_transactions(patched_core)
    assert [(r["data"]["refs"]["billy"], r["data"]["amount"]) for r in rows] == [
        ("http-tx-1", -19.90),
        ("http-tx-2", 500.00),
    ]
