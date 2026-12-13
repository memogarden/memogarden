# Artilab webapp-mode pilot — fix-round report (2026-12-14)

Branch: `feat/webapp-mode` in `/home/kureshii/memogarden/.wt/artilab-webapp`
Commit: `86a1d55` (`fix(web)+test+docs: review fix round F1–F10 (webapp-mode pilot)`), parent `f2df263` (23 files changed, +932/−100; local commit only — artilab has no remote).
Inputs: `notes/artilab-webapp-pilot-review-code.md`, `notes/artilab-webapp-pilot-review-spec.md`, `notes/artilab-webapp-pilot-spec.md`, `notes/artilab-webapp-pilot-slice-b2.md`, `notes/artilab-webapp-pilot-slice-d-e2e.md`.

## Per-finding changes (F1–F10)

### F1 (P2, review-code #1) — Distinct truthful search-limited notices
- **Files**: `packages/web/src/components/ArtifactList.tsx`, `packages/web/src/lib/offline-artifacts.ts`, `packages/web/test/artifact-list.test.tsx`.
- **Change**: Kept offline substring search single-page (no offline pagination, `has_more: false`, `limited: sorted.length > offset + rows.length`). Split the `[data-testid="search-limited"]` banner in `ArtifactList.tsx` into two distinct truthful messages:
  - Offline (`pageData.cached`): `"Offline search covers your downloaded pages only (showing first N of M cached matches) — refine the query or go online for everything."`
  - Online: `"Results may be limited server-side — refine the query."`
- **Tests**: Updated the online search-limited test and added an offline cached-pages cap test (`SEARCH_LIMIT + 5` cached rows) in `artifact-list.test.tsx`.

### F2 (P3 #2 + #3) — Coherent requested-size pagination + Prev offset history
- **Files**: `packages/web/src/lib/artifacts.ts`, `packages/web/src/lib/documents.ts`, `packages/web/src/lib/offline-artifacts.ts`, `packages/web/src/components/ArtifactList.tsx`, `packages/web/src/components/DocumentList.tsx`, `README.md`, `packages/web/test/artifact-list.test.tsx`, `packages/web/test/documents.test.ts`.
- **Change**: Verified against `memogarden-api/api/handlers/{core,soil}.py` (read-only) that `start_index` and `total` address the pre-visibility SQL set while `filter_visible` runs after `LIMIT/OFFSET`. Changed `pageFromRows` (`artifacts.ts`), `listDocuments` (`documents.ts`), and `offlineListPage` (`offline-artifacts.ts`) to step `next_offset = offset + limit` (requested page size), keeping `rows.length > 0 && (total === undefined || next < total)` so an empty page always terminates pagination. Replaced arithmetic `offset - PAGE_SIZE` in both `ArtifactList.tsx` and `DocumentList.tsx` with a per-page `offsetHistory: number[]` stack (reset to `[0]` on filter change; Next pushes deduplicated `next_offset`, Prev pops history, page number = `offsetHistory.length`). Updated `README.md` §Data plane wording.
- **Tests**: Updated unit assertions for `next_offset` in `artifact-list.test.tsx` and `documents.test.ts`; added component-level pagination tests for both `ArtifactList` and `DocumentList` covering shortened pages, 0-row end detection, and exact Prev history walk.

### F3 (P3 #4) — Fetch timeout / abort classified as outage
- **Files**: `packages/web/src/lib/api.ts`, `packages/web/src/lib/offline-artifacts.ts`, `packages/web/src/lib/outbox.ts`, `packages/web/test/api.test.ts`, `packages/web/test/session.test.ts`, `packages/web/test/offline-reads.test.ts`, `packages/web/test/outbox.test.ts`.
- **Change**: Verified in Node that `AbortSignal.timeout()` rejects with a `DOMException` whose `name === 'TimeoutError'`. Added `isTimeoutError(e)` (classifies by `name === 'TimeoutError' || name === 'AbortError'`) and `isOutageError(e)` (`e instanceof TypeError || isTimeoutError(e)`) in `api.ts`. Updated `shouldServeCache` (`offline-artifacts.ts`) to use `isOutageError(err) || isSessionDeadError(err)`. Updated `flushPass` (`outbox.ts`) to pause with `status: 'offline'` and `error: null` on `isTimeoutError(err)` without calling `authSessionDead()`. `watchForAuthDeath` (`session.ts`) continues to ignore non-`TypeError` errors so no session probe is fired on timeouts/aborts.
- **Tests**: Added tests for both `TimeoutError` and `AbortError` `DOMException`s in `api.test.ts`, `session.test.ts`, `offline-reads.test.ts` (all five offline read wrappers), and `outbox.test.ts` (verifying `/auth/session` is not called).

### F4 (P3 #5) — Degraded-ness per-fetch in-memory only; offline views render cached provenance
- **Files**: `packages/web/src/lib/offline-db.ts`, `packages/web/src/lib/offline-artifacts.ts`, `packages/web/test/offline-reads.test.ts`, `packages/web/test/artifact-detail.test.tsx`.
- **Change**: Removed `degraded?: boolean` from `CachedArtifact` and stopped persisting `degraded` in `idbCacheDetailIfClean` (also stripping any pre-fix `degraded` key from existing rows while continuing to preserve cached `sourceFact`/`document`/`remediation` across degraded fetches). In `getArtifactOffline`, removed reading `row.degraded`; cached rows with cached provenance blocks (`sourceFact !== undefined || document !== undefined || remediation !== undefined`) or `local: true` return `cached: true` without `degraded` so `ProvenanceStrip` renders the cached blocks. Non-local rows that have never had any provenance cached compute `degraded: true` in-memory on read so `ProvenanceStrip` does not falsely label a PDF artifact `"none (captured note)"`. Online degraded views remain unchanged (no strip, `detail-degraded` shown).
- **Tests**: Updated `offline-reads.test.ts` to verify no `degraded` key in IDB and that going offline after a degraded fetch returns the preserved provenance blocks without `degraded`; added a test for never-projected server rows; added an `ArtifactDetail` component test in `artifact-detail.test.tsx` verifying `ProvenanceStrip` renders cached blocks offline after an intervening online degraded fetch.

### F5 (P3 #6) — Contract violations surface on the scopes-chip lane
- **Files**: `packages/web/src/lib/offline-artifacts.ts`, `packages/web/src/lib/artifacts.ts`, `packages/web/src/components/ArtifactList.tsx`, `packages/web/src/components/DocumentList.tsx`, `packages/web/src/components/ArtifactDetail.tsx`, `packages/web/src/components/EditPanel.tsx`, `packages/web/test/offline-reads.test.ts`, `packages/web/test/artifact-list.test.tsx`.
- **Change**: Rethrow `ApiError` when `err.contractViolation === true` in both `scopeMapOffline()` (`offline-artifacts.ts`) and `scopeMap()` (`artifacts.ts`) instead of returning silent `{}` (real HTTP 5xx errors still fall back to `{}` so chips degrade to short uuids). Rendered `scopesQuery.isError` as a visible `.error` (`role="alert"`) across all four consumers (`ArtifactList`, `DocumentList`, `ArtifactDetail`, `EditPanel`), gated by `!query.isError` on the list views to avoid duplicate alerts when both requests fail.
- **Tests**: Added unit assertions in `offline-reads.test.ts` (`scopeMapOffline()` rejects with `contract_violation`) and a component test in `artifact-list.test.tsx` (scopes query returns a mangled 200 while list succeeds → `.error` alert renders visibly).

### F6 (P3 #8) — Truthful session-dead banner copy
- **Files**: `packages/web/src/App.tsx`, `packages/web/test/app.test.tsx`.
- **Change**: Reworded the session-expired banner copy in `App.tsx` to one short truthful line reactive to `online`/`offline` events:
  - `sync.pending > 0`: `"Sign in to MemoGarden — N queued change(s) saved locally."`
  - `sync.pending === 0`, offline: `"Sign in to MemoGarden — offline, showing saved data."`
  - `sync.pending === 0`, online: `"Sign in to MemoGarden — showing saved data."`
  Also guarded the boot-time `navigator.onLine === false` check in `App.tsx` with `!pausedOnSession()` so mounting while already `session-expired` does not overwrite the pause status with `'offline'`.
- **Tests**: Updated and expanded `app.test.tsx` covering online/0-pending (asserting `"reading offline"` is absent), offline transition/0-pending, and singular/plural queued-changes copy.

### F7 (P3 #7, drive-by) — Not reproduced (already guarded); regression test added
- **Verification**: Inspected `packages/web/src/components/DebugInspector.tsx` lines 495–540 directly. Both `statement.row.balance.toFixed(2)` call sites (lines 501 and 533) were **already guarded** by `{statement.row.balance != null && (...)}` at lines 500 and 530 (introduced in `7b18391`).
- **Action**: Left `DebugInspector.tsx` and `ISSUES.md` unmodified (no false fix note added). Added a regression test in `packages/web/test/debug-inspector.test.tsx` hovering a `balance: null` row across both tooltip paths (statement-only row and fragment-inside-statement row) to pin null-balance safety.

### F8 (spec advisory A1) — `sw-register.ts` unit tests
- **Files**: `packages/web/test/sw-register.test.ts` (new).
- **Change**: Ported `memogarden-readly/packages/web/test/sw-register.test.ts` adapted to artilab (`/apps/artilab/`): tests `isBroaderScope`, `isOurWorkerScript`, `unregisterBroaderWorkers` (broader+our-script evicted across `active`/`waiting`/`installing` slots; foreign platform-level root worker `/platform-sw.js`, script-less registration, own scope, and sibling `/apps/readly/` untouched), and `registerServiceWorker`.

### F9 (spec advisory A2) — Post-install deep-link E2E step + README known limits
- **Files**: `scripts/e2e-webapp.mjs`, `README.md`.
- **Change**: Added step 10b to `scripts/e2e-webapp.mjs` after SW install + login: looks up seeded `"Synthetic statement 001"`'s uuid from IDB and executes a direct `page.goto('/apps/artilab/a/<uuid>')` in the same page context, asserting the shell boots via the SW's non-OK navigation fallback and renders the artifact detail (`SYNTHETIC-CONTENT-001` + degraded notice). Named the step explicitly noting that cold pre-SW deep links 404 by design. Documented the cold deep-link limitation (platform serves `entry.webapp` verbatim with no SPA fallback) and operator workaround (visit `/apps/artilab/` once per browser profile to install the worker) in `README.md` §Known limits.

### F10 (spec advisory A3) — `watchForAuthDeath` wrap on document binary lanes
- **Files**: `packages/web/src/lib/documents.ts`, `packages/web/test/documents.test.ts`.
- **Change**: Wrapped the `fetch()` calls in `downloadPayload` and `openSourceFile` in `try/catch` invoking `watchForAuthDeath(err)` before rethrowing, matching `openPdf` (`artifacts.ts`).
- **Tests**: Added `documents.test.ts` tests verifying both functions trigger the `/auth/session` probe and raise the session-dead handler on network `TypeError` + 401 probe verdict, and that 404 surfaces as `ApiError`.

## Verification evidence (at HEAD `86a1d55`)

- `npm run typecheck` (worktree root, `@artilab/server` + `@artilab/web`): **0 errors**.
- Web unit suite (`vitest run` from `packages/web`): **22 files, 235/235 passed** (baseline was 21 files / 212 tests → **+1 file, +23 tests**). `webapp-mode.guard.test.ts` passed **2/2 unmodified**.
- Server unit suite (`vitest run` from `packages/server`): **2 files, 16/16 passed**.
- E2E orchestrator (`node scripts/e2e-webapp.mjs`, scratch ports 17400/18600 only):
  - **Run 1** (`/tmp/artilab-e2e-fix-run1.log`): **34/34 steps PASS**, 0 uncaught pageerror, prod health (`:7400` + `:8600`) up at start and end, scratch root removed.
  - **Run 2** (`/tmp/artilab-e2e-fix-run2.log`): **34/34 steps PASS**, 0 uncaught pageerror, prod health (`:7400` + `:8600`) up at start and end, scratch root removed.
  - Post-install deep-link step passed both runs (`/apps/artilab/a/<uuid>` booted shell via SW non-OK-nav fallback and rendered `"Synthetic statement 001"`).
- Environment hygiene verified post-runs: zero `api_scratch` processes running, ports 17400/18600 free, `~/.cache/memogarden-artilab-e2e` absent, primary checkout `/home/kureshii/memogarden/memogarden-artilab` untouched at `b95db9e`, `memogarden-api` and `memogarden-system` read-only (only pre-existing untracked `.python-version` / `start-dev.sh`).
