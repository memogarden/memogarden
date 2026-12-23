# Adequacy review — finance & task apps: billy, tada (webapp + desktop), readly

Subagent report of 2026-12-24 (one of four; sibling reports listed in this
directory's README.md). Stance assessed against:
`notes/offline-first-stance.md` (RATIFIED 2026-12-23). Baselines verified, not
re-derived: `notes/travel-offline-audit/webapps.md` (12-17),
`notes/sync-reliability/progressive-hydration-pattern.md` +
`billy-progressive-hydration-spec.md`, `notes/webapp-write-lane-design.md`.

Repo heads read (clean unless noted): billy `master` `ac65944` (v0.2.0,
delta-lane deploy), tada `main` `8b19de2` (entity-change SSE merged), readly
`main` `18511a0` (webapp-mode pilot), memogarden-api `main` `7ecc6bb`. Disk
anchors: `~/.local/share/memogarden/apps/{billy,tada,readly}/`,
`~/.local/opt/tada-electron/`, `~/.local/share/memogarden/tada/` (§6 store).

Path anchors below are repo-relative: billy → `/home/kureshii/ngjunsiang/billy`,
tada → `/home/kureshii/ngjunsiang/tada`, readly →
`/home/kureshii/memogarden/memogarden-readly`, api →
`/home/kureshii/memogarden/memogarden-api`. Disk-state anchors are absolute.

## Verdicts at a glance

| surface | verdict | one-line |
|---|---|---|
| billy webapp | 🟢 | full offline writer: replica reads, outbox → `/mg/drain`, terminal dead letters, auth-expired pause; delta lane landed v0.2.0 |
| tada webapp | 🟢 | full offline writer: journal → `/mg/drain`, notes durable as Note facts, offline banners non-blocking; SSE push = trigger only |
| tada desktop | 🔴 | dead MemoGarden client: never enrolled, empty §6 store, desktop flip never executed, deployed build stale |
| readly | 🟡 | offline reading fully green; the ONLY write path (read state) is per-device forever — no sync lane exists offline or online |

No P0 anywhere in this set: no app dead-ends with "you must be connected".
The two writers keep functioning and queue offline changes for later sync; the
desktop is not a connected-requirement dead-end (it runs standalone) but is an
empty, never-linked surface.

---

## 1. billy webapp — 🟢

### Service worker / cache

- Precache-driven shell (webapp build swaps in the path-scoped worker:
  `packages/web/vite.config.ts:124-179`; manifest plugin `:64-124`).
  `packages/web/public/webapp/sw.js:56` BASE `/apps/billy/`, `:65-66`
  PASS_EXACT (precache manifest) + PASS_PREFIX (`/api/v1/billy/`, `/cdn-cgi/`)
  — data routes never cached. Install precaches the manifest through
  `Promise.allSettled` (`:81-109`); activate clears only `billy-` caches
  (`:113-126`).
- Cache guard `res.ok && type 'basic' && !redirected` (`:153-163`); every
  write funnels through `cachePut`. Navigations race cached shell vs network,
  300 ms (`:169-187`); offline cold open = cached shell; no cached shell at
  all ⇒ 503 "billy is offline and has no cached shell" (`:205-208`) — the
  first-visit-needs-network constraint, inherent to SW shells (see X-1).
- SW update offline: `checkServedBuild` polls the app base no-store and
  compares hashed asset refs; offline the fetch throws and is silently
  skipped (`packages/web/src/lib/update.ts:46-59`); `controllerchange` covers
  strategy bumps (`:82-98`). No offline update hazard — the banner is
  user-reload-only and drafts live in open panels (header `:1-9`).

### Offline reads

- IDB `billy-offline` **v2** (`packages/web/src/lib/offline-db.ts:20`; v2
  adds the `uuidmap` global-uuid↔billy-uid bridge `:19-27`, `:124-125`):
  transactions/accounts/categories/recurrences/meta + FIFO outbox.
- Every view routes to localApi projections over the replica —
  `packages/web/src/lib/api.ts:110-123` (txList/txGet/txSearch/accounts/
  categories/settings/recurrences) — no view needs the network once hydrated.
- Hydration state on HEAD is the landed v0.2.0 stack: progressive hydration
  (chunked walk, probe+stamp `META_LAST_WALK_PROBE` `offline-db.ts:33-35`,
  hydration-in-progress marker `:30-31`) plus the **delta lane** (per-type
  `delta-cursor` `:37-40`, build-fingerprint re-projection stamp `:42-46`).
  Delta-as-probe: one count-1 query per type decides each tick
  (`packages/web/src/lib/offline-store.ts:1989-2010`, calls `:2082-2089`);
  first boot per device seeds the uuid bridge via the heritage full walk
  (`offline-db.ts:26-27`). Killed walks leave the old cursor/stamp — written
  only after a completed apply (`:37-40` doc).

### Offline writes

- Optimistic local apply + persistent FIFO outbox (`OutboxEntry`
  `offline-db.ts:48-55`); effects translated to Core drain records at flush
  time and replayed `POST /mg/drain` on the session lane — cookie + X-MG-CSRF,
  `app_id: 'billy'` (`packages/web/src/lib/write-lane-webapp.ts:664-707`;
  DRAIN_PATH `:667`).
- Reconnect: window online/offline/focus/visibilitychange ⇒ `syncNow` =
  flush then delta pull (`packages/web/src/App.tsx:221-233`); flush retries
  safe under re-entrancy (`offline-store.ts:1328-1344`).
- Terminal rejects are dead letters with plain-copy chips and auto-retire, no
  retry (`write-lane-webapp.ts:1780-1863` taxonomy + copy;
  `offline-store.ts:118-129` failedOps/deadLetter state, persisted
  `:1443-1448`). Deferred (`relation target not yet drained`) stays queued —
  never rejected (`write-lane-webapp.ts:1808-1810` doc).

### Auth under offline

- `authSessionDead`: platform 401 ⇒ session dead (login panel); network
  TypeError ⇒ outage, keep offline mode — never a redirect
  (`packages/web/src/lib/session-webapp.ts:60-81`).
- Auth death mid-trip: flush/pull errors classify via `watchForAuthDeath`
  into `auth-expired` with pending count preserved (`offline-store.ts:1395-1399`,
  `:1457-1460`); recovery probes throttle to 1/5s on focus/visibility/online
  (`:1272-1286`); a successful probe resumes with full sync, draining the
  parked outbox (`:1318-1325`). Cached reads and queued writes stay intact
  throughout.

---

## 2. tada webapp — 🟢

### Service worker / cache

- Same readly-v4 mechanics: `packages/web/public/webapp/sw.js:60` BASE
  `/apps/tada/`, `:69` PASS_PREFIX `[]` (platform paths out of scope by
  construction), navigation race + cache guard + `tada-companion-` cache
  namespacing (header `:33-60`). Offline cold open = cached shell; same
  first-visit-needs-network constraint as billy.
- STALE PROSE on HEAD: the header still says "NO push, NO share target... the
  companion is a read-only viewer (§5.3)" (`sw.js:20-26`) — contradicted by
  the deployed bundle, which contains the write lane AND the P6 SSE lane
  (grep `mg/drain` + `mg/events` both hit
  `~/.local/share/memogarden/apps/tada/dist-webapp/assets/index-4rX1f1yq.js`;
  installed bundle == repo build `packages/web/dist-webapp/`, both
  `index-4rX1f1yq.js`, built 12-17 16:52 / installed 16:58). → TAD-1.

### Offline reads

- Dual IDB: the domain replica `tada-offline` (items/series/snapshots/meta/
  outbox) and the write-lane journal `tada-session` v1 — replica (global
  uuids from birth) + `outbox` (keyPath `effect_id`, seq-ordered) + meta
  (`packages/web/src/lib/session-idb.ts:18-24`), with a store-less-DB
  rebuild guard for interrupted upgrades (`:48-70`).
- Pulls are probe-gated progressive walks (appkit `CoreReplicaClient`):
  probe each type, walk pages only when the probe moved; the delta lane is
  the data path. The P6 entity-change SSE (`8b19de2`) is push-as-TRIGGER
  only — the stream is re-armed after each completed pull and never carries
  data (`packages/web/src/lib/companion.ts:30-37`; "the SERVER said
  something changed, so the pull is the point" `:96-106`).

### Offline writes

- `queueMutation` ⇒ write-lane gate ⇒ `dispatchLocal` (optimistic, local
  truth for UX) ⇒ `translateMutation` ⇒ `enqueueEffects` (persist-before-send
  crash-safe journal) (`packages/web/src/lib/sync-engine.ts:143-178`,
  `:231-233`). Flush = idempotent `POST /mg/drain` replay, client uids as
  identity (`packages/web/src/lib/session-lane.ts:11` header).
- **Notes durability caveat RETIRED on HEAD**: notes ride the write lane as
  Note facts (`session-lane.ts:370-378` — `entry.notes` ⇒ `note.data.
  description` with `task_source_id`), read back via the Event/Note
  wireframe (`:414-470`, three idioms incl. cross-chunk arrival `:472-498`).
- Reconnect: boot hydrates journal → flush → pull
  (`packages/web/src/App.tsx:182-188`); focus/visibility + gated 60s interval
  (SaveData/slow/battery skips) + push triggers (`companion.ts:96-106`).
- Dead letters: rejected is terminal (transport death/5xx/429/401 never enter
  the journal as rejected — they stay pending and ride replay/auth lanes),
  inform once via chip, 15 s auto-retire, no retry
  (`session-lane.ts:1101-1131`, `:1183-1209`).

### Auth under offline

- Lane-aware probe: Electron ⇒ never dead; webapp ⇒ `bffSessionDead`
  (401 ⇒ dead; TypeError ⇒ outage; opaque redirect ⇒ edge wall, not ours to
  judge) (`packages/web/src/lib/session.ts:104-114`, `:166-185`); explicit
  401s skip the probe (`:198-201`). Dead session NEVER redirects — banner +
  in-app LoginPanel only (`:185-196`, `App.tsx:365-367`); outbox pauses and
  resumes on sign-in.
- Offline banner non-blocking: "offline — showing the last synced data",
  dismissible, re-arms (`App.tsx:438-448`).
- Nuance → TAD-4: `writeLaneActive()` defaults false until the first
  `/-/health` probe settles, and a failed probe KEEPS the previous value
  (`packages/web/src/lib/write-lane.ts:14-24`); an unsettled/offline-fresh
  webapp throws `ReadOnlyViewerError` on mutations
  (`sync-engine.ts:161`). Narrow (first visit needs network anyway for the
  SW), but it is the one tada path where a cold context is write-refusing.

---

## 3. tada desktop (Electron) — 🔴

### Why it was dead during the trip

The travel-audit baseline ("never enrolled") is confirmed on disk, and the
mechanism is now fully mapped:

1. **Never enrolled**: `~/.local/share/memogarden/tada/store.json` has
   `instance_id: null` (created 12-15); `journal.ndjson` is 0 bytes;
   `app_local/` contains ONLY `electron-userdata/` — no `enrollment.json`
   (the RFC-018 record the controller persists,
   `packages/electron/src/controller.ts:186-192`), no credential vault, no
   `flip.json`. `getCoreClient()` returns null when the enrolled flag is
   unset (`packages/electron/src/main.ts:160-177`, refreshed post-boot
   `:425-431`) — so the desktop has never had a Core read/drain lane.
2. **Empty store**: the §6 store holds schema/seed only — the desktop has
   never been used for capture, so even its standalone §7.2 offline-writer
   mode had nothing to show.
3. **Wrong surface class for the trip**: it is a desktop app on the home box
   (`~/.local/share/applications/memogarden-tada.desktop` →
   `~/.local/opt/tada-electron/bin/tada-electron.sh`, system-electron
   resolution with a loud exit-2 refusal on major mismatch); the travel
   device was a phone. Phone-first capture is the webapp's job (write-lane
   memo §1).
4. **Stale deployed build**: `~/.local/opt/tada-electron` is a copy, not a
   checkout (no `.git`). Its `src/` files (redrain/cache-refresh/flip-state)
   are byte-identical to repo HEAD, but its BUILT artifacts predate the 12-17
   work: `packages/electron/dist/main.js` mtime 12-15 07:36, md5 `27d5752f`
   ≠ repo `c006afba` (12-17 16:51); its renderer
   `packages/web/dist/index-C76uM0nz.js` ≠ repo `index-BzsnuwaX.js`. → DESK-2.
5. **The flip is half-armed**: `[apps.tada] write_lane = true` is live in
   `~/.config/memogarden/config.toml:37-38` (webapp Core-era lane ON), but
   the desktop half of the one-way flip — `app_local/flip.json`, written by
   `scripts/flip-tada.mjs --flip` — was never executed, and the runbook's
   precondition 1 (reminder lane live on the phone) is still open. The
   runbook's rollback section treats flip.json + config line as ONE
   one-way moment (`notes/tada-flip-runbook.md` §Rollback); today's state is
   config-line-present/flip.json-absent, which the runbook vocabulary does
   not cover. → DESK-1.

### The Electron shell story (verified shape, for the planning session)

- Shell: `bootElectronShell` + `applyMemoryLevers` (client-platform spec
  Electron shell + Appendix A: `--max-old-space-size=192`, BFCache/Translate/
  Autofill/MediaRouter disabled, HW accel off by default —
  `packages/electron-shell-template/src/memory-levers.ts:5-14`).
- Renderer: the LEGACY web bundle (`packages/web/dist`, required at boot —
  boot throws if missing, `packages/electron/src/main.ts:395-405`), talking
  to the main process over IPC (no HTTP, no SW) — offline-safe by
  construction at the transport layer.
- Post-flip design (webapp-write-lane memo §8 ruling 3, flip runbook §4):
  §6 JSON store demoted to cache + outbox — optimistic local applies, queued
  **redrain amends** (`packages/electron/src/redrain.ts`,
  `main.ts:180-193`), periodic drain (60 s default, `main.ts:104-105`,
  `:299-322`), cache-refresh re-pull at launch
  (`packages/electron/src/cache-refresh.ts`, wired `main.ts:345-361`).
- Known accepted gap: post-flip cache-refresh adopts ONLY records in the
  desktop's remap — phone-authored items are invisible to the desktop cache
  v1, so reminder sweeps miss them (runbook §4.6, "Do not expect desktop
  parity for phone-authored records yet"). → DESK-3.
- Enrollment UX exists and is complete (PlatformPanel: intake → approval
  poll → claim, key straight into safeStorage —
  `packages/web/src/components/PlatformPanel.tsx:22, 75, 189-200`;
  appkit `packages/appkit/src/auth.ts:5-13`); it has simply never been run.

---

## 4. readly — 🟡

### Service worker / cache

- SW v4 path-scoped `/apps/readly/`, PASS_PREFIX `[]`
  (`packages/web/public/sw.js:61-71`); same navigation race + cache guard
  family as billy/tada. Installed dist (12-13 22:48) is HEAD-era (built after
  the 12-13 22:09 merge); the repo's own `packages/web/dist` is a stale
  12-11 build (cosmetic — → READ-2).

### Offline reads — the strong half

- IDB `readly-offline` v1: feeds/entries/meta/outbox; **entries store the
  full row incl. body** (`packages/web/src/lib/offline-db.ts:5, 77-101`) —
  this is a content cache, not a shell-only cache. All reads come from the
  hydrated replica (`packages/web/src/lib/hooks.ts:1-9`, detail included
  `:86-88`); entries are immutable append-only facts, so pulls only grow the
  replica (probe-gated top-up, header `:1-28`). Offline boot hydrates IDB and
  reads fully (`offline.ts:118-149`). Previously pulled feeds read fine
  offline; NEW feed content needs the home api (ingest is a server function
  — acceptable, not a stance violation).

### Offline writes — the 🟡

- Read/unread marks enqueue to the IDB outbox BEFORE applying, commit
  locally, work fully offline, and crash leftovers replay at boot
  (`offline.ts:273-277`, `:417-423`). But "There is no remote drain any
  more — this replays crash leftovers" (`offline.ts:421`): read state is
  per-device FOREVER, and the manifest states it
  (`memogarden.app.yaml` comment: "read state stays per-device (IndexedDB)
  until it has a Core schema home"). No sync lane exists offline OR online —
  the stance's "make offline changes for later syncing" is satisfied locally
  but the sync half has no home. Core journey impact for a multi-device,
  phone-first operator: mark-on-phone never reaches the laptop. → READ-1.

### Auth under offline

- Dead session NEVER yanks the user off the app: sync pauses
  (`auth-expired`), offline reading + local read/unread commits keep working
  in IDB, throttled `/auth/session` re-probes (5 s) clear the pause,
  `resumeAfterLogin()` re-drains and re-pulls
  (`packages/web/src/lib/session.ts:1-10`; `offline.ts:20-28`,
  `:56-57` AUTH_REPROBE_MS).

---

## 5. BFF session & drain lane (shared substrate, verified)

- Session: cookie `mg_app_session`, **30 d rolling / 90 d absolute cap /
  15 d rollover threshold** (`api/middleware/web_session.py:47, 53-55`);
  renewal re-mints from claims preserving anchor+CSRF (`:96-118`), rides ANY
  authenticated platform request when < 15 d remain
  (`api/middleware/decorators.py:255-260`, after_request sets the cookie).
  Long-offline implication: a stretch longer than the remaining window
  forces re-login on return; all three webapps preserve outboxes/caches
  through it (verified per app above) — degraded, not a dead-end. → X-2.
- Drain session lane: cookie+CSRF BFF session, `app_id` bound to the
  `/apps/<slug>/` Referer origin, fail-closed on every degenerate shape
  (`api/handlers/drain.py:17-24`, `_authorize_session :760+`) — no new
  credential in JS, and the binding survives offline replay (the queue
  drains through the same lane on reconnect).
- App serving: `Service-Worker-Allowed: /apps/<slug>/` + no-cache on
  sw.js/html (`api/apps.py:372-378`); SPA fallback for cold navigation-shaped
  deep links on the platform surface only, dotted asset misses keep real 404s
  (`:347-374`). The write_lane advertisement lists flipped apps only
  (`api/middleware/platform.py:560-577`).

---

## 6. Work items

Priority semantics: P0 stance blocker (none here), P1 major gap, P2
meaningful with workaround, P3 polish. Effort: S ≤ half-day, M ≤ a few days,
L larger.

| id | item | why | pri | eff | anchors |
|---|---|---|---|---|---|
| DESK-1 | Enroll the tada desktop (RFC-018 via PlatformPanel) and execute — or explicitly reconcile — the desktop flip: run `scripts/flip-tada.mjs --verify` then `--flip`, closing the half-armed state (config line live, flip.json absent). Gated on the runbook preconditions (reminder lane, 5.1c deployed) | The desktop is a dead MemoGarden surface: no Core lane, empty §6 store, and the one-way flip state is one the runbook vocabulary doesn't cover | **P1** | M | disk: `~/.local/share/memogarden/tada/` (store.json `instance_id: null`; app_local has no enrollment.json/flip.json); `~/.config/memogarden/config.toml:37-38`; `notes/tada-flip-runbook.md` §0/§Rollback; tada `packages/electron/src/main.ts:160-177,425-431`; `packages/electron/src/controller.ts:186-192` |
| READ-1 | Give read state a Core schema home + a sync lane (read/unread flags as facts or entity field, pulled + drained like every other app lane; the IDB outbox already exists as the queue shape) | The app's ONLY write path is per-device forever — no sync offline or online; core multi-device journey (mark on phone, laptop agrees) breaks | **P1** | M | readly `packages/web/src/lib/offline.ts:417-423` ("no remote drain any more"), `:273-277`; `offline-db.ts:5,97-101`; `memogarden/readly` manifest comment (store: false, per-device until Core schema home); AGENTS.md readly entry |
| DESK-2 | Redeploy `~/.local/opt/tada-electron` from merged main (rebuild electron dist + web dist; the deployed copy's src matches HEAD but its built artifacts are 12-15) | Deployed desktop predates the 12-17 5.1c/P6 work; enrolling (DESK-1) on a stale build would validate the wrong code | P2 | S | disk md5/mtime evidence §3.4; repo `packages/electron/dist/main.js` 12-17 `c006afba` vs deployed `27d5752f`; renderer `index-C76uM0nz` vs `index-BzsnuwaX` |
| DESK-3 | Cache-refresh v2: let the post-flip desktop adopt records NOT in its remap (phone/webapp-authored), so reminder sweeps cover them | Phone-authored items are invisible to the desktop cache v1 — reminders miss them; accepted-by-ruling gap that lands hard once the desktop is actually used | P2 | M | `notes/tada-flip-runbook.md` §4.6; tada `packages/electron/src/cache-refresh.ts` (+ wiring `main.ts:345-361`); webapp-write-lane memo §8 ruling 3 |
| TAD-3 | Dead-letter ledger surface (tada + billy parity): terminal rejects auto-retire with a transient chip only; keep a reviewable list of what was dropped (and its plain reason) before retirement | Silent-ish loss of queued changes; the chip is gone in 15 s and nothing durable remains | P2 | M | tada `packages/web/src/lib/session-lane.ts:1101-1131,1183-1209`; billy `packages/web/src/lib/write-lane-webapp.ts:1780-1863`; billy `offline-store.ts:126-129,1443-1448` |
| TAD-4 | Warm the write-lane flag from durable state: persist "lane seen active" so a cold/offline boot never lands in ReadOnlyViewer mode on a device that has used the lane before | `writeLaneActive()` defaults false and a failed probe keeps the old value; an offline cold boot on a fresh profile throws ReadOnlyViewerError on every mutation | P3 | S | tada `packages/web/src/lib/write-lane.ts:14-24`; `sync-engine.ts:161` |
| BIL-1 | Register SW background sync (wake-only, no credentials/IDB in the worker — the tada mining §4 shape) so queued billy writes drain on connectivity restore even with no focused tab | Offline writes currently wait for an open tab's focus/online trigger; a closed tab defers the drain indefinitely | P3 | S | billy `packages/web/src/App.tsx:221-233` (triggers are the only drain kick); pattern note §6 "SW background sync"; billy spec OUT-OF-SCOPE list (R11 parked it) |
| BIL-2 | Dead-letter ledger surface — billy half of TAD-3 (failedOps already persist; add the review surface) | Same loss-visibility gap; billy's failedOps are persisted but have no review UI | P3 | S | billy `packages/web/src/lib/offline-store.ts:126-129,1443-1448`; `write-lane-webapp.ts:1857-1863` |
| TAD-1 | Fix the stale SW header prose ("the companion is a read-only viewer") — describe the live write lane + SSE trigger | Misleads the next maintainer at exactly the file that defines offline behavior; audit flagged it 12-17, still on HEAD | P3 | S | tada `packages/web/public/webapp/sw.js:20-26` vs installed bundle grep (`mg/drain`, `mg/events` both present) |
| TAD-2 | Retire legacy session.ts fossils (baked Access login URL with kid, legacy `/health` probe) from the shared module — fold per build like billy's webappModuleSwap | Dead-platform credentials-shaped remnants shipping in the legacy/desktop builds; confusing surface for auth-offline reasoning | P3 | S | tada `packages/web/src/lib/session.ts:38,166-185,205-207`; compare billy `vite.config.ts:198-215` swap pattern |
| DESK-4 | Decide the desktop lane's ROLE in the planning session (phone-first reality): keep as home-base reminders/backup surface (post DESK-1/3), or retire the surface and keep reminders platform-side | The desktop cannot serve a phone-first operator offline regardless of code quality; spending on it before deciding the role is waste | P3 | S | webapp-write-lane memo §4/§9 (desktop rulings); stance memo scope (apps offline-first, phone-first capture facts §1) |
| READ-2 | Rebuild readly's repo `packages/web/dist` (or drop it from expectations) — installed platform dist is the HEAD-era build | Cosmetic repo/deploy divergence that will confuse the next packaged build | P3 | S | disk: installed `~/.local/share/memogarden/apps/readly/dist` 12-13 22:48 vs repo `packages/web/dist` 12-11 11:39 |
| X-1 | Operational rule for SW-shell first visits (all apps): an app must be opened once ONLINE per device before it exists offline (no cached shell ⇒ 503; SPA fallback covers online cold deep links only). Consider a platform "offline-ready" readiness affordance per app | Inherent SW constraint; the travel audit's risk 1 already operationalizes it ("load each app once tonight") | P3 | S | billy `public/webapp/sw.js:205-208`; api `api/apps.py:347-374` (fallback scope); travel audit trip risks #1 |
| X-2 | Session-lifetime vs long-offline posture: consider a longer rolling window (or explicit "offline since X — sign in to resume sync" copy) for travel-length absences; verify IdP-era session lifetime matches the BFF lane as identity modes migrate | 30 d rolling / 90 d absolute forces re-login after long offline stretches; apps degrade gracefully (outboxes preserved) so this is posture polish, not a dead-end | P3 | M | api `api/middleware/web_session.py:53-55,96-118`; `api/middleware/decorators.py:255-260`; per-app auth-offline sections above |

---

## Unverified claims

- **tada flip state semantics**: config.toml `write_lane = true` (12-17) with
  `flip.json` absent — I read this as "webapp lane armed, desktop flip never
  executed", but whether the operator intended the config line as the
  webapp-only go-live (12-17 sessions) rather than the runbook's ONE-moment
  flip is a conversation I was not part of. Reconcile in DESK-1.
- **Reminder-lane precondition status** (flip runbook precondition 1):
  unified-notifications slices A+B landed per `notes/`, but whether a
  phone-reminder replacement is LIVE and verified is not verified here.
- **billy v0.2.0 installed == repo HEAD**: installed manifest says 0.2.0 and
  the deploy flow pins manifest/repo version equality, but I did not
  hash-compare installed `dist-webapp` assets against a fresh repo build
  (the 12-17 audit hash-verified 0.1.1; v0.2.0 deployed later that day).
- **Installed tada sw.js carries the stale header**: verified in repo
  `public/webapp/sw.js`; the installed worker is built from the same file
  (build-stamp flow) but not byte-compared this session.
- **TAD-4 behavior** (offline cold boot ⇒ ReadOnlyViewerError) is
  code-verified only (`sync-engine.ts:161` + `write-lane.ts:14-24`); not
  live-tested.
- **Desktop launch health**: `electron-userdata` last touched 12-17 17:28
  suggests the app launched that day (likely E2E verification of 5.1c), but
  whether it currently launches cleanly on this box was not tested
  (read-only constraint — no app launches).
- **readly entry-body completeness**: `StoredEntry` includes body per
  `offline-db.ts:5,40`; whether EVERY pulled fact carries a body (vs
  summary-only rows for some feed types) was not traced through the pull
  mapping.
