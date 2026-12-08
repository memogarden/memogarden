"""Shared test fixtures: isolated temp Core SQLite database (no live DB),
scripted FakeBillyClient, and sample Billy transaction row factories."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from system.core import Core

from billy_importer.client import BillyApiError

_ENTITY_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS entity (
    uuid TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    hash TEXT NOT NULL,
    previous_hash TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    group_id TEXT,
    superseded_by TEXT,
    superseded_at TEXT,
    derived_from TEXT,
    data JSON NOT NULL,
    FOREIGN KEY (group_id) REFERENCES entity(uuid),
    FOREIGN KEY (superseded_by) REFERENCES entity(uuid),
    FOREIGN KEY (derived_from) REFERENCES entity(uuid)
);

CREATE INDEX IF NOT EXISTS idx_entity_type ON entity(type);

CREATE UNIQUE INDEX IF NOT EXISTS idx_entity_tx_refs_billy
ON entity(json_extract(data, '$.refs.billy'))
WHERE type = 'Transaction'
  AND superseded_by IS NULL
  AND json_extract(data, '$.refs.billy') IS NOT NULL;
"""


def make_tx(
    uid: str = "billy-tx-001",
    *,
    kind: str = "expense",
    date: str = "2026-12-01",
    occurredAt: str = "2026-12-01T12:30:00Z",
    amount: float = -45.50,
    currency: str = "SGD",
    baseCurrency: str = "SGD",
    exchangeRate: float | None = 1.0,
    convertedAmount: float | None = -45.50,
    fxStatus: str | None = "exact",
    fxDate: str | None = "2026-12-01",
    accountId: str = "acc-1",
    account: str = "Personal",
    categoryId: str | None = "cat-food",
    category: str | None = "Food",
    description: str | None = "Grocery run at NTUC",
    notes: str | None = "Weekly groceries",
    source: str | None = "manual",
    importKey: str | None = None,
    recurrenceOf: str | None = None,
    occurrenceIndex: int | None = None,
    createdAt: str = "2026-12-01T12:31:00Z",
    updatedAt: str = "2026-12-01T12:31:00Z",
    deletedAt: str | None = None,
) -> dict:
    """Build one Billy inventory transaction row in Billy's camelCase wire shape."""
    return {
        "uid": uid,
        "kind": kind,
        "date": date,
        "occurredAt": occurredAt,
        "amount": amount,
        "currency": currency,
        "baseCurrency": baseCurrency,
        "exchangeRate": exchangeRate,
        "convertedAmount": convertedAmount,
        "fxStatus": fxStatus,
        "fxDate": fxDate,
        "accountId": accountId,
        "account": account,
        "categoryId": categoryId,
        "category": category,
        "description": description,
        "notes": notes,
        "source": source,
        "importKey": importKey,
        "recurrenceOf": recurrenceOf,
        "occurrenceIndex": occurrenceIndex,
        "createdAt": createdAt,
        "updatedAt": updatedAt,
        "deletedAt": deletedAt,
    }


class FakeBillyClient:
    """Scripted stand-in for BillyClient (no network).

    ``pages`` maps ``cursor`` (``None`` for first page) to either a result dict
    or an Exception to raise. Alternatively, pass ``responses`` as a list of
    results/exceptions popped in FIFO order.
    """

    def __init__(
        self,
        *,
        pages: dict[str | None, dict | Exception] | None = None,
        responses: list[dict | Exception] | None = None,
    ):
        self.pages = dict(pages or {})
        self.responses = list(responses) if responses is not None else None
        self.calls: list[dict] = []

    def delta(
        self,
        cursor: str | None = None,
        limit: int = 500,
        include_deleted: bool = False,
    ) -> dict:
        self.calls.append(
            {
                "cursor": cursor,
                "limit": limit,
                "include_deleted": include_deleted,
            }
        )
        if self.responses is not None:
            if not self.responses:
                raise BillyApiError("no more scripted responses")
            nxt = self.responses.pop(0)
        else:
            if cursor not in self.pages:
                raise BillyApiError(f"unscripted cursor: {cursor!r}")
            nxt = self.pages[cursor]
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


@pytest.fixture
def core_db_path(tmp_path: Path) -> Path:
    """Isolated temp SQLite Core database with the entity table + partial unique index."""
    db_path = tmp_path / "core.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(_ENTITY_SCHEMA_SQL)
    conn.commit()
    conn.close()
    return db_path


@pytest.fixture
def open_test_core(core_db_path: Path):
    """Factory opening a fresh system.core.Core against the isolated test DB."""

    def _factory() -> Core:
        conn = sqlite3.connect(str(core_db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return Core(conn)

    return _factory


@pytest.fixture
def patched_core(monkeypatch, open_test_core):
    """Monkeypatch system.core.get_core to use the isolated test SQLite DB."""
    import system.core

    monkeypatch.setattr(system.core, "get_core", open_test_core)
    return open_test_core


@pytest.fixture
def state_path(tmp_path: Path) -> Path:
    return tmp_path / "billy-sync-state.json"


def fetch_all_transactions(open_core) -> list[dict]:
    """Read all Transaction rows from the isolated Core DB with parsed JSON data."""
    with open_core() as core:
        rows = core._get_conn().execute(
            "SELECT uuid, type, hash, previous_hash, version, superseded_by, data "
            "FROM entity WHERE type = 'Transaction' ORDER BY created_at ASC, rowid ASC"
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["data"] = json.loads(item["data"])
        out.append(item)
    return out
