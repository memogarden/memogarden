# Offline-first adequacy review — artilab, missy, project studio, operator console, android

**Date:** 2026-12-24 · **Reviewer:** other-surfaces subagent (fan-out of 4).
Report persisted verbatim by the parent session from the subagent's completion
report (all facts verified in-repo by the reviewer; work items at the end).

# Per-surface assessment

## 1. artilab (`/home/kureshii/memogarden/memogarden-artilab/`) — strongest posture; the reference implementation

**Deployment state**: webapp-mode cutover is DONE — `artilab.service` is inactive/dead, tunnel re-pointed to the platform (:7400), installed at `~/.local/share/memogarden/apps/artilab/` with `memogarden.app.yaml`. Caveat: the repo README still says "Until cutover, the live deployment still runs the old shape" — stale doc, operator-facing misinformation.

**Offline layers present** (three-layer family):
- Layer 1 (SW): path-scoped `sw.js` v4 at `/apps/artilab/sw.js` (scope `/apps/artilab/`), manifest-driven precache, build-hash stamp forcing re-install, 300ms navigation race (cached shell beats tunnel 502/503), strict cache guard (`res.ok && type 'basic' && !redirected`), per-app cache namespace (`artilab-*` only).
- Layer 2 (IndexedDB replica `artilab-offline`, `packages/web/src/lib/offline-db.ts`, 771 lines): metadata cached on demand, LRU-bounded bodies (MAX_BODIES 500 / MAX_BODY_BYTES 40MB), scopes cached, dirty-row + pending-op protection, all consistency-critical ops in single multi-store IDB transactions, `navigator.storage.persist` requested.
- Layer 3 (FIFO outbox, `packages/web/src/lib/outbox.ts`): create/edit queue with optimistic `local-<uuidv7>` rows, atomic remap + persistent aliases, quarantine on permanent 4xx, session-pause on 401, cross-tab Web Lock + BroadcastChannel. E2E (`scripts/e2e-webapp.mjs`, 1127 lines) covers offline reload, offline capture queueing, and queue survival across a second offline reload.

**Gaps**:
- Source PDFs and document bytes are NOT cached — `openPdf` / document file lanes blob-fetch on demand (verified: no blob/ArrayBuffer handling in `offline-artifacts.ts`); offline "Open PDF" fails. The LRU covers extracted markdown `content` only.
- Restored REST projections (spans overlay, document payload tables, chains blast radius) are fetched live; only the artifact detail strip blocks are cached (`idbCacheDetailIfClean`). Offline detail views degrade partially.
- Scope edits online-only (governance writes never queue — deliberate, fine).
- Documents list live-only by construction (`superseded_by IS NULL` hard-coded server-side; `/mg` lacks the mode).
- Offline search = local substring over cached rows only (server search is `/mg`).

## 2. missy (`/home/kureshii/memogarden/memogarden-missy/`) — shell offline excellent, data offline absent

Cutover DONE 2026-12-17 (platform webapp `/apps/missy/`, legacy :7431 retired, old-host deep links 301 via consolidation worker). The SW (`packages/web/public/sw.js`, v6) is the same family as artilab's: path-scoped, precache + build stamp, nav race, cache guard, per-app cache namespace, legacy root-worker migration logic in `sw-register.ts`. E2E (`scripts/e2e-offline.mjs`) verifies cold deep links via SW navigation fallback and cold offline shell boot.

**The gap**: data is `POST /mg` with `cache: 'no-store'`, deliberately PASS through the SW (`PASS_PREFIX = ['/mg', '/auth']`, sw.js:75), and the app has NO IndexedDB — only `localStorage` theme + `sessionStorage` captured-counts. Offline = cached shell + truthful error states; zero readable content. Missy is read-only (a PDF viewer for chat logs), so offline read caching is the natural, low-risk next step. Reinforcing factor: the BFF session is 30-day-rolling/90-day-absolute (`api/middleware/web_session.py`), so the cookie survives long outages — artilab's serve-cache lane even treats a dead 401 session as cache-servable; missy has nothing to serve.

## 3. project studio (`/home/kureshii/memogarden/mg-project-studio/`) — zero offline machinery, stale, undeployed

- Dev-stage and 9 months stale (`docs/status.md` last updated 2026-03-16, Session 27). NOT installed on the platform (`~/.local/share/memogarden/apps/` = artilab, billy, missy, readly, tada — no project-studio), no `memogarden.app.yaml`; README deploy path (`/var/lib/memogarden/apps/project-studio/` via Flask static) reflects the retired shape.
- Auth: the retired legacy lane — JWT + API key in `localStorage` (`mg_auth_token` etc., `src/lib/stores/auth.ts`), Bearer header on `POST /mg`, `/auth/login` + `/auth/me`. Not the BFF cookie lane.
- Offline: no service worker, no manifest, no IndexedDB, no PWA anything (grep confirms zero hits). SSE observe mode (`src/lib/services/sse.ts`) is inherently online (has backoff reconnect — fine to degrade).
- Any offline investment here is premature before a disposition decision (revive-into-platform vs park); that decision is the work item.

## 4. Operator console (inside `memogarden-api`, served at `/operator/*` platform aliases; legacy `/console` LAN-only)

- Server-rendered Jinja shells (`api/templates/console_*.html`) + inline client JS fetching `/api/v1/...` live (triage, items, scopes, identity, providers, enrollments, occurrences, reconciliation, audit). Zero offline machinery — no SW, no caching layer, no manifest. `bootWithSessionProbe` in `console_base.html` deliberately renders the chrome even when offline ("offline — the chrome still renders"), but every data area just fails.
- Most console operations are governance writes (scope cascades, key mint/revoke, enrollment approvals, reconciliation decisions) that arguably should remain online-only even under an offline-first policy.
- Reasonable target: ratify "online-only by design" + a truthful offline notice; PWA-installability is a possible later nicety, a read-replica is high-effort/low-value.

## 5. Android provider app (`/home/kureshii/memogarden/memogarden-android/`) — offline-tolerant, not offline-fast

- Ingestion: WorkManager 15-min periodic + one-shots; sha256 dedupe server-side + local `uploaded(uri, last_modified, size)` ledger → **no data loss offline**; files wait for the next tick.
- Trellis: poll-first by ruling (de-googled 2026-12-15, no FCM), 15-min floor; shelf holds last synced state offline; dismissals journal locally first (OEM-proof via ShelfDiff) and flush on a later pass — offline-safe.
- **Gaps**: NO `NetworkType` constraints on any WorkManager request and failures return `Result.success()` ("retry on the next cadence tick", `NotificationSyncWorker.kt:154`) → after reconnect, catch-up can wait up to 15 min (or longer under OEM battery management, per the realme field note). Files >25 MiB server cap are skipped-and-recorded, never retried (completeness gap, not strictly offline). Auth is offline-safe (AndroidKeyStore-wrapped key); IdP device-flow refresh needs network, acceptable.

# Proxy/platform nuances (cross-cutting, verified)

- ONE platform origin: `memogarden.service` :7400 behind the cloudflared tunnel; `mg.ngjunsiang.me` (primary + the android trellis's API surface), plus `readly`/`artilab` hostnames also → :7400. Host allowlist enforced (403 InvalidHost, `api/middleware/platform.py`).
- Apps path-scoped under `/apps/<slug>/` with `Service-Worker-Allowed`; the platform has NO SPA fallback under `/apps/<slug>/` — cold deep links 404 until the app's SW is installed; the SW navigation fallback is what makes them work. Deliberate, worth restating in the power session (it makes "SW installed" a hard precondition for offline deep links on every app).
- Data plane is `POST /mg` → SW GET-only caching can never cover data; **all data-level offline caching must be app-layer** (artilab's IDB+outbox is the proven pattern). Session cookies (`mg_app_session` HttpOnly + `mg_app_csrf` double-submit, 30d rolling/90d absolute) survive long outages, so offline reads are not auth-blocked; artilab even serves cache on 401.
- The client-platform spec (§11.2) only specifies webapp offline as "plain cache + re-auth on reconnect" — artilab's Layers 2/3 already exceed the spec; the pattern is undocumented as a standard.

# Work items for the offline-first power session

| # | Item | Surface | Size |
|---|------|---------|------|
| 1 | **missy offline read replica** — IDB cache of conversation list + viewed threads (write-through on view, cached-captions, serve-cache on outage/dead-401 like artilab's `shouldServeCache` lane); optional local substring search over cached threads. Reuses artilab's offline-db patterns; missy is read-only so no outbox needed | missy | M |
| 2 | **Extract/standardize the webapp offline family** — SW template + precache plugin + cache guard + IDB replica + outbox are duplicated per-app; bless the pattern (spec §11.2 update or §5 appkit roadmap note) so missy/PS/next apps converge instead of diverging | platform | M |
| 3 | **artilab PDF/bytes caching** — optionally cache opened PDF bytes in the existing LRU (size-capped, pending-op-exempt), plus spans/document-payload caching on view | artilab | S–M |
| 4 | **artilab docs refresh** — README/HANDOVER still describe the retired legacy deployment as live (artilab.service is dead; cutover happened) | artilab | XS |
| 5 | **Console offline ruling** — ratify online-only by design; add truthful offline notice (chrome already renders offline); document that governance writes stay online-only | console | S |
| 6 | **Project studio disposition decision** — prerequisite to any offline work: revive into webapp mode (BFF session, `/mg`, app.yaml, path-scoped SW, offline family) or park; 9-month-stale legacy-auth app, not installed | project studio | decision + L if revived |
| 7 | **Android reconnect-fast** — add `NetworkType.CONNECTED` constraints + `Result.retry()`/backoff to MediaSyncWorker + NotificationSyncWorker (keep single-flight), and a connectivity-regained one-shot flush | android | S |
| 8 | **Android oversized-file completeness** — files >25 MiB cap are skipped forever; decide chunked/resumable upload or an operator-visible skip surface | android | M |

Existing regression rails the session can lean on: artilab `scripts/e2e-webapp.mjs` and missy `scripts/e2e-offline.mjs` both have explicit offline legs (offline reload, queue survival, cached-shell paint).
