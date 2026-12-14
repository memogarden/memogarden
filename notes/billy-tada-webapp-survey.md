# Billy + tada webapp/store migration — pre-implementation survey (2026-12-14)

Phase-5 facts of record for the client-platform migration of the two WRITER
apps, modeled on the artilab survey (`notes/artilab-webapp-survey.md`; readly
+ artilab precedents already cut over 12-13/12-14). Line refs verified on
**tada `main` `2f276b9`** (clean tree, 2026-12-09 14:45 +0800) and **billy
`master` `c664c0e`** (clean tree, 2026-12-11 07:30 +0800) — both private
repos (`github.com/ngjunsiang/{tada,billy}`), default branches `main`/`master`,
**no awt claims on either** (`awt list` clean). Read-only survey: no builds,
no restarts, no requests to :7427/:7430/:7400/:8600, no CF API queries; the
only live reads were `systemctl --user cat`, config files, and sqlite via
`file:…?mode=ro`.

Spec anchors: `plan/client_platform_specification_v0_1.md` §5.3 (webapp =
IndexedDB cache, **store:false, drain NO**; Electron = local store + drain),
§6 (local JSON store — layout explicitly mirrors tada's `items/<uid>.json`
precedent, §6.1 comment), §7 (platform drain, POST /mg/drain LANDED api
`7574540`), §7.1 (the drain-trigger vocabulary collision — tada/billy
importers retire with the apps), §13.1 (tada/billy rows + the **/cmd
pre-gate normative bullet**, spec:1033-1035), §13.2 (store migration rides
each app's **first ELECTRON release**, spec:1047-1051), §12 (Electron shell —
**UNLANDED**, no repo owns a shell template yet).

---

## 1. Repo layout + deploy model

Both repos are npm-workspaces monorepos with three packages and a
**client-side core**: the same TypeScript command dispatcher runs in the
browser (offline replica) and in the server process — billy's
`docs/adding-an-op.md` documents the 8-touchpoint checklist every op must
touch (core, server, adapters, mock, offline store, optimistic UI, …).

- **tada** (`~/ngjunsiang/tada`): `packages/core` (dispatcher, recurrence via
  the `rrule` lib — `packages/core/src/recurrence.ts:5-7`, rollover, resolve),
  `packages/adapters` (file-store, serve, notify, drain trigger, CLI), and
  `packages/web` (React + Vite). Node >=22 declared
  (`package.json:11-13`); live service runs Node 26 (SECURITY-INVENTORY
  2026-12 patch rows). Tests live in all three packages (pretest
  `scripts/ensure-built.mjs` — tests import from `dist/`, same trap as
  billy).
- **billy** (`~/ngjunsiang/billy`): `packages/core` (tx/recurrence/FX domain),
  `packages/adapters` (sqlite-store via **Node's built-in `node:sqlite`**,
  serve, commands registry, monefy-bin importer, trigger), `packages/web`
  (React + Vite). Node 26 incident fact (memory `memogarden-billy-budget-app`).
- `.gitignore` both: `node_modules/ dist/ *.tsbuildinfo`; tada additionally
  `/reference/` (private TickTick export), `/.notes/`, **`/soil.db`** (a
  4096-byte dev-leftover sqlite file sits at the repo root, untracked —
  machine-local, harmless but note it when handing the repo to new sessions);
  billy `*.db *.db-wal *.db-shm coverage/`.

### THE PRIMARY-CHECKOUT BUILD TRAP — CONFIRMED FOR BOTH (worse than artilab)

- `~/.local/bin/tada` execs `node /home/kureshii/ngjunsiang/tada/packages/
  adapters/dist/bin/tada.js` (wrapper, verbatim path) and tada's serve
  defaults the web bundle to the **sibling `packages/web/dist` in the same
  checkout** (`packages/adapters/src/serve.ts:220-222`). Billy is identical:
  `~/.local/bin/billy` → `~/ngjunsiang/billy/packages/adapters/dist/bin/
  billy.js`; webDist sibling default (`packages/adapters/src/serve.ts:89-91`).
- Static files are read **fresh per request** with `cache-control: no-cache`
  (tada `serve.ts:530-533`; billy `serve.ts` serveStatic same family) — an
  `npm run build` in either **primary checkout SHIPS the frontend to prod
  instantly, no restart** (server restart only needed for adapters/core
  changes; billy's 12-11 deploy shipped via dist rebuild alone, memory line
  93). Dist mtimes confirm the live mapping: tada dist built 12-09 14:45
  (= HEAD commit time), billy dist built 12-11 07:37 (= the `c664c0e` deploy
  in memory).
- **Consequence: every work session MUST happen in an awt-registered
  worktree and NEVER build in `~/ngjunsiang/{tada,billy}`.** Both repos have
  live unit processes holding their sqlite/file stores open from these
  checkouts.
- Deploy model today: build in primary checkout → (restart only for
  server-code changes) → tunnel already points at the port. No packaging
  step, no apps-root install (the readly/artilab `memogarden.app.yaml` +
  `package-app.mjs` machinery does not exist here yet).

### Unit → checkout → store mapping (live, verified)

| | tada | billy |
|---|---|---|
| Unit | `tada.service` (`ExecStart=%h/.local/bin/tada serve --port 7427`) | `billy.service` (`…/billy serve --port 7430`) |
| Env file | `~/.config/memogarden/agents.d/tada-serve.env` — EXISTS, contains `MEMOGARDEN_TRIGGER_KEY` only (near-instant drain trigger LIVE) | `billy-serve.env` — **MISSING** (trigger disabled: "hourly heartbeat only", `trigger.ts:45`) |
| Data root | `~/.local/share/tada/` | `~/.local/share/billy/` |
| Server store | JSON files (`items/<uid>.json` atomic writes — the §6.1 precedent) | SQLite WAL (`billy.db`, 18.4 MB + 11.3 MB WAL) |
| Bind | 127.0.0.1 only (`serve.ts:468`) | 127.0.0.1 only (`serve.ts:237-240`) |

Unit custody: sysinfo == deployed byte-identical for both
(`~/sysinfo/systemd/user/{tada,billy}.service` diff clean). One drift item:
**tada's repo-mirrored unit `scripts/systemd/tada.service` is STALE** — it
lacks the EnvironmentFile block the deployed/sysinfo copies carry (added
2026-11-19 for the drain trigger). Billy has no repo unit mirror. Sysinfo
README manifest: tada rows exist (`README.md:28-29`); **`billy.service` has
NO row** (same hygiene gap class the artilab survey flagged — add at
cutover).

## 2. Data stores on disk (read-only census)

### tada — `~/.local/share/tada/` (JSON file store)

- **`items/` — 10,583 per-item JSON files** (10,582 `kind:"task"` + 1 event;
  10,526 `status:"confirmed"` + 57 `cancelled`). Fields: uid, kind, title,
  notes, start/duration/timeZone (naive wall-clock), status, tags[] (tag
  uids), recurrenceRule (series templates), notify. Sample verified.
- **`series/` — 17 recurring-series template files** (same item shape +
  `recurrenceRule` RRULE strings).
- **`snapshots/` — 2,341 day-snapshot files** (append-only daily journal;
  "done work lands in immutable daily snapshots", PRD §1/§2).
- **`applied-ops.json`** — the opId idempotency ledger (version 1, entries
  map opId → {at, result}).
- **`notify/`** — `vapid.json` (VAPID public+private keys at rest),
  `subscriptions.json` (**4 live push subscriptions = ~4 devices with
  reminders enabled**), `state.json` (fireKey dedup — restarts never
  double-fire).
- **`import/`** — `ticktick-map.json` + `sync-log.jsonl` (TickTick migration
  sync state; the daily 21:30 automation appends here).

### billy — `~/.local/share/billy/billy.db` (SQLite, WAL; `?mode=ro` counted)

- Tables: `transactions` **19,838 rows** (765 soft-deleted; expenses stored
  NEGATIVE), `accounts` 21, `categories` 55, `recurrences` **199 rows (168
  not soft-deleted**; the operator's "29 real rules" figure from 12-08 was
  the live-edit surface check — the full store holds 168 active rules incl.
  ended/Monefy-imported), `settings`, `applied_ops` (opId → result, written
  in the SAME SAVEPOINT as the mutation — `serve.ts:188-199`, zero partial
  rows on failure).
- FX state lives on transactions: `fx_status` census today = `none` 19,831 /
  `final` 6 / `manual` 1 — **the fx:pending backfill queue is EMPTY right
  now** (0 `pending` rows; the 12-08 TWD batch has since been resolved).
- Columns of migration interest on transactions: uid (uuid-like, time-ordered
  v7-shaped), kind, date, occurredAt, amount, currency, baseCurrency,
  exchangeRate, convertedAmount, fxStatus, fxDate, accountId, account,
  categoryId, category, description, notes, source, importKey,
  recurrenceOf, occurrenceIndex, createdAt, updatedAt, deletedAt.
- Pre-migration backup present: `billy.db.pre-bin-2026-12-02T11-33-50-520Z.
  bak` (16.5 MB, the pre-`.bin`-import safety copy).
- Billy store path is NOT the §6.1-provisional root — the platform store
  spec (`~/.local/share/memogarden/<slug>/`) would be a NEW root; §13.2 says
  the old backend stores stay on disk untouched until the operator confirms
  success (spec:1050-1051).

## 3. Server surfaces (:7427 tada, :7430 billy)

### tada `serve.ts` route map (all unauthenticated; Access is the perimeter)

| Route | Line | What |
|---|---|---|
| GET `/health` | :272-274 | `{ok, tada:true, version, root, zone}` |
| GET `/events` | :279-291 | **SSE live-sync**: one revision line per store-write wave + 30s comment ping (tunnel-safe, §10.68) |
| POST `/reload` | :295-299 | cache invalidate for out-of-band store writes (the TickTick sync script's final step) |
| POST `/sync/ticktick` | :304-324 | spawns `scripts/sync-ticktick.mjs` (120s cap), one-at-a-time 409-guarded, schedules drain on change |
| GET `/push/vapid` | :329-331 | VAPID public key |
| POST `/push/subscribe` / `/unsubscribe` / `/heartbeat` | :333-361 | device-state routes (under `<root>/notify/`, deliberately not dispatcher ops) |
| POST `/notify/stale` | :371-387 | foreground tray reconciliation (page enumerates toasts; sweep owns all writes) |
| **POST `/cmd`** | :389-449 | the command bridge — `{op, args, opId?}` → `{ok, result}`; 1 MB body cap; **opId idempotent replay** via applied-ops (`:429-435`); mutating ops schedule the drain trigger + SSE broadcast |
| GET/HEAD rest | :451-453, :500-535 | static bundle, SPA fallback for extension-less paths only, no-cache |

- Op registry: `KNOWN_OPS` = **20 ops** (`serve.ts:62-64`): add, list, show,
  done, cancel, edit, schedule, unschedule, defer, focus, notify, tag, link,
  review, search, chains, tags, followon, inventory, sync.pull. `MUTATING_OPS`
  = 12 (`:70-72`). `sync.pull` is the client delta-sync read (paginated full
  snapshot or incremental+tombstones, dbEpoch).
- Reminder sweep: every **20 s** (`SWEEP_INTERVAL_MS :35`, timer :475-492)
  fires Web Pushes for reached starts and **retracts** delivered ones whose
  item finished (retry window + backoff, `notify.ts:23`, `:90-101`). Fires
  per **virtual occurrence** (occurrences materialize only on interaction —
  without the sweep they would silently never fire, `notify.ts:15-18`).
- Drain trigger (`trigger.ts`): after each mutating op, best-effort POST to
  `MEMOGARDEN_URL` (default `http://127.0.0.1:8600`) provider-run endpoint
  with the restricted `provider_run` key, 30 s min-interval coalescing,
  `X-External-App-Id: tada` (tada#1 CLOSED — landed). Absent key = hourly
  heartbeat only.

### billy `serve.ts` route map (same family, smaller)

| Route | Line | What |
|---|---|---|
| GET `/health` | :127-134 | `{ok, billy:true, version, dataDir}` |
| GET `/events` | :136-148 | SSE `changed` events + 30s ping |
| **POST `/cmd`** | :150-215 | `{op, args, opId?}` (opId must be a real UUID, :161-166); replay lookup `:176-183`; **mutation + applied_ops in ONE SQLite SAVEPOINT transaction** `:188-199`; mutating ops → drain trigger + SSE broadcast |
| GET/HEAD rest | :219, :254+ | static bundle, SPA fallback extension-less only |

- Op registry: `KNOWN_OPS` = **32 ops** (`commands.ts:1157-1191`): tx.list/
  get/add/edit/delete/restore/search/suggest/fxPending/fxBackfill,
  currencies.top, account.list/add/edit/delete, category.list/add/edit/
  delete, settings.get/set, import.monefy, bin.import, recurrence.list/get/
  add/edit/update/delete/restore, inventory, show. `MUTATING_OPS` = 19
  (`:1192-1212`).
- No sweep, no push, no TickTick lane. The replica pull rides the same
  `inventory` op the importer uses (client `offline-store.ts:1097` /
  `:1374`).

## 4. Client API surface census

### tada web (`packages/web/src`)

Every HTTP call site (11 fetch sites over 8 route families + SSE + SW
pass-throughs):

| # | Call (file:line) | Direction | /mg-era replacement |
|---|---|---|---|
| 1 | `POST /cmd` all ops+opId — `sync-engine.ts:143` (flush) | write lane (outbox replay) | **the crux** — see §7: becomes local JSON store + §7 drain (Electron) or nothing ships |
| 2 | `POST /cmd {op:'sync.pull'}` — `sync-engine.ts:321` | delta read into IDB replica | platform §6 store + drained-reads model replaces it (drained records render from live Core / IDB cache, §7.2) |
| 3 | `GET /health` — `session.ts:43` | Access-session probe (redirect:manual) | dies with the surface; platform probe = `GET /auth/session` introspection (readly pattern) |
| 4 | `POST /reload` — consumed by `scripts/sync-ticktick.mjs` (not the SPA) | out-of-band cache invalidation | TickTick lane is app-local-forever; in Electron it talks to the local store directly, no HTTP needed |
| 5 | `POST /sync/ticktick` — `api.ts:38` | manual sync trigger from UI | app-local feature; Electron keeps it, webapp cannot (server-side script spawn) |
| 6 | `GET /push/vapid` + 3 push POSTs — `push.ts:37,44,66,89,105` | web-push device registration + heartbeat | §13.1: reminders become **Electron notifications**; webapp mode = cache-only (NO push, NO sweep) |
| 7 | `POST /notify/stale` — `tray.ts:30` | tray reconciliation fallback | Electron-notification concern; retires in webapp mode |
| 8 | `EventSource('/events')` — `live.ts:33` | cross-device live bump | platform SSE = `GET /mg/events` (capability `sse`) — vocabulary differs; multi-device live sync needs a Core-side story (see §7 options) |
| 9 | `fetch('/')` — `update.ts:45` | deploy-banner diff | becomes `fetch(APP_BASE)` under /apps hosting (artilab gotcha 8) |
| 10 | SW pass-through `{/cmd, /health, /reload, /events}` — `sw.js:151` | never cached | re-anchor to the platform set |
| 11 | Access-login bake — `sw.js:164-165` + `session.ts:30-31`, kid `edb6ade6…` byte-synced | dead-session recovery | retires at §13 Access teardown (readly/artilab precedent) |

Read model: React Query reads are **local-IDB-backed** (`queryLocal`,
`sync-engine.ts:138-140`); the server is never the read path while a replica
exists. Client mints uuidv7 for created items and materialized occurrences
(`mintArgs :89-101`). Outbox: enqueue-before-apply (S1 :104-135), Web Lock
`tada-outbox` (:160-170), drain-until-empty (S2), quarantine on permanent
4xx (:74-79, :223-231), auth-expired pause with `/health` re-probe (S9
:202-209), pulls deferred while outbox non-empty (S3 :304-307), full-snapshot
accumulation across pages applied once atomically (M1 :309-355), cursor reset
after quarantine for a clean resync (:254-259).

### billy web (`packages/web/src`)

| # | Call (file:line) | Direction | /mg-era replacement |
|---|---|---|---|
| 1 | `POST /cmd` ops+opId — `api.ts:66` (online cmd), `offline-store.ts:1097` (outbox flush), `:1374` (inventory pull) | write + delta-read lane | same crux as tada §7 |
| 2 | `GET /health` — `api.ts:84`, `session.ts:49`, `offline-store.ts:1160` | health + Access probe (redirect:manual) | → `/auth/session` introspection |
| 3 | `EventSource('/events')` — `events.ts:14` | live bump | platform `/mg/events` question as tada |
| 4 | `fetch('/')` — `update.ts:44` | deploy banner | → `fetch(APP_BASE)` |
| 5 | SW pass-through `{/cmd, /health, /events, /precache-manifest.json}` + `/cdn-cgi/` — `sw.js:31,83` | never cached | re-anchor |

- Client API class: 27 `api.*` methods (`api.ts:93-187`) — reads all ride the
  hydrated IDB replica (`localApi.*`, :95-106); writes all ride
  `offlineMutate` (local apply + FIFO outbox, :109-171); only
  `importMonefy` is online-only (:174-186). Client call-site census
  (grep `api.<method>` usage): txEdit ×15, settingsGet ×12, txGet ×11,
  txList ×7, txAdd ×7, txSearch ×3, txDelete ×3, recurrenceUpdate ×3,
  recurrenceDelete ×3, categoryEdit ×3, + 13 more methods 1-2 sites each.
  `bin.import` and `show` have NO client call sites (CLI-only).
- Replica: full inventory hydration + FIFO outbox + opId idempotency +
  **epoch-vintage self-heal** (12-11 `c664c0e`: cursor-without-epoch →
  one-time full reset; heals desynced replicas, memory line 93).
- No push, no notifications, no tray: billy's only server-side background
  work is the drain trigger.

### Auth model today: NONE at the app layer

Neither app knows anything about users. No JWT, no localStorage token, no
login view — the perimeter is the CF Access app on each hostname (§5), and
the SWs carry a **baked Access-login URL** for dead-session recovery
(tada kid `edb6ade6…`, billy kid `56ff4bcb…`, byte-synced between sw.js and
session.ts — the artilab ACCESS_LOGIN pattern). `/cmd` behind the tunnel is
**unauthenticated read-write**; on loopback it is deliberately open (importer
client.py docstrings say so: tada `client.py:1-6`, billy `client.py:1-3`).
Post-migration both join the platform BFF cookie session (`/auth/session` +
X-MG-CSRF) like readly/artilab — and the recon automation's /cmd lane loses
Access cover (§8).

## 5. SW / PWA / tunnel / Access state

- **SW versions**: tada `v13` (`sw.js:137`; the offline-first merge shipped
  v13 with precache-manifest install), billy `v3` (`sw.js:17`; shell+runtime
  caches + precache-manifest). Both root-scoped (`register('/sw.js')`,
  start_url `/`, scope `/`, id `/` in both manifests) — same re-anchoring
  work as artilab Slice A if a webapp mode ever exists for them; under the
  ELECTRON shape the SW question mostly dissolves (local origin
  `*.memogarden.localhost`, §12.2) except tada's push `sw.js` handlers,
  which become Electron notification IPC.
- **Manifests**: tada has `shortcuts` (/add) + **`share_target` GET /add
  text-param** (OS share-sheet capture); billy has 2 shortcuts
  (`/?action=expense`, `/?action=income`), no share_target. `launch_handler`
  focus-existing on both. Icons root-anchored on both.
- **Tunnel** (`~/.cloudflared/config.yml`, live-only file, connector
  `cloudflared-tada.service`, tunnel `ed2e1782` — KEEP per §13.1):
  `tada.ngjunsiang.me → http://127.0.0.1:7427` and
  `billy.ngjunsiang.me → http://127.0.0.1:7430`.
- **Access apps** (from SECURITY-INVENTORY + config only; CF API not
  queried): tada = main app (Allow ngjunsiang@gmail.com 168h) + "tada pwa
  install assets" bypass (manifest + icons + **/add** — three public
  destinations, 2026-10-26; the WebAPK minting fetches credentialless so the
  share-target shortcut URL must answer 200 anonymously). billy = main app
  (kid `56ff4bcb…`) + two `app_launcher_visible:false` WebAPK bypasses
  (`/manifest.webmanifest`, `/icons/*`). After the readly (3 deleted 12-13)
  and artilab (3 deleted 12-14) teardowns, 9 account apps remain — tada's 2
  + billy's 3 are 5 of the 9 (missy holds 3, the operator console 1).
- **PWA install base hints**: tada `subscriptions.json` = 4 live push
  devices; both hostnames needed WebAPK-install bypass apps, so Android
  installs exist on both; the operator test-drives billy on iPhone (Taiwan
  trip, memory). Old installed PWAs die at any re-point (readly precedent:
  re-install from the new URL).

## 6. The write model — the design question, quantified (evidence, not verdicts)

Both apps are writer apps: expenses/items are authored in-app, land in the
app's OWN server-side store (single-writer serve process), and the browser
is an optimistic replica. Today's chain: browser outbox → `POST /cmd` →
server store → drain trigger → importer → Core (read-only mirror, hourly +
near-instant on tada). The spec's two landing shapes:

**(a) Thin webapp over /mg (store:false, §5.3 webapp column — NO drain).**
Writes become direct Core writes (`POST /mg` create/edit or `/mg/drain` is
NOT available in webapp mode). What breaks, with evidence:
- **Offline capture dies.** Both UIs are offline-first by architecture
  (outbox + optimistic local apply). A store:false webapp CAN keep an IDB
  outbox like artilab's, but there is no server lane to replay into: `/mg`
  verbs are semantic (get/edit/create/query/amend), not domain ops — a
  queued `tx.add` with FX seeding or `done <seriesUid>@<start>` occurrence
  materialization has no `/mg` equivalent. Offline expense capture is the
  operator's PRIMARY billy use case (Taiwan test-drive).
- **Recurring rules engines have no Core home.** tada: rrule expansion,
  rollover sweep, virtual-occurrence notify firing are server-side
  (`recurrence.ts`, `rollover.ts`, sweep every 20 s). billy: 168 active
  rules; `deriveRecurrenceFromTx` / occurrence synthesis / claimed-index
  semantics (`recurrence.ts` core + `synthesizeProjectedOccurrences`); Core
  `Recurrence` exists as a schema but nothing expands it server-side.
- **FX engine**: per-tx FX with queue backfill, invert/rate conventions,
  batch-apply — all billy-domain logic; Core Transaction carries the fx
  FIELDS (translated by the importer) but no queue/derivation logic.
- **Domains not in Core**: tada floating frame/defer/focus/tray/tags/chains/
  snapshots journal; billy accounts+categories as managed entities (Core
  ruling: strings-only, NO Account/Category entity types — memory
  `memogarden-billy-budget-app` §Data & Drain Model).
- What survives: the PWA shell, capture UI, auto-save, list/search UI (read
  side could re-point at `mg query`/`mg get` with the usual payload-weight
  caveats — full `data` per row, no projection, artilab §9).

**(b) Local JSON store + drain (§6/§7 — the spec's intended Electron shape,
§13.1 rows: "Electron app + webapp mode; local JSON store + drain"; §13.2:
migration rides the FIRST ELECTRON RELEASE).**
- The §6.1 store layout is literally modeled on tada (`items/<uid>.json`
  atomic writes named as the precedent, spec:356-359). tada's FileStore is
  the reference implementation candidate; billy's SQLite store would need
  the one-time migration INTO the JSON store (or a store-adapter variant —
  spec says the format is normative).
- Drain (`POST /mg/drain`, api `7574540`, live in prod) carries
  create/amend, internal-uuid idempotency (`refs.<app_id>` mapping —
  `idx_entity_refs_billy` is the in-repo precedent, spec §7.3), relation
  deferral, batch cap 1000.
- What the domain engines keep: everything — the core dispatcher keeps
  running against the local store; Core becomes the drained, historical
  view. What changes: the server process (serve + sweep + TickTick script +
  web-push) must move INTO the Electron shell (main process) or retire:
  - tada reminder sweep + web-push → Electron notifications (spec §13.1
    says exactly this); the 20 s sweep and retract-retry logic port into
    the shell's main process with the store.
  - TickTick sync: app-local forever; runs in Electron main process.
  - SSE live-sync: multi-DEVICE live sync (phone sees desktop edits) has no
    platform story — Core `/mg/events` exists as a capability lane but
    drained-record semantics for live cross-device mirrors are undefined
    (§15-class open question).
  - **webapp mode for tada/billy (spec §13.1 both rows say "Electron app +
    webapp mode") = cache-only companion**: reads render from Core/IDB,
    reminders cache-only, and per §5.3 no drain — writes from the webapp
    companion would need… nothing defined. The webapp mode of a WRITER app
    is a viewer unless Electron owns the write path. This is the
    mode-shape tension in one line.
- Migration (§13.2): one-time importer in the first Electron release moves
  the old store into the new root; old stores stay on disk until operator
  confirmation (spec:1050-1051).

**(c) Hybrid interim (not in the spec).** Keep the PWA backends running and
do nothing until Electron lands; OR webapp-ize the READ side only. Evidence
against rushing: both apps are LIVE production surfaces in daily operator
use (billy is mid test-drive); the spec itself sequences store migration
behind Electron (§13.2). The interim cost is just leaving 2 of the 9 Access
apps + 2 of the 5 PWA backends in place.

**Quantified local-only-state inventory** (what has NO Core schema home and
therefore pins the app to its local store):
- tada: floating-frame/defer/focus state, tray + notify subscriptions +
  VAPID keys, applied-ops ledger, TickTick map, snapshot journal (drains as
  Event/Note FACTS — the *mirror* is Core-side but the journal is the app's
  own), tag entities (Core has no Tag entity type), chains/links between
  items.
- billy: accounts (21) + categories (55) as entities (Core = strings-only),
  settings (baseCurrency, lastAccountId), FX queue conventions, applied_ops
  ledger, Monefy import machinery (`.bin` plaintext-sqlite handling,
  `monefy-bin.ts`; CSV export-only), recurrence claimed-index bookkeeping
  (`recurrenceOf`/`occurrenceIndex` — translated onto Core Transaction
  fields but the expansion engine is local).

## 7. The /cmd surface — census + pre-gate

**Exposed ops**: tada 20 (12 mutating), billy 32 (19 mutating) — full lists
in §3. Wire: `POST /cmd {op, args, opId?}` → `{ok, result}` on 127.0.0.1,
zero app-layer auth; load-bearing behind CF Access (SECURITY-INVENTORY:121
"like `tada`, `/cmd` behind it is unauthenticated read-write on loopback so
the Access app is load-bearing"). The spec's hard pre-gate (§13.1,
spec:1033-1035): **the replacement MUST gate (or retire) /cmd before Access
leaves either app** (IdP §11.2 2c carries).

**External caller census** (every caller found; greps over ~/memogarden,
~/sysinfo, ~/.zcode automations DB, both app repos):

| # | Caller | Cadence | Ops used | Direction |
|---|---|---|---|---|
| 1 | `providers/tada-importer/` (memogarden root repo; hourly via `memogarden-ingest.timer` `OnCalendar=hourly` → curl POST `/api/v1/providers/run`) | hourly | READ-ONLY: `list` (day-walk for snapshots), `inventory` (entity lane), `show`, `/health` — `client.py:62-103` | tada → Core mirror |
| 2 | `providers/billy-importer/` (same timer; registered provider `billy`) | hourly | READ-ONLY: `inventory` only (`provider.py:140-194`) | billy → Core mirror |
| 3 | **Reconciliation automation `automation-43e8a237-6396-4774-ab90-ea6830822b43`** ("Daily reconciliation run", 05:00 +08, yolo, owner sess_a02825fc — do-not-archive) | daily | **WRITES via billy /cmd**: `tx.add` / `tx.edit` / `tx.delete` for (a) SimplyGo transit txs (exception granted 12-10, memory `memogarden-reconciliation-design`:612), (b) utility txs SP/Senoko/U-Save ("Billy /cmd writes allowed for utility txs (ruling 2026-12-11)", automation prompt STEP 2b-quater), (c) season-parking lane (12-13, same exceptions line, memory :773). Reads Core only | Core agent → billy |
| 4 | TickTick→tada automation `automation-a0548c6b-925c-4121-8446-c8a930eb1f2a` (21:30 daily) | daily | runs `scripts/sync-ticktick.mjs`: reads/writes the tada STORE via CLI + ends with **POST /reload** to :7427; also `POST /sync/ticktick` exists for the UI lane | external → tada store+cache |
| 5 | tada's own drain trigger (`trigger.ts`) | per mutation | POSTs MemoGarden :8600 providers/run (reverse direction: app → Core trigger; env `tada-serve.env` LIVE) | tada → Core |
| 6 | billy's drain trigger | disabled | (`billy-serve.env` absent) — hourly-only mirror | — |
| 7 | Maintenance scripts (one-off class, not scheduled): `providers/tada-importer/backfill_cancelled_events.py`, tada repo `scripts/backfill-{notify,source,snapshot-at}.mjs`, `scripts/mock-access-edge.mjs`, `e2e-offline.mjs`, billy `scripts/verify-bin-import.mjs` | ad hoc | /cmd or store-direct | local |

**Gating options for the pre-requirement** (per the spec bullet: gate OR
retire BEFORE Access leaves):
1. **Retire-with-app**: neither app's Access app leaves until its Electron
   replacement is live (§13.1 gate sentence 1) — then /cmd dies with the
   backend and the pre-gate is satisfied by sequencing alone. But caller #3
   (recon automation) and #1/#2 (importers) must already be OFF /cmd by
   then — see below.
2. **Move the automation writes to /mg**: the recon automation's billy
   writes are tx.add/edit/delete on entities Core ALREADY mirrors (19,014+
   Transaction entities with `refs.billy`). But the architecture ruling is
   the inverse: "Billy stays state-truth; corrections go via Billy, never by
   editing Core mirrors" (memory :612 — the hourly importer CLOBBERS Core
   mirrors with `{**existing, **translated}`). Writing via /mg today would
   be clobbered within the hour. The ruling's exceptions exist precisely
   because Core mirrors are not authoritative. A /mg write lane only works
   AFTER the drain direction flips (post-Electron: Core is the drained
   record and billy edits drained data through Core live verbs, §7.2 — at
   which point the automation's "Billy write" becomes a Core
   Transaction edit, and `refs.billy` back-propagation is a §15-class
   question).
3. **Gate /cmd in place** (api-key header on the bridge): a small change in
   both apps' serve.ts (+ importer/automation callers carry the key) — buys
   defense-in-depth during the transition window but adds a credential to
   two credential-less surfaces days/weeks before they retire.

## 8. The importer lane (drain-trigger vocabulary, §7.1)

- `providers/tada-importer/`: two lanes — FACT (snapshot day-walk via
  `list` op, cursor = last fully-ingested local day in
  `~/.local/share/memogarden/tada-sync-state.json`, backfill_since
  2019-08-19, batch_limit 400 days, stops at yesterday, yields **Event
  facts + Note facts** with `contained_by`; post-11-19 ontology) and ENTITY
  (inventory walk: open items → **Task entity** upserts, etag=updatedAt
  no-op; cancelled → Task retire; window-resolved → Event-fact convert +
  retire; series templates → **Recurrence entity** upserts with rrule/
  start_at/duration/time_zone/notify/tags — `translate_entities.py:29,60,76`).
- `providers/billy-importer/`: `inventory` → **Transaction entity** upserts
  (strings-only account/category, `refs.billy` idempotency on the partial
  unique index `idx_entity_refs_billy`, full billy provenance block, state
  file `billy-sync-state.json` with `(updatedAt, uid)` cursor + dbEpoch
  reset). First live drain 19,014 entities, idempotent re-run clean (memory
  `memogarden-reconciliation-design`). **Recurrence rules are NOT drained**
  (`translate.py:27` preserves only an existing `recurrence_id`; no
  rule→Recurrence-entity lane exists) — the 168 rules live only in
  billy.db.
- Both importers retire WITH their apps (§7.1 vocabulary ruling,
  spec:1020-1023). Known wart while they live: **zombie mirrors** —
  billy-importer does not propagate deletions (soft-deleted billy txs leave
  Core Transaction entities; 32 zombies + 6 ghost-sourced reconciled_by
  edges recorded 12-13, memory :806) — a data-hygiene liability that ends
  when the importer retires, but it caps how long you want the mirror lane
  to keep running after billy itself stops being state-truth.
- ngjunsiang/tada#1 (X-External-App-Id) CLOSED/landed; billy#2 OPEN
  (tx.search excludes transfers; server tx.list ignores includedInBalance —
  product decisions, not migration blockers).

## 9. §13.2 migration surface: schema-shaped vs app-local-forever

Already memogarden-schema-shaped (the importers ARE the translation spec):

| App data | Volume | Core shape | Translator exists? |
|---|---|---|---|
| tada items (open/history) | 10,582 | Task entities (upsert/retire) | YES — importer entity lane |
| tada series templates | 17 | Recurrence entities (rrule…) | YES — `recurrence_upsert` |
| tada snapshot entries | 2,341 days | Event facts + Note facts (`contained_by`) | YES — importer fact lane |
| billy transactions | 19,838 (19,073 live) | Transaction entities (+refs.billy) | YES — live since 12-09 |
| billy recurrence rules | 168 | Core `Recurrence` (schema exists) | **NO — importer gap; one-time migration must add it** (or the Electron store just keeps them app-local under `app_local`, §6.2) |
| billy accounts/categories | 21 / 55 | **strings-only by ruling** — no Core entity types | N/A — app-local-forever |

App-local-forever (no Core schema home; §13.2 bullet 3): tada tag entities,
tray/notify device state + VAPID, applied-ops ledgers, TickTick map,
floating-frame runtime state; billy accounts/categories/settings/FX queue
conventions/applied_ops/Monefy importers; both apps' SW caches and view
preferences (localStorage).

One-time migration scope for the first Electron releases (§13.2): tada =
copy store root (format already §6.1-conformant; remap.json + drain_log are
new files the SDK adds) + the drain SDK wiring; billy = **SQLite → JSON
store conversion** (19,838 txs + 168 rules + 76 aux rows; the importer's
translate_tx is the field map) + rule-drain gap decision. Old stores stay
on disk untouched until operator confirmation.

## 10. Roadmap / sequencing facts

- RFC-019 §12.3 phasing (per the phase-3b memory): artilab (4) DONE →
  **billy+tada (5; local store + drain + the /cmd pre-gate)** → missy (6,
  minimal) → /operator re-home (6). This survey feeds phase 5.
- **Electron (§12) is UNLANDED** — no shell template repo exists; §13.2
  pins the store migration to each app's first Electron release. So phase 5
  has a hard dependency: either the Electron shell template lands first, or
  phase 5 decomposes into (i) spec/store-SDK groundwork + /cmd
  pre-gate + importer-zombie cleanup that DO NOT need Electron, and (ii)
  the app migrations that do.
- What could ship TODAY without Electron: nothing app-side safely; the /cmd
  gating option 3 (in-place) and the recon-automation planning (caller #3's
  eventual /mg-write flip) are the only phase-5-compatible moves. A
  store:false webapp v1 for either app would regress offline capture and
  reminders — the operator decision memo should treat webapp-mode for these
  two as **companion-viewer-only, deferred** unless the operator accepts
  the regressions.
- The drain endpoint is live (prod :7400/:8600 dual-bind since 12-13,
  restarted with drain live, memory `memogarden-platform-phase3-drain`) —
  the platform side of phase 5 is ready; the app-side SDK (`@memogarden/
  appkit` §5.2 store/drain adapters) is spec-only today.
- Missy (§13.1 row): minimal-change lane, already read-only dumb-pipe +
  own JWT; re-point at the memogarden origin when convenient — a separate
  later slice, one line here per the phase-3b roadmap.

## 11. Gotchas ranked

1. **Build-in-primary-checkout trap, BOTH repos (do this first)**: wrappers
   exec `packages/adapters/dist/bin/*` from `~/ngjunsiang/{tada,billy}` and
   serve reads the sibling `packages/web/dist` per-request with no-cache
   (tada `serve.ts:220-222`, billy `serve.ts:89-91`). An `npm run build` in
   either primary checkout SHIPS prod instantly. Both stores are OPEN under
   these processes (sqlite WAL / file store) — a worktree build is mandatory
   for any phase-5 code work; register with awt first.
2. **The /cmd pre-gate has a live WRITE caller**: the daily recon automation
   (05:00) writes billy txs via /cmd under standing rulings (SimplyGo +
   utility + parking). Access cannot leave billy (or the tunnel ingress
   re-point) while that lane exists ungated. And the lane cannot simply
   flip to /mg today: Core mirrors are clobbered hourly by the importer
   while billy is state-truth (the `merge_transaction_data` ruling). The
   write lane's migration is COUPLED to the drain-direction flip — it is
   not an independent toggle. Plan the automation amendment (STEP 2b-quater
   prompt edit + rules in glossary §Operating protocol `core_87d23192…`)
   as a first-class cutover step, not a footnote.
3. **Store-vs-webapp tension is structural, not stylistic**: §5.3 webapp =
   no store, no drain; §13.1 tada/billy rows = "Electron app + webapp
   mode; local JSON store + drain". For writer apps the webapp mode is
   cache-only companion; ALL authoring moves to Electron. If Electron
   slips, phase 5 has no shippable app shape — only groundwork (store SDK,
   /cmd gating, zombie cleanup). Do not let the roadmap imply a webapp
   cutover exists for these two.
4. **The tada reminder regression is real and scoped**: 4 live push
   subscriptions; reminders fire per VIRTUAL occurrence from a 20 s server
   sweep with retract-retry (`notify.ts`) — none of which exists in a
   webapp (§13.1: "webapp mode: cache-only") and all of which must port
   into the Electron main process. Reminders silently stop during any
   window where tada is migrated-but-Electron-incomplete. Same for the
   tray reconciliation lane (`/notify/stale`).
5. **Billy SQLite → §6 JSON-store conversion is the biggest one-time
   migration in the family**: 19,838 txs + 168 rules + FX fields +
   claimed-occurrence bookkeeping, with soft-deletes and the Monefy
   importKey/source provenance to preserve. The tada side is nearly free
   (its file store IS the §6.1 precedent), the billy side is a real ETL
   with idempotency requirements. §13.2's "old stores stay untouched until
   operator confirms success" needs a verification recipe (counts + hash
   spot-checks) written BEFORE the migration, not after.
6. **The importer gap: billy recurrence rules have no Core drain** (168
   rules; translate.py preserves `recurrence_id` only). If the operator
   relies on Core as the historical record of rules (the 12-02 ruling:
   "recurring templates → shared Core Recurrence"), the one-time migration
   must add a rule translation; otherwise rules stay app-local under
   `app_local` (§6.2) and Core never sees them. Decision for the memo.
7. **Tunnel/Access sequencing per the §13.1 gate**: 6 of the 9 remaining
   Access apps are tada/billy's (main + WebAPK bypasses each; tada's
   bypass also publicly exposes `/add`). Teardown order must be: Electron
   replacement live-verified → Access apps deleted (operator-minted short-
   scoped token; cleanup token `memogarden-app-cleanup` expires ~12-20 —
   mint fresh) → tunnel ingress re-point/retire → port 7427/7430 units
   retired + env keys deleted + sysinfo README rows updated (tada rows
   exist; billy row MISSING) → store dirs kept until confirmation.
8. **Automation breakage risks beyond /cmd**: the TickTick→tada automation
   depends on the store layout (`~/.local/share/tada`, `import/` state) AND
   POSTs `/reload` to :7427 — it breaks at unit retirement unless it moves
   into the Electron app's TickTick lane (it is app-local-forever
   machinery). The importer pair dies with the apps (§7.1) — the hourly
   `memogarden-ingest.timer` keeps running for the OTHER providers; no
   action needed beyond deregistration. The drain-supervisor automation
   (`edits systemd units at stage flips`) does not touch these units.
9. **Zombie mirrors cap the transition window**: 32 Core Transaction
   entities already point at soft-deleted billy txs (6 ghost-sourced
   reconciled_by edges) and the importer can't heal them. The longer the
   mirror lane runs after billy stops being state-truth, the worse the
   drift class gets — argue for retiring importers promptly at each app's
   cutover, with a zombie sweep before it.
10. **Repo/state hygiene for the migration sessions**: tada repo carries a
    gitignored dev `soil.db` at root + a STALE repo-mirrored unit
    (`scripts/systemd/tada.service` lacks the env-file block); billy has
    NO sysinfo README row and NO repo unit mirror; billy's `billy-serve.env`
    is absent (hourly-only mirror) while tada's trigger key is LIVE —
    asymmetric behavior to keep in mind when reading sync lag. billy#2
    (search/list semantics) stays OPEN — fold product decisions into the
    Electron port, don't fix twice.

## 12. Open questions for the operator decision memo

1. **Mode-shape per app (the big one)**: confirm Electron-first for both
   (spec §13.1 wording) with webapp demoted to cache-only companion — or
   accept a webapp v1 with offline-capture and reminder regressions for
   tada (and capture-only regression for billy). Recommendation shape:
   Electron-first; no webapp slice for either until the shell template
   exists.
2. **/cmd replacement choice**: retire-with-app (sequencing-only, option 1)
   vs in-place api-key gating during transition (option 3) — and the recon
   automation's write lane: which cutover step flips STEP 2b-quater/SimplyGo
   writes from billy /cmd to Core Transaction edits, and what happens to
   the "corrections go via Billy, never Core" ruling after the flip
   (back-propagation via `refs.billy` amend? or the rulings simply retire
   with state-truth status?). Needs an explicit new ruling — it amends
   three standing ones (12-10 SimplyGo, 12-11 utility, glossary §Operating
   protocol).
3. **Billy rules → Core Recurrence?** Drain the 168 rules at migration
   (add the importer/SDK translation) or keep app-local under `app_local`
   (§6.2)? Touches the 12-02 "shared Core Recurrence" ruling.
4. **Importer-retirement timing vs zombie mirrors**: retire both importers
   exactly at each app's cutover (accepting Core snapshot-as-of-cutover)
   with a pre-cutover zombie sweep — or keep the mirror briefly? (The
   reconciliation corpus verification depends on mirror freshness; the
   zombies argue for prompt retirement.)
5. **Reminder-regression acceptance**: the tada reminder engine (sweep +
   web-push + retract) ports to Electron notifications — is a temporary
   no-reminders window acceptable during the port, and do the 4 subscribed
   devices need a re-enrollment gesture (new notification permission
   surface)?
6. **Cross-device live-sync story**: tada/billy's `/events` SSE gives
   multi-device live updates today; the platform has `GET /mg/events` but
   no drained-record live-mirror semantics. Defer (multi-device sync
   degrades to drain-cadence) or scope a §15 open question now?
7. **Phase-5 decomposition**: given Electron §12 is unlanded — does phase 5
   start with the shell template + appkit store/drain SDK (platform-side),
   or with the /cmd pre-gate + groundwork (app-side), or does billy+tada
   wait entirely behind the Electron template? (Roadmap order billy+tada=5
   vs §13.2's Electron pinning are in tension; the memo should resolve
   which gives.)

*Survey ends. Implementation (if Electron-first ratified) = fresh session,
readly/artilab packaging precedents + §6/§7 store/drain spec as the
contract, spec-stands-alone per the 12-13 delegation rules.*
