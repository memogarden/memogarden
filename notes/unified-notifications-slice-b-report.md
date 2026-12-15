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

*(filled by the Half 2 session — its importer commit `d60c9f0` is on
root main; desktop + webapp sections pending that session's close.)*
