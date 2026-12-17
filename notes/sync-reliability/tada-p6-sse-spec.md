# tada lane spec — P6 entity-change SSE (Slice E)

Status: PLANNED 2026-12-17. **Spawn GATE (operator directive): do not
start until the `chore/retire-cli` worktree (`~/.wt/tada/retire-cli`)
is deregistered** — verify with `awt list` first; if still active,
abort and report. Size L [api + appkit + tada web].

## Design — push-as-trigger (pinned)

- The SSE event is a NOTIFICATION, not a data channel: the payload
  names what changed (entity/fact type + uuid + change-log seq where
  cheap); the client REACTION is its existing delta tick, run
  immediately. Actual data keeps flowing through the proven delta lane
  (`since_seq` → apply → cursor-after-completed-apply). No payload
  consistency questions, no second apply path.
- Server: extend the `/mg/events` vocabulary (`api/events.py`
  EVENT_TYPES is an immutable closed frozenset — a durable invariant;
  extending it is a deliberate, tested change). Wire emission from the
  existing change-log write points (the same source the delta
  `next_seq` reads).
- appkit: the subscription lives in the shared session package
  (`packages/appkit/src/session/*`) so billy inherits it by upgrade
  later; tada web (`session-lane.ts` / companion triggers) wires
  event → immediate delta tick.
- Liveness posture: SSE push replaces the 60s interval's URGENCY, not
  the interval itself — the interval stays as fallback (missed events,
  suspended tabs, backgrounded devices). Coalesce: an event-triggered
  tick and an interval tick must not storm — one in-flight tick; an
  event arriving mid-tick is a no-op (the running tick's own delta
  pass covers it).
- Auth: `/mg/events`' existing auth model governs (survey it). An
  event carries no row data beyond type/uuid/seq — the tick then runs
  the app's own scoped queries, so scope visibility is never bypassed.

## Invariants (each tested)

1. Event received ⇒ one coalesced delta tick (N events in a burst ⇒
   one tick; no tick storm).
2. Missed events (stream down) ⇒ the interval path still converges
   (kill the stream mid-test; the next interval tick converges).
3. No auth downgrade: the stream requires the same auth as today;
   events never bypass scope visibility.
4. Delta invariants from `tada-p4-delta-report.md` hold unchanged —
   this slice touches TRIGGERS, not apply semantics.
5. Build-stamp walk invalidation (`662359f`) interplay unchanged.

## Baselines + verification

- Suites: appkit 140 / web 533 / api current-at-start (the audit lane
  may land first — rebase cleanly or sequence after it).
- E2E: change an entity server-side ⇒ the tada tab converges in
  seconds WITHOUT waiting for its 60s tick (the P6 invariant: "server
  push drives convergence in seconds").
- Deploy: bundle via `npm run build:webapp -w @tada/web && node
  scripts/package-app.mjs` → platform apps dir; api restart is
  operator-authorized (parent handles). Do NOT deploy or restart
  yourself.

## Process (binds the executing subagent)

- GATE CHECK FIRST: `awt list` must NOT show `~/.wt/tada/retire-cli`
  as active. Then register a worktree: `awt register --path <wt>
  --task "tada P6 entity-change SSE" --agent zcode`. Suggested path
  `~/.wt/tada/entity-change-sse`; branch off current tada main, named
  per repo convention (suggestion: `feat/entity-change-sse`).
- Shell discipline (your Bash is NOT covered by the parent's
  bash-guard): kill/pkill in their OWN invocation only; verify kills in
  a SEPARATE follow-up command with `ps -eo pid,cmd |
  grep "[p]attern"`; recursive deletes use ABSOLUTE literal paths;
  never end a compound command inside a directory a later step deletes.
- Reading first: `notes/sync-reliability/tada-p4-delta-report.md`
  (session-lane.ts is delta-era: delta-as-probe, `bypass_semantic_api`
  on ALL replica reads), the `replica.ts` header naming this gap,
  `tada-sync-investigation.md` §P6.
- Commit AND push the branch; `awt heartbeat --path <wt>` on long runs.
- Report: `~/scratch/specs/tada-p6-sse-report.md` (survey, design
  notes, commit hashes, suite numbers, open follow-ups). Do not merge
  to main; the parent reviews the diff.

## Out of scope

- billy / readly / artilab / missy wiring (inherit later), the appkit
  consolidation refactor (deferred by ruling), the audit lane, schema
  changes.
