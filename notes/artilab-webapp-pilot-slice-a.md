# Artilab webapp-mode pilot — Slice A report (build base + SW v4, auth untouched)

Subagent report, persisted on arrival 2026-12-14. Branch `feat/webapp-mode`
(worktree `~/memogarden/.wt/artilab-webapp`, based on artilab master
`b95db9e`), commit `959046c` — `feat(web): path-scoped service worker v4 +
/apps/artilab/ build base (webapp-mode pilot)`; 15 files, +813/−427. Local
commit only (artilab has no remote; not pushed). Pre-implementation survey:
`artilab-webapp-survey.md`; pinned spec: `artilab-webapp-pilot-spec.md`
(Slice A + Fences). session.ts / api.ts / Login.tsx / outbox.ts /
offline-*.ts untouched (Slice B1 scope).

## Per-file changes

- `packages/web/src/lib/base.ts` — **NEW**, readly shape: `APP_BASE =
  '/apps/artilab/'`, `SW_URL = ${APP_BASE}sw.js`, `SW_SCOPE = APP_BASE`;
  header documents it as the single anchor (vite base, precache plugin,
  paths, worker drift-guard).
- `packages/web/vite.config.ts` — `base: APP_BASE` imported from
  `./src/lib/base.js`; the dead `/api` + `/health` → 7429 dev proxies are
  gone, replaced by `ARTILAB_DEV_API`-conditional `/mg` + `/auth` proxies
  (none when unset, no `changeOrigin`); plugins now come from
  `precache-plugin.js`; vitest jsdom config unchanged.
- `packages/web/precache-plugin.ts` — **NEW** (artilab's plugins were inline
  in vite.config; extracted on the readly layout). Exports
  `collectPrecacheUrls(files, base = '/')`, `manifestHash(json)`,
  `artilabPrecache()` (manifest emitted via `generateBundle`, URLs
  re-anchored from the RESOLVED `config.base`), and `swBuildHashPlugin()`
  (kept by name — the idempotent `// build: <hash12>` stamp at
  `writeBundle`). Manifest shape switched from the v3 `{version, assets}` to
  readly v4 `{urls}` (sw.js v4 reads `body.urls`).
- `packages/web/index.html` — manifest link + apple-touch-icon →
  `/apps/artilab/...` (hardcoded — index.html cannot import TS; drift
  guarded by build-anchors.test.ts), with the readly explanatory comment.
- `packages/web/public/manifest.webmanifest` — `start_url`/`scope`/`id` →
  `/apps/artilab/`; all six icons re-anchored; shortcut `/search` →
  `/apps/artilab/search` (incl. its shortcut-96 icon); share_target
  `/capture` → `/apps/artilab/capture` with GET + title/text params kept.
- `packages/web/public/sw.js` — **v4 rewrite** on the readly family:
  `BASE`/`VERSION='v4'`, `SHELL_URL = BASE`, caches `artilab-shell-v4` /
  `artilab-runtime-v4`; `PASS_EXACT = {${BASE}precache-manifest.json}`,
  `PASS_PREFIX = ['/mg', '/auth']` (kept as drift insurance per the pinned
  spec — a path-scoped worker can't see them, but a wrongly re-rooted one
  must never intercept data routes); FALLBACK_SHELL + cacheFirst prefixes
  re-anchored under BASE; single guarded `cachePut` choke point (GET + ok +
  basic + unredirected); `activate` deletes ONLY `artilab-*` caches (also
  clears the legacy root-worker `artilab-shell-v3`/`artilab-runtime-v3`;
  never sibling apps'); every `caches.match` names its cache;
  `NAV_RACE_MS = 300` kept with the readly non-OK-loses-the-race semantics;
  durable-invariants header rewritten for what the worker does now — ALL
  Access-recovery artifacts retired (baked kid `1dd97ff0…` URL, synthetic
  302 `loginRedirect`, `isAuthRedirect`/`isLoginPageOrRedirect` guards,
  `/health`, `/api`, `/cdn-cgi` pass-throughs — the dropped surfaces are
  described in prose without the literal dead tokens).
- `packages/web/src/lib/sw-register.ts` — **NEW**, readly copy with the
  artilab header: `isBroaderScope` + `isOurWorkerScript` (scriptURL gate —
  only the legacy `<origin>/sw.js` or under-prefix scripts are evicted,
  never a foreign platform-level worker), `unregisterBroaderWorkers`,
  `registerServiceWorker()` (never throws).
- `packages/web/src/lib/update.ts` — poll target `fetch('/')` →
  `fetch(APP_BASE)`; header + catch-comment adapted (Access wording →
  session layer).
- `packages/web/src/main.tsx` — PROD block registers via
  `registerServiceWorker()` (replaces bare `register('/sw.js')`); the
  `'/capture'` literal (line 18 pathname guard) →
  `` `${APP_BASE}capture` ``; everything else untouched (B1 rewrites the
  auth handler).
- `packages/web/src/lib/paths.ts` — all six routes re-anchored:
  `hrefFor` returns `${APP_BASE}…` for list/search/documents/capture and
  `${APP_BASE}a/<uuid>` / `${APP_BASE}d/<uuid>` deep links (the platform has
  NO SPA fallback — these must be real paths; manifest shortcut +
  share_target land on them); `parsePath` strips the APP_BASE prefix first
  and tolerates the bare form (dev server, legacy callers) plus the
  no-trailing-slash app root; `navigate` unchanged.
- `packages/web/src/components/Topbar.tsx` — the brand link's root-anchored
  `href="/"` routed through `hrefFor({ name: 'list' })` (found by the
  src-wide grep the spec ordered). No other root-anchored route literals
  remain in `src/` (the bare comparisons left in `paths.ts` are the
  prefix-stripped route table itself, by design).
- `packages/web/test/sw-offline.test.ts` — rewritten for v4 (note: artilab's
  SW test file is `sw-offline.test.ts`, not readly's `sw.test.ts` — same
  role): plugin helper tests (anchored `collectPrecacheUrls`, stable
  `manifestHash`); base-drift guard (`BASE == APP_BASE`, `VERSION 'v4'`,
  `SHELL_URL = BASE`, cache names); PASS lists exact; retired surfaces
  absent file-wide (`/health`, `/api`, `cdn-cgi`, `ACCESS_LOGIN`,
  `ACCESS_LOGIN_URL`, `loginRedirect`, `isAuthRedirect`,
  `isLoginPageOrRedirect`, `ngjunsiang`, kid fragment `1dd97ff0`); fallback
  shell + cacheFirst prefixes under BASE (incl. the monochrome pair);
  nav-race 300 + non-OK-loses markers; 503 fallback text; single `.put(`
  call site inside the guarded choke point; artilab-prefix-only cache
  deletion with the legacy v3 pair documented; no unscoped `caches.match`;
  build-stamp marker; behavioral runner test of `precacheShell` (clean
  `basic` response cached, redirected one skipped — fake `Request` stand-in,
  see decisions); dist-dependent tests kept and re-anchored (`{urls}` shape,
  every URL under APP_BASE, stamp hash matches sha256 of the manifest).
- `packages/web/test/build-anchors.test.ts` — **NEW** (readly F13):
  index.html manifest/apple-touch anchors exact + no root-absolute URL
  outside APP_BASE (data: URIs exempt, `/src/main.tsx` pinned exemption);
  manifest start_url/scope/id/icons + shortcut + share_target anchored with
  params kept; `APP_BASE === '/apps/artilab/'` pinned.
- `packages/web/test/paths.test.ts` — rewritten: anchored-form mapping for
  all six routes, bare-form tolerance, no-trailing-slash root, lookalike
  collisions (`/apps/artilab/searchx`, `/other/search`), hrefFor
  round-trips + exact APP_BASE values + never-root-absolute.
- `packages/web/test/access-login-sync.test.ts` — **DELETED**: its subject —
  the sw.js↔session.ts `ACCESS_LOGIN` byte-sync guard — is retired by
  design (the sw.js half is gone in v4; session.ts's half is rewritten in
  Slice B1, which replaces the guard with the webapp-mode guard test's
  banned-strings sweep). Expected by the pinned spec.

## Verification evidence

- `npm run typecheck` (worktree root): server + web both clean, exit 0.
- Full web suite (vitest from `packages/web`, jsdom config): **Test Files
  19 passed (19); Tests 152 passed (152)**. Baseline was 19 files / 137
  tests; net +15 = sw-offline rewrite (10 → 18 tests, file kept),
  +build-anchors (10 tests), +paths.test expansion (12 → 17), −
  access-login-sync (−2).
- Server package untouched: 2 files / **16 tests passed** (sanity run).
- `npm run build` in the WORKTREE only (primary checkout never touched; no
  dev servers, no prod ports):
  - `dist/index.html`: every URL under `/apps/artilab/` (module js, css,
    manifest, apple-touch icon) except the `data:` favicon — grep-verified.
  - `dist/precache-manifest.json`: `{urls}` with 12 entries, ALL under
    `/apps/artilab/` (shell `/apps/artilab/`, 2 hashed assets, 8 icons incl.
    apple-touch + shortcut-96, manifest).
  - `dist/sw.js`: `const BASE = '/apps/artilab/'` (line 65), `const VERSION
    = 'v4'`, `const NAV_RACE_MS = 300`, trailing `// build: 907b88c7f7b9`
    verified equal to sha256(dist/precache-manifest.json)[:12];
    grep-count 0 for `1dd97ff0`, `ACCESS_LOGIN`, `loginRedirect`,
    `isAuthRedirect`, `isLoginPageOrRedirect`, `cdn-cgi`, `ngjunsiang`,
    `/health`, `/api`.

## Decisions / deviations / open questions

1. **File-name deviation**: the spec/task named `test/sw.test.ts`; artilab's
   existing SW test is `test/sw-offline.test.ts` — I rewrote that file
   (same role, keeps artilab's dist-dependent build tests that readly's
   sw.test lacks). `test/paths.test.ts` as named.
2. **Plugin extraction**: artilab's precache + stamp plugins were inline in
   vite.config.ts (survey noted this); the spec asked for a
   `precache-plugin.ts` taking the resolved base, so I extracted BOTH
   plugins into it (readly layout) and kept `swBuildHashPlugin` by name —
   vite.config now wires `artilabPrecache()` + `swBuildHashPlugin()`.
3. **Manifest shape `{urls}`**: v3's `{version, assets}` became readly's
   `{urls}` so sw.js v4 can stay on the readly body-parsing shape; the
   version marker lives in `VERSION = 'v4'` + the build stamp.
4. **First build emitted an empty manifest** — two call-site bugs caught and
   fixed: bundle keys are '/'-prefixed (collector expects bare
   dist-relative), and public/ files (icons, manifest) plus index.html are
   absent from the generateBundle bundle keys — now listed explicitly in
   `PUBLIC_SHELL_FILES` and re-anchored/merged by `collectPrecacheUrls`
   (Set-deduped). Worth a parent review glance: this is the one place I
   diverge mechanically from readly (readly walks dist on disk in
   closeBundle; artilab emits at generateBundle — kept artilab's emission
   point to preserve its build-report behavior).
5. **`NAV_RACE_MS` omission caught by tests**: my first sw.js draft dropped
   the `const NAV_RACE_MS = 300` declaration while keeping `navigationRace`
   (a would-be ReferenceError on every navigation in production); the
   rewritten test's marker assertion caught it before commit.
6. **Behavioral runner test uses a FakeRequest stand-in**: Node's `Request`
   rejects relative URLs (a real worker resolves them against its script
   base), so the sandbox passes a minimal `{url, method:'GET'}` class — the
   production `new Request(u)` is unchanged and correct in a worker.
7. **PASS_PREFIX kept non-empty** (`['/mg', '/auth']`) exactly as the pinned
   spec demands, where readly has `[]`; the header explains the
   drift-insurance rationale honestly.
8. Session.ts still carries its `ACCESS_LOGIN_URL` + `/cdn-cgi` machinery —
   untouched by design (B1); nothing in Slice A's src imports the retired
   sw.js tokens, so no dangling references.

## Not done here (by spec)

- Auth/session surfaces (session.ts, api.ts, Login.tsx, outbox.ts,
  offline-*.ts) — Slice B1. `/auth/login` still wired client-side until B1.
- The seven gated REST route families — untouched (decision gate).
- No dev-server smoke, no E2E, no cutover actions (Slice D / operator).
