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

## Phase 2 — design threads (2026-12-28)

The Phase-2 planning session (worktree branch
`agent/offline-first-phase2/design-threads`): docs before code. Rulings of
record: `rulings-of-record.md` §"Phase-2 thread resolutions (2026-12-28)".

- **Thread A** — the server-identity handshake spec of record:
  `plan/server_identity_handshake_specification_v0_1.md` (repo-root
  `plan/`; OQ-2/OQ-4/OQ-5 answer — discovery lanes D1/D2/D3 → TLS
  CONNECT → `/-/identity` VERIFY → existing authn; increment ladder v0
  live / v1 designed / v2 channel binding; RFC-021 NOT minted). Pointer
  amendments landed in client-platform §8/§9/§11.1, RFC-019 §10/§11.1/§6,
  RFC-018 §5/§6/§9/§12.
- **Thread C** — naming + TLS ratified against the phone findings: the
  four tiers survive as-is with role changes (`.local` loses
  auto-discovery-default; `.internal` = universal LAN tier via router
  DNS entry, the recommended phone un-park); CA-distributed trust
  supersedes TOFU as the LAN default. Amendment blocks in client-platform
  §9/§9.2/§9.4/§11.3 + RFC-019 §10.1/§10.2/§15.3.
- **Thread B** — LAN front door: `phase2/front-door-design.md` (the
  front door of record; surface inventory "nothing moves";
  loopback-bind invariant as platform law; `memogarden.app.yaml`
  `server:` sketch provisional+parked).
- **Sweep status** — `of09-stance-delta-sweep.md` §3: Q1–Q4 RESOLVED
  (2026-12-28); Q5 (provider-runtime absence mechanics) and Q6 (R2
  interpretation flag) remain open, out of Phase-2 scope. Operator-ruling
  items pending: the identity-verified host lane (C-3 proposal) and the
  router DNS entry (action item).
