# REPORT — investigation: tada companion sync reliability (phone + desktop)

Investigation only (no fixes built, no live-store writes, no service
restarts, no builds in either primary checkout). Evidence: tada main
`3900104` and billy master `5fb16d6` read-only; access log
`~/.local/state/memogarden/logs/access.log` + `error.log` (all timestamps
+08, 2026-12-16); live diagnosis on terrarium session `default` tab 7
(exclusively held via the bridge for one reload experiment, released
afterwards — sanctioned by the operator mid-task).

## The one-line answer

Walks don't converge because the pull is a **~4.3-minute all-or-nothing
116-page fetch** whose only apply happens **at the very end** (any
interruption = nothing applied), and when a walk DOES complete it still
cannot converge because the client replica it projects from is
**upsert-only — deletions structurally never propagate**. The desktop
staleness is the second bug, not a bundle problem (proven live on the
current bundle).

---

## Q1 — Walk mechanics as-built

**Query shape** (`packages/appkit/src/session/replica.ts:152-193`): each
`refresh()` runs three sequential paginated queries — Task entities, then
Recurrence entities, then the fact journal
(`{op:'query', target_type:'fact', filters:{'metadata.source':'tada'}}`).
Page size 100 (replica.ts:92, `MAX_QUERY_PAGE_RECORDS`; a larger page
would 400 — schemas/semantic.py `le=100`).

**Measured full walk** (desktop Chrome/156, tada referer, e.g. the
21:44:33–21:48:51 burst): **116 pages, 7.70 MB, ~4.3 min wall**. Page map:
p1 = Task page (~57 KB, server svc 0.03 s), p2 = Recurrence page (~42 KB,
svc 0.05 s), p3–p116 = 114 fact pages (~57 KB each) → **11,301–11,400
facts** (matches the rails report's 11,389 live tada facts).

**Per-page latency** (access log service-time field): fact pages
**~2.0 s median** — server-bound, identical for phone (med 1.85–2.41 s
across bursts) and desktop (med ~2.0 s). Late pages cost more (p115 svc
2.67 s, p116 2.90 s) — the metadata.source JSON filter has no index, so
each page re-scans; cost grows with offset. Entity pages are nearly free
(0.03–0.05 s). A full walk is therefore ~4.3 min of continuous
network+CPU on ANY device — the phone must hold foreground focus for the
entire walk.

**Abort behavior** (`queryPages`, replica.ts:196-228): pages accumulate
in memory only. Persistence happens **per type** — `putReplicaRecords`
after the Task walk completes, after the Recurrence walk completes, after
the FULL fact walk completes (replica.ts:169, 184). So a death mid-fact-
walk (the common case) leaves: entity rows persisted into the appkit IDB
replica, **fact rows not persisted**, last-refresh stamp not set,
`notify('refresh')` not fired, and `sessionPull` never reaches
`applySyncPull` — the UI store is untouched. Partial walks leave half a
replica and no UI change.

**No resilience** (`packages/appkit/src/http.ts:107-150` `fetchJson`):
native fetch with **no timeout and no retry** — one hung connection
stalls the walk forever; one non-2xx or transport error throws
PlatformHttpError and discards the whole walk. (Asymmetry: the viewer
lane's `mg.ts:90` uses `AbortSignal.timeout(15_000)`; the appkit lane has
nothing.)

**Observed walk killers tonight**:
- *Mobile tab freeze*: 12 phone walk attempts, 12 deaths at 19–80 pages
  (bursts below, Q4). Median death at ~2.5 min in — Android kills the
  fetch when the tab loses foreground.
- *Server-side stall*: the 21:58:13 desktop walk died at page ~55 with a
  **500 at 22:00:34 after 33 s of server work** (access.log svc
  32,964,266 µs, 263 B error). Correlates exactly with the 22:00 importer
  heartbeat (error.log: rss/sessions/whatsapp/gcal runs started 22:00:02;
  gcal alone did 2,007 entity upserts until 22:04) — the heartbeat
  contends for SQLite, the fact query stalls past the worker timeout,
  the walk dies, nothing applies.

## Q2 — Apply semantics

Three layers with three different semantics:

1. **appkit IDB replica (`tada-session`.replica): upsert-only merge.**
   `putReplicaRecords` = `store.put` per row (session-idb.ts:125-132);
   the refresh explicitly does NOT delete absent rows — replica.ts
   header: *"rows the re-pull does not return … are left untouched — v1
   has no deletes"* (replica.ts:121-128, 152-193). `deleteReplicaRecord`
   exists (session-idb.ts:140) but no refresh path calls it.
   **Deletions structurally cannot propagate.**
2. **UI store (sync-store.ts:350-418 `applySyncPull`): true replace on
   `full:true`** — clears memory + deletes every IDB row, writes the
   payload. `deletedItems`/`deletedSeries` are honored if passed
   (sync-store.ts:385-392).
3. **But the payload source is `replica.all()`** (session-lane.ts:438-472
   `sessionPull`): the "full replace" is fed from the upsert-only
   replica, so it re-applies stale rows forever. `sessionPull` always
   passes `deletedItems: [], deletedSeries: []` (session-lane.ts:462-463)
   and placeholder cursor bookkeeping (`syncCursor: 0`,
   `dbEpoch: 'session-lane'`).

**Atomicity**: the UI apply is atomic-at-END — `sessionPull` runs only
after `replica.refresh()` resolves; any refresh throw (one failed page
anywhere in 116) = no `applySyncPull` at all. Confirmed in code and
live: the desktop's 21:58 walk died at page ~55 → the tab's rendered
state was unchanged by that attempt.

**Viewer path** (companion.ts:38-80 `loadOnce`, used when the flip probe
yields false): full-replaces items/series from FRESH `mgQueryAll` answers
(no staleness — fresh queries), snapshots carried through post-3900104.
Never authors snapshots. Practically dormant post-flip: `/-/health` is
unauthenticated (memogarden-api platform.py:424-459) so the probe cannot
401, and a failed probe fetch keeps the previous verdict (write-lane.ts:
97-107) — the lane path always runs once the flag has been true once.

**Mid-walk death residue per store**: appkit replica = entities yes /
facts no; UI store = untouched; sync chip = 'error' (flushSessionLane
catch, session-lane.ts:535-553) or 'offline'. The residue self-heals only
if a later walk completes.

## Q3 — Trigger coverage

Code paths that can start a pull (webapp mode):
- **boot** — App.tsx:185-191 (`pullCompanion()` after `ensureReady()`).
- **online / visibilitychange / focus** — companion.ts:140-150
  (`wireCompanionTriggers`, wired via sync-engine.ts:609).
- **sign-in** — App.tsx:372-375 (`onSignedIn` → `pullCompanion`).
- **flush nudge** — sync-engine.ts:277-294 (`triggerFlush` in webapp
  mode → `flushSessionLane` when the lane is active; the lane's post-
  flush convergence pull is session-lane.ts:514-520).

**What's missing**: no interval timer, no SSE subscription (replica.ts
header: *"no entity-change SSE event exists — the /mg/events vocabulary
is a closed frozenset"*), no SW message lane in webapp mode. **A focused,
never-blurred tab never re-pulls.** The desktop tab's pull timeline
tonight was purely operator-driven: 19:30 (load+login), 20:11, 21:22,
21:44 (reload), 21:51, 21:58 (focus events), 22:01 (my reload) — dead air
between. Each trigger costs a FULL 116-page walk (no probe-first, no
delta), so "the tab pulls constantly" = repeated 4.3-minute walks on
every interaction.

**Bundle freshness on long-lived tabs**: the desktop tab loaded the OLD
bundle (`index-BLX8jt0V.js`, 304) at **19:30:37** and ran it until the
operator's reload at **21:44:46** brought the 3900104 bundle
(`index-BhjKdke2.js`) — ~2h14m on stale code, including the whole
pre-retire evening. The SW update lane works (sw.js + precache-manifest
checks + the "new version deployed" banner, App.tsx:384-390) but
requires a manual reload click. The phone fetched the new bundle at its
21:20 cold boot. So: the desktop ran the old bundle for part of the
evening, but staleness is NOT bundle-caused (Q5).

## Q4 — Phone failure chain (log-grounded)

Session lineage: the phone's host-wide BFF cookie was minted at
**13:49:53** (billy install test; `POST /auth/session` 200) — tada rides
the same host cookie.

| time | event |
|---|---|
| 19:05–19:37 | 8 walk attempts: 8, 4, 2, 6, **75**, **80**, 38, 34 pages — all died |
| 19:55 | attempt 9: 19 pages — died |
| ~20:10 | operator "clear site data" — **the log shows it did NOT fully wipe**: sw.js served 304 at 20:12:37 (SW survived) and the 20:12 walk authenticates 200 with NO mint event (cookie survived); a `/mg/drain` 200 at 20:13:29 flushed a pending effect (outbox survived) |
| 20:12:38–20:15:02 | attempt 10 (the fresh-profile walk): died at **61 pages** (~2.5 min, ~2.2 s/page) |
| 20:15 → 21:20 | **dead air — zero phone tada traffic** (no interval trigger; phone inactive) |
| ~21:20 | a REAL wipe this time: SW reinstalled (precache-manifest 200, full asset refetch across three cold boots 21:20:27–21:21:00), cookies gone → `POST /mg` 401 ×4 + `GET /auth/session` 401 at 21:21:25–21:21:59 |
| 21:22:02 | re-login (`POST /auth/session` 200, 262 ms) |
| 21:22:03–21:24:47 | attempt 11: died at **62 pages** |
| 21:46:27–21:47:31 | attempt 12: died at **31 pages** |

**No phone walk ever completed today** (largest burst: 80 pages vs the
116 needed). Atomic-at-end apply ⇒ nothing ever landed post-wipe.
Between 20:10 and 21:20 the phone still rendered "today's open tasks"
because the old UI store had survived the partial clear (and its
snapshots were already gone — the pre-3900104 viewer-wipe damage);
after the 21:20 full wipe + re-login the UI store is empty and no walk
has completed since — if open tasks still render on the phone now, the
21:20 wipe spared IndexedDB too (cookies-only clear); either reading
leaves the core fact unchanged: **the phone cannot converge because the
walk cannot finish on a phone.**

The write lane itself works on the phone (the 20:13:29 drain 200; the
rails-era AFLOAT/done projections) — the failure is exclusively the
read-side walk.

## Q5 — Desktop stale-series chain

**The retire**: `/mg forget` = soft delete + supersession
(retire_zz.py; server log 21:27:30–21:27:32 trigger cancel + notify
retire). `/mg` entity queries run `include_superseded=False`
(memogarden-api core.py:585-591) — retired zz rows left every query
answer from 21:27 onward.

**Yet the desktop completed walks since**: 21:22:48–21:27:03 (116 pages),
21:44:33–21:48:51 (116), 21:51:23–21:55:23 (116), and my reload walk
22:01:34–22:06:04 (116, all 200) — all complete, all on post-retire Core
(for the last three).

**Why zz still renders** — merge-vs-replace resolved definitively: the
replace happens at the UI layer, but its input is the upsert-only
replica. The retired zz Recurrence rows persisted in the desktop's
`tada-session` replica before 21:27; every refresh upserts the fresh
answer and **leaves the absent zz rows in place**; `replica.all()`
re-projects them into `applySyncPull(full:true)` on every completed
walk. **Live proof**: after the 22:06:04 completed walk on the CURRENT
bundle, the tab (bridge `content`) still renders all four zz series on
today's rail (`zz ui adopt`, `zz test series`, `zz test series (edited)`,
`zz adopt me`) and on future-day projections — including `zz ui series`.

Bundle age is ruled out as the cause: the tab ran the old bundle
19:30–21:44, but the same upsert-only replica semantics existed in that
build too, and the staleness persists on the new bundle after completed
walks. **Convergence of everything except deletions is a design
property, not a deployment artifact.**

## Q6 — Billy comparison

billy runs TWO pull generations; both differ from tada's lane in the
ways that matter:

**Drain-era `pullInventory`** (billy offline-store.ts:1507-1727):
- **Cursor-paged delta pull** — `op:'inventory'` with `limit: 5000`,
  `includeDeleted: true` (tombstones propagate), server `syncCursor`
  continuation, ≤200 pages; 19k txs = ~4 pages.
- **Per-page incremental apply** — each page is `putRecords`-ed into IDB
  and merged into the in-memory replica immediately; the persisted cursor
  advances only at completion, and `skippedAny` (rows withheld because a
  pending outbox op targets them) holds the cursor at the pre-pull
  position so the next pull re-fetches and converges (offline-store.ts:
  1700-1706). A mid-pull death leaves applied pages + a held cursor —
  the next pull re-applies idempotently and **converges**.
- **Epoch handling** — `dbEpoch` mismatch (bin.import server replace)
  restarts from cursor null and full-replaces (offline-store.ts:1562-
  1577) — tada's lane passes a constant `'session-lane'` epoch and never
  uses its cursor.
- **Retry/backoff** — `scheduleRetryFlush` 5 s → 30 s exponential
  (offline-store.ts:1046-1167); transport failures stay queued.
- **Optimistic protection** — pending outbox uids withheld from pages;
  pulls deferred entirely while ops are pending (1496-1499).

**Core-era write-lane pull** (`runPullCoreReplica` → `fetchCoreReplica`,
write-lane-webapp.ts:752-770, 792-880): paginated entity walk (100/page,
≤500 pages) of Transaction + Recurrence, then **replaceAll** (+ preserved
pending rows). Deletion-correct (fresh walk = retired rows vanish — billy
would NOT show tada's zz staleness) but **atomic-at-end with no per-page
retry** — tada's phone failure mode bites here too; mitigations: entity
pages cost ~0.05 s server-side (vs tada's 2 s fact pages), so billy's
~200-page walk is ~50 s–2 min, and billy has **SSE push**
(`subscribeLiveEvents` → delta pull on `changed`, App.tsx:215-222) plus
focus/visibility/online triggers and a manual Retry (App.tsx:223-232).

**Latent risks billy carries**: (a) the Core-era walk is one
freeze/500 away from losing a pull (same atomic-at-end shape as tada;
self-heals on the next pull, but on a phone that next pull may not come
until the next focus); (b) the fact-walk analog doesn't exist yet, but
the moment billy pulls facts (done-rails for billy is on the roadmap)
it inherits tada's 2 s/page fact-query cost — the api-side index/cursor
work matters for billy too; (c) a permanently-stuck pending op freezes
pulls (mitigated by the failedOps surface).

**Readly** (third implementation, for the platform picture —
memogarden-readly packages/web/src/lib/offline.ts): periodic 60 s pull
timer (`PULL_INTERVAL_MS`, line 51) + **probe-before-walk** — a one-row
query per fact type compared as `{total, newestUuid}` (lines 528-537,
636-643), walk only when the probe moved; merge-only pulls (append-only
facts); BroadcastChannel `data-changed` so sibling tabs re-pull; 5 s
throttled auth re-probes. Readly's probe is the cheapest existing
anti-staleness primitive in the workspace.

## Failure-chain narratives

**Phone**: boot/wake → probe ok → lane path → outbox flush →
`sessionPull` → `replica.refresh()` → 116-page walk needs ~4.3 min of
continuous foreground → Android freezes the tab at page 19–80 → fetch
aborts → `queryPages` throws (no retry) → refresh dies → no
`applySyncPull` → UI store unchanged (post-wipe: empty) → chip 'error' →
next trigger repeats the whole thing → **12 attempts, 0 completions,
empty timeline forever**. Writes (drain) work; reads never converge.

**Desktop**: focus/reload → probe ok → lane path → walk completes (4.3
min; sometimes killed by a heartbeat-contention 500) → entity+fact rows
upserted into the replica (absent/retired rows kept) → `replica.all()`
projects the merged set → `applySyncPull(full:true)` re-applies stale zz
series onto a freshly-cleared UI store → **the UI converges to Core
except deletions, which can never arrive**. Old-bundle hours
(19:30–21:44) had the identical replica semantics; live-verified stale
on the current bundle at 22:06.

## Prioritized fix plan (minimal-reliable-sync, tada companion)

Sizes per `~/sysinfo/sharing/agent-time-norms.md` norms (S ≈ one short
session, ~15-30 tool calls; M ≈ one session, ~30-80 tool calls + test
run; L ≈ multi-session or api+client cut). Applies-to markers: [tada] /
[appkit] (shared code, billy adopts by upgrade) / [api] (platform-side).

1. **P1 — Deletion propagation in `sessionPull`** [tada] — *size S-M*.
   Compute absent-uuid sets per kind from the completed walk's answer
   (the rows are already in hand in `replica.refresh()`'s summary /
   `replica.all()` vs the walk's uuid set) and pass real
   `deletedItems`/`deletedSeries` (+ fact-row deletion in the replica
   layer: `deleteReplicaRecord` for soil_ rows absent from the fact
   answer) into `applySyncPull`, which already honors them.
   **Invariant restored**: "applied state converges to Core truth,
   including deletions" (the zz staleness breaks exactly this).
   Also fixes the appkit-replica-grows-forever leak.
2. **P2 — Per-page resilience in appkit `queryPages`** [appkit] —
   *size M*. Per-page `AbortSignal.timeout` (15 s, matching mg.ts),
   2–3 bounded retries with backoff on transient status/network classes,
   and page-level (or chunk-level) `putReplicaRecords` for facts instead
   of one end-of-walk put. **Invariant restored**: "a transient fault or
   a 33 s server stall never discards a 4-minute walk; a killed walk
   leaves durable progress". Billy's `walkType` inherits this on appkit
   adoption; billy's drain-era pull already has the apply half.
3. **P3 — Probe-before-walk + periodic timer** [tada; appkit-able] —
   *size S-M*. One-row probe per type (`count:1` query, compare
   `{total, newest uuid}` — readly's exact pattern, offline.ts:528-537)
   gates the walk; add a 60 s interval to `wireCompanionTriggers`.
   **Invariant restored**: "an idle or locked device catches up without
   user interaction, and an idle check costs one cheap query, not
   7.7 MB". This alone would have kept the desktop fresh all evening.
4. **P4 — Delta/cursor fact + entity queries** [api + appkit] — *size L
   (api-side), M (client-side stopgap)*. Preferred: a sync-cursor
   (`since` updated_at or a change-log seq) on /mg semantic queries —
   Core already keeps a change_log; billy's drain-era cursor is the
   client-side precedent. Stopgap without api work: day-bounded fact
   filters (`metadata.day >= <last-cursor-day>`) + a periodic full
   reconciliation pass. **Invariant restored**: "pull cost proportional
   to change, not to history" — the phone's 116-page walk becomes a
   handful of pages; walks finish inside a phone's foreground window.
5. **P5 — Fact-query cost** [api] — *size M*. Index or generated column
   for `metadata.source` so fact pages stop re-scanning (2.0-2.9 s → ms;
   late pages currently cost MORE than early ones). Schema change —
   memogarden-schema workflow. Benefits every /mg fact consumer (readly,
   artilab, billy's future fact pull).
6. **P6 — Entity-change SSE event** [api + appkit + apps] — *size L*.
   Extend the /mg/events vocabulary (appkit's replica.ts header names
   its absence as the v1 liveness gap) and subscribe in the shared
   adapter; billy's SSE pattern is the in-workspace precedent.
   **Invariant restored**: "server push drives convergence in seconds"
   — the terminal fix for focused-tab staleness and pointless pull
   storms.
7. **P7 — Bundle freshness nudge** [tada] — *size S*. The update banner
   exists (App.tsx:384-390); add SW `skipWaiting`+`controllerchange`→
   auto-reload for idle tabs (or a nag every N hours). **Invariant
   restored**: "a long-lived tab runs the deployed bundle" (tonight: 2h
   on pre-fix code).

Order: P1 → P2 → P3 are the minimal reliable core (correctness,
resilience, cheap freshness — all client/appkit-side, no api dependency);
P4+P5 are the api-side cost fix; P6 is the platform terminal state; P7
hygiene. Billy mapping: P1 n/a (replaceAll already deletion-correct);
P2 applies to `walkType` as-is; P3 useful (probe) though SSE covers
liveness; P4/P5/P6 are shared wins; billy's drain-era pull is already
the reference implementation for P2's apply semantics.

## Platform-convergence recommendation (short)

Three independent sync implementations now exist (tada appkit
session-lane, billy bespoke offline-store + write-lane, readly
offline.ts), each solving the same job with different subsets of the
same six primitives (cursor delta, incremental apply, deletion
reconciliation, probe, retry/backoff, push/interval triggers). billy's
drain-era pull is the best client-side design; readly's probe is the
best cheap-freshness design; tada's appkit session package is the right
shared home. Recommendation: consolidate into ONE appkit sync adapter
that composes those primitives (billy's cursor+incremental apply +
readly's probe + P2 resilience), and add exactly TWO platform
primitives server-side: a **sync-cursor on /mg queries** (change-log
seq) and an **entity-change SSE event**. With those, each app's sync
code shrinks to configuration, and the tada-class failures (unbounded
walks, atomic-at-end apply, no deletes, focus-only liveness) become
structurally impossible instead of individually patched.

## Corrections to the spec's parent-verified numbers

- "2,607 browser-UA POST /mg pages in the 21:xx hour": measured 273
  desktop + 143 phone tada-referer pages in 21:xx. The larger figure
  appears to include billy-app and harness traffic (the phone's hour-14
  583-page figure is entirely billy referer; the node-UA bursts are the
  flip-billy verify runs).
- "phone cleared site data ~20:10": the log shows that clear did not
  take as a full wipe (cookie + SW + outbox survived); a real wipe
  landed ~21:20 (SW reinstall + 401s + re-login at 21:22:02).
- The desktop tab DID pull repeatedly (5 completed/attempted walks
  21:22–22:06), but only on operator-driven focus/reload events — not
  continuously.

## Evidence index

- tada code: `packages/appkit/src/session/{replica.ts,http.ts,outbox.ts,
  limits.ts}`, `packages/web/src/lib/{session-lane.ts,companion.ts,
  session-idb.ts,sync-store.ts,sync-engine.ts,write-lane.ts,mg.ts,
  session.ts,session-triggers.ts}`, `packages/web/src/App.tsx`,
  `packages/core/src/commands/queries.ts:48-109`.
- billy code: `packages/web/src/lib/{offline-store.ts (1046-1167,
  1490-1735, 1758-1855), write-lane-webapp.ts (138-154, 711-770,
  792-880)}, replica-scheduler.ts`, `packages/web/src/App.tsx:205-244`.
- readly code: `memogarden-readly/packages/web/src/lib/offline.ts
  (27-30, 51, 528-537, 636-643)`.
- api code: `api/handlers/core.py:543-591` (include_superseded=False),
  `api/middleware/platform.py:424-459` (/-/health unauthenticated),
  `api/middleware/web_session.py` (30d stateless JWT).
- Log lines: desktop walks 21:22:48–21:27:03 / 21:44:33–21:48:51 /
  21:51:23–21:55:23 / 22:01:34–22:06:04 (116×200 each); phone bursts
  19:05–19:37, 19:55, 20:12:38–20:15:02 (61), 21:20:28–21:21:30 (46×200+
  4×401), 21:22:03–21:24:47 (62), 21:46:27–21:47:31 (31); 500 at
  22:00:34 (svc 33 s) vs error.log 22:00:02 heartbeat; SW/bundle loads
  19:30:37 (index-BLX8jt0V) vs 21:44:46+22:01 (index-BhjKdke2).
- Live: terrarium `default` tab 7 bridge content snapshot ~21:56 and
  ~22:06 — zz series rendered after completed walks on the current
  bundle.
