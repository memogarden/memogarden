# Slice A spec — unified notification layer, platform half (N1–N3)

Self-contained implementation spec. Session of record for the design:
`notes/unified-notifications-design-memo.md` (root `eb4e515`, clarifications
`1437159`) — **the memo is AUTHORITATIVE over this spec's prose wherever
they disagree.** Rulings are memo §11; schema/lifecycle semantics memo
§4–§6; control requirements memo §7; surface contract memo §8; slice plan
memo §10. This spec pins environment, sequencing, and fences only.

Implementer works autonomously (no operator access). Unratified choices are
made per the memo + house style, marked `provisional(2026-12-15)`, and
listed as decisions-of-record in the slice report for operator lookover —
NEVER block on questions.

## Scope

- **S0 — syntax pin**: `notes/notification-trigger-syntax-v0_1.md` (root
  main, docs-first, `provisional(2026-12-15)` markers). The concrete
  condition/action grammar for memo §4's required vocabulary: at_time
  expressions (absolute | target-field | recurrence-slot), `while` liveness
  clause, `on_miss` (drop|catch_up; digest reserved), materialized-slot
  suppression semantics, `{target.<field>}` payload substitution,
  `open_path` templates. `on_event` = documented, RESERVED (unimplemented —
  memo §10: lands after at_time). Required-ness pinned so the upsert
  contract's key-fields-non-null rule is satisfiable.
- **N1 — schemas** (two-layer SOP; NO DDL): notification.schema.json v2
  (emitter→creator, derived key `{origin, creator, source_key}`, +open_path,
  status_reason += `superseded`, derivedProfile + deltaOpsVocabulary
  updates; mirrored profile UNTOUCHED); NEW trigger.schema.json (entity);
  NEW facts/notification-event.schema.json. Register `Trigger` in system
  core.sql entity-type register. Land schemas→root-mirror→system-pin per
  the environment facts below.
- **N2 — api verb family**: notification create/update/retire + trigger
  create/update/cancel on `/api/v1/*`, with the four creator-binding lanes
  (memo §8), fail-closed syntax validation, natural-key idempotency,
  terminal-state 409s, deltas in provider_runtime diff shape.
- **N3 — memogarden-control** (new sibling repo): the evaluator per memo §7
  — minutely pass, at_time evaluation against LIVE target state, GRACE 15
  min, on_miss, reconciliation withdraws (resolved/superseded), auto-cancel,
  status stamps, idempotent mints, flock single-instance, recursion guard,
  lane-key Core client, state dir under XDG state. systemd units
  `memogarden-control.{service,timer}` in-repo + sysinfo-mirror copies.
- **Scratch E2E + slice report**: synthetic trigger → mint → reschedule →
  `superseded` → target resolved → `resolved`, via CLI; report
  `notes/unified-notifications-slice-a-report.md` (root main) with a
  decisions-of-record section.

## Out of scope (hard fences)

NO prod deploy / `memogarden.service` restart (the prod api venv resolves
`system` as an editable install — merges go live at the OPERATOR's next
restart; do not restart). NO trellis work (no android/desktop/web modules).
NO web-push/pywebpush/push relay (Slice B). NO `on_event` evaluation. NO
DDL/migrations. NO cutover steps. Never build in any primary checkout. NO
foreign commits — push ranges must be yours (worktree protocol below).

## Read-first chain (committed artifacts + memory files)

1. `notes/unified-notifications-design-memo.md` — AUTHORITATIVE (§4 Trigger
   contract + tada-parity vocabulary list; §5 Notification v2; §6
   NotificationEvent; §7 control; §8 lanes; §11 rulings).
2. `notes/notification-trigger-syntax-v0_1.md` — yours, S0 output.
3. `plan/client_platform_specification_v0_1.md` §5.2/§5.3/§11.1/§13.1/§15 —
   platform context; memo §12 amendments land WITH your slices (N1 commit
   class), provisional-marked.
4. `schemas/types/entities/notification.schema.json` — the 12-12 contract
   you are amending; `schemas/types/facts/systemevent.schema.json` (the
   feed's fact type).
5. Tada semantics to port: `~/ngjunsiang/tada/packages/adapters/src/notify.ts`
   (GRACE/STATE_PRUNE/RETRACT_* constants, dueReminders, finishedPredicate
   incl. materialized-child suppression + virtual-slot binding,
   subscription constants — delivery-side constants are Slice B but keep
   the vocabulary consistent).
6. Skills: invoke `memogarden-development` before ANY code; invoke
   `memogarden-schema` for the N1 workflow. Follow their constraints.
7. Memory files (zcode project memogarden-f40cb8d6f24299e1):
   `memogarden-api-platform-surfaces` (scratch-instance + worktree live-run
   recipes, /mg envelope, CLI auth envs + JWT trap — pass `--api-key`
   explicitly, `handle_edit` writes NO delta), `memogarden-worktree-test-
   venv-recipe` (joint api+system: `PYTHONPATH=~/.wt/<sys-wt>
   ./run_tests.sh`), `memogarden-android-exploration` §12-12 notification
   lane (withdraw-verb auth pattern, tag normalization, natural-key
   non-null rule), `memogarden-standing-rules`.

## Environment facts (pinned)

- Repos: api `~/memogarden/memogarden-api` (main `6d5bdec`), system
  `~/memogarden/memogarden-system` (main `78c41ae`), root
  `~/memogarden/memogarden` (main; notes commits go STRAIGHT to root main —
  established slice pattern), schemas repo checkout =
  `~/memogarden/memogarden-system/system/schemas/memogarden` (origin
  github.com/memogarden/schemas.git; small repo — commit direct to its main
  after `git pull --ff-only`; the root `schemas/` tree is a file-mirror of
  it — sync by copying the exact files; the system submodule pins the
  schemas commit). Prod heads must equal these at merge time — re-check
  before merging; if they moved, report and STOP (foreign commits).
- Worktrees (awt): register BEFORE code — api
  `feat/notify-verbs`, system `feat/trigger-register`;
  `awt register --path <wt> --task "..." --agent zcode`; heartbeat on long
  steps; `awt deregister --path <wt> --unlock` when done; remove YOUR OWN
  worktrees only, from OUTSIDE the tree, absolute paths, after cd-out.
  memogarden-control is a fresh repo (awt register rejects main checkouts —
  work on its main like memogarden-android did). Schemas edits: direct on
  its main (tiny repo, 12-12 precedent).
- Scratch ports: **17400 (api) / 18600 (legacy) ONLY**. Never bind prod
  :7400/:8600; never restart prod services.
- Root `.gitignore` gains `memogarden-control/` (precedent `4821caf`).
- New remote: private `github.com/memogarden/memogarden-control` via `gh`
  (authenticated; memogarden-android precedent).
- Joint api+system test runs: `PYTHONPATH=~/.wt/<system-wt>
  ./memogarden-api/run_tests.sh`; suites via each repo's `run_tests.sh`
  (`--format=md --tb=no -q` tail for summaries). Baselines: api 1282,
  system 397 — green before any merge.
- Control deps: lean — stdlib-first (artifact-handler precedent); requests
  acceptable if justified; Poetry per sibling repos. State the choice.

## Sequencing

S0 → N1 → N2 → N3 → scratch E2E → report. Each step: tests green in
worktrees BEFORE merging; merges = git-only FF in primaries with
byte-identical spot-checks; post-merge: re-run joint suites from the
worktrees against merged mains (no builds); then continue. Root commits
(syntax doc, .gitignore, report) land as work completes.

## N2 lane semantics (from memo §8 — binding)

- Operator JWT → explicit creator. Agent-bound key → existing
  notifications-auth pattern (events.py). Enrolled client_app key → creator
  bound to the enrollment name. BFF session (platform surface,
  cookie+CSRF) → creator bound to the `/apps/<slug>/` Referer origin
  (absent Referer → fail closed; Origin-host must match Host) — follow the
  landed session-drain pattern in `api/handlers/drain.py` + the artilab
  `SERVED_API_PREFIXES` cookie lane; legacy :8600 surface keeps the
  existing auth pattern.
- create = natural-key upsert (no-op on identical payload via the runtime
  etag rule); update = upsert-merge (explicit null clears); retire/withdraw
  = the landed withdraw semantics (terminal; re-withdraw 409
  `already_withdrawn`); trigger cancel = status write per the writer
  partition (creator owns intent fields; Control owns evaluation state —
  enforce creator-scoped writes: a creator cannot write another creator's
  rows; Control's lane key is the evaluation-state writer).
- Validation: fail-closed on unknown condition/action vocabulary (the
  caps-without-routes lesson); duplicates no-op silently.
- Deltas: verbs MUST write deltas mirroring provider_runtime diff shape —
  `handle_edit` writes NO delta; verbs mirror provider_runtime (12-12
  precedent).

## Shell discipline (EMBEDDED — hooks are parent-scoped and do NOT cover
subagents)

- Run kill/pkill in their OWN invocation — nothing after them in the same
  command. Kill by explicit pid captured in a prior command. Verify kills
  in a SEPARATE follow-up: `ps -eo pid,cmd | grep "[p]attern"` (pgrep -f
  matches its own wrapper and lies). Scope -f patterns to unique
  identifiers, never a module/binary name shared with live services (a
  broad pkill has killed a LIVE production daemon).
- Recursive deletes and worktree removals use ABSOLUTE literal paths (the
  bash-guard denies relative/glob targets in the parent; here discipline is
  on you). NEVER end a compound command inside a directory a later step
  deletes — cd out first.
- No large copies into /tmp (tmpfs — OOM'd the box 12-05). No foreground
  sleep ≥25s.
- Repo boundaries: `pwd` + `git status --short` before every commit; each
  sibling has its own history; committing api files from root = failure.

## Deliverables

1. S0 syntax doc + N1 schemas (three-repo flow) + register — committed,
   pushed, provisional-marked.
2. api verb family + system register — merged FF to mains, suites green
   (report exact counts), pushed.
3. `~/memogarden/memogarden-control` — repo created, pushed private,
   units in-repo (+ sysinfo-mirror copies noted in the report; do NOT edit
   sysinfo yourself — the operator's sysinfo protocol owns canonical
   registration).
4. Scratch E2E transcript (commands + outcomes) in the slice report.
5. `notes/unified-notifications-slice-a-report.md` — root main, pushed:
   what landed (commits per repo), test counts, E2E results,
   decisions-of-record (provisional choices + any deviations from this
   spec, ratify-by-diff), caveats, and the exact fence status (nothing
   deployed).
