# REPORT — slice C (P4 delta walks) built + deployed + live-verified 2026-12-17

Both halves built by fresh-context subagents, parent hunk-by-hunk reviewed
both diffs, re-ran all suites, FF-merged (the client branch rebased onto
`91e4e03` first), deployed, and E2E-verified on prod. Operator rulings
encoded in the spec (`tada-p4-delta-spec.md`, RATIFIED markers): tombstone
semantics + valve, probe-v2 with three pinned conditions, freeze lift.

## Shipped state

- **api main `b719f17`** (deployed + live-verified 2026-12-17 ~10:10):
  `since_seq` on QueryRequest; delta responses carry `vanished`
  (filter-scoped: change-range uuids whose row is not live, same SG-10
  visibility posture as results; hard-deletes ride ungated — safe no-ops)
  + `next_seq` (watermark read FIRST at query time); §6(a) empty-range
  fast path (watermark ≤ cursor → one MAX query, no item/entity touch,
  SQL-level asserted); legacy pulls omit both fields (byte-compat,
  live-verified); F fold-in: fact rows carry `relations`
  (`[{relation_type, target}]`, one batched query per page over
  idx_sysrel_source, both endpoint spellings absorbed, prefixed targets).
  Suite 1446 (+21 planner/delta tests). Entity branch stays on the
  param-path form (documented follow-up).
- **tada main `f28ae11`** (`5fabd9a` + `706f5d6` + `f28ae11`, rebased onto
  `91e4e03` before merge): appkit delta machinery (`refreshDelta`,
  `probeDelta`, `seqCursors` sentinel harvest, `queryDeltaPages`,
  `DeltaValveTripped` valve at >half stamped live totals → full-walk
  fallback that harvests cursors FIRST, prefix-guarded vanished → replica
  deletes), `bypass_semantic_api: true` on every replica read (the
  audit-on-read collision: with_audit writes Action/ActionResult facts
  AFTER the response's next_seq read — unaudited pulls would seed the
  change_log rows their own cursor skips past; ~2k audit facts/hr of read
  noise avoided), P3 probe retained ONLY as the legacy-api fallback gate,
  sessionPull delta-as-probe flow (quiet tick = 2 fast-path queries →
  stamp advance, condition b; changed planes fuse the probe answer as the
  pull's first page), delta day-projection from the replica's converged
  journal (NOT the accumulated delta set — the shared-day wipe defect the
  agent caught in self-review), chip "syncing N changes" for deltas.
  Suites: appkit 133 (+10) / web 502 (+10), parent re-ran (and again
  post-rebase: web 509 incl. kind-filter's 7).

## E2E on prod (throttled phone-context Playwright, fresh minted session)

1. Cold boot → P3 gate → sentinel harvest → full walk → chip
   "hydrating 1713 days · 7000/11393" → converged 11,393/11,393, chip
   cleared. AFLOAT 66 with the repaired floats GONE (done at 09:47 on the
   rail, absent from AFLOAT — the resurrection repair holds under the new
   code).
2. Quiet delta ticks: no chip, no walk, no apply (fast-path stamp
   advance).
3. **Bypass proven in prod**: 223 POST /mg in the walk window vs 93 audit
   rows (operator-device probe noise only; an unbypassed walk alone would
   write ~120). The operator's devices pick this up on their next reload.
4. **Notes render on rails — first time ever** (F fold-in): the 2026-12-15
   entry "Collate attendance numbers for NYE BBQ" carries its note
   ("31 Dec NYE BBQ / 干妈 ✅ / 二姨 ✅ (Anna ✅, Albert ❌, 4 pax total)…")
   via the new `relations` idiom, behind the existing notes disclosure.
   Pre-C this linkage was doubly dead (lane notes link via
   metadata.task_source_id, importer notes via system_relation — the
   /mg response carried neither).

## Incidents during the build

1. **Data-loss-class (agent self-caught, fixed pre-commit)**: delta-mode
   day projection from the walk-scoped accumulated set would have wiped
   untouched entries on shared days — fixed by projecting from the
   replica's current journal diffed against the UI store.
2. **Divergence window (agent self-caught, fixed pre-commit)**: epoch
   pre-stamping — fixed by clearing the cursor to `{}` (nothing that
   reads as caught-up survives a kill).
3. Parent incidents this session (recorded in the ABD report + memory):
   the corrupted slice-D dispatch prompt (spec-to-file SOP), and the
   sysinfo `git add -A` sweep (amended; swept TODO.md edits recovered
   from the reflog).

## Follow-ups (tracked)

- api: entity-branch + unquoted-literal index engagement; `since_seq`
  entity-plane audit is audit-free (entity change_log untouched by
  audits) — no action.
- tada: **lane-completion fix slice** (spec staged:
  `tada-lane-completion-fix-spec.md`) — retire effect + source_status +
  freeze lift + create-side adopt follow-up; NOW UNBLOCKED (C landed).
- Operator: device reloads pick up delta sync + bypass + notes-on-rails;
  cf-teardown token rotation/disposal.

## ADDENDUM (parent-verified 2026-12-17 evening, found via the billy port)

**DEFECT in shipped tada — the entity-plane delta probe is first-type
filtered.** `appkit/src/session/replica.ts:650` (and the sentinel
harvest `:690`) probe with `type: this.entityTypes[0]` — a change to
ONLY a non-first entity type (e.g. a Recurrence-only amend: the new
series-end `source_status:'ended'` stamp) reads as QUIET on the entity
plane, the cursor stamps PAST it, and the device never delta-converges
it until something forces a full walk (build deploy / heritage / valve /
epoch). Probe-mismatch full walks still catch total/newestUuid changes
(new + retired series heal that way), so the user-visible class =
in-place amends to non-first types go stale till the next full walk —
resurrection-class UX (an ended series stays claimable on other
devices). New/retired rows still converge via the {total, newestUuid}
walk probe. Found by the billy lane (its per-TYPE probes are the fix
shape); verified parent-side against tada main. **Fix slice candidate
(size S-M): per-type delta probes in appkit (the billy design delta #1),
or widen the probe query to the plane's full type set — either removes
the blind spot; pair with a test: Recurrence-only change ⇒ entity-plane
delta tick fires.** The P6 SSE lane (in flight) does NOT cover this —
its scope is triggers; do not absorb the fix there silently.
