# Slice 5.1b phase 3 — tada companion viewer webapp (report)

Implementing session: 2026-12-14. Worktree
`/home/kureshii/.wt/tada-51b-web`, branch `feat/companion-webapp` (off tada
main `2f3bb53`), registered with awt (agent zcode). Binding spec:
`notes/tada-electron-51b-design-decisions.md` decisions 16–18 +
`notes/tada-electron-companion-fact-drain-ruling.md` (R2/R3, companion
reality, phone-first addendum) + client-platform spec §5.3/§11. Nothing was
merged; the primary checkout and all live services were untouched; scratch
ports never needed (no scratch platform work).

## What landed

Four commits, pushed to `origin/feat/companion-webapp` (NOT merged to main):

| Commit | Content |
|---|---|
| `0b5f15e` | feat(web): dual build outputs — APP_BASE anchoring, companion worker + manifest |
| `eb98d87` | feat(web): companion viewer runtime — BFF session lane, /mg read lane, read-only gating |
| `7e5d7eb` | feat(package): memogarden.app.yaml webapp mode + scripts/package-app.mjs |
| `a4e167d` | test(web): companion webapp — in-step anchors, BFF lane, /mg adapter, packaging |

New/changed files (all under the worktree):

- `packages/web/src/lib/base.ts` (NEW) — the single anchor source:
  `WEBAPP_APP_BASE = '/apps/tada/'` literal + `APP_BASE` from the build-time
  `__APP_BASE__` define ('/' default, WEBAPP_APP_BASE for webapp),
  `isWebappMode()`, `SW_URL`/`SW_SCOPE`, and a `setWebappModeForTests` hook
  (same pattern as `localStore.setTestCtx`).
- `packages/web/vite.config.ts` — defineConfig now mode-dispatching: default
  build unchanged (dist/, root base, legacy precache+hash plugins, /cmd
  /health /events dev proxies); `--mode webapp` → base `/apps/tada/`,
  `outDir dist-webapp/`, `__APP_BASE__` define, precache manifest
  app-anchored, plus `webappRuntimePlugin` (swaps in the companion worker +
  webapp manifest AFTER the hash stamp so the worker hash IS the manifest
  hash, anchors index.html's public refs — Vite never rewrites those,
  refuses a root-anchored shell, drops the stray `public/webapp/` copy).
  Webapp dev proxy: `TADA_DEV_API` env → scratch platform only, unset = NO
  proxy (readly pattern).
- `packages/web/public/webapp/sw.js` (NEW) — the path-scoped companion
  worker v1: `BASE='/apps/tada/'`, `tada-companion-shell/runtime-v1` caches,
  precache from the tada `{version, assets}` manifest shape, PASS_EXACT =
  precache manifest only, cache guard (`res.ok && type 'basic' &&
  !redirected`, GET-only, single cachePut choke point), 300 ms navigation
  race, explicit cacheName matches. NO Access bake, no /cmd /health /reload
  /events pass-throughs (unreachable from the scope), no push, no share
  target, no outbox. Legacy `public/sw.js` v13 untouched (keeps all of
  those for the PWA).
- `packages/web/public/webapp/manifest.webmanifest` (NEW) — start_url /
  scope / id = `/apps/tada/`, all icons app-anchored, NO share_target, NO
  shortcuts (capture surfaces are desktop-only in v1).
- `packages/web/src/lib/sw-register.ts` (NEW) — readly port:
  `isBroaderScope` / `isOurWorkerScript` / `unregisterBroaderWorkers` /
  `registerServiceWorker` (evicts broader-scoped registrations ONLY when
  they carry our own script; sibling apps and foreign/platform workers are
  never touched).
- `packages/web/src/lib/session.ts` — the platform `/auth/session` BFF lane
  behind the webapp gate: `CSRF_COOKIE='mg_app_csrf'` (JS-readable,
  exact-name parse, percent-decode, malformed=absent), `AUTH_SESSION_PATH=
  '/auth/session'` at origin root, HttpOnly session cookie never touched,
  `bffSessionDead()` (401 = dead; network TypeError = outage NOT death;
  opaque redirect/edge wall = not a verdict), `bffIntrospect` /
  `bffLogin` (credentials → POST /auth/session, never persisted, csrf
  cache), `raiseSessionDead`, `signInToSync` (webapp: raises the panel
  handler, NEVER navigates; PWA: unchanged ACCESS_LOGIN assign),
  `authSessionDead` dispatch (electron → false; webapp → bffSessionDead;
  else the legacy /health probe, byte-identical).
- `packages/web/src/components/LoginPanel.tsx` (NEW) — readly-port login
  form for the auth banner; non-blocking; exact 401 message; no
  auto-redirect anywhere.
- `packages/web/src/lib/mg.ts` (NEW) — the /mg data lane: paginated
  `POST /mg {op:'query', type:'Task'|'Recurrence', count, start_index}`
  with the X-MG-CSRF double submit; 403 `csrf_failed` → GET /auth/session
  → retry ONCE (second failure propagates); 401 → `raiseSessionDead()` +
  `MgAuthError`; network deaths → `watchForAuthDeath`. The adapter
  (`entityToItem` / `entityToTemplate`) maps Core entities in the REAL
  drained shapes onto the tada `Item` (fixtures verified against
  `packages/electron/src/mapping.ts` + appkit `toDrainRecord` +
  `providers/tada-importer/tada_importer/translate_entities.py` +
  `api/handlers/drain.py` overlays):
  - uid from `data.source_id` (uuid-gated; no identity → row SKIPPED,
    never invented), title required,
  - `start_at` UTC → naive wall clock in the item zone (`utcIsoToNaive`,
    Intl-based, DST-verified),
  - timestamps: `metadata.etag` (importer lane) → `data.drain.
    client_{created,updated}_at` (appkit lane) → Core row
    `created_at/updated_at` → `'1970-01-01T00:00'` sentinel (ItemSchema
    requires the fields; a visible 1970 stamp beats a fabricated recent
    one),
  - degrade-not-fabricate: NO completedAt/notes/recoveries/reschedules
    (Core doesn't carry them in v1 — the UI degrades), missing
    time_zone → the app default zone (`DEFAULT_TADA_ZONE='Asia/Singapore'`,
    mapping.ts's constant), malformed duration/tags/links degrade per
    field without dropping the row, Recurrence without rrule → template
    with no rule (no virtual occurrences).
- `packages/web/src/lib/companion.ts` (NEW) — the pull orchestration: one
  /mg inventory load (Task + Recurrence in parallel) applied to the SAME
  local replica as a FULL replace (`localStore.applySyncPull(full)`) —
  the replica's IndexedDB persistence (tada-offline stores) is therefore
  exactly the cache of the last successful /mg load, and offline boots
  hydrate from it. Failure classification mirrors the PWA pull
  (MgAuthError → auth-expired banner; probe-dead → auth-expired; else
  offline/error; cached views never blanked). `wireCompanionTriggers` =
  online/visibility/focus → pull (re-auth on reconnect; plain cache
  posture, NO Access probes).
- `packages/web/src/lib/sync-engine.ts` — webapp branches: `triggerFlush`
  doubles as a pull nudge (no outbox, no /cmd), `pullLatest` routes to
  `pullCompanion`, `queueMutation` throws the new `ReadOnlyViewerError`
  BEFORE any enqueue or local apply (data-layer backstop),
  `wireSyncTriggers` → `wireCompanionTriggers`. Electron + PWA branches
  byte-identical.
- `packages/web/src/hooks.ts` — `useTadaMutation` / `useDoneMutation` /
  `useFocusMutation` return inert mutations in webapp mode (mutate →
  read-only toast) BEFORE useMutation's onMutate can apply optimistic
  state to the replica. This is tada's own §10.35 pick-mode read-only
  precedent ("affordances visible but inert") applied permanently.
- `packages/web/src/App.tsx` — webapp gating: PushButton + SyncButton
  hidden (no push, no TickTick lane), SSE `watchStoreEvents` skipped (no
  /events lane in v1 — documented follow-up), boot dispatches
  `pullCompanion()` instead of `triggerFlush()`, the auth banner hosts the
  LoginPanel (sign-in re-arms the pull) while the PWA banner keeps its
  ACCESS_LOGIN button, and a new dismissible offline banner
  ("offline — showing the last synced data") renders in webapp mode only
  (§5.3 read-cache posture).
- `packages/web/src/components/TimelineView.tsx` — viewer hides the
  capture surfaces (afloat add form, per-day ＋ button, unschedule ↩,
  drag hint bar) and disables drag-to-schedule/reschedule; check/star stay
  visible but inert via the hooks (§10.35 precedent).
- `packages/web/src/lib/launch.ts` — APP_BASE-aware deep links:
  `launchAction` strips the app base before matching (`/apps/tada/i/<ref>`
  resolves; with base '/' this is byte-identical to the legacy behavior),
  `itemPath`/`itemHref` mint app-anchored URLs (copy-link works under the
  platform), `wireLaunches` rewrites to `APP_BASE`, and `openAddFloating`
  is a no-op with the read-only toast in webapp mode.
- `packages/web/src/lib/tray.ts` / `update.ts` — webapp-mode no-ops (the
  viewer has no reminder push to reconcile; the '/' fingerprint poll is
  meaningless on the platform origin — the scoped worker's build-hash
  reinstall owns deploy pickup there).
- `packages/web/src/main.tsx` — PROD + non-electron: webapp registers via
  `registerServiceWorker()` (SW_URL/SW_SCOPE + broader-worker eviction);
  PWA keeps `navigator.serviceWorker.register('/sw.js')` untouched.
- `packages/web/src/styles.css` — small `.login-panel` block (existing
  palette vars only).
- `memogarden.app.yaml` — `modes: [electron, webapp]`;
  `entry.webapp: dist-webapp/` = the path INSIDE the packaged dir
  (the old "kept populated packages/web/dist/" placeholder replaced,
  comments updated).
- `scripts/package-app.mjs` (NEW) — readly port: copies repo
  `memogarden.app.yaml` verbatim + `packages/web/dist-webapp/` →
  `<out>/tada/{memogarden.app.yaml, dist-webapp/}`; default
  `--out build/apps`; refuses a root-anchored dist (`src="/assets/` /
  `href="/manifest.webmanifest` check), refuses a dist whose sw.js is not
  the companion worker (`const BASE = '/apps/tada/'` identity check),
  refuses a slug mismatch, and refuses to replace a non-package `<out>/
  tada`. Extra `--root/--dist/--manifest` flags exist for tests (defaults
  unchanged from readly's shape).
- `.gitignore` — `dist-webapp/` (build output, never committed).
- `package.json` / `packages/web/package.json` — `build:webapp` script
  (`tsc && vite build --mode webapp`), root `package:app` +
  `web:dev:companion` (dev server with `--mode webapp`).

## Test counts

| | before | after |
|---|---|---|
| web test files | 25 | 30 |
| web tests | 366 (green after building dist/) | **430** (green; 366 existing untouched + 64 new) |

New test files: `webapp-build.test.ts` (base ↔ sw in-step, worker
invariants: cache guard choke point, explicit cacheName matches, Access /
push / outbox / legacy-route absence — code AND comments, manifest install
posture, sw-register scope hygiene), `webapp-session.test.ts` (probe
semantics incl. concurrent de-dupe, lane dispatch never touches /health in
webapp mode, watchForAuthDeath raise/quiet, csrf parsing, login/introspect,
signInToSync never navigates), `mg-adapter.test.ts` (fixtures in the real
drained shapes; pagination; csrf retry once with the rolled-cookie
simulation; 401 → handler + MgAuthError; full degrade matrix),
`webapp-ui.test.tsx` (LoginPanel submit/401/disabled; inert done mutation
proves replica + outbox untouched; queueMutation backstop),
`package-app.test.ts` (package shape, idempotent rerun, all four refusals,
repo manifest shape). `tsc --noEmit` clean; full repo `npm run build` green.

## Build outputs (dist/ vs dist-webapp/)

- `dist/` (default `npm run build -w @tada/web`) — unchanged shape:
  root-anchored `src="/assets/…` shell, legacy `sw.js` v13 (Access bake +
  push + share target + /cmd pass-throughs intact), root-anchored
  `manifest.webmanifest` (start_url `/`, share_target, /add shortcut),
  `{version:'v13', assets:['/', '/assets/…']}` precache manifest, build
  hash appended (`// build: …`). Electron runtime behavior byte-compat.
- `dist-webapp/` (`npm run build:webapp -w @tada/web`) — app-anchored
  shell (`src="/apps/tada/assets/…"`, `href="/apps/tada/manifest.webmanifest"`,
  zero root-anchored refs), companion worker (`const BASE = '/apps/tada/'`,
  `tada-companion-*` caches, `// build: 3a01068ffd72` stamped), webapp
  manifest (`start_url/scope/id = /apps/tada/`, no share_target/shortcuts),
  anchored precache manifest (`/apps/tada/`, `/apps/tada/assets/…`).

## Packaging smoke run

`node scripts/package-app.mjs --out /home/kureshii/.cache/tada-51b-pkg-smoke`
→ wrote `…/tada/` with `memogarden.app.yaml` verbatim (slug tada, modes
[electron, webapp], `entry.webapp dist-webapp/`) + `dist-webapp/`
(20 files, 714 KiB). Then validated the PACKAGE with the platform's own
loader (read-only, against the api repo's poetry env):
`api.apps.load_manifest(Path('…/tada'))` → OK: slug tada, modes
[electron, webapp], `_webapp_dir_abs = …/tada/dist-webapp` (resolves
inside the package dir and exists). The temp dir was then removed with an
absolute-path `rm -rf` in its own invocation (verified gone).

Install command for the operator overlap window (NOT executed — fences):

```
npm run build:webapp -w @tada/web && node scripts/package-app.mjs
# then: copy build/apps/tada into the platform apps root (or point
# [platform] apps_dir / MEMOGARDEN_APPS_DIR at build/apps) and reload the api
```

## Deviations from decisions 16–18 (with reasons)

1. **base.ts exports TWO constants** (`WEBAPP_APP_BASE` literal + `APP_BASE`
   from the define) instead of APP_BASE-from-define alone. Reason:
   vite.config.ts itself needs the webapp anchor at config-load time, where
   the vite define does not exist (the config module is evaluated by node);
   and the in-step test needs a build-independent constant to compare the
   worker source against. Semantics are decision 16's: one source file, the
   literal is it, the define switches the build, the test pins the worker.
2. **package-app.mjs refusal surface is slightly stronger than readly's**:
   beyond the root-anchored index check it also verifies the worker is the
   path-scoped companion one (BASE literal). Reason: tada is a DUAL build —
   the realistic packaging failure is installing the legacy dist or legacy
   worker; readly has no legacy twin to guard against. Also gained
   `--root/--dist/--manifest` test flags (defaults identical to readly's).
3. **Offline cache = the shared replica IndexedDB**, not a separate
   read-cache store. Reason: a full `applySyncPull` replace makes the
   existing replica exactly "the cache of the last successful /mg load"
   (decision 17's posture), hydrated offline by the store the UI already
   reads; a second database would have meant a parallel read path for no
   fidelity gain.
4. **Read-only UX posture**: capture surfaces are HIDDEN (add forms, ＋,
   push/ticktick buttons, add deep links); card affordances (check/star)
   stay visible but INERT with a read-only toast. Reason: tada's own
   §10.35 pick-mode precedent for read-only states; hiding every
   affordance across Timeline/Detail/Review would be a much larger diff for
   v1. Documented as polish follow-up if the operator wants full hiding.
5. **`watchForAppUpdates` (§10.44 banner) disabled in webapp mode**: on the
   platform origin `/` is the platform root, not the app shell, so the
   served-build fingerprint has nothing to compare. The scoped worker's
   byte-different build-hash reinstall covers deploy pickup. Follow-up:
   poll `${APP_BASE}` instead if a banner is wanted.
6. **No SSE in v1 (as specified)** — live refresh is pull-trigger-only
   (online/visibility/focus). Follow-up (recorded for the parent): the
   platform's `/events` stream (spec §11.1) can drive the same debounced
   `pullCompanion()` the legacy `live.ts` wiring drives for the PWA; the
   shape is already in place, only the EventSource hookup + a decision
   about platform SSE semantics for app webapps are missing.
7. **Entity-fidelity caveat (inherent to v1 entities-only, decision 17)**:
   completed/cancelled history lives in Core as Event/Note facts, which the
   viewer does not render yet — past-day done rails come back EMPTY (never
   fabricated), and desktop-completed items drained as Task entities render
   as still-open (Core's wire data carries no completedAt). Fact rendering
   is the documented follow-up.
8. **Timestamp sentinel**: entities carrying none of etag / drain
   client-*_at / Core row timestamps get `1970-01-01T00:00` for the
   schema-required createdAt/updatedAt rather than an invented recent
   stamp.
9. **`normalize: v13` precache manifest shape retained** (tada's
   `{version, assets}` rather than readly's `{urls}`) so the legacy plugin
   stays byte-identical for dist/; the companion worker reads `assets`.

## Contract facts verified during implementation (for the parent's review)

- `api/apps.py serve_app`: sw.js gets `Service-Worker-Allowed: /apps/tada/`;
  bare `/apps/tada` 308s to the trailing slash; html+sw.js no-cache.
- `api/apps.py load_manifest`: modes accepts webapp; entry.webapp must
  resolve inside the package dir and exist (validated against the real
  smoke package — see above).
- `api/middleware/web_session.py`: `mg_app_session` HttpOnly + `mg_app_csrf`
  JS-readable; POST/GET/DELETE /auth/session; CSRF double-submit compares
  `X-MG-CSRF` to the cookie on unsafe methods (403 `csrf_failed`).
- `POST /mg` envelope: `{ok:true, actor, timestamp, result:{results:[…],
  total, start_index, count}}`; entity rows carry core_-prefixed `uuid`,
  `type`, `data` (parsed JSON), Core-side `created_at/updated_at`.
- Entity data shapes: electron lane = mapping.ts projection + `data.refs.tada`
  + `data.drain.{device?,client_created_at?,client_updated_at?}` + resolved
  `data.relations` (targets core_-global; raw string fields like
  `data.recurrence_of`/`data.follows_from` keep the internal tada uids —
  which is what the adapter and the replica's link rendering want);
  importer lane = translate_entities.py + `metadata.{source,etag,
  tada_source}`.

## Not done here (per phase plan / fences)

- Phase 4 E2E extension (the readly `scripts/e2e-webapp.mjs` scratch
  harness is the template; only skimmed, untouched).
- Any cutover/ingress/Access step; `tada.service` and `~/.local/share/tada`
  untouched; live platform (:7400) untouched.
- The report file itself is NOT git-committed (parent commits it).
