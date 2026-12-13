# Readly webapp-mode pilot — code-quality review (2026-12-13, read-only subagent)

Verdict: **SHIP AFTER P1–P2 FIXES**. Evidence: 130/130 web tests pass at
`2e7b056`; findings verified against full file contents. Full detail in the
session log; disposition below is the parent's.

## Findings + parent disposition

- **P1 #1** interrupted top-up walk leaves absorbed rows memory-only; the
  retry skips them as known and stamps the probe → permanent loss on reload +
  stale counts. CONFIRMED by parent re-derivation. → FIX (try/finally persist
  of dirty rows + recount; probe/high-water stay completion-gated) + test
  (absorb page 1, throw before page 2, assert IDB rows + completing retry).
- **P2 #2** walk-end flush writes stale captured entry objects → reverts
  mid-walk marks (same-tab or via the BroadcastChannel mirror). → FIX
  (rebuild the write set from the live replica at flush) + tests.
- **P2 #3** sibling tabs go stale on pulled DATA (probe markers live in shared
  IDB; channel mirrors read flags only). → FIX (data-changed broadcast ping;
  siblings one-shot force their next pull past probeSame; high-water still
  respected) + test.
- **P2 #4** unregisterBroaderWorkers would kill a future legitimate
  platform-level root worker every load. → FIX (scriptURL gate: only
  unregister scripts that are ours — origin `/sw.js` legacy or under
  `/apps/readly/`) + tests.
- **P3 #5** backward high-water stamp on deletion-driven probe moves → FIX
  (stamp only when newestSeenMs ≥ stored mark).
- **P3 #6** ts=0 rows stop the walk → FIX (absorb instead of stopping; they
  sort last server-side).
- **P3 #7** doPull catch can downgrade auth-expired → error → FIX (never
  downgrade an existing auth-expired).
- **P3 #8** getAllOps outside flushLoop try → FIX (move inside).
- **P3 #9** stale hashed assets accumulate within a VERSION epoch → DEFER
  (same behavior as v3; fold build hash into cache names as a follow-up).
- **P3 #10** no-slash navigation served from cache (308 swallowed by the nav
  race) → ACCEPTED (functionally fine — all asset URLs absolute; nothing
  accumulates; platform 308 verified).
- **P3 #11** floating background-refresh promise → DEFER (v3 pattern,
  best-effort by design).
- **P3 #12** banner "queued" wording → FIX ("local changes to replay").
- **P3 #13** partial base-drift guards → FIX (new build-anchors test for
  index.html + manifest).
- **P3 #14** mirrored counts can diverge from persisted flags → FIX (recount
  feed counts from the entries store at hydration; persist if divergent).
- Identity-chain `\n` alias (contrived) → one-line comment only.

Reviewer's checkpoint verdicts (a)–(h): all sound except the items above.
Contract mismatches: none. Security: sound.
