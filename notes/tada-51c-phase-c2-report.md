# Slice 5.1c phase C2 report — the session-auth drain lane on POST /mg/drain

Session of record: 2026-12-15 (agent session). Spec authority: `plan/
client_platform_specification_v0_1.md` §7.3 "Session-drain lane on the
platform surface" block (`provisional(2026-12-14)`), §11.4, §14 P13;
design memo `notes/webapp-write-lane-design.md` §3 + §8 ruling 2. This
report is deliberately NOT git-committed (slice convention; parent
commits the notes).

## What landed

Single worktree `/home/kureshii/.wt/api-51b` (branch
`feat/session-drain`, off api main `ed85c5c` — includes the 5.1b fact
lane). One commit, pushed:

| Repo | Branch | SHA | Files |
|---|---|---|---|
| memogarden-api | `feat/session-drain` | `5660074` | `api/handlers/drain.py` (lane dispatch + binding + lane stamp + global-uuid amend), `api/semantic.py` (route docstring), `tests/test_drain_session.py` (new, 27 tests) |

NOT merged to main (per fence). Primary checkout, prod gunicorn,
systemd, CF/tunnel/config untouched; no scratch platform stood (the
Flask test client exercises the full middleware chain, so no live
platform was needed); no kill/pkill operations at all.

## Test counts

| Suite | Before | After | Recipe |
|---|---|---|---|
| memogarden-api | 1242 passed | **1269 passed** (1242 pre-existing green + 27 new) | `cd /home/kureshii/.wt/api-51b && PYTHONPATH=/home/kureshii/.wt/system-51b ./run_tests.sh` |
| `tests/test_drain.py` (app-key lane, byte-identical check) | 74 passed | 74 passed (untouched file, still green) | same |
| `tests/test_drain_session.py` (new) | — | 27 passed | same |

System worktree untouched (no system-layer changes; its merged state ==
system main per the task pin).

## Where session admission already existed (the reused lane)

`api/middleware/decorators.py`:

- `_authenticate_request` (:34) — tries Bearer → X-API-Key → cookie, in
  that order; the semantic blueprint's `before_request` (`api/
  semantic.py:163-174`) runs it for EVERY `/mg/*` route including
  `/drain`.
- `_authenticate_web_session` (:164-247) — the lane drain reuses: on a
  platform-surface request with an `mg_app_session` cookie it validates
  the session JWT, enforces CSRF on unsafe methods (`enforce_session_csrf`,
  web_session.py:283-314: double-submit `X-MG-CSRF` == `mg_app_csrf`
  cookie + same-origin Origin match), resolves the Core user row, and
  sets `g.auth_method = "web_session"`, `g.actor = username`,
  `g.actor_type = "operator"`, `g.grants = None` (operator sovereignty).

So the drain handler's ONLY change on the admission side is a lane
dispatch on `g.auth_method` (`_authorize_drain_caller`, drain.py):
`api_key` → the untouched `_authorize_app`; `web_session` AND
`is_platform_request()` (`api/middleware/platform.py:116-135`) → the
new `_authorize_session` binding; anything else → `PermissionDenied`
code `drain_app_key_only` (the same code the app-key-only posture
always raised — JWT Bearer on the platform surface, no credential, and
defensively a session identity off the platform surface).

## Exact binding semantics implemented (`_authorize_session`)

- **Carrier = Referer** (Origin carries no path). On the session lane
  the request body's `app_id` MUST equal the slug of the Referer URL
  path, matched as `^/apps/([^/]+)/` (spec's `^/apps/<slug>/`, slug ==
  `app_id`; the app page tree binds — `/apps/tada/outbox` drains under
  `tada`).
- Fail closed with the distinct code **`drain_session_origin_binding`**
  (never guess) on: (a) Referer absent; (b) path not matching the
  `/apps/<slug>/` shape (incl. missing trailing slash — `^/apps/<slug>/`
  requires it); (c) slug ≠ `app_id`; (d) Referer hostname ≠ request
  Host hostname (lowercased compare, same normalization as
  `platform._request_hostname`).
- Scheme/port same-origin is deliberately NOT re-checked here: the CSRF
  layer (`enforce_session_csrf`) already proved it scheme-aware when an
  Origin header is present, and CSRF runs earlier in the same auth
  chain — the binding adds exactly the HOST + PATH dimensions CSRF does
  not look at. An Origin header is not required for the binding (a
  browser may omit it; Referer is the carrier — pinned by test).
- No Agent row / `app_drain` capability check on this lane (the session
  IS the operator); no `client_app` binding required. `app_id` charset
  is still gated by the pre-existing `^[a-z][a-z0-9_-]{0,63}$` 400 that
  runs before the dispatch (load-bearing for the `refs.<app_id>` JSON
  path on both lanes).
- Failure ordering through the lane: CSRF failures surface as 403
  `csrf_failed` from the middleware BEFORE the handler; binding
  failures as 403 `drain_session_origin_binding` from the handler; the
  batch is not partially applied on either (auth precedes all record
  processing).

## Provenance lane stamp (P13)

`_drain_provenance` now builds the block with an additive
`lane: "session" | "app_key"` field, stamped on EVERY record (entities
`data.drain`, facts `metadata.drain`) — old records without it remain
valid, consumers ignore unknown fields. The session lane additionally
stamps `actor` = the session user's username (`g.username`, trivially
available from the session claims via the decorators lane) — operator
attribution directly visible in the audit trail. The app-key lane
carries no `actor` (its attribution already rides the key → Agent
binding + hash chain; RFC-010 posture unchanged). Amends set-merge the
block over the previous stamp, so a record crossing lanes shows its
latest draining lane (history rides the entity hash chain).

## The global-uuid amend extension (§7.3-adjacent, documented spec)

Amended spec §5.2 ("an edit on a global-uuid record") needs the
post-flip webapp — which hydrates from `/mg` queries and knows records
ONLY by global uuid — to edit never-drained importer-era entities.
Implemented in the entity lane of `handle_drain`, before the existing
ref-keyed mapping resolution (which is untouched below it):

- **AMEND** whose `internal_uuid` is `core_`-prefixed resolves DIRECTLY
  to that entity: `core.entity.get_by_id` existence check
  (`ResourceNotFound` → per-record `rejected` "amend for unknown global
  uuid"), type mismatch → protective `rejected` (mirrors the ref-keyed
  amend), set-merge identical to today's amend (payload keys win,
  absent keys survive, drain block re-asserted/merged, explicit
  `relations` replaces / absent preserves, relation targets resolve
  through the same overlay→`find_by_ref` remap) — with **NO `refs`
  write** (a global uuid is not an app-local idempotency key; the
  `refs.<app_id>` mapping namespace is untouched, asserted by test).
  Failure ordering mirrors the ref-keyed amend (relations resolve
  before the type check). Result: `mapped` with
  `global_uuid` = the sent prefixed uuid. Lane-agnostic (both lanes —
  the desktop §6 store's post-flip redrain needs it too, ruling 3).
- **CREATE** with a `core_`-prefixed `internal_uuid` → `rejected`
  ("creates keep internal-uuid idempotency; global uuids are minted
  only by Core at drain", spec §7.3 normative bullet). Applied on the
  FACT lane too (facts are create-only, so the rule collapses to one
  rejection): a prefixed key would pollute
  `metadata.refs.<app_id>` with an idempotency key the fact relation
  resolver could never legitimately resolve (`_resolve_fact_relation_target`
  rejects `core_` targets outright). Boundary decision documented here
  per the task's "document your choice": the fact lane gained this one
  rejection, nothing else changed (mint/adopt/ref-replay untouched —
  tada's composite keys `<uid>::<day>` are unaffected).
- Fact records remain create-only (no amend path for facts).

## Test coverage matrix (tests/test_drain_session.py, 27 tests)

- Session lane on platform surface: mixed entity+fact batch (statuses,
  refs keys, lane+actor stamps both namespaces), replay idempotency,
  batch cap 1000, relation remap to a global-uuid target.
- Binding: absent Referer (nothing minted), slug mismatch (cross-app
  impossible), non-/apps path, missing trailing slash, cross-host,
  Origin-absent still binds via Referer, app-page subpath binds.
- Sealing: missing/wrong CSRF → 403 `csrf_failed` (middleware covers
  /mg/drain — no route bypass); session cookie on the LEGACY surface →
  401 `missing_auth` (cookie never consulted off-platform, byte-
  identical legacy); handler-level defensive seal (web_session off
  platform → `drain_app_key_only`) + its platform-surface mirror —
  pinned directly via `test_request_context` since the decorators make
  the off-platform branch unreachable through HTTP today.
- Provenance: app-key lane stamps `lane: "app_key"` (no actor), amend
  re-assert merges the stamp across lanes.
- Global-uuid amend: happy path both lanes (merge, no refs write,
  unknown uuid rejected, type mismatch rejected+not applied, idempotent
  replay), create-with-prefix rejected (entity + fact), and the full
  appkit-outbox batch shape (create by client uuid + edit by global
  uuid + fact, one session-lane POST).
- Cross-lane adopt on the session lane (`via: "adopt"`, pre-existing
  uuid).
- App-key lane regression: ALL 74 pre-existing drain tests green
  untouched (incl. JWT-session rejection on the platform surface and
  unbound-key rejection), plus the full 1242-test suite green.

## Deviations / judgment calls (with reasons)

1. **`drain_app_key_only` vs 401 on the legacy surface**: the task
   phrased "session callers stay REJECTED exactly as today
   (drain_app_key_only)" for the non-platform surface — but today a
   cookie caller on the legacy lane never reaches the drain handler at
   all (decorators 401 `missing_auth` before routing). Implemented
   both: the byte-identical legacy behavior (401) is pinned by test,
   AND the drain handler carries the explicit `is_platform_request()`
   seal raising `drain_app_key_only` (defense in depth; pinned by a
   direct handler-level test). Net observable behavior: unchanged from
   today on the legacy lane.
2. **`actor` stamp on the session lane only** (task-optional): stamped,
   because P13 says "operator attribution visible" and the username is
   trivially available in `g`; app-key records keep their existing
   attribution posture (no `actor` key).
3. **Fact-lane core_-prefix rejection** (see extension spec above): the
   task's "CREATE records ... stay REJECTED" read generically covers
   fact creates; implemented as one rejection in
   `_validate_fact_record`. No existing client sends such keys (tada
   feeder keys are `<uid>::<day>`-shaped).
4. **`soil_`-prefixed internal uuids on entity creates remain
   unvalidated** (out of scope — the task pins `core_` only); noted
   here as a possible future tightening, not changed.
5. **No live scratch platform check**: the Flask test client exercises
   the real middleware chain (Host allowlist, reserved-path router,
   CSRF, decorators, handlers) against real SQLite files — every
   behavior the lane adds is asserted at that level; standing a
   platform would have added no coverage the suite lacks. Fences
   (ports, pidfiles) therefore never came into play.
