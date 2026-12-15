# Slice B spec — unified notification layer, gate path (android trellis + tada coupling)

Self-contained implementation spec. Authority chain:
`notes/unified-notifications-design-memo.md` (rulings §11) →
`notes/notification-trigger-syntax-v0_1.md` **v0.2** (grammar of record) →
Slice A outputs (`notes/unified-notifications-slice-a-report.md` + v0.2
addendum — the landed patterns) → this spec (environment, scope, fences).
Implementers work autonomously; unratified choices are made per house
style, marked `provisional(2026-12-15)`, and listed as decisions-of-record
in the slice report — never block on questions.

## Operator ruling pinned (2026-12-15, this session)

Phone delivery is **de-googled and memogarden-only**: no FCM, no
third-party push services or distributor apps; any server-side component
runs in memogarden's own services (memogarden-control/system). Outage risk
is accepted; resiliency is OFFLINE-FIRST (cache + reconcile-on-start;
missed pushes tolerated by design). Transport v1 = **poll-first**
(WorkManager periodic + on-start reconcile). A memogarden-hosted persistent
wake channel (control-side WebSocket/SSE + foreground service + battery
exemption) is the DOCUMENTED upgrade lane for the trellis round — design
must not preclude it, but it is NOT built here.

## Context: the layer is ARMED (12-15, this session)

Prod memogarden.service restarted (ships N1+N2+v0.2); verb family live;
control Agent + unrestricted lane key minted (env
`~/.config/memogarden-control.env` mode 600); units installed + timer
enabled (minutely passes clean in journal); live smoke PASSED end-to-end
(trigger → fired pass → Notification minted → retire/cancel cleanup);
sysinfo units mirrored `791d77c`. The evaluator is REAL and running —
everything below wires clients INTO it.

## Half 1 — android trellis (memogarden-android, SAME app/repo)

The memogarden-android app (Kotlin/Compose, RFC-018 pairing, single node
key, media lanes Pictures/Screenshots/Downloads — all UNTOUCHED) grows the
trellis role. Never a second app.

1. **Node-key read grant**: the enrolled `mg-android` key gains `mg_api`
   (PATCH `/api-keys/<id>` — JWT lane; mint operator JWTs exactly per the
   arm recipe: api venv `.venv/bin/python`, HS256, secret from
   `~/.config/memogarden/config.toml` `[security].jwt_secret_key`, sub
   `b5e8aed3-1c2b-44f2-86b2-4819daa35d60`). Provider lanes
   (`provider_push`, `artifact_write`) unchanged.
2. **Notification watch** (`NotificationSyncWorker`, sibling of
   `MediaSyncWorker` — same CoroutineWorker/cadence patterns): each run
   pulls the ACTIVE notification list (`POST /mg` `op=query`
   `_type=Notification` with `X-API-Key`) and RECONCILES the device shelf
   against it — post missing, update changed (etag compare), retract gone.
   v1 = list-reconcile per poll (thinnest, offline-first; a SystemEvent
   cursor watch + memogarden-hosted wake channel = documented upgrade
   lane). Cadence: 15-min periodic + on-app-start + manual "Sync now"
   (existing toggle pattern). Cursor/ledger state app-local.
3. **Projection**: Android notifications on a dedicated MG-branded
   NotificationChannel ("memogarden"); tag = notification uuid (updates +
   retracts address by tag); content = entity `title`/`body` (MG-branded —
   never app-branded; app lineage is not rendered v1); `setDeleteIntent` →
   local dismiss record; tap → `ACTION_VIEW` on the composed platform URL
   `<instance origin>/apps/<app>/<open_path>` (origin = the stored pairing
   instance URL; app slug parsed from open_path's first path segment).
4. **Emission journal**: every post/update/retract appends a
   `NotificationEvent` FACT via the existing `provider_push` lane
   (shape per `schemas/types/facts/notification-event.schema.json`:
   notification ref, `emitter: "trellis-android"`, device =
   enrollment device fingerprint, action `emitted|updated|retracted`,
   realized_at). Dedupe on (notification, device, action, slot-of-change)
   — at-least-once safe. Dismissal records `retracted` with the local
   reason in metadata (entity withdrawal sync-back is DEFERRED — memo
   §13.3).
5. **Deliverable — APK REBUILT (operator ask)**: bump `versionName`
   (0.2.0; keep debug build lane), build the APK, cut a GitHub prerelease
   (`v0.2.0-debug`, app-debug.apk attached — `v0.1.0-debug` precedent)
   with release notes (trellis watch lane added; existing pairing/key
   survives `install -r`).
6. **Verification**: emulator smoke if RAM allows (SEQUENCE build and
   emulator, never overlap; `QT_QPA_PLATFORM=xcb`; 12-09/12-12 recipes in
   memory `memogarden-android-exploration`; AVD `medium_phone`): pair (or
   reuse enrollment), create an absolute at_time trigger via the verb
   family → watch pass → notification visible on the emulator shelf →
   retire → retraction on next poll. If RAM is tight: build-only +
   exact install/verify instructions for the operator's phone in the
   report. Physical-phone gate verification = OPERATOR (final §13.1
   closure is theirs).

## Half 2 — tada coupling (importer now, desktop/webapp for the flip)

The operator's pre-flip capture surface is the OLD PWA → `tada-importer`
mirrors to Core hourly — so the IMPORTER must arm triggers or real
reminders never fire. Three surfaces, one convention: creator `"tada"`,
`source_key` per syntax doc §7 (`<uid>:start` one-shot task shape;
`series-<template>:slot` recurrence-slot shape), `while notify=true`,
`on_miss drop`, notify action with `{target.*}` templates.

1. **tada-importer** (root repo `providers/tada-importer`): when mirroring
   an item/template with `notify`, upsert the matching Trigger via the
   verb family (creator binding for the importer's lane — survey its key/
   capability; the trigger verbs live on `mg_api` routes; if the
   importer's key needs a grant, PATCH it per the arm recipe). Cancel on
   completed/cancelled/vanished items; re-arm on start changes is
   AUTOMATIC (live-state re-evaluation) — the importer only maintains
   existence + notify liveness. Idempotent by natural key.
2. **Desktop Electron** (`~/ngjunsiang/tada`, worktree — NEVER build the
   primary; `serve.ts`/`sync-ticktick.mjs` byte-identical): the dispatch
   layer couples trigger create/update/cancel effects to item
   notify/start mutations via its enrolled key (verb calls alongside the
   drain/replay path; offline-queued like other writes).
3. **Webapp**: same coupling via the session lane (cookie+CSRF) — lands
   NOW but goes live at the flip (viewer-only until then, per §5.3). No
   deployment in this slice (companion apps-dir update = operator
   overlap-window step).

## Shared environment facts

- Scratch ports 17400/18600 only; prod :8600/:7400/:7427 untouched by
  tests. The layer is LIVE on prod — test data on prod must be cleaned
  (retire/cancel) or created on scratch.
- Worktrees: tada `feat/trellis-coupling` (awt-registered); importer =
  root repo (notes/commits straight to root main per slice pattern);
  memogarden-android works on its main (fresh-repo precedent, awt N/A);
  api/system changes only if a survey gap demands them (worktree +
  Slice A merge discipline; report first).
- Repo boundaries: `pwd` + `git status --short` before every commit;
  sibling repos have own history; android + tada + root are THREE repos.
- Client-app vocabulary fact: enrolled keys carry `mg_api`/`sse`/
  `app_drain`; the trigger verbs ride `mg_api` routes creator-scoped
  (Slice A decision 3) — terminal verbs (withdraw/retire) are NOT in any
  capability set (operator/control only).

## Fences (hard)

NO cutover steps, NO flips, NO `write_lane` changes, NO prod restarts
(the layer is already armed — do not touch units/env/key), NO trellis-web
or desktop re-target work (Slice C), NO on_event evaluation, NO FCM/UDP/
external push anything (ruling above), NO builds in tada/billy primaries,
NO new Android permissions beyond what the lanes need, NO deletion of
others' worktrees. Shell discipline (hooks absent): kill/pkill own
invocation + pid-based + separate verification (`ps -eo pid,cmd | grep
"[p]attern"`); recursive deletes = absolute literal paths, cd-out before
removing your own trees; no large copies into /tmp; no foreground sleep
≥25s.

## Deliverables (report format per Slice A precedent)

Per half: commits per repo (pushed), exact test counts (android unit
tests; tada suites — web/appkit/electron/adapters baselines from the 5.1c
report; importer tests), emulator/transcript results, APK release URL,
decisions-of-record (provisional), fence status, operator verification
steps (phone install + the real-phone gate test recipe). Slice report:
`notes/unified-notifications-slice-b-report.md` (root main, pushed).
