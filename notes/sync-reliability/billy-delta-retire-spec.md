# billy lane spec — delta lane + drain retire effect (in-place port)

Ratified 2026-12-17 (operator AUQ): **in-place port — pattern-note R2
stands** ("adapt in place; do not import the other app's modules"); the
full appkit consolidation is DEFERRED to a deliberate later refactor
(see the §6 ruling amendment in
`notes/sync-reliability/progressive-hydration-pattern.md`). Lane: billy
repo worktree ONLY — no tada/appkit changes, no api changes. The api
surface this port needs is ALREADY LIVE: `since_seq`/`vanished`/
`next_seq` from slice C, drain retire effect + create-side adopt from
the lane-completion slice (api `54a2a7d`).

## Entry reading (before designing)

1. `notes/sync-reliability/tada-p4-delta-spec.md` — the ratified delta
   design; read fully.
2. `notes/sync-reliability/tada-p4-delta-report.md` — as-built gotchas
   (delta-as-probe, quiet fast path, valve, epoch reset). tada's
   session-lane is delta-era; port the SEMANTICS, never the code.
3. `notes/sync-reliability/progressive-hydration-pattern.md` — §4
   (when the delta lane is warranted; billy's starting posture) + §3
   (the three invariants, each had a real bug once).
4. Billy as-is: `packages/web/src/lib/{offline-store.ts,
   write-lane-webapp.ts, offline-db.ts}`, `replica-scheduler.ts`; the
   drain-era cursor precedent (skippedAny bookkeeping, withheld-row
   cursor hold-back) lives in `offline-store.ts:1490–1735`.

## Scope — port into billy's existing structure

1. **Delta lane**: billy's probe (`{total, newestUuid}` per type) gains
   a change-EXTRACTION path: `since_seq` cursor on entity+fact queries
   → apply `{upserts, vanished drops}` → advance the stored cursor
   stamp ONLY after a COMPLETED apply. Quiet tick = cheap fast-path
   probe; changed tick applies the delta. Goal: pull cost ∝ change,
   not history.
2. **Drain retire effect**: billy's drain client handles the api's
   `retire` vocabulary — done/voided transactions and ended series
   convert per Core grammar (retire = tombstone + supersede; "done
   stays done"). Billy's create-side native-uid adopt re-keying already
   landed (`5fb16d6`) — verify it composes with retire; do not rebuild.
3. **Reject mapping**: drain rejects map by FAMILY (dead-target /
   ambiguous / invalid / unknown), never exact strings — drain.py's
   reject vocabulary grew with `retire`. Rejected = terminal dead
   letter (no retry; inform once in plain language, auto-retire);
   transport-class failures stay pending with backoff (the tada
   dead-letter chip semantics). Chip copy stays the ruled plain
   `syncing … (N/M)` form (billy v0.1.2 already ships it — no jargon
   regressions).

## Invariants (each must have a test)

1. Cursor/stamp advances only after a COMPLETED apply; a killed apply
   re-runs cleanly (no partial cursor advance).
2. Vanished drops never remove rows withheld for pending outbox ops; a
   partial pull writes NO stamp.
3. Build/semantics invalidation: on a client-semantics deploy billy
   forces ONE full re-projection before deltas resume (tada's
   build-stamp lesson `662359f` — deltas cannot run across a semantics
   change). Survey billy's update-watch machinery and adapt; pin the
   INVARIANT, not tada's mechanism.
4. Probe-skip stays: a quiet tick costs the cheap fast path, never a
   walk (assert on the fetch mock).
5. Outbox withholding wins over every delta apply (an in-flight local
   edit is never clobbered by its own echoed delta row).

## Process (binds the executing subagent)

- Register a worktree FIRST: `awt register --path <wt> --task "billy
  delta lane + drain retire port" --agent zcode`. Suggested path
  `~/.wt/billy/delta-retire`; branch off billy main `3a6e9c7`, named
  per repo convention (suggestion: `feat/delta-retire-port`).
- Shell discipline (your Bash is NOT covered by the parent's
  bash-guard): kill/pkill in their OWN invocation only; verify kills in
  a SEPARATE follow-up command with `ps -eo pid,cmd |
  grep "[p]attern"`; recursive deletes use ABSOLUTE literal paths;
  never end a compound command inside a directory a later step deletes.
- Tests: survey billy's runner (`package.json` scripts; npm audit
  crashes → `--no-audit`). Suite green + the new invariant tests.
- E2E repro hygiene: the Playwright MCP persistent profile does NOT
  clear IDB on `browser.close()` — repro tabs inherit prior session
  stores (useful for exact-state repro, misleading for fresh-state;
  use an isolated context for fresh-state).
- Commit AND push the branch; `awt heartbeat --path <wt>` on long runs.
- Report: `~/scratch/specs/billy-delta-retire-report.md` (design
  deltas from the tada reference and why, what landed, commit hashes,
  suite numbers, open follow-ups). Do not merge to main; the parent
  reviews the diff.

## Deploy + verification gates (parent handles)

- System-behavior change ⇒ merge only after tests + a live check; the
  build/deploy to the platform apps dir and the operator's device
  confirmation happen after parent review. Do NOT deploy yourself.

## Out of scope

- appkit extraction / shared package (deferred by ruling), SSE
  subscription (rides the later consolidation or a separate slice),
  tada repo changes, api changes, §6-desktop-cache concerns.
