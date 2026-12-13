# Readly webapp-mode pilot — manual browser E2E evidence (2026-12-13)

Ran in the ZCode in-app browser (its own profile; isolated from the operator's
browsers) against the scratch platform instance (127.0.0.1:17400 platform
surface / :18600 legacy, data under `~/.cache/memogarden-readly-e2e`, 4
synthetic Subscription + 130 synthetic Entry facts). Branch under test:
`feat/webapp-mode` merged HEAD incl. Slice A (SW v4) + Slice B (platform
client), build `bd07928366ab`, bundle `index-xpWzQoEP.js`.

## Results — all green

1. **Hosting (platform, real responses)**: `/apps/readly` 308 → `/apps/readly/`;
   HTML + sw.js + precache-manifest `Cache-Control: no-cache`; sw.js carries
   `Service-Worker-Allowed: /apps/readly/`; icons/assets 200 under the prefix;
   traversal + missing 404; empty apps root → 404.
2. **First contact, no session** (wiped origin: registrations, caches, IDB,
   csrf cookie): app renders ("All unread", sidebar, search) with the
   `auth-expired` banner "Sign in to MemoGarden — reading offline." hosting the
   login panel — non-blocking, reader usable underneath.
3. **Login**: bad credentials → "Invalid username or password." (panel stays);
   good credentials → banner + panel gone, `mg_app_csrf` cookie set, no error
   chip (idle).
4. **First pull = full walk**: replica 130 entries / 4 feeds; per-feed counts
   50/40/25/15 computed locally; unread badge 130; list paginates at 100.
5. **Read on open = local commit**: opening alpha-001 → badge 130→129, Alpha
   feed 50→49, `pending: 0`, outbox EMPTY; IDB `read: true` on the row.
6. **Incremental pull + twin inheritance**: seeded `twin` (re-created alpha-001,
   new uuid) + `fresh` (gamma-901); focus-event pull → entries 130→132; the
   twin INHERITED `read: true` (did not resurface unread); gamma-901 absorbed
   unread; IDB meta has `feedProbe`/`entryProbe` (total 132 + newest uuid) and
   `entryHighWater` (newest realized_at) persisted; legacy `lastSyncAt` cleared.
7. **Offline durability** (gunicorn stopped by pid; ports free): reload serves
   the cached shell (200, zero transfer bytes, JS/CSS from SW) with the full
   replica; article bodies read from IDB; open → read (badge 129); reader's
   mark-unread → badge 130 with `pending: 0` (local commit, no queue);
   SECOND offline reload: flag still `read: false`, outbox 0 rows. ("Sync
   error" chip while the origin is down is correct — navigator.onLine stays
   true when only the origin is dead; same heuristic as the old app.)
8. **Session death → login**: appended `[security] jwt_secret_key` to the
   scratch config + restart (old cookie signed with the old secret) →
   focus-event pull 401 → `auth-expired` + login panel (pending 0, offline
   reading alive) → re-login via the panel → idle, replica intact (132/4).

## Covered elsewhere (not re-run in this pass)

- CSRF negative: `POST /mg` with cookie but no `X-MG-CSRF` → 403 `csrf_failed`
  (curl, same instance); refresh-and-retry-once covered by unit tests (25 in
  api.test.ts).
- Legacy root-worker eviction, scope, precache content: rehearsal pass with the
  Slice-A build (see the survey + slice-A notes) — legacy `scope: /`
  registration installed via the scratch-only `/legacy-sw.js`, then evicted on
  first load of the new build; single remaining registration scope
  `/apps/readly/`; 9 precache URLs; offline shell with the origin down.

## Environment isolation notes

- Scratch bound only 17400/18600 for the whole session; both DBs created under
  the scratch root (checked in code + by listing the data dir); prod :7400/
  :8600 answered 200 at every check; readly prod (:7428) untouched.
- The bash-guard correctly stopped one compound kill+verify command; kills were
  re-run in their own invocation by explicit pid from the pidfile.
- One scratch reset mid-session (stray extra entry from a mis-designed guard
  test — the seed script overrides inherited env by design; production was
  never at risk; the refusal branch is against future loader changes only).
