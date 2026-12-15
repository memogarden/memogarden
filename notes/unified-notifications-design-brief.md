# Design brief — unified notifications (operator direction, 2026-12-15)

Next slice's design round. This brief records the operator's direction and
the committed inputs; the design session expands it into a full design memo
(docs-first, `provisional()` markers, AUQ before rulings per
[[design-session-operator-style]]).

## The direction (operator, verbatim intent)

tada, billy, and all memogarden apps — once unified under a common domain —
share ONE notification layer instead of implementing their own. The layer
(in future built out into its own memogarden subsystem layer consolidating
common app code) uses the **memogarden Notification schema** to run the
**notification lifecycle**. Apps participate in the lifecycle **using
events** to create, retire, and update notifications.

## Relationship to prior rulings (binding)

- **Absorbs** the reminder-lane design direction (write-lane memo
  `notes/webapp-write-lane-design.md` §8 ruling 4 + §15 item 11): VAPID
  web-push + a systemd-user-timer sweep become TRANSPORTS/MECHANISMS of the
  unified layer, not a tada-specific design. The `tada.service` retirement
  GATE is unchanged: phone reminders must be live through this layer before
  retirement (§13.1; notify gate stands).
- **Builds on** the Android-slice Notification work (12-12, landed:
  Notification = ENTITY + API/CLI, `memogarden/memogarden-android`,
  `schemas/notification` contract) — the schema of record to extend, not a
  new one.
- Desktop Electron notifications (tada's 20s sweep + retract-retry, landed
  slice 5.1) re-target from the local store to this layer in a later
  migration slice — the design must not preclude it.

## Design questions (the session's work)

1. **Schema fit**: does the Notification entity schema carry the lifecycle
   (state, due/re-notify timing, origin app, target device/surface,
   retraction cause) or does it need a v2 amendment? Thinnest-viable
   storage; check in-repo precedents first (operator style).
2. **Event participation contract**: how apps create/update/retire
   notifications via events — `/mg` verbs, a dedicated surface, or
   event-sourced entities? How does this interact with the closed
   `/mg/events` SSE frozenset (api-platform-surfaces) — does a timely
   notification layer REQUIRE promoting the entity-change SSE follow-up
   (write-lane memo §3 caveat)?
3. **Where the layer lives**: platform-side sweep/dispatch service vs
   appkit client module vs the future subsystem boundary (§11.1 `/_assets`
   consolidation precedent); what ships v1 vs the consolidation path.
4. **Transports v1**: desktop (Electron notification dispatch), phone
   (VAPID web-push + subscription entities — custody, TTL, re-subscribe),
   Android provider lane. Which ship first; the reminder-lane gate needs
   the phone transport.
5. **Lifecycle edges**: re-notify/retract on reschedule (tada's
   retract-retry semantics), completion retraction, dedupe across devices,
   per-app routing/subscriptions, multi-device posture (§15 open).
6. **Delivery semantics vs Core truth**: notifications as entities means
   the sweep reads Core — confirm the single-writer posture (apps emit
   lifecycle events; only the layer mutates notification state).

## Facts & pointers (committed)

- `notes/webapp-write-lane-design.md` §8 ruling 4, §9, §15 item 11
  (reminder direction + gate; VAPID + systemd-user-timer sweep direction).
- Android slice: Notification entity + API/CLI landed 12-12 (memory:
  memogarden-android-exploration); notification_tag normalization doc in
  system schemas pin (a8cb985).
- tada desktop sweep: 20s Electron notifications + retract-retry, slice 5.1
  (`packages/electron/src/notifications.ts` area; shared `dueReminders`/
  `finishedPredicate` from @tada/adapters).
- `/mg/events` SSE vocabulary is a closed frozenset — no entity-change
  event exists today (write-lane memo §3).
- Spec: `plan/client_platform_specification_v0_1.md` §5.3, §11.1/§11.2
  (`/_assets`, SW scope), §13.1 (retirement gates), §15 (open questions);
  P12–P15 ratified-as-direction (8997bf0).
- Operator context: phone-first; localhost enrollment loop self-testing
  for mDNS (12-15 — mDNS/enrollment-UX parked with operator, not this
  slice); webapp write lane live pre-flip is viewer-only; flip = cutover
  one-moment (runbook `notes/tada-flip-runbook.md`).
