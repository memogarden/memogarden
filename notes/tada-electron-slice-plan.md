# Slice 5.1 — tada Electron vertical: architecture & slice plan (2026-12-14)

Implementation plan for operator ruling 2026-12-14 (decision memo
`notes/billy-tada-phase5-decision-memo.md`): slice 5.1 = the tada Electron
vertical, piloting the §12 shell template and the `@memogarden/appkit`
store/drain SDK against a real first consumer. Authoritative contract:
`plan/client_platform_specification_v0_1.md` §4–§8, §10.3, §12, §13.1–§13.2,
Appendix A. Facts-of-record: `notes/billy-tada-webapp-survey.md` (tada
`main` `2f276b9`). All line refs below were re-verified on the live tree
2026-12-14. **Companion document:** the migration verification recipe
(`notes/tada-electron-migration-verification-recipe.md`) — written before
migration code per §13.2, and implemented verbatim by Slice C's verifier.

Hard fences for every slice: no builds or writes in the primary checkout
`~/ngjunsiang/tada`; no touching `~/.local/share/tada`; `scripts/sync-ticktick.mjs`
stays byte-identical; cutover (unit retirement, Access teardown, tunnel
re-point) is operator-gated and NOT in this slice.

## 1. Verified baseline & environment facts

- **Worktree**: `/home/kureshii/memogarden/.wt/tada-electron`, branch
  `feat/electron-vertical`, branched off tada `main` `2f276b9` (HEAD ==
  merge-base with origin/main — no slice commits yet), clean tree,
  awt-registered (agent `zcode`, task "slice 5.1 tada Electron vertical").
  The primary checkout is NEVER built or touched: `tada.service`
  (`ExecStart=%h/.local/bin/tada serve --port 7427`) holds
  `~/.local/share/tada` open and serves `packages/web/dist` per-request
  with `cache-control: no-cache` (`packages/adapters/src/serve.ts:220-222`,
  `:530-533`) — a build there ships prod instantly (survey gotcha 1).
- **Baseline tests** (worktree, recorded at slice planning; re-baseline
  before Slice A): `@tada/core` 88/88, `@tada/adapters` 82/82, `@tada/web`
  340/340 — **510/510 passing**.
- **System Electron on Arch**: `electron41 41.10.7-2` (pacman),
  `/usr/bin/electron41` → `/usr/lib/electron41/electron` (version file:
  41.10.7); Chromium 146, Node 24.18.0, ABI 145 (recorded facts).
  Playwright `playwright-core 1.65.2` (pinned in the worktree's
  `node_modules`) `_electron.launch` verified live against this binary
  under `xvfb-run` — real-browser E2E is feasible without any packaged
  Electron download.
- **Keyring**: active backend on this host is KDE Wallet — `kwalletd6`
  running via D-Bus activation (`dbus-:1.2-org.kde.kwalletd6@0.service`
  active), plus `secret-tool` installed (`/usr/sbin/secret-tool`).
  **Zero native C++ addons required**: Electron `safeStorage` covers
  key-at-rest, with a fail-closed refusal when the backend degrades to
  `basic_text` (plaintext), a `secret-tool` fallback lane, and a pluggable
  test keyring adapter for unit tests.
- **Ports**: scratch harness uses `17400` (platform) + `18600` (legacy);
  prod `7400`/`8600`/`7427`/`7430` are untouched by every slice.
- **Live-runtime merge safety**: `scripts/sync-ticktick.mjs` is spawned
  **from source** by the live `tada.service` (`serve.ts:225` resolves it
  three directories up from the running dist file, i.e. inside the primary
  checkout) and by the 21:30 TickTick automation. Consequence: the slice
  keeps `scripts/sync-ticktick.mjs` **byte-identical**, and the Electron
  app implements its TickTick lane **inside `packages/electron`** — no
  HTTP `POST /reload` (survey call-site #4: `/reload` is consumed only by
  the sync script, never by the SPA).

## 2. Recorded open decisions & proposals

**Appkit SDK repo home (proposal).** During the pilot, the SDK is built as
a zero-tada-dependency workspace package `packages/appkit` (npm name
`@memogarden/appkit`, §5.1) inside the tada worktree. Proposed durable
home: a new sibling repo `~/memogarden/memogarden-appkit`
(`github.com/memogarden/memogarden-appkit`), extracted before Slice 5.2
(billy) so billy consumes it like `memogarden-client`/`memogarden-utils`.
Structural repo creation awaits operator lookover; until then it lives in
the worktree only.

**Electron shell-template scaffold (proposal).** Built as a
zero-tada-dependency `packages/electron-shell-template/` inside the worktree
during the pilot; proposed durable home: `templates/electron-shell/` inside
`memogarden-appkit`, copied per-app at scaffold time (per-app copy, not a
shared runtime dependency — §12.3).

**Drain auth.** A fresh `client_app` API key is enrolled via RFC-018
native enrollment (`POST /auth/enrollments`, `target_class: "client_app"`,
`provider_name: "tada"`; §10.3 pending→review→mint against Core,
`identity=none` mode), requesting `capabilities: ["mg_api", "sse",
"app_drain"]` (the client capability set — `api/middleware/capabilities.py:13`;
`app_drain` → `semantic.drain`, `:40`). The key is stored via the
appkit credential adapter (OS keyring, never plaintext). The **existing**
`MEMOGARDEN_TRIGGER_KEY` in `~/.config/memogarden/agents.d/tada-serve.env`
is an unbound `provider_run`-only key: `POST /mg/drain` rejects it
(`drain_unbound_key` — `api/handlers/drain.py:210`; missing capability —
`capability_denied`, `api/middleware/decorators.py:138`). It retires
together with `tada.service` at cutover.

**Toolchain & `electron_major` pin.** The app manifest `memogarden.app.yaml`
(§4.1) declares:

```yaml
slug: tada
modes: [electron]
store: true
electron_major: ">=41 <43"
entry:
  electron: packages/electron/dist/main.js
  webapp: packages/web/dist/        # kept populated: api/apps.py manifest
                                    # validation passes if ever inspected
```

Local origin = **`app://tada`** — the §12.2 custom standard privileged
scheme alternative (secure-context, SW-capable, **zero open loopback TCP
ports**, unlike the served PWA today). One origin, declared, per §12.2.
`electron_major` is validated at launch against the running major;
mismatch refuses to start (exit code 2) and directs to the package
manager (§4.1, §12.1). Range `">=41 <43"` tracks the system package's
major bumps without pinning to one.

**Critical platform contract finding — Soil-fact drain gap.** `POST
/mg/drain` v0.1 accepts **Core entities only**:
`DRAINABLE_ENTITY_TYPES = BASELINE_ENTITY_TYPES − {"Scope"}`
(`api/handlers/drain.py:67`) = Transaction, Recurrence, Task, Artifact,
Label, Entity, ConversationLog, Calendar — it does **NOT** accept Soil
facts (`Event`, `Note`; those ride `POST /mg op:"add"`, whose
`AddRequest` is `op/type/data` with **no idempotency key** —
`api/schemas/semantic.py:153`). This pins the slice's data disposition:

- `items/` → `entities/Task/<uid>.json` — Core `Task` schema
  (`schemas/task.yaml`: source_id, title, kind, status, start_at, …),
  tada-specific fields lossless under `app_local` (§6.2), `app_local`
  stripped at the drain wire → drains via `POST /mg/drain` as
  `type: "Task"`. The `kind: "event"` item is preserved under the Task
  entity with `kind: "event"` (matching the importer passthrough —
  `providers/tada-importer/tada_importer/translate_entities.py:34`).
- `series/` → `entities/Recurrence/<uid>.json` — Core `Recurrence`
  schema (`schemas/recurrence.yaml`: source_id, title, kind, rrule, …),
  `rrule` = the item's `recurrenceRule` verbatim, lossless `app_local` →
  drains as `type: "Recurrence"`.
- `snapshots/` → `app_local/snapshots/<YYYY-MM-DD>.json` inside the §6
  store root — **100% preserved locally, NOT sent to `/mg/drain`**. The
  importer's snapshot→Event/Note fact lane (`contained_by` ontology)
  is retired with the importer (§7.1) and nothing replaces it yet:
  draining snapshot facts through `op:"add"` would violate §7.5's
  `kill -9` duplicate-free replay (no idempotency key), so **snapshot
  Soil-fact drain is recorded as a tracked follow-up / cutover-checklist
  decision** (platform-side: an idempotent fact-drain lane), never
  bolted on non-idempotently.
- **Relations**: `recurrence_of` / `follows_from` are emitted in the
  drain record's `payload.relations` **only when the target uid exists in
  the local store or `remap.json`** — Core's unresolvable-internal-target
  semantics defer (and do not apply) the whole record, so ancient orphan
  TickTick refs must not be emitted as relations or they would defer
  forever. The raw string fields (`recurrenceOf`/`followedFrom`) stay
  preserved inside `payload` regardless, so no information is lost.
  Cycle-safe topological ordering (referenced before referencing) keeps
  deferral rare (§7.3).

**§7.2 read-only-after-drain vs live Core edits.** Once a record drains,
its local copy is a read-only cache (§7.2: never mutate locally, never
re-pull into the store). The slice resolves the tension with tada's live
editing flows as follows:

- **Undrained records** mutate locally in the `@memogarden/appkit`
  `LocalStore` and drain on the §7.2 triggers (launch / periodic /
  manual "Sync now").
- **Already-drained records** (`remap.json` holds the `global_uuid`):
  local mutation throws `DrainedRecordReadOnlyError` by default (§7.2
  guard). When **connected**, `TadaAppkitStore` commits edits to Core
  **first** via live `POST /mg op:"edit"` (`target: global_uuid`,
  `set: <Core-schema fields>`) and refreshes the read-only local cache
  only after a 200 OK — Core stays the truth for drained data, the local
  copy never diverges. When **offline**, explicit user edits of drained
  records **fail closed** with clear UI feedback (§7.2: offline edits of
  drained records are a v1 non-goal); the read-only rollover sweep skips
  drained items so offline viewing and rollover never crash, while new
  offline items still create locally + queue for the next drain
  seamlessly (the store doubles as the outbox, §7.2).

## 3. Slice breakdown (A, B, C, D) & verification gates

### Slice A — Electron shell template + manifest + validator

`packages/electron-shell-template/` (zero tada imports) +
`memogarden.app.yaml` + the `electron_major` range validator.

- §12.3 scaffold: `contextIsolation: true`, `nodeIntegration: false`,
  `sandbox: true`, thin preload bridge exposing ONLY
  `window.memogardenAppkit` (typed appkit API surface, nothing else),
  `destroy()`-don't-hide window lifecycle (Appendix A), minimal menu,
  zero embedded secrets (§12.3: authority = api key in keyring).
- Appendix-A memory levers wired by default:
  `--js-flags="--max-old-space-size=192 --max-semi-space-size=4"`,
  `disable-features=BFCache,Translate,Autofill,MediaRouter`,
  `setSpellCheckerEnabled(false)`, `app.disableHardwareAcceleration()`
  (verify scroll feel before keeping), PSS measured not RSS.
- `app://tada` privileged scheme handler registered as a standard secure
  scheme; scheme handler serves the web bundle read-only.
- `electron_major` launch gate: parse range, compare running major,
  refuse launch with exit code 2 on mismatch (§4.1 normative).
- **Gate**: unit tests + typecheck green; template launches the real
  `/usr/lib/electron41/electron` under `xvfb-run` with a stub page;
  major-mismatch refusal exercised both ways.

### Slice B — `@memogarden/appkit` SDK (zero `@tada/*` imports)

`packages/appkit/`, npm `@memogarden/appkit`. Modules and their contract
anchors:

- **`store`** (§5.2 store adapter; §6): §6.1 layout — `store.json` header
  `{schema_version, app_slug, instance_id, uuid_seed, created_at}`,
  `entities/<type>/<uuid>.json` per-entity files, `journal.ndjson`
  crash-recovery (replay entries whose target files are missing/stale,
  then truncate; size-threshold rotation), `remap.json`, `drain_log.ndjson`,
  `blobs/`, `tmp/`, plus the slice's `app_local/` directory for
  app-local-forever files (snapshots journal, applied-ops, notify state,
  import state — all inside the root per §6.1 "MUST NOT write outside
  it"). Atomic write discipline: `tmp/` → fsync → rename → journal append
  (the tada `items/<uid>.json` precedent, spec:358-359). §6.2 opaque
  UUIDs + single `app_local` payload namespace, stripped at drain. §6.4
  deterministic, offline, idempotent migrations gated on
  `tmp/migrations.ledger`, fail-closed on unknown future version or
  corruption (refuse to run; explicit operator-visible reset only). §7.2
  read-only-after-drain guard (`DrainedRecordReadOnlyError`) +
  `refreshDrainedCache` for post-edit cache refresh.
- **`drain`** (§7.2–§7.5): launch/periodic/manual triggers; topological
  dependency ordering (referenced before referencing) with cycle
  deferral; chunking ≤1000 records (§7.3); `app_local` strip +
  collision guard on drain-owned namespaces (`drain`, `refs.<app_id>`);
  relation remapping via remap; `drain_log.ndjson` write-before-POST,
  atomic `remap.json` at ack time, crash-resume replay of unacked
  batches, fail-closed if `remap.json` is missing and
  unreconcilable from `drain_log` + Core lookup (double-mint protection,
  §7.4); `op: "create"` and `op: "amend"`; batch idempotency on internal
  uuids (`duplicate` is success).
- **`connection`** (§8.1): `~/.config/memogarden/instances.json` shared
  registry, default + per-app overrides, resolution override > default,
  lockfile-guarded writes, `instance_id` pinning with fail-closed
  mismatch until user confirms (possible re-point or spoof, §8.1).
- **`credential`** (§5.2, §2.2): OS-keyring adapter via Electron
  `safeStorage`, fail-closed guard when backend is `basic_text`
  (plaintext refusal), `secret-tool` fallback lane, pluggable test
  keyring for unit tests. Only path by which key material reaches disk.
- **`auth`** (§10.3): RFC-018 native enrollment against
  `POST /auth/enrollments` (`target_class`, `provider_name`,
  requested capabilities) + `GET /-/health` `identity_mode` discovery
  (§8.2 — clients MUST learn it, never assume).
- **`core`**: `POST /mg` `get` / `query` / `edit` over `X-API-Key`
  (`mg_api` capability) — the live-read and drained-edit lane.
- **`discovery`** (§9.2): typed URL/IP entry (primary for tada) +
  graceful mDNS `_memogarden._tcp.local.` browse where available.

**Gate**: thorough unit tests including simulated `kill -9` mid-drain
recovery (§7.5 ratification criterion: zero duplicates, zero losses),
corrupt-store / future-schema fail-closed, remap-loss fail-closed,
`instance_id` mismatch fail-closed, dependency ordering & cycle deferral,
keyring `basic_text` refusal, and a **zero-tada-import enforcement test**
(`@tada/*` must not appear in the appkit import graph — it must be
extractable to its own repo unchanged).

### Slice C — tada port: `@tada/electron` + web bridge + migration CLI

`packages/electron/` (`@tada/electron`) + `packages/web` Electron bridge +
one-time migration CLI + the stale unit-mirror hygiene fix.

- **`TadaAppkitStore`** implementing `@tada/core`'s `Store` interface over
  appkit `LocalStore` + `CoreClient` — the dispatcher keeps running
  unchanged against it (offline replica semantics preserved; the store
  doubles as the outbox).
- **One-time legacy store migration** `~/.local/share/tada/` →
  `~/.local/share/memogarden/tada/` (§13.2) + automated verification
  script implementing Document 2 **verbatim**
  (`scripts/verify-tada-migration.mjs`). Developed and tested on
  synthetic fixtures + a read-only scratch copy of the legacy store —
  the live `~/.local/share/tada` is never touched; §13.2 keeps the old
  store on disk untouched until the operator confirms success.
- **Electron main process**: `TadaAppkitStore` + existing
  `CachedStore` + `AppliedOpsLog` composition; IPC handlers
  (`tada:cmd`, `tada:syncTickTick`, `tada:notifications`,
  `appkit:status` / `appkit:enroll` / `appkit:drain` /
  `appkit:connection`); 20 s reminder sweep + virtual-occurrence
  expansion + Electron `Notification` fire / click / Done /
  retract-retry, reusing `@tada/adapters`' `dueReminders` /
  `finishedPredicate` (the notify.ts port — survey gotcha 4: reminders
  must not silently stop); **in-app TickTick sync engine** (runs
  `scripts/sync-ticktick.mjs` logic against the local store directly —
  no `/reload`, no primary-checkout paths); single-instance lock +
  launcher wrapper `packages/electron/bin/tada-electron.sh` (execs the
  system `electron41` binary).
- **`packages/web` dual-runtime support** via the
  `window.memogardenAppkit` bridge: **preserves 100% of existing
  web/PWA behavior and all 340 tests** (webapp mode keeps working against
  the legacy backend until cutover). In Electron mode: disables SW /
  Access-bake / VAPID web-push / HTTP `/cmd` / `/events` SSE; routes
  reads, writes, TickTick, and notifications through preload IPC; shows
  connection / enrollment / drain status, a manual "Sync now" gesture,
  and drained-record read-only feedback (fail-closed offline edit
  messaging per §7.2).
- **Hygiene**: sync the stale repo-mirrored unit
  `scripts/systemd/tada.service` with
  `~/sysinfo/systemd/user/tada.service` (survey §11 gotcha 10 — the repo
  copy lacks the EnvironmentFile block added 2026-11-19).

**Gate**: full worktree suite green (≥ the 510/510 baseline — the 340
web tests must be untouched in webapp mode); migration verifier passes
on scratch fixtures; a scratch-store `tada-electron` instance boots,
authors, sweeps reminders, syncs TickTick, and drains against the
scratch platform. No primary-checkout or live-store writes at any point.

### Slice D — Scratch harness + Playwright E2E ×2 + PSS + docs + cutover checklist

- **Scratch harness** `scripts/e2e-scratch/{boot.sh,api_scratch.py}` on
  ports `17400`/`18600` (artilab/readly harness precedent — both carry
  `scripts/e2e-scratch/{boot.sh,api_scratch.py}`): busy-port refusal,
  colon-anchored prod-port guard (fails if 7400/8600/7427/7430 appear in
  any spawn env), scrubbed environment.
- **`scripts/e2e-electron.mjs`**: full Playwright `_electron` E2E against
  the real Arch `/usr/lib/electron41/electron` + the real scratch
  MemoGarden platform. Steps S1–S13:
  1. `electron_major` gate (accept 41, refuse out-of-range with exit 2);
  2. security posture + Appendix-A lever assertions + **PSS measurement**
     (target ~100–150 MB; measured with smem, not RSS);
  3. legacy-store migration into a scratch target + Document-2 verifier
     pass;
  4. offline boot + offline authoring (outbox semantics intact);
  5. RFC-018 native enrollment against the scratch platform (pending →
     operator approve → single-show completion → keyring storage);
  6. topological drain → remap population → Core-side query returns the
     drained Task/Recurrence (`refs.tada` mapping, `app_local` stripped);
  7. `kill -9` mid-drain → restart → crash-resume replay with zero
     duplicates, zero losses (§7.5);
  8. drained-read-only offline fail-closed, then online live Core edit
     (`op:"edit"`) + `refreshDrainedCache`;
  9. `instance_id` mismatch → fail-closed drain until confirmed;
  10. Electron notification sweep fires for a due (virtual) occurrence +
      retract on Done;
  11. in-app TickTick sync lane (store-direct, no `/reload`);
  12. `destroy()`-don't-hide lifecycle assertion;
  13. clean console audit (no errors, no unexpected network — zero
      loopback TCP listeners from the app origin).
- **×2 consecutive green runs** required (flake guard).
- **Docs**: worktree README updates (Electron run instructions, manifest,
  migration recipe pointer) + operator **cutover checklist** (operator-
  gated, out of slice scope): Electron live-verified → 3 tada Access apps
  deleted → tunnel re-point/retire → `tada.service` + wrapper +
  trigger key retired → zombie-mirror sweep FIRST (32 entities + 6 ghost
  edges) → importer deregistered at cutover (§13.1 sequencing; /cmd
  retires with the backend, satisfying the spec:1033-1035 pre-gate by
  ordering).

**Final gate**: E2E ×2 green + README + checklist present + `awt
heartbeat`/deregistration hygiene + evidence notes (PSS numbers, test
IDs, verifier output) appended to this file by the implementing session.

---

*Planning artifacts of record: decision memo
`notes/billy-tada-phase5-decision-memo.md` · survey
`notes/billy-tada-webapp-survey.md` · spec
`plan/client_platform_specification_v0_1.md` · migration recipe
`notes/tada-electron-migration-verification-recipe.md`. Written
2026-12-14, before implementation; proposals marked above await operator
lookover (repo-home extraction = Slice 5.1→5.2 boundary work).*
