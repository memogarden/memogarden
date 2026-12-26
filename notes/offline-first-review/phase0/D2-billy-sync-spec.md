# D2 spec — billy SW background sync (OF-30)

**Repo:** /home/kureshii/ngjunsiang/billy · **Worktree:**
~/.wt/billy/phase0-sweep · **Branch:** feat/phase0-sweep

**OF-30 (S):** billy's queued writes drain only while a tab is open
(`packages/web/src/App.tsx:221-233`); a closed tab defers drain
indefinitely. Register a **wake-only SW background sync** ("billy-drain"
tag): the SW contains NO credentials and NO IDB access — on a `sync` event
it merely postMessages all clients ("drain please"); any live page drains
then replies; if no page is alive, the SW re-posts the message on its next
opportunity — minimal, no business logic in the SW (billy spec R11 shape,
notes/sync-reliability/progressive-hydration-pattern.md §6).

Implementation notes:
- Register `sync.register('billy-drain')` wherever the outbox gains its
  first pending item (App.tsx drain-loop site).
- The page side handles the message and runs the existing drain loop; the
  SW is a dumb pager.
- If Background Sync API unavailable (Safari), feature-detect and skip
  silently (docs note).
- Tests: SW contains no IDB/credential references (a static grep test? if
  the repo has a test convention for SW purity, follow it; else add a
  build-output check), page-side drain-on-message unit test, feature-
  detect path.

**Read first:** 00-synthesis.md row OF-30; App.tsx drain loop; the
pattern note §6; the existing SW (packages/web/public/sw.js).

**Gates:** billy suite green (191+ tests; run_tests.sh — wait, billy is a
node repo at ~/ngjunsiang/billy with its own runner). Full suite green;
push branch; **NO deploy** (parent deploys per bundle-identity after
review). **No deletions outside the worktree.** Shell discipline: no
kill/pkill chains.

**Report:** commit hash, files, test counts, the tag name, and whether
Background Sync was feature-detected cleanly in the existing SW version
workbox-style or hand-rolled.