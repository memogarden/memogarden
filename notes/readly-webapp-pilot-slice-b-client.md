# Readly webapp-mode pilot — Slice B report (client + auth + offline core)

Subagent report, persisted on arrival 2026-12-13. Branch `feat/webapp-mode`
(worktree `~/.wt/readly-webapp`), commits `679fa05` (src) + `1a5dfeb` (tests)
— split src-then-tests because SyncStatus imports LoginPanel and the old
SyncStatus imported the deleted ACCESS_LOGIN_URL (a lib/login split would not
compile). 126/126 web tests, 30/30 server tests, typecheck clean at final
HEAD (verified at the merged state including the concurrent packaging/harness
commits). Survey: `readly-webapp-pilot-survey.md`; Slice A:
`readly-webapp-pilot-slice-a-sw.md`.

## Per-file changes

- `src/lib/session.ts` — BFF session leaf: `CSRF_COOKIE`, `AUTH_SESSION_PATH`,
  csrf cookie parse/cache (`readCsrfCookie`/`cachedCsrfToken`/`setCachedCsrfToken`),
  `/auth/session` probe (401 ⇒ dead; TypeError ⇒ outage; anything else not a
  verdict), shared in-flight probe, `raiseSessionDead()`, `watchForAuthDeath`
  semantics kept; every Access surface gone.
- `src/lib/api.ts` — platform client: `POST /mg` transport (same-origin,
  no-store, 60s abort, `X-MG-CSRF`), three-shape error parser
  (`parseApiError`), `isSessionDeadError`/`isCsrfError`, csrf
  refresh-and-retry-once, `queryFacts`/`factProbe`/`searchFactUuids`/
  `introspect`/`login` (login's 401 does not raise). All `/api/*` removed.
- `src/lib/offline.ts` — probe-guarded `/mg` top-up walk with persisted
  `entryHighWater` stop rule; marks commit locally (outbox = crash journal,
  replayed with forced persistence); cross-tab `BroadcastChannel('readly-read-state')`;
  `resumeAfterLogin()`; quarantine machinery deleted. `OfflineSnapshot` is now
  `{hydrated, status, pending}`.
- `src/lib/offline-db.ts` — `deleteFeeds(ids)` added (schema v1 untouched) so
  wholesale feed replacement persists vanishings.
- `src/components/LoginPanel.tsx` — NEW login form → `api.login` →
  `resumeAfterLogin`; 401 ⇒ "Invalid username or password."; else
  "Couldn't reach MemoGarden, try again."
- `src/components/SyncStatus.tsx` — auth banner hosts the login panel;
  quarantine banner + Access link removed; chip kept.
- `src/styles.css` — login styles only. KNOWN LEFTOVER: dead rule
  `.sync-banner[data-kind='quarantine']` (orphaned by the removed banner) —
  one-line deletion for the branch owner.
- `src/main.tsx`, `src/App.tsx` — comment updates only.
- Tests: `api.test.ts` (25), `session.test.ts` (21 + source regression guard),
  `offline-sync.test.tsx` (29, incl. high-water stop / interrupted walk /
  exhaustion / inheritance / local commits / replay / cross-tab / auth
  pause+resume), hooks/app-history/session-nav (assertions on replica/IDB/
  journal spies), `login-panel.test.tsx` (5), `offline-db.test.ts`
  (+deleteFeeds), `offline-helpers.ts` (fact-row/probe/page builders),
  `webapp-mode.guard.test.ts` (banned-string scan of src). reader /
  error-boundary unchanged.

## Decisions / findings from the subagent

1. `resumeAfterLogin` "leave 'auth-expired'" read as EXIT the pause
   (setStatus('idle') → drain → pull); the literal reading would deadlock
   (doPull returns early while auth-expired). Mirrors recoverThenSync.
2. testids: `login-panel` on the form root, `login-error` on the error line.
3. `deleteFeeds` justified: without persisting vanishings a cold boot
   resurrects dropped subscriptions (latent gap in the old code too).
4. Crash replay forces persistence (`applyLocalMark(..., {force: true})`):
   a failed apply can flip memory before the IDB write fails; without force
   the replay would skip already-matching rows and strand the flag out of IDB.
5. Commit split src→tests for compilability (see header).
6. Dead quarantine CSS rule left in styles.css (outside the subagent's grant).
7. Server test flake (pre-existing, time-sensitive): `state.test.ts ›
   changesSince…` failed once, passed on 3 consecutive full runs; diff touches
   only packages/web.
