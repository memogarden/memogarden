# Slice 5.1b — design decisions (implementing session, 2026-12-14)

Supplements `notes/tada-electron-companion-fact-drain-ruling.md` (the
operator rulings R1–R3 remain the design of record). This file commits the
implementing session's derived decisions so subagent specs trace to a
committed artifact. Contract facts cited here were verified against
api `ac67add`, system `40849fb`, tada `2f3bb53`.

## Platform fact-drain lane (api + system)

1. **Per-record discriminator** (ruling left this open): record `type` ∈
   `DRAINABLE_FACT_TYPES = {"Event", "Note"}` → fact path; entity types
   (existing `DRAINABLE_ENTITY_TYPES`) → entity path unchanged; anything
   else → `rejected`. `DrainRequest.records` stays `list[dict]` raw
   (per-record problems are reported, never batch-400).
2. **Fact wire record**: `internal_uuid`, `type`, `op` (only `"create"`
   valid — facts immutable; amend → `rejected`), `payload` = `{data` (dict,
   required), `metadata` (dict, optional), `canonical_at` (string,
   optional), `relations` (list, optional, same entry validation as
   entities)`}`. Collision guards mirrored onto metadata: payload
   `metadata.refs.<app_id>` and `metadata.drain` → `rejected`; payload
   `metadata.source`, if present, MUST equal `app_id` → else `rejected`.
3. **Server overlay**: minted fact keeps `payload.data` UNTOUCHED; server
   writes `metadata.refs.<app_id> = internal_uuid` (idempotency key,
   ruling R1) and `metadata.drain` = the same provenance block entities
   get (`_drain_provenance`: device_label?, client_created_at?,
   client_updated_at?). `canonical_at` preserved from the payload; absent
   → `realized_at` (now), matching `handle_add` semantics.
4. **Resolution order per fact record**:
   a. own-lane replay: `Soil.find_fact_by_ref(app_id, internal_uuid)`
      (new system fn; `json_extract(metadata,'$.refs."<key>"')`,
      superseded-excluded, ambiguous → ValueError) → hit: `duplicate`
      **carrying `global_uuid`**;
   b. cross-lane ADOPT: `Soil.find_fact_by_source(source=app_id,
      source_id, day?, item_type)` (new system fn; Event matches
      `data.source_id`, Note matches `metadata.task_source_id` — the
      importer's historical key; `day` filters on `metadata.day` when the
      payload carries it; superseded-excluded; ambiguous → ValueError)
      → hit: `duplicate` carrying the existing `soil_` uuid;
   c. otherwise mint via the importer persistence path (`Fact` dataclass +
      `soil.create_fact`, `generate_soil_uuid`) → `mapped`.
5. **DAY in the adopt key** (refines R1's `(metadata.source,
   data.source_id)`): recurring tasks yield multiple Event facts per uid
   (one per day) and Notes repeat `task_source_id` across days, so
   source+source_id alone is ambiguous. `metadata.day` is in every
   importer-shaped payload; when present it narrows the lookup; a lookup
   that is ambiguous without it → the record is `rejected`
   ("ambiguous source ref"), NEVER mint-on-ambiguity.
6. **Result `via` field**: results gain optional `via: "ref" | "adopt" |
   "mint"` (additive, observability; consumers must ignore unknown
   fields). `duplicate`/`mapped` results for facts always carry
   `global_uuid` (remap re-derivation depends on it).
7. **Relations**: `payload.relations` resolve overlay (in-batch, soil
   uuids) → `find_fact_by_ref` → adopt-lookup → else `deferred` —
   deferral semantics mirror the entity lane verbatim (record not
   applied). Relation rows built exactly like the importer runtime
   (`SystemRelation`, days-since-epoch `created_at`).
8. **Facts live in the soil DB, not `core.write_txn`**: Core owns the
   entity connection only (`system/core/__init__.py` has no `.soil`);
   the handler mints fact records inside `get_soil()` (the same accessor
   `api/handlers/soil.py` uses) with `Soil.write_txn` around the
   fact-record loop. Per-record atomicity is preserved (a fact record
   touches only the soil DB).
9. **Scope consistency invariant**: drained facts' scope outcome MUST
   match what the importer lane produces for the same translation
   (verify `provider_runtime._inherit_*_scopes` outcome for tada facts;
   mirror it; document the outcome in the slice report).
10. **System additions**: `Soil.find_fact_by_ref(ref_key, ref_value)` and
    `Soil.find_fact_by_source(...)` in `system/soil/database.py`,
    mirroring `EntityOperations.find_by_ref` conventions (ref-key regex,
    parsed-dict return, ValueError on ambiguity/invalid input,
    superseded-excluded by default).

## Appkit fact records + snapshot feeder (tada)

11. **Feeder hook**: `DrainClient` gains an optional async fact-source
    hook; fact records merge into the pending set BEFORE topological
    ordering (Event before its Note via the existing Kahn ordering —
    Notes carry `payload.relations = [{relation_type: "contained_by",
    target: <Event internal uuid>}]`).
12. **Deterministic internal uuids** (replay safety): Event
    `` `<uid>::<day>` ``; Note `` `<uid>::<day>::note` ``. Payload keeps
    the importer shape EXACTLY (`translate.py` is the shape of record):
    Event `data.source_id` = raw uid, `metadata.day` = snapshot date,
    `metadata.status` = outcome-mapped, `metadata.resolved_at` = entry
    `at`; Note `data = {description}`, `metadata.task_source_id` = uid.
    `canonical_at` per translate: resolved_at when completed else
    (start or resolved_at). Remap VALUES for facts are `soil_`-prefixed;
    keys stay plain internal uuids.
13. **Fact remap re-derivation**: `reconcileRemapLoss` extends its Core
    re-derivation to also query facts (`metadata.refs.<app_id>`; verify
    `handle_query_facts` supports nested dotted paths — extend its path
    builder if not, small in-slice api change). Facts are not store
    entities, so §7.2 local read-only gating is unaffected.
14. **Cursor**: `app_local/drain-facts-cursor.json` — `{last_day,
    boundary drained-set}`; advance only after batch ack (write-after-ack,
    like drain_log); rebuilds are deterministic so kill-9 replay is
    duplicate-safe. Feeder runs in the Electron main inside the existing
    drain triggers (on-launch / periodic / manual).
15. **Collision guard**: the feeder rejects (bug-guard) any record whose
    payload would carry `metadata.refs.<app_id>` or `metadata.drain`.

## Companion viewer (tada packages/web)

16. **Dual build outputs** — zero shell surgery (§12.3 ratified shell,
    P4 clock): `dist/` stays root-anchored for the Electron runtime
    (byte-compat discipline; existing 366 web tests untouched); new
    `dist-webapp/` built with `base = /apps/tada/` (readly pattern:
    single `APP_BASE` source anchoring vite base, SW URL/scope, and the
    webapp manifest). `memogarden.app.yaml` gains `webapp` in `modes`;
    `entry.webapp` → the webapp build dir. `sw.js` under `dist-webapp/`
    is the path-scoped worker (platform sends
    `Service-Worker-Allowed: /apps/tada/`); `dist/` keeps the legacy PWA
    worker. Login = platform BFF `/auth/session` cookie lane (readly
    pattern: CSRF double-submit, auth-death watch, LoginPanel).
17. **Data lane**: webapp runtime reads drained Task/Recurrence via
    `POST /mg` queries over the BFF cookie (v1 = entities only; fact
    rendering is a documented follow-up). Adapter maps Core entity data →
    the tada UI item model; degrade-not-fabricate on missing fields.
    No writes, no push, no `/cmd` in webapp runtime; Electron runtime
    unchanged (store-direct). Offline = IndexedDB cache of the last load
    (§5.3 read-cache posture).
18. **Packaging**: tada gains `scripts/package-app.mjs` (readly port):
    yaml verbatim + `dist-webapp/` → `<out>/tada/`; refuses a
    root-anchored dist. Prod `apps_dir` install = operator overlap-window
    step (fences) — we deliver the package + the exact install command in
    the slice report.

## Sequencing / verification

19. Phase order: platform lane (api+system) → appkit+feeder → companion →
    E2E ×2 (scratch 17400/18600; `API_REPO` must point at the api
    WORKTREE and the system worktree must ride `PYTHONPATH` through
    `boot.sh`'s env scrub so scratch runs the new lane). Merges to mains
    happen only after E2E ×2 green (system-behavior merge gate); feat
    branches push as they land.
