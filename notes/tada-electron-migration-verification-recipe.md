# tada Legacy Store → §6 Local JSON Store: Migration Verification Recipe (2026-12-14)

**Written BEFORE migration code implementation**, per client-platform spec
§13.2 and slice 5.1 hard fences (decision memo
`notes/billy-tada-phase5-decision-memo.md`; survey of record
`notes/billy-tada-webapp-survey.md`). The live store `~/.local/share/tada/`
is NEVER touched during Slice 5.1: this recipe runs during development on
synthetic fixtures and on a **read-only scratch copy** of the legacy store,
and by the operator at cutover. §13.2: the old backend store stays on disk
untouched until the operator confirms success.

Migration direction: `~/.local/share/tada/` (legacy tada file store) →
`~/.local/share/memogarden/tada/` (§6.1 local JSON store root for slug
`tada`, `store: true` per the app manifest). The verifier is the gate:
the migration is only as done as this document's checks are green.

## 1. Pre-flight & safety invariants

- **Read-only source.** The source root is opened read-only (files and
  directory handles `O_RDONLY`; no create/truncate/rename syscalls on any
  path under source). Any write attempt is a hard abort.
- **No aliasing.** Refuse to run if the target root equals the source
  root (string-resolved comparison, both `realpath`'d) or **nests inside
  it** in either direction (source inside target or target inside source
  — compare resolved path components).
- **Pre-migration source manifest hash.** Before any migration work,
  compute the source manifest: for every file under the source root,
  record (sorted relative POSIX path, byte size, SHA-256 of content);
  hash the canonical manifest itself (algorithm in §3) into a single
  hex digest. This digest is the "source untouched" witness used in §4.
- **Live census reference counts** (2026-12-14 survey + slice census;
  frozen sanity references only — the store is live and drifts, the
  verifier always derives counts from the source it is given):

  | Path under source root | Reference census |
  |---|---|
  | `items/` | ~10,584 files (survey of record: 10,583 = 10,582 `kind:"task"` + 1 `kind:"event"`; 10,526 `status:"confirmed"` + 57 `cancelled`) |
  | `series/` | 17 recurring-series template files |
  | `snapshots/` | 2,341 day-snapshot files |
  | `applied-ops.json` | 118 entries (opId → `{at, result}`, version 1) |
  | `notify/state.json` | fireKey dedup state (key census taken at run) |
  | `import/ticktick-map.json` | 27 open + 10,227 completed |
  | `import/sync-log.jsonl` | TickTick sync log (line census taken at run) |

  Material drift vs these figures at run time is reported, not failed —
  the 1:1 source↔target invariants in §2 are the normative checks.

## 2. Exact mapping table & count invariants

Every row: 1:1 count source↔target (no creations, no drops), content
identity per the stated rule, and lossless `app_local` where noted
(§6.2: tada fields without a Core-schema home ride the single `app_local`
namespace, stripped at the drain wire — never at migration).

| Source (`~/.local/share/tada/`) | Target (`~/.local/share/memogarden/tada/`) | Invariant |
|---|---|---|
| `items/<uid>.json` | `entities/Task/<uid>.json` | 1:1 count; uid preserved as filename and `source_id`; `Task` schema fields populated (`schemas/task.yaml`: source_id, title, kind, status, start_at, …) + lossless `app_local`; a `kind: "event"` item migrates under the **Task** entity with `kind: "event"` (matching the importer passthrough — `providers/tada-importer/tada_importer/translate_entities.py:34`) |
| `series/<uid>.json` | `entities/Recurrence/<uid>.json` | 1:1 count; `rrule` = the template's `recurrenceRule` verbatim (`schemas/recurrence.yaml`); lossless `app_local` |
| `snapshots/<YYYY-MM-DD>.json` | `app_local/snapshots/<YYYY-MM-DD>.json` | 1:1 count; byte-identical or canonical-JSON-identical (§3 algorithm); 100% local — snapshots are NEVER sent to `/mg/drain` (Soil-fact drain gap, see slice plan) |
| `applied-ops.json` | `app_local/applied-ops.json` | entry count identical; key/value canonical JSON identical |
| `notify/state.json` | `app_local/notify/state.json` | key count identical; canonical JSON identical |
| `import/ticktick-map.json` | `app_local/import/ticktick-map.json` | open count identical (27 at census) + completed count identical (10,227 at census); canonical JSON identical |
| `import/sync-log.jsonl` | `app_local/import/sync-log.jsonl` | line count identical; SHA-256 identical (whole file, and per-line if any line fails) |

**Intentionally excluded (web-push retires with `tada.service`)**:
`notify/vapid.json` (VAPID keys at rest) and `notify/subscriptions.json`
(4 live push subscriptions). The verifier asserts both: (a) they are NOT
copied into the target, and (b) they remain untouched in the source
(covered by the §4 manifest-hash check).

**Store scaffolding invariants** (files the SDK creates, verified after
migration):

- `store.json` header: `schema_version: 1`, `app_slug: "tada"`,
  `instance_id: null` (nothing bound yet), a valid `uuid_seed`
  (UUID-format), `created_at` present.
- `remap.json` initialized `{}` — empty: nothing has drained yet.
- `drain_log.ndjson` initialized **empty** (0 lines).
- `journal.ndjson` present (0 or migration-appended entries);
  `tmp/` empty at rest; `blobs/` present (empty — tada carries no blob
  payloads).

## 3. Canonical SHA-256 round-trip & spot-check verification

**Canonical JSON algorithm** (normative for every hash in this recipe):
recursively sort object keys lexicographically; arrays keep order;
`undefined` values (and JSON-absent keys) omitted; UTF-8 encoding of the
serialized result; SHA-256, lowercase hex digest.

**Full-corpus lossless round-trip.** For EVERY migrated
`entities/Task/<uid>.json` and `entities/Recurrence/<uid>.json`, load the
entity, reconstruct the legacy item via `entityToItem(entity)` (the
verifier's inverse of the migration projection — legacy item shape:
uid, kind, title, notes, start, duration, timeZone, status, tags,
recurrenceRule, notify, …), and assert:

```
sha256(canonicalJson(reconstructed)) === sha256(canonicalJson(sourceJson))
```

**Zero mismatches allowed across all ~10,584 items and 17 series.** Any
mismatch is a hard failure listing every offending uid (truncate the
list at 20 in human output; full list in `--json`).

**Targeted category spot-checks** — the verifier locates and reports at
least one item per category below, explicitly, with uid + both hashes:

- (a) plain confirmed floating task (`status:"confirmed"`, no `start`);
- (b) scheduled task with `notify: true` and `recoveries` present;
- (c) `recurrenceOf` materialized occurrence (an item carrying a series
  template's uid in `recurrenceOf`);
- (d) a `kind: "event"` item (the 1 event in the census);
- (e) a `status: "cancelled"` item (57 in the census);
- (f) a `source: "ticktick"` item (provenance preserved in `app_local`);
- (g) a `followedFrom` chain item (if any exist — reported as
  "absent" otherwise, not a failure);
- (h) a recurring series template with `recurrenceRule` (from `series/`);
- (i) the most recent daily snapshot (from `snapshots/`).

Each category either reports a concrete pass (uid + hash pair) or fails
the run when the category was expected present by the live census and
none could be found.

**Core-schema projection spot-check.** For the same spot-checked records,
compute the drained wire projection — `stripAppLocal(entity.payload)` —
and verify it matches the Core schema field universe
(`schemas/task.yaml` / `schemas/recurrence.yaml`): `source_id`, `title`,
`kind`, `status`, `start_at` (UTC ISO or null), `rrule` (Recurrence),
plus the schema's remaining data fields — and contains **NO `app_local`**,
**NO `drain`** (drain provenance namespace is Core-side, added at drain),
**NO `refs.tada`** (minted by Core at drain time, never pre-seeded by the
app).

## 4. Source immutability & idempotency verification

- **Source untouched.** After migration + verification, recompute the
  source manifest hash (§1 algorithm). Assert post-migration hash ==
  pre-migration hash. Any difference proves a write to the source —
  hard failure, and the operator must treat the run as unsafe.
- **Idempotent re-run.** Re-running the migration against the same
  target root MUST succeed with `migrated: 0, skipped: <total>` and an
  identical target manifest hash (same algorithm as §1, computed over
  the target root) + identical counts on every §2 invariant row. This
  proves crash-mid-migration re-entry is safe and the migration is
  deterministic (§6.4 spirit at migration scale).

## 5. CLI command contract

```
node scripts/verify-tada-migration.mjs --source <src> --target <dst> [--json]
```

- `--source` — legacy store root (typically a **scratch copy** during
  development; the live `~/.local/share/tada` only at operator cutover,
  still read-only).
- `--target` — migrated §6 store root to verify.
- `--json` — machine-readable report: every invariant with id, pass/fail,
  expected/actual, and full mismatch lists.

**Exit code 0 only if ALL invariants pass** (every §2 row, §3
round-trip + spot-checks + projection, §4 immutability + idempotency on
the requested run). Non-zero exit otherwise, with exact mismatch
diagnostics: invariant id, expected vs actual, offending paths/uids
(human output truncates lists at 20; `--json` carries everything).

The migration CLI (`scripts/migrate-tada-store.mjs`, Slice C) and the
verifier are separate invocations; the verifier never fixes, repairs, or
mutates anything — verify-only by construction.

---

*Companion: `notes/tada-electron-slice-plan.md` (Slice C implements this
recipe verbatim). Spec anchors: §6.1 layout, §6.2 `app_local`, §13.2
migration + old-store retention, §7.3 wire projection. Census figures are
2026-12-14 references; live counts always derive from the source at run
time.*
