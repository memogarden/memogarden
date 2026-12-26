# B spec — tada delta-probe defect: file issue + per-TYPE fix (PL-2)

**Repo:** /home/kureshii/ngjunsiang/tada · **Worktree:**
~/.wt/tada/delta-probes · **Branch:** fix/per-type-delta-probes

**Defect (verified live 2026-12-24 on tada main):** the entity-plane delta
probe filters by the FIRST entity type only — `packages/appkit/src/session/
replica.ts:654` and `:694` use `entityTypes[0]`. An in-place amend to ONLY
a non-first entity type (e.g. a Recurrence series-end stamp) reads quiet,
the delta cursor stamps past it, the device stays stale until a forced
full walk — resurrection-class UX. Billy is immune: its v0.2.0
(`8ffb0e2`, ~/ngjunsiang/billy) landed per-TYPE probes.

**Step 1 — file the issue (gh, READ-writable in your own repo):**
`gh issue create -R ngjunsiang/tada` — title "Entity-plane delta probe is
first-type filtered — non-first-type amends read quiet (per-TYPE probes
fix)"; body: the defect statement above + evidence (replica.ts:654/:694;
root-repo addendum `840f7c9` in notes/sync-reliability/tada-p4-delta-
report.md; contrast billy per-TYPE probes) + fix direction. Reference,
do not duplicate, the sweep trail.

**Step 2 — fix:**
1. Read billy's per-TYPE implementation FIRST (grep ~/ngjunsiang/billy
   for the delta probe + its tests — find the per-type cursor shape) and
   port the pattern into tada appkit: per-entity-type probe cursors at
   both call sites; the cursor store keyed per type.
2. Tests: port billy's probe-test shape; MUST cover the resurrection
   case — amend ONLY a non-first entity type → probe reports changed,
   delta converges, no full walk; plus first-type regression (existing
   behavior unchanged) + multi-type amend.
3. Run tada's test suite (`npm test` or the repo's runner — check
   package.json); full suite green.
4. Commit per tada's conventions; push the branch. NO deploy (parent
   coordinates merge+deploy after review).

**Constraints:** worktree-only writes; no deletions outside the worktree;
no force-push; the gh issue is the ONLY outward post (your own repo —
sanctioned). Shell discipline: no kill/pkill chains.

**Report:** issue URL, commit hashes, files touched, test counts, the
resurrection-case test name, and anything in billy's pattern that did NOT
transfer cleanly.
