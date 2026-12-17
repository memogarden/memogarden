# api lane spec — read-audit policy (operator ruling) + entity index engagement

Ratified 2026-12-17 (operator AUQ, orchestration session after
sess_69d8f056). Lane: memogarden-api worktree. Two parts, separate
commit groups.

## Part A — read-audit policy

### The ruling (verbatim, operator, 2026-12-17)

> Narrow reads so that only a focused item (e.g. opening a task detail
> in tada) constitutes a read action. Background sync/pull of tasks
> does not constitute a read action. Action implies intentionality, and
> a read action implies looking at an item in detail beyond a displayed
> summary chip.

### Operational mapping (op-class, actor-agnostic)

- AUDIT (unchanged): every mutation-class op — create, edit, forget,
  add, amend, link, unlink, enter, leave, focus, and every other
  state-changing op in the /mg union (verify the full union from
  `api/schemas/semantic.py`).
- AUDIT (preserved): focused reads — `get`, `get_relation`
  (id-addressed single-entity fetches; the ruling's "opening a detail
  view" shape).
- NO AUDIT (the change): bulk/scan reads — `query`, `query_relation`,
  `explore`, and any list/search-shaped read op; platform drain pulls
  and sync/delta traffic. These are today's ~2k Action facts/hr of
  noise (~108k accumulated; readly/billy/console syncs and console tab
  loads are the sources; tada already bypasses per-lane via
  `bypass_semantic_api`).
- Actor-agnostic: agents, CLI, apps, console — the op class decides,
  never the caller.
- Accepted edge: a uuid-filtered *query* still counts as bulk (the api
  cannot see intent inside a query) — errs toward less noise.
- `bypass_semantic_api` behavior unchanged.
- The accumulated ~108k read-audit rows STAY (operator ruling: inert
  history; no pruning in this lane or elsewhere).

### Implementation seam

- The audit wrapper is `with_audit` (`api/handlers/decorators.py:119`;
  call sites across `api/handlers/core.py`, `artifact.py`, …).
- Classification should live at the audit layer (op/request-class
  driven), not as scattered per-call-site edits — unless the survey
  shows the decorator is the wrong seam; report if so.

### PRE-LAND VERIFICATION (blocking)

Survey consumers of read-class Action facts BEFORE flipping the
default: grep for Action/ActionResult-fact queries by op/type (console
views, provenance queue, triage, reports, tests). If anything renders
or depends on read-audit rows, STOP Part A and report the consumer —
do not silently break it.

### Verification

- Full api suite green (baseline 1485) via `./run_tests.sh` in the
  worktree (uses the primary checkout's venv; api-only change needs no
  PYTHONPATH prepend; if system changes were pulled in:
  `PYTHONPATH=<system-worktree> ./run_tests.sh`).
- New tests: mutation ops still audit; `get` audits; `query`/`explore`
  do not; drain/sync lane does not; `bypass_semantic_api` still
  suppresses.
- Live check happens AFTER an operator-authorized
  `memogarden.service` restart — the parent handles deploy
  authorization; do NOT restart services yourself.

## Part B — entity-side index engagement (handoff item 4)

- Symptom class: entity data-path filters bind the path as a parameter
  (`json_extract(data, ?)`, `system/core/entity.py:406`) so expression
  indexes never engage — the same class the soil side inlined its way
  out of in slice D (the 2–2.9 s/page root cause; that fix inlined the
  regex-validated literal with byte-exact `'$."source"'` quoting
  matching the DDL).
- Scope: survey first. If engagement is achievable api-side (inlining
  a validated literal that byte-matches EXISTING entity DDL), land it.
  If it requires NEW entity DDL (`system/schemas/memogarden/sql/
  core.sql` entity has only idx_entity_type/_hash/_previous_hash/
  _updated), DO NOT land schema in this lane — produce a scoped
  follow-up plan (memogarden-schema workflow: root schemas → system
  pin → migration) in the report. No pain today; a correct survey
  beats a forced landing.

## Process (binds the executing subagent)

- Register a worktree FIRST:
  `awt register --path <wt> --task "api read-audit policy + index
  engagement" --agent zcode`. Suggested path `~/.wt/api-audit-policy`;
  branch off api main `54a2a7d`, name it per repo convention
  (suggestion: `feat/read-audit-policy`).
- Shell discipline (your Bash is NOT covered by the parent's
  bash-guard): run kill/pkill in their OWN invocation — nothing after
  them in one command; verify kills in a SEPARATE follow-up command
  with `ps -eo pid,cmd | grep "[p]attern"` (pgrep -f matches its own
  wrapper); recursive deletes use ABSOLUTE literal paths; never end a
  compound command inside a directory a later step deletes.
- Commits: Part A and Part B as separate commit groups; conventional
  messages matching repo history. Commit AND push the branch.
  `awt heartbeat --path <wt>` on long runs.
- Report: write `~/scratch/specs/api-audit-lane-report.md` (survey
  findings incl. the consumer check, what landed, commit hashes, suite
  numbers, open follow-ups). Do not merge to main; the parent reviews
  the diff.

## Out of scope

- api prod restart/deploy (parent, operator-authorized).
- Schema/DDL changes (report only). Pruning accumulated audit rows
  (ruled: leave). SSE work (separate lane, tada-p6-sse-spec.md).
  Billy/tada client changes.
