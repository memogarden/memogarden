# Billy webapp migration — implementation spec (slice 5.2, webapp-first)

Authored 2026-12-16 from the operator rulings of the same night. Executor:
a FRESH implementation session. This spec + the committed artifacts it
cites are sufficient to execute (H1 spec-stands-alone). Binding rulings
live in `notes/billy-webapp-decision-memo.md` (R1–R4); the write-lane
contract lives in `notes/webapp-write-lane-design.md` (RULED 2026-12-14,
§8 rulings); facts of record live in `notes/billy-tada-webapp-survey.md`
(line-verified on billy `master` `c664c0e`). Where this spec makes a
choice the rulings left open, it is marked `provisional(2026-12-16):`
and must be recorded as a decision-of-record in the executor's report.

One sentence of shape: billy migrates from its own PWA + backend
(`billy.ngjunsiang.me` → `billy.service` :7430 → SQLite) to a platform
webapp at `mg.ngjunsiang.me/apps/billy/` (BFF login; pre-flip writes
pass through the platform to the billy backend; at the one-time flip the
write lane moves to Core via the session-auth drain lane; `/cmd`, the
importer, the recon automation's billy lane, Access, and the ingress all
retire at cutover).

---

## READ FIRST

Read in this order before touching anything. All paths absolute; every
one verified to resolve on 2026-12-16.

1. `/home/kureshii/memogarden/notes/billy-webapp-decision-memo.md` — the
   ruling record (R1 webapp-first, R2 /cmd retire-with-app, R3 selective
   rules drain, R4 app-side groundwork first). This memo is the durable
   record of the operator's AUQ rulings; it amends the client-platform
   spec's §13.1 Electron-first shape for billy.
2. `/home/kureshii/memogarden/notes/billy-tada-webapp-survey.md` — the
   facts of record (42 KB, line-verified): §1 repo layout + build trap,
   §2 store census, §3 route maps, §4 client API census, §5 SW/PWA/
   tunnel/Access, §6 write model, §7 /cmd census + external callers,
   §8 importer lane, §9 migration surface, §10 roadmap, §11 gotchas
   ranked, §12 questions (now answered by the decision memo). Where the
   survey's §10/§12 argue Electron-first, R1 supersedes for billy.
3. `/home/kureshii/memogarden/notes/webapp-write-lane-design.md` — the
   RULED write-lane contract: three-phase lifecycle (writer → drain →
   Core era), one-time per-app flip (§8 ruling 1), session-auth drain
   transport, slug-bound `app_id`, cookie+CSRF (§8 ruling 2), ordering
   consequence §9 (flip and backend retirement are ONE cutover moment).
   Billy is unaffected by the tada reminder gate (billy has no
   reminders — survey §13.1 row).
4. `/home/kureshii/memogarden/plan/client_platform_specification_v0_1.md`
   — §5.3 (webapp adapters), §7 (drain, `POST /mg/drain`, landed api
   `7574540`), §7.1 (importer vocabulary retires with the apps,
   spec:1020-1023), §13.1 billy row (spec:1097) and the /cmd pre-gate
   bullet (spec:1033-1035 — satisfied by R2 sequencing), §13.2 (old
   stores stay on disk untouched until the operator confirms success,
   spec:1050-1051), P14 (spec:1191, the two-webapps-share-appkit
   verified-exit).
5. Precedent code (read as needed; do not modify):
   - readly webapp-mode pilot: `/home/kureshii/memogarden/memogarden-readly/`,
     `feat/webapp-mode` merged `18511a0` (key commits `679fa05` webapp
     mode — BFF session + login; `2e7b056` path-scoped SW v4 +
     `/apps/readly/` build base; `941cae6` review round). Its
     `memogarden.app.yaml` + `scripts/package-app.mjs` are the packaging
     pattern; its cutover (12-13: Access apps deleted, ingress
     re-pointed, old backend retired after live-verify) is the P4
     retirement pattern.
   - artilab option A: `/home/kureshii/memogarden/memogarden-api/`
     commit `ac67add` — `SERVED_API_PREFIXES` admits gated `/api/v1`
     families through the platform router's defensive guard, authed by
     the BFF cookie lane. THIS IS THE PRECEDENT FOR BILLY'S
     PASS-THROUGH (P1b below), adapted from in-process blueprints to a
     reverse proxy (billy's backend is a separate process on :7430).
   - tada slice 5.1c (the flip tooling + write-lane reference):
     `/home/kureshii/ngjunsiang/tada` merge `c1c4187` on `main` —
     `packages/appkit/src/session/*` (session adapter: outbox, replica,
     transport), `packages/web/src/lib/write-lane.ts` + `session-lane.ts`
     + `session-idb.ts` (the webapp write lane, activation gated on the
     `/-/health` advertisement), `scripts/flip-tada.mjs` (the flip gate
     tooling: `--verify` PASS/FAIL evidence block, `--flip` refuses
     unless verify passed in the same run, one-way `flip.json` marker),
     `packages/electron/src/{flip-state,redrain,cache-refresh}.ts`
     (desktop post-flip — NOT in scope here, but flip-state is).
   - `/home/kureshii/memogarden/memogarden-api/api/middleware/platform.py`
     — the platform surface mechanics you will extend: `SERVED_API_PREFIXES`
     (:78-83), the exact-shape pattern (:90), `is_served_api_path` (:93),
     the reserved-path router (:247-259), the `/-/health` instance
     advertisement with the 5.1c C4 `apps: {<slug>: {write_lane: true}}`
     block (:411-450, only flipped apps are listed).
   - `/home/kureshii/memogarden/memogarden-api/api/handlers/drain.py` —
     the session-drain lane is LANDED: `_authorize_session` (:715+) binds
     `app_id` to the Referer's `/apps/<slug>/` origin (error code
     `drain_session_origin_binding`); `_authorize_drain_caller` (:780+)
     dispatches `("session", <username>)` for cookie+CSRF BFF sessions;
     the session lane needs NO Agent row or capability; provenance gains
     `lane: "session"` + `actor`.
6. `/home/kureshii/memogarden/docs/agents.md` — credential lanes (§2:
   never print/copy key material; trigger lanes ungranted by design;
   agents authenticate with API keys, never operator JWTs), verification
   (§3: `run_tests.sh` convention), citizenship (§5: verify-then-write,
   commit per repo, awt registration, queues are sacred).
7. Memory files (ZCode project `memogarden-f40cb8d6f24299e1`,
   `/home/kureshii/.zcode/cli/memories/projects/memogarden-f40cb8d6f24299e1/memory/`):
   `memogarden-reconciliation-design.md` (line ~612: the SimplyGo billy
   /cmd exception + the "corrections go via Billy, never Core" clobber
   ruling; line ~749: utility rules + STEP 2b-quater + glossary protocol
   block; season-parking exception 12-13), `memogarden-billy-budget-app.md`
   (Node 26 incident fact; data & drain model — accounts/categories are
   strings-only in Core, NO Account/Category entity types).
8. The glossary artifact of record for the recon protocol:
   `core_87d23192-3558-40e2-b480-c698f457a7fb` ("Reconciliation Glossary
   & Notes", Finances-scoped) — its §Operating protocol block carries
   the standing Billy-write exceptions that R2 retires at cutover.

---

## ENVIRONMENT

Machine and service facts (verified 2026-12-16; re-verify at P0 —
verify-then-write):

### Billy repo and build trap

- Checkout: `/home/kureshii/ngjunsiang/billy` — private repo
  `github.com/ngjunsiang/billy`, default branch `master`, HEAD
  `c664c0e` (clean tree, verified 2026-12-16; the survey's line refs
  are valid on exactly this sha). ~240 tests across three packages —
  re-count at P0; the binding number is the P0 baseline, not this one.
- npm-workspaces monorepo: `packages/core` (tx/recurrence/FX domain),
  `packages/adapters` (sqlite-store via Node's built-in `node:sqlite`,
  serve, commands registry, monefy-bin importer, trigger), `packages/web`
  (React + Vite). Node >=22 declared (`package.json` engines); the live
  unit runs Node 26. Same-repo TypeScript core runs in browser AND
  server; `docs/adding-an-op.md` documents the 8-touchpoint checklist
  for ops.
- **THE BUILD TRAP (survey §1, gotcha 1 — the highest-ranked hazard):**
  `~/.local/bin/billy` execs
  `/home/kureshii/ngjunsiang/billy/packages/adapters/dist/bin/billy.js`
  and the serve process reads the sibling `packages/web/dist` FRESH PER
  REQUEST with `cache-control: no-cache` (`packages/adapters/src/
  serve.ts:89-91` webDist default; static serving :254+). An
  `npm run build` in the PRIMARY checkout SHIPS THE FRONTEND TO PROD
  INSTANTLY, no restart. The live unit holds the SQLite WAL store open
  from this checkout. **Consequence: ALL work and ALL builds happen in
  an awt-registered worktree. NEVER run `npm run build` (or install/
  script entrypoints that trigger one) inside
  `/home/kureshii/ngjunsiang/billy`.**
- Webapp-mode build separation: build the webapp bundle to a SEPARATE
  output directory (tada's precedent: `packages/web/dist-webapp/`,
  built by a `build:webapp` script with the `/apps/billy/` base) so
  the OLD PWA's served bundle (`packages/web/dist`) is never touched
  by a webapp build. provisional(2026-12-16): the dist-webapp
  directory name and the `build:webapp` script name follow tada's
  manifest comment (`~/.local/share/memogarden/apps/tada/memogarden.app.yaml`,
  entry.webapp) — copy its approach, adjust to billy's Vite config.

### Live unit, store, and wrapper

- Unit `billy.service` (`systemctl --user`): `ExecStart=%h/.local/bin/
  billy serve --port 7430`, binds 127.0.0.1 only (`serve.ts:237-240`).
  Env file `~/.config/memogarden/agents.d/billy-serve.env` is ABSENT —
  the drain trigger is disabled ("hourly heartbeat only",
  `packages/adapters/src/trigger.ts:45`); the Core mirror is hourly-only
  via `memogarden-ingest.timer`.
- Store: `/home/kureshii/.local/share/billy/billy.db` — SQLite WAL,
  18.4 MB + 11.3 MB WAL (survey census: `transactions` 19,838 rows, 765
  soft-deleted, expenses stored NEGATIVE; `accounts` 21; `categories`
  55; `recurrences` 199 rows, 168 not soft-deleted; `settings`;
  `applied_ops` written in the SAME SAVEPOINT as the mutation,
  `serve.ts:188-199`; fx_status census `none` 19,831 / `final` 6 /
  `manual` 1, fx:pending queue EMPTY). Pre-migration backup exists:
  `billy.db.pre-bin-2026-12-02T11-33-50-520Z.bak`. Read stores only via
  `file:…?mode=ro` when inspecting directly.
- Unit custody: `/home/kureshii/sysinfo/systemd/user/billy.service` is
  byte-identical to the deployed unit. `billy.service` has NO row in the
  sysinfo README manifest and the billy repo has NO unit mirror — record
  both at cutover (P4).
- Route map (billy `packages/adapters/src/serve.ts`, all UNAUTHENTICATED,
  CF Access on `billy.ngjunsiang.me` is the perimeter): GET `/health`
  (:127-134), GET `/events` SSE (:136-148), POST `/cmd` (:150-215 —
  opId must be a real UUID :161-166; mutation + applied_ops in one
  SAVEPOINT :188-199), static + SPA fallback (:219, :254+).
- Op registry (`packages/adapters/src/commands.ts`): `KNOWN_OPS` = 32
  (:1157-1191), `MUTATING_OPS` = 19 (:1192-1212). The `inventory` op
  (:721-757) is the drain contract: keyset cursor `updatedAt|uid`
  (pair-compared, `lastIndexOf('|')` split), `limit` clamp, `nextCursor`/
  `syncCursor` on every page, `dbEpoch` (`sqlite-store.ts:357-399` —
  rotated on replace-import), `hasMore`, `serverTime`;
  `listTransactionsByUpdated` (`sqlite-store.ts:559`) is the store
  query. The inventory response carries `accounts`, `categories`,
  `recurrences`, `settings` alongside the tx page.
- Recurrence domain (for the R3 selection filter): `packages/core/src/
  recurrence.ts` — `RecurrenceRule` (:48; `frequency` enum :9 incl
  `'once'`; `endDate: string | null` :30/:54; `ignoreEndDate` :67),
  `deriveRecurrenceFromTx` (:219), `applyRecurrenceUpdate` (:397);
  `packages/core/src/projections.ts` — `buildClaimedOccurrencesMap`
  (:200), `synthesizeProjectedOccurrences` (:224). The selection
  criterion evaluates the rule's OWN projection (P3).

### Platform surface (memogarden-api)

- `/home/kureshii/memogarden/memogarden-api/` — Flask; the platform
  listener is :7400; `[platform] hostnames` in
  `/home/kureshii/.config/memogarden/config.toml` (line 12) already
  holds `mg.ngjunsiang.me` (plus readly/artilab). Tunnel: live-only
  `/home/kureshii/.cloudflared/config.yml`, connector
  `cloudflared-tada.service`, tunnel `ed2e1782`; ingress has
  `mg.ngjunsiang.me → http://127.0.0.1:7400` with the comment "No
  Access app" — the platform surface's app-layer gate is the BFF
  session, NOT an edge Access app. **mg-host consolidation ruling
  2026-12-16: apps live on the mg host — do NOT route through the apex
  and do NOT mint a per-app subdomain.**
- Apps hosting: `settings.apps_dir` (default
  `~/.local/share/memogarden/apps/`, `api/config.py:235-247`) scanned by
  `api/apps.py` `list_installed_apps()`; each install =
  `<apps_root>/<slug>/` with `memogarden.app.yaml` + the built bundle.
  Installed today: `readly`, `artilab`, `tada`. The launcher home `GET /`
  (`platform.py platform_home_response`) lists installed apps.
- BFF session: cookie lane (`mg_app_session`) + CSRF double-submit +
  Origin match via `api/middleware/decorators.py`
  `_authenticate_web_session` (the artilab families ride it "zero new
  auth code", `platform.py:61-66`); rolling renewal via
  `web_session.set_session_cookies` (`platform.py:261-270`).
- Session-auth drain lane: LANDED (`api/handlers/drain.py`, slice 5.1c) —
  but PER-APP ENABLEMENT is part of this slice: the write lane activates
  only when `[apps.<slug>] write_lane = true` appears in the platform
  config AND `/-/health` advertises `apps.<slug>.write_lane = true`
  (`platform.py:411-450`). No `[apps.*]` sections exist in config.toml
  yet (tada's flip has not executed).
- Tests: `/home/kureshii/memogarden/memogarden-api/run_tests.sh` (the
  workspace convention). Platform-surface tests live in
  `memogarden-api/tests/test_platform_surface.py`.

### Importer lane (root repo)

- `/home/kureshii/memogarden/providers/billy-importer/` — registered
  provider `billy`, hourly via `memogarden-ingest.timer`; READ-ONLY
  over billy: uses the `inventory` op only (`billy_importer/provider.py:140-194`);
  provider-managed state `~/.local/share/memogarden/billy-sync-state.json`
  (`provider.py:54`): `(updatedAt, uid)` cursor + dbEpoch reset.
  Translation: `billy_importer/translate.py` maps a billy tx row → Core
  Transaction entity payload with `refs: {billy: uid}` idempotency (the
  partial unique index `idx_entity_refs_billy`) and a full `billy`
  provenance block (kind/source/import_key/recurrence_of/
  occurrence_index/fx_status/exchange_rate/converted_amount/
  base_currency); `recurrence_id` is preserved but NO rule→Recurrence
  lane exists (`translate.py` — the P3 gap).
- Known wart: zombie mirrors — the importer does not propagate
  deletions; 32 Core Transaction entities point at soft-deleted billy
  txs + 6 ghost-sourced reconciled_by edges (recorded 12-13). Ends when
  the importer retires (P4); see the P3/P4 zombie items.
- Open product issue: ngjunsiang/billy#2 (tx.search excludes transfers;
  server tx.list ignores includedInBalance) — fold product decisions
  into the webapp port; do not fix twice (survey gotcha 10).

### External /cmd callers (cutover coupling)

- Recon automation `automation-43e8a237-6396-4774-ab90-ea6830822b43`
  ("Daily reconciliation run", 05:00 +08, yolo, owner session
  `sess_a02825fc-27b3-4f73-911e-070873343515`, do-not-archive) WRITES
  billy txs via loopback `/cmd` (tx.add/tx.edit/tx.delete) for SimplyGo
  transit (exception 12-10), utility txs SP/Senoko/U-Save (12-11, STEP
  2b-quater), season parking (12-13). R2: this lane flips to Core
  Transaction edits AT the cutover step.
- The importer (above) reads `inventory` hourly — unaffected by webapp
  work; retires at cutover (§7.1 vocabulary ruling).
- billy's own drain trigger: disabled (no env file) — no action.

### Access apps (for P4 teardown)

From SECURITY-INVENTORY + tunnel config (CF API not queried by this
spec): billy holds 3 Access apps — the main app (kid `56ff4bcb…`) plus
two `app_launcher_visible:false` WebAPK bypasses (`/manifest.webmanifest`,
`/icons/*`). After the readly (3 deleted 12-13) and artilab (3 deleted
12-14) teardowns, 9 account apps remain; billy's 3 are among them. The
cleanup token `memogarden-app-cleanup` expires ~2026-12-20 — MINT FRESH
operator-minted short-scoped token for the P4 deletion. Old installed
PWAs die at the re-point; re-install from the new URL (readly
precedent).

### Credential lanes

- `~/.config/memogarden/agents.d/` is the credential lane: 0600 env
  files, never printed or committed. Precedent: `tada-serve.env` (holds
  `MEMOGARDEN_TRIGGER_KEY` for the tada→Core trigger).
- Operator JWT (`~/.config/memogarden/operator-session.json`, 0600) is
  sovereign — agents use API keys bound to labels (e.g.
  `js-xiaomi-zcode`), read from `agents.d/<label>.env` at use time,
  passed via `X-API-Key` (Bearer explicitly rejected).

---

## WORK

Five phases. Each phase ends with: commits per repo, suites green,
deploy/verify steps executed, and a report fragment (see REPORT
FORMAT). Do NOT start a later phase's live changes before the earlier
phase's gate closes. P0–P3 change NO live behavior for the old PWA, the
old backend, the importer, or the recon automation.

### P0 — Baseline and worktree

1. `awt list --repo /home/kureshii/ngjunsiang/billy` (and `.../tada`,
   `/home/kureshii/memogarden/memogarden-api`) — confirm no in-flight
   claims (verified clean 2026-12-16; re-check — another lane may have
   started).
2. Register the worktree immediately:
   `git -C /home/kureshii/ngjunsiang/billy worktree add <path> -b feat/webapp-mode`
   then `awt register --path <path> --task "billy 5.2 webapp migration" --agent zcode`.
   Billy's convention is `feat/…` branches. The api-repo and
   billy-importer work happens later in its own registered worktrees
   (one claim per repo at a time; register when you get there).
3. Re-verify the survey facts on the CURRENT head (verify-then-write;
   the survey was verified on `c664c0e`): serve.ts route lines, op
   registry counts (32/19), inventory contract lines, store census via
   `sqlite3 'file:/home/kureshii/.local/share/billy/billy.db?mode=ro'`
   (row counts, fx_status, recurrences live count), unit status, env
   file absence, tunnel ingress lines, `config.toml` hostnames, apps_dir
   contents. Record any drift in the report; drift that changes design
   (not just numbers) stops the slice for a spec update.
4. Baseline suites green in the worktree (after `npm install` INSIDE
   THE WORKTREE ONLY): `npm test` at the billy worktree root (runs
   core → adapters → web). Record the exact test counts — this is the
   before-number for the report.
5. Baseline `./memogarden-api/run_tests.sh --format=md --tb=no -q` (from
   `/home/kureshii/memogarden/memogarden-api/`) — record counts.
6. Make a fresh safety copy of the store for scratch use:
   `cp /home/kureshii/.local/share/billy/billy.db /tmp/billy-52-baseline.db`
   (WAL caveat: also copy `-wal`/`-shm` or use sqlite's `.backup` —
   prefer `sqlite3 file:…?mode=ro ".backup /tmp/billy-52-baseline.db"`)
   for P3 flip-tooling scratch tests. Scratch files live under /tmp;
   nothing writes to `~/.local/share/billy/` in this slice except the
   one-time `flip.json` marker at P4.

### P1 — Platform packaging (webapp + pass-through)

Two sub-phases, both landing in this phase. Client work in the billy
worktree; api work in an api worktree.

**P1a — Webapp build + packaging + BFF login**

1. Webapp re-anchor (the readly pilot's Slice A/B shape, adapted):
   - Build base `/apps/billy/`: Vite `base`, `APP_BASE` constant; the
     update banner's `fetch('/')` (`packages/web/src/lib/update.ts:44`)
     becomes `fetch(APP_BASE)` (artilab gotcha 8).
   - Service worker: path-scoped registration + re-anchored
     pass-through set. billy's SW v3 (`packages/web/public/sw.js:17`
     VERSION, :31 pass-throughs `{/cmd, /health, /events,
     /precache-manifest.json}`, :83 `/cdn-cgi/`) re-anchors to the
     webapp scope and the proxied route set; the baked CF Access login
     URL (kid `56ff4bcb…`, byte-synced sw.js + `src/lib/session.ts`)
     is REMOVED from the webapp build — dead-session recovery becomes
     the BFF login panel (readly `679fa05` pattern). Keep the OLD
     PWA's sw.js/session.ts byte-identical (the old bundle is never
     rebuilt — see Fences).
   - Manifest: re-anchor scope/start_url/icons under `/apps/billy/`;
     keep the 2 shortcuts (`/?action=expense`, `/?action=income`) and
     `launch_handler: focus-existing` (survey §5).
   - Auth: replace the `/health` Access probe
     (`packages/web/src/lib/api.ts:84`, `src/lib/session.ts:49`,
     `src/lib/offline-store.ts:1160`) with `/auth/session`
     introspection + a login panel (readly pattern). Session-expired
     semantics: outbox pause + login → resume (billy's offline-store
     already has the pause/re-probe shape — survey §4 S9-analog).
   - CSRF: every state-changing proxied request carries the
     `X-MG-CSRF` header (the BFF double-submit token) — the api side
     enforces it (see P1b); the client reads the token the same way
     readly does.
   - **Old-bundle isolation: the webapp build writes to
     `packages/web/dist-webapp/` and the PWA build (`dist/`) is never
     produced by this slice** (P0 note; tada precedent). Verify no
     script or config change causes a plain `npm run build` to emit
     into `dist/` differently than before.
2. Packaging: a `scripts/package-app.mjs` (readly pattern) producing
   `<apps_root>/billy/` = `memogarden.app.yaml` + `dist-webapp/`.
   Manifest (modeled on readly's, validated by `api/apps.py
   load_manifest`):
   `slug: billy`, `name: Billy`, `version: <repo semver>`,
   `description: expense tracker (billy webapp)`, `modes: [webapp]`,
   `grants.request.capabilities: [mg_api]` (forward-compat for post-
   flip /mg reads; the session-drain lane needs NO capability per
   `drain.py`), `store: false` (IDB cache + outbox; no §6 JSON store —
   §5.3 as amended by the write-lane memo §7.1), `entry.webapp:
   dist-webapp/`.
   provisional(2026-12-16): capabilities list and store:false are the
   provisional manifest shape; if `load_manifest` validation forces a
   deviation, record it.
3. Client transport re-point (PRE-FLIP default): billy's client API
   base (`src/lib/api.ts:66` online cmd, `src/lib/offline-store.ts:1097`
   outbox flush, `:1374` inventory pull, `src/lib/events.ts:14`
   EventSource) moves to the
   proxied prefix (P1b) — a single base-URL constant so the P4 flip
   retarget is one switch. offline-store mechanics (FIFO outbox, opId
   idempotency, epoch-vintage self-heal) stay AS-IS pre-flip.

**P1b — Backend pass-through (the derived mechanism) + service credential**

The design tension (survey §3–§6): pre-flip, billy's backend remains
write-truth; the platform-hosted webapp must reach it for reads
(inventory), writes (/cmd), and optionally SSE. The mechanism derives
from artilab option A: a served prefix on the platform surface, gated
by the BFF cookie lane — adapted from in-process blueprints to a
REVERSE PROXY, because billy's backend is a separate process.

1. API side (new module in `memogarden-api/api/`, e.g.
   `api/billy_proxy.py`, plus a blueprint or direct routes owning
   `/api/v1/billy/<path>`):
   - Add the prefix to `SERVED_API_PREFIXES` in
     `api/middleware/platform.py` (`"/api/v1/billy"`) so the reserved-
     path router passes it through (:247-259) — same mechanism as the
     artilab families (commit `ac67add`).
   - Routes: exactly `POST /api/v1/billy/cmd`, `GET /api/v1/billy/
     events` (SSE streaming pass-through), `GET /api/v1/billy/health`.
     NOTHING else under the prefix (fail-closed 404) — the prefix is
     billy's route family, deliberately narrow.
   - Auth: `@_authenticate_web_session`-equivalent gating (cookie +
     CSRF + Origin) on every proxied route — zero new auth code, the
     artilab pattern. A missing/invalid session → 401 (negative test:
     the artilab scratch live-check shape: cookie 200 /
     missing_auth 401 / csrf_failed negative / backend-down 502).
   - Proxy behavior: preserve method, JSON body, and status verbatim
     to `http://127.0.0.1:7430<same sub-path>`; stream SSE
     (`text/event-stream`) chunk-by-chunk; on backend connection
     failure return 502 with a JSON error body (the client's outbox
     pause semantics treat it like a network error). Timeouts: bound
     the proxy's connect/first-byte wait; SSE stays long-lived.
   - Service credential: the proxy attaches
     `X-Billy-Proxy-Key: <key>` to EVERY forwarded request. Key
     custody: a random secret in
     `~/.config/memogarden/agents.d/billy-proxy.env` (0600; trigger-
     lane class — ungranted by design, never printed/committed; mint
     with `openssl rand -hex 32` piped straight into the file, never
     echoed to the terminal). The api reads it from its own env
     mechanism at use time.
     provisional(2026-12-16): billy's serve.ts verifies the header
     WHEN PRESENT (mismatch → 403, a rotated/leaked key cannot be
     replayed) and allows ABSENT (the legacy lanes — old PWA via the
     tunnel, importer and recon via loopback — carry no header and
     must keep working until cutover). The key's roles: attribution in
     billy's logs (the flip evidence counts proxy-lane writes), wrong-
     key rejection, and an emergency lockdown lever (set
     `BILLY_PROXY_KEY` in a `billy-serve.env` + EnvironmentFile and
     restart → every lane without the key is locked out). Enforcement
     stays OFF in normal operation. If the executor's wiring differs
     (e.g. billy reads the env file itself at startup instead of a
     unit EnvironmentFile change — avoid touching the unit if possible;
     a sysinfo unit edit is a deliberate change requiring the sysinfo
     protocol), record the wiring as a decision-of-record.
   - Tests (api repo): extend `tests/test_platform_surface.py` — the
     prefix passes the router, unauth 401, csrf negative, backend-down
     502, pass-through fidelity for /cmd, streaming for /events; the
     OTHER existing prefixes' tests stay green (no regression).
2. Billy side (worktree): serve.ts gains the optional
   `X-Billy-Proxy-Key` verification (header present → must match env
   `BILLY_PROXY_KEY` else 403; absent → proceed) + a log line marking
   proxy-lane requests. Covered by adapters tests.
3. Client side: the P1a base-URL constant points at
   `/api/v1/billy/...` (same-origin under the platform origin — no
   CORS involved; SW pass-through list updated to the proxied set).
4. Deploy + verify:
   - Build webapp in the billy worktree → package → install to
     `~/.local/share/memogarden/apps/billy/` (install = move the
     packaged dir into apps_dir; `api/apps.py` rescans on root mtime).
   - Merge + push the api work (FF with head re-check), deploy the api
     (`systemctl --user restart memogarden.service` or the workspace's
     deploy convention — verify the live restart path first), THEN
     verify live:
     `curl -s https://mg.ngjunsiang.me/apps/billy/` → 200 HTML shell;
     `curl -s https://mg.ngjunsiang.me/-/health` → JSON, no `apps`
     block (nothing flipped yet);
     launcher home lists Billy; BFF login → session cookie → proxied
     `/cmd {op:'inventory'}` round-trip 200; no-session 401; CSRF
     negative; SSE probe shows `changed`/ping frames.
   - Old-PWA non-interference: `https://billy.ngjunsiang.me/` still
     serves the OLD bundle (check a version marker or SW cache name),
     `/health` 200, a manual read+write in the old PWA succeeds, the
     hourly importer still lands mirrors (check
     `billy-sync-state.json` mtime / a Core-side count).
   - The monefy import path (`importMonefy` online-only,
     `packages/web/src/lib/api.ts:174-186`)
     rides the proxy — verify at parity (P2), not necessarily here.

**P1 exit**: new webapp live at `/apps/billy/` with BFF login and a
working proxied read+write; old PWA + importer + recon untouched; api
suite + billy suite green; commits pushed.

### P2 — Parity gate

Feature-complete vs the old PWA ON THE NEW HOST. The checklist comes
from the survey §4 client census (27 `api.*` methods; call-site counts
in survey §4 billy table). Every line below is a manual or scripted
check on `https://mg.ngjunsiang.me/apps/billy/`:

1. Replica hydration: inventory pull through the proxy fills the IDB
   replica (tx list renders; counts match the store's live counts);
   `dbEpoch` handling and the epoch-vintage self-heal (cursor-without-
   epoch → full reset, `c664c0e`) behave — exercise with a scratch
   dbEpoch rotation in a scratch store if scriptable, else code-review
   + note.
2. Offline capture (the PRIMARY use case — Taiwan test-drive): with the
   network cut (devtools offline), add an expense + an income; restore;
   outbox flushes through the proxy; opId idempotent replay produces no
   duplicates; the transaction lands in billy.db (mode=ro check) and
   mirrors to Core within the hour.
3. Write set: tx add / edit / delete (soft) / restore; tx search and
   suggest; the auto-save path (txEdit ×15 call sites — survey §4).
4. FX engine: fxPending list, fxBackfill, batch apply; currencies.top.
5. Accounts (21) and categories (55): list/add/edit/delete — strings
   translate into Core per the importer; NO Account/Category entity
   types (memory ruling).
6. Settings get/set (baseCurrency, lastAccountId).
7. Recurrence: list/get/add/edit (`recurrence.update`, the 12-11
   interactive editor `f614766`/`97f12dd`)/delete/restore; occurrence
   synthesis + claimed-index bookkeeping renders
   (`recurrenceOf`/`occurrenceIndex`); `deriveRecurrenceFromTx` on the
   add form.
8. Monefy import (`importMonefy` online-only) through the proxy.
9. PWA: install from `/apps/billy/` on the operator's devices (Android
   WebAPK + iPhone Safari — the operator test-drives billy on iPhone);
   shortcuts deep links work; offline shell loads; SW caches version
   cleanly; update banner fires on redeploy.
10. Live bump: EITHER proxied SSE (`/api/v1/billy/events`) streaming
    works cross-tab, OR refresh-on-focus is the shipped behavior.
    provisional(2026-12-16): refresh-on-focus v1 is the ACCEPTED
    default (write-lane memo §9 parked live-updates as refresh-on-focus
    with entity-change SSE as a platform follow-up); implement proxied
    SSE only if it falls out of the streaming proxy for free. Record
    the choice.
11. Auth: login panel; dead-session recovery (expire → banner with
    pending-outbox count → login → resume; readly F12 pattern); CSRF
    enforced on writes.
12. Old-PWA regression pass: all of 1–8 spot-checked on
    `billy.ngjunsiang.me` (untouched code paths, but prove it).
13. Do NOT fold billy#2 product decisions silently: if the port
    surfaces them, record them as open items, do not fix twice.

**P2 exit**: operator lookover + confirmation (the operator uses the new
webapp on their devices; per the working agreements UI changes wait for
operator lookover). This confirmation can arrive asynchronously — P3
proceeds meanwhile, but P4 does NOT start until parity is confirmed.

### P3 — Selective drain translation + flip tooling

Three lanes, all landing without changing live behavior:

**P3a — Recurrence rule → Core Recurrence (the importer gap, R3)**

1. Extend `providers/billy-importer/billy_importer/translate.py` with a
   rule translation: billy `RecurrenceRule` → Core Recurrence entity
   upsert with `refs: {billy: <rule uid>}` (the entity-lane idempotency
   pattern — verify the exact upsert shape the tada-importer's
   `recurrence_upsert` uses in
   `/home/kureshii/memogarden/providers/tada-importer/tada_importer/translate_entities.py`
   (tada's own package) and that
   `drain.py`/the entity API accepts Recurrence-type creates on the
   importer lane; the field map (frequency/anchor/endDate/amount) is
   the translation work — Core Recurrence's schema is in
   `/home/kureshii/memogarden/schemas/`; billy's frequencies: weekly/
   biweekly/every_4_weeks/monthly/quarterly/yearly/once
   (`recurrence.ts:9-18`), SG offset +480 (`recurrence.ts:79`).
2. The SELECTION FILTER (R3, criterion = implementer's provisional
   choice, RECORD IT): a rule drains IFF it can still produce a future
   occurrence as of migration day — implement as: not soft-deleted AND
   the rule's own projection (reuse `synthesizeProjectedOccurrences` /
   the `addMonthsAnchored` family via a tiny TS→data bridge, or
   reimplement the projection in Python against the rule fields AND
   TEST IT against billy's TS behavior with fixture rules) yields ≥1
   occurrence dated ≥ migration day. `'once'` rules anchored in the
   future therefore drain; rules whose `endDate` has passed or whose
   last occurrence already happened stay local history and NEVER become
   Core entities. provisional(2026-12-16): the ≥ migration-day
   projection test IS the criterion; the alternative (endDate-only
   heuristic) was rejected because 'once' and anchored-month rules make
   endDate insufficient.
3. The drain rides the importer's entity lane: the inventory response
   already carries `recurrences` on every page (`commands.ts:721-757`) —
   extend the importer's entity walk to upsert the SELECTED rules
   (etag/no-op-on-unchanged like the tx lane; rules do NOT ride the
   `(updatedAt, uid)` tx cursor — track their own applied set or
   compare translated payloads). The hourly cadence converges the live
   set before cutover; re-running is idempotent.
4. Importer tests: translation fixtures (each frequency + once +
   expired + endDate-null + soft-deleted) + selection-filter cases +
   idempotent re-run. Suite green before merge; commit in the ROOT repo
   (`providers/` is tracked there) — commit per repo, verify with
   `git -C /home/kureshii/memogarden status --short`.

**P3b — Client write-lane preparation (post-flip transport, code only —
inert until the flip)**

1. Billy's web gains the post-flip write-lane module following tada's
   5.1c pattern (`packages/web/src/lib/write-lane.ts` + `session-lane.ts`
   + `session-idb.ts`): outbox entries become TRANSLATED EFFECTS —
   a queued `tx.add` becomes a new Core Transaction entity payload with
   `refs.billy = <client-minted uuid>` (mirror the importer's
   `translate.py` field map in TS, including the `billy` provenance
   block); a `tx.edit` on an already-drained record becomes a field
   edit on its global-uuid record; soft-delete becomes a field edit
   (write-lane memo §3); recurrence interactions translate onto
   Core Recurrence entities + claimed-occurrence txs using the same
   mapping.
   - Replay transport: `POST /mg/drain` over the SESSION lane
     (cookie+CSRF, `app_id: "billy"`, Referer origin binding — the
     request's Referer must be `/apps/billy/...` per
     `drain.py:_authorize_session`).
   - Replica/read path post-flip: hydration from `/mg` queries keyed on
     GLOBAL uuids from birth (the webapp never sees internal uuids —
     write-lane memo §3); refresh-on-focus v1.
   - ACTIVATION GATE: the module reads `GET /-/health` and activates
     ONLY when `apps.billy.write_lane === true` (the 5.1c C4
     advertisement contract, `platform.py:411-450`) — before the flip
     the payload omits it and the webapp stays fully on the P1 proxied
     path. NOTHING changes until the flip.
   - Client-home decision: provisional(2026-12-16): ADAPT billy's
     existing `offline-store.ts` (it already has the replica/outbox/
     idempotency/epoch-heal machinery) and port tada's session-lane
     patterns into it, rather than adopting `@memogarden/appkit`
     wholesale (appkit lives in tada's monorepo; extraction to a
     shared SDK repo is a separate slice). This deviates from the
     spec's P14 verified-exit ("two webapps share the appkit module in
     live use") — recorded as provisional with that rationale; replay
     idempotency (no double-mints under `refs.billy`) is the
     invariant that must hold either way, TESTED.
2. Billy suite green; the new module is unit-tested against scratch
   fixtures (mocked drain endpoint + mocked `/-/health`).

**P3c — Flip tooling (`scripts/flip-billy.mjs` in the billy worktree)**

Model `scripts/flip-tada.mjs` (tada `c1c4187`): every step an exported
function (E2E-testable), scratch-safe by construction, reads billy ONLY
via `mode=ro` sqlite or loopback `/cmd inventory`, NEVER writes billy,
one-way.

`--verify` gate (prints a PASS/FAIL evidence block):
1. Walk billy's live inventory via loopback
   `POST http://127.0.0.1:7430/cmd {op:'inventory', args:{cursor, limit}}`
   to completion (keyset cursor `updatedAt|uid`); `dbEpoch` MUST be
   identical across the whole walk (a change = store mutated mid-walk →
   re-run). Live set = non-deleted txs (default `includeDeleted:false`).
2. Core side: `/mg` query over Transaction entities where
   `refs.billy` exists (api-key lane, key from `agents.d/<label>.env` —
   an AGENT key, never the operator JWT) → the drained uid set.
3. pending == 0: every live billy tx uid is in the drained set (the
   reverse direction — Core entities without a live billy tx — is the
   KNOWN zombie class, reported as a count for the P4 sweep, not a
   failure).
4. Rules: the SELECTED live-rule set (P3a criterion, evaluated for the
   migration day) equals the Core Recurrence entities carrying
   `refs.billy`; unselected rules appear in the evidence as
   "stayed-local (expired)".
5. FX queue: zero `fx_status='pending'` rows (census is 0 today;
   a non-zero queue must be backfilled first).
Print counts (live txs, drained, pending, zombies, rules
selected/stayed) as the evidence block — this block is ALSO the
pre-retirement verification recipe §13.2 requires (survey gotcha 5:
write it BEFORE the migration, not after).

`--flip`: refuses unless `--verify` PASSED IN THE SAME RUN; writes
`/home/kureshii/.local/share/billy/flip.json` (the one-way marker,
mirroring flip-tada's `app_local/flip.json`); prints the operator's
manual steps (the config line, the api restart, the post-flip
checklist). NEVER contacts billy to mutate anything — the flip's
substance is the config advertisement + the client's activation gate.

Scratch-test both modes against `/tmp/billy-52-baseline.db`-derived
scratch stores and a scratch Core (or the test instance) before the
real run; commit in the billy repo.

**P3 exit**: importer rule lane live (selected rules visible as Core
Recurrence entities with `refs.billy` — verify a few by uid), client
write-lane module inert but tested, flip tooling scratch-green, suites
green, commits pushed. Report the selection numbers (of 168 live rules:
N selected / M stayed).

### P4 — Cutover runbook (execution; EXPLICIT operator gate)

**P4 does not start until ALL of: P2 parity confirmed by the operator;
`flip-billy.mjs --verify` PASS on the live store; and an EXPLICIT
operator "go" for the flip itself.** The operator may be on retreat —
the flip step WAITS for the explicit go regardless of elapsed time
(notify-me gate; do not infer consent from silence, from the parity
confirmation, or from any other agent's message).

The operator must have the new PWA installed on their devices BEFORE
the flip (overlap install, write-lane memo §9 ordering consequence);
confirm this in the go exchange.

Execution order (each step: do → verify → note; if a step fails
non-trivially, STOP and report — the flip is one-way, so anything
before the config flip is recoverable and anything after is an
operator decision):

1. **Window prep**: note the next `memogarden-ingest.timer` run (hourly
   :00) — either schedule the flip away from :00 or
   `systemctl --user stop memogarden-ingest.timer` for the window and
   restart it at step 8. Verify no importer run can land mid-flip.
2. **Flip**: add `[apps.billy] write_lane = true` to
   `~/.config/memogarden/config.toml`; restart the api (verify the
   live restart convention first); `curl -s .../-/health` now shows
   `apps.billy.write_lane: true`; the webapp (reloaded on the
   operator's devices) activates the session lane: verify a real
   write end-to-end on the NEW webapp → Core entity with
   `refs.billy` + provenance `lane: "session"` (drain.py stamps it).
   Core is now write-truth for billy (Core era, write-lane memo §2).
3. **Recon automation flip (R2)**: edit the
   `automation-43e8a237-6396-4774-ab90-ea6830822b43` prompt — STEP
   2b-quater + the SimplyGo and season-parking lanes become CORE
   TRANSACTION EDITS (API-key lane via the automation's agent key —
   VERIFY EARLY (P3, not cutover day) which labeled key the automation
   holds and that its grants cover Transaction edits; identity
   issuance is operator-gated, so if no key fits, ASK THE OPERATOR IN
   THE GO EXCHANGE so a mint can ride the same window). Record the
   ruling amendments with the execution: in the glossary artifact
   (`core_87d23192-3558-40e2-b480-c698f457a7fb`) §Operating protocol +
   change log, and in the `memogarden-reconciliation-design` memory:
   the "corrections go via Billy, never Core" standing rulings (12-10
   SimplyGo, 12-11 utility, glossary protocol block) RETIRE with
   Core-as-state-truth; corrections are Core Transaction edits;
   back-propagation to billy goes via `refs.billy` amend on the
   drained record (keeping the billy provenance block current) where a
   correction must reach the billy-derived history — provisional(2026-12-16)
   reading of R2, recorded at execution.
4. **Importer retire** (§7.1 — with the flip, not after a grace
   period; survey gotcha 9 argues prompt retirement): deregister the
   `billy` provider so the hourly run no-ops (keep
   `memogarden-ingest.timer` — other providers ride it);
   `~/.local/share/memogarden/billy-sync-state.json` stays as the
   historical record. Zombie sweep: the count from the flip evidence
   (32 known + any new) — report it; deletion of zombie entities is an
   operator call (queues are sacred — do not bulk-delete without the
   operator).
5. **`/cmd` retires with the app (R2)**: `systemctl --user disable
   --now billy.service`. Verify :7430 refuses connections. The proxy
   lane dies with it: remove `"/api/v1/billy"` from
   `SERVED_API_PREFIXES` (defensive 404 returns) and restart the api;
   verify the webapp post-flip path needs nothing of it (session lane
   + /mg reads only). Proxy code removal (the module itself) rides the
   success-confirmation cleanup (step 9) so the rollback window keeps
   the code inert-but-present.
6. **Old-PWA retirement (readly precedent)**: delete billy's 3 Access
   apps (main `56ff4bcb…` + the two WebAPK bypasses) via the CF API
   with a FRESH operator-minted short-scoped token (custody lane;
   never printed/committed; the `memogarden-app-cleanup` token expires
   ~12-20 — mint new); remove the `billy.ngjunsiang.me` ingress line
   from `/home/kureshii/.cloudflared/config.yml` and restart
   `cloudflared-tada.service`; verify the hostname no longer routes
   and the remaining hostnames (tada/readly/artilab/mg/missy/operator)
   all still route.
7. **sysinfo records** (the system repo — commit there; no remote push
   per the standing no-remote ruling): update
   `~/sysinfo/SECURITY-INVENTORY.md` (Access apps removed, credential
   disposition), remove `~/sysinfo/systemd/user/billy.service` (or
   annotate per sysinfo conventions — follow
   `~/sysinfo/PROTOCOLS.md`), add the README manifest row documenting
   the retirement (the row was MISSING — verify-then-write), note the
   `billy-proxy.env`/`billy-serve.env` credential lifecycle in the
   security inventory's lane table if it tracks one.
8. **Post-flip verification**: the new webapp end-to-end on the live
   host (add/edit/delete/search/recurrence/offline-then-sync); Core
   spot-checks (a sample of drained uids resolvable; rule entities
   expandable client-side); the recon automation's next behavior —
   trigger one manual run (or wait for 05:00) and confirm Core
   Transaction edits land cleanly with no billy /cmd calls;
   ingest timer restored (step 1); old backend down, old hostname dead.
9. **Success confirmation + cleanup**: the operator confirms success
   (§13.2: stores stay on disk until then — `/home/kureshii/.local/
   share/billy/` and the `.bak` file remain UNTOUCHED, owned by root
   of this runbook, no writes). THEN the cleanup commit: proxy module
   removal from the api, delete `billy-proxy.env` (credential
   lifecycle end), final report. If the operator instead rules a
   rollback (re-running a backend era — write-lane memo §6: the flip
   is reversible ONLY in that direction), stop, report, and treat the
   runbook as paused at the operator's instruction.

---

## FENCES

1. **Primary-checkout builds are forbidden.** NEVER run `npm run
   build`, `npm install`, or any script that compiles, inside
   `/home/kureshii/ngjunsiang/billy` — the live unit serves
   `packages/web/dist` per-request with no-cache; a build there SHIPS
   PROD INSTANTLY (survey §1, gotcha 1). All builds in the awt
   worktree. The old PWA's served bundle (`dist/`) and its sources'
   built artifacts are NEVER rebuilt by this slice; webapp builds go
   to `dist-webapp/`.
2. **Old PWA + `/cmd` untouched until their retirement steps.** No
   changes to the old PWA's behavior (sw.js baked Access login,
   session probe), no `/cmd` gating work (R2 retires it with the app —
   the survey's option-3 api-key pre-gate is explicitly OUT of scope),
   no importer changes beyond the P3a additive rule lane, no recon
   automation edits before step 3 of P4.
3. **Suites green before every merge**: billy `npm test` (~240, count
   pinned at P0), `memogarden-api/run_tests.sh`, importer pytest.
   Never merge on red; never merge with uncommitted scratch.
4. **FF merges with head re-checks**: immediately before each merge,
   re-verify the target branch head is what you verified against
   (`git fetch` + compare). **Foreign commits in your push range →
   STOP and report** (do not rebase, do not push, do not "clean up" —
   the worktree protocol owns that situation).
5. **Push everything** (commit + push on agent judgment per the
   working agreements): billy → `github.com/ngjunsiang/billy` master
   (via its worktree branch, FF-merged), api → its repo, importer →
   the memogarden ROOT repo, sysinfo records → the sysinfo repo
   (COMMIT ONLY — no remote by design). Never push a concurrent
   session's commits.
6. **Key material never printed, logged, or committed** (custody lane,
   0600): `billy-proxy.env`, any agent API key, operator JWT, the CF
   teardown token. Mint/rotate with output piped directly into the
   file. Env files live in `~/.config/memogarden/agents.d/`.
7. **The flip and `/cmd` retirement wait for EXPLICIT operator go**
   even if the operator is on retreat — no inferred consent, no
   timeout-based proceeding (R1/R2 + the notify-me gate).
8. **No Electron work in this slice** (R4): the §12 shell template is
   not a dependency; do not scope desktop work, do not block on it.
9. **mg-host consolidation**: the webapp lives at
   `mg.ngjunsiang.me/apps/billy/` — no apex routing, no per-app
   subdomain (12-16 ruling).
10. **Stores are read-only for this slice** except the single
    `flip.json` marker at P4: inspect via `mode=ro` or loopback
    `/cmd` reads only; never write billy.db directly; the
    `/home/kureshii/.local/share/billy/` tree stays untouched after
    cutover until operator confirmation (§13.2, spec:1050-1051).
11. **Shell discipline** (next section) is binding on every command.

---

## SHELL DISCIPLINE + AWT

Copy of the ratified rules (user-global AGENTS.md §Shell discipline +
the awt skill's four obligations) — binding, not advisory:

Shell:

- Run kill/pkill in their OWN invocation — nothing after them in the
  same command. A mid-chain kill can silently void the entire
  remainder of the chain (exit 0, no output — reproduced 4×,
  2026-11-30→12-04).
- Kill by explicit pid captured in a prior command. Scope -f patterns
  to unique identifiers (e.g. a scratch root path), never a
  module/binary name shared with live services — a broad `pkill -f`
  has killed a LIVE production daemon alongside a scratch one. (For
  this slice: never pattern-kill anything resembling `billy` — the
  live unit's process is `node …/billy.js`; kill by pid only, and only
  processes you started.)
- Verify kills in a SEPARATE follow-up command using
  `ps -eo pid,cmd | grep "[p]attern"` — pgrep -f matches its own
  wrapper shell, so pgrep-based liveness checks lie.
- Recursive deletes (`rm -r*`, `git worktree remove`) use ABSOLUTE
  LITERAL paths — relative/glob targets are denied by design;
  variables fail open. Worktree cleanup starts with
  `cd <abs-worktree>` and echoes pwd before any rm -rf; a stale
  carried cwd once wiped a main checkout's node_modules.
- NEVER end a compound command inside a directory a later step
  deletes — a carried-cwd `rm`/`git worktree remove` of your own cwd
  bricks Bash (spawn ENOENT) for the session AND every subagent
  spawned afterwards. `cd <abs>` out before removal, deregister,
  remove from outside the tree, then `git branch -d`.
- Subagent Bash is NOT covered by the PreToolUse bash-guard — these
  rules apply by discipline, not enforcement.

awt (the four obligations):

1. Register EVERY worktree you create, immediately after
   `git worktree add`; branch naming follows the project's conventions
   (billy: `feat/…`); `awt register --path <wt> --task "…" --agent zcode`.
2. Heartbeat long work: `awt heartbeat --path <wt>` before ending any
   turn where progress was made and the work may outlive the TTL.
3. Check for in-flight claims before starting on a repo another agent
   may touch: `awt list --repo <repo>` (billy, tada, memogarden-api,
   the memogarden root).
4. Deregister when done, whatever the fate:
   `awt deregister --path <wt> --unlock`, then remove the worktree
   yourself if you created it and it is no longer needed.
   NEVER delete / `rm -rf` / `git worktree remove` a worktree you did
   not create — stale ones go through `awt sweep` → `awt ui` →
   user-approved `awt remove`. Never treat `awt list` output as
   permission to delete. `unique_commits > 0` means unreferenced work.

Long-running fan-out work (if the executor delegates): persist each
subagent's results to disk and commit on arrival — never hold a
fan-out only in context.

---

## REPORT FORMAT

The executor's report (and each phase's fragment as it lands) carries,
in order:

1. **Phase status**: P0…P4, each with done / blocked / not-started and
   the one-line evidence.
2. **Commits**: repo / branch / sha / pushed-or-not for every commit
   (billy, memogarden-api, memogarden root, sysinfo), plus the merge
   heads.
3. **Test counts before/after**: billy suite (P0 baseline vs final),
   api suite, importer suite; note any skipped/disabled with reason.
4. **Live-verification transcript lines** (the load-bearing ones,
   verbatim): `/apps/billy/` 200; `/-/health` before (no apps block)
   and after the flip (`apps.billy.write_lane: true`); proxy round-
   trip (cookie 200 / missing_auth 401 / csrf negative / backend-down
   502); old-PWA `/health` 200 pre-cutover and hostname dead
   post-cutover; the `flip-billy --verify` PASS evidence block (live
   txs / drained / pending / zombies / rules selected+stayed); the
   post-flip write → Core entity with `lane: "session"` provenance.
5. **Decisions-of-record** — every `provisional(2026-12-16)` marker
   resolved or re-marked with its implemented choice and rationale:
   the R3 selection-criterion implementation (exact predicate + the
   numbers: N selected / 168 live), dist-webapp build separation
   shape, SSE-vs-refresh-on-focus, manifest shape (capabilities /
   store), client home (offline-store adaptation vs appkit adoption),
   proxy wiring + credential enforcement semantics, automation
   credential lane, `refs.billy` back-propagation reading.
6. **Fence status**: each FENCE asserted held (or a violation
   explained) — especially: zero primary-checkout builds, old bundle
   byte-stability until cutover, stores untouched post-cutover.
7. **Open items**: billy#2 product decisions surfaced, zombie count
   for the operator's sweep call, anything the operator must mint
   (tokens/keys), the Electron follow-up (R1 lower priority), the
   entity-change SSE platform follow-up, the shared-appkit extraction
   (P14), store-disposition pending operator confirmation.

---

*Spec ends. Executor: start at P0; when in doubt, the ruling record
(`notes/billy-webapp-decision-memo.md`) and the write-lane rulings
(`notes/webapp-write-lane-design.md` §8) outrank this spec's
mechanical details; report deviations instead of silently adopting
them.*
