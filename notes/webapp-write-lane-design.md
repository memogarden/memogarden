# Design memo — the webapp write lane (§5.3 amendment) and the Core-era flip

Design session of record: 2026-12-14 (this session). Trigger: operator
ruling — "extend §5.3 to add the write lane if we want to migrate tada and
billy, my two workhorse PWAs," with the operator fact that they are
**phone-first** (seldom on desktop). Companion facts: slice 5.1 landed
(tada main `2f3bb53`), 5.1b (fact-drain + companion viewer) in flight in a
separate session. This memo is design-only; implementation lands in later
slices with their own sessions.

## 1. The problem, stated sharply

Post-cutover, tada's write path lives ONLY in the desktop Electron app's
§6 store (webapp = viewer per §5.3; §7.2 forbids sync-back). A phone-first
operator would lose capture on the day the backend retires — and phone
capture is the primary use of BOTH workhorse apps (billy's offline expense
capture is the operator's primary use per the phase-5 survey). So the
Electron-store-as-write-truth endgame is wrong for this operator; the
spec's own §5.2 table already hinted at the fix (a `session (webapp)`
adapter) without giving it a write role.

## 2. Recommendation — a three-phase lifecycle with a one-time "Core-era flip"

Per app:

- **Phase W (writer era)** — backend is state-truth; importer mirrors to
  Core. (tada: today.)
- **Phase D (drain era)** — backend retired; the desktop §6 store is
  write-truth; drain pushes to Core; webapp = viewer. **This era must be
  transient** — it exists to run the migration and complete the drain, not
  as a daily state. For a phone-first operator it is a capture-broken
  state by construction.
- **Phase C (Core era) — the flip**: after a verified full drain, Core
  becomes the write truth. EVERY client (webapp, Electron, CLI,
  automations) reads Core live and holds a local **cache + outbox**;
  offline writes queue in the outbox and replay to Core on reconnect.
  There is no local write-truth anywhere anymore.

This is not a new architecture — it is the architecture readly and artilab
already live in (Core-truth + IDB cache/outbox), extended to writer apps.
The drain keeps its meaning (§7: one-way client→Core transfer with
internal-uuid idempotency); what changes is that after the flip the
"client store" is a cache, not an authority, so the read-only rule (§7.2)
dissolves instead of being violated.

**Why one-time per-app flip (vs permanent dual-write)**: dual-write keeps
two state-truths forever (desktop §6 store + Core) with field-level
merge as the only reconciliation — the exact complexity R2's "no
bidirectional merge" ruling was avoiding. The flip is verifiable
(pending == 0, deferred == 0, snapshot facts complete), and after it the
system has exactly one truth.

## 3. The write lane itself

- **Transport (recommended)**: the webapp replays its outbox through the
  **drain endpoint over the BFF session lane** — an amendment to
  `drain_app_key_only`: on the platform surface, a cookie+CSRF
  session-authenticated caller (operator sovereignty; `actor_type`
  operator) MAY drain, with `app_id` bound to the requesting origin's
  slug (`/apps/<slug>/` → app_id = slug — the origin IS the binding; no
  new credential in JS, ever). This reuses everything the drain handler
  already does: internal-uuid idempotency (`refs.<app_id>`), cross-lane
  adopt (5.1b), relation remap, provenance block, batch cap. The
  alternative (plain `/mg` create with refs-in-data) re-implements
  idempotency at the call site — rejected.
- **Offline semantics**: unchanged in shape — both apps already run their
  domain dispatchers **in the browser** over an IDB replica with
  client-minted uuids and an opId outbox (tada `sync-engine.ts` S1–S9,
  billy `offline-store.ts`). The replay target changes from the app
  backend's `/cmd` to the drain endpoint; the outbox entry becomes the
  **translated effect** (new Task entity with `refs.tada=<client uuid>`,
  status edit on a global-uuid record, Event/Note fact pair for a
  completed occurrence) using the mapping modules that 5.1/5.1b already
  built. Domain engines (recurrence expansion, rollover, FX derivation,
  occurrence materialization) stay client-side computed views over the
  replica — Core holds state, never engines.
- **Replica/read path**: the webapp replica hydrates from `/mg` queries
  (entities for Task/Recurrence/Transaction; facts for the Event/Note
  journal) keyed on global uuids from birth — the webapp never sees
  internal uuids or the desktop's remap. Known caveat: payload weight
  (full `data` per row, artilab §9) and **no entity-change SSE event
  exists** (`/mg/events` vocabulary is a closed frozenset) — v1 =
  refresh-on-focus/visibility (what tada's web already does); adding an
  entity-change SSE event is a small platform follow-up.
- **Conflicts**: Core-truth + set-merge edits = field-level last-write-wins.
  Single-operator instance: acceptable v1. tada has no deletes (cancel is
  a status); billy soft-delete becomes a field edit.
- **Client home**: the appkit `session` adapter (§5.2) gains the
  cache+outbox role — `@memogarden/appkit` grows a session-lane
  replica/outbox module shared by tada and billy webapps (the same
  extraction already proposed for the SDK repo).

## 4. Desktop/Electron endgame and §6 disposition

After the flip the desktop app's unique value is OS notifications, the
desktop window, and file access — not its store. Recommendation: **the §6
JSON store's write-role retires at the flip**; the desktop converges on
the same IDB cache+outbox as the webapp (it has IDB too), and the §6 store
is remembered as what it now genuinely is — **the migration vehicle** (its
journal/migration machinery already proved itself in 5.1). Alternative
(keep §6 as the Electron cache) preserves the landed P1 surface but
duplicates the cache layer per runtime for no functional gain. The
Electron app keeps: shell, notifications/sweep (reading due items from the
replica), TickTick lane (writes via the same outbox), keyring where a key
remains needed.

## 5. What this resolves downstream

- **billy's 168-rules decision (5.2)**: resolved in favor of **Core
  `Recurrence` entities** — in Core-era there is no app-local truth to
  keep them in; rules drain at migration and expand client-side.
  (Amends the parked 12-02 ruling tension.)
- **The recon-automation write-lane flip**: exactly the survey's
  "coupled to the drain-direction flip" — post-flip, Core-side writes are
  legitimate; STEP 2b-quater becomes Core Transaction edits at billy's
  flip, not before.
- **Phone reminders post-flip — flagged, NOT solved here**: web-push dies
  with the backend; the platform has no reminder sweep and service
  minimalism forbids smuggling a daemon into this amendment. Interim:
  old PWA keeps reminders until cutover; post-flip, reminders are
  desktop-Electron-only (the sweep reads the replica) until a dedicated
  notification design lands (candidates: platform-side sweep over the
  Notification entities from the android slice, or WebAPK push via a
  platform VAPID lane — its own design, its own ruling).

## 6. Sequencing

- **tada**: 5.1b (in flight) → **5.1c: the write lane + flip** (appkit
  session adapter, webapp outbox re-target, session-drain platform
  amendment, flip gate + flip execution on cutover day) → cutover
  (backend/Access/tunnel retire; the §13.1 gate is satisfied by the
  write-capable companion being LIVE-VERIFIED before retirement).
- **billy 5.2**: ETL + drain (as specced) + the same write lane and flip,
  absorbing the standing-ruling amendments (SimplyGo/utility/parking →
  Core writes at the flip).
- The flip is per-app, operator-gated, and reversible only in the
  direction of re-running a backend era (no dual-write step to undo).

## 7. Spec amendments this memo proposes (for ratification)

1. §5.3 webapp column: store stays false (no §6 store), but gains
   **"IDB cache + outbox; writes replay to Core via the session-drain
   lane"** — the cache-only wording retires.
2. §7.2: append the **Core-era flip** — after a per-app verified full
   drain, Core becomes write truth; drained-record-read-only locally
   becomes "writes go through Core"; one-way client→Core stands (nothing
   is pulled INTO a store from another store).
3. §7.3: session-authenticated drain on the platform surface (cookie+CSRF,
   slug-bound app_id, operator sovereignty) alongside the app-key lane.
4. §5.2 `session` adapter: gains the replica/outbox/write-lane contract.
5. §6: annotate the store as migration vehicle + optional desktop cache;
   write-role not normative post-flip.
6. §13.1: the per-app gate gains "write-capable companion live-verified
   before backend retirement" (extends the readly-artilab precedent to
   writer apps).

All amendments carry `provisional(<date>)` markers with ratification
criteria per the spec's own convention; §14/§15 gain the flip and the
reminder-sweep open question.

## 8. RULINGS (operator AUQ, 2026-12-14 — these supersede §4/§5 recommendations)

1. **Flip model: one-time per-app flip** — ratified as recommended (§2).
   Verified full drain (pending == 0, deferred == 0, snapshot facts
   complete) gates the flip; no dual-write era ever exists.
2. **Transport: session-auth drain lane** — ratified as recommended (§3).
   `POST /mg/drain` gains a cookie+CSRF session lane on the platform
   surface with `app_id` bound to the `/apps/<slug>/` origin.
3. **§6 endgame: KEEP §6 as the desktop cache** — supersedes §4's
   converge-to-IDB recommendation. Post-flip the desktop Electron app
   keeps its §6 store as cache + outbox: writes land locally and converge
   to Core via drain (`amend` on already-drained records — the §7.2
   read-only rule converts to "local write + queued redrain" for the
   desktop, while the webapp uses IDB + session-drain). This ALSO requires
   authorizing what §7.2 forbids today: a **post-flip cache-refresh
   re-pull** (Core reads refresh local copies on launch/periodic). Two
   cache implementations (§6 desktop, IDB webapp) are accepted cost.
4. **Phone reminders: keep `tada.service` until reminders are solved** —
   supersedes §5's interim acceptance. A live phone-reminder replacement
   is now a **REQUIRED pre-cutover gate for tada** (joins the checklist;
   billy has no reminders and is unaffected). Design direction for the
   reminder lane (its own design slice, not folded here): platform VAPID
   web-push + subscription entities + a systemd-user-timer sweep over Core
   due items — porting the retired `notify.ts` sweep logic to Core
   queries; systemd user units as memogarden lanes have precedent
   (`documents_watch`, docling). Until that lands, `tada.service` and the
   old PWA stay live (Phase W continues; no §13.1 gate is violated — the
   migration simply waits).

## 9. Use-case rulings (operator, 2026-12-14) + ordering consequence

- **Mobile**: no per-utility Android apps until the MemoGarden Android
  provider is up. Mobile stays **PWA: browser IDB cache, draining via the
  mg endpoint** (the session-auth drain lane, ruling 2). Confirms the
  transport and closes the "native client" branch for now.
- **Desktop**: Electron apps are **first-class standalone apps**, designed
  to work seamlessly with MemoGarden once **authenticated and registered**
  (RFC-018 enrollment; key in keyring). Hence the **MG-compatible §6 JSON
  store is demoted to cache once linked** to MemoGarden. Pre-linkage, the
  §6 store remains the standalone authority (full offline writer — §7.2
  standalone mode unchanged); the demotion is a one-way gate at
  enroll+flip. "Cache" semantics pinned (design default): local applies
  are **optimistic** (the record updates locally for UX, exactly the old
  PWAs' offline-store behavior), Core is the truth, and the cache refreshes
  from Core reads (launch/periodic re-pull, now authorized post-flip) —
  not the literal reading where writes never touch cached records.
- **Ordering consequence (follows from rulings 1+4, made explicit)**: the
  **flip and `tada.service` retirement are ONE cutover moment**. While the
  old backend is alive it is a write-truth (Phase W), so a flip executed
  before retirement would create three truths and instantly diverge the
  old store. Correct order: reminder lane live → new PWA installed on
  devices → **flip** (Core becomes write truth; webapp write lane ON;
  desktop §6 demoted to cache; old backend store FROZEN; importer
  retires) → backend + Access + tunnel retirement. The old PWA goes
  read-from-frozen/dead at the flip — the new PWA replaces it at that
  moment (the overlap install already happened earlier).
- **Parked with defaults (no ruling needed)**: shared settings (e.g. billy
  baseCurrency) stay per-device app_local v1 (Core home = future);
  live-updates via refresh-on-focus v1, entity-change SSE event as a small
  platform follow-up; the reminder lane is a separate design+build slice
  (gates retirement only, not the write lane).

Slice sequence of record: tada = **5.1b (fact-drain + viewer, in flight) →
5.1c (write lane + session-drain amendment + flip tooling + spec
amendments) → reminder lane (separate design+build) → flip + retirement
(one cutover moment)**. Billy 5.2 folds the write lane + flip into its own
phase and is unaffected by the reminder gate.
