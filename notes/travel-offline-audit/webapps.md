# Webapp offline/travel audit — Jakarta 17–23 Dec 2026 (audit 2026-12-17)

Scope: platform-hosted apps at mg.ngjunsiang.me/apps/<slug>/ (api/apps.py:320-378;
apps_dir ~/.local/share/memogarden/apps, all five installed; user memogarden.service
restarted 16:56 today, AFTER the 12:12 SPA-fallback commit 7890a67, and the app
registry rescans on root mtime — api/apps.py:254-260 — so today's installs are live).
All SW navigations use a 300ms cached-shell-vs-network race; offline (fetch throws),
the cached shell wins for ANY navigation under the scope, deep links included
(billy sw.js:169-187; tada/readly/artilab/missy same readly-v4 pattern). No app
auto-redirects to login on network failure: TypeError ⇒ "outage, keep offline mode",
only a 401 from /auth/session ⇒ login panel (billy session-webapp.ts:63-81; readly
session.ts:5-10; artilab session.ts:7-11; missy session.ts:88-89).

| app | offline cold-open | offline-read scope | offline-write | reconnect-drain | gaps |
|---|---|---|---|---|---|
| billy | YES (SW + shell) | full — every view reads the IDB replica | YES — FIFO outbox → /mg/drain | online/focus/visible → syncNow; survives re-login | first visit needs network |
| tada | YES | full replica (items/series/snapshots) | YES — outbox journal → /mg/drain (write_lane advertised) | boot flush + focus/interval pulls | dead-letter rejects auto-retire |
| readly | YES | cached feeds/entries + per-device read state | local read/unread only (no remote drain) | pulls on focus/boot | read state never syncs |
| artilab | YES | cached artifacts/scopes | edits queue → /mg verbs | drain-until-empty + resumeAfterLogin | documents list live-only |
| missy | YES (shell only) | NONE — /mg is SW pass-through | n/a read-only | n/a | zero offline content |

Platform facts: sw.js served with `Service-Worker-Allowed: /apps/<slug>/` and
no-cache (api/apps.py:375-378). Extensionless deep-link 404s now SPA-fallback to
index.html on the PLATFORM surface when online (api/apps.py:348-373, amendment
2026-12-17) — this retires the artilab "cold deep link 404s until SW install"
gotcha for online cold opens; offline cold deep links were always covered by the
SW navigation race. Both billy+tada flips are LIVE: config.toml [apps.billy]
and [apps.tada] `write_lane = true` (~/.config/memogarden/config.toml:29-39),
advertised via /-/health (api/middleware/platform.py:566-567).

## billy (trip-critical writer)

- SW: installed dist-webapp/sw.js == repo build; BASE '/apps/billy/' (sw.js:56),
  scope facts 56-79; PASS_PREFIX ['/api/v1/billy/', '/cdn-cgi/'] — data routes
  never cached (sw.js:65-66); cache guard res.ok && basic && !redirected
  (sw.js:150-155); billy- cache namespacing, activate clears only its own
  (sw.js:113-126). Cold open offline: cached shell (sw.js:169-187); no cached
  shell at all ⇒ 503 'billy is offline and has no cached shell' (sw.js:205-208).
- IDB `billy-offline` v2 (offline-db.ts:11-18): stores transactions/accounts/
  categories/recurrences/meta + FIFO `outbox` (autoIncrement seq) + `uuidmap`
  (offline-db.ts:106-125).
- Reads: ALL queries route to localApi projections over the replica
  (api.ts:112-123) — no view needs the network once hydrated; hydration is
  progressive pages with per-type delta probes (offline-store.ts:2-11 header).
- Writes: optimistic local apply + persistent FIFO outbox (offline-store.ts:10-11);
  effects translated to Core drain records keyed by refs.billy=client uid
  (write-lane-webapp.ts:20-48), replayed POST /mg/drain with cookie+X-MG-CSRF,
  app_id bound to slug (write-lane-webapp.ts:34-39, DRAIN_PATH :667, fetch :698);
  mapped/duplicate ⇒ flushed, rejected ⇒ dead letters (write-lane-webapp.ts:39-46).
- Reconnect: window online/focus/visibilitychange ⇒ syncNow = flushOutbox then
  delta pull (App.tsx:224-233; offline-store.ts syncNow; probes on load +
  visibilitychange only, write-lane-webapp.ts:164-180).
- Auth offline: dead session NEVER redirects; auth-expired pause keeps IDB reads
  + queued writes; LoginPanel shows pending count (App.tsx:560); recovery probe
  + full sync after sign-in (session-webapp.ts:83-99; offline-store.ts:1272-1344).
  Cookie expiry mid-trip ⇒ outbox preserved, drains after re-login (needs home
  api reachable).
- notes/sync-reliability/: NOT FOUND in /home/kureshii/ngjunsiang/billy — no
  notes/ dir at all (only docs/adding-an-op.md; no git history for notes/).
  UNVERIFIED — the referenced pattern note doesn't exist at the pinned path.
- ~/.local/share/billy: desktop SQLite billy.db (18M+11M WAL, mtime 12-16) +
  flip.json — flip executed 2026-12-16 (pending=0, live_txs=19092, flip_id
  2b2a26da). Not used by the webapp (manifest store:false — IDB-only).

## tada (trip-critical writer)

- SW: installed dist-webapp/sw.js == repo build; BASE '/apps/tada/' (sw.js:60);
  PASS_PREFIX = [] (sw.js:69); same navigation race + cache guard. Header comment
  still says "companion is a read-only viewer" (sw.js:23-26) — STALE prose from
  5.1b; the deployed bundle contains the write lane (grep 'mg/drain' hits
  assets/index-4rX1f1yq.js). Build freshness: dist-webapp built 2026-12-17 16:52,
  HEAD 8b19de2 16:48, installed 16:58 — current.
- IDB `tada-offline` v1 (offline-db.ts:18-19): items/series/snapshots/meta/outbox —
  the domain replica: /mg pulls applySyncPull full-replace here (companion.ts:67-79,
  155-199) and optimistic applies persist here (sync-store.ts:520-526, 544-550).
  Plus `tada-session` v1 (session-idb.ts:24-36): replica + `outbox` (keyPath
  effect_id, seq-ordered) + meta — the C3 drain journal.
- Writes (webapp): queueMutation ⇒ writeLaneActive() gate (sync-engine.ts:160-163;
  flag ONLY when /-/health advertises apps.tada.write_lane, write-lane.ts:2-13,
  73-83 — advertised, config.toml:35-39; probe failure keeps last value, never
  demands login). Path: optimistic dispatchLocal → translateMutation →
  enqueueEffects (persist-before-send journal) + trigger effects (sync-engine.ts:
  224-246). Flush = POST /mg/drain idempotent replay, client uids as identity
  (session-lane.ts:11, 1180-1202). Rejected effects ⇒ dead letters, inform once,
  auto-retire, NO retry (session-lane.ts:1105-1131, 1205-1209).
- Reconnect: boot hydrates IDB → flushes leftover outbox → delta-sync
  (App.tsx:179-181); focus/visibility + gated 60s interval pulls
  (companion.ts:97-106, 208-216).
- Auth offline: "offline — showing the last synced data" banner, non-blocking
  (App.tsx:380-382, 439-448); session dead ⇒ "offline work is safe; sign in to
  sync" + LoginPanel, outbox paused and resumed on sign-in (App.tsx:365-378;
  session-lane.ts:1243-1263).
- Notes durability: the "webapp notes not durable v1" caveat is RETIRED — notes
  ride the write lane as Note facts / Event-Note pairs through the crash-safe
  journal (session-lane.ts:370-378, 419-421, 404).
- notes/sync-reliability/: NOT FOUND in the pinned main checkout (no notes/ dir;
  referenced spec notes/sync-reliability/tada-lane-completion-fix-spec.md at
  session-lane.ts:238 exists in neither billy nor tada main checkout). UNVERIFIED.

## readly (brief)

- Installed dist (12-13) NEWER than repo dist (12-11) — packaged platform build;
  SW v4 path-scoped /apps/readly/ (installed sw.js:1-7).
- IDB `readly-offline` (packages/web/src/lib/offline-db.ts:77, 97-101): feeds/
  entries/meta + outbox. Read state is per-device; "There is no remote drain any
  more" — outbox replays only crash leftovers locally (offline.ts:421).
- Boot: replay leftovers → pull when online; offline boots hydrate IDB
  (offline.ts:118, 147). Dead session pauses sync, offline reading continues
  (session.ts:5-10). Trip behavior: previously pulled entries readable offline;
  new feed content needs the home api.

## artilab (brief)

- Installed dist (12-14) newer than repo dist (12-08); SW v4 path-scoped
  /apps/artilab/.
- IDB `artilab-offline` (offline-db.ts:31, 78-82): artifacts/scopes/meta/outbox.
  Documents list stays LIVE-ONLY on /mg fact queries (documents.ts:10, 139-143)
  — offline gap: no documents tab offline; cached artifacts + markdown capture
  work.
- Outbox replays via the same /mg verbs, drains until empty with retrigger;
  resumeAfterLogin + focus/online re-probes (outbox.ts:16-17, 27). No
  auto-redirect on dead session (session.ts:7-11).

## missy (brief)

- Installed dist 16:30 today (newest); SW path-scoped; PASS_PREFIX ['/mg',
  '/auth'] (installed sw.js:74-75) — data routes NEVER cached. Persistence is
  localStorage theme + sessionStorage captured-count chips only (App.tsx:49,102;
  missy.ts:196-227); no IDB. Offline missy = app shell + nothing else.

## Trip risks (ranked)

1. Per-device, per-app first visit is mandatory: every verdict above assumes the
   SW is already installed on the travel device (no cached shell ⇒ 503, billy
   sw.js:205-208; missy/artilab/readly same). Load billy, tada, readly, artilab
   once tonight on the phone/laptop before leaving; missy is useless offline
   regardless.
2. mg.ngjunsiang.me is served from THIS box through the tunnel: if the home box
   sleeps/reboots or the tunnel drops, everything above degrades to cached mode
   (by design) but re-login and any fresh pull are impossible until home is
   reachable again — plan around long offline stretches rather than expecting
   hotel-wifi syncs to always work.
3. Session cookie expiry mid-trip: both writers preserve the outbox and drain
   after re-login (verified above), but drain needs the home api; also weak
   networks trigger dead-letter auto-retire ONLY on explicit server rejects,
   not timeouts — a half-synced trip converges later. Minor: artilab documents
   tab and all of missy are live-only.
