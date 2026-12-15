# Slice B report — unified notification layer, gate path

`provisional(2026-12-15)` — implementation-session report for
`notes/unified-notifications-slice-b-spec.md` (memo
`notes/unified-notifications-design-memo.md` + syntax v0.2 authoritative).
Two parallel halves: **Half 1 (android trellis)** below is complete and
verified; **Half 2 (tada coupling)** is filled by its own session — its
importer commit is already on root main (`d60c9f0`), its report section
lands when that session closes.

---

## Half 1 — android trellis (memogarden-android)

Executed autonomously per the spec's six numbered items; all unratified
choices marked `provisional(2026-12-15)` under Decisions-of-record.

### What landed

| Repo | Commits | Head |
|---|---|---|
| memogarden-android (`~/memogarden/memogarden-android`, main) | `0209492` trellis watch (worker + projection + journal + tests + docs, versionName 0.2.0) | `0209492` (pushed) |
| root (`~/memogarden`) | this report | — |

**Spec item 1 (key grant) landed server-side, no repo commit**: prod
`enrolled:mg-android` key `1c2d9569-b720-42a0-9a82-ba1ad7542ad8` PATCHed
`["provider_push","artifact_write"]` → `+ mg_api` (JWT lane per the arm
recipe: HS256, secret from `~/.config/memogarden/config.toml`
`[security].jwt_secret_key`, sub `b5e8aed3…`). Provider lanes unchanged;
no other key/unit/env touched (verified: prod `memogarden.service` pids
unchanged, control timer untouched).

**APK (spec item 5)**: versionName **0.2.0** (versionCode 2), debug lane
kept. Release: **https://github.com/memogarden/memogarden-android/releases/tag/v0.2.0-debug**
(prerelease, `app-debug.apk` 26.6 MB attached; `v0.1.0-debug` precedent
followed). Existing pairing/key survives `install -r` (pairing.bin +
Keystore untouched by reinstall; only the NEW `POST_NOTIFICATIONS`
runtime grant needs asking — in-app card, or
`pm grant net.memogarden.android android.permission.POST_NOTIFICATIONS`).

### Test counts (exact)

| Suite | Baseline | After |
|---|---|---|
| memogarden-android unit (`testDebugUnitTest`) | none (new source set) | **20 run, 20 passed, 0 failed** |
| `assembleDebug` | — | BUILD SUCCESSFUL (APK 26,588,265 B, aapt-verified `versionName='0.2.0'`) |

New tests (`app/src/test/…/trellis/`): ReconcileTest (7 — post-missing,
same-etag no-op, changed-etag update, null-etag ledger ambiguity, gone
retracts, mixed, empty-server), DeepLinkTest (4), EventKeysTest (5,
incl. the schema-enum pin), NotificationEventFactoryTest (4 — exact
five-field data shape, metadata provenance, dismiss_reason metadata-only,
UTC ISO). Real `org.json` on the test classpath (android.jar's copy is
stubbed). One test-caught fix: the reconcile ledger must use
`containsKey` — a null etag row is still PROJECTED (Kotlin map lookup
can't distinguish absent from null).

### E2E transcript (emulator + scratch :17400 — summary)

**Environment regression found + repaired**: `~/.local/android-tools`
(SDK root) AND `~/.android/avd` were GONE (wiped between 12-12 and
12-15, cause unrecorded). Rebuilt in place per the sysinfo record
(cmdline-tools 19.0 = `13114758`, same package set, licenses
re-accepted — same operator-approved set, AVD `medium_phone` recreated);
sysinfo STATE.md amended + committed `446abfd`.

**Full-chain smoke ran on a SCRATCH instance (:17400), not prod** — the
fresh AVD could not re-pair against prod: intake 409s because provider
name `mg-android` is already a registered provider row (and the 12-12
emulator's key plaintext died with the wiped AVD, so no holder of the
prod key exists to reuse). Scratch = spec-sanctioned test surface; the
instance runs the SAME api code, so the capability/query/push semantics
carry over. Bootstrap: admin register → control lane key (Agent
`control` is auto-seeded; minted `control-lane` bound to it; one
scratch-only sqlite users-row insert so the seed's owner sub passes the
key-mint FK) → app intake → approve (as-requested) → **PATCH app key
+= mg_api** (mirroring item 1 exactly).

Sequence (all on scratch, prod untouched):

1. **Trigger create** via the verb family (operator lane, explicit
   creator `mg-android`): absolute `at_time` at now+120s, action
   `notify.create` with `{slot}` body substitution + open_path
   `/apps/tada/items/sliceb-smoke` → `201 armed`.
2. **Evaluator pass** (`python -m control once`, scratch control-lane
   key, isolated `MEMOGARDEN_CONTROL_STATE_DIR` — the shared default
   state dir flocks against the LIVE prod evaluator): `fired slot
   2026-12-15T10:10:56Z`, Notification minted `creator=control`.
3. **Watch pass** (app relaunch = reconcile-on-start): shelf shows
   **MemoGarden · Slice B smoke — garden task / Water the garden (slot
   2026-12-15T10:10:56Z)** — `dumpsys notification` confirms
   `channel=memogarden`, **tag=`core_4ab5a010…`** (entity uuid),
   contentIntent (startActivity) + deleteIntent (broadcast) both bound.
   Summary line: `notifs: active=1 shelf=1 posted=1 … events=1`.
4. **Journal**: `/mg` fact query shows `emitted` NotificationEvent
   (`notification_uuid`, `emitter: "trellis-android"`,
   `device: "andro-3d3a5b01addc20ad"`, `realized_at`), metadata
   `{provider: mg-android, source: trellis-watch}` + the lane's
   fail-closed Triage scope.
5. **Retire** upstream (operator, `reason: resolved` → `withdrawn`) →
   watch pass 2 → shelf retracted (dumpsys count 0) → `retracted` event
   journaled.
6. **Direct mint** (operator, `POST /api/v1/notifications`) → posted
   (tag `core_fbd8a243…`).
7. **Dismiss** (swipe on the emulator shelf): deleteIntent → local
   ledger row dropped → `retracted` event with **metadata
   `dismiss_reason: "user_dismissed"`** flushed upstream promptly
   (flush-only one-shot pass). App-local ledger (`trellis_state.db`)
   final state: 4 keys, all `event_sent`, `event_pending` empty —
   at-least-once + dedupe working.
8. **Teardown**: scratch gunicorn + emulator killed by pid (verified via
   separate `ps`); scratch data dir + control-lane secret deleted;
   screenshots retained at `~/android-scratch/sliceb-shelf*.png`.

Not exercised live: tap deep-link navigation (contentIntent presence +
URL composition verified in dumpsys + unit tests; opening a browser on
the emulator adds nothing — the scratch origin has no /apps webapp).

**Prod cleanliness**: NO test artifacts on prod (intake 409 blocked any
accidental prod enrollment; the layer's prod state got exactly one
write — the spec-item-1 capability grant). Nothing to retire/cancel on
prod.

### Decisions-of-record (`provisional(2026-12-15)` — ratify-by-diff)

1. **`trellis/` package** for the watch (NotificationSyncWorker,
   NotificationProjector, DismissReceiver, TrellisState, Reconcile,
   NotificationEventFactory) — role-named; MediaSyncWorker stays in
   `lanes/` as the ingestion half. The spec's "sibling of
   MediaSyncWorker" read as pattern-sibling, not package-sibling.
2. **Trellis watch is always-on when paired** (no user-facing toggle) —
   the trellis role is core to the paired app; a kill switch would
   strand notifications silently. Revisit at operator lookover.
3. **Slot identity**: emitted/updated slots ride the server **etag**
   (`etag:<hash>`); retracted slots use the server `withdrawn_at` when
   the withdrawal is visible (watch-side retraction only sees absence —
   slot is `gone:local-<epoch>`), dismissals always `gone:local-*` +
   `dismiss_reason` metadata. Dedupe key = (notification, device,
   action, slot) per spec item 4.
4. **Offline outbox, not fire-and-forget**: pending facts persist in
   `event_pending` (payload byte-identical across retries, realized_at
   stamped at device-action time) and flush with every run; dismissals
   get a prompt flush-only one-shot pass (KEEP-unique name, separate
   from the sync one-shot). `event_sent` marks keys pushed (200);
   a short-ack batch re-sends the tail (at-least-once tolerated by
   design — the server has no NotificationEvent fact dedupe).
5. **Posts withheld ≠ ledgered**: without the POST_NOTIFICATIONS grant
   (33+), posts/updates are skipped and NOT recorded in the projection
   ledger (`held=N` in the summary) so a later grant back-fills the
   shelf; retractions always process (cancel is permission-free).
6. **mg_api grant rides a server-side PATCH, never the enrollment
   request** — the app's CAPABILITIES list is unchanged (single node
   key ruling untouched); documented in-repo (AGENTS.md) that fresh
   enrollments need the same one-time PATCH. Alternative (adding
   `mg_api` to the intake request's wants) rejected: the grant decision
   stays operator-side per the Slice A capability posture.
7. **Watch queries filter on `data.status == "active"`** (data-field
   equality filter, `/mg op=query` `type=Notification`): retracted
   entities are exactly the ledger rows that vanish from that list —
   no second query needed. Pagination 100/page, 5000-row tripwire.
8. **Deep-link composition is tolerant of both open_path shapes**
   (`/apps/<app>/…` stored renderings compose identity against the
   origin; a bare `/<app>/…` gets the `/apps/` prefix — first segment
   = app slug per the spec's formula). Null/blank open_path → not
   tappable.
9. **channel IMPORTANCE_DEFAULT, `setOnlyAlertOnce(true)`** — updates
   re-render silently; content = entity title/text verbatim (MG-branded
   — the app lineage is not rendered, spec item 3), small icon = app
   icon (unavoidable v1; MG branding rides the channel name + app
   label).
10. **Emulator smoke on scratch instead of prod** (E2E narrative above)
    — the prod-provider-name 409 makes prod re-pairing impossible for a
    fresh AVD; recorded as the standing rehearsal recipe for future
    android slices (scratch + `mg-sliceb.py` helper at
    `~/android-scratch/mg-sliceb.py`).
11. **HomeScreen "Sync now" fans out to BOTH workers** (media +
    notifications) — one manual action, two lanes.

### Fence status (exact)

- **Prod writes: exactly one** — the enrolled key's capabilities PATCH
  (spec item 1, explicitly directed). No prod restart, no unit/env
  touch (memogarden.service + control units active and untouched; the
  scratch evaluator ran with an ISOLATED state dir so the prod
  evaluator's flock was never contended after the first attempt errored).
- No cutover steps, no flips, no write_lane changes, no on_event work,
  no FCM/UDP/external push anything, no NotificationListenerService
  (the ingestion lane remains future work).
- **Android permissions added: exactly one** —
  `POST_NOTIFICATIONS` (the projection lane's need); no new INTERNET-
  class or storage permissions; no exported receivers (DismissReceiver
  `exported=false`).
- Builds only in the android repo (no tada/billy primaries touched);
  scratch instance booted from the api primary's venv (read-only use,
  Slice A precedent), torn down by pid + verified.
- Pushed: memogarden-android `0209492` on `main`; this report lands on
  root `main`. No others' worktrees touched.

### Operator verification — the real-phone gate recipe

`§13.1` closure is the operator's; the app-side lane is verified. Steps:

1. **Install**: download `app-debug.apk` from the v0.2.0-debug release
   on the phone, install over the existing app (`install -r` — pairing
   + key survive). If v0.1.0 was never installed: sideload, pair via USB
   (`adb reverse tcp:8600 tcp:8600`, pair in-app to
   `http://127.0.0.1:8600`), approve on `/console/enrollments`, then do
   step 2 for the NEW key.
2. **Grant mg_api** (once per key): operator JWT
   `PATCH /api-keys/<key-id>` body
   `{"capabilities": ["provider_push", "artifact_write", "mg_api"]}`.
   Prod key `1c2d9569…` already granted (2026-12-15).
3. **Allow notifications** in-app (Android 13+ card).
4. **Gate test** (the §13.1 shape): create a trigger →
   `POST /api/v1/triggers` (operator JWT, creator e.g. `tada` or
   `mg-android`), absolute condition ~2 min ahead, `notify.create`
   action with a recognizable title → within a minute the evaluator's
   minutely pass mints the Notification (check `journalctl --user -u
   memogarden-control` for `fired slot`) → within ≤15 min (or instantly
   via "Sync now" with the screen on) the phone's shelf shows the
   MemoGarden-branded notification → retire it
   (`POST /api/v1/notifications/<uuid>/retire`) → next poll retracts it
   → `/mg` fact query `type=NotificationEvent` shows emitted + retracted
   for the phone's device fingerprint. Cleanup: retire the notification,
   cancel the trigger (`POST /api/v1/triggers/<uuid>/cancel`).
5. **Known phone-side risks** (from the reliability record): OEM battery
   optimization may delay the 15-min poll (the "Sync now" escape);
   hyperOS autostart onboarding is a later slice.

---

## Half 2 — tada coupling (importer / desktop / webapp)

Executed autonomously per the spec's three numbered items; unratified
choices marked `provisional(2026-12-15)` under Decisions-of-record.

### What landed

| Repo | Commits | Head |
|---|---|---|
| root (`~/memogarden`, importer lives here) | `d60c9f0` the notify → Trigger lane · `45723a1` source_key fix (E2E-caught) | `45723a1` (pushed) |
| memogarden-api | `cf79528` a Recurrence-typed target is its own series rule (branch `feat/trigger-recurrence-target`, FF-merged) | `cf79528` (was `026a046` — exact match, FF-only, pushed) |
| memogarden-control | `967948e` Recurrence-template targets: own-rule slots + cross-type suppression (branch `feat/recurrence-template-slots`, FF-merged) | `967948e` (was `d197de5` — exact match, FF-only, pushed) |
| tada (`~/ngjunsiang/tada`, worktree `feat/trellis-coupling`, awt-registered) | `91a2041` the dispatch layer (appkit convention home + electron dispatcher + web session lane + core ref tolerance) · `1d9a812` source_key fix (E2E-caught) — FF-merged to main | `1d9a812` (was `0738c9e` — exact match, FF-only; branch + main pushed) |

**Prod lane minted (spec item 1, per the arm recipe)**: Agent `tada`
(`core_0102c5c9…`) + agent-bound key `tada-importer-trigger`
(`ba9f9df8…`, capabilities `["mg_api"]`, user `b5e8aed3…`); the key
lives in `~/.config/memogarden/agents.d/tada-importer.env` (mode 600,
`MEMOGARDEN_API_KEY` + `MEMOGARDEN_API_URL=http://127.0.0.1:8600`).
Read-only verification: the key authenticates on prod and the /mg
trigger query passes (creator binding live) — **0 triggers exist**:
the lane activates at the operator's restart (see Deploy steps).
No other prod key/unit/env touched.

### The coupling (one convention, three surfaces)

Importer (hourly, gate-critical), desktop Electron (interactive), and
webapp session lane (live at the flip) all produce the SAME trigger
intent, so the natural key `{creator: tada, source_key}` converges on
ONE row instead of the surfaces re-arming each other:

- source_key `<uid>:start` (items) / `series-<uid>:slot` (series);
- `at_time` target-field on `start_at` (items) / `recurrence_slot`
  anchored on the Recurrence entity (series — the target IS the rule),
  `while notify=true`, `on_miss drop`;
- `notify.create` action, `open_path` app-relative `tada/i/<ref>`
  (`@{slot}` occurrence form for series — trellises compose
  `<origin>/apps/<first-segment>/` + open_path; Half 1's decision 8
  tolerates both shapes; tada core now resolves the UTC-suffixed
  `{slot}` occurrence form);
- creator never in the payload — the lane credential binds it.

The importer maintains existence + notify liveness only: re-arm on
start changes is automatic (live-state evaluation); Control's
liveness auto-cancel of a muted trigger is re-armed by a
`refs.tada.rearm` generation bump (a converged re-create cannot
resurrect a cancelled row — Slice A decision 5). Cancels ride
completed / cancelled / vanished (ledger + /mg query fallback).

### Survey gaps found → api + control changes (worktree + FF discipline)

The landed grammar assumed Task-shaped series templates; tada's mirror
makes templates **Recurrence** entities (the schema's "rule + anchor",
tada its first conformer), and its materialized children are Tasks
(`recurrence_of` = the template's native uid per recurrence.schema.json):

1. **api `cf79528`**: recurrence_slot create/update validation skipped
   the rrule_ref resolution when the target's type IS Recurrence (the
   indirection is meaningless there); the anchor datetime check still
   applies. Without it, the spec's own `series-<template>:slot`
   convention fails create validation (`rrule_unresolvable`).
2. **control `967948e`**: the evaluator mirrors the resolution (a
   Recurrence-typed target derives slots from its own rrule + anchor),
   and `_suppress_materialized` matches the instantiation convention's
   Task children by the rule's native source_id or the rule entity's
   uuid, beside the grammar's unchanged same-type sibling match. Without
   it, suppression silently skipped for every tada series
   (materialized-children double-fire — notify.ts parity broken).

### Test counts (exact; worktree pre-merge AND merged-primary re-runs)

| Suite | Baseline (5.1c / pre-slice) | After |
|---|---|---|
| tada web (vitest) | 460 | **472** (+12 session-triggers) |
| tada core | 88 | **90** (+2 UTC-tolerance) |
| tada adapters | 82 | **82** (untouched) |
| tada electron-shell-template | 46 | **46** (untouched) |
| tada electron | 89 | **104** (+15 trigger-dispatch) |
| tada appkit | 109 | **114** (+5 convention pins) |
| importer | 54 | **75** (+21 trigger lane) |
| api (trigger verbs file) | 52 | **54** (+2; full joint suite **1371** in the worktree pre-merge) |
| memogarden-control | 36 | **40** (+4) |

`serve.ts` + `sync-ticktick.mjs` byte-identical (cmp-verified). New
test files: `tada_importer/tests/test_triggers.py`, appkit
`triggers.test.ts`, electron `trigger-dispatch.test.ts`, web
`session-triggers.test.ts`.

### Scratch E2E transcript (:17400 api + :17427 fake tada serve — 24/24 checks PASS)

Fresh scratch (api worktree code + control worktree via PYTHONPATH),
bootstrap = arm recipe (control + tada lanes), provider registered
in-process (the production shape):

1. Open notified item → provider run → trigger `armed`, creator tada,
   exact convention shape, target bound to the Task.
2. Re-run → no-op (one row). Control pass → slot-keyed Notification
   minted, `tada — Water the garden`, `open_path tada/i/<uid>`;
   one-shot stamped `fired`; re-pass never re-fires.
3. Series template → `series-<uid>:slot` armed on the Recurrence
   target (the api change exercised live); control fires the virtual
   slot; `open_path tada/i/<tpl>@<slot Z>`; a materialized child (own
   trigger armed) SUPPRESSES the template slot — no double fire.
4. Mute → Control auto-cancels (`cancelled`/`resolved` semantics);
   notify-on → importer re-arms via `refs.tada.rearm "1"`; further
   syncs converge (generation stays 1).
5. Completion → importer cancels. Vanished (uid leaves the inventory)
   → importer cancels; a never-seen uid arms nothing.
6. Teardown: servers killed by captured pid, verified via separate
   `ps`; scratch tree deleted. Prod untouched throughout (pids
   251845/251875 unchanged).

E2E-caught fix: all three surfaces omitted `source_key` from the
upsert body (the fakes never validated the wire shape) —
`45723a1` / `1d9a812`.

### Decisions-of-record (`provisional(2026-12-15)` — ratify-by-diff)

25. **Importer lane credential = Agent `tada` + agent-bound
    mg_api key** (minted on prod per the arm recipe, above). The
    existing `tada-trigger` key (provider_run, unbound) was surveyed
    and left untouched — unbound keys are refused on the verbs
    (`lane_unbound_key`), and mixing the run-poke capability into the
    trigger lane would widen it. Key material rides the agents.d env
    file (the established convention); registry config carries only
    the path. `notify_triggers: false` config kills the lane;
    absent env file = dormant (mirror unaffected).
26. **Series trigger targets the Recurrence entity; it is its own
    rule** (api `cf79528` + control `967948e` above). The grammar's
    same-type suppression is EXTENDED (not replaced) with the
    instantiation-convention cross-type match (Task children by native
    source_id or rule uuid). A syntax-doc §4 note is owed at the next
    syntax round — this report is the provisional record.
27. **open_path is app-relative** (`tada/i/<ref>[@<slot>]`) — the
    trellis composition contract (`<origin>/apps/<first-segment>/` +
    open_path, spec Half 1 item 3) is the landed consumer; the syntax
    doc §7's `/apps/tada/items/…` examples are aspirational. `{slot}`
    renders UTC ISO; tada core resolves the UTC-suffixed occurrence
    form by converting to the template zone's naive minute
    (`normalizeOccurrenceStart`; naive refs pass through untouched).
28. **The TS payload convention lives in appkit** (`src/triggers.ts`,
    exported from the package index) — ONE TypeScript home for
    desktop + webapp; the python importer mirrors the values and both
    sides' test suites pin them (drift = review + E2E).
29. **Notify-off is NOT an importer/desktop cancel** — silence rides
    the `while` clause; Control's liveness auto-cancel is the designed
    behavior, and the re-arm dance (generation bump) is the surfaces'
    only forced transition. Importer cancels fire on completed /
    cancelled / vanished only.
30. **Ledger + rearm generations ride the provider's sync state file**
    (`triggers` key in `tada-sync-state.json`); the desktop keeps its
    own in `app_local/trigger-dispatch/{pending,state}.json`; the
    webapp in session-storage meta (`triggers.queue` / `triggers.state`).
31. **Desktop dispatch hooks fire on every successful put/delete except
    read-only-rollover sweeps** (rollover floats are not user mutations
    and start-only floats re-derive slots live anyway). The enqueue is
    AWAITED by the store write (durability before return); flushes are
    backgrounded and additionally ride every drain outcome.
32. **Webapp trigger effects do NOT join the drain-lane vocabulary**
    (memo §8's "one dispatch" outbox effect) — they ride a dedicated
    queue replayed AFTER the outbox flush + replica refresh by direct
    same-origin verb calls (cookie + X-MG-CSRF). Rationale: the drain
    vocabulary change ripples server-side and lands with the flip-era
    slice (memo §12.5 sequencing); ordering is preserved by replaying
    post-refresh (targets exist). Recorded as the known delta from the
    memo's end-state wording.
33. **`tada-trigger` key name collision note**: the pre-existing
    prod key named `tada-trigger` (provider_run poke lane) and the new
    `tada-importer-trigger` (mg_api trigger lane) are distinct keys on
    distinct Agents; the drain-trigger env name collision memo §4
    flagged (MEMOGARDEN_TRIGGER_KEY) is unaffected — that lane retires
    at cutover.

### Fence status (exact)

- **Prod writes: exactly two** — (a) Agent `tada` + key
  `tada-importer-trigger` mint + the agents.d env file (spec item 1's
  lane grant, arm recipe); (b) zero test rows on prod (the E2E ran on
  scratch; the read-only key verification minted nothing). NO restart:
  prod serves pre-slice code from memory (pids verified unchanged) —
  **the api, control, and importer changes go live at the operator's
  next restart** (the venv resolves the primaries, all merged).
- No cutover steps, no flips, no write_lane changes, no on_event work,
  no FCM/UDP/external push, no trellis-web retarget (the webapp lane
  is inert until the flip: viewer-only, write ops never fire pre-flip).
- **No builds in tada/billy primaries** — all tada test runs rode the
  registered worktree `~/ngjunsiang/tada.wt-sliceb` (npm install there;
  the primary's node_modules untouched/stale as found). `serve.ts` +
  `sync-ticktick.mjs` byte-identical (cmp).
- Worktrees: api `.wt/api-sliceb`, control `.wt/control-sliceb`, tada
  `tada.wt-sliceb` — this session's own, deregistered/removed at close.
- Pushed: root `45723a1`, api `cf79528` (+branch), control `967948e`
  (+branch), tada `1d9a812` (main + branch). The Half 1 report commit
  (`eff6b5c`) was already on main before this session's push.

### Operator deploy steps (what ships at the restart)

One restart ships everything (the venv resolves the primaries; all
merged + pushed):

1. `systemctl --user restart memogarden.service` — ships the api
   change (Recurrence-target validation) + the NEW importer code (the
   trigger lane). On the first post-restart provider run (hourly
   heartbeat, or poke `POST /api/v1/providers/tada/run`), the importer
   arms triggers for every open item/template with notify — **real
   reminders go live**.
2. The control unit ships its change on ITS next restart
   (`systemctl --user restart memogarden-control.service`) — until
   then the RUNNING evaluator still evaluates the OLD way (it never
   consulted rrule_ref on Recurrence targets, so series triggers armed
   by the importer stay "series rule unresolved — skipped" and
   item triggers evaluate correctly even pre-restart). No unit/env/key
   edits needed — the repo deploy/ reference units are unchanged.
3. **Companion apps-dir update timing** (the webapp): NO deployment in
   this slice. The session-lane trigger code merges to tada main now;
   the operator's overlap-window step at the flip builds + deploys the
   companion webapp (`npm run build:webapp` in a worktree per the
   5.1c recipe) — it goes live viewer-only and the trigger lane
   activates with the write lane at the flip.
4. Desktop: nothing to deploy (the user's desktop app updates
   whenever they next rebuild/update tada; the coupling rides the
   enrolled key — desktop enrollment on prod uses provider name
   `tada` so the creator binds `tada`).

### Pre-flip gate recipe (old-PWA task → importer → trigger → phone)

The §13.1 closure test, end-to-end through the layer:

1. After the restart(s) above, create a task in the OLD PWA (the tada
   web UI on :7427) with a start time ~2–3 minutes out and the notify
   flag on.
2. Wait for (or poke) the importer: `POST /api/v1/providers/tada/run`
   (operator JWT, or the hourly heartbeat). Verify:
   `/mg op=query` filters `{"_type": "Trigger", "creator": "tada"}`
   shows `<uid>:start` armed targeting the mirrored Task.
3. Within ~1 minute the control pass fires (journalctl --user -u
   memogarden-control: `fired slot`): `/mg` query
   `{"_type": "Notification", "creator": "control"}` shows the
   slot-keyed row `<uid>:start|<slot>` active, title
   `tada — <title>`, open_path `tada/i/<uid>`.
4. The phone (memogarden-android v0.2.0-debug, paired + POST_NOTIFICATIONS
   granted + mg_api granted per Half 1's recipe): "Sync now" (or the
   15-min poll) posts the MemoGarden-branded notification; tap routes
   to `<origin>/apps/tada/i/<uid>`.
5. Complete the task in the PWA → next importer run converts + cancels
   the trigger → the evaluator withdraws the notification
   (`resolved`) → the phone shelf retracts on its next poll.
   Cleanup is automatic (no prod test rows to retire — the artifacts
   ARE the operator's real task).


---

# Half 1 addendum — v0.2.1 field fix (realme swipe-dismiss, 2026-12-15)

Field defect on the operator's realme (v0.2.0-debug, prod): swipe-
dismissals were never journaled — the emitted path worked, the dismiss
path didn't. Evidence: two `emitted` facts (one double-sent, 30 ms
apart), no `retracted` fact after the swipe + a "Sync now" pass that
pushed nothing.

### Root causes + fixes (android `57d8c83`, release `v0.2.1-debug`)

1. **Dismissal capture was deleteIntent-only** — realme-class OEM
   auto-launch management blocks the app-starting broadcast, so
   DismissReceiver never fired and the outbox stayed empty (audit
   conclusion per the field evidence: the 21:55 pass DID flush — every
   full pass flushes — there was simply nothing queued; the journal
   never happened, so capture, not flush discipline, was the fix).
   Fix: **ShelfDiff** — every reconcile pass, BEFORE its own actions,
   diffs the projection ledger against
   `NotificationManager.getActiveNotifications()`: a projected row
   still active upstream and missing from the shelf journals
   `retracted` with `dismiss_reason: "shelf_missing"` (honest — the
   fallback cannot attribute user-swipe vs OEM shelf-drop; deleteIntent
   remains the precise `user_dismissed` fast path).
2. **Dismissal was not sticky** (latent, found while building the fix):
   the ledger row was deleted on dismissal, so a still-active entity
   would re-post on the next poll — making the swipe meaningless. Fix:
   `trellis_state.db` **v2** adds `projected.dismissed`; dismissed rows
   persist flagged and are never re-posted until their **etag changes**
   (a new rendering re-shows and clears the flag). A server-withdrawal
   of an already-dismissed row no longer double-journals.
3. **Double-emitted**: the periodic and one-shot streams are separate
   unique WorkManager names and raced the outbox (both read pending
   before either marked sent; the server has no NotificationEvent fact
   dedupe). Fix: the worker is **single-flight** (companion Mutex,
   tryLock-skip on contention).

### Tests + verification (exact)

- Unit suite: **25 run, 25 passed, 0 failed** (+5 ShelfDiffTest).
- Emulator, `install -r` over the retained 0.2.0 state (the operator's
  upgrade path): a v1-schema ledger with a legacy row injected at
  `user_version=1` → the pass opens the DB → onUpgrade ALTERs to v2 →
  the legacy row migrates (dismissed=0 default) and flows the v2
  retraction path (journaled + removed) — upgrade-in-place verified
  with data.
- Receiver path (stock): post → swipe → `retracted` /
  `user_dismissed`, ledger row `dismissed=1`; two further passes: shelf
  stays empty, event count unchanged (sticky + no-repost).
- Force-stop path (realme simulation — stopped-state apps don't receive
  broadcasts): post → force-stop → swipe → NO event (receiver blocked,
  as in the field) → relaunch → shelf-diff journals `retracted` /
  `shelf_missing` → further pass: no repost. Update-path re-show:
  content change upstream on the dismissed entity → re-posted
  (`dismissed` cleared, `updated` event journaled).
- Teardown: scratch gunicorn + emulator killed by pid, verified via
  separate `ps`; scratch secrets deleted.

### Fence status (addendum)

- **Prod writes: none this round** (all verification on scratch
  :17400, torn down). Observed externally: memogarden.service
  restarted at 19:24:21 +08 during the field-defect window — not this
  session (pids 251845/251875 → 300163/…; healthy after; the Half 2
  section's "pids unchanged" note predates it). No unit/env/key touch
  by this session.
- The field's double-sent emitted fact remains in prod soil (2×
  emitted, same slot) — at-least-once-tolerated evidence, facts are
  immutable (no deletion path); flagged for the operator's lookover.
- v0.2.1-debug: https://github.com/memogarden/memogarden-android/releases/tag/v0.2.1-debug
  (prerelease, app-debug.apk; `install -r` over v0.2.0 keeps pairing +
  key and upgrades the ledger in place).

### Updated phone recipe (delta from v0.2.0)

1. `install -r` v0.2.1-debug over v0.2.0 (pairing, key, ledger all
   survive; the ledger upgrades itself on first use).
2. Gate test unchanged (trigger → shelf → retire → retract), plus the
   new dismissal checks: swipe a still-active notification → next poll
   (≤15 min, or "Sync now" with the screen on) must produce a
   `retracted` NotificationEvent (`dismiss_reason` = `user_dismissed`
   where the deleteIntent fired, `shelf_missing` where OEM blocked it —
   BOTH are captures; on realme expect `shelf_missing`) and the item
   must NOT re-appear on later polls.
3. If a poll lands minutes late, that is OEM WorkManager deferral —
   capture happens whenever the next reconcile runs; the
   battery-exemption onboarding flow remains the later slice.
