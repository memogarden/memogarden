# Artilab webapp-mode pilot — Slice B1 report (BFF session + /mg transport, JWT retired)

Subagent report, persisted on arrival 2026-12-14. Branch `feat/webapp-mode`
(worktree `~/memogarden/.wt/artilab-webapp`, HEAD at start `b07c023`),
commits `ba00751` — `feat(web): BFF session + /mg platform transport — JWT
lane retired (webapp-mode pilot, slice B1)`; 27 files, +1652/−964 — and
`a9f20e6` — `docs: ISSUES.md #2 status — /mg envelope validation landed
(slice B1)`. Local commits only (artilab has no remote; not pushed).
Survey: `artilab-webapp-survey.md` §3/§4/§10(5,6,8); pinned spec:
`artilab-webapp-pilot-spec.md` fact 6 + "Slice B1". Precedent copied-adapted:
readly `session.ts` / `api.ts` / `LoginPanel.tsx` / `SyncStatus.tsx` /
their tests (read-state machinery NOT ported — artilab keeps its own
offline wrappers).

## Per-file changes

- `packages/web/src/lib/session.ts` — **rewritten to the readly BFF leaf**:
  `CSRF_COOKIE = 'mg_app_csrf'`, `AUTH_SESSION_PATH = '/auth/session'`,
  `readCsrfCookie` (exact-name match, best-effort percent-decode, null on
  absent/empty/malformed), `setCachedCsrfToken`/`cachedCsrfToken` (live
  cookie wins over the cache), one shared in-flight `authSessionDead()`
  probe — 401 ⇒ dead; network TypeError ⇒ outage (NO verdict, offline
  posture holds); 200/403/5xx/opaque-redirect ⇒ not a verdict — plus
  `watchForAuthDeath` (TypeError-only → probe → handler, kept per spec
  since readly's semantics map 1:1) and `raiseSessionDead()` (explicit-401
  fast path). EVERY Access surface gone: `ACCESS_LOGIN_URL` (the baked kid),
  `isCdnCgiUrl`, `assertNotAccessRedirect` support, the `/health` 3-state
  probe, `notifySessionDead`, the `deadState` flag and the throttled
  focus/visibility/online recovery polling (that lane re-homes to App's
  re-probe, below). Header comment documents the leaf rule (api.ts imports
  session, never the reverse).
- `packages/web/src/lib/api.ts` — **rewritten to the platform transport**.
  RETIRED: `TOKEN_KEY`/`USER_KEY` localStorage storage, `getAuthToken`/
  `isLoggedIn`/`getUser`/`clearAuth`/`logout`, the Bearer attach in
  `request()`, `login()` POST `/auth/login`, `AuthUser`,
  `ACCESS_EXPIRED_TYPE`/`isAccessExpiredError`, `assertNotAccessRedirect`.
  NEW: `ApiError` now readly-shaped `(message, status, code, 
  contractViolation)` (call sites updated); three-shape `parseApiError`
  ({ok:false,error}, before_request `{error:{…,details:{code}}}`,
  non-JSON/empty); `isSessionDeadError` (401 ApiError) / `isCsrfError`
  (403 + `csrf_failed`); `mg()` = POST `/mg` same-origin `no-store`,
  `content-type` + `X-MG-CSRF` from the csrf pair, `AbortSignal.timeout(60s)`,
  with the **csrf refresh-and-retry-once** dance (introspect on 403
  csrf_failed, retry once, rethrow original when refresh yields nothing);
  **envelope CONTRACT validation** (ISSUES.md #2, /mg lane): a 2xx whose
  body is not `{ok: boolean, …}` throws `ApiError` with
  `contractViolation: true`, code `contract_violation` — never a success,
  never network-classified; `ok:false` on a 2xx throws ApiError carrying
  the mg error identity (`code` = `error.code ?? error.type ?? 'mg_error'`,
  message = `error.message`) so the outbox quarantine classification keeps
  working; `login(username,password)` POSTs `/auth/session` with
  `raiseOn401:false` (401 = bad credentials, no session-dead raise) and
  refreshes the csrf cache on success; `introspect()` = GET `/auth/session`
  probe wrapper; `purgeRetiredAuthKeys()` deletes the two stale localStorage
  keys (survey gotcha 8 — the ONLY sanctioned mention of those key names in
  src/, see guard test). KEPT: `api<T>()` REST helper for the GATED route
  families only — header comment per spec ("operator decision memo pending;
  do not add new users") — now with NO auth header, same-origin/no-store
  defaults, parseApiError on !ok, session-dead raise on explicit 401.
- `packages/web/src/lib/sync-status.ts` — vocabulary: `'jwt-expired'` →
  `'session-expired'` (BFF session dead — paused, sign-in required, queue
  kept); `'auth-expired'` REMOVED.
- `packages/web/src/components/SyncChip.tsx` — single `session-expired` chip
  case (readly tone: "Sign in to sync · N pending", title notes queued
  changes are kept); comment updated.
- `packages/web/src/components/Login.tsx` — **DELETED** (the full-view
  console-style form and its 30-day-JWT copy retire with the JWT lane).
- `packages/web/src/components/LoginPanel.tsx` — **NEW**, readly adapted:
  form root `data-testid="login-panel"`, error line
  `data-testid="login-error"`, labelled Username/Password inputs with
  `autocomplete` hints; submit → `login()` → on success `resumeAfterLogin()`
  + `queryClient.invalidateQueries()` (the panel sits inside the provider;
  outbox.ts stays react-free); 401 ⇒ "Invalid username or password.",
  anything else ⇒ "Couldn't reach MemoGarden, try again."; submit button
  uses artilab's `btn small` (readly's `text-btn` class doesn't exist here).
- `packages/web/src/App.tsx` — **non-blocking rewrite**: `authed` state,
  `getUser`/`isLoggedIn`, the `!authed` full-view `<Login>` swap,
  `doLogout`, the `artilab:unauthorized` listener, `ACCESS_LOGIN_URL`
  sign-out button, and local `sessionDead` state all RETIRED. The app view
  always renders; the session-dead banner is derived from the sync store
  (`status === 'session-expired'`): "Sign in to MemoGarden — N queued
  change(s) kept on this device / — reading offline." hosting
  `<LoginPanel/>`. Kept: update-available banner, offline/error banners,
  popstate/`artilab:navigate` routing, local-uuid alias resolution,
  remap/quarantine BroadcastChannel effects, boot `triggerFlush`, offline
  triggers. The focus/visibility/online triggers now no-op the flush while
  paused on session-expired and instead run a **re-probe of /auth/session**
  (throttled 5s, readly `recoverThenSync` semantics): positively-not-dead ⇒
  clear the pause (idle, or offline when navigator says so), drain,
  invalidate queries — sign-in from another tab recovers this tab too.
- `packages/web/src/lib/query-client.ts` — **NEW**: `createQueryClient()`
  extracted from main.tsx (spec's "main handler" test target). queryCache
  onError: `isSessionDeadError(error) ⇒ raiseSessionDead()` — sets the
  session-dead banner state via the one registered handler; NEVER
  clearAuth, never navigates. Default options unchanged (retry:false,
  refetchOnWindowFocus, staleTime 5s, networkMode always).
- `packages/web/src/main.tsx` — module-scope
  `setSessionExpiredHandler(() => setSyncStatus('session-expired'))` (any
  api-layer raise lands in the same store the banner reads), boot
  `purgeRetiredAuthKeys()` (once, silently), `createQueryClient()`, SW
  registration unchanged. `ApiError`/`clearAuth`/`isAccessExpiredError`/
  `navigate`/manual-401 handler gone.
- `packages/web/src/lib/outbox.ts` — drain vocabulary: `jwt-expired` and
  `auth-expired` collapses to **`session-expired`**. `isAuthReject` →
  explicit-401 branch (`isSessionDeadError`): pause, `setSyncError(null)`,
  queue kept verbatim, NO clearAuth, NO `artilab:unauthorized` dispatch.
  NEW `isCsrfError` branch: a 403 `csrf_failed` that survived mg()'s
  retry-once PAUSES like a 401 (the double-submit pair is unrecoverable
  until sign-in; quarantining would drop user data over a recoverable
  state) — genuine 403 `permission_denied` still quarantines via
  `PERMANENT_HTTP_STATUSES`. `isPermanentReject` now keys `PERMANENT_MG_TYPES`
  on `err.code` (was `err.type`) and hard-excludes 401/csrf_failed lanes
  (never quarantine user data). The `!getAuthToken()` pre-check and the
  AccessSessionExpired catch branch are gone; the TypeError branch
  classifies via the shared `authSessionDead()` probe (dead ⇒
  session-expired, else offline). Empty-pass status resolution preserves an
  existing session-expired pause. The Web Lock `artilab-outbox` + head-drain
  re-read + retrigger teardown discipline is UNCHANGED. NEW export
  `resumeAfterLogin()`: offline ⇒ status offline (no drain); else idle +
  `await triggerFlush()` (query invalidation lives with the LoginPanel
  caller).
- `packages/web/src/lib/offline-artifacts.ts` — `shouldServeCache` accepts
  `TypeError` OR `isSessionDeadError` (cached pages `cached:true` in both
  cases); contract-violation ApiErrors match neither lane ⇒ visible-error
  path, never cached. Header comment updated. The
  `OfflineUnavailable` throw moves to the new ctor
  (`code: 'offline_unavailable'`). No fetch plumbing touched (B2).
- `packages/web/src/lib/artifacts.ts` — `openPdf`: header/Bearer +
  `assertNotAccessRedirect` removed (comment reworded); `createArtifact`'s
  ApiError moved to the new ctor; imports trimmed. Fetch plumbing otherwise
  untouched (B2).
- `packages/web/src/lib/documents.ts` — `downloadPayload`/`openSourceFile`:
  header/Bearer removed, comments reworded; `getAuthToken` import dropped.
  Fetch plumbing untouched (B2).
- `packages/web/src/lib/scopes.ts` — `fetchChain`: header/Bearer removed;
  `getAuthToken` import dropped. Chain fallback degradation untouched (B2).
- `packages/web/src/components/Topbar.tsx` — `user`/`onLogout` props and
  the ⎋ sign-out button removed (the BFF session has no client-side user
  blob and no sign-out route in scope — noted below).
- `packages/web/src/styles.css` — new `login-panel` block: inline
  flex-wrapping form inside `.banner`, compact inputs using theme vars,
  full-width error line, ≤560px reflow (fields go 50%-width, inputs 100%),
  `.btn` margin reset inside the panel.

### Test changes

- `test/session.test.ts` — **NEW** (readly port + artilab specifics):
  constants, csrf cookie parse/cache, probe verdict matrix (401/200/403/5xx/
  opaqueredirect/TypeError), same-origin probe shape, shared in-flight
  probe, watchForAuthDeath lanes (non-TypeError ignored; probe-confirmed
  death raises handler without navigation, re-raises idempotently;
  unreachable raises nothing), raiseSessionDead, and a source regression
  guard (session.ts free of `cdn-cgi`/`ACCESS_LOGIN`/`ngjunsiang`/`/health`/
  `1dd97ff0`).
- `test/session-recovery.test.ts` — **DELETED** (subject retired: the
  /health 3-state probe + recovery polling + baked-URL assertions).
- `test/api.test.ts` — **rewritten**: wire shape (POST /mg, same-origin,
  no-store, 60s signal, csrf header, body passthrough for a generic op,
  csrf omitted when absent, cached-token fallback after login), envelope
  contract (ok:true unwrap; ok:false 200 → code=SemanticError;
  non-envelope 200 → `contract_violation` + `contractViolation:true`,
  asserted NOT session-dead and NOT handler-raising; non-JSON 200 parse
  fallback), three-shape parser cases, csrf refresh+retry-once matrix,
  login success/401-no-raise/network-TypeError-with-dead-probe, introspect,
  gated-REST helper (no auth header, method/body passthrough, 401 raise),
  `purgeRetiredAuthKeys` (deletes the two keys, keeps others, survives
  storage failure), isSessionDeadError/isCsrfError.
- `test/outbox.test.ts` — token setup lines dropped; 401 test rewritten
  (session-expired pause, queue verbatim, NO storage writes — the session
  is cookie-side); NEW csrf_failed-pause test (403 csrf_failed + 401
  introspect ⇒ pause, never quarantine, count stays 1); NEW
  `resumeAfterLogin` drain test (pause → healthy mock → drained, remapped,
  idle). All other lanes (quarantine, 5xx, TypeError→offline, remap races,
  retrigger, BroadcastChannel) green unchanged.
- `test/app.test.tsx` — **rewritten**: boots into the app view with no
  session at all (no login swap, no panel outside a banner) + artifact list
  renders; NEW 401 mid-session test using the REAL `createQueryClient()`:
  session-dead banner + hosted panel appear, topbar stays, no navigation,
  no storage writes.
- `test/login-panel.test.tsx` — **NEW** (readly adapted): banner hosting
  with labelled inputs + app-view-stays-up assertions, submit paths
  (login called / 401 line / could-not-reach line / no resume on failure),
  resume called on success, and a real-resume integration case (banner
  clears when the live `resumeAfterLogin` resets the pause; `outboxActual`
  via `vi.importActual` drives the genuine drain path).
- `test/offline-app.test.tsx` — rewritten for the new model: offline boots
  still land in the cached list (login-wall assertions flipped to
  "login-panel never appears"); chip pending-count test kept; the
  full-view-login/capture-preserve scenario and the sign-out confirm
  scenario RETIRED (subjects gone); NEW session-expired pause tests (chip
  "Sign in to sync", banner hosts panel, focus touches NO /mg while paused;
  fresh-mount focus re-probe with the session alive clears the pause and
  drains the held op). afterEach now joins any in-flight flush via
  `triggerFlush()` before `deleteDatabase` (an in-flight drain holding a
  closed IDB handle was producing unhandled InvalidStateError rejections —
  see decisions).
- `test/offline-reads.test.ts` — 401 expectation FLIPPED to the new
  semantics (serves cached page marked `cached:true` — that is the B1
  point); NEW 403-propagates test (real HTTP errors still propagate); NEW
  contract-violation test on an /mg read (`getEntityDataOffline` with a
  non-envelope 200 ⇒ visible error, never cached); `offline_unavailable`
  assertion updated to the new ctor.
- `test/documents.test.ts` — dropped the `authorization: Bearer jwt-1`
  header assertion on the flag POST (header no longer sent).
- `test/debug-inspector.test.tsx` — Topbar render loses the removed
  `user`/`onLogout` props.
- `test/webapp-mode.guard.test.ts` — **NEW**: file-wide banned-string scan
  over `src/`: `access_token`, `user_info`, `Authorization`, `Bearer`,
  `/auth/login`, `cdn-cgi`, `1dd97ff0` (Access kid prefix), `ACCESS_LOGIN`.
  Single sanctioned exemption: `lib/api.ts` may contain the two STORAGE KEY
  NAMES only (the `RETIRED_STORAGE_KEYS` removal block — the same spec that
  bans the strings also mandates boot-time deletion, so the literal must
  exist once); a second test pins that api.ts still bans every other token.

## Verification evidence

- `npm run typecheck` (repo root): **0 errors** (all three workspace tsc
  passes; web was the only one with errors during the work).
- Web suite (from `packages/web`, vitest 5, jsdom): **21 files, 191/191
  tests passed**, 0 unhandled errors. Incoming baseline was 152 tests / 19
  files; net +39 tests (session.test 21 replaces session-recovery 12, api
  → 25, outbox → 17, app 2, offline-app 5, offline-reads → 17, documents 7,
  new login-panel 6 + guard 2).
- Server suite: **2 files, 16/16 passed** (untouched, sanity only).
- No dev server started; no requests to 7428/8600/7400/7429; nothing built
  in the primary checkout.
- Banned-string grep over `src/` at HEAD: only `lib/api.ts:65`
  (`RETIRED_STORAGE_KEYS`) remains, as designed.

## Decisions / deviations / open questions

1. **UX CHANGE — flagged for operator lookover (per task)**: the full-view
   login screen is GONE. The app always renders; a dead/absent session shows
   a non-blocking banner (`.banner` variant) hosting the compact LoginPanel;
   cached artifacts stay readable underneath. Corollary: the ⎋ sign-out
   button is removed (there is no sign-out route in B1 scope — readly has
   none either; logout would be DELETE /auth/session, deferred). The old
   "login preserves /capture draft route" behavior is retired with the
   login screen (non-blocking means the route never changes on sign-in).
2. **Guard-test exemption**: the spec bans `access_token`/`user_info`
   file-wide AND mandates boot-time deletion of those same keys — the
   deletion literal has to live somewhere. The guard exempts exactly
   `lib/api.ts` for exactly those two names (removal-target only), with a
   second test asserting api.ts bans everything else. Flagged here for the
   parent review; alternative was string-splitting obfuscation, rejected.
3. **`api<T>()` ctor ripple**: ApiError's shape changed from
   `(status, message, type)` to readly `(message, status, code,
   contractViolation)`. All src constructors updated (offline-artifacts,
   outbox, artifacts) plus the one test asserting the `OfflineUnavailable`
   marker (now `code: 'offline_unavailable'`).
4. **csrf_failed drain lane**: a surviving 403 `csrf_failed` PAUSES as
   session-expired instead of quarantining (403 is in
   `PERMANENT_HTTP_STATUSES`, so without this the stale-csrf-after-death
   case would DROP queued user data). Genuine permission 403s still
   quarantine. Data-safety choice; spec didn't pin it explicitly.
5. **Multi-tab recovery**: readly's session.ts has no recovery probe (its
   offline.ts does the focus re-probe). Artilab's equivalent lives in
   App.tsx's existing focus/visibility/online handlers (5s throttle,
   `/auth/session` introspection) — it preserves the old auto-recovery
   behavior (sign-in in another tab clears the pause) without the retired
   /health polling. The banner also clears via the panel's own
   `resumeAfterLogin`. Readly clears the pause on a NOT-dead probe verdict
   even when the probe couldn't classify (outage ⇒ idle ⇒ next failure
   re-pauses); artilab does the same (bounce is harmless, readly-faithful).
6. **query-client extraction**: the spec's test list includes a "main
   handler" test; the queryCache onError is now in `src/lib/query-client.ts`
   (`createQueryClient()`) so app.test mounts the REAL error routing.
   main.tsx is wiring-only.
7. **Teardown race fix in tests**: App's boot `triggerFlush()` could still
   be in flight when afterEach `deleteDatabase()` closed IDB — an unhandled
   InvalidStateError per test file. afterEach now `await triggerFlush()`
   (joins the single-flight flush) before deleting. Production code
   unaffected (the drain handles IDB failures by degrading).
8. **Left untouched (inert)**: several untouched test files still set
   `localStorage.setItem('access_token','jwt-1')` in beforeEach (edit-panel,
   artifact-*, offline-reads, documents, debug-inspector). Nothing reads
   those keys anymore; they are legal (guard scans src/ only) and were left
   per minimal-scope. A B2/D cleanup can drop the dead lines.
9. **GATED comments** on the seven gated route families are B2's per the
   slice plan; B1's touches to those call sites were strictly auth-header
   removal, so no GATED markers were added yet.
10. **`api()` REST semantics**: kept a permissive helper (parses whatever
    2xx JSON body) — the artifact-list REST envelope is still unvalidated
    (the ISSUES.md #2 wart remains on the REST lane until B2; the status
    note in ISSUES.md says exactly that). Envelope validation on /mg is the
    B1 deliverable.

## Not done here (by spec)

- Fetch plumbing for artifacts/documents/scopes (mg query/search rewrites,
  gated degradation, GATED comments) — Slice B2.
- No api-repo changes; no dev-server/E2E/cutover actions (Slice D /
  operator). Committing the report itself was explicitly excluded.
