# Readly webapp-mode pilot — Slice A report (SW v4 + build base)

Subagent report, persisted on arrival 2026-12-13. Branch `feat/webapp-mode-sw`
(worktree `~/.wt/readly-webapp-sw`), commit `502dd4d` — `feat(web): path-scoped
service worker v4 + /apps/readly/ build base (webapp-mode pilot)`; 6 files,
+256/−188. Not pushed at time of report (merge into `feat/webapp-mode` follows
review). Pre-implementation survey: `readly-webapp-pilot-survey.md`.

## Per-file changes

- `packages/web/vite.config.ts` — `base: APP_BASE` imported from `./src/lib/base.js`;
  dead `:7428` proxy replaced by `READLY_DEV_API`-conditional `/mg` + `/auth`
  proxy (no proxy when unset, no `changeOrigin`).
- `packages/web/precache-plugin.ts` — `collectPrecacheUrls(files, base = '/')`;
  base from `resolved.base`; manifest emission + hash stamp logic unchanged.
- `packages/web/index.html` — manifest link + apple-touch-icon → `/apps/readly/...`.
- `packages/web/public/manifest.webmanifest` — `start_url`/`scope`/`id` →
  `/apps/readly/`, icons → `/apps/readly/icons/...`.
- `packages/web/public/sw.js` — v4 rewrite: `BASE`/`VERSION='v4'`, all constants
  re-anchored, `PASS_PREFIX = []`, all Access recovery retired, generic
  `isCacheable` guard funneling every write through one `cachePut` (GET + ok +
  basic + unredirected), `activate` deletes only `readly-*` caches (also clears
  the legacy v3 pair), every `caches.match` names its cache, 503 fallback kept.
- `packages/web/test/sw.test.ts` — v4 assertions (base drift guard, Access
  artifacts absent file-wide, single guarded put site, readly-prefix deletion,
  no unscoped `caches.match`, nav-race/non-OK markers).

## Verification evidence (reported by the subagent)

- Typecheck clean; `Test Files 11 passed` / `Tests 91 passed` (baseline 87).
- `dist/index.html`: all URLs under `/apps/readly/` (manifest, icon, module
  `assets/index-*.js`, css) plus the `data:` favicon.
- `dist/precache-manifest.json`: 9 URLs, all `/apps/readly/...`.
- `dist/sw.js` tail: `// build: 05b7479f4408`; `const BASE = '/apps/readly/'`,
  `const VERSION = 'v4'`; Access-artifact grep count 0.

## Open decisions / notes from the subagent

- Prompt contradiction (resolved): the brief asked for the `/cdn-cgi/` drop to be
  stated in the header comment AND for the literal token to be absent from the
  file; resolved by describing the drop without the literal token. Same for
  `/health` and `'/api/'` in comments.
- `PASS_PREFIX` kept as `[]` (structure preserved, exact test assertion).
- `cacheFirst` fallback now `caches.match(req, { cacheName: SHELL_CACHE })`
  instead of v3's unscoped match.
- Test comment reworded away from `scripts/e2e-offline.mjs` (subagent believed it
  absent from the worktree; it exists at the repo root — check at review).
- No dev-server smoke test was run.
