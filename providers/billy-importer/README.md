# billy-importer

Drains transactions from Billy into MemoGarden Core as mutable **Transaction**
entities (`schemas/types/entities/transaction.schema.json`), keyed by
`refs.billy`. Registered provider name: `billy`.

## Architecture & Rulings

- **Source**: Billy's HTTP command bridge (`POST /cmd`, op `inventory`) —
  never Billy's SQLite store files. Billy may move to another LAN machine or
  a cloud host; pointing the drain elsewhere is a `base_url` config change.
- **No-auth caveat**: Billy's command bridge currently has **no auth** —
  keep `base_url` localhost-bound (`http://127.0.0.1:7430`) until Billy grows
  credentials.
- **Upsert ruling (mutable entities, Billy is state-truth)**: Core
  `Transaction` entities are mutable belief snapshots, and Billy is the
  source of truth for drained rows. On each page (limit `500`), every row is
  matched against live Transaction entities via
  `json_extract(data, '$.refs.billy') = ?`:
  - Missing → `core.entity.create(entity_type="Transaction", data=...)`
  - Present → compare the canonical subset
    `(amount, transaction_date, description, category, notes, billy.billy_updated_at)`
    and call `core.entity.update_data` **only when changed**, preserving the
    entity UUID and hash/version chain.
  - Non-Billy sibling keys under `refs`, an existing Core `recurrence_id`,
    and an existing `scopes` list are preserved across updates.
- **Sign & field conventions**: Billy signs expenses negative and income
  positive, matching MemoGarden's `Transaction` schema verbatim. `account`
  and `category` are strings-only (`category` and `notes` may be `null`).
  Drained transactions are authored as `"billy-drain"`, carry
  `refs: {"billy": "<uid>"}`, and land with `scopes: []` (public/unscoped —
  drained transactions never enter triage). Billy's provenance and FX/source
  metadata live under the nested `billy` object (snake_case, nulls preserved)
  so top-level schema fields stay clean.

## Cursor & `dbEpoch` Semantics

Provider-managed state lives in
`~/.local/share/memogarden/billy-sync-state.json`:

```json
{
  "cursor": "2026-12-08T10:15:00Z|019abc...",
  "db_epoch": "e4f2c1..."
}
```

- The provider runtime's `since` timestamp is accepted and ignored — Billy's
  keyset cursor (`<updatedAt>|<uid>`) and `dbEpoch` govern pagination.
- Pages are fetched with `limit=500` and `includeDeleted=false` until
  `nextCursor` is `null`.
- **Per-page commit & state durability**: each page runs in a single Core
  write transaction; the state file is atomically updated **only after** the
  page commits cleanly. A mid-page or mid-batch failure rolls back the failed
  page and leaves the cursor at the last committed page.
- **`dbEpoch` reset**: if Billy's `dbEpoch` differs from the stored
  `db_epoch` (Billy's database was replaced or restored), the provider
  discards the stale-cursor response, resets `cursor` to `null`, records the
  new epoch, and performs a full re-walk. `refs.billy` deduplication makes
  the re-walk safe and idempotent.

## Configuration

Optional operator config file at `~/.config/memogarden/billy-importer.toml`:

```toml
# Billy HTTP command bridge — keep localhost-bound (bridge has no auth).
base_url = "http://127.0.0.1:7430"

# Optional overrides (shown with defaults):
# page_limit = 500
# request_timeout = 30.0
# sync_state_path = "~/.local/share/memogarden/billy-sync-state.json"
```

Precedence: built-in defaults < `~/.config/memogarden/billy-importer.toml` <
provider registry `config` JSON.

| key | default | meaning |
|---|---|---|
| `base_url` | `http://127.0.0.1:7430` | Billy HTTP bridge root |
| `page_limit` | `500` | max rows per `inventory` page |
| `sync_state_path` | `~/.local/share/memogarden/billy-sync-state.json` | keyset cursor + `db_epoch` state file |
| `config_path` | `~/.config/memogarden/billy-importer.toml` | optional TOML config file |
| `request_timeout` | `30.0` | per-request HTTP timeout (seconds) |
| `core_path` | runtime default (`get_core()`) | explicit Core SQLite path override |

## Provider Registration

```bash
memogarden register provider \
  --name billy \
  --module billy_importer.provider \
  --class BillyProvider \
  --interval 3600 \
  --description "Billy transaction drain (belief snapshots)"
```

### Importability (`.pth`)

The module must be importable in the API server's virtualenv — drop a
one-line `billy_importer.pth` in
`memogarden-api/.venv/lib/python3.14/site-packages/` pointing at this
checkout (same mechanism as `tada_importer` and `gmail_importer`):

```text
/home/kureshii/memogarden/providers/billy-importer
```

Then restart `memogarden.service`. The origin pin allowlists the workspace
`providers/` root.

## Tests

```bash
PYTHONPATH=providers/billy-importer \
  memogarden-api/.venv/bin/python -m pytest providers/billy-importer/tests -q
```
