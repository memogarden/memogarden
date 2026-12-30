# Design memo — the unified notification layer (memogarden-control + trellis)

Design session of record: 2026-12-15 (this session). Brief of record:
`notes/unified-notifications-design-brief.md` (root `4401d70`). This memo
absorbs the reminder-lane direction (write-lane memo §8 ruling 4, §15 item
11) and the 12-15 operator clarifications on architecture (control/trellis
split, subscriptions out-of-band, SystemEvent feed, emitter relocation).
Design-only; implementation lands in later slices with their own sessions
(§10). Rulings are in §11; `provisional(2026-12-15)` markers mark items this
session decided without an explicit operator ruling or that amend landed
contracts pending their spec/schema updates.

## 1. The problem, stated sharply

tada, billy, and all future memogarden apps need notifications (reminders,
alerts) without each app owning delivery machinery. The ruled direction: ONE
notification layer using the memogarden Notification schema (Android slice,
12-12) to run the notification lifecycle; apps participate via triggers, not
execution. Hard constraint: tada's reminders must fire with NO tada client
running (the old backend swept server-side, including virtual series
occurrences that materialize only on interaction) — so condition evaluation
must live on the always-on side. The `tada.service` retirement gate stands:
phone reminders must be live through this layer before retirement (§13.1).

## 2. Architecture — two responsibilities, two planes

**Control (server-side, `memogarden-control`)** — a control-layer agent
(event loop now; agents & models may layer in future) that evaluates
Triggers and executes their actions, including creating Notifications as
Core entities. Runs where memogarden-system runs. Deterministic core
(normative: future agents arrive as new condition/action kinds, never as a
bypass around evaluation or the single-writer posture — W8).

**Trellis** (name proposed; see §13 open items) — device-side satellites
that watch Notifications and manage their DEVICE lifecycle: create device
notifications, update them as entities change, retract them as entities
retire, and record emissions. Trellis NEVER evaluates triggers (devices are
not guaranteed always-on). Roadmap role: on-device resolver for its apps
(memogarden-android extends into the phone's trellis — MG apps' queries ride
it, cached/synced against the main server). **v1 scope (ruled):
notification surface management only; the resolver role is its own design
round.**

**The separation of record (operator)**: the server side (memogarden-system
+ api + control) handles triggers and their actions — generation. Trellis
handles emission and device-side management. The two planes:

- **Data plane (Soil/Core)**: `Trigger` entities, `Notification` entities,
  `NotificationEvent` facts — first-class, delta/fact-audited. Everything
  user-meaningful lives here.
- **Control plane (memogarden-control, opaque to memogarden-system)**:
  push-subscription coordination and any control-specific protocol state.
  Never an entity, never a Core schema (operator: "client-side concerns…
  not represented as a memogarden entity").

**Actor responsibilities**:

| Actor | Does | Never does |
|---|---|---|
| Apps (tada, billy, …) | create/update/cancel Triggers; direct-mint immediate Notifications via the verb family | execute, deliver, render, or manage Notifications |
| Control | evaluate Triggers (at_time, on_event); execute actions: mint/update/withdraw Notifications | render on devices; hold subscriptions as schemas |
| Trellis | watch Notifications; project to device subsystems; write NotificationEvent facts; withdraw `dismissed` (deferrable) | evaluate triggers; own attention state |
| Operator | manage everything via console/verbs (operator lane) | — |

Notifications are **MemoGarden-branded, cross-cutting** — not
app-branded (operator implication, ruled 12-15). App identity survives as
lineage (`derived_from → Trigger` → its creating app; direct mints carry
their creator).

**Deployment property**: a server without any trellis (cloud, headless RPi)
evaluates triggers and accumulates unemitted Notifications harmlessly —
generation is emission-agnostic by construction.

## 3. The change feed: one SystemEvent stream, all consumers

The SystemEvent filtered log is the layer's single change feed (operator,
W3): it publishes Fact creation/supersessions and EntityDeltas and ignores
SystemEvent creation (no recursion). Two consumers, one feed:

- **Control's `on_event` trigger conditions** match on the log server-side.
- **Every trellis's notification watch** consumes the same stream with a
  cursor (EntityDeltas of Notification entities) plus an active-list pull
  for initial state — trellises ride EXISTING lanes (`/mg` reads,
  provider-lane fact writes); no new SSE vocabulary and no new reserved
  paths are required for the data plane (the W5 web-origin concern
  dissolves).

Complete enumeration of log event classes beyond Fact
creation/supersession + EntityDelta is deferred; the syntax round pins the
match vocabulary against what the log actually publishes (verify the
EntityDelta coverage at implementation).

## 4. The Trigger entity (new Core entity type)

Semantic shape (operator): a Trigger records **a condition**, **an action**,
and **data + metadata** (creating entity, refs). Everything else — what can
be a condition, what actions exist — rides the condition/action SYNTAX,
owned by a dedicated syntax round (§13). This entity's v1 contract:

- **Natural key**: `{creator, source_key}` — creator = the acting principal
  that created it (app session bound to its slug; enrolled client key bound
  to its enrollment name; operator); source_key = creator-chosen stable id
  (idempotent re-creates).
- **`condition`** — two kinds in the syntax of record:
  - `at_time` — time-derived: absolute, target-field-derived, or
    recurrence-derived. Evaluated against LIVE target state each pass (the
    reconciliation posture: a wrong fire is structurally impossible; no
    cached fire-time trust). Grace window 15 min (notify.ts port); past
    slots fall out silently.
  - `on_event` — matches the SystemEvent filtered log (+ field match).
    Specified per W3; complete match vocabulary deferred to the syntax
    round. Implementation order: `at_time` first (the gate needs only it),
    `on_event` second.
- **`on_miss`** (optional, on at_time conditions): `drop` (default — stale
  protection) | `catch_up` (fire on next evaluation after an outage);
  `digest` reserved future.
- **`action`** — v1 = `notify`: create/update/retire a linked Notification
  (payload `{title, body, open_path, target_uuid}` templates with
  `{target.<field>}` substitution resolved against live target state at
  execution). Other action kinds (webhook, /mg writes) = syntax round.
- **Lineage**: minted Notifications carry `derived_from → Trigger`;
  `target_uuid` links to the attention referent (the item — "linked to
  original items for ease of retrieval", operator).
- **Status**: `armed | fired | cancelled` + `status_reason`
  (`app_cancelled | resolved | superseded`). Recurring timing rides the
  `at_time` condition expression (recurrence-derived slots re-arm by
  re-evaluation), not a separate field.
- **Writer partition (normative)**: the creator owns intent (condition,
  action, refs, existence); Control owns evaluation state (status,
  status_reason). Both write through governed verbs; field-level
  single-writer.

**Tada-parity vocabulary the syntax round must cover** (required for the
§13.1 gate): absolute / target-field / recurrence-slot time expressions;
a liveness clause (`while notify=true` — kills the disabled-but-armed
failure declaratively); `on_miss`; materialized-slot suppression for
recurrence-derived slots (a materialized child occurrence owns its slot;
the template trigger skips it — notify.ts parity); `{target.field}`
payload substitution; `open_path` templates (tada's `<uid>` /
`<uid>@<start>` deep-link convention).

Naming landmine: "Trigger" collides with the importer drain-trigger
vocabulary (`MEMOGARDEN_TRIGGER_KEY`, §15.1) — transitional and disjoint;
those retire at tada cutover. Accepted, no rename.

## 5. The Notification lifecycle (schema v2 amendment)

Notification remains a mutable Core entity (12-12 ruling unchanged). v2
amendments, all `provisional(2026-12-15)` pending the schema update slice:

- **`emitter` → `creator`** (W4 ruling): the derived profile's natural key
  becomes `{origin, creator, source_key}` — creator = Control for trigger
  executions; the acting principal for direct mints. Mirrored profile
  untouched. App lineage lives in `derived_from → Trigger`, not on the
  entity.
- **`+ open_path`** (string, null) — the click-routing hint under
  `/apps/<creator-or-app>/`; trellises compose deep links from it.
- **`status_reason` += `"superseded"`** — reschedule retraction (replaced
  by a successor slot), distinct from `app_cancelled`.
- **`deliver_at` is dropped** — scheduling is the Trigger's job (one
  mechanism, not two); direct-minted Notifications are immediate.
- Ownership: Control executes attention transitions for trigger-minted
  notifications (`resolved`/`superseded`/`expired`); creator principals own
  direct-minted ones (update/withdraw verbs); trellis `dismissed`
  withdrawal deferrable at zero cost (the reason value already exists).
- Mirrored notifications keep the 12-12 provider lane unchanged — outside
  this layer's v1 scope.

## 6. The NotificationEvent fact (new fact type)

The emission journal, per trellis/device — where `emitter` moved to (W4
ruling): `{notification ref, emitter (trellis id), device, action: emitted
| updated | retracted, realized_at}`. Immutable, append-only — facts are
evidence, and "what was shown when, on which device" is the dispute-
provenance record the 12-12 ruling wanted, now per-device instead of
compressed into one entity's deltas. Trellises write them through their
provider lanes (services-as-providers precedent; each trellis = an enrolled
identity — RFC-010 attribution free). Culling referent-relative per the
12-12 contract.

## 7. memogarden-control (new sibling repo, name fixed by operator)

Contents v1: the Control evaluator — a deterministic event loop, single-
instance (flock), idempotent (entity mints no-op by natural key; status
stamps idempotent — crash/restart never double-fires; the FireMark lesson,
entity-backed now). It holds a platform lane key with Trigger + Notification
write capabilities; its writes carry delta source stamps, which the
recursion guards use.

Evaluation loop (per pass, minutely — `documents_watch` timer precedent):

1. Load armed Triggers; for `on_event`, tail the SystemEvent log cursor.
2. Derive `at_time` conditions from live target state; fire due slots:
   execute actions → mint/update Notifications (linked, templated) →
   status stamps.
3. Deliver: nothing to push server-side — trellises watch. (If a trellis
   opts into out-of-band push, Control relays wakes with notify.ts-ported
   retry semantics: TTL/urgency, 5min→1h doubling retract backoff inside a
   24h window, 404/410 pruning, liveness eviction — mechanism survey in
   §9.)
4. Reconcile: active Notifications whose condition no longer holds
   (target resolved → `resolved`; watched time moved → `superseded`) are
   withdrawn; inert triggers with resolved targets auto-cancel.
5. Recursion guards (normative): the evaluator ignores deltas whose source
   stamp is its own lane; trigger-create validation refuses conditions
   watching types Control writes; the log itself ignores SystemEvent
   creation (operator).

Outage posture (server): `on_miss` per condition (§4); `on_event` needs no
policy — the durable, cursor-based log IS the catch-up (at-least-once
replay, idempotent actions).

Units `memogarden-control.{service,timer}` mirrored in sysinfo per
protocol.

## 8. The participation surface (verb family — ruled 12-15)

The landed `/api/v1/notifications` family (withdraw exists) extends with
`create / update / retire` notification ops and `trigger-create / update /
cancel` ops, handler-validated against the condition/action syntax (fail-
closed on unknown vocabulary — the caps-without-routes lesson; natural-key
upsert makes duplicate triggers no-ops). Lanes:

- **BFF session** (cookie+CSRF): creator bound to the `/apps/<slug>/`
  Referer origin (session-drain precedent) — the webapp's lane, no
  credential in JS, ever.
- **Enrolled client_app key**: creator bound to the enrollment name — the
  desktop's lane.
- **Operator JWT**: explicit creator — console/CLI.
- **Control + trellises**: platform lane key / provider lanes (§7, §9).

Transitional per the artilab §11.1 ruling; folds into `/mg` verbs when
api#110 lands. Offline: trigger create/update/cancel join the outbox's
translated-effect vocabulary (a phone-created task with notify replays its
trigger with the task — one dispatch, never divergent).

## 9. Trellis — three runtimes (watch → project → journal)

v1 scope (ruled): notification surface management only.

- **trellis-android** (memogarden-android extension — the phone's trellis,
  ruled W1): watches via SystemEvent-log cursor + active pulls over its
  EXISTING enrolled provider lane; projects into Android notifications;
  writes NotificationEvent facts.
  **Background delivery is an app-side ADVANTAGE, not a trade (operator
  correction 12-15)**: Chrome's web-push was already unreliable under
  power-saver/doze — workspace-determined 2026-10/11 (normal-urgency pushes
  held for hours, frozen browser contexts indefinitely; the notify.ts
  retract-retry + liveness machinery is the fossil of that finding). The
  app path gets fine-grained power/data control — battery-optimization
  exemption flow, OEM autostart onboarding checklist (the known OEM
  reliability battle, now a guided lane instead of opaque silence) — and
  real status follow-up: `setDeleteIntent` dismiss tracking, posted-
  notification verification + re-post; FCM-direct high-priority carries
  well-defined Doze behavior. Mechanism decision (trellis-android round):
  **FCM-direct** (any sideloaded app on a Play-Services device can use it —
  a library dependency, not a store requirement; server holds tokens
  out-of-band) | **UnifiedPush** (de-Googled, needs a distributor app) |
  **poll-first** (WorkManager floor; coarse). The design assumes neither.
  Reconcile on app start; push-driven when alive.
- **trellis-desktop** (Electron module): replaces tada's app-local 20s sweep
  in a later migration slice — the engine re-arms from Notification
  entities (the design must not preclude it, brief §binding; entities carry
  everything the engine reads). Reconcile on launch/focus.
- **trellis-web** (appkit module): foreground lifecycle — permission,
  reconcile-on-focus, display via the Notification API; the service worker
  takes the SYNCING role only (operator ruling W1); out-of-band push
  reserved if a webapp runtime ever opts in. Background notification duty
  belongs to trellis-desktop, not the SW.

On-device dedupe: one Notification entity; per-device emissions journaled;
device-side dedupe by notification uuid/tag.

**Phone-channel exploration (W2, committed record)**: (1) shared-server —
both talk to memogarden; the trellis relationship is logical (v1 answer);
(2) intent deep links — PWA↔app click-through handoffs (notification-click
routing); (3) on-device loopback resolver — PWA→mg-android localhost fetch
(secure-context OK, but PNA preflight + CORS + port discovery + process
liveness make it fiddly; later); (4) TWA/WebAPK embedding + Digital Asset
Links — unifies the phone's trellises inside mg-android (PostMessage
available; assetlinks.json on the held zone; strategic endgame); (5) web
share — user-mediated, not coordination. PostMessage/WebBluetooth: only
under embedding; no native bus for PWAs.

## 10. What ships v1 vs consolidation path

**v1 (the gate path)**: schema v2 + Trigger/NotificationEvent types (N1) →
verb family + validation + lanes (N2) → memogarden-control with `at_time`
evaluation + tada-parity vocabulary (N3) → tada trigger creation coupled to
the notify flag, outbox effect (N6) → trellis-android (N5 — the
memogarden-android EXTENSION, same app/repo: watch component + node-key
read grant; never a second app) + Android notifications + push decision →
**gate verification: phone reminders live end-to-end through the layer** →
§13.1 satisfiable → cutover runbook update. trellis-desktop re-target (N4)
and trellis-web (N6) follow; `on_event` conditions land after `at_time`.

**Consolidation path**: trellis-resolver role (device-side query resolver —
its relationship to the §5.2 webapp IDB replica is its own design round);
`on_event` full vocabulary; condition/action syntax growth (webhooks, /mg
writes, agent-judged conditions — new kinds, never bypasses); per-app
routing/filters (Trellis-side config, not schemas); missed-notification
digests; shared MG shell as a universal trellis.

## 11. RULINGS (operator, 2026-12-15 — session of record; these supersede §2–§10 recommendations where they differ)

1. **Participation surface = notifications verb family** on the landed
   `/api/v1/notifications` surface (session + enrolled-key + operator
   lanes; transitional, folds into `/mg` per api#110).
2. **Home = new sibling repo `memogarden-control`** (name fixed by
   operator); worker-service pattern (search/docling/artifact-handler
   precedent); NOT memogarden-system (in-process library ≠ separate
   process) and NOT api-internal.
3. **Triggers are Core entities** (condition + action + data/metadata;
   syntax extensible, vocabulary owned by a syntax round).
4. **Architecture split**: Control (server) evaluates triggers and creates
   Notifications; Trellis (device satellites) watch Notifications and
   manage device emission/update/retraction + the emission journal;
   memogarden-system deployments handle triggers/actions only and are
   emission-agnostic; apps create/configure triggers and NEVER manage
   notifications; notifications are MG-branded, cross-cutting.
5. **Subscriptions are out-of-band** with the server, never memogarden
   entities or Core schemas; the webapp SW takes the syncing role only;
   memogarden-android is the phone's trellis.
6. **Feed = the SystemEvent filtered log** (Fact creation/supersession +
   EntityDelta, ignoring SystemEvent creation); `on_event` matches it;
   trellises watch it.
7. **W4 = NotificationEvent fact + `creator`** — emission attribution
   moves OFF the Notification entity onto per-trellis/device facts;
   Notification's derived key becomes `{origin, creator, source_key}`.
8. **Trellis v1 = notifications only**; the resolver role is roadmap.

**AMENDED 2026-12-30 (Sunday reconciliation, operator ruling):** ruling 4's
blanket "apps NEVER manage notifications" is relaxed — app lanes may
withdraw/retire **only notifications they minted directly** (creator = their
own enrollment name); trigger-created notifications (creator = Control)
remain operator/control-lane only (an app cannot monitor them and is not
expected to). Updates were already creator-scoped; the NEW opening is the
terminal verbs on self-minted rows. Implementation owed: capability-set
widening + terminal-verb creator-scoping + the writer-partition relaxation
for the terminal transition on self-minted rows (owner: next
memogarden-api notifications lane).

## 12. Spec & schema amendments proposed (provisional(2026-12-15); land with the implementation slices)

1. `plan/client_platform_specification_v0_1.md` §15 item 11 (reminder lane)
   — SUPERSEDED by this memo (VAPID/timer become mechanisms inside the
   layer; the "subscription entities" phrasing is superseded by ruling 5).
2. §13.1 tada gate wording — the phone-reminder replacement = "reminders
   live through the unified notification layer (memogarden-control + a
   phone trellis)"; retirement sequencing otherwise unchanged (flip + retire
   remain ONE cutover moment; runbook `notes/tada-flip-runbook.md`
   preconditions update at implementation).
3. Schemas (implementation slice N1, two-layer SOP, no DDL):
   `notification.schema.json` v2 (emitter→creator + key rework; +open_path;
   status_reason += superseded; derivedProfile/deltaOpsVocabulary updated);
   NEW `trigger.schema.json` (entity type register + contract);
   NEW `facts/notification-event.schema.json`; SystemEvent description
   note: it is the layer's change feed (W3 contract).
4. §14 ratification register gains entries for: the verb family lanes, the
   Trigger condition/action syntax v1, Control evaluation semantics, the
   NotificationEvent journal, trellis watch/reconcile policies (criteria:
   tada gate path live-verified end-to-end; operator lookover).
5. Outbox translated-effect vocabulary gains trigger upsert/cancel (§8) —
   write-lane memo §3 amendment, lands with N2/N6.

## 13. Open items (owner: operator; recommendations stated)

1. **Outpost name** — "trellis" proposed (garden theme; generalizes past
   notifications); alternates: chime (narrower, v1-apt), arbor. The memo
   uses trellis provisionally.
2. **Trellis push mechanism** (android) — FCM-direct vs UnifiedPush vs
   poll-first; trellis-android round decides (§9).
3. **Dismiss-sync-back** — trellis withdrawing `dismissed` on user swipe;
   deferred, schema-ready.
4. **Condition/action syntax round** — owns the match/action vocabulary,
   `while` liveness clauses, recurrence expressions, materialized-slot
   suppression mechanics, digest action; feeds N3.
5. **Out-of-band push endpoint placement** — Control socket vs api-side;
   implementation round; Control-state fits "opaque to memogarden-system".
6. **Console surface for triggers/notifications** — deferred (the
   fact-shaped-cards gap from 12-12 applies); operator lookover when the
   layer is live.
7. **Agent notifications** — `audience: agent` future-proofs the schema;
   agent-facing delivery (which trellis? HACM hosts?) is its own round.
