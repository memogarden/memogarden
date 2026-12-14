# Slice 5.1c phase C4 report — the tada write lane (webapp lane + desktop post-flip + flip tooling)

Implementing session 2026-12-15. Implements the §7.2 Core-era flip's two
client halves and the §15-item-10 flip tooling, per the amended client-platform
spec (root `8997bf0`), `notes/webapp-write-lane-design.md` §3/§8/§9, and the
operator acceptance criteria. Continues the C3 branch; primaries untouched;
no merges to main; **the flip tooling was never executed in `--flip` mode
against anything real** — the exported functions ran only against fixture
scratch stores under `~/.cache/tada-c4-flip-tests/` (absolute paths, cleaned
in their own commands, zero leftovers). No live platform stood (every wire
was mocked); no systemd/CF/tunnel/config.toml touches on this machine;
`tada.service`, `~/.local/share/tada`, prod `:7400` untouched.

## What landed

| Repo | Branch | SHA | What |
|---|---|---|---|
| memogarden-api | `feat/session-drain` | `86e9e59` | `[apps.<slug>]` write_lane config + `/-/health` apps advertisement + 13 tests |
| tada | `feat/session-adapter` | `853e11a` | appkit `OutboxClient.discardPending` + 2 tests |
| tada | `feat/session-adapter` | `4f4227e` | the webapp write lane (flag plumbing, IDB adapter, session lane, sync-engine routing, gating) + 26 tests |
| tada | `feat/session-adapter` | `348e17c` | desktop post-flip mode + `scripts/flip-tada.mjs` + 13 tests |

Both branches pushed. NOT merged to main.

### api (`86e9e59`)

- `api/config.py`: `[apps.<slug>]` map parses into `settings.apps` —
  `write_lane` bool (default False), slug charset identical to the drain
  handler's `app_id` gate (`^[a-z][a-z0-9_-]{0,63}$`), invalid slug /
  non-bool / non-table fail fast at settings load. One-way by construction.
- `api/middleware/platform.py` `instance_health`: additive
  `apps: {<slug>: {"write_lane": true}}` — **flipped apps only**; the whole
  `apps` key is omitted when none is flipped, so the pre-C4 payload is
  byte-identical (the existing `test_health_advertisement` exact-keys test
  stays green untouched). Both surfaces carry the same payload.
- `tests/test_platform_health_apps.py` (new, 13): parse matrix (absent /
  absent-key / false / multiple / invalid slug / leading digit / non-bool /
  non-table), health omission, flip advertisement, flipped-only filtering,
  legacy-lane parity.

### appkit (`853e11a`)

`OutboxClient.discardPending(effectId, reason)` — settles a still-`pending`
journal entry as `rejected` (kept, flagged, never replayed; the caller's
reason lands in `last_error`); refuses `sent`/`applied`/`rejected` (a sent
entry may already be on the wire — its replay is the §7.5 crash-window
convergence). 2 tests. **Honest note:** the webapp lane does not call it on
its happy path (deviation 2) — it ships as the write-lane contract's
rollback primitive (the enqueue-first order billy's lane will use), not as
dead code.

### webapp write lane (`4f4227e`)

- `src/lib/write-lane.ts` — the flip flag: `GET /-/health` (origin root,
  unauthenticated §8.2) probed at boot + on every comeback trigger; the
  lane is active **only** when the instance advertises
  `apps.tada.write_lane === true`. Absent = the 5.1b viewer posture,
  bit-for-bit (a failing probe keeps the previous verdict, default false).
  One-way in practice: the client mirrors the advertisement; no client code
  path un-sets it.
- `src/lib/session-idb.ts` — the real IndexedDB binding of appkit's
  `SessionStorageAdapter`: db `tada-session`, stores `replica` (keyPath
  uuid) / `outbox` (keyPath effect_id, seq-ordered reads) / `meta`.
  Modeled on the companion cache (`offline-db.ts`); structured-clone-on-write
  is pinned by test.
- `src/lib/session-lane.ts` — composition of the C3 clients: `IdbSessionStorage`
  + `CoreReplicaClient` (Task, Recurrence + the Event/Note journal via
  `metadata.source = 'tada'`) + `OutboxClient` (cookie + `X-MG-CSRF` via the
  session lane's csrf cache; the same-origin Referer carries the C2 slug
  binding naturally; `deviceLabel: 'tada-webapp'`;
  `onReplicaChange → replica.notify`). Pieces:
  - **Op → effect translation** (runs after the optimistic local apply, so
    the dispatcher's resolved state is the input): entity creates
    (client-minted uids), full-mirror amends (refs-preferred addressing —
    `getByClientRef(uid)`; `core_`-fallback via a `data.source_id` scan;
    pending-internal for offline creates not yet in Core — their create
    topo-orders first in the same flush), and Event/Note fact pairs built
    from the snapshot entry the dispatcher just wrote (importer/desktop
    byte-compatible payload shapes: `metadata.{source,day,status,resolved_at}`,
    `canonical_at`, the Note's `contained_by` relation, blank-gated notes).
  - **sessionPull** — replica refresh + projection onto the tada replica as
    a full replace (`entityToItem`/`entityToTemplate` reuse; optimistic
    rows project through and survive) + **facts wireframe**: Event/Note
    facts become snapshot days (done rails reflect completed history; no
    view rebuilds — R1 wireframe scope kept).
  - **flushSessionLane** — outbox replay through `POST /mg/drain`, then a
    Core-truth convergence refresh; auth death (explicit 401 from appkit's
    `PlatformHttpError`, the mg-lane `MgAuthError`, or the `/auth/session`
    probe) pauses with the LoginPanel banner; rejected effects surface in
    the non-blocking sync-error banner and are never replayed (journal
    state `rejected`).
- `src/lib/sync-engine.ts` — the write-lane mutation path (`runWebappLaneMutation`:
  mintArgs → local optimistic apply → translate → enqueue → flush nudge);
  `runFlush` (POST /cmd) and `pullSync` (sync.pull) are hard-gated **dead**
  in platform mode (`WebappLaneViolationError` backstop — no `/cmd` request
  can fire from a platform page; asserted by tests whose fetch mock throws
  on any non-platform URL).
- `src/lib/companion.ts` — the pull entry probes the flag first; lane mode
  delegates to the lane (flush + refresh), otherwise the 5.1b viewer pull
  runs unchanged.
- `src/hooks.ts` + `TimelineView.tsx` — capture surfaces (quick-add forms,
  done/focus/unschedule, drags, and every detail-card mutation through the
  hooks) go live only when the lane is advertised; the viewer posture is
  reactive to the flag probe. PushButton/SyncButton stay hidden in the
  webapp even with the lane (deviation 9).

### desktop post-flip + tooling (`348e17c`)

- `src/flip-state.ts` — `readFlipState`: `app_local/flip.json` read at
  boot; absent = exactly today's behavior (all 75 pre-existing electron
  tests green untouched); **malformed reads as absent** (fail-safe — a
  hand-mangled flip file never silently flips the desktop). One-way.
- `src/tada-store.ts` — `postFlip` mode: a drained-record edit applies
  optimistically to the local §6 copy (`refreshDrainedCache`) and queues a
  full-mirror amend (`app_local` stripped) instead of the pre-flip
  Core-first edit; `postFlip` without a queue refuses at construction.
  Rollover-sweep skipping unchanged (both eras). Deletes still fail closed
  (deviation 6).
- `src/redrain.ts` — the persisted amend queue
  (`app_local/redrain-amends.json`): push dedupes per record (the newest
  full mirror replaces — ordering between them is not load-bearing),
  `takeAll()`/`restore()` discipline (restore on a thrown run only; a
  rejected amend inside a completed run is not restored — permanently
  invalid payloads would loop forever, and the rejection rides the
  DrainSummary), survives restarts.
- `src/controller.ts` — every drain run feeds queued amends through the
  existing app-key DrainClient lane (`drainNow({amends})`, `allowAmend`);
  post-flip cache-refresh fires on launch + after successful drains
  (enrolled-gated, best-effort).
- `src/cache-refresh.ts` — the §7.2 post-flip re-pull: `POST /mg op:"query"`
  per type, paged ≤100 (the api cap; never advances past a short page);
  `data.refs.<app_id>` matched against the local remap; merged into the
  local copy via `refreshDrainedCache` — **`app_local.raw` preserved** (the
  drain wire strips it; the lossless desktop mapping fails closed without
  it), Core's `refs`/`drain` namespaces dropped (the §7.3 collision guard
  would reject any later redrain), foreign refs + remapped-but-unlocalized
  records skipped and counted (deviation 4). Failures degrade to keep-local
  + log, never block boot.
- `src/main.ts` — boot reads flip.json, wires postFlip + queue + refresher,
  logs the POST-FLIP MODE banner.
- `scripts/flip-tada.mjs` — the operator's tool (node, zero new deps; every
  step an exported function — `verifyFlipGate`, `executeFlip`,
  `renderEvidence`, `renderManualSteps`, `resolveCoreUrl`, snapshot/cursor
  readers — for C5 e2e):
  - `--verify` runs the full flip gate: **pending == 0** (stored entity
    uuids not in remap.json), **deferred == 0** (the last acked
    `drain_log.ndjson` batch's results), **snapshot facts complete** (the
    feeder cursor frontier strictly past the newest snapshot day AND the
    `/mg` fact set for `metadata.refs.<app_id>` equal — both directions —
    to the expected deterministic set derived from
    `app_local/snapshots/*.json`), and prints a PASS/FAIL evidence block.
  - `--flip` refuses unless the gate passes **in the same run** (it
    re-verifies inside `executeFlip`), writes `app_local/flip.json`
    (tmp+rename), and prints the operator's manual steps (the config.toml
    `[apps.tada] write_lane = true` line, the `memogarden.service`
    restart, the post-flip verification checklist, and the one-way note).
  - Refuses: store root missing / `store.json` absent-or-corrupt,
    `flip.json` already present (one-way — never flip twice), unacked
    drain batches in `drain_log.ndjson` (a drain plausibly in flight — the
    §6 layout has no lockfile, so this is the in-flight signal; the manual
    steps say quit the desktop first). Never contacts the old backend
    (only the MemoGarden instance for read-only `/mg` queries);
    scratch-safe by construction (`--store <absolute root>`).
  - `--core-url`/`--api-key` (or `MG_API_KEY`) / `--instances-path`
    (registry fallback for the URL) — the Core check REQUIRES credentials;
    without them the gate refuses to pass (no silent partial gates).

## Test counts

| Suite | Recipe | Baseline | Now |
|---|---|---|---|
| memogarden-api | `cd /home/kureshii/.wt/api-51b && PYTHONPATH=/home/kureshii/.wt/system-51b ./run_tests.sh` | 1269 (1242 + C2's 27) | **1282** (+13) |
| appkit | `packages/appkit && npm test` | 107 | **109** (+2) |
| web | `packages/web && npm test` | 430 | **456** (+26) |
| electron | root `npm test` | 75 | **88** (+13) |
| core | root `npm test` | 88 | 88 (untouched) |
| adapters | root `npm test` | 82 | 82 (untouched) |
| electron-shell-template | root `npm test` | 46 | 46 (untouched) |

`tsc --noEmit` clean (appkit, web, electron); root `npm run build` green
(all six workspaces); `npm run build:webapp` green.

New coverage, per suite: api — the parse matrix + advertisement contract
(above). appkit — discardPending settle/refuse matrices. web —
`test/write-lane.test.ts` (20: the advertisement contract, boot/comeback
probe semantics incl. non-webapp never probing, viewer-vs-lane gating
(absent flag → `ReadOnlyViewerError` before ANY wire traffic; advertised →
local apply + create effect + drain replay), the dead-code gates, the
translation shapes (done amend+fact-pair incl. Note/contained_by,
alreadyDone → no pair, rrule → Recurrence create, cancel → status edit +
cancelled pair, the three amend-addressing cases), offline queue +
reconnect replay, transport death + dead session pause, rejected-effect
banner + never-replayed, Core-truth convergence projection,
`snapshotsFromFacts` wireframe, `naiveToUtcIso`) + `test/session-idb.test.ts`
(6: the adapter contract, seq-ordered journal reads, clone-on-write, the
real `OutboxClient` journal discipline over the IDB driver, wipe
isolation). electron — `test/flip.test.ts` (13: flip-state shapes +
fail-safe parsing, post-flip optimistic apply + amend queue vs the
pre-flip fail-closed, construction refusal, queue dedupe/persist/
take/restore, controller amend feeding + restore-on-throw, cache-refresh
merge/paging/strip/degradation, and the tooling gate math — PASS fixture,
each failing half, refusal triad, executeFlip one-way — against fixture
stores under `~/.cache/tada-c4-flip-tests/`, cleaned, verified zero
leftovers).

## The flip-state contract (as implemented)

**Desktop** — `<store root>/app_local/flip.json`:
`{flipped_at, gate: {pending, deferred, snapshot_facts}, tool_version}`.
Written ONLY by the operator-run tooling; read-only in the app. Absent at
boot ⇒ today's behavior exactly (§7.2 read-only drained cache; standalone
authority pre-link unchanged). Present ⇒ POST-FLIP MODE: §6 demoted to
cache + outbox (optimistic local writes + queued redrain amends via the
app-key drain lane; cache refreshed from Core reads on launch + post-drain).
Malformed ⇒ treated as absent. One-way: no code path removes or edits the
file; un-flipping is a manual operator action (documented in the tooling's
printed steps and flip-state.ts).

**Webapp** — the platform config.toml `[apps.tada] write_lane = true` line
(operator-applied; printed by `--flip`), advertised via `GET /-/health` as
`apps: {tada: {write_lane: true}}` (additive; flipped apps only; the whole
key omitted when none is flipped). The companion probes at boot + on every
comeback (online/visibility/focus); the write lane activates ONLY when
advertised; absent = the 5.1b viewer, bit-for-bit (capture surfaces inert,
no outbox, no drain traffic — one extra unauthenticated health GET per
pull probe, deviation 11).

**Ordering** (§13.1, unchanged by this slice): the tooling verifies and
flips the desktop store; the operator then applies the config.toml line +
restarts the platform; the webapp lane comes up on its next probe; the
desktop flips at its next boot after the tooling ran. `--flip` printing the
manual steps keeps the §13.1 cutover order in the operator's hands.

## S1–S9 invariant mapping (write lane)

The invariants of record are the sync-engine.ts annotations (S1/S2/S3/S6/S9
in the current code):

- **S1 (durable enqueue before apply; per-tab serialization; cross-tab
  flush lock)** — the durable journal is the C3 outbox (IDB, persist at
  enqueue, `sent` marked BEFORE the POST, settled only after the ack) —
  the persist-before-send discipline is intact end to end. The ORDER
  differs (deviation 3): the lane translates + enqueues AFTER the local
  optimistic apply because the dispatcher's resolved result is the
  translation input (the materialized occurrence's uid, the done day, the
  alreadyDone verdict — none exist pre-apply). The S1 hazard this trades
  away — a crash between the local apply and the enqueue leaving an
  unsyncable ghost row — cannot persist: the lane's pull is a FULL REPLACE
  from Core (no cursor; §5.2), so the next successful refresh wipes any
  ghost; the legacy engine needed `resetSyncCursorForResync` for the same
  guarantee. Per-tab serialization preserved (the same `mutationChain`
  gates the lane path); the cross-tab Web Lock guards the legacy lane only
  — concurrent tabs in lane mode are safe by server-side idempotency
  instead (identical client-minted internal uuids dedupe as `duplicate`).
- **S2 (drain-until-empty)** — `OutboxClient.flush()` replays the whole
  queued set in one pass (topo-ordered, chunked ≤1000, sequential chunks);
  ops enqueued mid-flush are picked up by the next trigger — and the lane
  flushes after EVERY mutation and on every comeback, so the gap is one
  user action. Concurrent `triggerFlush` calls share the in-flight run.
- **S3 (never pull while ops pending; post-flush pull; quarantine
  resync)** — structurally transformed: the lane's pull is a full replace
  that PROJECTS optimistic rows out of the appkit replica (pending writes
  survive the pull by construction), so the clobber hazard the deferral
  guarded is gone; the post-flush pull happens inside
  `flushSessionLane` (refresh after replay); the quarantine-resync
  equivalent: a rejected effect stays flagged in the journal (never
  replayed, never re-applied locally by a later pull — the replica merges
  replace-by-uuid from Core, the truth).
- **S6 (zero-delta pulls don't churn)** — preserved where it lives (the
  legacy cursor engine is untouched); the lane invalidates on every full
  replace, matching the 5.1b viewer's `loadOnce` exactly (parity over
  cleverness; noted as a conscious trade, deviation 12).
- **S9 (auth-expired probe posture)** — `flushSessionLane` probes before
  replaying when status is auth-expired (still-dead stays paused with
  cached reads; live resumes cleanly); transport death and explicit 401s
  pause via the probe or the 401 verdict and raise the LoginPanel banner;
  the PWA path is untouched.

S4/S5/S7/S8 (the slice-5.1 numbering) are realized by the C3 outbox itself
and unchanged by composition: opId idempotency is now the drain
internal-uuid contract (same uuid ⇒ `duplicate` carrying the global uuid —
no double-mints, crash replays included); quarantined (rejected) ops are
never replayed; the `sent`-before-POST + acked-settle crash window is the
§7.5 discipline with duplicates as the convergence.

## The fact-pair day derivation

**The day of the completion instant, in the journal zone — exactly tada's
own snapshot-day semantics.** `@tada/core`'s `handleDone` computes
`snapshotDate = dayOf(completedAt)` where `completedAt = ctx.now` (the
local wall-clock completion time) — NOT the occurrence's scheduled/due
day; `handleCancel` likewise lands its entry on `dayOf(ctx.now)`. The web
lane therefore reads `result.snapshotDate` straight off the dispatcher's
result (the same value the desktop writes into
`app_local/snapshots/<day>.json` and the feeder turns into facts). Because
the fact uuid is deterministic (`<uid>::<day>`, decision 12), the desktop
feeder and the webapp lane produce IDENTICAL keys for the same completed
occurrence — the server's `metadata.refs.<app_id>` replay/adopt collapses
them idempotently (a pre-flip desktop-drained completion replayed by the
post-flip webapp is a `duplicate`, never a second fact).

## Deviations / judgment calls (with reasons)

1. **appkit `./session` subpath export** (packages/appkit/package.json):
   the webapp must not import the root barrel — `drain.ts`/`store.ts`
   import `node:crypto`/`node:fs` at top level, and the barrel in a browser
   bundle externalizes those into runtime-throwing stubs (and the larger
   graph flips rollup's rrule namespace-default strictness into a hard
   error). C3 already kept `session/` browser-clean for exactly this; the
   subpath makes it the official webapp import surface. Electron/Node keep
   the root export.
2. **`discardPending` is not on the web lane's happy path**: translation
   runs after the local apply, so a locally-rejected op never enqueues and
   there is nothing to discard. It ships as the rollback primitive for the
   enqueue-first order (the S1-strict variant billy's lane may use) — a
   contract surface, not dead weight; tested both ways.
3. **Translate-after-apply vs S1's letter** — see the S1 mapping above;
   the durable-ordering guarantee (persist before any wire) is intact, and
   the ghost-state hazard self-heals via the full-replace refresh.
4. **Desktop cache-refresh adopts only remapped records**: a Core record
   whose `refs.tada` is not in the desktop's remap (another device's
   post-flip creates) is skipped + counted, not adopted. Adopting would
   need a synthetic `app_local.raw` (the desktop mapping fails closed
   without it) — a real follow-up, out of this slice's scope. The task's
   wording ("bulk re-pull the REMAPPED records") stays literal; the
   phone-created-record visibility gap on desktop post-flip is hereby
   DOCUMENTED as the v1 cache posture (ruling 3 accepts two caches; their
   cross-convergence is the follow-up).
5. **Full-mirror amends** (web lane edits + desktop redrain): every edit
   effect carries the complete Core-schema projection (explicit nulls
   clear), not a minimal field diff — byte-for-byte the desktop lane's own
   `toDrainRecord` posture, idempotent on replay, and immune to missed
   fields. Wire-heavier; correctness-first.
6. **`deleteItem`/`deleteTemplate` still fail closed post-flip**: the drain
   vocabulary has no delete op (cancel is a status edit; tada's UI has no
   delete). Unchanged from pre-flip.
7. **"Locked" refusal mapping**: the §6 layout has no lockfile, so the
   tooling refuses on the observable in-flight signal (unacked drain_log
   batches) plus the missing-store and already-flipped states, and the
   printed steps tell the operator to quit the desktop first.
8. **`link`-op relates-to refs never drain**: the web lane mirrors
   `mapping.ts` exactly — `itemToTaskPayload` projects recurrence_of/
   follows_from only; relates-to links ride `app_local.raw` (desktop) and
   are absent in the webapp's Core-schema projection. A desktop/web
   parity choice inherited from the landed mapping, not a new gap.
9. **PushButton/SyncButton stay hidden in the webapp even with the lane**:
   web-push reminders retire with the backend (ruling 4's reminder lane is
   its own slice) and refresh-on-focus is the v1 liveness ruling; a manual
   sync button would duplicate the comeback triggers.
10. **A `done` of an already-drained item sends a mostly no-op full-mirror
    amend** alongside the fact pair: Core-visible fields don't change
    (completion is expressed by the fact pair; `completedAt` rides
    `app_local`, stripped) — the desktop lane behaves identically.
11. **One extra `GET /-/health` per webapp pull probe**: the flag contract
    needs a boot + comeback probe; it's unauthenticated public plumbing,
    behavior-additive, and the viewer posture is byte-identical otherwise.
12. **The lane always invalidates queries on refresh** (S6 trade, above) —
    parity with the 5.1b viewer's full-replace `loadOnce`; a dirty-check
    optimization is cheap follow-up if churn ever shows.
13. **`webappPull` returns the lane decision** (and the viewer path stays
    inside `pullCompanion`) so tests can assert the routing without
    component mounts.

## State

- Branches pushed; NOT merged to main. The tada worktree
  (`/home/kureshii/.wt/tada-51b`, `feat/session-adapter`) and the api
  worktree (`/home/kureshii/.wt/api-51b`, `feat/session-drain`) left with
  clean trees. Scratch fixture stores under `~/.cache/tada-c4-flip-tests/`
  cleaned (verified); no scratch ports used; no live platform stood.
- Fences held: `tada.service` (:7427), `~/.local/share/tada`, prod :7400,
  CF/tunnel/config.toml on this machine, primaries — untouched. The
  config.toml `[apps.tada] write_lane = true` line exists ONLY in the
  tooling's printed manual steps.
