# Slice A report — unified notification layer, platform half (S0 + N1–N3)

`provisional(2026-12-15)` — implementation session of record for
`notes/unified-notifications-slice-a-spec.md` (memo
`notes/unified-notifications-design-memo.md` authoritative). Everything
below was executed by the Slice A implementation session working
autonomously per the spec; all unratified choices are marked
`provisional(2026-12-15)` and listed under Decisions-of-record for
operator lookover — ratify-by-diff.

## What landed (commits per repo, all pushed)

| Repo | Commits | Head after slice |
|---|---|---|
| root (`~/memogarden`) | `51389ab` S0 syntax doc · `c990356` schemas mirror sync + `.gitignore` += `memogarden-control/` · `9b545eb` platform-spec amendments (memo §12: §13.1 gate wording, §15.11 superseded, runbook precondition reword) | `9b545eb` |
| schemas (`memogarden/schemas.git`) | `da83e60` N1: Notification v2 (emitter→creator, +open_path, status_reason+=superseded; mirroredProfile UNTOUCHED) · NEW trigger.schema.json · NEW facts/notification-event.schema.json · SystemEvent change-feed note (W3) · core.sql entity-type register +Trigger (comment-only, NO DDL, NO version bump) | `da83e60` |
| system (`~/memogarden/memogarden-system`) | `46f8a97` submodule pin bump → schemas `da83e60` (branch `feat/trigger-register`, FF-merged) | `46f8a97` (was `78c41ae`) |
| api (`~/memogarden/memogarden-api`) | `c743959` N2 verb family (branch `feat/notify-verbs`, FF-merged) | `c743959` (was `6d5bdec`) |
| memogarden-control (NEW sibling, private `github.com/memogarden/memogarden-control`) | `d849594` v0.1 evaluator · `ccda7d2` uuid-boundary fix (caught live in E2E) | `ccda7d2` |

Merge discipline honored: pre-merge head re-check matched the spec pins
exactly (`6d5bdec` / `78c41ae` — unchanged, no foreign commits); FF-only
merges; byte-identical spot-checks (cmp) on the five largest moved files
primary↔worktree; primary system submodule working tree materialized to
`da83e60` post-merge.

## Test counts (exact)

| Suite | Baseline | After slice |
|---|---|---|
| api (joint run, `PYTHONPATH=.wt/sys-trigger`) | 1282 | **1351 passed** (1282 + 69 new verb tests) — worktree pre-merge AND post-merge re-run |
| system | 397 | **397 passed** — worktree pre-merge AND post-merge re-run |
| memogarden-control | — | **28 passed** (real-HTTP fake api, no transport mocks), ruff clean |

New test files: `tests/test_trigger_verbs.py` (lanes, fail-closed
syntax w/ distinct reserved codes, idempotency, writer partition,
terminal 409s, deltas), `tests/test_notification_verbs.py` (direct
mints, etag no-op rule, withdrawn-never-resurrect, mirrored read-only,
retire stamps). Run IDs of record: api `20261215-161007` (pre-merge),
`20261215-161410` (post-merge); system `20261215-155306` (pre-merge),
`20261215-161725` (post-merge).

## E2E transcript (scratch instance, port 17400 ONLY — summary)

Instance: fresh `MEMOGARDEN_DATA_DIR=~/control-e2e-scratch/data`,
`MEMOGARDEN_BIND=127.0.0.1:17400`, gunicorn from the main repo venv,
`--chdir .wt/api-notify` (byte-identical to merged main). Booted healthy
(`/-/health` ok, instance_id `7f121a89…`), torn down by explicit pid at
the end (kill verified separately; prod `memogarden.service` untouched
and active throughout).

1. **Bootstrap**: `POST /admin/register` (operator) → `/auth/login` →
   JWT. Minted the control lane identity: Agent `control` + key
   `control-lane` (agent-bound → creator binds to the reserved
   principal `control`).
2. **Synthetic target**: `POST /mg op=create` Task
   `e2e-garden-task`, `start_at` = now−5 min (due within GRACE),
   `notify: true`.
3. **Trigger create** `POST /api/v1/triggers` (operator lane, explicit
   creator `tada`): target_field condition on `start_at`, `while
   notify=true`, `on_miss drop`, notify action with `{target.*}`
   templates → `201 armed`.
4. **Control pass 1** (`python -m control once`, lane key): FIRED —
   Notification minted: `creator=control`,
   `source_key=e2e-garden:start|2026-12-15T08:26:49Z` (slot-keyed),
   title/text/open_path substituted against live target state
   (`tada — Water the garden`, `…/items/e2e-garden-task`), trigger
   stamped `fired` (one-shot).
5. **Reschedule**: `/mg op=edit` target `start_at` → now+10 min.
   **Control pass 2**: old notification withdrawn reason **superseded**
   (watched time moved); future slot → no new mint.
6. **Successor due**: slot moved to now−2 min. **Control pass 3**: new
   notification minted for the new slot; the superseded tombstone
   intact.
7. **Idempotency**: **Control pass 4** → `skipped_fired_before=1`, zero
   new writes (the re-sync-must-not-refire rule).
8. **Target resolved**: `/mg op=forget`. **Control pass 5** → active
   notification withdrawn reason **resolved**; trigger auto-cancelled
   (`cancelled` / `resolved`). Final state: 1 trigger
   (cancelled/resolved), 2 notifications (withdrawn superseded +
   withdrawn resolved).
9. **Delta stream audit** (paginated /mg fact query): exactly 4
   EntityDeltas — Notification withdrawals ×2
   (`metadata.source=notifications_api`, `lane=control`, changed =
   {status, status_reason, withdrawn_at}); Trigger stamps ×2
   (`metadata.source=memogarden-control`, changed = {status} fired and
   {status, status_reason} cancelled). Creates carry NO deltas
   (provider_runtime precedent — the mints produced none), and the
   audit Action facts landed per write.

E2E-caused fix: commit `ccda7d2` — the trigger entity stores
`target_uuid` PLAIN (the verb normalizes at its boundary) while the
notification verb demands the `core_`-prefixed form; the evaluator now
normalizes at both boundaries (mint payload; `/mg get` refs), and the
test fake mirrors the real verb's storage + lane binding.

## Decisions-of-record (`provisional(2026-12-15)` — ratify-by-diff)

Unratified choices made per memo + house style without an operator
ruling:

1. **Operator-lane creator**: explicit `creator` honored (any name);
   absent → defaults to the authenticated principal (username). The
   "explicit creator" reading of memo §8 taken as "the operator
   chooses", not "the payload must always carry it".
2. **Retire ≡ withdraw** semantics (same terminal stamps, same 409
   `already_withdrawn`), distinct Action operation
   (`retire_notification`) + additive `lane` in the delta metadata; the
   LANDED withdraw route is byte-identical (delta metadata unchanged:
   `{"source": "notifications_api"}` only).
3. **Capability scoping** (memo ruling 4 — "apps NEVER manage
   notifications"): `mg_api` routes += notification create/update +
   the three trigger verbs (creator-scoped in the verbs). Terminal
   verbs (withdraw/retire) are NOT in any capability set — they ride
   operator sessions and the control lane, whose key is an UNRESTRICTED
   agent-bound key (first-party platform service; RFC-010 attribution
   intact). Enrolled apps stay restricted (mg_api/sse/app_drain).
   (AMENDED 2026-12-30: terminal verbs opened to app lanes for self-minted
   notifications only — operator ruling; see design memo §11 amendment.)
4. **Writer partition enforcement**: creator lanes write intent fields
   only; `status/status_reason` writes require the control lane;
   mixing field classes in one PATCH → 400. **The operator lane is
   exempt** (SG-11 sovereignty; the drain precedent — operator sessions
   bypass capability gates). The control lane is identified by an Agent
   labeled `control` (creator `control` is RESERVED — sessions and
   enrollments cannot bind it).
5. **Trigger re-create semantics**: converged re-create (same
   synthesized intent etag) no-ops whatever the row's status — a
   re-sync must never re-fire a fired one-shot. A CHANGED payload
   merges intent + re-arms (status armed, reason cleared), including on
   a cancelled row. Consequence: re-arming an identical cancelled
   trigger requires a payload change (create-as-re-arm on converged
   payloads was rejected as a re-fire hazard).
6. **Mint onto a withdrawn notification → 409 `already_withdrawn`**
   (terminal attention never resurrected; Control pre-checks via a
   source_key query and skips — the withdrawn row IS the per-slot fire
   mark).
7. **Mirrored notifications are read-only** to the verb family
   (409 `mirrored_read_only`) — they are the Android provider's
   observation lane.
8. **Action facts land on every verb write** including creates;
   creates carry NO EntityDelta (provider_runtime precedent — the
   change feed's entity_created row covers existence).
9. **`content_state` is always `full`** on verb mints; the syntax doc's
   `partial` marker for unresolved `{target.*}` slots is deferred
   (v1's fail-visible signal is the empty-string resolution).
10. **Trigger cancel verb refuses the control lane** — Control's
    auto-cancels ride the evaluation write (reason `resolved`); the
    cancel verb is creator-only (reason pinned `app_cancelled`).
11. **Client SDK/CLI sugar for the new verbs is NOT in this slice**
    (spec scope excludes memogarden-client); the E2E drove the verbs
    with curl + the CLI's `/mg query` passthrough. A follow-up
    memogarden-client slice can add `mg notifications create/update`
    + a `mg triggers` group.
12. **Recurrence expansion detail**: `utils.recurrence.generate_occurrences`
    `between()` excludes its bounds (dateutil inc=False default), which
    would silently drop the dtstart occurrence and any slot landing
    exactly on `now` — the evaluator unions the dtstart occurrence back
    in (count=1 path). Slots never look forward (current series slot =
    latest occurrence ≤ now).
13. **Materialized-slot suppression** needs the target's TYPE (type-less
    /mg queries don't exist); when unknown, suppression is skipped with
    a log line (never guessed). The target itself is EXCLUDED from its
    own series set (it carries `recurrence_of` too — it is not its own
    materialized child).
14. **Control dependencies**: memogarden-utils (path dep — recurrence,
    python-dateutil confined there) + `requests` (justified in
    pyproject.toml; confined to `control/client.py`). Everything else
    stdlib (flock, argparse, tomllib-free env config).
15. **Control default API URL = `http://127.0.0.1:8600`** (the legacy
    gunicorn bind — live in prod today); the api-key lane works on both
    surfaces. Flip to `:7400` when the operator's platform bind lands.
16. **State dir**: `$XDG_STATE_HOME/memogarden-control` (lock +
    observability `state.json` ONLY — no recovery-critical state; fire
    marks are entity-backed).
17. Ruff: my touched files reformatted/cleaned only; a pre-existing
    UP031 in `capabilities.py` (landed code, not touched semantically)
    left as-is.

## Fence status (exact)

- **NOTHING deployed.** No `systemctl --user restart`, no
  `memogarden.service` touch (verified active + untouched pids
  156869/156899 after E2E teardown); prod serves pre-slice code from
  memory — **N1/N2 go live at the operator's next restart** (the server
  venv resolves `system` as an editable; the primary checkouts now
  carry the merged code and the primary's schemas submodule working
  tree was materialized to `da83e60`).
- No trellis work, no web-push, no on_event evaluation, no DDL /
  migrations / schema-version bump (register edit was comment-only),
  no cutover steps.
- No builds in primaries: all test runs rode worktrees (`PYTHONPATH`
  joint recipe); the scratch instance ran from the worktree tree.
- Push ranges: every commit above is this session's; pre-merge primary
  heads matched the spec pins exactly.
- **memogarden-control is NOT installed/enabled** (units are in-repo
  reference under `deploy/`): installing `~/.config/systemd/user/`
  copies, minting the prod control lane key, and the sysinfo-mirror
  registration are the OPERATOR's deploy steps (sysinfo protocol owns
  canonical registration — not edited by this session, per spec).

## Caveats / open items

1. **Prod restart pending** (above) — until then the verb family 404s
   on :8600/:7400 prod and the evaluator has nothing prod-side to talk
   to.
2. **Operator actions to arm the layer**: (a) restart memogarden.service
   (ships N1+N2); (b) mint the control lane key — `POST /agents
   {"label": "control"}` + `POST /api-keys/ {"name": "control-lane",
   "agent_id": …}` (JWT; unrestricted) — and carry it in
   `~/.config/memogarden-control.env` (mode 600); (c) copy
   `deploy/memogarden-control.{service,timer}` into
   `~/.config/systemd/user/`, daemon-reload, enable the timer; (d)
   sysinfo-mirror the units per protocol.
3. **NotificationEvent fact**: schema landed; NO writer exists yet
   (trellis slices N5/N4/N6 own emission journals).
4. **on_event / the event kinds**: shape-pinned first-class kinds
   (v0.2) — shape-validated at create, create-REJECTED with distinct
   reserved codes; the flip to accept-at-create lands with the on_event
   evaluator slice per memo §10.
5. **Console surface** for triggers/notifications: deferred (memo §13.6;
   fact-shaped-cards gap).
6. **E2E scratch** `~/control-e2e-scratch/` was deleted after the
   transcript was captured (its facts lived only in the scratch DB).
7. This session's worktree/branch artifacts (`.wt/api-notify`,
   `.wt/sys-trigger`, `feat/notify-verbs`, `feat/trigger-register`) are
   deregistered and removed at slice end (merged; branches deleted).

---

# v0.2 addendum — syntax alignment patch (same day, pre-deploy)

The syntax doc was amended to **v0.2** by the design session per
operator direction (root `3ff3290`): actions verb-generic
(`{verb, args}` on `/mg`; v0.1's `kind: notify` RETIRED pre-deploy —
nothing ever served, the breaking change was free), the event
conditions pinned as three first-class kinds, and a `mode` field on
the record. This patch lands the full cascade against the v0.2
grammar, BEFORE any deploy (fences unchanged: still nothing served).

## What landed (commits per repo, all pushed)

| Repo | Commits | Head after patch |
|---|---|---|
| schemas | `4fe44f7` Trigger contract v0.2 (condition.kind enum → the four kinds; action → verb shape; data.properties += mode) | `4fe44f7` |
| root (mirror) | `0cc4733` mirror sync | `0cc4733` |
| system | `ca251e8` pin bump → schemas `4fe44f7` (FF from `feat/trigger-register-v02`) | `ca251e8` (was `46f8a97`) |
| api | `026a046` v0.2 cascade (FF from `feat/notify-verbs-v02`) | `026a046` (was `c743959`) |
| memogarden-control | `d197de5` verb dispatch + mode (direct to main — fresh-repo posture) | `d197de5` |

Merge discipline: pre-merge heads re-checked (`c743959` / `46f8a97` —
exact match), FF-only, byte-identical cmp spot-checks (5 api files +
the pinned trigger.schema.json + the root mirror), primary submodule
materialized to `4fe44f7`.

## Test counts (exact, pre-merge worktrees AND post-merge re-runs)

| Suite | Before patch | After patch |
|---|---|---|
| api (joint) | 1351 | **1369 passed** (1351 + 18: 87 verb-family tests) |
| system | 397 | **397 passed** |
| memogarden-control | 28 | **36 passed** (28 + 8 v0.2) |

## The three v0.2 alignments

1. **Verb-generic actions** — `validate_action` checks the dotted verb
   against the LIVE `/mg` verb registry (`MG_VERB_REGISTRY` in
   api/semantic.py — `unknown_verb` 400) and the v1 execution
   allowlist `notify.create / notify.update / notify.retire`
   (`verb_not_executable` 400). The notify family is now DISPATCHABLE
   ON /MG: `op=notify.create / notify.update / notify.retire`
   (api/handlers/notify.py adapters; the implementations moved to a
   shared api/notify_ops.py layer both surfaces call — the /api/v1
   routes are thin renderers with unchanged behavior). /mg bodies
   address records via `target` (the /mg get convention). The
   evaluator executes actions through `/mg` with its lane key.
2. **Event conditions** — `on_fact` (created|superseded; id/type/match),
   `on_entity` (created|modified|retired), `on_relation`
   (created|modified; relation_type + subject/object selector objects
   with type+match) are shape-VALIDATED (`invalid_event_condition` on
   malformed shapes) then create-REJECTED with DISTINCT codes
   `reserved_on_fact` / `reserved_on_entity` / `reserved_on_relation`
   (replacing `reserved_condition`) — the flip to accept-at-create
   lands with the on_event evaluator slice.
3. **mode** — `once` (default) | `every`, enum-validated at
   create/update; an intent field (creator lane; explicit null resets
   to once); part of the intent etag (a mode change alone is a changed
   payload → merge + re-arm). `recurrence_slot` conditions ignore it.

## New decisions-of-record (`provisional(2026-12-15)` — ratify-by-diff)

18. **The notify family is /mg-dispatchable** (operator-directed via
    the syntax doc): `op=notify.create/update/retire` land in the /mg
    HANDLERS registry; both surfaces share api/notify_ops.py — the
    /api/v1 REST routes keep byte-identical behavior (the landed
    withdraw metadata shape preserved), the /mg adapters re-shape
    bodies only. This is the api#110 direction arriving early for the
    notify family.
19. **The execution allowlist is a rollout guardrail** (per the syntax
    doc): the GRAMMAR is verb-generic, but only the notify family is
    executable v1 — widening is an operator ruling, not a code change
    (flip `EXECUTABLE_VERBS` in api/trigger_syntax.py; the evaluator's
    mirror allowlist in control/evaluate.py follows).
20. **/mg conflict shape**: the /mg dispatcher surfaces terminal-state
    conflicts as envelope errors carrying the CONCRETE exception class
    (`LockConflictError`, HTTP 500 — not the REST surface's 409). The
    control client captures the envelope error type and converges on
    either `ConflictError` or `LockConflictError`; the fake api
    reproduces the shape. (Normalizing the /mg mapping for
    LockConflictError → 409 is a possible follow-up, out of this
    patch's scope.)
21. **notify.update / notify.retire execution semantics under at_time**
    (the evaluator side of the verb-generic grammar): they act on the
    slot-keyed row when it exists; an absent row = logged skip (nothing
    to act on); repeats converge naturally through the verbs' own etag /
    terminal-state semantics (no create-style mark gate — the mark gate
    applies to notify.create only). Non-notify verbs reaching the
    evaluator (allowlist widened server-side without evaluator support)
    are refused defensively with an error entry — never a crash, never
    a guess.
22. **mode=every under at_time** stays armed and re-executes while due —
    naturally idempotent through the verb semantics above (create's
    slot mark; update's etag; retire's terminal 409). Its natural home
    is the on_* kinds; noted in the schema contract.
23. **args.target_uuid override** is validated (core_-prefixed + live)
    at create/update; the condition's target cross-check runs against
    the EFFECTIVE referent (override wins over the trigger's).
24. **Retired-shape refusal ordering**: an action without `verb` (the
    v0.1 shape) reports `unknown_verb` (the verb gate runs first);
    a verb + junk extra field reports `unknown_action_field`.

## Fence status (exact, post-patch)

**STILL NOTHING DEPLOYED.** No restart, no unit install, no key mint,
no sysinfo edits, no trellis work, no on_event evaluation (the event
kinds remain create-rejected; the evaluator still evaluates at_time
only), no DDL (the contract changes are description-only; schema
version untouched at 20261211). The v0.2 code rides the same pending
operator restart as the original slice — one restart ships both.

