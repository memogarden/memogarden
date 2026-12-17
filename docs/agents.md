# Agent Operating Handbook

**Last verified:** 2026-12-01 · Companion to [AGENTS.md](../AGENTS.md), which maps the
workspace; this is the day-to-day operating manual for AI agents working in MemoGarden.
Agents of any harness (ZCode, Claude Code, MARS, …) are first-class users here. Two
stamp rules keep this document honest: **git owns last-touched** — never maintain a
"Last Updated" field, it is redundant with history and rots — and docs carry only a
**"Last verified"** stamp, bumped solely when someone actually checked the claims
against the live system; a stale stamp is worse than none, because agents calibrate
trust by it. `scripts/doc_staleness.sh` reports the gap.

## 1. The four knowledge planes

Knowledge lives in four planes with different jobs; putting a fact in the wrong plane
is the most common process failure in this workspace (it once cost an RFC section a
full rewrite — see the doc-layering ruling, §6). From most stable to most volatile:

| Plane | Home | Carries | Lifetime |
|---|---|---|---|
| Design intent | `plan/` — RFCs `rfc_001…` (open-ended; `ls plan/rfc_*.md` for current) + decision registers (`statement_ingestion_decision_register.md`, `rfc_013_ingestion_decision_register.md`) | intent, boundaries, invariants, operator rulings | design-lifetime |
| Platform docs | `docs/` (api.md, repositories.md, …) | how the platform works today | kept current |
| Per-app mechanics | `HANDOVER.md` in each implementation repo (`memogarden-sessions/`, `memogarden-artilab/`, `providers/docling-extractor/`, …) | mechanics, runbooks, session debriefs | slice-lifetime; retired when executed |
| Agent memory | per-CLI project memory (ZCode example: `~/.zcode/cli/memories/projects/memogarden-*/memory/`) | session-to-session state; "start here" handoff lines | until the next heal |

A new fact goes where it belongs — ask in order:

1. Design/intent/ruling → RFC or decision register, at design level only. The
   doc-layering ruling (2026-11-28) applies: **RFCs carry design/intent only;
   implementation mechanics → the owning repo's `HANDOVER.md`; session state → agent
   memory.** An RFC section that names API routes, issue refs, or flag combos is rot
   in the design record — split it out.
2. Run/maintenance mechanics → the owning app's `HANDOVER.md`.
3. Session handoff ("state + what's next") → memory file + an index line.
4. Platform-wide truth → `docs/`.
5. Agent workflow knowledge → skills: canonical in `~/.zcode/skills/` with
   `~/.agents/skills/` symlinked (repo `.claude/skills/` copies archived
   2026-12-01; repo remains source of truth only where a repo owns the skill —
   `memogarden` and `terrarium` pattern).
6. Anything volatile past the session → memory; volatile past the next heal → HANDOVER.

## 2. Identity and credentials — the three lanes

Verified on disk 2026-12-01; model per the operator's 2026-11-28 rulings (RFC-005/010
and the agent-key-storage record). **Never print or copy key material into docs, logs,
or replies.** Agents authenticate with API keys, never operator JWTs.

| Lane | Credential | Home on this machine | Scope |
|---|---|---|---|
| Operator (human) | JWT, sovereign | browser session + CLI login file `~/.config/memogarden/operator-session.json` (0600, `memogarden login`) | everything; issuance is always explicit and JWT-gated — no lazy minting (RFC-010 invariant) |
| Agent work | API key bound to a label, e.g. `js-xiaomi-zcode` | `~/.config/memogarden/agents.d/js-xiaomi-zcode.env` | grants only what the operator bound (currently 6); attribution travels with the label |
| Trigger lanes | per-lane keys, e.g. `tada-serve`, heartbeat | `agents.d/tada-serve.env`, `~/memogarden/.env` (never `~/.config/memogarden/agent.env` — collided with OpenRouter standing key 2026-11-30) | ungranted **by design** — granting them collapses blast-radius and attribution |

Rulings that bind agents:

- Identity issuance is always explicit and operator-JWT-gated; agents never self-mint.
- Never grant the trigger-lane keys. If a lane needs more access, the operator mints a
  new labeled key — blast radius and attribution stay clean.
- The CLI is passthrough (no key of its own); timers/scripts are trigger lanes with
  their own keys. `/mg` data verbs resolve auth as: explicit `--api-key` flag →
  explicit `--jwt` flag → `MEMOGARDEN_JWT` env → operator session file → API key env.
  **Agent-attributed CLI work passes `--api-key` explicitly** (the flag forces the
  API-key transport, outranking any login session — found live 2026-12-09: on a
  shared box, flag-less CLI calls inherit the operator's session file and ride the
  OPERATOR identity; the env var does not outrank the session).
- Agent auth is `X-API-Key` (Bearer explicitly rejected); read the key from
  `agents.d/<label>.env` into `MEMOGARDEN_API_KEY` at use time — never hardcode.

## 3. Verification

Verified 2026-11-29. Every platform repo carries `run_tests.sh` (centralized in
`scripts/test_entrypoint.sh`; ensure correct Poetry env, works from any directory):

```bash
./memogarden-api/run_tests.sh --format=md        # markdown summary, grep-able
./memogarden-api/run_tests.sh --format=md --tb=no -q 2>&1 | tail -n 6   # summary only
./memogarden-system/run_tests.sh                 # same convention across repos
```

- Worktree shortcut (from the Poetry-venv memory): `.pth` editables are path-based, so
  `PYTHONPATH=<wt> main-venv python -m pytest` runs worktree code without poetry install.
- Worktree × submodule: init via `git submodule update --init` (never symlink the
  gitlink path — `git status` dies); removal = clone-delete + `--force`.
- Deployed state: `systemctl --user status memogarden.service` (+ socket-activated
  workers); live surfaces at operator.ngjunsiang.me (console), readly/artilab apps.
- **Repos should carry a Verification section in AGENTS.md**; the heal protocol
  (`heal` skill, step 0) treats "no verification story" as a drift finding.

## 4. First 30 minutes for a fresh agent

Reading order that orients without the PRD (PRD = when you need the design deep-history):

1. Root `README.md` — workspace map.
2. Root `AGENTS.md` — repo boundaries, commit rules, skills inventory.
3. The `memogarden` skill (`memogarden-client/skills/memogarden/SKILL.md`) — auth lanes,
   CLI verbs, worktree/deploy recipes. Check its "last verified" stamp before trusting
   specifics.
4. `docs/api.md` for verb/shape authority; `docs/repositories.md` for the repo map.
5. If browsing: the terrarium skill (`memogarden-sessions/shell/skill/terrarium/`).
6. The slice's `HANDOVER.md` (if an active slice exists) and the memory index
   ("start here" lines) if your harness has this project's memory.

## 5. Citizenship rules

- **verify-then-write** — check every claim against the live file/DB/API before
  recording it. Founding lesson of the heal protocol: three claims were wrong on first
  drafts.
- **Commit per repo.** Sibling repos have independent histories; run `git status`
  inside the repo you changed (AGENTS.md rule). Register write work with
  `awt register` (user-level protocol, see `~/sysinfo/PROTOCOLS.md`).
- **Issues in the owning repo** — mechanics live in `api#NN`, `root#NN`, `system#NN`,
  `sessions#NN` style issues; RFCs reference the parking place, never inline it.
- **Queues are sacred.** If a heal-queue or handoff note ranks items with operator-call
  labels (P0/P1/P2), execute the non-operator items and leave operator-call items
  queued — a queue agents jump is a queue nobody trusts.
- **Outward posts** (issue comments, upstream reports) only per the project's
  established pattern.
- **HANDOVER lifecycle** — write/update at slice end; retire (delete) when executed.
  Don't let two live HANDOVERs describe one repo.
- **Heal when told** — "heal" invokes the standing consistency sweep (the `heal`
  skill; memogarden checklist in the memogarden-healing-process memory). Close the
  loop: record the heal cursor so the next heal starts from a clean delta.
- **Shared types are not app-owned** — `/mg` queries match by entity type and
  return every domain's conformers (reads have no app scoping; only the write
  lane binds `refs.<app_id>`). When consuming a shared type (Recurrence is the
  first — `schemas/recurrence.yaml` §APP-SCOPE), self-filter by the
  source-vocab discriminator (`data.kind` allowlist), never `metadata.source`.

## 6. Findings queue — 2026-11-29 agent-experience survey

Findings from a fresh-agent pass over the workspace (2026-11-29, meta session).
Pruned 2026-12-01 (resolved: #2 skill stamp/links, #3 `providers/README.md`, #5
`memogarden-api/README.md`, #9 `~/.zcode/skills/` canonical move). Remaining:

1. `docs/api.md` header says "Last Updated: 2026-11-06" while documenting 11-19
   console consolidation — bump the stamp (content is current; the stamp is the debt).
4. `triage-model/` is missing from the AGENTS.md repository inventory.
6. `memogarden-api/api/handlers/core.py:660-670` — relation-delete path has a
   SECURITY NOTE + TODO: deletion does not verify the actor created the relation
   (needs `created_by` + authorization check). Agent-facing write path.
7. `deploy/` at root is an empty vestigial directory; deployment actually happens via
   systemd user units + Cloudflare tunnel. Candidate for removal (operator call).
8. `docs/testing-guide.md` etc. date to Feb 2026 (pre-dates Scopes/SSE/deltas era);
   per the doc-layering ruling these are candidates for retirement or a pointer to
   `memogarden-api/tests/README.md`.
