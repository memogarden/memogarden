# Implementer spec — IdP half: RFC 8628 device-flow endpoints + approval page (memogarden-idp)

Repo: `~/memogarden/memogarden-idp` (TypeScript Cloudflare Worker + D1;
vitest via `@cloudflare/vitest-plugin`; wrangler). This is the IdP-side
sub-part 1 of K3 in the slice spec — the RFC 8628 Device Authorization
Grant (IdP spec's Phase 2 "Devices" section, NOT yet built). Your
deliverable: `POST /device/authorize`, the `/link` approval page, the
`urn:ietf:params:oauth:grant-type:device_code` grant on `POST /token`,
plus the `/devices` management UI — production-quality, tested, deployed
to the live IdP. The api-side IdP-token lane and the Android device-flow
lane are OTHER executors' specs; this spec is self-contained — everything
cites committed artifacts or files verified to exist on 2026-12-15.

Sequencing (slice spec K3): IdP side lands FIRST; the api half
unit-tests against fixtures, so a staggered landing is fine — but report
your chosen device-client id promptly (see CHECKPOINT) so the api half's
`aud` allowlist can align.

## READ FIRST

1. `/home/kureshii/memogarden/notes/idp-keystone-remote-phone-spec.md` —
   the slice spec (primary source; K3 sub-part 1 is your scope; note the
   operator rulings at the top).
2. `/home/kureshii/memogarden/plan/identity_provider_specification_v0_1.md`
   — RATIFIED, the IdP design. Your sections:
   - §8.1 (the RFC 8628 flow: `device_code` opaque 256-bit stored
     PEPPER-hashed; `user_code` 8-char Crockford Base32 `XXXX-XXXX`
     case-insensitive; `verification_uri`
     `https://accounts.memogarden.net/link`; `verification_uri_complete`;
     `expires_in` `600`; `interval` `5`; approval requires sign-in +
     step-up re-auth; mints a `devices` row, 90d absolute expiry),
   - §8.2 (D1 tables `device_codes` + `devices` with exact key columns;
     Web UI `GET/POST /link` and `GET /devices` +
     `POST /devices/<id>/revoke` + revoke-all),
   - §7.1 (`/token` handles the device grant; discovery doc lists the
     device grant URI; `state` REQUIRED for browser clients; `iss`
     RFC 9207), §7.2 (token claims: access tokens carry `iss`, `sub`,
     `username`, `aud` `<client_id>`, `exp`, `iat`, `jti`, `client_id`,
     optional `device_id`; public clients only, PKCE S256 mandatory on
     browser logins, CLIs use device flow),
   - §6.1 (device refresh token: 90d absolute, NON-rolling, opaque
     256-bit, PEPPER-hashed in `refresh_tokens` bound to `devices.id`),
     §6.2 (step-up list item 1: approving a host device at `/link`),
     §6.3 (family rotation + reuse detection — device families revoke
     the bound `devices` row on reuse),
   - §8.3 (v1: device tokens authenticate as the human operator,
     `actor_type: "operator"`; v1.1 `core_agent_id` binding stays
     reserved/NULL — the IdP never mints Core entities, RFC-010 INV-1),
   - §10 (MFA & abuse controls) + §14 (standards deviations).
3. RFC 8628 (Device Authorization Grant) for grant semantics:
   - §3.1/3.2: the device authorization response carries `device_code`,
     `user_code`, `verification_uri`, `verification_uri_complete`
     (optional), `expires_in`, `interval` (default 5s).
   - §3.4/3.5 token polling: `authorization_pending` while the user has
     not approved; `slow_down` when polling too fast — the client MUST
     then increase its polling interval by at least 5 seconds (and every
     further `slow_down` adds again); `access_denied` on user denial
     (terminal); `expired_token` past `expires_in` (terminal). The
     `device_code` is single-flow: one approval feeds one token family.
   - Security (§5): `user_code` entropy ≥ 20 bits with a non-confusable
     charset (Crockford Base32 qualifies); `device_code` high-entropy
     (≥ 128 bits); the token endpoint is where throttling lives.
4. `~/memogarden/docs/agents.md` — operating handbook (§2 credential
   lanes: never print/copy key material; §5 verify-then-write, commit
   per repo).
5. Key code (all paths verified to exist at IdP main `8941e87`):
   - `src/index.ts` — the fetch handler's route dispatch (if-chains on
     `pathname` + method; OIDC protocol routes lines ~102–118, authed
     page routes lines ~140–210). Add `/device/authorize`, `/link`,
     `/devices` dispatches in the same style.
   - `src/flows/oidc_authorize.ts`, `src/flows/oidc_token.ts`,
     `src/flows/login.ts`, `src/flows/clients.ts` — the flow patterns to
     follow (request parsing, session loading, error rendering,
     rate-limit + Turnstile usage).
   - `src/db/oidc.ts` — `mintTokenPair` (lines ~206–259) already accepts
     a `deviceId` param and stamps `device_id` on the access token;
     `exchangeAuthorizationCode` / `exchangeRefreshToken` show the
     family-rotation + PEPPER-hashing patterns; `signJwt` (from
     `src/crypto/jwt.ts`, `typ: at+jwt`).
   - `src/db/sessions.ts` (session load incl. `step_up_at`),
     `src/db/clients.ts`, `src/db/accounts.ts`, `src/db/audit.ts`
     (high-severity audit events), `src/db/domains.ts` (D1 row patterns).
   - `src/security/rate-limit.ts` (`checkRateLimit`,
     `recordAuthFailure`, `progressiveDelayForCount`),
     `src/security/turnstile.ts`, `src/security/headers.ts`.
   - `src/config.ts` — constants home: `STEP_UP_WINDOW_SEC` (600),
     `ACCESS_TOKEN_TTL_SEC` (900), `DEVICE_REFRESH_ABSOLUTE_TTL_SEC`
     (90d, already present). ADD the device-flow constants here.
   - `src/crypto/pepper.ts` (PEPPER hashing — `device_code` and refresh
     tokens at rest), `src/ui/html.ts` (page-rendering helper),
     `src/cron.ts` (daily maintenance — add device-code pruning here).
   - `migrations/0001_initial.sql` — the migration convention.
   - `test/helpers.ts` (`makeTestEnv`, `resetTables`, `seedAccount`,
     `callWorker`, `buildFormRequest`, `TEST_ISSUER`),
     `test/oidc.test.ts` (full flow-test patterns incl. PKCE + jose
     verification), `test/apply-migrations.ts`.
   - `wrangler.jsonc` — D1 binding `DB` (`memogarden-idp-db`,
     `migrations_dir: "migrations"`), `vars.ISSUER =
     "https://accounts.memogarden.net"`, Turnstile site key var.
   - `scripts/bootstrap-operator.mjs` — the pattern for a bootstrap
     script (see WORK, device client).

## ENVIRONMENT

- Repo `/home/kureshii/memogarden/memogarden-idp`, branch `main`, HEAD
  `8941e87` at spec-authoring time, working tree CLEAN.
- Production IdP `accounts.memogarden.net` is LIVE (Phase 1 OIDC
  complete: authorize + PKCE S256, token + refresh rotation, revoke,
  userinfo, JWKS ES256 dual-slot, clients CRUD). Real logins flow
  through it — a broken deploy breaks every webapp's login.
- STAGING IS TORN DOWN (HEAD commit `8941e87`: worker + staging D1
  deleted) — do NOT recreate staging. Verify against production only
  after merge, per WORK.
- D1 migrations for device flow are ALLOWED (IdP-repo-scoped): production
  D1 is `memogarden-idp-db`; apply with `npx wrangler d1 migrations apply
  memogarden-idp-db --remote` (local/dev runs apply the same files via
  the vitest plugin's `apply-migrations.ts`).
- No staging secrets to manage; production secrets already exist as
  wrangler secrets (PEPPER, session pepper, TOTP encryption, JWKS private
  key) — never read, print, or copy them; never commit secret material.
- Test/typecheck commands: `npm run test` (vitest run), `npm run
  typecheck` (tsc --noEmit). Record the test count at start as your
  before-count (parent gave no IdP baseline number).
- Android (`~/memogarden/memogarden-android` main `57d8c83`) is a LATER
  phase owned by the parent — NOT in this spec. The api-side token lane
  is the api half spec.

## WORK

Work in a registered awt worktree (see SHELL DISCIPLINE + AWT). Land in
one merge or a small series; suite green before the merge; FF-merge to
`main` with a head re-check; push; then deploy per the gating below.

1. D1 migration `migrations/0002_device_flow.sql` (next number after
   `0001_initial.sql`; follow its conventions) with the two tables from
   IdP spec §8.2, columns exactly as specified there:
   - `device_codes`: `device_code_hash`, `user_code`, `client_id`,
     `device_name`, `requested_ip`, `status`
     (`pending | approved | denied | consumed`), `approved_account_id`,
     `device_id`, `expires_at`, `last_polled_at`, `created_at`. Index on
     `user_code` (lookup) and on `expires_at` (sweep).
   - `devices`: `id` (`dev_<uuid>`), `account_id`, `name`, `user_agent`,
     `created_ip`, `last_seen_at`, `expires_at` (90d absolute),
     `revoked_at`, `core_agent_id` (nullable — reserved for v1.1, stays
     NULL in v1). Index on `account_id`.
2. Constants in `src/config.ts`: `DEVICE_CODE_TTL_SEC = 600`,
   `DEVICE_POLL_INTERVAL_SEC = 5`, `DEVICE_USER_CODE_LENGTH = 8`,
   slow-down accounting constant (+5s minimum interval increase per RFC
   8628 §3.5), plus the Crockford alphabet + normalization map (I→1,
   L→1, O→0, U→V) for case-insensitive entry. The device refresh
   lifetime constant (90d absolute, non-rolling) already exists in
   `src/config.ts`.
3. `POST /device/authorize` (new `src/flows/device.ts`): accepts
   `client_id` + optional `device_name` (+ optional `scope`), validates
   the client, creates the `device_codes` row (`device_code` opaque
   256-bit PEPPER-hashed at rest; `user_code` Crockford `XXXX-XXXX`),
   rate-limits the endpoint (`checkRateLimit` pattern), and returns per
   RFC 8628 §3.2: `device_code`, `user_code`,
   `verification_uri` = `https://accounts.memogarden.net/link`,
   `verification_uri_complete` (with the user_code prefilled — ship it;
   recording that choice), `expires_in` = 600, `interval` = 5.
4. Approval page `GET/POST /link` (same Worker, `__Host-mg_session`
   cookie): redirects to sign-in when unauthenticated; on POST requires
   step-up re-auth (`now - session.step_up_at <= STEP_UP_WINDOW_SEC`,
   per §6.2 item 1 — approving a host device is a step-up action; the
   step-up flow pattern lives in `src/flows/login.ts`); normalizes the
   entered user_code (uppercase, strip dashes, Crockford map); renders
   device metadata review (`device_name`, `requested_ip`, created time);
   Approve → atomically: mark the code row `approved` with
   `approved_account_id`, mint the `devices` row (90d absolute expiry),
   mint the device refresh-token family (90d absolute, non-rolling,
   PEPPER-hashed, bound to `devices.id`), write an audit event; Deny →
   status `denied`. Turnstile-if-applicable: mirror however the existing
   flows apply it to sensitive POSTs and record the decision.
5. `POST /token` device grant (extend `src/flows/oidc_token.ts` +
   `src/db/oidc.ts`): `grant_type=urn:ietf:params:oauth:grant-type:device_code`
   + `device_code` + `client_id`. Semantics per RFC 8628 + IdP spec:
   - pending (not yet approved, inside TTL) → `authorization_pending`;
   - polled sooner than the current interval, or after a `slow_down`
     without the required increase → `slow_down` (track via
     `last_polled_at`; record your accounting rule as a decision);
   - `denied` → `access_denied` (terminal);
   - past `expires_at` → `expired_token` (terminal);
   - `approved` → mint access token via `mintTokenPair` (15 min,
     `aud` = the device client's id, `device_id` claim — the `deviceId`
     param already exists) + the device refresh token; mark the code row
     `consumed` (one approval → one token family; a consumed code's
     family keeps refreshing per §6.3 rotation).
   Do NOT alter the existing `authorization_code` / `refresh_token`
   grant behavior — the existing suite is the regression matrix.
6. Discovery: ensure `/.well-known/openid-configuration` advertises
   `device_authorization_endpoint` (IdP spec §7.1 says the discovery doc
   lists the device grant URI — check the current doc first; add if
   absent, change nothing else).
7. Device management `GET /devices` + `POST /devices/<id>/revoke` +
   revoke-all (§8.2): lists active + recently revoked devices (name,
   created date, last seen, 90d expiry); revocation deletes/revokes the
   device row AND its refresh-token family immediately.
8. Cron: prune expired `device_codes` (and surface expired devices) in
   `src/cron.ts`'s daily maintenance.
9. Device client identity (CHECKPOINT): decide and record how the
   builtin/registered CLI-device client exists — IdP spec §8.1 says
   "client_id (builtin/registered CLI device client)". Recommended
   (record if followed): seed a `clients` row via a bootstrap script
   (`scripts/bootstrap-device-client.mjs`, mirroring
   `scripts/bootstrap-operator.mjs`) with NO redirect URIs (device flow
   needs none), bound to the operator's verified domain per §9.2 rules.
   Record the EXACT client id string in your report — the api half's
   `aud` allowlist depends on it.
10. Tests (vitest, patterns from `test/oidc.test.ts` + `helpers.ts`):
    authorize happy path + response shape; user_code normalization;
    poll → pending / slow_down (+interval increase) / denied /
    expired / success; refresh rotation + reuse detection revokes the
    device family + `devices` row; revoke + revoke-all; unauthenticated
    `/link` redirect; step-up REQUIRED on approve (fresh-session denial);
    rate limiting; discovery advertises the endpoint; existing suites
    green (Phase 1 regression matrix).
11. Deploy + live verify (gated: suite green + merged + pushed). Then:
    `npx wrangler d1 migrations apply memogarden-idp-db --remote`,
    `npx wrangler deploy` (or the `scripts/bootstrap-device-client.mjs`
    step first if the client row must exist before the endpoint is
    exercised). IMMEDIATELY regression-check Phase 1 (real browser login
    at `https://accounts.memogarden.net` still works) — a broken IdP
    prod = every webapp login broken; if broken, redeploy the previous
    `main` commit (rollback = redeploy, record it). Live transcript for
    the report: `curl -s -X POST
    https://accounts.memogarden.net/device/authorize -d
    "client_id=<your device client id>"` → expect 200 with the RFC 8628
    shape; browser E2E: `/link` sign-in → step-up → approve → next poll
    returns tokens (exercise from a scratch curl loop you terminate by
    captured pid — see SHELL DISCIPLINE); `GET /devices` shows the row;
    revoke kills the family (next refresh → `invalid_grant`).

## CHECKPOINT

Three seams to resolve BEFORE writing code; STOP-and-report if one is
unresolvable from the cited artifacts:

1. Device-client identity: the IdP spec's "builtin/registered CLI device
   client" does not exist yet in the D1 `clients` table (it is
   bootstrap-created). Decide the mechanism (WORK item 9's recommended
   bootstrap script or an alternative the code supports), pin the exact
   client id string, and REPORT it — the api half's `aud` allowlist and
   the Android half's hardcoded client id both consume it. Do NOT reuse
   the platform web client `cli_rEo4zcVMD5TCH6MJ` — it is the webapp
   login client; device flow gets its own client with no redirect URIs.
2. `/token` dispatch: adding the device grant must not disturb the
   `authorization_code` / `refresh_token` paths (live traffic). If the
   existing dispatch structure makes that risky, stop and report
   instead of refactoring live-path code beyond the minimum.
3. Cross-spec timing: the api half may land its K3 lane before your
   deploy (fixture-tested). Nothing here blocks on the api half — but
   if you find the api half has pinned a DIFFERENT device-client id,
   reconcile via the slice report before deploying a conflicting id.
   (Client ids are public in OIDC — safe to state in reports/issues.)

## FENCES

- STAGING STAYS DOWN (torn down in `8941e87`) — do not recreate it.
- Phase 1 behavior stays byte-behavior-identical: existing
  login/authorize/token/revoke/userinfo/domains/clients flows unchanged;
  the existing test suite is the regression matrix and must stay green.
- Redirect-URI rules untouched (§9.2): device flow adds NO redirect
  URIs and no `localhost` exemption; do not weaken the byte-for-byte
  redirect matching or the private-client trust check. Do NOT touch the
  existing platform web client `cli_rEo4zcVMD5TCH6MJ` in any way — its
  registration (allowlist exactly `https://ngjunsiang.me/auth/callback`
  and `https://mg.ngjunsiang.me/auth/callback`, public + PKCE S256) is
  the api half's K1 dependency.
- Step-up re-auth on device approval is REQUIRED (§6.2 item 1) — do not
  weaken or skip it.
- The IdP never mints Core entities (RFC-010 INV-1): `devices` rows and
  tokens only; `core_agent_id` stays NULL in v1.
- Never commit or print secret material (PEPPER values, tokens, private
  keys); secrets stay in wrangler secrets. Client ids are public in
  OIDC and safe to commit/state.
- Deploy gating: suite green + FF-merged + pushed BEFORE
  `wrangler d1 migrations apply --remote` / `wrangler deploy`;
  post-deploy Phase 1 login regression check is part of the deploy,
  not optional.
- Push everything; stop+report on foreign commits in your push range.

## SHELL DISCIPLINE + AWT

Ratified shell rules (from `~/.zcode/AGENTS.md` §"Shell discipline";
hooks are parent-session-scoped, so your shell may NOT be covered by the
bash-guard — these rules are the only guard, follow them exactly):

- Run kill/pkill in their OWN invocation — nothing after them in the
  same command. A mid-chain kill can silently void the entire remainder
  of the chain (exit 0, no output — reproduced 4×, 2026-11-30→12-04).
- Kill by explicit pid captured in a prior command. Scope `-f` patterns
  to unique identifiers (e.g. a scratch root path), never a module or
  binary name shared with live services — a broad `pkill -f` has killed
  a LIVE production daemon alongside a scratch one.
- Verify kills in a SEPARATE follow-up command using
  `ps -eo pid,cmd | grep "[p]attern"` — `pgrep -f` matches its own
  wrapper shell, so pgrep-based liveness checks lie.
- Recursive deletes (`rm -r*`, `git worktree remove`) use ABSOLUTE
  literal paths; never end a compound command inside a directory a
  later step deletes — `cd` out (or `git -C <abs>`) first; remove
  worktrees from outside the tree, after echoing `pwd`.
- No foreground `sleep` ≥25s — device-flow polling loops in live checks
  run bounded with short sleeps inside scripts, or as background tasks;
  terminate pollers by captured pid, then verify the kill separately.

awt — the four obligations (from the `awt` skill; full protocol
`~/sysinfo/PROTOCOLS.md` §"Agent worktrees"):

1. Register every worktree you create, immediately: `git -C
   ~/memogarden/memogarden-idp worktree add <path> -b <branch>` then
   `awt register --path <path> --task "<task>" --agent zcode`. Branch
   naming follows the project's conventions (`feat/…`, `fix/…`); fall
   back to `agent/<session-slug>/<task-slug>` only if it has none.
2. Heartbeat long work: `awt heartbeat --path <path>` before ending any
   turn where you made progress, if the work may outlive the claim TTL.
3. Check for in-flight work BEFORE starting on the repo:
   `awt list --repo ~/memogarden/memogarden-idp` — another agent may
   hold claims.
4. Deregister when done, whatever its fate: `awt deregister --path
   <path> --unlock`, then `git worktree remove <path>` ONLY if you
   created it and it is no longer needed. NEVER delete or `rm -rf` a
   worktree you did not create — stale ones go through the sweep flow
   (`awt sweep` → `awt ui` → user-approved `awt remove`).

## REPORT FORMAT

End with a structured report containing, in order:

1. Phase status — device flow (this spec): landed / blocked /
   not-started; each WORK item: done / partial / skipped, one line why.
2. Commits — repo `memogarden-idp`: branch, each sha, one-line message,
   pushed yes/no; deploy sha + migration applied (version/name).
3. Test counts — before / after (`npm run test`).
4. Live-verification transcript — one line per check:
   `command → expected → actual`. Include the `/device/authorize` curl,
   the `/link` browser E2E, the successful token poll, and the Phase 1
   login regression check.
5. Decisions-of-record — each marked `provisional(2026-12-15)`: the
   device-client identity + EXACT client id string, Turnstile on `/link`
   or not, slow_down accounting rule, `verification_uri_complete`
   shipped, plus any others you made.
6. Fence status — each fence: held / violated (NEVER silent about a
   violation).
7. Open items — anything left for the operator or the parent (device
   client row if not bootstrapped, Android half pending, api-half
   `aud` coordination, …).
