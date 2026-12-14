# tada Electron vertical — Slice C report (tada port, migration CLI+verifier, notifications, TickTick lane, web IPC bridge)

Persisted on arrival 2026-12-14. Worktree `/home/kureshii/memogarden/.wt/tada-electron`, branch `feat/electron-vertical`. Primary checkout `~/ngjunsiang/tada`, live `~/.local/share/tada`, `scripts/sync-ticktick.mjs` (byte+mode identical), and `memogarden-api` untouched.

## Deliverables landed

1. **Additive `@tada/adapters` export**: exported `finishedPredicate`, `FireMark`, and retract-retry constants (`GRACE_MS`, `STATE_PRUNE_MS`, `RETRACT_RETRY_BASE_MS`, `RETRACT_RETRY_CAP_MS`, `RETRACT_RETRY_WINDOW_MS`) from `packages/adapters/src/notify.ts` and `src/index.ts` — zero behavioral change; 82/82 adapter tests pass.
2. **`packages/electron/` (`@tada/electron` 0.2.0)**:
   - `src/mapping.ts`: lossless `Item ⇄ Core Task` and `Series ⇄ Core Recurrence` mapping matching `tada-importer/translate_entities.py` (`app_local.raw` preserves byte-exact canonical JSON round-trip; `stripAppLocal` leaves pure Core schema fields with zero `app_local`/`drain`/`refs.tada`).
   - `src/tada-store.ts`: `TadaAppkitStore` implementing `@tada/core`'s `Store` over `@memogarden/appkit` `LocalStore` + `CoreClient`. Undrained writes go straight to the local §6 store; already-drained edits hit Core `POST /mg op:"edit"` FIRST and refresh the local cache only after 200 OK (failing closed with `DrainedRecordReadOnlyError` when offline/unenrolled); `withReadOnlyRollover` lets read-only ops skip drained records offline cleanly.
   - `src/migrate.ts` + `scripts/migrate-tada-store.mjs` + `scripts/verify-tada-migration.mjs`: implements `notes/tada-electron-migration-verification-recipe.md` verbatim (read-only source, realpath aliasing refusal, pre/post manifest hashes, 7-row mapping + vapid/subscriptions exclusion, full-corpus canonical SHA-256 round-trip, 9 spot-check categories, Core wire projection check, idempotent re-run).
   - `src/notifications.ts`: 20 s Electron `Notification` sweep sharing `dueReminders` + `finishedPredicate` from `@tada/adapters`, `FireMark` persistence in `app_local/notify/state.json` (7 d prune), click→navigate + Done action wiring, retract-retry doubling backoff in 24 h window.
   - `src/ticktick.ts`: in-app TickTick sync engine writing directly to `app_local/import/{ticktick-map.json,sync-log.jsonl}` via `LocalStore` and `execFile('ticktick-cli', ...)` — zero HTTP `/reload`, zero primary-checkout path coupling.
   - `src/controller.ts` + `src/main.ts` + `src/preload.cjs` + `bin/tada-electron.sh`: all 14 pinned IPC channels (`appkit:*` + `app:tada.*`), no top-level await in ESM `main.ts`, `electron_major` gate runs BEFORE `setPath('userData')` / `requestSingleInstanceLock()` / `LocalStore.open` / `safeStorage`, `safeStorage` accessed only post-`whenReady()`, `closeWindow` wired to `closeAndDestroyWindow`.
3. **`packages/web/` dual-runtime Electron IPC bridge**:
   - New `src/lib/electron-bridge.ts` + `src/components/PlatformPanel.tsx` (`data-testid="platform-status-trigger"`, `platform-panel`, connection URL, RFC-018 enroll start/claim, pending/drained counts, "Drain now", `instance_id_mismatch` confirm gesture, desktop notifications toggle).
   - Electron-gated routing in `sync-store.ts`, `sync-engine.ts`, `api.ts`, `live.ts`, `push.ts`, `tray.ts`, `session.ts`, `update.ts`, `main.tsx`, `App.tsx`, `styles.css`: zero HTTP `/cmd`/`/events`/`/health`/`/push/*`/`/notify/stale` and zero `/sw.js` registration in Electron mode; web/PWA mode byte-compatible (all 340 baseline web tests untouched).
4. **Hygiene + workspace wiring**:
   - `scripts/systemd/tada.service` synced byte-identical to canonical `~/sysinfo/systemd/user/tada.service` (survey §11 gotcha 10).
   - Root `package.json`, `package-lock.json`, and `scripts/ensure-built.mjs` updated to build and test all 6 workspace packages (`@tada/core`, `@tada/adapters`, `@memogarden/appkit`, `@memogarden/electron-shell-template`, `@tada/electron`, `@tada/web`).

## Parent review seam reconciliation (accepted before commit)
- Caught 9 IPC shape mismatches between C1 (`controller.ts`/`main.ts`) and C2 (`electron-bridge.ts`/`PlatformPanel.tsx`) and reconciled `packages/electron/` to match the pinned contract verbatim (`AppkitStatus` fields + persisted `agentId`, uniform `{ ok: false, error: { code, message, ... } }` envelopes with mismatch identity trio, `{ enabled }` object payload on `notifications.setEnabled`, `{ nowIso }` on `sweepNow`, full `AppkitStatus` on `'drain-status'`, `closeWindow` wiring, early `electron_major` + isolated `userData` + post-`whenReady` `safeStorage`, `preload.cjs` copy in `@tada/electron` build).

## Verification
- **Full 6-package build**: `npm run build` clean.
- **Full 6-package test suite** (`xvfb-run -a npm test`): **698/698 PASS, 0 failures** (`@tada/core` 88, `@tada/adapters` 82, `@memogarden/appkit` 61, `@memogarden/electron-shell-template` 46, `@tada/electron` 55, `@tada/web` 366).
- **Full scratch migration against read-only copy of live store** (`~/.cache/tada-electron-scratch-migrate-test/`, cleaned up afterward; live `~/.local/share/tada` never written):
  - Migrated **12,946** files: 10,584 items + 17 series + 2,341 snapshots + `applied-ops.json`, `notify/state.json`, `import/ticktick-map.json`, `import/sync-log.jsonl`.
  - Pre == post source manifest hash `e1d237ae17ddab…c6f5`.
  - Verifier `scripts/verify-tada-migration.mjs`: **RESULT OK, exit 0** — **0 SHA-256 round-trip mismatches** across all 10,584 items + 17 series, all 9 targeted spot-check categories (a)–(i) matched, `notify/vapid.json` + `notify/subscriptions.json` excluded and verified untouched in source.
  - Idempotent re-run: `migrated: 0, skipped: 12,946`, identical target manifest hash `55b48130…`.
