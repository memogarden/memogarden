# REPORT — tada companion done-rails fix (post-flip facts rendering)

Worktree `/home/kureshii/.wt/tada/companion-facts`, branch
`fix/companion-done-rails`, commit **`3900104`** on top of `1d9a812`.
NOT pushed / merged / deployed; nothing in `~/ngjunsiang/tada` was
built, tested, or restarted (build trap honored — all builds/tests ran
in the worktree only). Live api read-access used the agent key
(`agents.d/js-xiaomi-zcode`, read-only `POST /mg` queries, per
docs/agents.md lane rules).

## The broken seam (with the evidence that found it)

The spec's four seams were each verified against the live wire and a
real-seam repro — **all four are code-correct**. The actual break is the
unnamed fifth seam between the write lane and the viewer fallback:

**`packages/web/src/lib/companion.ts` — `loadOnce()`'s full replace
carried `snapshots: []`.** Post-flip, `pullCompanion()` routes to the
5.1b viewer pull whenever the flip probe does not yield `true` — and at
cold boot the previous verdict is `false`, so a probe that dies (a phone
tab frozen mid-fetch aborts the very first `/-/health` fetch →
`refreshWriteLaneFlag`'s catch keeps the previous verdict) lands in the
viewer pull, whose full replace **erased the lane's projected snapshot
rails while items kept flowing**. That made the empty rails permanent:
the operator's phone showed AFLOAT 67 with empty past days forever.

Evidence chain (all reproduced/observed on this machine):

1. **Real-seam repro (pre-fix, passes)**: mock `/mg` pages carrying
   importer-shaped facts (the `tada_importer/translate.py` shape as
   `memogarden-api/api/handlers/soil.py::_row_to_fact_response` returns
   it — `uuid: soil_…`, `type: 'Event'`,
   `metadata: {source:'tada', day, status, resolved_at, scopes}`,
   `data: {source_id, title, kind, start_at?…}`) through the REAL
   walker (`queryPages → rowToRecord`) → `sessionPull()` →
   `applySyncPull` → `queryLocal('list', {day})` returns the done rows.
   Seams 1–4 confirmed: walker rows carry `type:'Event'` + metadata
   (appkit `replica.ts::rowToRecord`), the walk queries
   `{op:'query', target_type:'fact', filters:{'metadata.source':'tada'}}`
   (Events AND Notes), `applySyncPull` passes snapshots through
   `SnapshotSchema` into memory + IDB, and `dayView`
   (`packages/core/src/commands/queries.ts:65-66`) reads
   `store.getSnapshot(day)`. The same query run LIVE against
   `127.0.0.1:8600` returned 11,389 canonical tada facts (spot checks
   of today's lane-minted and Dec-08 importer-era facts match the mock
   shape exactly).
2. **Deployed-bundle browser harness** (deployed
   `~/.local/share/memogarden/apps/tada/dist-webapp`, served at
   `/apps/tada/` against a mock platform wire): the SHIPPED artifact
   renders done rails perfectly on a clean profile through the flip
   (50-row past days) — the pipeline and wire are not the break.
3. **The wipe, reproduced**: same harness, same bundle — viewer era
   first, then the flip, then a reload where the probe yields no flag:
   items land (3), snapshots 0, rails empty, and the tada-session
   replica untouched. Exactly the phone's surface.
4. **The live access log** (`~/.local/state/memogarden/logs/access.log`,
   phone = Android Chrome 159 @ `mg.ngjunsiang.me/apps/tada/`): health
   probes 200 with the flag ✓; full fact walks complete sometimes
   (~113–131 `POST /mg` bursts at 14:16, 17:23); **since ~19:05 every
   walk dies mid-way** (113 → 34 → 16 → 9 → 50 pages — Android freezes
   the tab mid-fetch), so no sessionPull ever completed again to
   rebuild what a wiped boot destroyed. Facts stay in the tada-session
   replica (the walker persists them inside `refresh()`), items stay in
   the offline replica — AFLOAT 67, rails empty, exactly the reported
   state. A `POST /mg/drain` from the phone at 20:13:29 (200) shows the
   write lane itself works.

Secondary, same symptom family (proven in the same harness): a
**store-less `tada-session` v1 database bricks the lane** — any bare
versionless `indexedDB.open('tada-session')` (an inspector/devtools
peek, or an interrupted upgrade on a mobile engine) creates the db with
zero stores; a versioned re-open fires no upgrade, every transaction
throws `One of the specified object stores was not found`, and the lane
dies with that chip error while the viewer keeps refreshing items —
AFLOAT 67 + empty rails again. Reproduced live in the harness (the
error surfaced on the sync chip).

## The fix (commit `3900104`, 3 changes)

1. **`packages/web/src/lib/companion.ts:70` (THE break)** — `loadOnce`
   carries the existing snapshot days through its full replace
   (`snapshots: [...localStore.memory.snapshots.values()]`). The viewer
   still authors none; pre-flip `memory.snapshots` is empty so the
   payload is byte-identical to the old one (the 5.1b viewer path is
   unchanged where it matters); post-flip a viewer pull can no longer
   destroy what the lane pulled. Header comment updated to match.
2. **`packages/web/src/lib/session-idb.ts:54-80`** — `openDatabase`
   detects the store-less db at the current version and rebuilds the
   schema once (close → bounded `deleteDatabase` (1 s net) → reopen);
   otherwise it returns the healthy db untouched. The lane can no
   longer be permanently bricked by an inspector bare-open or a mobile
   interrupted upgrade.
3. **`packages/appkit/package.json:18-21` + `packages/web/src/lib/session-triggers.ts:31`**
   — new `./triggers` exports subpath (the pure trigger-verb module,
   zero imports) instead of the root import. The root index dragged
   `canonical-json.js`'s `node:crypto` into the browser graph, breaking
   BOTH web builds since 91a2041 (`"createHash" is not exported by
   "__vite-browser-external"`) — pre-existing on main at 1d9a812, and
   the fix was undeployable without it. Same browser-clean-lane pattern
   as `./session`.

## Tests

**`packages/web/test/session-pull-rails.test.ts` (NEW, the required
real-seam regression)** — hydrates a `CoreReplicaClient` from mock /mg
pages carrying importer-shaped facts (metadata.day/status/resolved_at +
data.source_id/title, exactly the live shape) and asserts:
(a) `applySyncPull` received non-empty snapshots (memory days);
(b) `queryLocal('list', {day})` returns the done rows;
(c) **the wipe survival**: after the lane pull, a viewer pull driven
through `pullCompanion()` with a probe that dies (`TypeError: Failed to
fetch` — the freeze shape) and entity-only /mg answers leaves the rails
intact (2 entries still on the day, `done.length === 2`), while also
asserting the viewer never walks facts (`target_type` absent).
**Verified to FAIL on the pre-fix companion.ts** (stash/pop check) and
pass with the fix.

`packages/web/test/session-idb.test.ts` — new case: a store-less v1
`tada-session` (bare versionless open) self-heals on first driver use;
stores `['meta','outbox','replica']` exist afterwards and a replica row
round-trips.

Why the earlier 5.1c tests did not catch it: `write-lane.test.ts`'s
`snapshotsFromFacts` cases hand-build `ReplicaRecord`s (never the
walker) and its pull-routing cases feed empty query answers — the
walker→projection seam and the viewer-after-lane interplay were both
unexercised.

## Suite counts (all green, worktree only)

- `npm run build`: exit 0, all packages (web builds work again).
- `npm test` chain: core **90**, adapters **82**, appkit **114**,
  electron-shell-template **46**, electron **104** (ℹ pass, 0 fail
  each) — and `@tada/web`: **34 files, 475 tests passed** (main had
  472 web tests at HEAD; +3 new). Not pushed/merged/deployed.

## Notes / follow-ups (not done here — scope)

- The fact walk is unbounded (all tada facts, ~114 pages ≈ 6.5 MB every
  pull, ~3 s/page on the phone). A per-page transient retry in appkit's
  `queryPages` (and/or a day-bounded or cursor-based fact query) would
  stop the mid-walk deaths that keep the phone from rebuilding rails
  for hours; left out to keep this fix at the proven seam.
- The viewer pull after an operator un-flips now preserves the last
  lane rails (frozen view) rather than rendering empty — the contract
  "viewer renders no rails in v1" is only truly honored pre-flip; the
  trade-off is deliberate and documented in the code comment.
- Note facts' `contained_by` linkage reads `data.relations`, which the
  /mg fact query response does not carry (soil.py's response builders
  omit relations) — the notes ride-along is dead code on pulled data
  today; harmless, but the wireframe's notes will need an api response
  field or a query-side relation expansion.
- Harness artifacts (scratch, disposable): `/tmp/tada-rails-repro/`,
  `/tmp/tada-rails-fixed/` (mock platform servers + bundle copies);
  harness servers stopped, harness browser tabs closed.
