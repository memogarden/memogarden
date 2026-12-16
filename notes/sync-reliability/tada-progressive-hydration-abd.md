# REPORT — tada companion slices A+B (UX-P8 progressive hydration + mobile triggers) and D (P5 fact-query index), built + deployed + live-verified 2026-12-16 night

Session: parent-orchestrated, both slices built by fresh-context subagents in
awt worktrees; parent hunk-by-hunk reviewed every diff, re-ran both suites,
merged FF with head re-checks, deployed, and live-verified on prod. Ground
truth: `tada-sync-investigation.md` (P1-P7 plan) + `tada-companion-sync.md`
(UX-P8 directive, operator verbatim).

## Shipped state

- **tada main `20cb496`** (`470a7fd` slice A + `20cb496` slice B), pushed;
  webapp dist built in the worktree, packaged (`scripts/package-app.mjs`),
  and swapped into `~/.local/share/memogarden/apps/tada/dist-webapp`
  (bundle `index-9ephevVa.js`; live-verified via the edge; old dist removed
  after verification). No api reload needed (manifest byte-identical; dist
  served per-request).
- **api main `d8c03ec`** (slice D), pushed, `memogarden.service` restarted —
  boot converged the two new indexes onto prod soil.db (verified in
  sqlite_master). Schema flow landed: root `318492d` → schemas repo `b005074`
  (subtree push rejected non-FF per the 12-11 gotcha; repaired per the
  memogarden-schema skill step-7 recipe in a throwaway clone) → system
  submodule pin `d9f3577`.

## Slice A — progressive hydration (as built)

- appkit `refresh({ onChunk })` (backward compatible; bare callers
  unchanged): entity chunks emitted after each type's storage put, fact
  chunks after each `factPersistPages` flush + the final remainder — every
  record durable at emission. A throwing consumer is counted into
  `summary.chunkApplyErrors` and never fails the walk. A joiner on an
  in-flight walk rides bare (documented).
- `sessionPull` passes an `onChunk`: entity chunks project + apply
  additively (`applySyncPull(full:false)`); fact chunks accumulate, re-run
  `snapshotsFromFacts(accumulated)`, and apply only days whose entries-JSON
  signature changed (whole-day replace semantics stay monotone across chunk
  boundaries; signatures commit only AFTER the apply resolves). The walk-end
  full apply + deletions + probe stamping is unchanged. `walkProgress`
  (phase / factsApplied / factsTotal / daysHydrated) rides the store's
  external snapshot; cleared in a `finally` (applied days persist on a
  killed walk — no stamp, next tick re-walks and converges).
- Chip: `SyncStatusChip` renders `hydrating N days · a/b` above every other
  state while a walk applies.
- Ordering needed NO api change: facts already come `realized_at DESC`
  (soil.py) and entities `created_at DESC`; importer-era facts carry
  realized_at = import date, so today + lane-era days land in the first
  chunks and the deep backfill trails — the operator's "current day first"
  directive, satisfied.

## Slice B — mobile-aware triggers (as built)

- sw.js wake lanes: `periodicsync` ('tada-pull') + `sync` ('tada-flush') →
  postMessage `{ tada: 'pull' | 'flush' }` to all window clients. The
  worker itself holds no credentials and no IDB — it only wakes the page.
- Page lane: SW message listener routes to `pullCompanion({reason:
  'background-sync'})` / `flushSessionLane`; unknown payloads ignored.
- `pullCompanion({ reason })`: ONLY the 60 s 'interval' tick is gated
  (saveData / 2g / slow-2g / battery <0.2 discharging → silent zero-fetch
  skip; absent APIs never gate). Boot/focus/sign-in/background-sync/manual
  pull ungated. `registerBackgroundSync` (attempt-never-throw): periodic
  'tada-pull' only standalone-display + API-present (minInterval 12 h);
  one-off 'tada-flush' wherever `registration.sync` exists.

## Slice D — P5 fact-query index (as built)

- Root cause (verified): the api built `json_extract(metadata, ?)` with the
  PATH as a bound parameter — SQLite can never match an expression index to
  a param; prod plan was `SCAN item USING INDEX idx_item_realized` over
  392k rows per page.
- Fix: inline the VALIDATED path literal (regex-guarded charset, each
  segment double-quoted — injection-safe; VALUES stay bound) +
  `idx_item_metadata_source` / `idx_item_metadata_day` partial expression
  indexes (`WHERE superseded_by IS NULL`, the verbatim term the query
  carries). Byte-exactness is load-bearing and test-pinned.
- Entity branch (`system/core/entity.py query_with_filters`) left on the
  param-path form (entity pages cost 0.03-0.05 s; documented follow-up).
  Same for unquoted-literal SQL in `system/soil/database.py
  find_fact_by_source_key` (`'$.source'` bytes ≠ `'$."source"'`) and other
  api literal-path queries (`operator.py`, `documents.py`) — follow-up
  slice if they ever hurt.

## Verification

| check | result |
|---|---|
| tada suite (worktree, parent re-run) | web 492 (+13), appkit 123 (+3), core/adapters/electron/template all green; build exit 0 |
| api suite (worktree, parent re-run) | **1425 passed** (1422 + 3 planner tests), 3:01 |
| Clone index builds (6.86 GB item-only prod clone) | source 3.45 s, day 3.01 s (clone deleted after) |
| Prod convergence | both indexes in sqlite_master after restart; service active; /-/health ok |
| Live page timing (POST /mg, agent key) | page 1 **0.31 s**; offsets 2000/6000/11000: 0.29 / 0.33 / 0.31 s — FLAT (was 2.0-2.9 s growing with depth). Full walk ~4.3 min → **~35 s** |
| Live progressive UX (throttled phone-context Playwright repro against prod) | chip "hydrating 0 days · 0/11390" with TODAY's tasks + AFLOAT rendered from entity chunks within seconds; days populated newest-first per chunk (2000 → 4000 → … → 11390/11390); chip cleared at walk end; converged render (2,343 days) |
| Live probe-skip (reload after convergence) | instant render from IDB cache, NO walk, no chip (3 one-row probes) |
| Killed-walk invariant | suite-pinned ("a walk killed mid-fact-journal keeps the already-applied days on screen…"): 1,100-fact fixture, kill at page 11 on every retry attempt → applied days render, stamp unset, next pull converges |

Regression test names: appkit `replica-chunks.test.ts` (3), web
`session-pull-progressive.test.tsx` (5), web `companion-triggers.test.ts`
(8), api `TestFactQueryPlannerIndexes` (3 — byte-exact literal + EXPLAIN
SEARCH for source and day, param-form negative, index-independence).

## Phone outlook

P1-P3 were already deployed; the phone still could not finish 116 pages in
a foreground window. With D's flat ~0.3 s pages the walk costs ~35 s of
queries — inside the window — and A's progressive apply means even a killed
attempt leaves every already-fetched day on screen. The phone converges
without P4; P4 (delta walks) remains the cost-proportionality fix (pull
cost ∝ change, not history).

## Incidents / process notes

- **Generation-integrity (parent, self-caught)**: the first slice-D dispatch
  prompt corrupted mid-generation (garbled tokens, mid-sentence wobble).
  The agent was stopped before touching anything (worktree verified clean);
  the spec was re-written to a FILE, read back, and re-dispatched via a
  short prompt. No damage. Parent generation kept minimal afterward
  (file-based specs + verified writes).
- Subagent self-caught defects (both fixed + retested before their commits):
  A's day-signature committed before its apply (reordered); A's killed-walk
  test kill was silently ridden over by attempt 2 (kills every attempt now).
- Repro artifacts cleaned: short-TTL session JWT deleted, item clone
  deleted, dist-webapp.prev removed, repro browser closed.

## Next (staged)

- **C (P4 delta walks)** — spec staged: `tada-p4-delta-spec.md` (same dir).
  Include the F fold-in (fact-response relations for the notes ride-along).
- **E (P6 entity-change SSE)** — the terminal liveness fix; after C.
- Follow-ups (small, unparked): entity-branch + unquoted-literal index
  engagement; tada 5 zz-series-era probe blind spot is closed by P4's
  cursor (in-place amends become visible).
