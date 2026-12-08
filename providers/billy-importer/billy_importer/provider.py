"""BillyProvider — drains Billy's transaction ledger into MemoGarden Core
Transaction entities via Billy's HTTP command bridge (`inventory` op).

State & cursor:
- Provider-managed state in ``~/.local/share/memogarden/billy-sync-state.json``:
  ``{"cursor": str|null, "db_epoch": str|null}``.
- The runtime's ``since`` timestamp is accepted and ignored (keyset cursor +
  ``dbEpoch`` are the source of truth, mirroring tada-importer).
- If Billy's ``dbEpoch`` differs from the stored ``db_epoch`` (DB replaced or
  restored), the cursor resets to ``null`` and the drain re-walks from the
  start; ``refs.billy`` deduplication makes the full re-walk safe and
  idempotent.

Upsert semantics:
- Entities are mutable belief snapshots and Billy is state-truth.
- Each page (limit 500 by default) runs inside a single Core transaction:
  missing ``refs.billy`` → ``core.entity.create``; existing row → compare
  the canonical subset ``(amount, transaction_date, description, category,
  notes, billy.billy_updated_at)`` and call ``core.entity.update_data`` only
  when changed, preserving entity UUID and hash/version chain stability.
- The state file advances only after each page commits cleanly.

Runtime contract:
- ``BillyProvider(config)`` + ``sync(since=None)`` mirrors ``TadaProvider``.
- ``sync()`` executes ``drain()`` and yields no Soil facts (the runtime's
  ``for yielded in provider.sync(since=since):`` loop completes cleanly while
  the generator returns the run summary). Callers that want the summary dict
  directly may call ``drain()`` or inspect ``provider.last_summary``.
"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import tomllib
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path

from utils import uid

from billy_importer.client import BillyApiError, BillyClient
from billy_importer.translate import (
    canonical_snapshot,
    merge_transaction_data,
    translate_tx,
)

_DEFAULTS = {
    "base_url": "http://127.0.0.1:7430",
    "page_limit": 500,
    "sync_state_path": "~/.local/share/memogarden/billy-sync-state.json",
    "config_path": "~/.config/memogarden/billy-importer.toml",
    "request_timeout": 30.0,
    "core_path": None,
}

# Safety guard against a pathological server rotating dbEpoch on every request.
_MAX_EPOCH_RESETS = 2


def _load_toml_config(config_path: str | None) -> dict:
    """Load optional operator TOML config (e.g. ~/.config/memogarden/billy-importer.toml).

    Supports top-level keys (``base_url = ...``) and, if present, an optional
    ``[billy]`` section (top-level keys win over ``[billy]``). Missing file
    returns ``{}``.
    """
    if not config_path:
        return {}
    path = Path(config_path).expanduser()
    if not path.is_file():
        return {}
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}
    merged: dict = {}
    section = raw.get("billy")
    if isinstance(section, dict):
        merged.update(section)
    for key, value in raw.items():
        if key != "billy":
            merged[key] = value
    return merged


class BillyProvider:
    """Provider Protocol implementation over Billy's POST /cmd inventory bridge."""

    def __init__(self, config: dict | None = None):
        explicit = dict(config or {})
        if "config_path" in explicit:
            config_path = explicit["config_path"]
        else:
            config_path = _DEFAULTS["config_path"]

        file_cfg = _load_toml_config(config_path)
        merged = {**_DEFAULTS, **file_cfg, **explicit}

        self._sync_state_path = str(Path(merged["sync_state_path"]).expanduser())
        self._page_limit = int(merged["page_limit"])
        self._core_path = (
            str(Path(merged["core_path"]).expanduser())
            if merged.get("core_path")
            else None
        )
        self._core_factory = None  # optional test seam
        self.client = BillyClient(
            merged["base_url"], timeout=float(merged["request_timeout"])
        )
        self.last_summary: dict | None = None

    def _log(self, msg: str) -> None:
        print(f"[billy provider] {msg}")

    # ------------------------------------------------------------------
    # Provider Protocol
    # ------------------------------------------------------------------

    def sync(self, since: str | None = None) -> Iterator[dict]:
        """Run the Billy inventory drain into Core Transaction entities.

        Args:
            since: Ignored — the keyset cursor and ``db_epoch`` in
                ``billy-sync-state.json`` govern pagination.

        Yields:
            Nothing (Core Transaction entities are persisted directly per page
            inside ``drain()``); returns the run summary dict on generator
            completion (also stored on ``self.last_summary``).
        """
        summary = self.drain()
        if False:  # pragma: no cover — preserves generator protocol for runtime
            yield {}
        return summary

    def drain(self) -> dict:
        """Paginate Billy's ``inventory`` op and upsert Core Transaction entities.

        Commits per page and flushes the state file only after each page
        commits cleanly. Returns the run summary dict:
        ``{pages, seen, created, updated, unchanged, skipped_deleted, db_epoch_reset}``.
        """
        state = self._load_state()
        cursor: str | None = state.get("cursor")
        current_epoch: str | None = state.get("db_epoch")

        summary: dict = {
            "pages": 0,
            "seen": 0,
            "created": 0,
            "updated": 0,
            "unchanged": 0,
            "skipped_deleted": 0,
            "db_epoch_reset": False,
        }
        epoch_resets = 0

        while True:
            result = self.client.delta(
                cursor=cursor,
                limit=self._page_limit,
                include_deleted=False,
            )
            result_epoch = result.get("dbEpoch")

            if (
                current_epoch is not None
                and result_epoch is not None
                and result_epoch != current_epoch
            ):
                epoch_resets += 1
                if epoch_resets > _MAX_EPOCH_RESETS:
                    raise BillyApiError(
                        f"dbEpoch changed repeatedly during one drain "
                        f"({current_epoch!r} -> {result_epoch!r})"
                    )
                self._log(
                    f"dbEpoch changed ({current_epoch} -> {result_epoch}); "
                    "resetting cursor for full re-walk"
                )
                summary["db_epoch_reset"] = True
                current_epoch = result_epoch
                if cursor is not None:
                    # The request used a cursor from the previous DB epoch;
                    # discard this response and re-walk from the start.
                    cursor = None
                    continue
            elif current_epoch is None and result_epoch is not None:
                current_epoch = result_epoch

            txs = result.get("transactions") or []
            next_cursor = result.get("nextCursor")
            sync_cursor = result.get("syncCursor")

            if next_cursor is not None and next_cursor == cursor:
                raise BillyApiError(
                    f"inventory pagination did not advance cursor ({cursor!r})"
                )

            page_counts = self._apply_page(txs)

            # Advance cursor only after the page has committed cleanly.
            if next_cursor is not None:
                new_cursor = next_cursor
            elif sync_cursor is not None:
                new_cursor = sync_cursor
            elif txs and txs[-1].get("updatedAt") and txs[-1].get("uid"):
                new_cursor = f"{txs[-1]['updatedAt']}|{txs[-1]['uid']}"
            else:
                new_cursor = cursor

            self._store_state(cursor=new_cursor, db_epoch=current_epoch)

            summary["pages"] += 1
            summary["seen"] += page_counts["seen"]
            summary["created"] += page_counts["created"]
            summary["updated"] += page_counts["updated"]
            summary["unchanged"] += page_counts["unchanged"]
            summary["skipped_deleted"] += page_counts["skipped_deleted"]

            cursor = new_cursor
            if next_cursor is None:
                break

        self.last_summary = summary
        self._log(
            f"drain complete: pages={summary['pages']} seen={summary['seen']} "
            f"created={summary['created']} updated={summary['updated']} "
            f"unchanged={summary['unchanged']} "
            f"skipped_deleted={summary['skipped_deleted']} "
            f"db_epoch_reset={summary['db_epoch_reset']}"
        )
        return summary

    # ------------------------------------------------------------------
    # Core persistence (per-page batch)
    # ------------------------------------------------------------------

    def _open_core(self):
        """Return a Core context manager (explicit path, test seam, or default)."""
        if self._core_factory is not None:
            return self._core_factory()
        if self._core_path is not None:
            from system.core import Core

            conn = sqlite3.connect(self._core_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA busy_timeout = 5000")
            return Core(conn)
        from system.core import get_core

        return get_core()

    def _apply_page(self, txs: list[dict]) -> dict[str, int]:
        """Upsert one page of Billy transactions inside a single Core commit."""
        counts = {
            "seen": 0,
            "created": 0,
            "updated": 0,
            "unchanged": 0,
            "skipped_deleted": 0,
        }
        if not txs:
            return counts

        with self._open_core() as core:
            txn_ctx = core.write_txn() if hasattr(core, "write_txn") else nullcontext()
            with txn_ctx:
                conn = core._get_conn()
                for tx in txs:
                    counts["seen"] += 1
                    if tx.get("deletedAt"):
                        counts["skipped_deleted"] += 1
                        continue
                    billy_uid = tx.get("uid")
                    if not billy_uid:
                        self._log("skipping transaction without uid")
                        continue
                    translated = translate_tx(tx)
                    row = conn.execute(
                        "SELECT uuid, data FROM entity "
                        "WHERE type = 'Transaction' "
                        "AND superseded_by IS NULL "
                        "AND json_extract(data, '$.refs.billy') = ?",
                        (billy_uid,),
                    ).fetchone()
                    if row is None:
                        core.entity.create(entity_type="Transaction", data=translated)
                        counts["created"] += 1
                        continue

                    if isinstance(row, (sqlite3.Row, dict)):
                        raw_uuid, raw_data = row["uuid"], row["data"]
                    else:
                        raw_uuid, raw_data = row[0], row[1]

                    existing_uuid = uid.strip_prefix(raw_uuid)
                    existing_data = (
                        json.loads(raw_data)
                        if isinstance(raw_data, str)
                        else (raw_data or {})
                    )
                    if canonical_snapshot(existing_data) == canonical_snapshot(translated):
                        counts["unchanged"] += 1
                    else:
                        merged = merge_transaction_data(existing_data, translated)
                        core.entity.update_data(existing_uuid, merged)
                        counts["updated"] += 1
        return counts

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def _load_state(self) -> dict:
        path = Path(self._sync_state_path)
        if not path.exists():
            return {"cursor": None, "db_epoch": None}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"cursor": None, "db_epoch": None}
        return {
            "cursor": data.get("cursor"),
            "db_epoch": data.get("db_epoch"),
        }

    def _store_state(self, cursor: str | None, db_epoch: str | None) -> None:
        path = Path(self._sync_state_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"cursor": cursor, "db_epoch": db_epoch}, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.replace(tmp_name, path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
