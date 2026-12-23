# Offline-first adequacy review — 2026-12-24

Fan-out of 4 review subagents (session of 2026-12-24, worktree branch
`docs/offline-first-review-2026-12`), serving the ratified offline-first
stance (`notes/offline-first-stance.md` on main) and the upcoming
offline-first planning session.

## Reports

- `core-platform.md` — server-side adequacy: bind posture, connectivity
  hard-fail audit, outbound dependencies, drain/SSE under degradation.
- `apps-finance-task.md` — billy, tada (webapp + desktop), readly.
- `apps-other-surfaces.md` — artilab, missy, project studio, operator
  console, android provider app.
- `docs-issues-dedupe.md` — deduplicated cross-source worklist across GitHub
  issues, notes/, plan/, sysinfo parked items, memory residuals.

Each report: per-surface verdicts (🟢 full offline / 🟡 degraded / 🔴
dead-end), evidence as `path:line`, work items with suggested priority, and
an unverified-claims section. Parent synthesis + priority ladder lands in
`00-synthesis.md` after collection.
