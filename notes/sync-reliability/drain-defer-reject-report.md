# Report: drain defer accounting — terminal reject after N repeated flushes (memogarden#35)

**Branch:** `fix/drain-defer-reject-after` @ `f504f6b` (off `main` @ `47272c2`), pushed to
`origin` (memogarden-api). Worktree `~/wt/memogarden/drain-defer`, awt-registered.
**Suite:** `1520 passed, 0 failed` — baseline 1513 + 7 new pins. Tail:

```
║ Status: PASSED                                             ║
║ Tests: 1520 passed                                         ║
║ Duration: 167.35s                                          ║
║ Test Run ID: 20261226-101945                               ║
```

Run command exactly per spec: `cd ~/wt/memogarden/drain-defer && PYTHONPATH=~/wt/memogarden/memogarden-system
./run_tests.sh --tb=no -q 2>&1 | tail -7` (output text checked, not PIPESTATUS).

## Phase 1 — what changed

All in the api repo; no schema/DDL, no `core.py`, no system-repo changes.

| File | What |
|---|---|
| `api/handlers/drain.py` | Defer ledger (module-level `_defer_ledger` dict + `_defer_ledger_lock = threading.Lock()`), `_payload_hash()`, `_defer_accounting()` funnel; one accounting pass over the fully populated `results` at the end of `handle_drain()` (both lanes). New imports: `hashlib`, `threading`, `from ..config import settings`. |
| `api/config.py` | `APISettings._apply_api_config()`: `drain_defer_reject_threshold` — TOML `[api] drain_defer_reject_threshold`, env `MEMOGARDEN_DRAIN_DEFER_REJECT_THRESHOLD` (env > TOML), default 10, fail-fast `ValueError` on non-int or < 1 at settings load. Comment pins the ≥10× margin justification + the false-reject posture (offline devices never accrue server-side counts). |
| `tests/test_drain.py` | `TestDrainDeferAccounting` (7 pins) + autouse `_isolated_defer_ledger` fixture (clears the ledger around EVERY test in the file — order never leaks). |

### Ledger design as-built

- Key: `(app_id, internal_uuid, sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"))))`
  — payload-hash keying makes folded edits (pending create absorbing an amend) start a fresh
  count, per spec.
- Value: `{"count", "first", "last", "target", "reason"}` — spec shape verbatim; ISO ts via
  `utils.isodatetime.now()`.
- In-memory, no persistence, no size cap; every mutation under the module-level
  `threading.Lock` (gunicorn gthread posture documented in the block comment). Entries deleted
  on ANY non-deferred verdict (mapped/duplicate/rejected — key computed from the record's
  internal_uuid + payload, only keyable records tracked) and on the terminal reject.
- Threshold read at accounting time from `settings.drain_defer_reject_threshold` (call-time
  attribute read — monkeypatch-friendly, the existing settings test idiom).
- Terminal verdict: `rejected` with reason `relation target never drained after repeated
  flushes: <target>`; ledger entry deleted on the reject (next flush counts from 1 — pinned).
- Observability: every counted defer logs one bounded INFO line (`drain defer <count>/<thr>:
  app=… uuid=<18 chars> target=<64> batch=…`); the terminal reject logs the FULL record
  (internal_uuid, type, op, payload JSON truncated to 2000 chars) at WARNING.

### Deviations from spec (explicit, for parent diff review)

1. **Funnel placement (deliberate).** Spec §2 said to hook where each lane turns a
   relation-resolution failure into a `deferred` result. As-built, the accounting runs ONCE
   over the fully populated `results` just before `handle_drain`'s return (a single
   `_defer_accounting` pass over `body.records`/`results`, both lanes). Reason: spec §2 also
   requires clearing on mapped/duplicate — those verdicts never pass through a failure tuple,
   so failure-site hooks alone cannot satisfy pin #3. The funnel gives every verdict exactly
   one accounting event. Net behavior identical to the spec's intent; the three failure sites
   themselves are untouched.
2. **Target recovery from the pinned reason prefix.** The ledger's `target` is derived by
   stripping the `relation target not yet drained: ` prefix from the deferred reason (that
   f-string is the ONLY deferred producer in both lanes — `drain.py:502`/`:911`, both now
   shifted). The resolver's `(None, (status, reason))` signature is untouched (spec
   out-of-scope: no `_resolve_relation_target` semantics change). Non-matching reasons fall
   back to the full reason string — no crash on future reason drift.
3. **Extra pin beyond the spec's 8:** `test_live_end_to_end_pin_small_threshold` also asserts
   the new reason carries NONE of the client's dead-letter family needles (`unknown internal
   uuid` / `unknown global uuid` / `unknown global relation target` / `ambiguous`) — pinning
   spec §2's "generic chip copy, no client deploy" constraint server-side.

No other deviations. Spec §5's 8 pins map to tests as: 1+2 → `test_defers_below_default_
threshold_rejects_at_it` (default threshold 10 exercised end-to-end), 3 →
`test_mapped_verdict_clears_ledger`, 4 → `test_payload_change_resets_count`, 5 →
`test_different_records_never_cross_count`, 6 → `test_threshold_env_overridable` (APISettings
+ monkeypatch.setenv idiom, TOML + env + fail-fast cases), 7 →
`test_fact_lane_participates_in_same_accounting`, 8 → the autouse `_isolated_defer_ledger`
fixture. All hermetic (mocked Flask test client, in-memory DB, no live server).

## Phase 2 — tada client: **RED → teardown implemented**

**Verdict: RED** (the spec's GREEN exit did not hold). Evidence: the verification pin
(`packages/web/test/write-lane.test.ts`, "a discarded rejected CREATE leaves no ghost draft
in the AFLOAT projection") failed exactly at the teardown assertion on unmodified `main`
(`8b19de2`): after `triggerFlush()` (drain rejects with the NEW reason string → dead-letter
chip, generic copy) + `discardDeadLetters()`, `localStore.memory.getItem(draftUid)` still
returned the draft and the AFLOAT list still projected it.

Root cause (two stores, both keep the draft forever):

- The flush's key-space feedback runs for mapped/duplicate ONLY — rejected effects never
  converge or delete their optimistic row.
- Pull walks NEVER delete optimistic rows — "client-minted uuids … are never deletion
  candidates" (`replica.ts` deletion reconciliation). A client-uid row is absent from Core,
  so no `vanished` drop ever names it.

**Teardown as-built (tada branch `fix/defer-reject-teardown` @ `8288510`, pushed to origin;
worktree `~/.wt/tada/defer-reject-teardown`, awt-registered):**

| File | What |
|---|---|
| `packages/appkit/src/session/outbox.ts` | `discardRejected()`: entity-create letters delete the SESSION-storage optimistic row (key = record.internal_uuid, guarded by `row.client_ref === key` so a re-keyed/global row is never deleted); touched keys fire `onReplicaChange(keys, 'feedback')`. |
| `packages/web/src/lib/sync-store.ts` | `LocalStoreSingleton.discardDraftItems(uids)`: deletes the draft from the TADA replica (memory items AND series templates — an add-with-rrule mints a Recurrence draft), `idbDeleteItems`/`idbDeleteSeries`, emits; returns whether anything was deleted. |
| `packages/web/src/lib/session-lane.ts` | `discardDeadLetters()`: collects rejected entity-create internal_uuids BEFORE the journal retire, calls `outbox.discardRejected()`, then `localStore.discardDraftItems(...)` + `invalidateReadQueries()` on change (the pull paths' invalidation posture). |
| `packages/web/test/write-lane.test.ts` | The ghost pin: reject with the new reason → generic chip copy → discard → draft gone from memory AND from the AFLOAT projection (`queryLocal('list', {floating:true})`). |

The chip's inform-once window is preserved: the ghost lingers at most until the retire
(15 s on the auto path). Suites after the teardown: **web 541 passed** (540 baseline + 1 new
pin), **appkit 154 passed** — zero failures, run via `npm test -w @tada/web` /
`-w @memogarden/appkit` (fresh-worktree note: `node scripts/ensure-built.mjs` + a
`npm run build -w @tada/web` are needed once for the M5 sw-hash pin; environment, not code).

### Parked (flagged, NOT done — out of spec scope)

- **Fact-pair rejected letters keep their optimistic Event/Note rows** — their projection is
  the done-rails wireframe, not the AFLOAT frame; a ghost done-rail is conceivable. Parked in
  #35 alongside the client reason-map extension.
- **Entity-edit rejected letters** need no teardown: the optimistic merge landed on a REAL
  global row that the next full walk re-converges. (Observation: a delta-only pull would not
  repair that row — pre-existing posture, untouched.)

## Discipline

- No deploy / restart / merge — the parent owns all three. Live api untouched (reads + `gh`
  only). No deletions outside own scratch; explicit `git add` paths only; kills: none needed.
- awt claims heartbeated (~20 min cadence) on both worktrees.
- Branches PUSHED (per the standing commit+push agreement; merges/deploy remain the parent's):
  - `memogarden-api` `fix/drain-defer-reject-after` @ `f504f6b`
  - `tada` `fix/defer-reject-teardown` @ `8288510` (worktree `~/.wt/tada/defer-reject-teardown`
    still registered — parent may want it alive for the diff review; deregister+remove on
    request, or via the sweep flow)
